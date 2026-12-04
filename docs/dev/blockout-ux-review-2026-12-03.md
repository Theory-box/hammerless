# Blockout UX review: proposals, not implemented

## Evidence and scope

Reviewed current workspace HUD/menu code and audit screenshots, and relevant
sections of primary BoxCutter and TrenchBroom documentation. This is a focused
documentation/code comparison, not hands-on competitor testing or a user study.
Documentation can lag installed product behavior. Blender manual pages were not
accessible through the primary reviewer's browser tool.

The independent reviewer also inspected Blender's
[status bar documentation](https://docs.blender.org/manual/en/4.1/interface/window_system/status_bar.html)
and [transform controls](https://docs.blender.org/manual/en/5.0/modeling/transform/modal_map.html).
Those are cross-version UX references, not verification of Blender 4.4 behavior.
Both reviews independently prioritized snap feedback, compact scope/selection
status, and explicit cancellation. The second review additionally recommends a
subtle hover-versus-selection distinction while retaining orange selection.

Sources:
- [BoxCutter menus](https://boxcutter-manual.readthedocs.io/en/latest/menus/)
- [BoxCutter hotkeys](https://boxcutter-manual.readthedocs.io/en/master/hotkeys/)
- [BoxCutter snapping](https://boxcutter-manual.readthedocs.io/en/latest/snapping/)
- [TrenchBroom manual](https://trenchbroom.github.io/manual/latest/)

BoxCutter documents a pre-draw menu and a smaller operation-specific helper;
its snapping guide shows Ctrl-held grid/target dots. TrenchBroom documents one
active modal tool, progressive cancellation, and movement trace lines made
thicker under axis constraints. These are useful precedents, not proof that
copying their controls will improve Hammerless.

## Recommended order

1. **Make snapping observable.** Show source anchor, acquired target, constrained
   axis and distance. Distinguish grid snapping from surface snapping and from
   no target acquired. Do not imply a snap merely because Ctrl is held.
2. **Clarify scope and affected selection.** Preserve the bottom-left location;
   add selection count and owner/scope when relevant. Explicitly distinguish
   selected-brush movement from coplanar movement and global from local cutters.
3. **Make hints readable.** Current code truncates long hint rows. Prioritize
   confirm/cancel/constraint/snap feedback, wrap within a small fixed row budget,
   and keep the complete valid action list in the contextual menu. Say Tap Ctrl
   for Add/Subtract and Hold Ctrl for snapping, wherever each actually applies.
4. **Keep cancellation predictable.** Explain what Escape will cancel at the
   current stage. Do not silently discard committed selection when canceling a
   preview. Avoid introducing another persistent editing mode.

Assumption (80% subjective confidence): clearer target/scope feedback will
reduce the reported uncertainty more effectively than another color scheme.
Basis: repeated user reports of mode and snapping confusion, and current HUD
limitations. Missing evidence: observed task completion with the revised UI.

## Bounded next validation

Prototype only the snap marker and compact status fields. Compare moving one
window to a doorway, extruding several faces, and canceling a draw operation.
Success means the user can identify target, affected geometry, and cancel result
without guessing. Preserve the established shortcuts during this comparison.

Defer cursor changes, additional mode hierarchies, and silhouette-rendering work.
The perimeter-wall tool is a separate functionality proposal, not a UX audit fix.
