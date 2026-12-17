"""Write SolidCraft command scripts from Python and run them with `solidcraft-cli`.

A script is the same JSON an MCP `batch` takes, so a part builds identically
headless (here) and in the app.
"""

from __future__ import annotations

import json
import math
import shutil
import subprocess
from pathlib import Path


class Script:
    def __init__(self) -> None:
        self.commands: list[dict] = []

    def cmd(self, command: str, **params) -> None:
        self.commands.append({"command": command, "params": params})

    def parameter(self, name: str, value: float | str, unit: str = "mm", comment: str = "") -> None:
        expression = value if isinstance(value, str) else f"{value:.10g} {unit}".strip()
        params = {"name": name, "expression": expression, "unit": unit}
        if comment:
            params["comment"] = comment
        self.cmd("parameters.add", **params)

    def sketch(self, name: str, plane) -> "Sketch":
        self.cmd("sketch.create", plane=plane, name=name)
        return Sketch(self)

    def write(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"commands": self.commands}, indent=1))


class Sketch:
    """One open sketch. Tracks curve ids: lines l1.., arcs a1.., ellipses e1..

    `connect=False` is never needed here: coincident end points are merged by
    SolidCraft, which is what closes the profiles.
    """

    def __init__(self, script: Script) -> None:
        self.s = script
        self.n = {"l": 0, "a": 0}

    def _next(self, kind: str) -> str:
        self.n[kind] += 1
        return f"{kind}{self.n[kind]}"

    def line(self, p0, p1) -> str:
        self.s.cmd("sketch.line", points=[_pt(p0), _pt(p1)], infer=False)
        return self._next("l")

    def arc(self, center, radius: float, start_deg: float, end_deg: float) -> str:
        """Counter-clockwise arc from start_deg to end_deg."""
        self.s.cmd(
            "sketch.arc.center_point",
            center=_pt(center),
            start=_pt(polar(center, radius, start_deg)),
            end=_pt(polar(center, radius, end_deg)),
        )
        return self._next("a")

    def constrain(self, kind: str, **params) -> None:
        self.s.cmd(f"sketch.constraint.{kind}", **params)

    def tangent(self, a: str, b: str) -> None:
        self.constrain("tangent", a=a, b=b)

    def dim(self, entities: list[str], value, type: str | None = None) -> None:
        params = {"entities": entities, "value": value}
        if type:
            params["type"] = type
        self.s.cmd("sketch.dimension", **params)

    def finish(self) -> None:
        self.s.cmd("sketch.solve")
        self.s.cmd("sketch.finish")


class Profile:
    """A sketch of lines and cubic Beziers that ends fully constrained.

    Every point gets a horizontal and a vertical dimension from the origin, so
    nothing has to be counted by hand. A coordinate is a number, or an expression
    over `values` (the parameter values, without unit suffixes), which the
    dimension then follows. Call line() and bezier() in any order, then finish().
    """

    def __init__(self, script: Script, name: str, plane, values: dict[str, float] | None = None) -> None:
        self.s, self.values = script, values or {}
        self.ids: dict[tuple, str] = {}
        self.pts: dict[tuple, tuple] = {}
        self.lines: list[tuple] = []
        self.splines: list[list] = []
        script.cmd("sketch.create", plane=plane, name=name)

    def _key(self, p) -> tuple:
        key = tuple(round(float(eval(str(c), {"max": max, "min": min}, self.values)), 4) for c in p)
        self.pts.setdefault(key, p)
        return key

    def line(self, *points, closed: bool = False) -> None:
        keys = [self._key(p) for p in points]
        self.lines += list(zip(keys, keys[1:] + (keys[:1] if closed else [])))

    def bezier(self, p0, p1, p2, p3) -> None:
        self.splines.append([self._key(p) for p in (p0, p1, p2, p3)])

    def finish(self) -> None:
        count = 0
        for keys in self.splines:  # first: lines join spline points, not the reverse
            self.s.cmd("sketch.spline.control_knots", degree=3, knots=[0, 0, 0, 0, 1, 1, 1, 1],
                       points=[list(k) for k in keys])
            for k in keys:
                count += 1
                self.ids.setdefault(k, f"p{count}")
        for n, (a, b) in enumerate(self.lines, 1):
            self.s.cmd("sketch.line", points=[list(a), list(b)], infer=False)
            self.ids.setdefault(a, f"l{n}.start")
            self.ids.setdefault(b, f"l{n}.end")
        for key, pid in self.ids.items():
            for axis, kind, other in ((0, "horizontal", "vertical"), (1, "vertical", "horizontal")):
                if abs(key[axis]) < 1e-6:
                    self.s.cmd(f"sketch.constraint.{other}", points=["origin", pid])
                    continue
                text = str(self.pts[key][axis])
                if key[axis] < 0:  # dimensions are unsigned
                    text = f"-({text})"
                self.s.cmd("sketch.dimension", entities=["origin", pid], type=kind, value=text)
        self.s.cmd("sketch.solve")
        self.s.cmd("sketch.finish")


def polar(center, radius: float, deg: float) -> tuple[float, float]:
    a = math.radians(deg)
    return center[0] + radius * math.cos(a), center[1] + radius * math.sin(a)


def _pt(p) -> list[float]:
    return [round(float(p[0]), 6), round(float(p[1]), 6)]


def cli() -> str:
    exe = shutil.which("solidcraft-cli")
    if not exe:
        raise SystemExit("solidcraft-cli not found. Install SolidCraft, then link its CLI onto PATH.")
    return exe


def run(script: Path, *, save: Path | None = None, outs: tuple[Path, ...] = (), quality: str = "finest") -> dict:
    """Run a command script. Returns the CLI's --results JSON; raises on any failed step."""
    results = script.with_suffix(".results.json")
    args = [cli(), "run", str(script), "--quiet", "--results", "--json-out", str(results), "--param-check", "strict"]
    if save:
        save.parent.mkdir(parents=True, exist_ok=True)
        args += ["--save", str(save)]
    for out in outs:
        out.parent.mkdir(parents=True, exist_ok=True)
        args += ["--out", str(out)]
    if any(o.suffix in (".stl", ".3mf", ".obj") for o in outs):
        args += ["--quality", quality]
    proc = subprocess.run(args, capture_output=True, text=True)
    if proc.returncode:
        detail = results.read_text()[-3000:] if results.exists() else ""
        raise SystemExit(f"solidcraft-cli failed:\n{proc.stderr[-3000:]}\n{detail}")
    if proc.stderr.strip():
        print(proc.stderr.strip())
    data = json.loads(results.read_text())
    return data if isinstance(data, list) else data["results"]
