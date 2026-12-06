# Shape Workspace

Entry point: **Hammerless > Blockout > Shape Workspace** in the 3D View sidebar.
Shape Workspace is the primary Blockout workflow. The existing Brush Tools panel
remains available. The contextual Blockout panel and bottom-left viewport hints
show the tools available in the current mode.

Right-click the Shape Workspace button and choose **Assign Shortcut** to set a
personal launcher key. Blender stores the binding in its 3D View keymap. No
default key is reserved. Existing Quick Favorites entries continue to work.

## Selection and editing scope

The workspace starts in Object selection mode. Click to select; Shift-click adds
or removes selections. Drag empty space to box-select, Shift-drag to add, or
Ctrl-drag to remove. A selects all eligible items and Alt+A deselects everything.
Hidden brushes are excluded. Box selection reaches through visible brushes;
face selection uses face centers.

Tab enters Edit scope for the selected objects. Several objects can be edited
together while retaining their individual ownership. In Edit scope, 1 selects
vertices, 2 edges, 3 faces and 4 whole brushes. Switching component types carries
complete selections across the source topology. Tab leaves Edit scope; leaving
cutter Edit scope returns to Add mode.

Dark edges identify Edit scope and remain visible during drawing and operations.
Vertex selection adds orange points. Selected and hovered faces/objects have
filled highlights. H hides compatible selections, Shift+H isolates and Alt+H
reveals them. Right-click in selection opens the context menu.

## Drawing and transforms

D enters continuous drawing. Use the numbered shape choices shown in the panel
and viewport hints. During the first edge of a block, A toggles straight drawing.
The surface grid stays visible throughout the workspace. Alt-click aligns the
grid to a surface; brackets adjust its size. Shift bypasses grid snapping;
Ctrl acquires geometry snapping where supported.

Drawing in Edit scope adds brushes to the owner whose surface the gesture
started on. Drawing in empty space uses the active owner. New shapes and cutters
follow Hammerless's map collection organization.

G/R/S use Hammerless's move, rotate and scale operations. Shift+D duplicates
selected objects or selected whole brushes with independent geometry. X/Y/Z
constrain an axis; Shift+X/Y/Z constrain a compatible transform to the other two
axes. Typed values use Source units, degrees or scale factors. Ctrl snapping also
applies to component moves and duplication. Typed values take precedence.

Click/Enter confirms an operation. Right-click or Esc cancels an active operation;
in continuous drawing, Esc then returns to selection. Esc from selection leaves
the workspace. Ctrl+S and Save As remain available inside the tools.

## Edit operations

- G moves selected vertices, edges, faces or brushes. Components can also be
  pressed and dragged. Selection is retained after compatible operations.
- E extrudes selected faces with one distance along each face normal. Coplanar
  faces stay aligned. An explicit axis uses the same world displacement; an
  invalid inward or tangent extrusion rejects the group.
- B bevels selected edges. The mouse wheel changes segments without zooming.
  Small bevels can cap the effective segment count for geometric precision.
- P insets one convex face, splitting its brush into a separate center and border
  brushes. Select the border faces and extrude them to create perimeter walls.
- Shift+O hollows selected whole brushes with one thickness. It is only offered
  for compatible selections.
- C starts a line cut in Edit scope without requiring a prior selection. 1 limits
  the cut to the clicked brush; 2 cuts across the current editing scope. The panel
  and viewport hints show the chosen scope.
- X deletes selected whole brushes; it does not delete individual components.

Join in the Object context menu combines selected objects and transfers their
owned cutters and hidden fragments. Separate in Edit/Brush selection detaches
selected whole brushes without copying their previous owner's local cutters.
Global cutters can still affect the separated objects.

## Live cutters and Apply Cuts

Tap Ctrl while idle to toggle Add/Subtract in selection or drawing. Holding Ctrl
for snapping or another shortcut does not toggle the mode. Object-level Subtract
shows eligible global and local cutters; Edit scope shows cutters belonging to
the edited objects. Global cutters affect newly overlapping objects. Local
cutters follow their owner. Missing local owners never become global scope.

A cutter can be selected and edited like a shape. There are no nested cutters.
Convert to Subtract in Edit/Add/Brush selection turns selected source brushes
into a normal local cutter. Copies have independent source geometry.

The selection context menu offers Apply Cuts for selected objects or selected
whole source brushes. It also offers **Apply Cuts to Whole Edited Object(s)** for
recovering directly edited cut results. Shared cutters remain for their other
receivers. Direct edits to a generated cut result are protected from automatic
replacement; whole-object Apply explicitly commits the visible result.

Nearly flush cuts are retried with alternative convex splitting orders to avoid
thin generated partitions while preserving the geometry and material tags.
Genuinely thin geometry remains intact and is still reported by validation.

## Navigation and cleanup

In Object selection mode, top-row 2 starts Blender's native Walk and 3 starts
Fly. They keep Blender's usual navigation controls and confirmation/cancellation.
Orange selection and hover highlights pause during navigation. Walk uses an
approximate eye height derived from the Blockout player reference, without
persistently changing the user's navigation preference.

Leaving Shape Workspace removes its grid and selection overlays. Live cutter
updates continue when objects are moved using ordinary Blender tools. Undo/redo
refreshes cached outlines and cut results. Bounded operation and cut-result logs
help investigate failures without changing the saved geometry.

## Limits and future work

Box selection currently selects through visible brushes; it has no front-only
toggle. Inset is single-face/convex-brush only. Surface picking edits source
geometry, so cut-created faces are edited through their cutters. Shortcut
preferences and a full replacement for Brush Tools remain future work.

The earlier intermittent Edit-mode arch confirmation report remains unisolated;
wall-aligned regression checks pass. Large-map performance and every possible
shortcut customization have not been exhaustively tested.

See [the roadmap](dev/blockout-roadmap.md) and
[the UX review](dev/blockout-ux-review-2026-12-03.md) for deferred proposals.
