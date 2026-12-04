"""Command-line access to deterministic simulation and paired baseline experiments."""

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from edgepilot.baselines.policies import Baseline
from edgepilot.evaluation.experiments import (
    compare,
    policy_config,
    provenance_payload,
    source_provenance,
)
from edgepilot.evaluation.research_metrics import ResearchMetrics
from edgepilot.evaluation.workloads import Conditions, WorkloadKind
from edgepilot.interfaces.research_json import decode_research, result_payload, scenario_payload
from edgepilot.interfaces.result_json import write_json_text, write_result
from edgepilot.interfaces.scenario_json import _decode, parse_scenario
from edgepilot.simulation.research import run_research
from edgepilot.simulation.scenario import SimulationResult, run_scenario


def _display(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.6g}"


def _summary(result: SimulationResult) -> str:
    m = result.metrics
    return "\n".join(
        (
            f"Scenario {result.scenario.scenario_id!r}",
            f"Tasks: {m.submitted_tasks} submitted, {m.completed_tasks} completed, "
            f"{m.expired_tasks} expired",
            f"Deadlines: {m.on_time_completions} on-time completions, {m.deadline_misses} misses",
            f"Rates: {_display(m.completion_rate)} completion, "
            f"{_display(m.on_time_completion_rate)} on time, "
            f"{_display(m.deadline_miss_rate)} deadline miss",
            f"Completion latency (s): mean {_display(m.mean_completion_latency_s)}, "
            f"P95 {_display(m.p95_completion_latency_s)}",
            f"Mean queue wait (s): {_display(m.mean_queue_wait_s)}",
            f"Mean execution duration (s): {_display(m.mean_execution_duration_s)}",
            f"Makespan (s): {_display(m.makespan_s)}",
            f"Throughput (tasks/s): {_display(m.throughput_tasks_per_s)}",
        )
    )


def _research_summary(metrics: ResearchMetrics) -> str:
    return (
        f"{metrics.completed_tasks}/{metrics.submitted_tasks} completed, "
        f"{metrics.rejected_tasks} rejected, {metrics.expired_tasks} expired, "
        f"deadline miss rate {_display(metrics.deadline_miss_rate)}, "
        f"latency mean/P95 {_display(metrics.mean_end_to_end_latency_s)}/"
        f"{_display(metrics.p95_end_to_end_latency_s)} s"
    )


def _run_comparison(args: argparse.Namespace) -> int:
    try:
        provenance = source_provenance()
        pairs = compare(args.workload, args.conditions, tuple(args.seeds), args.tasks)
        runs = [
            {
                "workload_seed": pair.seed,
                "workload_profile": args.workload,
                "conditions": args.conditions,
                "policy": policy_config(policy),
                "provenance": provenance_payload(provenance),
                "scenario": scenario_payload(pair.scenario),
                **result_payload(result),
            }
            for pair in pairs
            for policy, result in pair.results
        ]
        write_json_text(
            args.output,
            json.dumps({"schema_version": 2, "runs": runs}, indent=2, allow_nan=False) + "\n",
        )
    except (OSError, ArithmeticError, RuntimeError, ValueError) as error:
        print(f"edgepilot: comparison failed: {error}", file=sys.stderr)
        return 1
    for pair in pairs:
        for policy, result in pair.results:
            print(f"{pair.scenario.scenario_id} {policy}  {_research_summary(result.metrics)}")
    return 0


def _run_research_cli(args: argparse.Namespace, source: str) -> int:
    try:
        scenario = decode_research(source)
    except (ArithmeticError, ValueError) as error:
        print(f"edgepilot: cannot load scenario {args.scenario}: {error}", file=sys.stderr)
        return 1
    try:
        result = run_research(scenario, args.policy)
        if args.output is not None:
            if args.output.resolve() == args.scenario.resolve():
                raise ValueError("result path must differ from the input scenario path")
            payload = {"scenario": scenario_payload(scenario), **result_payload(result)}
            if args.policy is not None:
                payload["policy"] = policy_config(args.policy)
            write_json_text(args.output, json.dumps(payload, indent=2, allow_nan=False) + "\n")
    except (OSError, ArithmeticError, RuntimeError, ValueError) as error:
        print(f"edgepilot: run failed for {args.scenario}: {error}", file=sys.stderr)
        return 1
    print(f"Scenario {scenario.scenario_id!r}  {_research_summary(result.metrics)}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI, returning 0 for success and 1 for operational failures."""
    parser = argparse.ArgumentParser(prog="edgepilot", description=__doc__)
    subcommands = parser.add_subparsers(dest="command", required=True)
    run = subcommands.add_parser(
        "run", help="execute a local JSON scenario or a v2 research scenario"
    )
    run.add_argument("--scenario", required=True, type=Path, help="input scenario JSON file")
    run.add_argument(
        "--output", type=Path, help="optional result JSON file in an existing directory"
    )
    run.add_argument(
        "--policy", type=Baseline, choices=list(Baseline), help="policy for unassigned v2 tasks"
    )
    comparison = subcommands.add_parser(
        "compare", help="compare all four baselines on paired workloads"
    )
    comparison.add_argument(
        "--workload", required=True, type=WorkloadKind, choices=list(WorkloadKind)
    )
    comparison.add_argument(
        "--conditions", required=True, type=Conditions, choices=list(Conditions)
    )
    comparison.add_argument("--seeds", required=True, nargs="+", type=int)
    comparison.add_argument("--tasks", type=int, default=48, help="tasks per seed (default: 48)")
    comparison.add_argument("--output", required=True, type=Path, help="paired result JSON file")
    from edgepilot.interfaces.rl_cli import add_commands, run_command

    add_commands(subcommands)
    args = parser.parse_args(argv)
    if args.command in ("dqn-train", "dqn-evaluate"):
        return run_command(args)
    if args.command == "compare":
        return _run_comparison(args)
    try:
        source = args.scenario.read_text(encoding="utf-8")
        header = _decode(source)
        if isinstance(header, dict) and header.get("schema_version") == 2:
            return _run_research_cli(args, source)
        if args.policy is not None:
            raise ValueError("--policy requires a v2 scenario with unassigned tasks")
        scenario = parse_scenario(source)
    except (OSError, ValueError) as error:
        print(f"edgepilot: cannot load scenario {args.scenario}: {error}", file=sys.stderr)
        return 1

    try:
        result = run_scenario(scenario)
    except (ArithmeticError, RuntimeError, ValueError) as error:
        print(f"edgepilot: simulation failed for {args.scenario}: {error}", file=sys.stderr)
        return 1

    if args.output is not None:
        try:
            if args.output.resolve() == args.scenario.resolve():
                raise ValueError("result path must differ from the input scenario path")
            write_result(args.output, result)
        except (OSError, RuntimeError, ValueError) as error:
            print(f"edgepilot: cannot write result {args.output}: {error}", file=sys.stderr)
            return 1

    print(_summary(result))
    return 0
