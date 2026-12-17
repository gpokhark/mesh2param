# mesh2param

Goal: turn mesh files into dimensionally equivalent SolidCraft designs that the
user can edit in SolidCraft (timeline, sketches, parameters).

## Commands

```sh
uv sync                                             # environment (always uv, never pip)
uv run python -m mesh2param.analyze input/X.3mf  # surfaces → work/X/analysis/
uv run python parts/<name>/build.py                 # → output/<name>/
uv run python -m mesh2param.verify SRC BUILT.stl [--offset X Y Z] --out R.json
uv run python -m mesh2param.overlay SRC BUILT.stl --at X Y Z --out cuts.png
uv run python -m mesh2param.editcheck DESIGN.solidcraft [--set p=10mm]
uv run python -m mesh2param.sweep DESIGN.solidcraft --vary p=8mm,16mm [--face ..] [--keep ..]
```

## Layout

- `input/` source meshes, never modified
- `mesh2param/` shared library; `templates/` build script to copy
- `parts/<name>/` one build script and notes per part (ignored by git)
- `output/<name>/` designs, exports, verification reports
- `work/` regenerable intermediates (ignored)

## Rules

- For a new part, use the `mesh-to-solidcraft` skill.
- Keep general docs and library code part-neutral. Part names, sizes and images
  belong only in `parts/<name>/`.
- The build script is the source of truth. A change made by hand in SolidCraft is
  overwritten by the next build: copy it into the script, or save under a new name.
- Never claim a match without `mesh2param.verify` output.
- Coordinates: mm, Z up. Say what offset a part uses from its source mesh.
- Add new pitfalls to `docs/GOTCHAS.md`.
