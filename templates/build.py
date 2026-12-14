"""Starting point for a part. Copy to parts/<name>/build.py and replace the features.

    uv run python parts/<name>/build.py

As it stands it builds a parametric plate with a revolved recess, to show the
pattern: parameters, fully constrained sketches, named features, one run.
"""

from pathlib import Path

from mesh2param.solidcraft import Script, run

HERE = Path(__file__).resolve()
ROOT = HERE.parents[1] if HERE.parent.name == "templates" else HERE.parents[2]
NAME = "template" if HERE.parent.name == "templates" else HERE.parent.name

# --- user parameters (live in SolidCraft: change one and the model rebuilds) ---
P = {
    "length": (60.0, "plate size along X"),
    "width": (40.0, "plate size along Y"),
    "thickness": (8.0, "plate thickness"),
    "recess_r": (10.0, "radius of the arc that is revolved"),
    "recess_depth": (3.0, "depth of the recess below the top face"),
}
V = {k: v for k, (v, _) in P.items()}


def plate(s: Script) -> None:
    x, y = V["length"], V["width"]
    k = s.sketch("Plate outline", "XY")
    bottom = k.line((0, 0), (x, 0))
    right = k.line((x, 0), (x, y))
    top = k.line((x, y), (0, y))
    left = k.line((0, y), (0, 0))
    for line in (bottom, top):
        k.constrain("horizontal", line=line)
    for line in (right, left):
        k.constrain("vertical", line=line)
    k.constrain("coincident", a="origin", b=f"{bottom}.start")
    k.dim([bottom], "length")
    k.dim([right], "width")
    k.finish()
    s.cmd("solid.extrude", sketch="Plate outline", distance="thickness", operation="new",
          body_name="Part", name="Plate")


def recess(s: Script) -> None:
    """A dish: one arc revolved about a vertical axis through the plate centre."""
    r, depth = V["recess_r"], V["recess_depth"]
    centre_z = V["thickness"] + r - depth  # arc centre, above the top face
    half = (r * r - (r - depth) ** 2) ** 0.5
    plane = {"origin": ["length/2", "width/2", "0 mm"], "x_dir": [1, 0, 0], "y_dir": [0, 0, 1]}

    k = s.sketch("Recess section", plane)
    low = (0, centre_z - r)
    rim = (half, V["thickness"])
    # arc from straight down (270 deg) to the rim on the top face
    from math import atan2, degrees

    arc = k.arc((0, centre_z), r, 270, degrees(atan2(rim[1] - centre_z, rim[0])) + 360)
    chord = k.line(rim, (0, rim[1]))
    axis = k.line((0, rim[1]), low)
    k.constrain("horizontal", line=chord)
    k.constrain("vertical", line=axis)
    k.constrain("vertical", points=["origin", f"{arc}.center"])
    k.constrain("vertical", points=["origin", f"{axis}.end"])
    k.dim([arc], "recess_r", "radius")
    k.dim(["origin", f"{chord}.end"], "thickness", "vertical")
    k.dim(["origin", f"{axis}.end"], "thickness - recess_depth", "vertical")
    k.finish()
    s.cmd("solid.revolve", sketch="Recess section", axis="y", operation="cut", targets=["Part"], name="Recess")


def script() -> Script:
    s = Script()
    for name, (value, comment) in P.items():
        s.parameter(name, value, comment=comment)
    plate(s)
    recess(s)
    s.cmd("inspect.measure")
    return s


def main() -> None:
    work, out = ROOT / "work" / NAME, ROOT / "output" / NAME
    path = work / "commands.json"
    script().write(path)
    results = run(path, save=out / f"{NAME}.solidcraft", outs=(out / f"{NAME}.step", out / f"{NAME}.stl"))
    for sketch in (r for r in results if isinstance(r, dict) and "planar_dof" in r):
        if sketch["dof"]:
            raise SystemExit(f"a sketch still has {sketch['dof']} degrees of freedom")
    for b in results[-1]["bodies"]:
        print(f"{b['name']}: volume {b['volume_mm3']:.1f} mm3, bbox {b['bbox']['min']} .. {b['bbox']['max']}")
    print(f"saved {out / f'{NAME}.solidcraft'}")


if __name__ == "__main__":
    main()
