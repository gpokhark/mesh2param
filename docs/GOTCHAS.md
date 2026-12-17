# Gotchas

Each of these cost time or would have produced a wrong model.

## Reading the mesh

- **A file can hold overlapping shells** (a body, a plate, a small fillet piece).
  Union them before comparing volumes (`mesh2param.mesh.union`).
- **Do not assume which shell is which** from its volume rank. Check each bbox.
- **The 3MF build transform is ignored** by `mesh2param.mesh.load`, so coordinates
  are the object's own. A file with several separately placed objects will load
  with them on top of each other: split it first.
- **A chamfer on a circular edge fits a sphere** (both rim circles lie on one), and
  chamfers along a tapered outline come out `unknown`. Check the section: a
  straight 45° line is a chamfer.
- **A small patch does not pin down its torus.** It can fit a different radius from
  its neighbour and still be the same surface. Test a small patch's vertices
  against the larger surfaces nearby.
- **A torus can have `R < 0`** (arc centre beyond the axis). That is a barrel-shaped
  revolve, and perfectly ordinary.
- **A round-looking channel may be an ellipse.** Fit the cross-section; do not
  take the diameter from the width or the file name.
- **Arcs can pass the point where you expect a straight line.** Fit the vertices
  before ending an arc at a tangent point.
- **Fit mirrored pairs together** after reflecting one. It doubles the data and
  exposes small intentional asymmetry.

## SolidCraft

- **The MCP server runs headless when the app is closed**, so nothing appears on
  screen, and it may only open files in its own folders
  (`--allow-path` to add more). Build with `solidcraft-cli` instead.
- **`sketch.line` infers horizontal/vertical constraints** unless `infer: false`,
  which then conflicts with your own.
- **Coincident end points merge automatically.** Compute shared points with the
  same function so they are exactly equal.
- **`sketch.ellipse` adds two construction axis lines** (`l1` major, `l2` minor)
  and its centre is `e1.center`. Constrain `l1`, or the ellipse stays free to turn.
- **Symmetric extrude `distance` is the total width**, not each side.
- **Dimensions from the origin are unsigned.** Draw on the correct side first.
- **A face sketch projects the face outline** into the sketch, adding profiles.
  Use an explicit plane whose `origin` is an expression.
- **A plane's `x_dir`/`y_dir` take numbers only.** A sketch on a tilted explicit
  plane does not follow an angle parameter, so keep such angles as fixed values
  or sketch on a plane that can follow them.
- **A face pick on an edge is refused** as ambiguous.
- **`--param` takes existing parameters only** and does not save the file.
- **SolidCraft creates its own `d1`, `d2`, … parameters** for dimensions.
- **Rebuilding a design that is open in the app** saves to disk, but the window
  keeps the old copy. The CLI warns about this. Close and reopen the file, and do
  not save from the old window over the new build. The `.bak` and `.~…lock`
  files beside the design are SolidCraft's own.

## STEP sources

- **A STEP export can still be a mesh in disguise** (a remix of an STL): hundreds
  of small planar faces. Read the loops from the file for exact vertices; its
  coordinates may be in metres. For `analyze` and `verify`, tessellate it with
  `solidcraft-cli` (`file.insert_step`, then `--out source.stl`).
- **Faceted sloped walls are often one oblique extrusion.** Compare sections at two
  heights: if a translation maps one outline onto the other, build it as a sweep
  along a straight slanted path with `orientation: parallel`.

## SolidCraft: sweeps, splines and chamfers

- **Lines merge onto existing spline points, but not the reverse.** Draw splines
  first, or the ends stay separate and keep degrees of freedom.
- **A chamfer on a slanted, curved wall can be refused** as larger than the faces
  allow, naming a tiny fit distance. Try one edge per feature with
  `tangent_chain: false`, the curved edge first, and a size a little smaller.
- **A tangent chain runs on into short or hidden edges.** Give the profile a sharp
  corner there, chamfer, then cut the rounding afterwards.
- **A sweep cut lying along an existing face can fail** with `an intersection was
  missed`. An extrude from a sketch plane square to the slope can succeed, though
  its place in the timeline matters.

## Making a feature safely adjustable

- **Choose the datum by what must not change.** A groove measured down from the
  rim thins the floor as it deepens. Fix the floor and let the rim move instead.
- **A clean rebuild is not a sound part.** `editcheck` passes a design whose floor
  has holes in it. Run `mesh2param.sweep`.
- **Expressions accept `max()`, `sqrt()`, multiplication and `mm` literals**, so a
  feature can start following a parameter only past a threshold:
  `max(0 mm, width - design_width)`.
- **A wider slot across a curved cut eats into the floor.** Flatten the arc so its
  depth at the slot wall is unchanged. With radius `r`, old half width `g0` and new
  half width `g`: depth `s = r - sqrt(r*r - g0*g0)`, new radius
  `(g*g + s*s)/(2*s)`. Move the arc's axis by the change in radius.
- **Thickness sampling has false alarms.** Next to a face outline or a sharp edge,
  or where a ray grazes a surface, it reads close to zero. Skip a margin, then
  confirm a suspect point with a second method before dismissing it.

## Choosing the route

- **A remix is usually an original plus additions. Ask for the original.** A CAD
  original keeps true curves and chamfers that a remix has turned into facets.
  Align the two and take the boolean difference both ways: if the remix only adds,
  import the original and model just the additions. The imported body is then not
  editable, so say so.
- **Exact numbers do not mean it looks right.** Sub-0.1 mm agreement can still show
  seams and facets. Compare snapshots from the top, bottom and an angle.
- **Ask how the part is used before judging a change.** Which face mounts where
  decides what is thin, hidden or loaded.

## Adding features to an imported body

- **`translate` on `file.insert_step` did not move the body** from a command
  script. Import, then use `solid.move`.
- **A join can fail on coplanar faces** (`no radial sector lies between the faces`).
  Sinking the new faces 0.02 to 0.03 mm inside the old ones worked. Which offsets
  succeed is erratic, so try several.
- **A fillet can be refused after the join** that works while the new feature is
  still its own body.
- **A clean run is not a joined part.** Check the body count, and that the boolean
  difference `original - result` is close to zero.

## Tools considered

- [sculta](https://github.com/wrong-nebula/sculta) (checked 2026-12-13): a headless
  polygon modeller with STL inspection and STEP export. It does not recover
  parametric features from a mesh or write SolidCraft designs, so it is not used.
- build123d: not needed. SolidCraft's own kernel does the B-rep work and the
  verification runs on its STL export.
