"""Two-phase EP-015 experiment. Run with python -m edgepilot.rl.research_study."""

import argparse
import hashlib
import json
from collections import defaultdict
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, replace
from pathlib import Path
from statistics import mean, stdev
from time import perf_counter
from typing import Any

import torch

from edgepilot.baselines.policies import Baseline
from edgepilot.domain.models import ExecutionDestination
from edgepilot.evaluation.energy import PowerConfig, energy_metrics
from edgepilot.evaluation.experiments import policy_config
from edgepilot.evaluation.workloads import generate_scenario
from edgepilot.interfaces.research_json import result_payload, scenario_payload
from edgepilot.rl.dqn import DQN, DQNConfig
from edgepilot.rl.environment import EdgePilotEnv, ObservationScales, RewardConfig
from edgepilot.rl.experiment import (
    HELD_OUT_SEEDS,
    PROFILES,
    VALIDATION_SEEDS,
    TrainingConfig,
    greedy_episode,
    runtime_provenance,
    train,
)
from edgepilot.simulation.research import ResearchResult, run_research

LEARNER_SEEDS = (17, 43, 71)
HISTORICAL_SEEDS = (11, 29, 47, *HELD_OUT_SEEDS)
FINAL_SEEDS = tuple(range(3_000_000, 3_000_005))
TASKS = 32
REFERENCE = "reference-128"
CANDIDATES = {
    REFERENCE: (128, DQNConfig()),
    "duration-512": (512, DQNConfig()),
    "duration-1024": (1024, DQNConfig()),
    "slower-exploration": (512, DQNConfig(epsilon_decay_steps=10_000)),
    "lower-learning-rate": (512, DQNConfig(learning_rate=0.0003)),
    "slower-target-sync": (512, DQNConfig(target_sync_updates=400)),
    "larger-batch-warmup": (512, DQNConfig(batch_size=128)),
}
SELECTION_RULE = [
    "lowest mean validation deadline miss rate",
    "highest mean validation completion rate",
    "lowest mean validation mean latency",
    "lexicographic candidate name",
]


def _write(path: Path, payload: object) -> None:
    data = json.dumps(payload, indent=2, allow_nan=False) + "\n"
    with path.open("x", encoding="utf-8") as stream:
        stream.write(data)


def _read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _deterministic_cpu() -> None:
    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)


def _validate_splits(
    training: Sequence[int],
    validation: Sequence[int],
    historical: Sequence[int],
    final: Sequence[int],
) -> None:
    seen: set[int] = set()
    for split in (training, validation, historical, final):
        if len(set(split)) != len(split) or seen.intersection(split):
            raise ValueError("workload splits must have distinct, disjoint seeds")
        seen.update(split)


def _train_model(job: tuple[Path, str, int]) -> dict[str, Any]:
    directory, name, seed = job
    _deterministic_cpu()
    episodes, config = CANDIDATES[name]
    scales, reward = ObservationScales(), RewardConfig()
    agent, report = train(TrainingConfig(episodes, TASKS, seed), config, scales, reward)
    stem = f"{name}-{seed}"
    checkpoint = directory / f"{stem}.pt"
    agent.save(
        checkpoint,
        scales,
        reward,
        {
            "source": report["provenance"],
            "configuration": report["configuration"],
            "environment_steps": report["environment_steps"],
            "optimizer_updates": report["optimizer_updates"],
        },
    )
    model = {
        "candidate": name,
        "learner_seed": seed,
        "checkpoint": checkpoint.name,
        "checkpoint_sha256": _digest(checkpoint),
        "training_report": f"{stem}.json",
        "validation": report["validation_after"],
        **{key: report[key] for key in ("wall_seconds", "environment_steps", "optimizer_updates")},
    }
    _write(directory / model["training_report"], {**report, **model})
    return model


def select_candidate(models: Sequence[dict[str, Any]]) -> tuple[str, dict[str, Any]]:
    grouped = defaultdict(list)
    for model in models:
        grouped[model["candidate"]].extend(row["metrics"] for row in model["validation"])
    summaries = {
        name: _stats_summary(
            [
                {
                    key: row[key]
                    for key in (
                        "deadline_miss_rate",
                        "completion_rate",
                        "mean_end_to_end_latency_s",
                    )
                }
                for row in rows
            ]
        )
        for name, rows in grouped.items()
    }

    def rank(name: str) -> tuple[float, float, float, str]:
        metrics = summaries[name]
        miss = metrics["deadline_miss_rate"]["mean"]
        completion = metrics["completion_rate"]["mean"]
        latency = metrics["mean_end_to_end_latency_s"]["mean"]
        return (
            miss if miss is not None else float("inf"),
            -completion if completion is not None else float("inf"),
            latency if latency is not None else float("inf"),
            name,
        )

    return min((name for name in grouped if name != REFERENCE), key=rank), summaries


def _protocol(power: PowerConfig) -> dict[str, Any]:
    training_seeds = range(max(episodes for episodes, _ in CANDIDATES.values()))
    # EP-013 historical seeds overlap EP-014's existing training recipe.
    _validate_splits(training_seeds, VALIDATION_SEEDS, HELD_OUT_SEEDS, FINAL_SEEDS)
    _validate_splits(HISTORICAL_SEEDS, FINAL_SEEDS, (), ())
    return {
        "schema_version": 1,
        "power_assumptions": "synthetic reference watts",
        "power": asdict(power),
        "tasks_per_workload": TASKS,
        "profiles": [[workload.value, condition.value] for workload, condition in PROFILES],
        "training_seed_range": [training_seeds.start, training_seeds.stop],
        "validation_seeds": list(VALIDATION_SEEDS),
        "historical_seeds": list(HISTORICAL_SEEDS),
        "final_seeds": list(FINAL_SEEDS),
        "learner_seeds": list(LEARNER_SEEDS),
        "baselines": [policy_config(policy) for policy in Baseline],
        "reference": REFERENCE,
        "selection_rule": SELECTION_RULE,
        "eligible_candidates": [name for name in CANDIDATES if name != REFERENCE],
        "candidates": {
            name: {"episodes": episodes, "dqn": asdict(config)}
            for name, (episodes, config) in CANDIDATES.items()
        },
        "aggregation": "Equal workload cells and learner seeds. Sample SD across final seed "
        "blocks after averaging conditions and learners, and across learner means separately.",
        "provenance": runtime_provenance(),
    }


def prepare(directory: Path, power: PowerConfig, workers: int) -> None:
    _deterministic_cpu()
    protocol = _protocol(power)
    directory.mkdir(parents=True, exist_ok=False)
    _write(directory / "protocol.json", protocol)
    jobs = [(directory, name, seed) for name in CANDIDATES for seed in LEARNER_SEEDS]
    start = perf_counter()
    with ProcessPoolExecutor(max_workers=workers) as pool:
        models = list(pool.map(_train_model, jobs))
    selected, scores = select_candidate(models)
    validation_diagnostics = _validation_diagnostics(directory, models)
    _write(
        directory / "selection.json",
        {
            "schema_version": 1,
            "protocol_sha256": _digest(directory / "protocol.json"),
            "selected": selected,
            "validation_scores": scores,
            "models": models,
            "validation_diagnostics": validation_diagnostics,
            "wall_seconds": perf_counter() - start,
            "parallel_workers": workers,
        },
    )


def _validation_diagnostics(directory: Path, models: Sequence[dict[str, Any]]) -> list[dict]:
    rows = []
    for model in models:
        agent, scales, reward, _ = DQN.load(directory / model["checkpoint"])
        for index, seed in enumerate(VALIDATION_SEEDS):
            scenario = generate_scenario(*PROFILES[index], seed, TASKS)
            score, result = greedy_episode(
                agent, EdgePilotEnv(lambda _, scenario=scenario: scenario, scales, reward), seed
            )
            errors = []
            for task in result.tasks:
                estimate = task.admission_estimate
                if (
                    estimate is not None
                    and estimate.delivery_time_s is not None
                    and task.compute_queue_entry_time_s is not None
                    and task.execution_start_time_s is not None
                    and task.terminal_time_s is not None
                ):
                    # Compute and transfer durations are fixed for the selected action.
                    errors.append(task.terminal_time_s - estimate.delivery_time_s)
            rows.append(
                {
                    "candidate": model["candidate"],
                    "learner_seed": model["learner_seed"],
                    "seed": seed,
                    "reward": score,
                    "reward_with_double_latency_weight": sum(
                        replace(reward, latency_weight=2 * reward.latency_weight).outcome(task)
                        for task in result.tasks
                    ),
                    "remote_admitted": sum(
                        item.admitted_tasks
                        for item in result.metrics.destinations
                        if item.destination.kind is not ExecutionDestination.LOCAL
                    ),
                    "wait_error_count": len(errors),
                    "mean_absolute_wait_error_s": mean(map(abs, errors)) if errors else None,
                }
            )
    return rows


def _stats_summary(rows: Sequence[dict[str, Any]]) -> dict[str, Any]:
    summary = {}
    if rows:
        for key in rows[0]:
            values = [row[key] for row in rows if row[key] is not None]
            summary[key] = {
                "mean": mean(values) if values else None,
                "sample_sd": stdev(values) if len(values) > 1 else None,
                "n": len(values),
            }
    return summary


def _scalars(result: ResearchResult, power: PowerConfig) -> dict[str, Any]:
    metrics = result.metrics
    energy = energy_metrics(result, power)
    row = {
        key: getattr(metrics, key)
        for key in (
            "completion_rate",
            "deadline_miss_rate",
            "mean_end_to_end_latency_s",
            "p95_end_to_end_latency_s",
            "throughput_tasks_per_s",
        )
    }
    row.update({key: value for key, value in asdict(energy).items() if key != "breakdown"})
    row.update(asdict(energy.breakdown))
    for destination in metrics.destinations:
        instance = destination.destination
        row[f"cpu_utilization/{instance.kind}/{instance.instance_id}"] = destination.cpu_utilization
    admitted = sum(item.admitted_tasks for item in metrics.destinations)
    for kind in ExecutionDestination:
        count = sum(
            item.admitted_tasks for item in metrics.destinations if item.destination.kind is kind
        )
        row[f"offloading_share/{kind}"] = count / admitted if admitted else None
    for tier, count in metrics.cpu_tiers.items():
        row[f"tier_share/{tier}"] = count / admitted if admitted else None
    return row


def _group_means(rows: Sequence[dict[str, Any]], key: str) -> dict[Any, dict[str, Any]]:
    groups = defaultdict(list)
    for row in rows:
        groups[row[key]].append(row["scalars"])
    return {
        group: {metric: stats["mean"] for metric, stats in _stats_summary(records).items()}
        for group, records in groups.items()
    }


def summarize(rows: Sequence[dict[str, Any]]) -> dict[str, Any]:
    policies = defaultdict(list)
    for row in rows:
        policies[row["policy"]].append(row)
    summaries = {}
    for policy, records in policies.items():
        workload_means = _group_means(records, "workload_seed")
        learner_means = _group_means(records, "learner_seed")
        summaries[policy] = {
            "workload_seed_statistics": _stats_summary(list(workload_means.values())),
            "learner_seed_statistics": (
                _stats_summary(list(learner_means.values())) if None not in learner_means else None
            ),
            "workload_seed_means": workload_means,
            "learner_seed_means": learner_means if None not in learner_means else {},
        }
    return summaries


def evaluate(directory: Path) -> None:
    _deterministic_cpu()
    protocol_path = directory / "protocol.json"
    selection_path = directory / "selection.json"
    protocol = _read(protocol_path)
    selection = _read(selection_path)
    power = PowerConfig(**protocol["power"])
    if (
        _digest(protocol_path) != selection["protocol_sha256"]
        or protocol != json.loads(json.dumps(_protocol(power)))
        or (directory / "final.json").exists()
    ):
        raise ValueError("final evaluation requires a fresh, matching frozen protocol")
    selected, scores = select_candidate(selection["models"])
    if selected != selection["selected"] or scores != selection["validation_scores"]:
        raise ValueError("selection does not match the frozen validation rule")
    models = []
    for model in selection["models"]:
        name = model["candidate"]
        if name not in (REFERENCE, selection["selected"]):
            continue
        checkpoint = directory / model["checkpoint"]
        if _digest(checkpoint) != model["checkpoint_sha256"]:
            raise ValueError("checkpoint digest mismatch")
        models.append(
            (
                "reference_dqn" if name == REFERENCE else "optimized_dqn",
                model["learner_seed"],
                DQN.load(checkpoint),
            )
        )
    expected_models = {
        (name, seed) for name in ("reference_dqn", "optimized_dqn") for seed in LEARNER_SEEDS
    }
    if len(models) != len(expected_models) or {(name, seed) for name, seed, _ in models} != (
        expected_models
    ):
        raise ValueError("missing or duplicate frozen model")

    start = perf_counter()
    scenarios = {}
    rows = []
    for workload, condition in PROFILES:
        for seed in FINAL_SEEDS:
            scenario = generate_scenario(workload, condition, seed, TASKS)
            scenarios[scenario.scenario_id] = scenario_payload(scenario)
            outcomes = [(policy.value, None, run_research(scenario, policy)) for policy in Baseline]
            for name, learner_seed, (agent, scales, reward, _) in models:
                _, result = greedy_episode(
                    agent, EdgePilotEnv(lambda _, scenario=scenario: scenario, scales, reward), seed
                )
                outcomes.append((name, learner_seed, result))
            for name, learner_seed, result in outcomes:
                rows.append(
                    {
                        "scenario_id": scenario.scenario_id,
                        "workload": workload,
                        "condition": condition,
                        "workload_seed": seed,
                        "policy": name,
                        "learner_seed": learner_seed,
                        "scalars": _scalars(result, power),
                        "result": result_payload(result),
                    }
                )
    _write(
        directory / "final.json",
        {
            "schema_version": 1,
            "protocol": protocol,
            "protocol_sha256": _digest(protocol_path),
            "selection_sha256": _digest(selection_path),
            "selection": selection,
            "scenarios": scenarios,
            "runs": rows,
            "summary": summarize(rows),
            "conditions": {
                f"{workload}/{condition}": summarize(
                    [
                        row
                        for row in rows
                        if row["workload"] == workload and row["condition"] == condition
                    ]
                )
                for workload, condition in PROFILES
            },
            "wall_seconds": perf_counter() - start,
        },
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("prepare", "final"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("--power", type=Path, help="JSON power overrides for the prepare phase")
    parser.add_argument("--workers", type=int, default=3)
    args = parser.parse_args()
    if args.phase == "prepare":
        prepare(
            args.directory, PowerConfig(**(_read(args.power) if args.power else {})), args.workers
        )
    elif args.power is not None:
        parser.error("final uses the frozen power configuration")
    else:
        evaluate(args.directory)


if __name__ == "__main__":
    main()
