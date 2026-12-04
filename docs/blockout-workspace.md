# Experimental shape workspace

Branch: feature/blockout-shape-edit-modes. Main and releases are unchanged.
Entry point: Hammerless > Blockout > Shape Workspace (Experimental).

## Interaction

Selection is the default. G/R/S use Hammerless transforms to move, rotate and scale whole shapes.
They show a green wire preview and only change geometry when confirmed. X/Y/Z
constrain the axis; typed values use Source units, degrees, or scale factors.
Movement uses the grid; rotation snaps to 15 degrees; scale snaps the resulting
bounds to the grid. Shift disables snapping. Ctrl while moving snaps the group
center to a surface or nearby face vertex. Enter/click confirms; Esc cancels.
Unconstrained movement uses the XY plane and rotation uses world Z. Shift+D
copies the selected shapes and their local cutters. D enters continuous drawing;
Esc cancels an unfinished gesture, then leaves drawing for selection.

Tab enters or leaves one editing scope. 1/2/3/4 select vertex/edge/face/whole-brush
selection types. Click a component, then G/E/B for move/extrude/bevel. Components can also be
pressed and dragged directly; release confirms. Edit-scope clicks do not change
Blender object selection, and viewport input is consumed by the workspace. C cuts,
Shift+O hollows, and Shift+D duplicates a picked brush inside the current object.
Operations return to selection after confirmation. X deletes a whole brush in
Edit Mode, not an individual vertex/edge. R/S remain whole-object operations.

D inside Edit Mode appends solid brushes to the current object. Tap Ctrl switches
between additive brushes and cutters; holding Ctrl retains snapping. A cutter
created inside Edit Mode is local to that object and follows its transforms.
A cutter created in Shape Mode is global and cuts newly overlapping objects.
Scope persists on the cutter. It does not change when Tab changes UI scope.
Missing local owners leave cutters inactive, never global.

A cutter can itself be selected in Shape Mode and edited with Tab. Drawing there
adds geometry to the cutter. There are no nested cutters. Local cutters can also
be edited through their owner's Subtract scope. Apply Cutters still applies all
cutters; per-object Apply is not implemented.

The viewport has a compact backed scope/tool badge at bottom-left, shortcuts in
the status bar, component hover highlighting,
and an overlay that dims other solid blockouts while editing. Surrounding geometry
remains available for snapping. The surface grid has an addon-level handler but draws only in the active blockout
viewport. It stays visible between tools within the workspace and disappears on exit. A real right-click popup dispatches workspace
actions. Keys are centralized; preferences for rebinding are still future work.

## Validation

Blender 4.4 isolated tests cover selection, D/Esc, popup rendering/action dispatch,
Tab, selected-face Move, operation completion, brush duplication, undo/redo,
local/global drawing scope, direct cutter editing, and overlay error checks.
Geometry checks cover local isolation, global overlap, parent movement, independent
source copies, brush appending, orphan safety and save/reload ownership.
Existing blockout export, jagged cutter and interaction regressions are retained.
Popup mouse-row hit testing and large-map interaction/performance need user testing.

## Remaining refinements

Multiple-component selection is not implemented: one picked component/brush is
used for an edit operation. Component rotation/scaling and shortcut preferences
are not included. The dim overlay is rebuilt at scope changes and after operations,
not continuously for external scripted edits. Surface-based selection of source
geometry still cannot edit a cut-created face directly; switch to its cutter.

Existing old/new bounds filtering limits recuts but scans objects to find targets.
A spatial index remains a profiling-driven optimization, not an established win.

Additional regression checks cover face/vertex/edge dragging, object-selection isolation,
grid lifetime, custom transform numeric input, preview cancellation, constrained matrices,
parented cutters, duplication and undo/redo. The badge placement was inspected in a
Blender screenshot. Large-map performance and all possible shortcut customizations
have not been exhaustively tested.

## Selection cues, constraints and hiding

Edit Mode initially selects vertices as the component type. All visible vertices
have dots; Edge mode draws dark edges. Hovered vertices/edges turn orange. Face
and object hover use a filled orange highlight. The editing grid is warm orange;
Shape Mode uses the blue surface grid. A backed shortcut strip sits above the
bottom-left mode badge.

X/Y/Z constrain brush movement, duplication and extrusion, as well as object
transforms. While a brush axis is active, type a distance and press Enter to
confirm. Face movement uses the axis displacement's normal component; extrusion
can produce an oblique prism along a world axis. Cut/drawing lines must stay in
their construction plane. Bevel and Hollow are thickness operations, not free
axis transforms. An axis that cannot change the selected face is rejected.

H hides, Alt+H reveals, Shift+H isolates. Shift+O activates Hollow. These are the
new workspace bindings; the legacy standalone tools remain separate. Hiding a
brush keeps its geometry available for export and preserves local cutter and
parent ownership. Duplicating/deleting an owner includes its hidden fragments.
Ctrl shortcuts invalidate the pending Ctrl tap before early-return handlers;
undo/redo no longer toggles Add/Subtract on Ctrl release.


### Selection and bevel polish

Shift-click adds/removes objects or components. Selected fills persist while hovering
elsewhere. G moves the selected components together. A face move affects only its
brush by default; L during face movement toggles all coplanar faces in the same
selected source objects. Copies are independent geometry, not linked instances.

Edit actions follow selection type: E on a face, B on an edge, Shift+O and
Shift+D on a whole brush. Hollow requires a selected brush. Single-component
operations are hidden for a multiple selection; G, Shift+D and brush hide/isolate support
multiple selections. Unsupported shortcuts are consumed without invoking Blender.

During bevel, the wheel changes segments (1–16) and never zooms. One segment is a
flat chamfer. Small bevels cap the actual segments to preserve the existing CSG
precision; the badge reports the effective count and a size-limit label.

Surface overlays use clip-space depth bias and retain depth testing. Vertex/edge
markers appear only during component selection, not while drawing or transforming.
Leaving the tool hides its grid and all its cues; background cutter updates continue.

C starts a line cut from any Edit selection mode, without a prior selection. Click
the start and end on the surface to cut through it. Esc leaves an active drawing
tool before C. This is separate from Add/Subtract Boolean drawing.


### Group copies and context menus

Shift+D copies all selected objects in Shape Mode and all selected whole brushes
in Edit mode. X/Y/Z constrains placement; the wheel adds copies between the start
and end positions for brush duplication. Copies retain independent geometry.

Right-click in drawing shows the allowed numbered shape choices and current tool
options. Mid-stroke shape switching explicitly cancels the unfinished shape.
Right-click during an edit offers applicable constraints, confirmation, cancellation
and segment/copy controls. Escape still cancels. The selection menu offers component
modes and compatible editing operations.

In Edit / Add / Brush selection, Convert to Subtract moves the selected source
brushes into a normal local cutter. It is hidden until Subtract mode and follows
the usual live cutter updates. Converting every brush retains an empty owner so
local scope is not silently changed into a global cutter.


### Edit cues, snapping and grouped operations

All Edit selection modes show the same dark edge outlines. Vertex mode adds orange
points at 6.5 pixels (30% larger), with larger selected/hover markers. Drawing and
active operations continue to suppress unrelated component cues.

Ctrl snaps edge/vertex moves and duplicates to exact geometry targets, including
positions between grid lines. Axis constraints project the snap onto the allowed
axis. Typed distances take precedence over snapping.

E extrudes selected faces with a shared distance along each face normal. Coplanar
faces stay aligned. An explicit X/Y/Z uses the same world displacement for every
face; an inward or tangent result on any selected face rejects the group. New faces
retain their source material. Shift+O hollows selected brushes with one thickness,
rejecting the group if any selected brush is too thin. X deletes selected brushes
while preserving unselected geometry. Bevel remains a single-edge operation.
