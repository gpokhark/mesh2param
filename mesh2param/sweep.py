"""Run a saved design across parameter ranges and check the part stays sound.

    uv run python -m mesh2param.sweep DESIGN.solidcraft \\
        --vary width=8mm,12mm,16mm --vary depth=2mm,6mm \\
        [--face floor=NX,NY,NZ@X,Y,Z] [--keep hole=X,Y,Z@DX,DY,DZ] \\
        [--min-wall 1.0] [--out report.json]

Every combination of the --vary values is rebuilt, plus the design as saved (the
baseline). A case fails when it does not rebuild, when the body or through-hole
count differs from the baseline, when something is thinner than --min-wall, or
when a protected dimension moves. The design is not saved.

--face  thickness under the flat face with that normal through that point
--keep  distance from a point to the first surface along a direction, which must
        stay as it is in the baseline. Name only things that the varied
        parameters are not meant to change.

Thickness is sampled, so a very small thin spot can be missed, and samples within
--margin of a sharp edge are skipped because thickness there tends to zero.
"""

from __future__ import annotations

import argparse
import itertools
import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import trimesh
from scipy.spatial import cKDTree

from .editcheck import evaluate
from .mesh import load
from .solidcraft import cli

EPS = 1e-3


def build(design: Path, overrides: list[str], out: Path) -> str | None:
    """Export the design with overrides applied. Returns an error message or None."""
    args = [a for o in overrides for a in ("--param", o)]
    for o in overrides:  # eval reports a failing feature, which an export may not
        r = evaluate(design, o)
        if "error" in r:
            return f"{o}: {r['error']}"
    p = subprocess.run(
        [cli(), "run", "--in", str(design), "--quiet", "--out", str(out), "--quality", "finest", *args],
        capture_output=True,
        text=True,
    )
    if p.returncode or not out.exists():
        lines = (p.stderr or p.stdout).strip().splitlines()
        return lines[0] if lines else f"exit {p.returncode}"
    return None


def near_edges(points: np.ndarray, segments: np.ndarray, margin: float) -> np.ndarray:
    """True for points within margin of any segment (n, 2, 3)."""
    if not len(segments) or margin <= 0:
        return np.zeros(len(points), bool)
    step = margin / 4
    dense = []
    for a, b in segments:
        k = int(np.linalg.norm(b - a) / step) + 2
        dense.append(a + np.linspace(0, 1, k)[:, None] * (b - a))
    d, _ = cKDTree(np.vstack(dense)).query(points, distance_upper_bound=margin)
    return np.isfinite(d)


def first_hits(mesh: trimesh.Trimesh, origins: np.ndarray, directions: np.ndarray):
    """Distance, ray index and triangle index of the first surface along each ray."""
    hit, ray, tri = mesh.ray.intersects_location(origins, directions, multiple_hits=False)
    return np.linalg.norm(hit - origins[ray], axis=1), ray, tri


def thinnest(t: np.ndarray, points: np.ndarray, limit: float) -> dict:
    if not len(t):
        return {"min_mm": None, "at": None, "below": 0, "samples": 0}
    i = int(t.argmin())
    return {
        "min_mm": round(float(t[i]), 3),
        "at": [round(float(x), 2) for x in points[i]],
        "below": int((t < limit).sum()),
        "samples": len(t),
    }


def wall(mesh: trimesh.Trimesh, a) -> dict:
    """Thinnest wall between roughly opposite surfaces."""
    points, face = trimesh.sample.sample_surface(mesh, a.samples, seed=1)
    sharp = mesh.face_adjacency_angles > np.radians(20)
    keep = ~near_edges(points, mesh.vertices[mesh.face_adjacency_edges[sharp]], a.margin)
    points, normals = points[keep], mesh.face_normals[face[keep]]
    t, ray, tri = first_hits(mesh, points - normals * EPS, -normals)
    opposed = (mesh.face_normals[tri] * normals[ray]).sum(1) < -np.cos(np.radians(a.max_angle))
    return thinnest(t[opposed] + EPS, points[ray][opposed], a.min_wall)


def under_face(mesh: trimesh.Trimesh, normal: np.ndarray, point: np.ndarray, a) -> dict | None:
    """Thickness below one flat face, away from its outline. None if the face is gone."""
    on = (mesh.face_normals @ normal > 0.9999) & (np.abs((mesh.triangles_center - point) @ normal) < 0.02)
    if not on.any():
        return None
    face = trimesh.Trimesh(mesh.vertices, mesh.faces[on], process=False)
    edges = face.edges_sorted
    outline = edges[trimesh.grouping.group_rows(edges, require_count=1)]
    points, _ = trimesh.sample.sample_surface(face, a.samples, seed=1)
    points = points[~near_edges(points, face.vertices[outline], a.margin)]
    if not len(points):
        return None
    t, ray, _ = first_hits(mesh, points - normal * EPS, np.tile(-normal, (len(points), 1)))
    return thinnest(t + EPS, points[ray], a.min_wall)


def measure(mesh: trimesh.Trimesh, faces: dict, keeps: dict, a) -> dict:
    mesh.merge_vertices()
    bodies = len(mesh.split(only_watertight=False))
    r = {
        "watertight": bool(mesh.is_watertight),
        "bodies": bodies,
        "through_holes": int(bodies - mesh.euler_number // 2),
        "wall": wall(mesh, a),
        "faces": {name: under_face(mesh, n, p, a) for name, (p, n) in faces.items()},
        "keep": {},
    }
    for name, (p, d) in keeps.items():
        t, _, _ = first_hits(mesh, p[None], d[None])
        r["keep"][name] = round(float(t[0]), 3) if len(t) else None
    return r


def problems(r: dict, base: dict, a) -> list[str]:
    out = []
    if not r["watertight"]:
        out.append("not watertight")
    for key, label in (("bodies", "bodies"), ("through_holes", "through-holes")):
        if r[key] != base[key]:
            out.append(f"{label} {base[key]} -> {r[key]}")
    for label, m in [("wall", r["wall"]), *r["faces"].items()]:
        if m is None:
            out.append(f"face '{label}' not found")
        elif m["min_mm"] is not None and m["min_mm"] < a.min_wall:
            out.append(f"{label} {m['min_mm']} mm at {m['at']} ({m['below']}/{m['samples']} samples)")
    for name, value in r["keep"].items():
        was = base["keep"][name]
        if (value is None) != (was is None) or (value is not None and abs(value - was) > a.tol):
            out.append(f"'{name}' moved: {was} -> {value}")
    return out


def labelled(spec: str) -> tuple[str, np.ndarray, np.ndarray]:
    """'name=a,b,c@d,e,f' -> name and two vectors."""
    name, _, rest = spec.partition("=")
    first, _, second = rest.partition("@")
    try:
        u, v = (np.array([float(x) for x in s.split(",")]) for s in (first, second))
        assert len(u) == len(v) == 3
    except (ValueError, AssertionError):
        raise SystemExit(f"expected name=x,y,z@x,y,z, got {spec!r}") from None
    return name, u, v


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("design", type=Path)
    ap.add_argument("--vary", action="append", default=[], metavar="NAME=V1,V2", help="repeatable")
    ap.add_argument("--face", action="append", default=[], metavar="LABEL=NORMAL@POINT", help="repeatable")
    ap.add_argument("--keep", action="append", default=[], metavar="LABEL=POINT@DIR", help="repeatable")
    ap.add_argument("--min-wall", type=float, default=1.0, help="mm (default 1.0)")
    ap.add_argument("--margin", type=float, default=0.3, help="skip samples this close to sharp edges, mm")
    ap.add_argument("--max-angle", type=float, default=30.0, help="how far from parallel a wall may be, degrees")
    ap.add_argument("--samples", type=int, default=20000)
    ap.add_argument("--tol", type=float, default=0.02, help="allowed movement of a --keep distance, mm")
    ap.add_argument("--out", type=Path, help="write every case to this JSON file")
    a = ap.parse_args()

    faces = {}
    for spec in a.face:
        name, normal, point = labelled(spec)
        faces[name] = (point, normal / np.linalg.norm(normal))
    keeps = {}
    for spec in a.keep:
        name, point, direction = labelled(spec)
        keeps[name] = (point, direction / np.linalg.norm(direction))

    axes = []
    for spec in a.vary:
        name, _, values = spec.partition("=")
        if not values:
            raise SystemExit(f"expected NAME=V1,V2, got {spec!r}")
        axes.append([f"{name}={v}" for v in values.split(",")])
    cases = [[]] + ([list(c) for c in itertools.product(*axes)] if axes else [])

    results, base, failed = [], None, 0
    with tempfile.TemporaryDirectory() as tmp:
        for i, case in enumerate(cases):
            label = " ".join(case) or "as saved"
            stl = Path(tmp) / f"{i}.stl"
            error = build(a.design.resolve(), case, stl)
            if error:
                if base is None:
                    raise SystemExit(f"the saved design does not rebuild: {error}")
                failed += 1
                results.append({"case": case, "error": error})
                print(f"FAIL  {label}: does not rebuild: {error[:200]}", flush=True)
                continue
            r = measure(load(stl), faces, keeps, a)
            if base is None:
                base = r
                for name, value in r["keep"].items():
                    reading = "nothing in that direction" if value is None else f"{value} mm"
                    print(f"      keep '{name}' as saved: {reading} (check this is the distance you meant)")
            found = problems(r, base, a)
            failed += bool(found)
            results.append({"case": case, **r, "problems": found})
            thick = ", ".join(
                f"{n} {m['min_mm']}" for n, m in [("wall", r["wall"]), *r["faces"].items()] if m
            )
            print(
                f"{'FAIL' if found else 'ok':5} {label}: bodies {r['bodies']}, holes {r['through_holes']}, {thick}",
                flush=True,
            )
            for p in found:
                print(f"        {p}", flush=True)

    print(f"{len(cases) - failed}/{len(cases)} cases pass (minimum wall {a.min_wall} mm)")
    if a.out:
        a.out.write_text(json.dumps(results, indent=1))
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
