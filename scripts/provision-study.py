"""Copy the approved EP-015 release files into a new deployment directory."""

import argparse
import hashlib
import json
from pathlib import Path

MANIFEST = Path(__file__).resolve().parents[1] / "release" / "ep-015-manifest.json"


def provision(source: Path, destination: Path) -> None:
    manifest = MANIFEST.read_bytes()
    files = json.loads(manifest)["sha256"]
    content = {}
    source = source.resolve(strict=True)
    for name, digest in files.items():
        path = (source / name).resolve(strict=True)
        if path.parent != source or not path.is_file():
            raise ValueError(f"Expected a regular in-directory artifact for {name}")
        with path.open("rb") as artifact:
            data = artifact.read(32 * 1024**2 + 1)
        if len(data) > 32 * 1024**2 or hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"Artifact digest or size does not match for {name}")
        content[name] = data
    destination.mkdir()
    for name, data in content.items():
        (destination / name).write_bytes(data)
    (destination / "release-manifest.json").write_bytes(manifest)
    print(f"EDGEPILOT_MANIFEST_SHA256={hashlib.sha256(manifest).hexdigest()}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path, help="New ep-015 directory in the mount root")
    args = parser.parse_args()
    provision(args.source, args.destination)
