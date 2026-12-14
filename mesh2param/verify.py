"""Compare a rebuilt model with the source mesh.

    uv run python -m mesh2param.verify SOURCE BUILT [--offset DX DY DZ] [--tol MM] [--out report.json]

--offset is added to the source to move it into the built model's frame.
Surface deviation is measured both ways, so missing and extra material both show.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import trimesh

from .mesh import load, union


def deviation(points: np.ndarray, mesh: trimesh.Trimesh) -> np.ndarray:
    out = np.empty(len(points))
    for i in range(0, len(points), 2000):
        _, d, _ = trimesh.proximity.closest_point(mesh, points[i : i + 2000])
        out[i : i + 2000] = d
    return out


def samples(mesh: trimesh.Trimesh, n: int) -> np.ndarray:
    surface, _ = trimesh.sample.sample_surface(mesh, n, seed=1)
    return np.vstack([surface, mesh.vertices])


def compare(source: trimesh.Trimesh, built: trimesh.Trimesh, n: int = 30000) -> tuple[dict, dict]:
    report: dict = {
        "volume_mm3": {"source": float(source.volume), "built": float(built.volume)},
        "area_mm2": {"source": float(source.area), "built": float(built.area)},
        "bbox": {"source": source.bounds.round(4).tolist(), "built": built.bounds.round(4).tolist()},
        "bbox_max_error_mm": float(np.abs(source.bounds - built.bounds).max()),
    }
    clouds = {}
    for name, a, b in (("source_to_built", source, built), ("built_to_source", built, source)):
        p = samples(a, n)
        d = deviation(p, b)
        clouds[name] = (p, d)
        report[name] = {
            "mean_mm": float(d.mean()),
            "p99_mm": float(np.percentile(d, 99)),
            "p999_mm": float(np.percentile(d, 99.9)),
            "max_mm": float(d.max()),
            "worst_point": p[d.argmax()].round(3).tolist(),
        }
    return report, clouds


def plot(clouds: dict, path: Path, limit: float) -> None:
    fig = plt.figure(figsize=(16, 7))
    for k, (name, (p, d)) in enumerate(clouds.items()):
        ax = fig.add_subplot(1, 2, k + 1, projection="3d")
        order = np.argsort(d)
        sc = ax.scatter(*p[order].T, c=d[order], s=0.6, cmap="turbo", vmin=0, vmax=limit)
        ax.set_box_aspect(np.ptp(p, axis=0), zoom=1.2)
        ax.view_init(30, -40)
        ax.set_title(f"{name.replace('_', ' ')} (mm)")
        ax.axis("off")
        fig.colorbar(sc, ax=ax, shrink=0.6)
    plt.tight_layout()
    plt.savefig(path, dpi=110)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", type=Path)
    ap.add_argument("built", type=Path)
    ap.add_argument("--offset", type=float, nargs=3, default=(0, 0, 0))
    ap.add_argument("--tol", type=float, default=0.05, help="pass limit for the largest deviation, mm")
    ap.add_argument("--out", type=Path, help="write report JSON here, and a heat map beside it")
    args = ap.parse_args()

    source = union(load(args.source))
    source.apply_translation(args.offset)
    built = union(load(args.built))
    report, clouds = compare(source, built)
    worst = max(report["source_to_built"]["max_mm"], report["built_to_source"]["max_mm"])
    report["tolerance_mm"] = args.tol
    report["pass"] = bool(worst <= args.tol)
    print(json.dumps(report, indent=1))
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, indent=1))
        plot(clouds, args.out.with_suffix(".png"), args.tol)
    raise SystemExit(0 if report["pass"] else 1)


if __name__ == "__main__":
    main()
