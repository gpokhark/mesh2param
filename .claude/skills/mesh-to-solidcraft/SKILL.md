---
name: mesh-to-solidcraft
description: Rebuild a mesh file (3MF, STL, OBJ) as an editable, parametric SolidCraft design that matches it dimensionally. Use when the user asks to recreate, reverse-engineer, copy or convert a mesh or print file in input/ into a .solidcraft part.
---

# Mesh to SolidCraft

Deliver a `.solidcraft` file with a feature timeline, constrained sketches and
named parameters. An imported or faceted body does not count.

Read `docs/PIPELINE.md` and `docs/GOTCHAS.md` first. `templates/build.py` is the
starting point for a build script.

## Steps

1. `uv run python -m mesh2param.analyze input/<file>` and look at the images and
   `report.txt` in `work/<name>/analysis/`.
2. Decode the surfaces into features: blank, profile, prismatic cuts, revolve
   cuts, separate shells. Get exact values by fitting boundary loops; write
   throwaway scripts in the session scratchpad.
3. Prove the decode with signed distances at every mesh vertex before building.
4. Load the `solidcraft-modeling` guide (`solidcraft-cli skill solidcraft-modeling reference.md`),
   then copy `templates/build.py` to `parts/<name>/build.py` and replace its features.
5. Build, then check every `sketch.solve` reports `dof` 0.
6. `uv run python -m mesh2param.verify <source> <built.stl> --offset ... --out output/<name>/verification.json`
7. `uv run python -m mesh2param.editcheck <design>`, plus the edits the user is
   likely to make. Look at a snapshot after large changes.
8. If the user will change sizes, ask what the part is for, which sizes change and
   over what range, and what must stay fixed. Restructure as in `docs/PIPELINE.md`
   stage 7, then re-run `verify` on the exact-copy preset.
9. `uv run python -m mesh2param.sweep <design> --vary ... --face ... --keep ...`
10. Write `parts/<name>/README.md`: result table, timeline, tested edits, ranges, limits.

## Done means

- verify passes at 0.05 mm or better, or the report says where it does not
- all sketches fully constrained, one body per real part
- the parameter edits tested are listed, and so are the ones that fail
- for adjustable sizes, the sweep passes, or every failed or unexplained case is
  reported to the user
- new pitfalls are added to `docs/GOTCHAS.md`
