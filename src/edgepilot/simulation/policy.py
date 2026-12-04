"""Read-only arrival observation and common policy contract."""

from dataclasses import dataclass
from typing import Protocol

from edgepilot.domain.models import DestinationInstance, Task
from edgepilot.safety.actions import Action
from edgepilot.simulation.feasibility import FeasibilityEstimate


@dataclass(frozen=True, slots=True)
class Candidate:
    action: Action
    estimate: FeasibilityEstimate


@dataclass(frozen=True, slots=True)
class Observation:
    task: Task
    now_s: float
    destinations: tuple[DestinationInstance, ...]
    candidates: tuple[Candidate, ...]


class Policy(Protocol):
    def select(self, observation: Observation) -> Action | None: ...
