# Cutter history investigation, 2026-12-05

The reported failure was a native Blender crash after cutter edits, especially
redo following a successful undo. An additional sequence involved cancelling an
invalid zero-height extrusion, then undoing. Simple fixtures did not reproduce
the native crash. A saved user map with compound receivers and local cutters did.

## Reproduction and evidence

`tests/blender/check_blockout_complex_history_ui.py --scene <copy.blend>` loads
without scripts and never saves the scene. It extends existing cutters through
the production mesh writer, then sends actual workspace Ctrl+Z/Ctrl+Shift+Z input.
Every history step checks fingerprints of all Blockout results and cutters.

On the same frozen scene, installed commit 278c59e crashed in its first history
cycle. The revised code passed 24 cycles on Blender 4.4.3 and 24 on Blender 4.5.
The user's map is a local test artifact, not a repository fixture.

Crash entry points included the grid draw callback and decal dependency-update
handler reading Object.data after history restoration. Disabling the decal
handler moved the failure to another mesh getter; it did not fix the problem.
Calculation-only runs with native convex cutting passed 24 cycles. These facts
implicate mesh replacement/history lifetime more strongly than convex CSG, but
do not prove the absence of all native geometry defects.

## Changes

- Flush the evaluated view layer before freeing replaced transaction meshes.
  Rollback restores transient cutter caches after that flush emits its updates.
- Persist a cut-input signature with the certified result: source geometry and
  appearance, receiver transform, units, active cut material, and matching cutter
  planes. Restored matching results keep their mesh IDs. Native edits captured
  before the asynchronous recut still invalidate the signature.
- Recut the union of changed targets once, instead of rewriting objects once
  for changed cutters and again for changed receivers.
- Drop cached RNA before undo/redo, and rebuild the grid from the event loop,
  never from its GPU drawing callback.
- Record flushed, bounded local JSONL diagnostics around tool operations,
  cutting, mesh transactions and history. Logs use three locked process slots
  under the OS temporary directory's `hammerless/blockout-logs`; active sessions
  cannot overwrite one another. No scene geometry or uploads are recorded.

## Additional verification

- Native cutter transform/deletion undo and redo, including snapshots taken
  before the recut timer; unchanged result identity and cut material changes.
- Twelve committed-extrusion / invalid-preview / cancel / undo / redo rounds.
- Failure injection for initial recut, group conversion, hiding, deletion,
  affine transforms and selected Apply Cuts; no leaked transaction meshes.
- Straight drawing on an angled grid and native Save during selection, drawing
  and extrusion. Unconfirmed previews were absent from the saved file.
- Collection routing for solids, Detail, global/local cutters, ignored source
  collections and hidden/excluded ancestors.
- Nine logger tests, including abrupt process exit, rotation and I/O failure.
- Independent code review of the cache, cleanup ordering and collection routing.

This establishes the reproduced case, not universal crash freedom. Simultaneous
evaluated view layers remain an explicit coverage gap. Reproduction test
processes are isolated and owned by the Windows job runner, one at a time.
