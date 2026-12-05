# Native navigation in Shape Workspace — 2026-12-05

In Object selection mode, top-row **2** invokes Blender's built-in Walk and
top-row **3** invokes Fly. Both also appear in the contextual menu and hints.
Edit mode retains 2/3 for Edge/Face, and drawing retains its shape-number keys.
Active geometry operations keep their own input handling.

The workspace remains underneath Blender's native modal operator. Navigation
controls, preferences, confirmation and cancellation are Blender's own. No custom
movement or view restoration is performed. The confirm/cancel click must not
select an object, open the workspace menu or exit the workspace.

Custom orange selection and hover overlays are suppressed while the native modal
is present in `Window.modal_operators`. Selection data remains intact; the grid
handler remains active. Checking native lifetime during drawing restores selected
highlights on the first redraw after navigation ends. Old hover highlights are
cleared because the view may have moved.

The isolated UI test `check_blockout_navigation_ui.py` passed in Blender 4.4.3
and 4.5. It invokes real native navigation, moves the view, confirms/cancels both
modes, checks selection and camera results, inspects custom highlight draw calls,
calls the independent grid handler, and verifies Edit/Draw number-key behavior.
This verifies default keymaps; customized user navigation keymaps remain native.

## Player eye height

Workspace Walk uses the Blockout player-reference height minus 9 Hammer units,
clamped to at least 1 unit. The default 71-unit reference therefore gives a
62-unit preview eye height. Treat 62 as a game-height assumption (90% subjective
confidence): game-specific indexed references support it, but no live game
measurement or accessible canonical Valve definition was obtained in this pass.

The value is divided by Hammerless units-per-meter, then multiplied by Blender's
scene scale only when its unit system is enabled. Blender's
[4.4.3 Walk source](https://github.com/blender/blender/blob/v4.4.3/source/blender/editors/space_view3d/view3d_navigate_walk.cc)
was read to verify both the inverse scene-scale factor and the one-time copy of
the view-height preference into native modal state. A `finally` block restores
the original preference immediately after invocation, even on refusal/error;
active Walk retains its copied height. No preferences file is saved.

Gravity, movement speed and Fly preferences are unchanged. Height determines
floor clearance in gravity mode and the offset for native teleport; it does not
force a free-navigation camera onto the floor.

`check_blockout_walk_height_ui.py` passed in Blender 4.4.3 and 4.5: actual native
floor clearance under None/Metric/Imperial units, differing Hammerless scales and
custom player height, preference restoration during/after navigation, confirm,
cancel, injected refusal/error, and untouched Fly. The prior navigation UI
regression passed again in 4.4.3. Independent review confirmed copy/scaling and
restoration behavior; exact in-game eye height remains unmeasured.
