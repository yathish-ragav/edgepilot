"""Deterministic policies over a read-only arrival observation."""

from enum import StrEnum

from edgepilot.domain.models import CpuAllocationTier, ExecutionDestination
from edgepilot.safety.actions import Action
from edgepilot.simulation.policy import Observation


class Baseline(StrEnum):
    LOCAL_ONLY = "local-only"
    EDGE_ONLY = "edge-only"
    CLOUD_ONLY = "cloud-only"
    EARLIEST_DELIVERY = "earliest-delivery"

    def select(self, observation: Observation) -> Action | None:
        if self is Baseline.EARLIEST_DELIVERY:
            best = min(
                observation.candidates,
                key=lambda candidate: (
                    candidate.estimate.delivery_time_s
                    if candidate.estimate.delivery_time_s is not None
                    else float("inf")
                ),
                default=None,
            )
            return best.action if best is not None else None

        kind = ExecutionDestination(self.value.removesuffix("-only"))
        for destination in observation.destinations:
            if destination.kind is kind and (
                kind is not ExecutionDestination.LOCAL
                or destination.instance_id == observation.task.device_id
            ):
                return Action(destination, CpuAllocationTier.MEDIUM)
        return None
