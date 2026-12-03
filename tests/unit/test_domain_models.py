import pytest

from edgepilot.domain.models import (
    CpuAllocationTier,
    ExecutionDestination,
    ResourceReservation,
    Task,
)


def make_task(**overrides: object) -> Task:
    values: dict[str, object] = {
        "task_id": "task-001",
        "device_id": "device-001",
        "input_data_bits": 8_000_000,
        "output_data_bits": 800_000,
        "required_cpu_cycles": 2_000_000_000,
        "priority": 1.0,
        "arrival_time_s": 0.0,
        "deadline_time_s": 5.0,
    }
    values.update(overrides)
    return Task(**values)  # type: ignore[arg-type]


def test_task_accepts_valid_attributes() -> None:
    task = make_task()

    assert task.task_id == "task-001"
    assert task.required_cpu_cycles == 2_000_000_000
    assert task.deadline_time_s == 5.0


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("task_id", ""),
        ("device_id", ""),
        ("input_data_bits", -1),
        ("output_data_bits", -1),
        ("required_cpu_cycles", 0),
        ("required_cpu_cycles", -1),
        ("priority", -1),
        ("arrival_time_s", -1),
        ("deadline_time_s", 0),
    ],
)
def test_task_rejects_invalid_attributes(field: str, value: object) -> None:
    with pytest.raises(ValueError):
        make_task(**{field: value})


def test_task_rejects_deadline_not_after_arrival() -> None:
    with pytest.raises(ValueError, match="deadline_time_s"):
        make_task(arrival_time_s=5.0, deadline_time_s=5.0)


@pytest.mark.parametrize(
    ("tier", "expected_fraction"),
    [
        (CpuAllocationTier.LOW, 0.25),
        (CpuAllocationTier.MEDIUM, 0.50),
        (CpuAllocationTier.HIGH, 0.75),
    ],
)
def test_cpu_allocation_tier_fraction(
    tier: CpuAllocationTier,
    expected_fraction: float,
) -> None:
    assert tier.fraction == expected_fraction


def test_execution_destinations_are_explicit() -> None:
    assert ExecutionDestination.LOCAL.value == "local"
    assert ExecutionDestination.EDGE.value == "edge"
    assert ExecutionDestination.CLOUD.value == "cloud"


def test_resource_reservation_accepts_valid_values() -> None:
    reservation = ResourceReservation(
        reservation_id="reservation-001",
        task_id="task-001",
        destination=ExecutionDestination.EDGE,
        allocated_cpu_cycles_per_s=1_000_000_000,
        reserved_at_s=2.0,
    )

    assert reservation.destination is ExecutionDestination.EDGE
    assert reservation.allocated_cpu_cycles_per_s == 1_000_000_000


def test_resource_reservation_rejects_non_positive_capacity() -> None:
    with pytest.raises(ValueError, match="must be positive"):
        ResourceReservation(
            reservation_id="reservation-001",
            task_id="task-001",
            destination=ExecutionDestination.EDGE,
            allocated_cpu_cycles_per_s=0,
            reserved_at_s=2.0,
        )
