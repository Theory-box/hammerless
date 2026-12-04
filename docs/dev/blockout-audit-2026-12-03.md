# Blockout audit, December 3, 2026

Two independent code reviews concentrated on modal input ownership, selection,
group edits, cancellation, and failure cleanup. UX changes are a separate phase.

## Corrections

- Preserve queued menu actions across release/navigation events.
- Enter Edit only on an actually selected object, not a stale active object.
- Pass sidebar/foreign-editor input through; reset pending Ctrl taps and drags
  when focus leaves. End child tools when their editor is replaced.
- Cancel grouped previews cleanly on undo and clear stale group snapshots.
- Return failed grouped edits to selection rather than retrying one target.
- Roll back partially constructed duplicate groups, including hidden dependents
  and private source meshes; restore prior selection and active object.
- Remove private source meshes after failed hidden-fragment creation.
- Refresh selection overlays after hiding/revealing and external owner deletion.

## Verification

Twelve headless regression suites passed: input scope, menu dispatch,
transactions, batch operations, snap/extrude, hiding, multi-delete, conversion,
scope, transforms, lifecycle, and hide rollback. Five windowed suites passed:
selection, cues, workspace editing, transforms, and multi-edit. Tests used isolated
Blender processes sequentially. Two viewport screenshots were visually inspected.
The windowed tests exercise grouped extrusion, grouped Hollow, cancellation,
undo/redo, bevel wheel consumption, and overlay cleanup.

This is not exhaustive testing of arbitrary maps or every GPU. General recut
does not provide universal rollback if mesh writes fail midway across multiple
objects. Ctrl surface snapping still targets visible solid geometry, not
wireframe-only cutters.

## Deferred functionality

Perimeter walls: select a floor outline, drag height, choose thickness, generate
walls without floor/ceiling caps. Before implementation, validate concave offsets,
narrow passages, holes, and whether thickness runs inward/outward/centered.
Do not implement as part of this audit.
