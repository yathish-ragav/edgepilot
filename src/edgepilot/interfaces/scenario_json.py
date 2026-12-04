"""Strict JSON v1 decoding for explicitly assigned local workloads."""

import json
import math
from decimal import Decimal, InvalidOperation
from pathlib import Path

from edgepilot.domain.models import (
    CpuAllocationTier,
    DestinationInstance,
    ExecutionDestination,
    Task,
)
from edgepilot.resource_management import CpuResourceManager
from edgepilot.simulation.local import LocalAssignment
from edgepilot.simulation.scenario import LocalScenario

SCENARIO_SCHEMA_VERSION = 1
_TASK_NUMBERS = (
    "input_data_bits",
    "output_data_bits",
    "required_cpu_cycles",
    "priority",
    "arrival_time_s",
    "deadline_time_s",
)


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    obj: dict[str, object] = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"duplicate JSON key {key!r}")
        obj[key] = value
    return obj


def _reject_constant(token: str) -> None:
    raise ValueError(f"non-finite JSON number {token!r}")


def _parse_float(token: str) -> Decimal:
    try:
        value = Decimal(token)
    except InvalidOperation as error:
        raise ValueError("invalid JSON decimal") from error
    if value != 0 and float(value) == 0:
        raise ValueError(f"JSON number {token!r} underflows to zero")
    return value


def _object(value: object, path: str, *keys: str) -> dict[str, object]:
    if not isinstance(value, dict):
        raise ValueError(f"{path} must be an object")
    missing = sorted(set(keys) - value.keys())
    unknown = sorted(value.keys() - set(keys))
    if missing or unknown:
        raise ValueError(f"{path}: missing fields {missing}; unknown fields {unknown}")
    return value


def _array(value: object, path: str) -> list[object]:
    if not isinstance(value, list):
        raise ValueError(f"{path} must be an array")
    return value


def _identifier(value: object, path: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{path} must be a non-empty string")
    return value


def _number(value: object, path: str) -> float:
    if isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
        try:
            number = float(value)
        except OverflowError as error:
            raise ValueError(f"{path} must be a finite number") from error
        if math.isfinite(number):
            return number
    raise ValueError(f"{path} must be a finite number")


def _timestamp_number(value: object, path: str, *, strict_fractional: bool = False) -> float:
    normalized = _number(value, path)
    if isinstance(value, int):
        exact = normalized == value
    elif isinstance(value, Decimal) and value == value.to_integral_value():
        exact = Decimal.from_float(normalized) == value
    else:
        exact = not strict_fractional or Decimal(str(normalized)) == value
    if not exact:
        raise ValueError(f"{path} must be exactly representable without losing timestamp precision")
    return normalized


def _destination(value: object, path: str) -> DestinationInstance:
    obj = _object(value, path, "kind", "instance_id")
    if obj["kind"] != ExecutionDestination.LOCAL:
        raise ValueError(f"{path}.kind must be 'local'; remote destinations are unsupported")
    return DestinationInstance(
        ExecutionDestination.LOCAL, _identifier(obj["instance_id"], f"{path}.instance_id")
    )


def _assignment(
    value: object, path: str, capacities: dict[DestinationInstance, float]
) -> LocalAssignment:
    obj = _object(value, path, "task_id", "device_id", *_TASK_NUMBERS, "destination", "tier")
    task_id = _identifier(obj["task_id"], f"{path}.task_id")
    device_id = _identifier(obj["device_id"], f"{path}.device_id")
    numbers = {
        field: (_timestamp_number if field.endswith("_time_s") else _number)(
            obj[field], f"{path}.{field}"
        )
        for field in _TASK_NUMBERS
    }
    try:
        task = Task(task_id=task_id, device_id=device_id, **numbers)
    except ValueError as error:
        raise ValueError(f"{path} ({task_id!r}): {error}") from error

    destination = _destination(obj["destination"], f"{path}.destination")
    if destination not in capacities:
        raise ValueError(f"{path}.destination: unknown local instance {destination.instance_id!r}")
    if destination.instance_id != task.device_id:
        raise ValueError(f"{path}.destination.instance_id must match device_id")
    try:
        tier = CpuAllocationTier(obj["tier"])
    except ValueError as error:
        raise ValueError(f"{path}.tier must be 'low', 'medium', or 'high'") from error
    return LocalAssignment(task, destination, tier)


def _decode(source: str) -> object:
    if not isinstance(source, str):
        raise ValueError("scenario source must be a string")
    try:
        return json.loads(
            source,
            object_pairs_hook=_unique_object,
            parse_constant=_reject_constant,
            parse_float=_parse_float,
        )
    except json.JSONDecodeError as error:
        raise ValueError(f"malformed JSON: {error}") from error
    except RecursionError as error:
        raise ValueError("scenario JSON is nested too deeply") from error


def parse_scenario(source: str) -> LocalScenario:
    """Decode a JSON document or raise ValueError with the invalid field."""
    obj = _object(_decode(source), "scenario", "schema_version", "scenario_id", "devices", "tasks")
    version = obj["schema_version"]
    if type(version) is not int or version != SCENARIO_SCHEMA_VERSION:
        raise ValueError(f"unsupported schema_version {version!r}; expected integer 1")
    scenario_id = _identifier(obj["scenario_id"], "scenario_id")

    capacities: dict[DestinationInstance, float] = {}
    for index, value in enumerate(_array(obj["devices"], "devices")):
        path = f"devices[{index}]"
        device = _object(value, path, "destination", "nominal_cpu_cycles_per_s")
        destination = _destination(device["destination"], f"{path}.destination")
        if destination in capacities:
            raise ValueError(f"{path}: duplicate device ID {destination.instance_id!r}")
        capacity = _number(device["nominal_cpu_cycles_per_s"], f"{path}.nominal_cpu_cycles_per_s")
        try:
            CpuResourceManager({destination: capacity})
        except ValueError as error:
            raise ValueError(f"{path}: {error}") from error
        capacities[destination] = capacity

    assignments: dict[str, LocalAssignment] = {}
    for index, value in enumerate(_array(obj["tasks"], "tasks")):
        assignment = _assignment(value, f"tasks[{index}]", capacities)
        task_id = assignment.task.task_id
        if task_id in assignments:
            raise ValueError(f"tasks[{index}]: duplicate task ID {task_id!r}")
        assignments[task_id] = assignment
    return LocalScenario(
        scenario_id, version, tuple(capacities.items()), tuple(assignments.values())
    )


def load_scenario(path: Path) -> LocalScenario:
    """Read and validate a UTF-8 JSON scenario."""
    return parse_scenario(path.read_text(encoding="utf-8"))
