#!/usr/bin/env bash
set -euo pipefail
repo="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
work="$(mktemp -d)"
cd "$repo"
uv build --wheel --out-dir "$work/dist"
uv export --locked --no-dev --no-emit-project --format pylock.toml -o "$work/pylock.toml" >/dev/null
uv venv --python 3.11 "$work/venv"
uv pip sync --python "$work/venv/bin/python" --require-hashes "$work/pylock.toml"
uv pip install --python "$work/venv/bin/python" --no-deps "$work/dist/edgepilot-1.0.0-py3-none-any.whl"
uv pip check --python "$work/venv/bin/python"
cd "$work"
"$work/venv/bin/python" - <<'PY'
from importlib.metadata import distribution
from pathlib import Path

import edgepilot

package = distribution("edgepilot")
assert package.version == "1.0.0", package.version
assert any(entry.name == "edgepilot" and entry.group == "console_scripts" for entry in package.entry_points)
assert Path(edgepilot.__file__).is_relative_to(Path.cwd() / "venv")
print(f"{package.metadata['Name']} {package.version} imported from clean wheel environment")
PY
"$work/venv/bin/edgepilot" --help
"$work/venv/bin/edgepilot" run --scenario "$repo/configs/scenarios/local-demo.json" --output "$work/legacy.json"
printf '%s  %s\n' ae7b58d9f518317a25d31815f655ec16802d4ef5e3323058ff23b679ab270f5c "$work/legacy.json" | sha256sum -c
