# Shape Workspace structure and selection update — 2026-12-05

Implemented on `feature/blockout-multi-object-edit`, after the cutter-history fix
in `87a748b`. This update does not replace the legacy Brush Tools panel.

## User behavior

- **A** selects all eligible shapes in Object mode, or all components of the
  current type in the active Edit objects. Offscreen geometry is included;
  explicitly hidden brushes and objects outside the Add/Subtract scope are not.
- **Alt+A** deselects shapes/components. Edit membership stays intact.
- These shortcuts belong to idle selection mode. Drawing keeps its separate
  **A: Straight** shortcut, and active operations retain their own input handling.
- Switching Edit modes preserves selection through source topology. A face
  becomes its boundary vertices/edges. Only a complete selected boundary becomes
  a face; incomplete selections do not expand. Brush mode requires the whole
  brush. Per-object and per-source-brush identity remains separate.
- Object-mode context menu: **Join Selected Objects**. The active object survives
  with its settings/collections. Local cutters and hidden fragments transfer to
  it; local cutters can now affect overlapping brushes from any joined object.
- Edit-mode context menu: **Separate Selected Brushes**, only in Brush mode (4).
  One new object is created per source owner. It receives source brushes and no
  copied local cutters. Global cutters still apply. The original retains its
  local cutters/hidden fragments, even if it becomes empty. Detached objects are
  outside the original Edit scope; leave Edit mode to select them.

## Safety and review findings

Join rejects incompatible export settings, mixed solids/cutters, differing
cutter ownership, live modifiers, shape keys, cross-scene shared objects and
selected parent/child ancestry. A donor with Behaviours or Hammerless Logic graph
references cannot be deleted by Join; keep that object active or adjust the
reference first. No automatic graph-reference transfer is attempted.

Geometry, ownership and collection links roll back on failed restructuring.
Donors are destroyed only after successful writes; evaluated references are
flushed before orphan mesh IDs are freed. Separate rejects stale/invalid UIDs.

Independent static review found two concrete defects before installation: donor
logic loss and unassigned faces inheriting the first material. Both were fixed.
The shared brush writer now preserves actual empty material slots when assigned
and unassigned faces coexist, without adding slots to wholly unassigned meshes.

## Validation

- Blender 4.4.3 headless: structure ownership/materials/UVs, injected rollback,
  graph guards, selection conversion and selection-all scope tests passed.
- Blender 4.4.3 and 4.5: actual keyboard-driven selection-mode conversion,
  Shift-click deselection, A/Alt+A and Join/Separate with undo/redo passed.
- Existing rectangle selection (headless and UI), lifecycle and affine-transform
  regressions passed after the changes.
- Independent reviewer inspected production code and tests; runtime checks were
  run separately by the parent agent, one isolated Blender process at a time.

These are synthetic regression fixtures. This batch was not manually tested on
the user's open map; it does not establish that every undo sequence is crash-free.
The prior real-map cutter-history investigation is in `blockout-cutter-history.md`.
