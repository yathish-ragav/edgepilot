"""Seeded synthetic workloads and infrastructure, generated before policy execution."""

from enum import StrEnum
from random import Random

from edgepilot.domain.models import DestinationInstance, ExecutionDestination, Task
from edgepilot.networking import LinkConfig, LinkDirection, LinkKey
from edgepilot.simulation.research import ResearchScenario


class WorkloadKind(StrEnum):
    COMPUTE_HEAVY = "compute-heavy"
    COMMUNICATION_HEAVY = "communication-heavy"
    LATENCY_SENSITIVE = "latency-sensitive"
    MIXED = "mixed"


class Conditions(StrEnum):
    BALANCED = "balanced"
    CONSTRAINED = "constrained"


# Inclusive ranges for CPU cycles, payload bits and deadline budget in quarter-seconds.
_PROFILES = {
    WorkloadKind.COMPUTE_HEAVY: ((260, 680), (8, 80), (20, 48)),
    WorkloadKind.COMMUNICATION_HEAVY: ((20, 150), (450, 1300), (16, 44)),
    WorkloadKind.LATENCY_SENSITIVE: ((15, 150), (25, 210), (2, 9)),
}


def generate_scenario(
    workload: WorkloadKind, conditions: Conditions, seed: int, task_count: int
) -> ResearchScenario:
    if not isinstance(workload, WorkloadKind) or not isinstance(conditions, Conditions):
        raise ValueError("unknown workload or infrastructure conditions")
    if type(seed) is not int or type(task_count) is not int or task_count <= 0:
        raise ValueError("seed must be an integer and task count must be a positive integer")

    random = Random(seed)
    devices = tuple(DestinationInstance(ExecutionDestination.LOCAL, name) for name in ("a", "b"))
    edge = DestinationInstance(ExecutionDestination.EDGE, "edge")
    cloud = DestinationInstance(ExecutionDestination.CLOUD, "cloud")
    constrained = conditions is Conditions.CONSTRAINED
    capacities = tuple(
        zip(
            (*devices, edge, cloud),
            (100, 80, 240, 480) if constrained else (150, 120, 500, 900),
            strict=True,
        )
    )
    links = tuple(
        LinkConfig(LinkKey(device.instance_id, remote), LinkDirection(*up), LinkDirection(*down))
        for device in devices
        for remote, up, down in (
            (edge, (85, 0.25), (200, 0.125))
            if constrained
            else (edge, (420, 0.0625), (700, 0.0625)),
            (cloud, (125, 0.75), (350, 0.5)) if constrained else (cloud, (600, 0.375), (950, 0.25)),
        )
    )
    tasks = []
    arrival_ticks = 0
    for index in range(task_count):
        profile = random.choice(tuple(_PROFILES)) if workload is WorkloadKind.MIXED else workload
        cycles, payload, budget = (random.randint(*bounds) for bounds in _PROFILES[profile])
        device = random.choice(devices)
        tasks.append(
            Task(
                f"task-{index + 1}",
                device.instance_id,
                payload,
                payload // 3,
                cycles,
                0,
                arrival_ticks / 4,
                (arrival_ticks + budget) / 4,
            )
        )
        arrival_ticks += random.randint(0, 4)
    return ResearchScenario(f"{workload}-{conditions}-{seed}", capacities, links, tuple(tasks))
