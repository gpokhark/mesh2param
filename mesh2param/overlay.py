"""Draw cuts through the source mesh and the rebuilt model on top of each other.

    uv run python -m mesh2param.overlay SOURCE BUILT --at X Y Z [--size MM] --out cuts.png
    uv run python -m mesh2param.overlay SOURCE BUILT --cut x=11.4 --cut z=0.1 --out cuts.png

--at makes three zoomed cuts through one point, such as a hotspot from
mesh2param.verify. --cut draws a whole cut. Coordinates are in the built model's
frame; --offset moves the source into it, as in verify. Source black, built red.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import trimesh

from .mesh import load, union


def draw(ax, source: trimesh.Trimesh, built: trimesh.Trimesh, axis: int, at: float) -> None:
    i, j = [k for k in range(3) if k != axis]
    normal = np.eye(3)[axis]
    # a plane lying in a flat face cuts to nothing or to noise: move it a hair towards the middle
    plane = at + 0.007 * (1 if at < source.bounds[:, axis].mean() else -1)
    for mesh, colour, width in ((source, "black", 2.5), (built, "red", 0.9)):
        cut = mesh.section(plane_normal=normal, plane_origin=normal * plane)
        for line in cut.discrete if cut else []:
            ax.plot(line[:, i], line[:, j], color=colour, linewidth=width)
    ax.set_aspect("equal")
    ax.grid(alpha=0.3)
    ax.set_title(f"{'XYZ'[axis]} = {at:g}  ({'XYZ'[i]}, {'XYZ'[j]})")


def parse_cut(text: str) -> tuple[int, float]:
    name, _, value = text.partition("=")
    if name.lower() not in ("x", "y", "z") or not value:
        raise argparse.ArgumentTypeError(f"expected x=, y= or z= and a number, got {text!r}")
    return "xyz".index(name.lower()), float(value)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", type=Path)
    ap.add_argument("built", type=Path)
    ap.add_argument("--offset", type=float, nargs=3, default=(0, 0, 0))
    ap.add_argument("--cut", type=parse_cut, action="append", default=[], metavar="AXIS=MM")
    ap.add_argument("--at", type=float, nargs=3, action="append", default=[], metavar=("X", "Y", "Z"))
    ap.add_argument("--size", type=float, default=6.0, help="width of the window round each --at point, mm")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    if not args.cut and not args.at:
        ap.error("give --at or --cut")

    source = union(load(args.source))
    source.apply_translation(args.offset)
    built = union(load(args.built))

    rows = [[(axis, point[axis], point) for axis in range(3)] for point in args.at]
    rows += [[(axis, at, None) for axis, at in args.cut[k : k + 3]] for k in range(0, len(args.cut), 3)]
    fig, axes = plt.subplots(len(rows), 3, figsize=(18, 6 * len(rows)), squeeze=False)
    for row, panels in zip(axes, rows):
        for ax in row[len(panels) :]:
            ax.axis("off")
        for ax, (axis, at, point) in zip(row, panels):
            draw(ax, source, built, axis, at)
            if point is not None:
                i, j = [k for k in range(3) if k != axis]
                ax.set_xlim(point[i] - args.size / 2, point[i] + args.size / 2)
                ax.set_ylim(point[j] - args.size / 2, point[j] + args.size / 2)
                ax.plot(point[i], point[j], "+", color="blue", markersize=12)
    plt.tight_layout()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(args.out, dpi=90)
    print(f"written to {args.out}")


if __name__ == "__main__":
    main()
