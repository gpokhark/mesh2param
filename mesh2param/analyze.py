"""Read a mesh and report what CAD features it is made of.

    uv run python -m mesh2param.analyze input/part.3mf

Writes to work/<name>/analysis/:
  report.txt, report.json  shells and fitted surfaces per shell
  views.png                feature edges, three orthographic views
  shaded.png               four shaded views
  sections.png             cuts normal to X, Y and Z, one row per shell and axis
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.collections import LineCollection, PolyCollection

from .fit import classify, segment
from .mesh import load, shells


def jsonable(v):
    if isinstance(v, np.ndarray):
        return np.round(v, 5).tolist()
    if isinstance(v, (np.floating, float)):
        return round(float(v), 5)
    return v


def describe(p: dict) -> str:
    skip = {"faces", "area", "bbox", "kind"}
    fields = " ".join(f"{k}={jsonable(v)}" for k, v in p.items() if k not in skip)
    lo, hi = np.round(p["bbox"], 2).tolist()
    return f"{p['kind']:10} area={p['area']:9.1f} faces={p['faces']:5} {fields} bbox={lo}..{hi}"


def views(mesh, path: Path) -> None:
    edges = mesh.face_adjacency_edges[mesh.face_adjacency_angles > np.radians(12)]
    fig, axes = plt.subplots(3, 1, figsize=(16, 18))
    panels = [(1, 2, "from +X (Y, Z)"), (1, 0, "from +Z (Y, X)"), (0, 2, "from -Y (X, Z)")]
    for ax, (i, j, title) in zip(axes, panels):
        ax.add_collection(LineCollection(mesh.vertices[edges][:, :, [i, j]], colors="k", linewidths=0.6))
        ax.set_aspect("equal")
        ax.autoscale()
        ax.set_title(title)
        ax.grid(alpha=0.3)
    plt.tight_layout()
    plt.savefig(path, dpi=100)
    plt.close(fig)


def shaded(mesh, path: Path) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(18, 14))
    for ax, (el, az) in zip(axes.flat, [(30, -45), (30, 45), (20, -110), (50, 150)]):
        e, a = np.radians([el, az])
        d = np.array([np.cos(e) * np.cos(a), np.cos(e) * np.sin(a), np.sin(e)])
        right = np.cross([0, 0, 1], d)
        right /= np.linalg.norm(right)
        up = np.cross(d, right)
        visible = mesh.face_normals @ d > 0
        tri = mesh.vertices[mesh.faces[visible]]
        order = np.argsort(tri.mean(1) @ d)
        light = np.clip(mesh.face_normals[visible][order] @ (d + 0.6 * up + 0.4 * right) / 1.3, 0, 1)
        colours = np.outer(0.25 + 0.75 * light, [0.95, 0.6, 0.2])
        tri = tri[order]
        ax.add_collection(
            PolyCollection(np.stack([tri @ right, tri @ up], -1), facecolors=colours, edgecolors=colours, linewidths=0.3)
        )
        ax.set_aspect("equal")
        ax.autoscale()
        ax.axis("off")
        ax.set_title(f"elevation {el}, azimuth {az}")
    plt.tight_layout()
    plt.savefig(path, dpi=90)
    plt.close(fig)


def sections(parts, path: Path, cuts: int = 6) -> None:
    rows = len(parts) * 3
    fig, axes = plt.subplots(rows, cuts, figsize=(4 * cuts, 4 * rows), squeeze=False)
    for k, part in enumerate(parts):
        for axis in range(3):
            lo, hi = part.bounds[:, axis]
            i, j = [a for a in range(3) if a != axis]
            for c, t in enumerate(np.linspace(0.04, 0.96, cuts)):
                at = lo + t * (hi - lo)
                ax = axes[k * 3 + axis][c]
                normal, origin = np.eye(3)[axis], np.eye(3)[axis] * at
                cut = part.section(plane_normal=normal, plane_origin=origin)
                if cut:
                    for line in cut.discrete:
                        ax.plot(line[:, i], line[:, j], lw=0.8, color="k")
                ax.set_aspect("equal")
                ax.grid(alpha=0.3)
                ax.set_title(f"shell {k}: {'XYZ'[axis]}={at:.2f}  ({'XYZ'[i]}, {'XYZ'[j]})")
    plt.tight_layout()
    plt.savefig(path, dpi=70)
    plt.close(fig)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mesh", type=Path)
    ap.add_argument("--angle", type=float, default=8.0, help="largest dihedral angle inside one surface, degrees")
    ap.add_argument("--min-area", type=float, default=20.0, help="ignore surfaces smaller than this, mm2")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()

    mesh = load(args.mesh)
    mesh.merge_vertices()
    out = args.out or Path("work") / args.mesh.stem / "analysis"
    out.mkdir(parents=True, exist_ok=True)
    parts = shells(mesh)

    lines = [f"{args.mesh}: {len(mesh.faces)} faces, {len(parts)} shell(s), bbox {np.round(mesh.bounds, 4).tolist()}"]
    data = []
    for k, part in enumerate(parts):
        lines.append(
            f"\nshell {k}: volume {part.volume:.1f} mm3, watertight {part.is_watertight}, "
            f"bbox {np.round(part.bounds, 3).tolist()}"
        )
        found = [
            classify(part, f) for f in segment(part, args.angle) if part.area_faces[f].sum() >= args.min_area
        ]
        lines += [f"  [{n}] {describe(p)}" for n, p in enumerate(found)]
        data.append({"volume": float(part.volume), "surfaces": [{k_: jsonable(v) for k_, v in p.items()} for p in found]})

    (out / "report.txt").write_text("\n".join(lines) + "\n")
    (out / "report.json").write_text(json.dumps(data, indent=1))
    views(mesh, out / "views.png")
    shaded(mesh, out / "shaded.png")
    sections(parts, out / "sections.png")
    print("\n".join(lines))
    print(f"\nwritten to {out}/")


if __name__ == "__main__":
    main()
