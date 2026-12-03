# Experimental shape workspace

Branch: feature/blockout-shape-edit-modes. Main and releases are unchanged.
Entry point: Hammerless > Blockout > Shape Workspace (Experimental).

## Interaction

Selection is the default. G/R/S move, rotate and scale whole shapes. Shift+D
copies the selected shapes and their local cutters. D enters continuous drawing;
Esc cancels an unfinished gesture, then leaves drawing for selection.

Tab enters or leaves one editing scope. 1/2/3/4 select vertex/edge/face/whole-brush
selection types. Click a component, then G/E/B for move/extrude/bevel. C cuts,
H hollows, and Shift+D duplicates a picked brush inside the current object.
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

The viewport has a persistent scope/tool badge, component hover highlighting,
and an overlay that dims other solid blockouts while editing. Surrounding geometry
remains available for snapping. A real right-click popup dispatches workspace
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
