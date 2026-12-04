"""Train and evaluate CPU DQN models from the command line."""

import argparse
import hashlib
import json
import pickle
import sys
from pathlib import Path
from typing import Any

from edgepilot.interfaces.research_json import result_payload, scenario_payload


def add_commands(subcommands: argparse._SubParsersAction) -> None:
    train = subcommands.add_parser("dqn-train", help="train a CPU DQN on seeded workloads")
    train.add_argument("--episodes", type=int, default=96)
    train.add_argument("--tasks", type=int, default=32)
    train.add_argument("--seed", type=int, default=17, help="model, exploration and replay seed")
    train.add_argument("--config", type=Path, help="JSON overrides for dqn, scales and reward")
    train.add_argument("--checkpoint", type=Path, required=True)
    train.add_argument("--output", type=Path, required=True)
    evaluate = subcommands.add_parser(
        "dqn-evaluate", help="compare a saved CPU DQN with four baselines on held-out workloads"
    )
    evaluate.add_argument("--checkpoint", type=Path, required=True)
    evaluate.add_argument("--output", type=Path, required=True)
    evaluate.add_argument("--tasks", type=int, default=32)


def _config(path: Path | None) -> dict[str, Any]:
    if path is None:
        return {}
    config = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(config, dict) or set(config) - {"dqn", "scales", "reward"}:
        raise ValueError("configuration must contain only dqn, scales or reward overrides")
    if not all(isinstance(section, dict) for section in config.values()):
        raise ValueError("configuration sections must be JSON objects")
    return config


def _sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def run_command(args: argparse.Namespace) -> int:
    import torch

    from edgepilot.rl.dqn import DQN, DQNConfig
    from edgepilot.rl.environment import ObservationScales, RewardConfig
    from edgepilot.rl.experiment import (
        TrainingConfig,
        paired_evaluation,
        runtime_provenance,
        train,
    )

    try:
        paths = [args.output.resolve(), args.checkpoint.resolve()]
        if getattr(args, "config", None) is not None:
            paths.append(args.config.resolve())
        if len(set(paths)) != len(paths):
            raise ValueError("output, checkpoint and configuration paths must differ")
        if args.tasks <= 0:
            raise ValueError("tasks must be positive")
        torch.set_num_threads(1)
        torch.use_deterministic_algorithms(True)
        if args.command == "dqn-train":
            overrides = _config(args.config)
            dqn = DQNConfig(**overrides.get("dqn", {}))
            scales = ObservationScales(**overrides.get("scales", {}))
            reward = RewardConfig(**overrides.get("reward", {}))
            agent, report = train(
                TrainingConfig(args.episodes, args.tasks, args.seed), dqn, scales, reward
            )
            agent.save(
                args.checkpoint,
                scales,
                reward,
                {
                    "source": report["provenance"],
                    "configuration": report["configuration"],
                    "environment_steps": report["environment_steps"],
                    "optimizer_updates": report["optimizer_updates"],
                },
            )
        else:
            agent, scales, reward, metadata = DQN.load(args.checkpoint)
            report = {
                "schema_version": 1,
                "provenance": runtime_provenance(),
                "training": metadata,
                "runs": [
                    {
                        "seed": seed,
                        "scenario": scenario_payload(scenario),
                        "results": {
                            policy: result_payload(result) for policy, result in results.items()
                        },
                    }
                    for seed, scenario, results in paired_evaluation(
                        agent, scales, reward, args.tasks
                    )
                ],
            }
        report["checkpoint_sha256"] = _sha256(args.checkpoint)
        args.output.write_text(
            json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8"
        )
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        RuntimeError,
        EOFError,
        pickle.UnpicklingError,
    ) as error:
        print(f"edgepilot: {args.command} failed: {error}", file=sys.stderr)
        return 1
    print(f"Wrote {args.output}")
    return 0
