"""Version 2 scenario decoding and research result encoding."""

from dataclasses import asdict

from edgepilot.domain.models import (
    CpuAllocationTier,
    DestinationInstance,
    ExecutionDestination,
    Task,
)
from edgepilot.interfaces.result_json import task_payload
from edgepilot.interfaces.scenario_json import (
    _TASK_NUMBERS,
    _array,
    _decode,
    _identifier,
    _number,
    _object,
    _timestamp_number,
)
from edgepilot.networking import LinkConfig, LinkDirection, LinkKey, StaticNetwork
from edgepilot.resource_management import CpuResourceManager
from edgepilot.simulation.execution import ExecutionAssignment
from edgepilot.simulation.research import ResearchResult, ResearchScenario


def _destination(value: object, path: str) -> DestinationInstance:
    obj = _object(value, path, "kind", "instance_id")
    return DestinationInstance(
        ExecutionDestination(obj["kind"]), _identifier(obj["instance_id"], f"{path}.instance_id")
    )


def _direction(value: object, path: str) -> LinkDirection:
    obj = _object(value, path, "rate_bits_per_s", "propagation_delay_s")
    return LinkDirection(
        _number(obj["rate_bits_per_s"], f"{path}.rate_bits_per_s"),
        _number(obj["propagation_delay_s"], f"{path}.propagation_delay_s"),
    )


def decode_research(source: str) -> ResearchScenario:
    raw = _decode(source)
    obj = _object(
        raw, "scenario", "schema_version", "scenario_id", "destinations", "links", "tasks"
    )
    if type(obj["schema_version"]) is not int or obj["schema_version"] != 2:
        raise ValueError("expected integer schema_version 2")
    capacities = {}
    for index, value in enumerate(_array(obj["destinations"], "destinations")):
        path = f"destinations[{index}]"
        item = _object(value, path, "destination", "nominal_cpu_cycles_per_s")
        destination = _destination(item["destination"], f"{path}.destination")
        if destination in capacities:
            raise ValueError(f"{path}: duplicate destination")
        capacities[destination] = _number(
            item["nominal_cpu_cycles_per_s"], f"{path}.nominal_cpu_cycles_per_s"
        )
    CpuResourceManager(capacities)
    links = []
    for index, value in enumerate(_array(obj["links"], "links")):
        path = f"links[{index}]"
        item = _object(value, path, "key", "upload", "download")
        key = _object(item["key"], f"{path}.key", "origin_device_id", "remote")
        links.append(
            LinkConfig(
                LinkKey(
                    _identifier(key["origin_device_id"], f"{path}.key.origin_device_id"),
                    _destination(key["remote"], f"{path}.key.remote"),
                ),
                _direction(item["upload"], f"{path}.upload"),
                _direction(item["download"], f"{path}.download"),
            )
        )
    StaticNetwork(capacities, links)
    workload = []
    ids: set[str] = set()
    for index, value in enumerate(_array(obj["tasks"], "tasks")):
        path = f"tasks[{index}]"
        assigned = isinstance(value, dict) and ("destination" in value or "tier" in value)
        assignment_fields = ("destination", "tier") if assigned else ()
        item = _object(value, path, "task_id", "device_id", *_TASK_NUMBERS, *assignment_fields)
        task = Task(
            _identifier(item["task_id"], f"{path}.task_id"),
            _identifier(item["device_id"], f"{path}.device_id"),
            **{
                field: (
                    _timestamp_number(item[field], f"{path}.{field}", strict_fractional=True)
                    if field.endswith("_time_s")
                    else _number(item[field], f"{path}.{field}")
                )
                for field in _TASK_NUMBERS
            },
        )
        if task.task_id in ids:
            raise ValueError(f"{path}: duplicate task ID")
        ids.add(task.task_id)
        origin = DestinationInstance(ExecutionDestination.LOCAL, task.device_id)
        if origin not in capacities:
            raise ValueError(f"{path}: unknown origin device")
        if assigned:
            destination = _destination(item["destination"], f"{path}.destination")
            if destination not in capacities or (
                destination.kind is ExecutionDestination.LOCAL and destination != origin
            ):
                raise ValueError(f"{path}: invalid assignment destination")
            workload.append(ExecutionAssignment(task, destination, CpuAllocationTier(item["tier"])))
        else:
            workload.append(task)
    if workload and any(type(entry) is not type(workload[0]) for entry in workload):
        raise ValueError("tasks must be either all explicitly assigned or all unassigned")
    return ResearchScenario(
        _identifier(obj["scenario_id"], "scenario_id"),
        tuple(capacities.items()),
        tuple(links),
        tuple(workload),
    )


def _task_payload(entry: Task | ExecutionAssignment) -> dict[str, object]:
    task = entry.task if isinstance(entry, ExecutionAssignment) else entry
    payload = task_payload(task)
    if isinstance(entry, ExecutionAssignment):
        payload.update(destination=asdict(entry.destination), tier=entry.tier)
    return payload


def scenario_payload(scenario: ResearchScenario) -> dict[str, object]:
    return {
        "schema_version": 2,
        "scenario_id": scenario.scenario_id,
        "destinations": [
            {"destination": asdict(destination), "nominal_cpu_cycles_per_s": capacity}
            for destination, capacity in scenario.capacities
        ],
        "links": [asdict(link) for link in scenario.links],
        "tasks": [_task_payload(entry) for entry in scenario.workload],
    }


def result_payload(result: ResearchResult) -> dict[str, object]:
    tasks = []
    for task in result.tasks:
        snapshot = asdict(task)
        snapshot["task_id"] = task.assignment.task.task_id
        if not task.assignment_selected:
            snapshot["assignment"] = None
        tasks.append(snapshot)
    return {
        "schema_version": 2,
        "tasks": tasks,
        "resources": [asdict(resource) for resource in result.resources],
        "metrics": asdict(result.metrics),
    }
