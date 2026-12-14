"""Load meshes without altering their coordinates."""

from __future__ import annotations

import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import numpy as np
import trimesh

NS = "{http://schemas.microsoft.com/3dmanufacturing/core/2015/02}"
UNITS = {"micron": 0.001, "millimeter": 1.0, "centimeter": 10.0, "inch": 25.4, "foot": 304.8, "meter": 1000.0}


def load(path: str | Path) -> trimesh.Trimesh:
    """A 3MF's object meshes (build placement ignored), or any format trimesh reads."""
    path = Path(path)
    if path.suffix.lower() != ".3mf":
        return trimesh.load(path, force="mesh")
    parts = []
    with zipfile.ZipFile(path) as z:
        for name in z.namelist():
            if not name.endswith(".model"):
                continue
            root = ET.fromstring(z.read(name))
            scale = UNITS[root.get("unit", "millimeter")]
            for mesh in root.iter(f"{NS}mesh"):
                v = [[float(e.get(k)) for k in "xyz"] for e in mesh.iter(f"{NS}vertex")]
                f = [[int(e.get(k)) for k in ("v1", "v2", "v3")] for e in mesh.iter(f"{NS}triangle")]
                if f:
                    parts.append(trimesh.Trimesh(np.array(v) * scale, np.array(f)))
    if not parts:
        raise SystemExit(f"no mesh found in {path}")
    return trimesh.util.concatenate(parts)


def shells(mesh: trimesh.Trimesh) -> list[trimesh.Trimesh]:
    """Connected shells, largest volume first."""
    return sorted(mesh.split(only_watertight=False), key=lambda m: -abs(m.volume))


def union(mesh: trimesh.Trimesh) -> trimesh.Trimesh:
    """Merge overlapping shells the way a slicer would."""
    parts = shells(mesh)
    if len(parts) == 1:
        return parts[0]
    return trimesh.boolean.union(parts, engine="manifold")
