# Thin cut partitions and edited-result recovery — 2026-12-05

Two separate conditions were verified in frozen copies of John's saved scene.

* Brush.002 had two and Polygon had three generated pieces about 0.010743 game
  units thick. Source brushes were not thin. Door cutters at Z=16 intersected
  floors ending at Z=16.010742; the chosen convex partition peeled the overlap
  into thin sheets. Reordering subtraction planes keeps the same solid while
  attaching these regions to substantial pieces.
* Brush.003 had four bottom vertices moved down about 69.236 game units. Its
  six-brush source, transform, topology, and appearance were unchanged. The
  mismatch safeguard correctly preserved this visible edit. The original
  writer is unverified; current custom Move/Extrude update the source. Legacy
  Brush Tools and texture painting still have direct-result write paths and
  need a separate source-aware integration audit.

## Changes

`csg.subtract_stable` leaves healthy subtraction on the existing native path.
Only a result with a below-one-unit AABB extent attempts three axis-first plane
orders. Canonicalization retains the original winning material tags. Candidate
partitions must improve the thin-piece count without increasing thin-piece
volume, conserve volume, remain inside the target, and have disjoint interiors
outside the cutter within kernel tolerance. Certification has a 128-query budget
and a 32-piece ceiling. Failed checks retain the original result. Genuine thin
features are neither removed nor thickened. The live-cut input signature was
versioned so saved cached partitions refresh once without modifying sources.

Edit scope now exposes **Apply Cuts to Whole Edited Object(s)** separately from
per-brush Apply. It uses the owners of the selected components, or the active
edited owner when nothing is selected. This explicitly commits visible results;
it does not infer how to map arbitrary result edits back into source brushes.
Source and visible bounds both participate in cutter ownership/removal checks.
Hidden or stale targets remain refused; invalidated menu actions are cancelled.

A native Blender 4.5 crash during undo/redo followed by workspace exit was traced
to a stored ViewLayer RNA reference. Exit now resolves the current scene/layer
by scene identity and layer name instead of dereferencing the pre-undo layer.

`cut.result_mismatch` diagnostics record identities, hashes, and available tool/
operator context once per mismatch. Operator context is evidence, not proof of
which operation performed the write. Logs remain bounded and best effort.

## Validation

Native tests cover actual floor/cutter dimensions, true thin fins, original
appearance-tag precedence, unchanged healthy query count, and rejection of
invalid equal-volume partitions. Existing native CSG tests include 2,500 random
cases. The frozen scene export contains 221 brushes, all passing `check_brush`
after explicit Brush.003 recovery. Its visible fingerprint is preserved exactly;
only its four local cutters are removed, and all other sources/cutters survive.
The other five thin fragments disappear through live recutting, without applying
their cutters. No input .blend file is saved by these checks.

UI regression covers menu dispatch from vertex mode, partial/object apply,
invalidated actions, protected result preservation, undo/redo, and workspace exit.
This is geometry/export and UI validation, not a full BSP compile or game test.

## Remaining work

Do not clear conflict stamps or promote result fragments automatically: that
would risk losing edits or changing cutter behavior. Route legacy Clip/Hollow/
Merge through source-aware transactional writes first; Carve/Intersect need
separate operand/deletion handling. Texture changes require mapping face
appearance to sources, not merely restamping the generated result.
