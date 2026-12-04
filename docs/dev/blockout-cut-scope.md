# Cut scope

C remains available in every Edit selection mode. Object-mode cutting is not
enabled. Each new Cut defaults to **1: Clicked brush**. The first clicked point
identifies the source brush, and the second point defines the slicing line.
**2: All brushes in object** applies that plane to the other brushes in the same
edited object. It does not become a global cut.

The panel exposes both choices as buttons; the viewport badge shows the active
scope and the hint row lists 1/2. Scope can change before the first click or while
previewing the second point. Numbers 1/2 are scope controls during Cut, not typed
distance input. Axis constraints, Ctrl snapping and right-click cancellation remain.

Windowed regression checks cover both scopes, keyboard and panel switching,
preview recomputation, committing one versus two cuts, and single-step undo.
