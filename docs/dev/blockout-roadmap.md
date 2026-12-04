# Blockout direction

Blockout is intended to become the unified brush-editing toolset. Keep the
existing Brush Tools panel and implementation available until its capabilities
and integrations have been deliberately covered; do not remove it merely because
the new workspace is now the primary blockout workflow.

Future work includes merge, operations on objects selected through Blender's
normal modes, booleans between those objects, and convex decomposition of arbitrary
meshes. These need individual validation rather than assuming current Blockout
already replaces every Brush Tools operation.

Next interaction feature: box selection within the current Edit owner. Hidden
brushes must never be selected or moved. Select-through for occluded vertices of
visible brushes is a separate option. Additive selection and moving multiple
selected vertices across the owner's brushes should support resizing a room.

Known report: intermittent arch confirmation failing in Edit scope remains
unisolated. Simple wall-aligned confirmation and undo tests pass; retain the report
until a failing scene is available.
