"""Verify the approved EP-015 archive and launch the Railway console."""

import argparse
import hashlib
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

MANIFEST = Path(__file__).resolve().parents[1] / "release" / "ep-015-manifest.json"
MANIFEST_SHA256 = "6fc2806b002f618b9eb2d53ee85ccd4ef18d3eecd6b686213cb19944a3ebaf39"
ARCHIVE_SHA256 = "1c60238f721031556e847e2f7308079699cd1b23a3af7b7ffff2386d663a1b8b"
ARCHIVE_LIMIT = 4 * 1024**2
FILE_LIMIT = 32 * 1024**2


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("Artifact source must serve the object without redirects")


def download(url: str, bearer: str | None) -> bytes:
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.fragment:
        raise ValueError("Use a direct HTTPS artifact URL")
    headers = {"Authorization": f"Bearer {bearer}"} if bearer else {}
    with build_opener(NoRedirect).open(Request(url, headers=headers), timeout=10) as response:
        return response.read(ARCHIVE_LIMIT + 1)


def verify_members(data: bytes, inventory: dict[str, str]) -> dict[str, bytes]:
    content = {}
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        for member in archive:
            name = member.name
            if (
                name not in inventory
                or name in content
                or member.type not in (tarfile.REGTYPE, tarfile.AREGTYPE)
                or not 0 <= member.size <= FILE_LIMIT
            ):
                raise ValueError("Unexpected, duplicate or unsafe archive member")
            stream = archive.extractfile(member)
            if stream is None:
                raise ValueError("Missing member bytes")
            with stream:
                payload = stream.read(FILE_LIMIT + 1)
            if (
                len(payload) != member.size
                or hashlib.sha256(payload).hexdigest() != inventory[name]
            ):
                raise ValueError("Artifact digest or size mismatch")
            content[name] = payload
    if content.keys() != inventory.keys():
        raise ValueError("Incomplete archive")
    return content


def provision(data: bytes, destination: Path) -> None:
    manifest = MANIFEST.read_bytes()
    if hashlib.sha256(manifest).hexdigest() != MANIFEST_SHA256:
        raise ValueError("Release manifest pin mismatch")
    if len(data) > ARCHIVE_LIMIT or hashlib.sha256(data).hexdigest() != ARCHIVE_SHA256:
        raise ValueError("Release archive pin mismatch")
    content = verify_members(data, json.loads(manifest)["sha256"])
    destination.mkdir(mode=0o700)
    for name, payload in {**content, "release-manifest.json": manifest}.items():
        path = destination / name
        path.write_bytes(payload)
        path.chmod(0o400)


def launch() -> None:
    if not os.getenv("EDGEPILOT_DATABASE_URL"):
        raise ValueError("Set the cloud database URL")
    # A separate process bounds DNS and slow HTTPS responses, with sanitized stderr.
    area = Path(tempfile.mkdtemp(prefix="edgepilot-study-"))
    root = area / "ep-015"
    completed = subprocess.run(
        [sys.executable, __file__, "fetch", str(root)],
        timeout=40,
        check=False,
    )
    if completed.returncode:
        raise ValueError("EP-015 provisioning failed")
    os.environ["EDGEPILOT_ARTIFACT_DIR"] = str(root)
    os.environ["EDGEPILOT_MANIFEST_SHA256"] = MANIFEST_SHA256
    os.environ.pop("EDGEPILOT_ARCHIVE_URL", None)
    os.environ.pop("EDGEPILOT_ARCHIVE_BEARER", None)
    os.environ["EDGEPILOT_SOURCE_REVISION"] = os.getenv("RAILWAY_GIT_COMMIT_SHA", "")
    from edgepilot.console.config import Settings

    if not Settings.from_env().demo:
        raise ValueError("Required cloud boundary is unavailable")
    os.execvp(
        "uvicorn",
        [
            "uvicorn",
            "edgepilot.console.api:create_app",
            "--factory",
            "--host",
            os.getenv("EDGEPILOT_LISTEN_HOST", "0.0.0.0"),
            "--port",
            str(int(os.getenv("PORT", "8000"))),
            "--workers",
            "1",
            "--no-proxy-headers",
            "--no-access-log",
            "--limit-concurrency",
            "32",
            "--timeout-keep-alive",
            "3",
            "--timeout-graceful-shutdown",
            "15",
        ],
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    local = commands.add_parser("verify")
    local.add_argument("archive", type=Path)
    local.add_argument("destination", type=Path)
    fetch = commands.add_parser("fetch")
    fetch.add_argument("destination", type=Path)
    commands.add_parser("serve")
    commands.add_parser("migrate")
    args = parser.parse_args()
    try:
        if args.command == "serve":
            launch()
        elif args.command == "migrate":
            from alembic import command
            from alembic.config import Config

            if not os.getenv("EDGEPILOT_DATABASE_URL"):
                raise ValueError("Set the cloud database URL")
            command.upgrade(Config("alembic.ini"), "head")
        elif args.command == "fetch":
            provision(
                download(
                    os.environ["EDGEPILOT_ARCHIVE_URL"], os.getenv("EDGEPILOT_ARCHIVE_BEARER")
                ),
                args.destination,
            )
        else:
            with args.archive.open("rb") as archive:
                provision(archive.read(ARCHIVE_LIMIT + 1), args.destination)
    except Exception as error:
        parser.exit(1, f"Cloud artifact or startup configuration failed ({type(error).__name__})\n")


if __name__ == "__main__":
    main()
