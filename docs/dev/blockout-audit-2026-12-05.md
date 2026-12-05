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

## Independent follow-up audit: open findings

Two further defects were reproduced. Neither is fixed by the preceding batch.
The `repro_` scripts below intentionally fail while the defects remain; they are
diagnostic reproductions, not passing regression checks.

1. **Delete failure removes cutter before the undo boundary.** An independent
   reviewer created a wall with a live cutter, gave the wall zero X scale using
   native Blender, then dispatched Object/Subtract Delete on the cutter. The
   cutter was removed before `blockcut.sync()` raised `Cannot cut zero-scale
   object: wall`; the operation's undo push was skipped. Reproduction:
   `tests/blender/repro_blockout_delete_failure.py`. The Edit last-brush path has
   similar ordering, but has not yet been reproduced. A preflight sync only
   addresses this trigger; it does not guarantee rollback after later failures.
   Next priority: design staged deletion or rollback with failure injection after
   intermediate changes, including ownership and hidden fragments.

2. **Disabling/re-enabling while Draw is active leaves a stale child reference.**
   The old `_draw['op']` survives class unregistration and prevents re-entry.
   Reproduction: `tests/blender/repro_blockout_reload_ui.py`. An attempted cleanup
   exposed a native Blender access violation when adding a new modal handler
   after live class unregistration/re-registration. That production change was
   reverted. Resolve the modal shutdown/class-unregistration ordering before
   treating a cleared Python reference as a complete fix.

The independent review additionally read grouped move/extrude/duplicate/hollow
commits, hidden split/reveal, recursive ownership, conversion rollback, and
recut planning/commit boundaries. It confirmed no additional failure in those
paths. Further useful coverage includes scene/editor changes during operations,
history/visibility combinations, and failures partway through multi-object edits.
No percentage-complete estimate is supported by this targeted coverage.

## Audit-only round: state boundaries and normal multi-cutter operations

The user requested both reviewers continue auditing and defer fixes. No production
files were changed in this round. All tests used isolated synthetic scenes, one
Blender process at a time. The UI reproductions use simulated viewport input;
native rename, hide, transform, scene and view-layer changes are made through
Blender's data API between input events.

Five additional issue groups were reproduced:

1. **Scoped drawing can retarget a different object after a rename.** While
   drawing inside A, rename it and give B the name A. `owner_name` and the child's
   `workspace_scope` resolve by name, so the workspace switches owner and the
   drawn brush is appended to B. This is separate from the already-fixed transform
   snapshot rename bug. Reproduction: workspace-state script, `rename` scenario.

2. **Native hide/transform changes leave stale Edit outlines.** After entering
   Edit scope, hide or move the owner using native data changes. Even after several
   timer events, `edit_edges` retains the old geometry instead of matching the
   visible object's current world-space edges. Reproduction: `hide` and
   `transform` scenarios. This confirms cache invalidation gaps beyond Ctrl+Z.

3. **Scene/view-layer switching during Draw can mutate an out-of-context owner.**
   Begin Draw inside A, then switch to another scene, or a view layer excluding A.
   Completing a brush changes the old/inaccessible A from 8 to 16 vertices before
   `append_shape()` errors trying to select an object outside the active view
   layer. No completed-operation undo push is reached. Reproduction: `scene` and
   `layer` scenarios. Context membership must be validated before mutation.

4. **Deleting two separate local cutter brushes aborts halfway in a valid scene.**
   In a solid's Edit/Subtract scope, select whole brushes in two cutter objects
   and Delete. After removing the first, `owned_dependents()` iterates stale
   view-layer entries and calls `.get()` on `None`. The second cutter remains;
   recut and undo recording are skipped. Confirmed by both direct modal dispatch
   (`repro_multi_cutter_delete.py`) and UI input (`multi-delete` scenario, with
   both cutters selected successfully). Unlike the earlier deletion failure,
   this requires no invalid transform or injected exception.

5. **Buried cutters can be visible and editable in scope but unpickable.** A ray
   intersects a visible accepted cutter directly, yet `blockgrid.cast(...,
   'CUTTER', ...)` misses it. Scene-ray rejection logs show the solid's cavity
   surface at effectively the cutter's hit location: the observed gap was below
   0.000001 Blender units, versus the 0.0001-unit skip step. Advancing past the
   rejected solid also skips the accepted cutter. The `cutter-pick` UI scenario
   demonstrates this; extending the cutters above the solid provides a passing
   picker control in `multi-delete`. This is relevant to inaccessible cutters,
   but does not establish why a cutter might be visually absent.

   Independent confirmation: `repro_buried_cutter_pick.py` uses a 10-unit solid
   and a centered 2-unit internal cutter. The scene reports only the solid at
   z=5, approximately 1, approximately -1, and -5. The filtered pick misses,
   although the direct cutter ray hits. Hiding only the solid makes the scene
   ray find the cutter, ruling out its WIRE/display flags as the cause in this
   reproduction.

State/UI reproductions are in
`tests/blender/repro_blockout_workspace_state_ui.py`, with the scenario passed
after `--`. They intentionally fail on the current implementation. The early
multi-delete UI attempt did not select two buried cutters and was not counted
as a deletion reproduction; the revised test verifies selection before Delete.

Positive independent coverage:
`tests/blender/repro_hidden_cutter_lifecycle.py` passes partial cutter hiding,
owner-group duplication with remapped hidden ownership, moving/revealing the
clone without changing the original, deleting the original's last visible
cutter brush while preserving hidden geometry, and revealing it afterward.
Static review found no additional concrete failure in normal Hide/Isolate paths.

Fix priority: incorrect-target/cross-context writes and partial deletion first,
then cutter picking and overlay invalidation. Live disable/re-enable remains an
open lifecycle issue requiring careful modal shutdown. The audit does not yet
cover every combination of native modifiers, file reloads, large maps, linked
data, arbitrary geometry or multiple windows. These limitations are not additional
confirmed defects.

## Audit-only round: selection validity, previews and recovery

Both reviewers continued without production changes. New confirmed behavior:

- **Hidden geometry remains editable through cached selections/previews.** Select
  A's top face, hide A through Blender's native object visibility, then G/Z/16/
  Enter: its top changes from 64 to 80 while hidden. Starting G before hiding and
  confirming afterward also changes the hidden mesh. This is a functional
  consequence of missing state validation, beyond the previously reported stale
  outlines. UI reproduction: `repro_blockout_selection_state_ui.py`, scenarios
  `hidden-before` and `hidden-during`.

- **Confirming a preview overwrites unrelated intervening source edits.** Start
  a top-face move G/Z/16, then change only the unselected bottom vertices from
  0 to -8 through Blender's data API. Enter restores the bottom to 0 while
  applying the captured move. The actual workspace selection/confirmation path
  was used, with no injected exception. The intervening edit is an API change,
  not a claim that ordinary native Edit Mode remains active alongside our tool.
  `repro_native_edit_during_preview_ui.py` confirms the numeric loss. Captured
  source plans lack a revision check for uncut geometry.

- **Closing the active viewport strands workspace state.** With Draw active,
  split the viewport and close the original area. The original area is verified
  absent from the screen, but workspace state and history hooks remain. Starting
  Shape Workspace in the surviving viewport returns the warning to leave the
  current tool first. Child drawing handlers were removed. UI reproduction:
  `repro_blockout_editor_transition_ui.py`, `close-area` scenario.

- **A failed first recut commit leaks a source mesh (fault injection only).**
  Inject a `write_brushes()` failure after `_commit()` allocates a new `.uncut`
  source. `blockedit.write()` restores visible geometry and clears its source
  property but leaves the new source mesh with zero users. Confirmed impact is
  an orphan datablock; no ordinary UI trigger for the injected exception has
  been established. Reproduction: `repro_first_recut_failure.py`.

Positive checks and rejected candidates:

- Clearing/toggling an axis invalidates or recomputes the typed move preview;
  cancellation leaves the original geometry intact (`axis-toggle`).
- Cancelling after a native mesh change preserves that change
  (`cancel-native-change`). This contrasts with the confirmation failure above.
- Switching the viewport to Text Editor and entering native Blender Edit Mode
  both shut down parent/child tools, remove history hooks, restore gizmos, and
  preserve the requested native mode. Only area closure failed in this set.
- Injected failure on the second target of a grouped cutter extrusion restores
  the first cutter and affected solid's world-space faces, materials and corner
  UVs, source association and mesh count. Duplicated source/result meshes are
  independent. `repro_group_rollback_integrity.py` passes. An initial raw
  fingerprint mismatch reflected ordering/representation, not semantic loss,
  and is not reported as a defect.

The tests are synthetic isolated Blender checks. Positive recovery evidence
does not establish atomicity for every possible native exception; the injected
source-mesh leak should be kept distinct from normally reachable state bugs.

## Audit-only round: transform geometry and export integration

Both reviewers expanded into transform preview/commit agreement, geometric
read/write roundtrips, smoothing metadata and map extraction. No production
changes or installed-addon changes were made.

Three further findings were reproduced:

1. **World-axis scaling of a rotated brush does not commit its preview.** On a
   size-2 cube, rotate Z45 then scale X2. The preview's expected volume is 16,
   but the committed transform produces approximately 20; maximum vertex
   disagreement is 0.823 Blender units. Rotate Z30 / scale Y0.5 also disagrees.
   Controls with an unrotated axis scale or rotated uniform scale pass.
   `repro_rotated_axis_scale.py` exercises the real transform session. The
   simulated-key UI reproduction `repro_rotated_axis_scale_ui.py` confirms
   R/Z/45/Enter then S/X/2/Enter differs from the preview on a 128x64x64 brush
   by up to 78.596 game units. The preview uses an arbitrary composed world
   matrix, while assignment to object transforms cannot retain the resulting
   shear. A future fix must make preview and committed geometry agree, rather
   than merely changing the displayed numeric value.

2. **Partial Hide resets export smoothing.** A two-brush mesh with smooth faces
   exports smoothing group 1 before hiding. Hiding one brush changes both the
   retained and hidden faces to HARD (2147483648), although hiding should not
   alter their shading. The brush read/write records carry material, UV and
   painted state but omit smooth-face/sharp-edge state. Tested without native
   modifiers in `repro_hide_export_smoothing.py`. The supported exporter consumes
   these values through `brushshading.groups`.

3. **Export Selected loses excluded local cutters.** With a map collection set,
   put the selected solid's local cutter in an excluded child collection. Full
   map visibility preparation includes it and gives volume 384; the actual
   `export_selected()` path passes volume 400 to its writer instead. That path
   calls cutter preparation outside the full-map visibility wrapper. The writer
   was intercepted to inspect extracted map data, not replaced for extraction.
   `repro_blockout_export_integrity.py` reproduces this distinction. This is not
   a general full-map export failure.

Positive controls:

- Hidden blockout solid fragments are included in extraction; live cutter
  objects are excluded as solids. Full-map visibility preparation includes the
  excluded local cutter and restores collection exclusion afterward. Apply
  Cutters retains volume 384 and removes source/cutter state.
- `repro_transformed_brush_roundtrip.py` passes world-space geometry, convexity,
  material, UV and painted-face checks for identity, reflection, nonuniform
  scale, and a nonuniformly scaled/rotated parent. Tolerances account for the
  existing 0.01-game-unit source quantization. It does not claim smoothing
  preservation (which has a separate confirmed failure above).

The existing shape stress test was run with `nocompile`, without starting the
game or compiling a map. It exercised 15,360 deterministic plus 3,552 random
ready shapes and read back 144 convex objects. Its overall result is **failed**:
18 POLYGON object fixtures omit the required polygon point list. Those fixtures
also lack points in the carving section. This is a test-coverage defect, not
evidence that properly drawn polygons fail. No other failure category was
reported. Do not describe this run as a clean full-suite pass or complete polygon
coverage; valid polygon fixtures still need to replace those cases.

## Implementation and regression follow-up

Implemented in the 0.20.43 preparation branch after John authorized the fixes:

- `blocktransaction` keeps geometry/source meshes and object links recoverable
  until grouped deletion and recutting succeed. Failure injection after the
  second commit confirms that the first commit also rolls back; first-recut
  source allocations no longer leak.
- Cutter picking directly intersects eligible cutter meshes, including buried
  and coincident faces, with scope and viewport visibility filters.
- `blocksession` binds scope to object identity, validates saved preview sources,
  and watches scene, view-layer and viewport lifetime. Parent/child cleanup also
  retains native modal classes until Blender releases their callbacks during
  disable/re-enable. Tests cover immediate re-enable and deferred unregister.
- Idle overlays refresh after external history, native edits and hiding,
  including isolated cutters. Stale/hidden selections cannot authorize writes.
- Rotated world-axis transforms preserve their affine preview by baking only
  residual shear into private geometry; child parent-inverse compensation and
  rollback preserve local cutters, hidden fragments and linked users.
- Brush reconstruction retains smooth/sharp flags; preview fingerprints include
  those flags. Export Selected shares full-map visibility preparation for local
  cutters and restores visibility on failure.
- Polygon stress fixtures now contain valid point lists: 17,280 deterministic
  shapes, 4,000 random shapes, 162 object roundtrips and 27 carves passed with
  compile skipped. This is geometry coverage, not an in-game full-map test.

Box selection was explicitly requested in this implementation batch. Empty-space
drag replaces selection, Shift-drag adds and Ctrl-drag subtracts. Plain component
drag remains move; cancel restores the selection preceding the gesture. Selection
is scoped to the active object in Edit mode and excludes hidden objects/fragments.
It selects through eligible source geometry so a building cross-section includes
back-side vertices. Source indices distinguish touching brushes with shared
corners. Face selection uses projected centers; whole brush/object selection uses
projected surfaces. A front-only option remains future work.

New headless component tests and simulated-input tests cover replacement,
addition, subtraction, cancellation, object scope, hidden exclusions, and G/X
movement of a cross-section across touching brushes. Existing selection/polish,
multi-extrude/hollow, external undo/redo and cutter-mode UI checks also passed.
The independent reviewers examined the combined selection, transaction, source
identity, lifecycle, transform, picking and export paths. Their isolated-cutter
refresh and Local View visibility findings were incorporated in this batch.

Claude's tested jagged/star-cutter fix `7ff6431` is already an ancestor of
`13b0458` (main on GitHub when checked) and this branch. Installed source was
compared with the checkout; no unknown installed changes were found after
accounting for line endings and today's not-yet-installed audit fixes.

The earlier intermittent wall-aligned arch report is still unisolated. The
passing simple arch controls do not establish that every possible arch setup
works. No user's map or running Blender session was used for these regressions.

Final release checks: `tests/blender/run_tests.py` passed 87/87 on both Blender
4.4.3 and 4.5. Core tests passed 230 cases with native code (2 skipped) and the
Python fallback (6 skipped). After the final identity-cache optimization, the
session, renamed-owner and external-history tests passed again. Box-selection
UI, affine-transform and shading regressions also passed on 4.5. The rotated
click/box identity regression now derives tolerance from `blockcut.SNAP`
(1/1024 game unit), and confirms adjacent source-grid corners stay distinct.
