"""Command-line access to the deterministic local simulator."""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from edgepilot.interfaces.result_json import write_result
from edgepilot.interfaces.scenario_json import load_scenario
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


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI, returning 0 for success and 1 for operational failures."""
    parser = argparse.ArgumentParser(prog="edgepilot", description=__doc__)
    subcommands = parser.add_subparsers(dest="command", required=True)
    run = subcommands.add_parser("run", help="execute a local JSON scenario")
    run.add_argument("--scenario", required=True, type=Path, help="input scenario JSON file")
    run.add_argument(
        "--output", type=Path, help="optional result JSON file in an existing directory"
    )
    args = parser.parse_args(argv)
    try:
        scenario = load_scenario(args.scenario)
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
