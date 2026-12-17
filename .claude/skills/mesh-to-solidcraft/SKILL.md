---
name: mesh-to-solidcraft
description: Rebuild a mesh or STEP file (3MF, STL, OBJ, STEP) as an editable, parametric SolidCraft design that matches it dimensionally. Use when the user asks to recreate, reverse-engineer, copy or convert a mesh, STEP or print file in input/ into a .solidcraft part.
---

# Mesh to SolidCraft

Deliver a `.solidcraft` file with a feature timeline, constrained sketches and
named parameters. An imported or faceted body does not count.

Read `docs/PIPELINE.md` and `docs/GOTCHAS.md` first. `templates/build.py` is the
starting point for a build script.

## Steps

Before step 1, ask what the part is for and which sizes will change, unless the
user already said. It decides how to model it. If they want only an exact copy,
or do not answer, make the copy and ask again at step 8.

For a STEP source, first tessellate it and use that STL wherever a step says
`<file>` or `<source>`:

```sh
# work/<name>/import.json: {"commands":[{"command":"file.insert_step","params":{"path":"<absolute path>"}}]}
solidcraft-cli run work/<name>/import.json --out work/<name>/source.stl --quality finest
```

`analyze` names its folder after the STL, so pass `--out work/<name>/analysis`.
The STEP also holds exact vertices and surfaces (often in metres): read them from
the file when the tessellation is not enough.

1. `uv run python -m mesh2param.analyze input/<file>` and look at the images and
   `report.txt` in `work/<name>/analysis/`.
2. Decode the surfaces into features: blank, profile, prismatic cuts, revolve
   cuts, separate shells. Get exact values by fitting boundary loops; write
   throwaway scripts in the session scratchpad. For sloped walls, compare sections
   at two heights: an outline that only shifts is an oblique extrusion.
3. Prove the decode with signed distances at every mesh vertex before building.
4. Load the `solidcraft-modeling` guide (`solidcraft-cli skill solidcraft-modeling reference.md`),
   then copy `templates/build.py` to `parts/<name>/build.py` and replace its features.
   For outlines of lines and Beziers use `mesh2param.solidcraft.Profile`, which
   dimensions every point.
5. Build, then check every `sketch.solve` reports `dof` 0.
6. `uv run python -m mesh2param.verify <source> <built.stl> --offset ... --out output/<name>/verification.json`
   If it fails, look at each hotspot before changing the model:
   `uv run python -m mesh2param.overlay <source> <built.stl> --offset ... --at X Y Z --out work/<name>/cuts.png`
7. `uv run python -m mesh2param.editcheck <design>`, plus the edits the user is
   likely to make. Look at a snapshot after large changes.
8. If the user will change sizes, ask what the part is for, which sizes change and
   over what range, and what must stay fixed. Restructure as in `docs/PIPELINE.md`
   stage 7, then re-run `verify` on the exact-copy preset.
9. `uv run python -m mesh2param.sweep <design> --vary ... --face ... --keep ...`
10. Write `parts/<name>/README.md`: result table, timeline, tested edits, ranges, limits.

## Remixed parts

If the input is a modified version of another design, ask for the original CAD
file. Compare them (boolean difference both ways) before choosing between a full
rebuild (all editable) and the imported original plus parametric additions (true
curves, base not editable). State the trade-off to the user. See
`docs/GOTCHAS.md`, "Adding features to an imported body".

## Done means

- verify passes at 0.05 mm or better, or the report says where it does not
- all sketches fully constrained, one body per real part
- the parameter edits tested are listed, and so are the ones that fail
- for adjustable sizes, the sweep passes, or every failed or unexplained case is
  reported to the user
- new pitfalls are added to `docs/GOTCHAS.md`
