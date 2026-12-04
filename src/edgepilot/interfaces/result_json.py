"""Deterministic v1 result serialization and atomic file publication."""

import json
from dataclasses import asdict
from pathlib import Path
from tempfile import NamedTemporaryFile

from edgepilot.simulation.scenario import SimulationResult

RESULT_SCHEMA_VERSION = 1


def serialize_result(result: SimulationResult) -> str:
    """Encode a simulation result as standard JSON, rejecting non-finite values."""
    scenario = result.scenario
    payload = {
        "schema_version": RESULT_SCHEMA_VERSION,
        "scenario": {
            "schema_version": scenario.schema_version,
            "scenario_id": scenario.scenario_id,
            "devices": [
                {"destination": asdict(destination), "nominal_cpu_cycles_per_s": capacity}
                for destination, capacity in scenario.capacities
            ],
            "tasks": [
                {
                    **asdict(assignment.task),
                    "destination": asdict(assignment.destination),
                    "tier": assignment.tier,
                }
                for assignment in scenario.assignments
            ],
        },
        "tasks": [asdict(task) for task in result.tasks],
        "metrics": asdict(result.metrics),
        "resources": [asdict(resource) for resource in result.resources],
    }
    return json.dumps(payload, indent=2, allow_nan=False) + "\n"


def write_result(path: Path, result: SimulationResult) -> None:
    """Replace the destination only after a complete write in the same directory."""
    payload = serialize_result(result)
    temporary_path = None
    try:
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="\n", dir=path.parent, delete=False
        ) as temporary:
            temporary_path = Path(temporary.name)
            temporary.write(payload)
        temporary_path.replace(path)
        temporary_path = None
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
