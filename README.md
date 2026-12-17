# mesh2param

Rebuild mesh files (3MF, STL, OBJ) as editable SolidCraft designs with the same
dimensions.

A mesh is only triangles. This workflow works out the features behind it and
recreates them natively, with sketches, a timeline and named parameters.

```
mesh → analyze → decode features → build → verify → check edits → sweep ranges
```

## Requirements

- SolidCraft with `solidcraft-cli` on `PATH` (tested with 0.63.0)
- [uv](https://docs.astral.sh/uv/)

## Setup

```sh
uv sync
```

## Rebuilding a part

1. Put the mesh in `input/`.
2. Ask Claude Code to recreate it (the `mesh-to-solidcraft` skill runs the
   steps), or follow [docs/PIPELINE.md](docs/PIPELINE.md) yourself.
3. Open `output/<name>/<name>.solidcraft` in SolidCraft and edit it.

```sh
uv run python -m mesh2param.analyze input/<file>
mkdir -p parts/<name> && cp templates/build.py parts/<name>/build.py
uv run python parts/<name>/build.py
uv run python -m mesh2param.verify input/<file> output/<name>/<name>.stl \
  --out output/<name>/verification.json
uv run python -m mesh2param.overlay input/<file> output/<name>/<name>.stl --at X Y Z --out cuts.png
uv run python -m mesh2param.editcheck output/<name>/<name>.solidcraft
uv run python -m mesh2param.sweep output/<name>/<name>.solidcraft --vary <parameter>=8mm,16mm
```

## Layout

| Path | Contents |
|---|---|
| `mesh2param/` | shared library and command-line tools |
| `templates/` | starting point for a part's build script |
| `parts/<name>/` | build script and notes for one part (not committed) |
| `docs/` | the workflow and its pitfalls |
| `input/`, `output/` | source meshes and results (not committed) |

## Scope

It suits parts made of planes, extruded profiles, holes, fillets and revolved
arcs. Decoding surfaces into features is judgement work and is not automated.
Organic or freeform meshes will not convert this way.

Read [docs/GOTCHAS.md](docs/GOTCHAS.md) before starting a part.
