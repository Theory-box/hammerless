# Blockout direction

## Next-session discussion gate (John, December 3, 2026)

Work stopped for the night after publishing 0.20.42. When starting the next
implementation stage, revisit the UX review with John before implementing its
remaining proposals. Present the full list again, distinguish what is already
implemented, and ask which changes he wants one by one. These are discussion
options, not automatic authorization for the next batch:

- Snap feedback: source anchor, acquired target, active axis and distance.
- Contextual controls and readable, relevant shortcut hints.
- Scope and selection feedback: owner, component mode and affected count.
- Predictable cancellation and clear confirm/cancel guidance.
- Visual distinction between hover and persistent selection.

The contextual panel, Select/Draw buttons, cut-scope controls and right-click
cancellation already address parts of this list. See
`blockout-ux-review-2026-12-03.md` for the two reviewers' evidence and recommendations.
Do not assume all remaining UX proposals should be implemented next.

## Longer-term direction

Blockout is intended to become the unified brush-editing toolset. Keep the
existing Brush Tools panel and implementation available until its capabilities
and integrations have been deliberately covered; do not remove it merely because
the new workspace is now the primary blockout workflow.

Future work includes merge, operations on objects selected through Blender's
normal modes, booleans between those objects, and convex decomposition of arbitrary
meshes. These need individual validation rather than assuming current Blockout
already replaces every Brush Tools operation.

Box selection and multi-object editing are implemented in 0.20.44. Hidden
brushes are excluded. Box selection currently reaches occluded components of
visible brushes; a front-only option remains future work. Selected vertices can
be moved across the edited objects' brushes to resize a room.

Known report: intermittent arch confirmation failing in Edit scope remains
unisolated. Simple wall-aligned confirmation and undo tests pass; retain the report
until a failing scene is available.
