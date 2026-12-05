# Blockout audit — December 5, 2026

Scope: cutter visibility and scope, modal modifier handling, undo/redo invalidation,
selection, cutting/inset plans, object transforms, duplication and rollback.

## Reproduced findings and fixes

- External Blender undo bypassed the workspace's Ctrl+Z refresh and left stale
  cached Edit outlines. Workspace-scoped undo/redo notifications now defer a
  refresh to the next viewport event. External history changes discard active
  child/transform previews so restored geometry cannot be edited using stale
  references. The workspace's own Ctrl+Z drawing workflow remains continuous.
- Shift+Ctrl could toggle Add/Subtract in selection and drawing. A Ctrl tap now
  excludes Shift, Alt and OS-key chords. Ctrl alone and operation snapping retain
  their existing behavior.
- Renaming an object during a transform preview caused a KeyError on commit and
  again during rollback. Transform snapshots now use object identity instead of
  names. Rename-before-commit and rename-before-failed-recut tests cover this.

## Verification scope

Read the relevant workspace, drawing, editing, cutter and transform code. Ran
isolated Blender 4.4 integration tests sequentially, including simulated viewport
input. Added an external-history/modifier regression and extended transform
coverage for renaming and rollback. Existing coverage exercises local/global
cutters, hidden brushes, ownership, materials, source geometry, cut scope,
inset center/border partitioning, border extrusion, cancellation and undo.

No additional failure was reproduced in the cutting/inset checks. A suspected
delete-last-brush visibility issue was not confirmed and was not patched.
These are synthetic scenes, not proof against every user-map or timing-dependent
failure. The user's intermittent cutter disappearance remains only partly
explained by the previously fixed toggle restrictions.

This batch stays on the fix branch. Do not change the installed addon during the
user's current testing session. Unrelated UX ideas remain subject to discussion.
