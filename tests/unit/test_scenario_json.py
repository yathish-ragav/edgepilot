import json

import pytest

from edgepilot.domain.models import CpuAllocationTier, DestinationInstance, ExecutionDestination
from edgepilot.interfaces.scenario_json import parse_scenario


def scenario_data() -> dict:
    destination = {"kind": "local", "instance_id": "a"}
    return {
        "schema_version": 1,
        "scenario_id": "example",
        "devices": [{"destination": destination.copy(), "nominal_cpu_cycles_per_s": 100}],
        "tasks": [
            {
                "task_id": "t",
                "device_id": "a",
                "input_data_bits": 0,
                "output_data_bits": 1,
                "required_cpu_cycles": 20,
                "priority": 0,
                "arrival_time_s": 1,
                "deadline_time_s": 3,
                "destination": destination.copy(),
                "tier": "medium",
            }
        ],
    }


def test_valid_scenario() -> None:
    scenario = parse_scenario(json.dumps(scenario_data()))
    local = DestinationInstance(ExecutionDestination.LOCAL, "a")
    assert (scenario.schema_version, scenario.scenario_id, scenario.capacities) == (
        1,
        "example",
        ((local, 100),),
    )
    (assignment,) = scenario.assignments
    assert assignment.destination == local
    assert assignment.tier is CpuAllocationTier.MEDIUM
    assert assignment.task.deadline_time_s == 3


@pytest.mark.parametrize(
    ("source", "message"),
    [
        ("{", "malformed JSON"),
        ('{"nested": {"id": 1, "id": 2}}', "duplicate JSON key 'id'"),
        ('{"x": NaN}', "non-finite"),
        ('{"x": Infinity}', "non-finite"),
        ('{"x": -Infinity}', "non-finite"),
        ('{"x": -1e-999}', "underflows to zero"),
        ("[" * 1500 + "]" * 1500, "nested too deeply"),
        ("[]", "scenario must be an object"),
    ],
)
def test_bad_json(source: str, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        parse_scenario(source)


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("schema_version", 2, "unsupported schema_version"),
        ("schema_version", True, "unsupported schema_version"),
        ("schema_version", 1.0, "unsupported schema_version"),
        ("scenario_id", " ", "scenario_id must be a non-empty string"),
        ("devices", {}, "devices must be an array"),
        ("tasks", None, "tasks must be an array"),
        ("extra", 0, "unknown fields.*extra"),
    ],
)
def test_invalid_root(field: str, value: object, message: str) -> None:
    data = scenario_data()
    data[field] = value
    with pytest.raises(ValueError, match=message):
        parse_scenario(json.dumps(data))


def test_missing_and_unknown_nested_fields() -> None:
    data = scenario_data()
    data["tasks"][0]["deadline"] = data["tasks"][0].pop("deadline_time_s")
    with pytest.raises(ValueError, match=r"tasks\[0\].*missing fields.*deadline_time_s.*unknown"):
        parse_scenario(json.dumps(data))


@pytest.mark.parametrize("array", ["tasks", "devices"])
def test_duplicate_ids(array: str) -> None:
    data = scenario_data()
    data[array].append(data[array][0])
    with pytest.raises(ValueError, match="duplicate .* ID"):
        parse_scenario(json.dumps(data))


@pytest.mark.parametrize("value", [True, False, "100", None, 10**400, 0, -2, 5e-324])
def test_invalid_capacity(value: object) -> None:
    data = scenario_data()
    data["devices"][0]["nominal_cpu_cycles_per_s"] = value
    with pytest.raises(ValueError, match=r"devices\[0\]"):
        parse_scenario(json.dumps(data))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("arrival_time_s", True),
        ("arrival_time_s", -1),
        ("deadline_time_s", 1),
        ("device_id", 1),
        ("input_data_bits", -1),
        ("output_data_bits", "1"),
        ("required_cpu_cycles", 0),
        ("priority", False),
        ("tier", "full"),
        ("tier", []),
        ("destination", {"kind": "edge", "instance_id": "a"}),
        ("destination", {"kind": "local", "instance_id": "unknown"}),
    ],
)
def test_invalid_task_fields(field: str, value: object) -> None:
    data = scenario_data()
    data["tasks"][0][field] = value
    with pytest.raises(ValueError, match=r"tasks\[0\].*" + field):
        parse_scenario(json.dumps(data))


def test_overflowing_json_float() -> None:
    source = json.dumps(scenario_data()).replace('"arrival_time_s": 1', '"arrival_time_s": 1e999')
    with pytest.raises(ValueError, match="arrival_time_s must be a finite number"):
        parse_scenario(source)


def test_local_destination_must_be_origin() -> None:
    data = scenario_data()
    data["tasks"][0]["device_id"] = "b"
    with pytest.raises(ValueError, match="must match device_id"):
        parse_scenario(json.dumps(data))


def test_empty_scenario() -> None:
    scenario = parse_scenario('{"schema_version":1,"scenario_id":"empty","devices":[],"tasks":[]}')
    assert scenario.capacities == scenario.assignments == ()
