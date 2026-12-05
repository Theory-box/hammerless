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
