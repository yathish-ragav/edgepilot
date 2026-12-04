import pytest

from edgepilot.domain.models import (
    CpuAllocationTier,
    DestinationInstance,
    ExecutionDestination,
    Task,
)
from edgepilot.evaluation.energy import EnergyBreakdown, PowerConfig, energy_metrics, task_energy
from edgepilot.networking import LinkConfig, LinkDirection, LinkKey
from edgepilot.simulation.execution import DeadlineOutcome, ExecutionAssignment
from edgepilot.simulation.research import ResearchScenario, run_research

LOCAL = DestinationInstance(ExecutionDestination.LOCAL, "a")
EDGE = DestinationInstance(ExecutionDestination.EDGE, "edge")
CLOUD = DestinationInstance(ExecutionDestination.CLOUD, "cloud")
CAPACITIES = ((LOCAL, 100), (EDGE, 200), (CLOUD, 400))
LINKS = (
    LinkConfig(LinkKey("a", EDGE), LinkDirection(80, 1), LinkDirection(40, 0)),
    LinkConfig(LinkKey("a", CLOUD), LinkDirection(40, 1), LinkDirection(20, 1)),
)
POWER = PowerConfig(4, 20, 40, 2, 3)


def job(
    name: str,
    destination: DestinationInstance,
    deadline: float = 30,
    input_bits: int = 80,
    output_bits: int = 40,
    tier: CpuAllocationTier = CpuAllocationTier.MEDIUM,
) -> ExecutionAssignment:
    return ExecutionAssignment(
        Task(name, "a", input_bits, output_bits, 100, 0, 0, deadline), destination, tier
    )


def test_energy_and_denominators_for_local_remote_late_and_expired() -> None:
    result = run_research(
        ResearchScenario(
            "energy",
            CAPACITIES,
            LINKS,
            (
                job("local", LOCAL),
                job("edge", EDGE),
                job("cloud", CLOUD, 4),
                job("partial", EDGE, 1.5),
                job("exactly-at-upload", EDGE, 2),
            ),
        )
    )
    assert [task_energy(task, POWER) for task in result.tasks] == [
        EnergyBreakdown(4, 0, 0, 0),
        EnergyBreakdown(0, 4, 3, 10),
        EnergyBreakdown(0, 6, 9, 10),
        EnergyBreakdown(0, 3, 0, 0),
        EnergyBreakdown(0, 4, 0, 0),
    ]
    assert result.tasks[2].deadline_outcome is DeadlineOutcome.MISSED
    assert result.tasks[3].upload_completion_time_s is None
    assert result.tasks[4].upload_completion_time_s == 2
    energy = energy_metrics(result, POWER)
    assert energy.breakdown == EnergyBreakdown(4, 17, 12, 20)
    assert energy.device_j == 33
    assert energy.total_j == 53
    assert energy.mean_j_per_submitted == 53 / 5
    assert energy.j_per_completed == 53 / 3
    assert energy.j_per_on_time_completed == 53 / 2


@pytest.mark.parametrize("tier", list(CpuAllocationTier))
def test_zero_length_transfers_and_linear_tier_power(tier: CpuAllocationTier) -> None:
    link = LinkConfig(LinkKey("a", EDGE), LinkDirection(80, 0), LinkDirection(40, 0))
    result = run_research(
        ResearchScenario("zero", CAPACITIES, (link,), (job("zero", EDGE, 30, 0, 0, tier),))
    )
    energy = energy_metrics(result, POWER)
    assert energy.device_j == 0
    assert energy.total_j == pytest.approx(10)


def test_queue_expiry_and_rejection_do_not_add_unstarted_stages() -> None:
    result = run_research(
        ResearchScenario(
            "queue",
            CAPACITIES,
            LINKS[:1],
            (
                job("running", EDGE, tier=CpuAllocationTier.HIGH),
                job("waiting", EDGE, 2.25),
                job("no-route", CLOUD),
            ),
        )
    )
    assert result.tasks[1].compute_queue_entry_time_s == 2
    assert result.tasks[1].execution_start_time_s is None
    assert task_energy(result.tasks[1], POWER) == EnergyBreakdown(0, 4, 0, 0)
    assert task_energy(result.tasks[2], POWER).total_j == 0


def test_undefined_energy_ratios() -> None:
    empty = energy_metrics(run_research(ResearchScenario("empty", CAPACITIES, LINKS, ())), POWER)
    assert empty.total_j == 0
    assert (
        empty.mean_j_per_submitted is empty.j_per_completed is empty.j_per_on_time_completed is None
    )
    result = run_research(
        ResearchScenario(
            "partial",
            CAPACITIES,
            LINKS,
            (job("partial", EDGE, 1.5),),
        )
    )
    energy = energy_metrics(result, POWER)
    assert energy.mean_j_per_submitted == 3
    assert energy.j_per_completed is energy.j_per_on_time_completed is None


@pytest.mark.parametrize("invalid", [-1, float("nan"), float("inf"), True, "1", 10**400])
def test_power_validation(invalid: float) -> None:
    with pytest.raises(ValueError, match="device_transmit_w must be finite and nonnegative"):
        PowerConfig(device_transmit_w=invalid)


def test_unrepresentable_energy_rejected() -> None:
    result = run_research(ResearchScenario("large", CAPACITIES, LINKS, (job("cloud", CLOUD),)))
    with pytest.raises(ValueError, match="energy"):
        energy_metrics(result, PowerConfig(device_transmit_w=1e308))
