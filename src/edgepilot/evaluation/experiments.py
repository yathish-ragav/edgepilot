"""Paired comparisons and source provenance."""

import hashlib
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

from edgepilot.baselines.policies import Baseline
from edgepilot.evaluation.workloads import Conditions, WorkloadKind, generate_scenario
from edgepilot.simulation.research import ResearchResult, ResearchScenario, run_research


@dataclass(frozen=True, slots=True)
class Provenance:
    source_revision: str
    dirty_tree: bool
    simulator_source_sha256: str
    python_version: str


def source_provenance() -> Provenance:
    package = Path(__file__).resolve().parents[1]

    def git(*args: str) -> str:
        return subprocess.run(
            ("git", "-C", str(package), *args), check=True, capture_output=True, text=True
        ).stdout.strip()

    try:
        root = Path(git("rev-parse", "--show-toplevel")).resolve()
        if package != root / "src" / "edgepilot":
            raise ValueError("comparison provenance requires the checkout's source package")
        revision = git("rev-parse", "HEAD")
        dirty = bool(git("status", "--porcelain", "--untracked-files=normal"))
    except (OSError, subprocess.CalledProcessError) as error:
        raise ValueError("comparison provenance requires a Git source checkout") from error

    digest = hashlib.sha256()
    for path in sorted(package.rglob("*.py")):
        digest.update(path.relative_to(package).as_posix().encode())
        digest.update(b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return Provenance(revision, dirty, digest.hexdigest(), sys.version.split()[0])


@dataclass(frozen=True, slots=True)
class PairedRun:
    seed: int
    scenario: ResearchScenario
    results: tuple[tuple[Baseline, ResearchResult], ...]


def compare(
    workload: WorkloadKind, conditions: Conditions, seeds: tuple[int, ...], task_count: int
) -> tuple[PairedRun, ...]:
    if not seeds or len(set(seeds)) != len(seeds):
        raise ValueError("provide one or more distinct seeds")
    pairs = []
    for seed in seeds:
        scenario = generate_scenario(workload, conditions, seed, task_count)
        results = tuple((policy, run_research(scenario, policy)) for policy in Baseline)
        pairs.append(PairedRun(seed, scenario, results))
    return tuple(pairs)


def policy_config(policy: Baseline) -> dict[str, object]:
    if policy is Baseline.EARLIEST_DELIVERY:
        return {
            "name": policy,
            "objective": "minimum_predicted_delivery_time",
            "tie_break": ["destination_order", "low", "medium", "high"],
            "when_no_delivery_is_predicted": "first_valid_candidate",
        }
    return {"name": policy, "tier": "medium", "destination_selection": "first_configured_of_kind"}


def provenance_payload(provenance: Provenance) -> dict[str, object]:
    return asdict(provenance)
