# Pipeline: mesh to editable SolidCraft design

The aim is a design with a real feature timeline, sketches and named parameters,
not an imported mesh or a faceted solid.

```
input/<file>
  └─ 1 analyze   mesh2param.analyze      what surfaces is it made of?
  └─ 2 decode    by hand              what features would a designer have used?
  └─ 3 prove     numpy distance check does that reconstruction match the vertices?
  └─ 4 build     parts/<name>/build.py  → output/<name>/*.solidcraft, .step, .stl
  └─ 5 verify    mesh2param.verify       surface deviation, both directions
  └─ 6 edit      mesh2param.editcheck    does it survive parameter changes?
  └─ 7 adjust    by hand + build.py     which sizes change, and what must not?
  └─ 8 sweep     mesh2param.sweep        is the part still sound across the ranges?
```

Stages 1 to 6 produce an exact copy. Stages 7 and 8 apply when the user wants to
change sizes. Finish and verify the copy first.

Setup once: `uv sync`. SolidCraft must be installed with `solidcraft-cli` on `PATH`.
The app does not need to be running.

## 1. Analyze

```sh
uv run python -m mesh2param.analyze input/<file>
```

Writes to `work/<name>/analysis/`. Read `shaded.png` and `views.png` first, then
`report.txt`, then `sections.png`.

How to read the surface kinds:

| Kind | Usually means |
|---|---|
| `plane` | extrude face, groove floor, datum. Note the normal: it gives the draft or arm angle. |
| `cylinder` | hole, boss, fillet (small radius, tangent to two planes) |
| `extrusion` | a 2D profile extruded along `direction`: recover the profile as lines and arcs |
| `revolution` | a circular arc turned about an axis: revolve feature, or a fillet on a curved edge |
| `sphere` | rare. Often a chamfer on a circular edge misread (see GOTCHAS) |
| `unknown` | several surfaces merged (lower `--angle`), a cone, or a spline |

## 2. Decode into features

Work out the order a designer would have used:

1. The blank: the largest planar pair gives the extrude direction and width.
2. The main profile: fit lines and arcs to the boundary loops on those faces.
   Arcs that fit to 1e-5 mm are exact; round numbers (3.000, 10.000) confirm it.
3. Prismatic cuts: grooves and channels. Check the cross-section for being an
   ellipse or a slot before assuming a circle.
4. Sculpting cuts: each `revolution` surface is one revolve-cut. `R` is the
   distance from the axis to the arc centre, `r` the arc radius.
5. Separate shells: a tiny shell is often a fillet exported as its own body; a
   flat shell is often a base plate. Merge them in the CAD model.

Look for design intent: tangencies, mirror pairs, angles such as 5° and 30°,
wall thickness that stays the same, offsets such as "floor = rail − 4".
Intent becomes constraints and parameters.

## 3. Prove it before touching CAD

Write the reconstruction as signed-distance functions (2D profiles with
`shapely`, revolves in `(h, rho)`), combine with `min`/`max`, and evaluate at
every mesh vertex. A correct decode gives near-zero everywhere (hundredths of a
millimetre at most). Outliers show where a feature is wrong or missing, and it takes seconds
per try instead of a CAD rebuild.

## 4. Build

One script per part, `parts/<name>/build.py`, using `mesh2param.solidcraft`.
Start from the template:

```sh
mkdir -p parts/<name> && cp templates/build.py parts/<name>/build.py
uv run python parts/<name>/build.py
```

Rules for the script:

- Every size a user would change is a named parameter with a comment.
- Every sketch is fully constrained (0 degrees of freedom) with tangency,
  perpendicularity and dimensions. Do not use `fix` constraints.
- Name every sketch and feature for what it is.
- Use mirror features for mirrored cuts.
- The script writes `work/<name>/commands.json`. The results file beside it
  lists `dof` for each `sketch.solve`.

## 5. Verify

```sh
uv run python -m mesh2param.verify input/<file> output/<name>/<name>.stl \
  --out output/<name>/verification.json
```

If the design uses a different origin from the mesh, add `--offset DX DY DZ`,
which moves the source into the design's frame. Exit code 0 means the largest deviation is within `--tol` (0.05 mm). The PNG next
to the report colours each surface point by its error.

The report lists `hotspots`: groups of points over the tolerance, worst first.
Look at them before changing anything, up to a few at a time:

```sh
uv run python -m mesh2param.overlay input/<file> output/<name>/<name>.stl \
  --at X Y Z --size 6 --out work/<name>/cuts.png
```

`--at` draws three zoomed cuts through a point, `--cut z=1.5` a whole one.
Source is black, the rebuilt model red.

## 6. Check editability

```sh
D=output/<name>/<name>.solidcraft
uv run python -m mesh2param.editcheck $D                      # nudge each parameter 3 %
uv run python -m mesh2param.editcheck $D --set <parameter>=16mm
```

It checks that the design rebuilds with the same body count. It does not judge
shape: look at a picture after a large change.

```sh
solidcraft-cli snapshot $D --param <parameter>=16mm --out work/check.png --view iso
```

## 7. Make the important sizes independent

Ask before restructuring anything:

- What is the part for, and which surfaces does a person or a mating part touch?
- Which few sizes will change, and over what range?
- What must stay the same when they do?

"Independent" describes the inputs, not the geometry. Features share material, so
the aim is that changing one input has a predictable effect and leaves the
protected features alone.

- Keep the list of inputs short. Make a size adjustable only if it will be changed.
- Measure from what must not move.
- Turn everything that has to follow into a derived expression, and start its
  comment with "derived".
- Put the range in the input's comment. SolidCraft does not enforce it.
- Keep the exact copy as a preset in the build script, and run `verify` on it after
  every restructure. It shows the new expressions did not move anything.

## 8. Sweep the ranges

```sh
uv run python -m mesh2param.sweep output/<name>/<name>.solidcraft \
  --vary width=8mm,12mm,16mm --vary depth=2mm,4mm,6mm \
  --face floor=0,0,1@0,0,4 \
  --keep clearance=0,0,3@0,0,1 \
  --min-wall 1.2
```

It rebuilds every combination and fails a case when the design does not rebuild,
bodies or through-holes change, something is thinner than `--min-wall`, the
thickness under a `--face` drops below it, or a `--keep` distance moves.

- Include both ends of each range, the middle, and values either side of any
  `max()` switch-over. Failures can sit between two passing values.
- A `--face` is located by a point on it, so the face must not move during the
  sweep. A `--keep` ray must start outside the solid.
- Before trusting a `--keep`, compare its "as saved" reading with the number you
  expect. A ray placed at the wrong point watches the wrong surface.
- An exact copy may already be thinner than the limit somewhere. Read the reported
  location before changing the design or the limit.
- Report every failed or unexplained case to the user, including ones believed to
  be measuring artefacts, until they are shown to be.
