import math
import sys
from dataclasses import FrozenInstanceError

import pytest

from edgepilot.domain.models import CpuAllocationTier, DestinationInstance, ExecutionDestination
from edgepilot.resource_management import (
    CpuResourceManager,
    DuplicateReservationError,
    InsufficientCapacityError,
    ReleaseOutcome,
    ResourceSnapshot,
)

LOCAL = DestinationInstance(ExecutionDestination.LOCAL, "device-1")
OTHER_LOCAL = DestinationInstance(ExecutionDestination.LOCAL, "device-2")
EDGE = DestinationInstance(ExecutionDestination.EDGE, "device-1")
LOW = CpuAllocationTier.LOW
MEDIUM = CpuAllocationTier.MEDIUM
HIGH = CpuAllocationTier.HIGH


@pytest.fixture
def manager() -> CpuResourceManager:
    return CpuResourceManager({LOCAL: 100.0, OTHER_LOCAL: 80.0, EDGE: 200.0})


def test_initial_capacity(manager: CpuResourceManager) -> None:
    assert manager.snapshot(LOCAL) == ResourceSnapshot(LOCAL, 100.0, 0.0, 100.0)
    assert manager.release("reservation-1") is ReleaseOutcome.UNKNOWN_RESERVATION


@pytest.mark.parametrize(("tier", "allocated"), [(LOW, 25.0), (MEDIUM, 50.0), (HIGH, 75.0)])
def test_tier_grants_fixed_processing_capacity(
    manager: CpuResourceManager, tier: CpuAllocationTier, allocated: float
) -> None:
    grant = manager.reserve("task", LOCAL, tier, 1.5)
    assert grant.task_id == "task"
    assert grant.destination == LOCAL
    assert grant.reserved_at_s == 1.5
    assert grant.allocated_cpu_cycles_per_s == allocated
    assert manager.snapshot(LOCAL) == ResourceSnapshot(LOCAL, 100.0, allocated, 100.0 - allocated)


def test_full_capacity_and_contention(manager: CpuResourceManager) -> None:
    manager.reserve("first", LOCAL, HIGH, 0.0)
    manager.reserve("second", LOCAL, LOW, 0.0)
    full = ResourceSnapshot(LOCAL, 100.0, 100.0, 0.0)
    assert manager.snapshot(LOCAL) == full

    with pytest.raises(InsufficientCapacityError):
        manager.reserve("third", LOCAL, LOW, 0.0)
    assert manager.snapshot(LOCAL) == full
    assert manager.reserve("third", EDGE, LOW, 0.0).reservation_id == "reservation-3"


def test_release_outcomes_and_task_reuse(manager: CpuResourceManager) -> None:
    grant = manager.reserve("task", LOCAL, HIGH, 0.0)
    assert manager.release(grant.reservation_id) is ReleaseOutcome.RELEASED
    assert manager.snapshot(LOCAL) == ResourceSnapshot(LOCAL, 100.0, 0.0, 100.0)

    new_grant = manager.reserve("task", LOCAL, LOW, 1.0)
    before = manager.snapshot(LOCAL)
    assert new_grant.reservation_id != grant.reservation_id
    assert manager.release(grant.reservation_id) is ReleaseOutcome.ALREADY_RELEASED
    assert manager.release("reservation-3") is ReleaseOutcome.UNKNOWN_RESERVATION
    assert manager.snapshot(LOCAL) == before
    with pytest.raises(ValueError, match="reservation_id"):
        manager.release(None)  # type: ignore[arg-type]
    assert manager.snapshot(LOCAL) == before


@pytest.mark.parametrize("destination", [LOCAL, OTHER_LOCAL, EDGE])
def test_duplicate_active_task_does_not_mutate_any_pool(
    manager: CpuResourceManager, destination: DestinationInstance
) -> None:
    manager.reserve("task", LOCAL, HIGH, 0.0)
    destinations = (LOCAL, OTHER_LOCAL, EDGE)
    before = tuple(manager.snapshot(key) for key in destinations)
    with pytest.raises(DuplicateReservationError):
        manager.reserve("task", destination, HIGH, 0.0)
    assert tuple(manager.snapshot(key) for key in destinations) == before
    assert manager.reserve("next", EDGE, LOW, 0.0).reservation_id == "reservation-2"


def test_instances_have_independent_capacity(manager: CpuResourceManager) -> None:
    manager.reserve("a", LOCAL, HIGH, 0.0)
    manager.reserve("b", OTHER_LOCAL, MEDIUM, 0.0)
    edge_grant = manager.reserve("c", EDGE, HIGH, 0.0)
    assert manager.snapshot(LOCAL) == ResourceSnapshot(LOCAL, 100.0, 75.0, 25.0)
    assert manager.snapshot(OTHER_LOCAL) == ResourceSnapshot(OTHER_LOCAL, 80.0, 40.0, 40.0)
    assert manager.snapshot(EDGE) == ResourceSnapshot(EDGE, 200.0, 150.0, 50.0)
    manager.release(edge_grant.reservation_id)
    assert manager.snapshot(LOCAL).allocated_cpu_cycles_per_s == 75.0
    assert manager.snapshot(OTHER_LOCAL).allocated_cpu_cycles_per_s == 40.0


@pytest.mark.parametrize(
    ("kind", "instance_id"),
    [("local", "device"), (ExecutionDestination.LOCAL, 1), (ExecutionDestination.LOCAL, "  ")],
)
def test_invalid_identity(kind: ExecutionDestination, instance_id: str) -> None:
    with pytest.raises(ValueError):
        DestinationInstance(kind, instance_id)


@pytest.mark.parametrize(
    "capacity",
    [
        0,
        -1,
        math.nan,
        math.inf,
        -math.inf,
        True,
        "100",
        10**400,
        math.ulp(0.0),
        6 * math.ulp(0.0),
    ],
)
def test_invalid_or_unrepresentable_nominal_capacity(capacity: float) -> None:
    with pytest.raises(ValueError):
        CpuResourceManager({LOCAL: capacity})


def test_configuration_rejects_kind_as_instance() -> None:
    with pytest.raises(ValueError, match="DestinationInstance"):
        CpuResourceManager({ExecutionDestination.LOCAL: 100.0})  # type: ignore[dict-item]


@pytest.mark.parametrize("nominal", [4 * math.ulp(0.0), sys.float_info.max])
def test_extreme_representable_capacities(nominal: float) -> None:
    manager = CpuResourceManager({LOCAL: nominal})
    high_grant = manager.reserve("high", LOCAL, HIGH, 0.0)
    low_grant = manager.reserve("low", LOCAL, LOW, 0.0)
    assert high_grant.allocated_cpu_cycles_per_s == nominal * 0.75
    assert low_grant.allocated_cpu_cycles_per_s == nominal * 0.25 > 0
    assert manager.snapshot(LOCAL) == ResourceSnapshot(LOCAL, nominal, nominal, 0.0)
    manager.release(high_grant.reservation_id)
    manager.release(low_grant.reservation_id)
    assert manager.snapshot(LOCAL) == ResourceSnapshot(LOCAL, nominal, 0.0, nominal)


def test_unknown_destination(manager: CpuResourceManager) -> None:
    missing = DestinationInstance(ExecutionDestination.LOCAL, "missing")
    with pytest.raises(ValueError, match="unknown destination"):
        manager.snapshot(missing)
    with pytest.raises(ValueError, match="unknown destination"):
        manager.reserve("task", missing, LOW, 0.0)
    assert manager.reserve("task", LOCAL, LOW, 0.0).reservation_id == "reservation-1"


@pytest.mark.parametrize(
    ("field", "invalid"),
    [
        ("task_id", " "),
        ("task_id", 1),
        ("destination", ExecutionDestination.LOCAL),
        ("tier", "low"),
        ("reserved_at_s", -1),
        ("reserved_at_s", math.nan),
        ("reserved_at_s", math.inf),
        ("reserved_at_s", True),
    ],
)
def test_invalid_reservation_leaves_state_unchanged(
    manager: CpuResourceManager, field: str, invalid: object
) -> None:
    before = manager.snapshot(LOCAL)
    request: dict[str, object] = {
        "task_id": "task",
        "destination": LOCAL,
        "tier": LOW,
        "reserved_at_s": 0.0,
    }
    request[field] = invalid
    with pytest.raises(ValueError, match=field):
        manager.reserve(**request)  # type: ignore[arg-type]
    assert manager.snapshot(LOCAL) == before
    assert manager.reserve("task", LOCAL, LOW, 0.0).reservation_id == "reservation-1"


def test_snapshot_is_immutable_and_configuration_is_copied() -> None:
    capacities = {LOCAL: 100.0}
    manager = CpuResourceManager(capacities)
    capacities[LOCAL] = 200.0
    before = manager.snapshot(LOCAL)
    with pytest.raises(FrozenInstanceError):
        before.available_cpu_cycles_per_s = 0.0  # type: ignore[misc]
    manager.reserve("task", LOCAL, MEDIUM, 0.0)
    assert before == ResourceSnapshot(LOCAL, 100.0, 0.0, 100.0)
    assert manager.snapshot(LOCAL) == ResourceSnapshot(LOCAL, 100.0, 50.0, 50.0)


def test_repeated_mixed_cycles_are_exact_and_deterministic() -> None:
    def run() -> list[str]:
        nominal = 0.1
        manager = CpuResourceManager({LOCAL: nominal})
        ids = []
        for cycle in range(20):
            medium = manager.reserve("medium", LOCAL, MEDIUM, cycle)
            low = manager.reserve("low", LOCAL, LOW, cycle)
            before = manager.snapshot(LOCAL)
            assert before.allocated_cpu_cycles_per_s == nominal * 0.75
            assert before.available_cpu_cycles_per_s == nominal * 0.25
            with pytest.raises(InsufficientCapacityError):
                manager.reserve("high", LOCAL, HIGH, cycle)
            assert manager.snapshot(LOCAL) == before
            assert manager.release(medium.reservation_id) is ReleaseOutcome.RELEASED
            high = manager.reserve("high", LOCAL, HIGH, cycle)
            assert manager.snapshot(LOCAL) == ResourceSnapshot(LOCAL, nominal, nominal, 0.0)
            assert manager.release(low.reservation_id) is ReleaseOutcome.RELEASED
            assert manager.snapshot(LOCAL) == before
            assert manager.release(high.reservation_id) is ReleaseOutcome.RELEASED
            assert manager.snapshot(LOCAL) == ResourceSnapshot(LOCAL, nominal, 0.0, nominal)
            ids.extend([medium.reservation_id, low.reservation_id, high.reservation_id])
        assert manager.release(ids[0]) is ReleaseOutcome.ALREADY_RELEASED
        return ids

    first = run()
    assert first == run()
    assert len(set(first)) == len(first) == 60
