"""Admission checks for policy actions, independent of transient CPU occupancy."""

from dataclasses import dataclass

from edgepilot.domain.models import (
    CpuAllocationTier,
    DestinationInstance,
    ExecutionDestination,
    Task,
)
from edgepilot.networking import LinkKey, StaticNetwork
from edgepilot.simulation.feasibility import stage_end


@dataclass(frozen=True, slots=True)
class Action:
    destination: DestinationInstance
    tier: CpuAllocationTier


def rejection_reason(task: Task, action: Action | None, network: StaticNetwork) -> str | None:
    """Return a reason for denial without mutating the simulator."""
    if action is None:
        return "policy proposed no action"
    if not isinstance(action, Action) or not isinstance(action.tier, CpuAllocationTier):
        return "invalid policy action or CPU tier"
    destination = action.destination
    if not isinstance(destination, DestinationInstance) or destination not in network.destinations:
        return "destination is not configured"
    if destination.kind is ExecutionDestination.LOCAL:
        return (
            None if destination.instance_id == task.device_id else "destination is not the origin"
        )
    if not network.is_reachable(LinkKey(task.device_id, destination)):
        return "no configured route"
    return None


def validate_timing(
    task: Task, action: Action, network: StaticNetwork, nominal_cpu_cycles_per_s: float
) -> float:
    """Check no-wait stage arithmetic and return the earliest compute-ready timestamp."""
    ready = task.arrival_time_s
    download = 0.0
    if action.destination.kind is not ExecutionDestination.LOCAL:
        key = LinkKey(task.device_id, action.destination)
        upload = network.upload_duration_s(key, task.input_data_bits)
        ready = stage_end(ready, upload, "upload", task.task_id)
        download = network.download_duration_s(key, task.output_data_bits)
    duration = task.required_cpu_cycles / (nominal_cpu_cycles_per_s * action.tier.fraction)
    computed = stage_end(ready, duration, "compute", task.task_id)
    stage_end(computed, download, "download", task.task_id)
    return ready
