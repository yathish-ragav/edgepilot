"""Translate console requests into existing research operations."""

import hashlib
import json
import os
import sys
from collections.abc import Iterable
from dataclasses import asdict
from pathlib import Path

from edgepilot.baselines.policies import Baseline
from edgepilot.console.config import Checkpoint, Settings
from edgepilot.console.schemas import EffectiveScenario, Generator, Policy, PolicyInfo, RunRequest
from edgepilot.evaluation.energy import PowerConfig, energy_metrics
from edgepilot.evaluation.experiments import policy_config, provenance_payload, source_provenance
from edgepilot.evaluation.workloads import generate_scenario
from edgepilot.interfaces.research_json import decode_research, result_payload, scenario_payload
from edgepilot.interfaces.scenario_json import _decode, _timestamp_number
from edgepilot.simulation.execution import ExecutionAssignment
from edgepilot.simulation.research import ResearchResult, ResearchScenario, run_research

CHECKPOINT_LIMIT = 16 * 1024 * 1024


def checkpoint_bytes(config: Checkpoint) -> bytes:
    with config.path.open("rb") as file:
        data = file.read(CHECKPOINT_LIMIT + 1)
    if len(data) > CHECKPOINT_LIMIT or hashlib.sha256(data).hexdigest() != config.sha256:
        raise ValueError("Trusted checkpoint size or digest mismatch")
    return data


def policies(settings: Settings) -> Iterable[PolicyInfo]:
    yield PolicyInfo(name="explicit", available=True, configuration={"assignments": "scenario"})
    for name in Baseline:
        yield PolicyInfo(name=name.value, available=True, configuration=policy_config(name))
    for name, config in (
        ("reference_dqn", settings.reference),
        ("optimized_dqn", settings.optimized),
    ):
        available = False
        if config:
            try:
                checkpoint_bytes(config)
                available = True
            except (OSError, ValueError):
                pass
        yield PolicyInfo(
            name=name,
            available=available,
            configuration={"checkpoint_sha256": config.sha256 if config else None, "device": "cpu"},
            reason=None if available else "No readable, digest-matching trusted checkpoint.",
        )


def prepare(request: RunRequest, raw: str | None = None) -> EffectiveScenario:
    original = _decode(raw) if raw else None
    if isinstance(request.source, Generator):
        generator = request.source
        scenario = generate_scenario(
            generator.workload, generator.conditions, generator.seed, generator.task_count
        )
    else:
        generator = None
        if original is not None:
            for index, task in enumerate(original["source"]["tasks"]):
                for field in ("arrival_time_s", "deadline_time_s"):
                    _timestamp_number(
                        task[field], f"tasks[{index}].{field}", strict_fractional=True
                    )
                if ("destination" in task or "tier" in task) and (
                    task.get("destination") is None or task.get("tier") is None
                ):
                    raise ValueError(f"tasks[{index}] requires both a destination and a tier")
        scenario = decode_research(request.source.model_dump_json(exclude_none=True))
    assigned = isinstance(scenario.workload[0], ExecutionAssignment)
    if assigned != (request.policy == "explicit"):
        raise ValueError(
            "Use assigned tasks with explicit policy and unassigned tasks with other policies."
        )
    return EffectiveScenario(scenario=scenario_payload(scenario), generator=generator)


def runtime_source() -> dict[str, object]:
    try:
        source = provenance_payload(source_provenance())
    except ValueError:
        package = Path(__file__).resolve().parents[1]
        digest = hashlib.sha256()
        for path in sorted(package.rglob("*.py")):
            digest.update(path.relative_to(package).as_posix().encode())
            digest.update(b"\0")
            digest.update(hashlib.sha256(path.read_bytes()).digest())
        source = {
            "source_revision": os.getenv("EDGEPILOT_SOURCE_REVISION") or None,
            "dirty_tree": None,
            "simulator_source_sha256": digest.hexdigest(),
            "python_version": sys.version.split()[0],
        }
    return source


def provenance(effective: EffectiveScenario) -> dict[str, object]:
    return {
        **runtime_source(),
        "generator": effective.generator.model_dump(mode="json") if effective.generator else None,
        "scenario_schema_version": 2,
        "simulation_schema_version": 2,
    }


def _infer(
    scenario: ResearchScenario, config: Checkpoint, seed: int
) -> tuple[ResearchResult, dict[str, object]]:
    import tempfile

    import torch

    from edgepilot.rl.dqn import DQN
    from edgepilot.rl.environment import EdgePilotEnv
    from edgepilot.rl.experiment import greedy_episode

    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    # Load a private copy of the exact verified bytes, even if the source is replaced.
    with tempfile.TemporaryDirectory() as directory:
        verified = Path(directory) / "checkpoint.pt"
        verified.write_bytes(checkpoint_bytes(config))
        agent, scales, reward, metadata = DQN.load(verified)
    _, result = greedy_episode(agent, EdgePilotEnv(lambda _: scenario, scales, reward), seed)
    return result, {
        "checkpoint_sha256": config.sha256,
        "learner_seed": agent.seed,
        "inference_seed": seed,
        "model_config": asdict(agent.config),
        "observation_scales": asdict(scales),
        "checkpoint_reward": asdict(reward),
        "checkpoint_provenance": metadata,
        "torch_version": str(torch.__version__),
        "device": "cpu",
    }


def execute(
    scenario_json: dict, policy: Policy, configuration: dict, trusted: Checkpoint | None
) -> dict[str, object]:
    scenario = decode_research(json.dumps(scenario_json, allow_nan=False))
    identity = configuration
    if policy in ("reference_dqn", "optimized_dqn"):
        if not trusted or trusted.sha256 != configuration["checkpoint_sha256"]:
            raise ValueError("Queued checkpoint identity is no longer configured")
        result, identity = _infer(scenario, trusted, configuration["inference_seed"])
    else:
        result = run_research(scenario, None if policy == "explicit" else Baseline(policy))
    power = PowerConfig()
    return {
        "schema_version": 1,
        "simulation": result_payload(result),
        "energy": asdict(energy_metrics(result, power)),
        "power_w": asdict(power),
        "policy_configuration": identity,
    }
