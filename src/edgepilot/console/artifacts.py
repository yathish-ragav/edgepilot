"""Read-only, bounded projections of an operator-provided EP-015 study."""

import hashlib
import json
import re
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from edgepilot.baselines.policies import Baseline
from edgepilot.console.config import Checkpoint

POLICIES = (*tuple(policy.value for policy in Baseline), "reference_dqn", "optimized_dqn")
METRICS = (
    "completion_rate",
    "deadline_miss_rate",
    "mean_end_to_end_latency_s",
    "p95_end_to_end_latency_s",
    "throughput_tasks_per_s",
    "device_j",
    "total_j",
    "mean_j_per_submitted",
    "j_per_completed",
    "j_per_on_time_completed",
    "device_compute_j",
    "device_upload_j",
    "device_download_j",
    "remote_compute_j",
)


class ArtifactValue(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)


class Statistic(ArtifactValue):
    mean: float | None
    sample_sd: float | None
    n: int = Field(ge=0)


class TrainingPoint(ArtifactValue):
    seed: int
    reward: float
    mean_loss: float | None
    epsilon_end: float = Field(ge=0, le=1)


class ValidationMetrics(ArtifactValue):
    completion_rate: float | None
    deadline_miss_rate: float | None


class ValidationPoint(ArtifactValue):
    seed: int
    reward: float
    metrics: ValidationMetrics


class ModelIdentity(BaseModel):
    candidate: str = Field(pattern=r"^[a-z0-9-]{1,60}$")
    learner_seed: int = Field(ge=0, le=2**32 - 1)
    checkpoint_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")


def _bytes(root: Path, name: str, limit: int) -> bytes:
    root = root.resolve()
    path = (root / name).resolve(strict=True)
    if path.parent != root or not path.is_file():
        raise ValueError("Artifact must be a regular in-directory file")
    with path.open("rb") as file:
        content = file.read(limit + 1)
    if len(content) > limit:
        raise ValueError("Artifact exceeds the read limit")
    return content


def _read(root: Path, name: str, limit: int, pins: dict[str, str] | None) -> tuple[dict, str]:
    content = _bytes(root, name, limit)
    digest = hashlib.sha256(content).hexdigest()
    if pins is not None and pins.get(name) != digest:
        raise ValueError("Artifact does not match release manifest")
    data = json.loads(content, parse_constant=_invalid_constant)
    if not isinstance(data, dict) or type(data.get("schema_version")) is not int:
        raise ValueError("Invalid artifact schema")
    if data["schema_version"] != 1:
        raise ValueError("Unsupported study artifact version")
    return data, digest


def release_manifest(root: Path, sha256: str) -> dict[str, str]:
    manifest, _ = _read(root, "release-manifest.json", 64 * 1024, {"release-manifest.json": sha256})
    if manifest["release"] != "v1.0.0" or manifest["study"] != "EP-015":
        raise ValueError("Unexpected release or study identity")
    files = manifest["sha256"]
    if (
        not isinstance(files, dict)
        or not files
        or any(
            not re.fullmatch(r"[a-z0-9-]+\.(json|pt)", name)
            or not isinstance(digest, str)
            or not re.fullmatch(r"[a-f0-9]{64}", digest)
            for name, digest in files.items()
        )
    ):
        raise ValueError("Invalid release file inventory")
    return files


def release_checkpoint(
    root: Path, candidate: str, models: dict[str, ModelIdentity], pins: dict[str, str]
) -> Checkpoint:
    name = f"{candidate}-17"
    identity = models[name]
    filename = f"{name}.pt"
    content = _bytes(root, filename, 16 * 1024**2)
    if pins.get(filename) != identity.checkpoint_sha256 or (
        hashlib.sha256(content).hexdigest() != identity.checkpoint_sha256
    ):
        raise ValueError("Checkpoint differs from manifest or frozen selection")
    return Checkpoint(root / filename, identity.checkpoint_sha256)


def _invalid_constant(token: str) -> None:
    raise ValueError(f"Invalid artifact number {token}")


def _summary(document: dict) -> dict[str, dict]:
    if set(document) != set(POLICIES):
        raise ValueError("Expected six distinct EP-015 policy identities")
    return {
        policy: {
            metric: Statistic.model_validate(
                document[policy]["workload_seed_statistics"][metric]
            ).model_dump()
            for metric in METRICS
        }
        for policy in POLICIES
    }


def study(root: Path, pins: dict[str, str] | None = None) -> tuple[dict, dict[str, ModelIdentity]]:
    protocol, protocol_hash = _read(root, "protocol.json", 1024**2, pins)
    selection, selection_hash = _read(root, "selection.json", 2 * 1024**2, pins)
    final, final_hash = _read(root, "final.json", 32 * 1024**2, pins)
    if (
        selection["protocol_sha256"] != protocol_hash
        or final["protocol_sha256"] != protocol_hash
        or final["selection_sha256"] != selection_hash
        or final["protocol"] != protocol
        or final["selection"] != selection
    ):
        raise ValueError("EP-015 export lineage does not match")
    models = {}
    for model in selection["models"]:
        identity = ModelIdentity.model_validate(model)
        if identity.candidate in (protocol["reference"], selection["selected"]):
            name = f"{identity.candidate}-{identity.learner_seed}"
            if name in models or model["training_report"] != f"{name}.json":
                raise ValueError("Invalid training report identity")
            models[name] = identity
    if protocol["reference"] == selection["selected"] or {
        (model.candidate, model.learner_seed) for model in models.values()
    } != {
        (candidate, seed)
        for candidate in (protocol["reference"], selection["selected"])
        for seed in protocol["learner_seeds"]
    }:
        raise ValueError("Missing reference or optimized identities")
    if len(final["runs"]) != len(protocol["final_seeds"]) * len(protocol["profiles"]) * (
        len(tuple(Baseline)) + len(models)
    ):
        raise ValueError("Unexpected number of final study runs")
    return {
        "schema_version": 1,
        "final_sha256": final_hash,
        "protocol_sha256": protocol_hash,
        "selection_sha256": selection_hash,
        "summary": _summary(final["summary"]),
        "conditions": {key: _summary(value) for key, value in final["conditions"].items()},
        "power_w": protocol["power"],
        "provenance": protocol["provenance"],
        "aggregation": protocol["aggregation"],
        "final_seeds": protocol["final_seeds"],
        "tasks_per_workload": protocol["tasks_per_workload"],
        "run_count": len(final["runs"]),
        "reference": protocol["reference"],
        "optimized": selection["selected"],
        "models": {name: identity.model_dump() for name, identity in models.items()},
    }, models


def training(root: Path, identity: ModelIdentity, pins: dict[str, str] | None = None) -> dict:
    name = f"{identity.candidate}-{identity.learner_seed}"
    if not re.fullmatch(r"[a-z0-9-]+", name):
        raise ValueError("Invalid training report ID")
    report, digest = _read(root, f"{name}.json", 8 * 1024**2, pins)
    if ModelIdentity.model_validate(report) != identity:
        raise ValueError("Training report identity differs from frozen selection")
    return {
        "schema_version": 1,
        **identity.model_dump(),
        "report_sha256": digest,
        "configuration": report["configuration"],
        "provenance": report["provenance"],
        "wall_seconds": report["wall_seconds"],
        "environment_steps": report["environment_steps"],
        "optimizer_updates": report["optimizer_updates"],
        **{
            phase: [
                ValidationPoint.model_validate(row).model_dump() for row in report.get(phase, [])
            ]
            for phase in ("validation_before", "validation_after")
        },
        "episodes": [
            TrainingPoint.model_validate(episode).model_dump() for episode in report["episodes"]
        ],
    }
