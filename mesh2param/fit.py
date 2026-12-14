"""Split a mesh into smooth surface patches and fit a CAD surface to each.

Kinds, tried in this order: plane, cylinder, extrusion, sphere, revolution
(a torus: one circular arc turned about an axis), unknown.
"""

from __future__ import annotations

import numpy as np
import trimesh
from scipy.optimize import least_squares
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components


def segment(mesh: trimesh.Trimesh, angle_deg: float = 8.0) -> list[np.ndarray]:
    """Face indices per patch. Faces join when their dihedral angle is small. Largest first."""
    pairs = mesh.face_adjacency[mesh.face_adjacency_angles < np.radians(angle_deg)]
    n = len(mesh.faces)
    graph = coo_matrix((np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])), (n, n))
    _, labels = connected_components(graph, directed=False)
    patches = [np.flatnonzero(labels == k) for k in np.unique(labels)]
    return sorted(patches, key=lambda f: -mesh.area_faces[f].sum())


def fit_circle(p: np.ndarray) -> tuple[np.ndarray, float, float]:
    """Centre, radius and largest radial error of 2D points."""
    a = np.c_[2 * p, np.ones(len(p))]
    s = np.linalg.lstsq(a, (p**2).sum(1), rcond=None)[0]
    c = s[:2]
    r = float(np.sqrt(s[2] + c @ c))
    return c, r, float(np.abs(np.linalg.norm(p - c, axis=1) - r).max())


def torus_residual(x: np.ndarray, v: np.ndarray) -> np.ndarray:
    """x = centre(3), axis(3), R (axis to arc centre; may be negative), r (arc radius)."""
    a = x[3:6] / np.linalg.norm(x[3:6])
    q = v - x[:3]
    h = q @ a
    rho = np.linalg.norm(q - np.outer(h, a), axis=1)
    return np.hypot(rho - x[6], h) - x[7]


def fit_revolution(mesh: trimesh.Trimesh, faces: np.ndarray) -> dict:
    """Every normal of a surface of revolution meets its axis; solve for that line, then refine."""
    v = mesh.vertices[np.unique(mesh.faces[faces])]
    p, n = mesh.triangles_center[faces], mesh.face_normals[faces]
    w = np.sqrt(mesh.area_faces[faces])
    mid = p.mean(0)
    m = np.c_[np.cross(p - mid, n) / 20, n] * w[:, None]
    _, _, vt = np.linalg.svd(m, full_matrices=False)
    best = None
    for k in (1, 2, 3):
        a, mom = vt[-k][:3] / 20, vt[-k][3:]
        size = np.linalg.norm(a)
        if size < 1e-9:
            continue
        a, mom = a / size, mom / size
        point = np.cross(a, mom - (mom @ a) * a) + mid
        q = v - point
        h = q @ a
        rho = np.linalg.norm(q - np.outer(h, a), axis=1)
        c, r, _ = fit_circle(np.c_[rho, h])
        x0 = np.r_[point + a * c[1], a, c[0], r]
        sol = least_squares(
            torus_residual, x0, args=(v,), loss="soft_l1", f_scale=0.01,
            x_scale=[10, 10, 10, 0.1, 0.1, 0.1, 10, 10], max_nfev=400,
        )
        e = np.abs(sol.fun)
        if best is None or np.median(e) < best[0]:
            best = (np.median(e), np.percentile(e, 99), sol.x)
    _, p99, x = best
    axis = x[3:6] / np.linalg.norm(x[3:6])
    return {"centre": x[:3], "axis": axis, "R": float(x[6]), "r": float(x[7]), "error": float(p99)}


def classify(mesh: trimesh.Trimesh, faces: np.ndarray, tol: float = 0.02) -> dict:
    n, w = mesh.face_normals[faces], mesh.area_faces[faces]
    v = mesh.vertices[np.unique(mesh.faces[faces])]
    _, s, vt = np.linalg.svd(n * np.sqrt(w)[:, None], full_matrices=False)
    s = s / np.sqrt(w.sum())
    out = {
        "faces": int(len(faces)),
        "area": float(w.sum()),
        "bbox": np.array([v.min(0), v.max(0)]),
    }
    if len(s) < 3 or s[1] < 0.005:
        normal = vt[0] * np.sign(n.mean(0) @ vt[0])
        return out | {"kind": "plane", "normal": normal, "offset": float(normal @ v.mean(0))}
    if s[2] < 0.01:  # all normals perpendicular to one direction
        d = vt[2]
        e1 = vt[0]
        e2 = np.cross(d, e1)
        c, r, err = fit_circle(np.c_[v @ e1, v @ e2])
        if err < tol:
            return out | {"kind": "cylinder", "axis": d, "centre": c[0] * e1 + c[1] * e2, "radius": r, "error": err}
        return out | {"kind": "extrusion", "direction": d}
    q = np.linalg.lstsq(np.c_[2 * v, np.ones(len(v))], (v**2).sum(1), rcond=None)[0]
    centre = q[:3]
    radius = float(np.sqrt(q[3] + centre @ centre))
    err = float(np.abs(np.linalg.norm(v - centre, axis=1) - radius).max())
    if err < tol:
        return out | {"kind": "sphere", "centre": centre, "radius": radius, "error": err}
    rev = fit_revolution(mesh, faces)
    return out | {"kind": "revolution" if rev["error"] < tol else "unknown"} | rev
