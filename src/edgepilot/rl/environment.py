"""Arrival-to-arrival Gymnasium environment over the research execution core."""

from collections.abc import Callable
from dataclasses import dataclass, fields
from math import isfinite
from typing import Any, TypedDict

import gymnasium as gym
import numpy as np
from gymnasium import spaces
from numpy.typing import NDArray

from edgepilot.domain.models import CpuAllocationTier, ExecutionDestination, Task, TaskStatus
from edgepilot.evaluation.research_metrics import research_metrics
from edgepilot.networking import LinkKey, StaticNetwork
from edgepilot.safety.actions import Action
from edgepilot.simulation.execution import DeadlineOutcome, ExecutionPipeline, ExecutionSnapshot
from edgepilot.simulation.policy import Observation
from edgepilot.simulation.research import ResearchResult, ResearchScenario

ACTION_COUNT = 9
STATE_SIZE = 24
KINDS = (ExecutionDestination.LOCAL, ExecutionDestination.EDGE, ExecutionDestination.CLOUD)
TIERS = (CpuAllocationTier.LOW, CpuAllocationTier.MEDIUM, CpuAllocationTier.HIGH)


class AgentObservation(TypedDict):
    state: NDArray[np.float32]
    action_mask: NDArray[np.int8]


@dataclass(frozen=True)
class ObservationScales:
    input_bits: float = 1300
    output_bits: float = 433
    cpu_cycles: float = 680
    priority: float = 1
    slack_s: float = 12
    cpu_cycles_per_s: float = 900
    queue_depth: float = 32
    rate_bits_per_s: float = 950
    propagation_s: float = 0.75

    def __post_init__(self) -> None:
        for field in fields(self):
            value = getattr(self, field.name)
            if not isfinite(value) or value <= 0:
                raise ValueError(f"{field.name} must be finite and positive")


@dataclass(frozen=True)
class RewardConfig:
    delivery: float = 1.0
    on_time: float = 1.0
    late_penalty: float = 0.5
    latency_weight: float = 0.5
    latency_ratio_cap: float = 2.0
    rejection_penalty: float = 1.0
    expiry_penalty: float = 1.0

    def __post_init__(self) -> None:
        for field in fields(self):
            value = getattr(self, field.name)
            if not isfinite(value) or value < 0:
                raise ValueError(f"{field.name} must be finite and nonnegative")
        if self.latency_ratio_cap <= 0:
            raise ValueError("latency_ratio_cap must be positive")

    def outcome(self, record: ExecutionSnapshot) -> float:
        if record.status is TaskStatus.COMPLETED:
            task = record.assignment.task
            assert record.terminal_time_s is not None
            ratio = (record.terminal_time_s - task.arrival_time_s) / (
                task.deadline_time_s - task.arrival_time_s
            )
            deadline = (
                self.on_time
                if record.deadline_outcome is DeadlineOutcome.MET
                else -self.late_penalty
            )
            return (
                self.delivery + deadline - self.latency_weight * min(self.latency_ratio_cap, ratio)
            )
        if record.status is TaskStatus.EXPIRED:
            return -self.expiry_penalty
        if record.status is TaskStatus.REJECTED:
            return -self.rejection_penalty
        raise ValueError("reward requires a supported terminal outcome")


@dataclass
class _ArrivalPolicy:
    action: Action | None = None

    def select(self, observation: Observation) -> Action | None:
        return self.action


class EdgePilotEnv(gym.Env[AgentObservation, int | None]):
    """A full workload per episode. Use None only when the action mask is all zero."""

    def __init__(
        self,
        scenario_factory: Callable[[int], ResearchScenario],
        scales: ObservationScales = ObservationScales(),
        reward: RewardConfig = RewardConfig(),
    ) -> None:
        self.scenario_factory = scenario_factory
        self.scales = scales
        self.reward_config = reward
        self.action_space = spaces.Discrete(ACTION_COUNT)
        self.observation_space = spaces.Dict(
            state=spaces.Box(0, 1, shape=(STATE_SIZE,), dtype=np.float32),
            action_mask=spaces.MultiBinary(ACTION_COUNT),
        )
        self._policy = _ArrivalPolicy()
        self._actions: dict[int, Action] = {}
        self._active = False
        self.result: ResearchResult | None = None

    def reset(
        self, *, seed: int | None = None, options: dict[str, Any] | None = None
    ) -> tuple[AgentObservation, dict[str, Any]]:
        super().reset(seed=seed)
        if seed is None:
            seed = int(self.np_random.integers(0, 2**63))
        self._active = False
        self.result = None
        scenario = self.scenario_factory(seed)
        if not scenario.workload or not all(isinstance(task, Task) for task in scenario.workload):
            raise ValueError("RL episodes require a nonempty task workload")
        self._capacities = dict(scenario.capacities)
        self._network = StaticNetwork((item for item, _ in scenario.capacities), scenario.links)
        self._pipeline = ExecutionPipeline(self._capacities, self._network, policy=self._policy)
        self._pipeline.submit_tasks(scenario.workload)
        self._rewarded: set[str] = set()
        observation = self._pipeline.advance_to_arrival()
        assert observation is not None
        encoded, info = self._encode(observation)
        self._active = True
        return encoded, {**info, "workload_seed": seed}

    def step(
        self, action: int | None
    ) -> tuple[AgentObservation, float, bool, bool, dict[str, Any]]:
        if not self._active:
            raise RuntimeError("reset is required before stepping")
        if self._actions:
            if not self.action_space.contains(action) or action not in self._actions:
                raise ValueError("action must be permitted by the current action mask")
            self._policy.action = self._actions[action]
        else:
            if action is not None:
                raise ValueError("use None to advance an all-masked decision")
            self._policy.action = None

        pending = self._pipeline.advance_to_arrival()
        snapshots = self._pipeline.snapshots()
        outcomes = {}
        for record in snapshots:
            task_id = record.assignment.task.task_id
            if record.terminal_time_s is not None and task_id not in self._rewarded:
                outcomes[task_id] = self.reward_config.outcome(record)
        self._rewarded.update(outcomes)

        terminated = pending is None
        if terminated:
            self._active = False
            self._actions = {}
            self.result = ResearchResult(
                snapshots,
                self._pipeline.resource_snapshots(),
                research_metrics(snapshots, self._capacities),
            )
            observation = AgentObservation(
                state=np.zeros(STATE_SIZE, dtype=np.float32),
                action_mask=np.zeros(ACTION_COUNT, dtype=np.int8),
            )
            info = {"metrics": self.result.metrics}
        else:
            observation, info = self._encode(pending)
        return (
            observation,
            sum(outcomes.values(), 0.0),
            terminated,
            False,
            {
                **info,
                "outcome_rewards": outcomes,
            },
        )

    def _encode(self, observation: Observation) -> tuple[AgentObservation, dict[str, Any]]:
        task = observation.task
        scales = self.scales
        values = [
            task.input_data_bits / scales.input_bits,
            task.output_data_bits / scales.output_bits,
            task.required_cpu_cycles / scales.cpu_cycles,
            task.priority / scales.priority,
            (task.deadline_time_s - observation.now_s) / scales.slack_s,
        ]
        resources = {pool.destination: pool for pool in self._pipeline.resource_snapshots()}
        candidates = {candidate.action for candidate in observation.candidates}
        chosen = []
        mask = np.zeros(ACTION_COUNT, dtype=np.int8)
        self._actions = {}
        for index, kind in enumerate(KINDS):
            destination = next(
                (
                    item
                    for item in observation.destinations
                    if item.kind is kind and any(Action(item, tier) in candidates for tier in TIERS)
                ),
                None,
            )
            chosen.append(destination)
            if destination is None:
                values.extend((0, 0, 0))
                continue
            pool = resources[destination]
            values.extend(
                (
                    pool.available_cpu_cycles_per_s / pool.nominal_cpu_cycles_per_s,
                    pool.nominal_cpu_cycles_per_s / scales.cpu_cycles_per_s,
                    self._pipeline.queue_depth(destination) / scales.queue_depth,
                )
            )
            for tier_index, tier in enumerate(TIERS):
                action = Action(destination, tier)
                if action in candidates:
                    action_id = index * len(TIERS) + tier_index
                    self._actions[action_id] = action
                    mask[action_id] = 1

        for destination in chosen[1:]:
            route = (
                None
                if destination is None
                else self._network.route(LinkKey(task.device_id, destination))
            )
            if route is None:
                values.extend((0, 0, 0, 0, 0))
            else:
                values.extend(
                    (
                        route.upload.rate_bits_per_s / scales.rate_bits_per_s,
                        route.upload.propagation_delay_s / scales.propagation_s,
                        route.download.rate_bits_per_s / scales.rate_bits_per_s,
                        route.download.propagation_delay_s / scales.propagation_s,
                        1,
                    )
                )
        state = np.clip(np.asarray(values, dtype=np.float64), 0, 1).astype(np.float32)
        return AgentObservation(state=state, action_mask=mask), {
            "task_id": task.task_id,
            "now_s": observation.now_s,
            "destinations": tuple(chosen),
        }
