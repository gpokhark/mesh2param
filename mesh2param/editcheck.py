"""Change each user parameter of a saved design and check that it still rebuilds.

    uv run python -m mesh2param.editcheck DESIGN.solidcraft [--factor 1.03] [--set NAME=EXPR ...]

Without --set, every parameter is scaled in turn by --factor. A run passes when
every feature rebuilds and the body count stays the same. The design is not saved.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path

from .solidcraft import cli


def evaluate(design: Path, override: str | None = None) -> dict:
    args = [cli(), "eval", str(design)]
    if override:
        args += ["--param", override]
    p = subprocess.run(args, capture_output=True, text=True)
    if p.returncode:
        lines = (p.stderr or p.stdout).strip().splitlines()
        return {"error": lines[0] if lines else f"exit {p.returncode}"}
    return json.loads(p.stdout)


def parameters(design: Path) -> dict[str, str]:
    probe = design.parent / ".editcheck.json"
    probe.write_text(json.dumps({"commands": [{"command": "parameters.list", "params": {}}]}))
    try:
        p = subprocess.run(
            [cli(), "run", str(probe), "--in", str(design), "--quiet", "--results"], capture_output=True, text=True
        )
        if p.returncode:
            raise SystemExit(p.stderr)
        data = json.loads(p.stdout)
    finally:
        probe.unlink()
    rows = (data if isinstance(data, list) else data["results"])[0]
    rows = rows["parameters"] if isinstance(rows, dict) else rows
    # d1, d2.. are dimension parameters SolidCraft creates itself
    return {r["name"]: r["expression"] for r in rows if not re.fullmatch(r"d\d+", r["name"])}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("design", type=Path)
    ap.add_argument("--factor", type=float, default=1.03)
    ap.add_argument("--set", action="append", dest="overrides", metavar="NAME=EXPR")
    args = ap.parse_args()

    base = evaluate(args.design)
    if "error" in base:
        raise SystemExit(base["error"])
    overrides = args.overrides
    if not overrides:
        overrides = []
        for name, expr in parameters(args.design).items():
            m = re.fullmatch(r"\s*(-?[\d.]+)\s*([a-z]*)\s*", expr)
            if m:
                overrides.append(f"{name}={float(m[1]) * args.factor:.5g} {m[2]}".strip())

    failed = 0
    for o in overrides:
        r = evaluate(args.design, o)
        if "error" in r:
            failed += 1
            print(f"FAIL  {o:40} {r['error'][:200]}")
            continue
        bodies = len(r["bodies"])
        volume = sum(b["volume_mm3"] for b in r["bodies"])
        was = sum(b["volume_mm3"] for b in base["bodies"])
        ok = bodies == len(base["bodies"])
        failed += not ok
        print(f"{'ok' if ok else 'FAIL':5} {o:40} bodies={bodies} volume={volume:.0f} ({volume - was:+.0f})")
    print(f"{len(overrides) - failed}/{len(overrides)} edits rebuild cleanly")
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
