# Contextual Blockout panel

Shape Workspace is the entry point. Within the workspace, Select and Draw (D)
remain at the top. The active mode is depressed; Select / Cancel returns from
an operation without committing its preview. No legacy shape launch buttons
are exposed.

- Selection: scope, Add/Subtract, selection count, and applicable shortcuts.
- Drawing: current shape and stage, the active solid/cutter number list,
  drawing modifiers, grid alignment guidance, and drawing settings.
- Editing: current operation, preview feedback, and applicable tool actions.
- Object transforms: transform status, constraints, numeric input and cancellation.

Grid settings remain accessible. Shape Sizes shows only parameters relevant to
the current drawn shape. Apply Cutters and scene setup utilities are hidden
during previews. The panel shows a notice when the workspace belongs to another
viewport. The viewport HUD and right-click menus remain available.

Validation: a windowed test exercises the panel content and real modal transitions
through selection, drawing, inset and object transforms. It confirms that returning
to selection cancels rather than commits, and checks that old launch buttons and
unrelated action hints are absent. Manual visual layout testing on John's panel
width remains useful; the content checks do not prove every label fits every width.
