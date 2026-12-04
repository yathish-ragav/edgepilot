"""Seed-separated DQN training and paired evaluation over research workloads."""

from dataclasses import asdict, dataclass
from itertools import product
from statistics import mean
from time import perf_counter
from typing import Any

import gymnasium
import numpy as np
import torch

from edgepilot.baselines.policies import Baseline
from edgepilot.evaluation.experiments import source_provenance
from edgepilot.evaluation.workloads import Conditions, WorkloadKind, generate_scenario
from edgepilot.rl.dqn import DQN, DQNConfig, Transition
from edgepilot.rl.environment import AgentObservation, EdgePilotEnv, ObservationScales, RewardConfig
from edgepilot.simulation.research import ResearchResult, ResearchScenario, run_research

PROFILES = tuple(product(WorkloadKind, Conditions))
VALIDATION_SEEDS = range(1_000_000, 1_000_000 + len(PROFILES))
HELD_OUT_SEEDS = range(2_000_000, 2_000_000 + 2 * len(PROFILES))


@dataclass(frozen=True)
class TrainingConfig:
    episodes: int = 96
    tasks: int = 32
    seed: int = 17

    def __post_init__(self) -> None:
        if type(self.episodes) is not int or not 1 <= self.episodes <= 1_000_000:
            raise ValueError("episodes must be an integer in [1, 1000000]")
        if type(self.tasks) is not int or self.tasks <= 0:
            raise ValueError("tasks must be a positive integer")
        if type(self.seed) is not int or not 0 <= self.seed < 2**63:
            raise ValueError("agent seed must be an integer in [0, 2**63)")


def split_scenario(seed: int, index: int, tasks: int) -> ResearchScenario:
    kind, conditions = PROFILES[index % len(PROFILES)]
    return generate_scenario(kind, conditions, seed, tasks)


def runtime_provenance() -> dict[str, object]:
    return {
        **asdict(source_provenance()),
        "torch": str(torch.__version__),
        "numpy": np.__version__,
        "gymnasium": gymnasium.__version__,
        "device": "cpu",
        "torch_threads": torch.get_num_threads(),
    }


def greedy_episode(
    agent: DQN,
    env: EdgePilotEnv,
    seed: int,
) -> tuple[float, ResearchResult]:
    observation, _ = env.reset(seed=seed)
    reward = 0.0
    while True:
        observation, gained, terminated, truncated, _ = env.step(agent.select(observation))
        reward += gained
        if terminated or truncated:
            assert env.result is not None
            return reward, env.result


def _training_episode(
    agent: DQN,
    env: EdgePilotEnv,
    seed: int,
    steps: int,
) -> tuple[int, dict[str, Any]]:
    observation, _ = env.reset(seed=seed)
    episode_reward = 0.0
    losses = []
    epsilons = []
    pending: tuple[AgentObservation, int] | None = None
    span = 0
    discounted_reward = 0.0
    while True:
        epsilon = agent.config.epsilon(steps)
        epsilons.append(epsilon)
        action = agent.select(observation, epsilon)
        if action is not None:
            pending = (observation, action)
            span = 0
            discounted_reward = 0.0
        following, reward, terminated, truncated, _ = env.step(action)
        steps += 1
        episode_reward += reward
        if pending is not None:
            discounted_reward += agent.config.gamma**span * reward
            span += 1
            if terminated or truncated or following["action_mask"].any():
                agent.replay.append(
                    Transition(*pending, discounted_reward, following, terminated, span)
                )
                loss = agent.update()
                if loss is not None:
                    losses.append(loss)
                pending = None
        observation = following
        if terminated or truncated:
            assert env.result is not None
            return steps, {
                "seed": seed,
                "reward": episode_reward,
                "losses": losses,
                "mean_loss": mean(losses) if losses else None,
                "epsilon_start": epsilons[0],
                "epsilon_end": epsilons[-1],
                "metrics": asdict(env.result.metrics),
            }


def train(
    training: TrainingConfig,
    dqn: DQNConfig,
    scales: ObservationScales,
    reward: RewardConfig,
) -> tuple[DQN, dict[str, Any]]:
    start = perf_counter()
    agent = DQN(dqn, training.seed)

    def environment(first_seed: int) -> EdgePilotEnv:
        return EdgePilotEnv(
            lambda seed: split_scenario(seed, seed - first_seed, training.tasks), scales, reward
        )

    def validate() -> list[dict[str, Any]]:
        env = environment(VALIDATION_SEEDS.start)
        rows = []
        for seed in VALIDATION_SEEDS:
            score, result = greedy_episode(agent, env, seed)
            rows.append({"seed": seed, "reward": score, "metrics": asdict(result.metrics)})
        return rows

    before = validate()
    steps = 0
    episodes = []
    env = environment(0)
    for seed in range(training.episodes):
        steps, row = _training_episode(agent, env, seed, steps)
        episodes.append(row)
    after = validate()
    return agent, {
        "schema_version": 1,
        "provenance": runtime_provenance(),
        "configuration": {
            "training": asdict(training),
            "dqn": asdict(dqn),
            "scales": asdict(scales),
            "reward": asdict(reward),
            "profile_cycle": [(kind.value, condition.value) for kind, condition in PROFILES],
        },
        "wall_seconds": perf_counter() - start,
        "environment_steps": steps,
        "optimizer_updates": agent.updates,
        "episodes": episodes,
        "validation_before": before,
        "validation_after": after,
    }


def paired_evaluation(
    agent: DQN,
    scales: ObservationScales,
    reward: RewardConfig,
    tasks: int,
) -> list[tuple[int, ResearchScenario, dict[str, ResearchResult]]]:
    evaluation = []
    for index, seed in enumerate(HELD_OUT_SEEDS):
        scenario = split_scenario(seed, index, tasks)
        env = EdgePilotEnv(lambda _, scenario=scenario: scenario, scales, reward)
        _, dqn_result = greedy_episode(agent, env, seed)
        results = {"dqn": dqn_result}
        results.update((policy.value, run_research(scenario, policy)) for policy in Baseline)
        evaluation.append((seed, scenario, results))
    return evaluation
