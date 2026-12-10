"""CPU DQN with masked action selection and temporal-difference learning."""

from dataclasses import asdict, dataclass
from functools import cached_property
from math import isfinite
from pathlib import Path
from random import Random
from typing import Any

import numpy as np
import torch
from torch import Tensor, nn
from torch.nn import functional as F

from edgepilot.rl.environment import (
    ACTION_COUNT,
    STATE_SIZE,
    AgentObservation,
    ObservationScales,
    RewardConfig,
)

CHECKPOINT_VERSION = 1


@dataclass(frozen=True)
class DQNConfig:
    hidden_layers: tuple[int, ...] = (128, 128)
    learning_rate: float = 0.001
    gamma: float = 0.99
    batch_size: int = 64
    replay_capacity: int = 50_000
    epsilon_start: float = 1.0
    epsilon_end: float = 0.05
    epsilon_decay_steps: int = 2500
    target_sync_updates: int = 100
    gradient_clip_norm: float = 10.0

    def __post_init__(self) -> None:
        sizes = (
            *self.hidden_layers,
            self.batch_size,
            self.replay_capacity,
            self.epsilon_decay_steps,
            self.target_sync_updates,
        )
        if not self.hidden_layers or any(type(size) is not int or size <= 0 for size in sizes):
            raise ValueError("layer sizes, batch, capacity and update intervals must be positive")
        if self.batch_size > self.replay_capacity:
            raise ValueError("batch size must fit in replay")
        if not 0 <= self.gamma <= 1 or not 0 <= self.epsilon_end <= self.epsilon_start <= 1:
            raise ValueError("invalid discount or epsilon schedule")
        if any(
            not isfinite(value) or value <= 0
            for value in (self.learning_rate, self.gradient_clip_norm)
        ):
            raise ValueError("learning rate and gradient clipping norm must be finite and positive")

    def epsilon(self, step: int) -> float:
        progress = min(step / self.epsilon_decay_steps, 1)
        return self.epsilon_start + progress * (self.epsilon_end - self.epsilon_start)


def encode(observation: AgentObservation) -> Tensor:
    return torch.from_numpy(np.concatenate((observation["state"], observation["action_mask"])))


@dataclass(frozen=True)
class Transition:
    observation: AgentObservation
    action: int
    reward: float
    next_observation: AgentObservation
    terminated: bool
    steps: int = 1


class ReplayBuffer:
    def __init__(self, capacity: int, seed: int) -> None:
        if capacity <= 0:
            raise ValueError("replay capacity must be positive")
        self._data: list[Transition] = []
        self._capacity = capacity
        self._next_slot = 0
        self._random = Random(seed)

    def __len__(self) -> int:
        return len(self._data)

    def append(self, transition: Transition) -> None:
        action = transition.action
        if not 0 <= action < ACTION_COUNT or not transition.observation["action_mask"][action]:
            raise ValueError("replay action must be valid in its recorded mask")
        if transition.steps < 1 or not isfinite(transition.reward):
            raise ValueError("replay requires finite rewards and positive transition lengths")

        def copy(observation: AgentObservation) -> AgentObservation:
            return AgentObservation(
                state=observation["state"].copy(), action_mask=observation["action_mask"].copy()
            )

        recorded = Transition(
            copy(transition.observation),
            action,
            transition.reward,
            copy(transition.next_observation),
            transition.terminated,
            transition.steps,
        )
        if len(self._data) < self._capacity:
            self._data.append(recorded)
        else:
            self._data[self._next_slot] = recorded
        self._next_slot = (self._next_slot + 1) % self._capacity

    def sample(self, count: int) -> list[Transition]:
        return self._random.sample(self._data, count)


def bellman_targets(
    rewards: Tensor,
    next_q: Tensor,
    next_mask: Tensor,
    terminated: Tensor,
    discounts: Tensor,
) -> Tensor:
    values = next_q.masked_fill(~next_mask, -torch.inf).amax(dim=1)
    bootstrap = torch.where(~terminated & next_mask.any(dim=1), values, 0.0)
    return rewards + discounts * bootstrap


def _network(widths: tuple[int, ...]) -> nn.Sequential:
    sizes = (STATE_SIZE + ACTION_COUNT, *widths, ACTION_COUNT)
    layers: list[nn.Module] = []
    for index, (inputs, outputs) in enumerate(zip(sizes[:-1], sizes[1:], strict=True)):
        layers.append(nn.Linear(inputs, outputs, device="cpu", dtype=torch.float32))
        if index < len(widths):
            layers.append(nn.ReLU())
    return nn.Sequential(*layers)


class DQN:
    def __init__(self, config: DQNConfig, seed: int) -> None:
        self.config = config
        self.seed = seed
        self.random = Random(seed)
        with torch.random.fork_rng(devices=[]):
            torch.random.default_generator.manual_seed(seed)
            self.online = _network(config.hidden_layers)
            self.target = _network(config.hidden_layers)
        self.target.load_state_dict(self.online.state_dict())
        self.target.requires_grad_(False)
        self.replay = ReplayBuffer(config.replay_capacity, seed)
        self.updates = 0

    @cached_property
    def optimizer(self) -> torch.optim.Adam:
        """Initialize training internals only when the optimizer is used."""
        return torch.optim.Adam(self.online.parameters(), lr=self.config.learning_rate)

    @torch.no_grad()
    def select(self, observation: AgentObservation, epsilon: float = 0.0) -> int | None:
        if not 0 <= epsilon <= 1:
            raise ValueError("epsilon must be in [0, 1]")
        allowed = np.flatnonzero(observation["action_mask"])
        if not allowed.size:
            return None
        if epsilon and self.random.random() < epsilon:
            return int(self.random.choice(allowed))
        q_values = self.online(encode(observation))
        mask = torch.from_numpy(observation["action_mask"]).bool()
        return int(q_values.masked_fill(~mask, -torch.inf).argmax())

    def update(self) -> float | None:
        if len(self.replay) < self.config.batch_size:
            return None
        batch = self.replay.sample(self.config.batch_size)
        device = "cpu"
        observations = torch.stack([encode(item.observation) for item in batch])
        actions = torch.tensor([item.action for item in batch], device=device).unsqueeze(1)
        predicted = self.online(observations).gather(1, actions).squeeze(1)
        with torch.no_grad():
            next_observations = torch.stack([encode(item.next_observation) for item in batch])
            mask = torch.from_numpy(
                np.stack([item.next_observation["action_mask"] for item in batch])
            )
            rewards = torch.tensor([item.reward for item in batch], dtype=torch.float32)
            terminated = torch.tensor([item.terminated for item in batch], dtype=torch.bool)
            discounts = torch.tensor(
                [self.config.gamma**item.steps for item in batch], dtype=torch.float32
            )
            targets = bellman_targets(
                rewards, self.target(next_observations), mask.bool(), terminated, discounts
            )
        loss = F.smooth_l1_loss(predicted, targets)
        self.optimizer.zero_grad(set_to_none=True)
        loss.backward()
        nn.utils.clip_grad_norm_(
            self.online.parameters(), self.config.gradient_clip_norm, error_if_nonfinite=True
        )
        self.optimizer.step()
        self.updates += 1
        if self.updates % self.config.target_sync_updates == 0:
            self.target.load_state_dict(self.online.state_dict())
        return float(loss.detach())

    def save(
        self,
        path: Path,
        scales: ObservationScales,
        reward: RewardConfig,
        provenance: dict[str, Any],
    ) -> None:
        torch.save(
            {
                "version": CHECKPOINT_VERSION,
                "config": asdict(self.config),
                "seed": self.seed,
                "scales": asdict(scales),
                "reward": asdict(reward),
                "provenance": provenance,
                "weights": self.online.state_dict(),
            },
            path,
        )

    @classmethod
    def load(cls, path: Path) -> tuple["DQN", ObservationScales, RewardConfig, dict[str, Any]]:
        checkpoint = torch.load(path, map_location="cpu", weights_only=True)
        if checkpoint["version"] != CHECKPOINT_VERSION:
            raise ValueError("unsupported DQN checkpoint version")
        agent = cls(DQNConfig(**checkpoint["config"]), checkpoint["seed"])
        agent.online.load_state_dict(checkpoint["weights"])
        agent.online.eval()
        agent.target.load_state_dict(agent.online.state_dict())
        return (
            agent,
            ObservationScales(**checkpoint["scales"]),
            RewardConfig(**checkpoint["reward"]),
            checkpoint["provenance"],
        )
