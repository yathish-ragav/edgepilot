"""Version 1 console request and response models."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from edgepilot.domain.models import CpuAllocationTier, ExecutionDestination, TaskStatus
from edgepilot.evaluation.energy import EnergyMetrics, PowerConfig
from edgepilot.evaluation.research_metrics import ResearchMetrics
from edgepilot.evaluation.workloads import Conditions, WorkloadKind
from edgepilot.resource_management import ResourceSnapshot
from edgepilot.simulation.execution import DeadlineOutcome, ExecutionAssignment
from edgepilot.simulation.feasibility import FeasibilityEstimate

Policy = Literal[
    "explicit",
    "local-only",
    "edge-only",
    "cloud-only",
    "earliest-delivery",
    "reference_dqn",
    "optimized_dqn",
]
Status = Literal["queued", "running", "completed", "failed"]
Identifier = Annotated[
    str, StringConstraints(min_length=1, max_length=100, pattern=r"^[^\x00-\x1f\x7f]+$")
]
Number = Annotated[float, Field(strict=True, ge=0, le=1e15, allow_inf_nan=False)]
Seed = Annotated[int, Field(strict=True, ge=0, le=2**32 - 1)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Destination(Input):
    kind: ExecutionDestination
    instance_id: Identifier


class Capacity(Input):
    destination: Destination
    nominal_cpu_cycles_per_s: Number


class Direction(Input):
    rate_bits_per_s: Number
    propagation_delay_s: Number


class LinkKey(Input):
    origin_device_id: Identifier
    remote: Destination


class Link(Input):
    key: LinkKey
    upload: Direction
    download: Direction


class Task(Input):
    task_id: Identifier
    device_id: Identifier
    input_data_bits: Number
    output_data_bits: Number
    required_cpu_cycles: Number
    priority: Number
    arrival_time_s: Number
    deadline_time_s: Number
    destination: Destination | None = None
    tier: CpuAllocationTier | None = None


class Scenario(Input):
    schema_version: Literal[2]
    scenario_id: Identifier
    destinations: Annotated[list[Capacity], Field(min_length=1, max_length=16)]
    links: Annotated[list[Link], Field(max_length=64)]
    tasks: Annotated[list[Task], Field(min_length=1, max_length=256)]


class Generator(Input):
    workload: WorkloadKind
    conditions: Conditions
    seed: Seed
    task_count: Annotated[int, Field(strict=True, ge=1, le=256)]


class RunRequest(Input):
    policy: Policy
    source: Scenario | Generator
    inference_seed: Seed = 0


class DemoGenerator(Generator):
    task_count: Annotated[int, Field(strict=True, ge=1, le=32)]


class DemoRequest(RunRequest):
    policy: Literal[
        "local-only",
        "edge-only",
        "cloud-only",
        "earliest-delivery",
        "reference_dqn",
        "optimized_dqn",
    ]
    source: DemoGenerator


class EffectiveScenario(BaseModel):
    scenario: Scenario
    generator: Generator | None


class ErrorInfo(BaseModel):
    code: str
    message: str


class ErrorEnvelope(BaseModel):
    error: ErrorInfo


class PolicyInfo(BaseModel):
    name: Policy
    available: bool
    configuration: dict[str, object]
    reason: str | None = None


class RunInfo(BaseModel):
    id: UUID
    status: Status
    policy: Policy
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    wall_seconds: float | None
    error: ErrorInfo | None


class TaskSnapshot(BaseModel):
    task_id: str
    assignment: ExecutionAssignment | None
    assignment_selected: bool
    status: TaskStatus
    deadline_outcome: DeadlineOutcome
    compute_queue_entry_time_s: float | None
    execution_start_time_s: float | None
    terminal_time_s: float
    reservation_id: str | None
    allocated_cpu_cycles_per_s: float | None
    failure_reason: str | None
    upload_start_time_s: float | None
    upload_completion_time_s: float | None
    compute_completion_time_s: float | None
    download_start_time_s: float | None
    download_completion_time_s: float | None
    upload_token: int | None
    download_token: int | None
    admission_estimate: FeasibilityEstimate | None
    dispatch_estimate: FeasibilityEstimate | None


class SimulationResult(BaseModel):
    schema_version: Literal[2]
    tasks: list[TaskSnapshot]
    resources: list[ResourceSnapshot]
    metrics: ResearchMetrics


class RunResult(BaseModel):
    schema_version: Literal[1] = 1
    run: RunInfo
    scenario: Scenario
    policy_configuration: dict[str, object]
    provenance: dict[str, object]
    simulation: SimulationResult
    energy: EnergyMetrics
    power_w: PowerConfig


class RunDetail(BaseModel):
    run: RunInfo
    scenario: Scenario
    policy_configuration: dict[str, object]
    provenance: dict[str, object]
