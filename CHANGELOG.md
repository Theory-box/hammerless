# Changelog

## Unreleased

- Blockout: dark edit edges in every component mode with larger orange vertices; Ctrl snapping for edge/vertex, axis and duplicate placement; multi-face extrusion and multi-brush Hollow/Delete.

- Blockout: duplicate selected brush groups, context-sensitive drawing/edit popups, and Convert to Subtract for selected additive brushes. Line cut remains available in every Edit selection mode.

- Blockout selection overlays use depth bias and retain selected highlights alongside hover. Shift-select moves multiple components; face moves default to one brush, with L toggling coplanar movement. Bevel wheel controls curved segments without zooming. Tool hints/menu entries follow component compatibility; the grid and component cues stop outside their tool scope.

- Shape Workspace: vertex dots, dark edges, filled hover highlights, edit-grid tint and an in-viewport shortcut strip; brush-axis constraints with typed distances; H/Alt+H/Shift+H hiding and Shift+O Hollow; fixed Ctrl+Z accidentally toggling Add/Subtract. Hidden brush pieces preserve cutter ownership and duplication.

- Shape Workspace polish: stable addon-level surface grid, isolated component selection, direct component dragging, backed mode badge with separate status-bar hints, and custom grid-aware G/R/S transforms with numeric/axis constraints, surface snapping and cancellable previews.

- Experimental Shape Workspace: selection-first G/R/S and Shift+D, continuous D drawing, scoped Tab editing, local/global cutters, component hover cues, outside-object dimming, and a right-click action menu. Available separately from the existing drawing tools.

- Blockout cutters now follow ordinary Blender transforms and deletion, including deleting the final cutter. Build/export flush pending cuts before reading the map.
- Direct mesh or face-texture edits to cut results are preserved: recutting pauses with an explicit warning until Apply Cutters commits the visible edits. Existing saved cuts are validated before adopting the new change tracking.
- Apply Cutters includes newly reached objects. Cut-created faces explain how to edit their cutter or apply it first. Cuts are planned before committing meshes, so calculation failures preserve the previous result.

- Blockout: fixed a jagged cutter tearing what it cut (a piece shot off to the end of the world). The shapes are now read on exact coordinates before they are cut, and a piece that leaves the brush it came from is never kept.
- Blockout: the changing tools (move, cut, hollow, bevel, duplicate, extrude) stay on after a change, for the next one. Esc, right mouse or the tool's key again goes back to drawing.
- Blockout: a **Polygon may have dents** (an L, a star, a jagged hole). It is split into as few convex brushes as it takes, in one object; as a cutter it cuts the whole outline. Only a line crossing the outline is refused (it turns red). A yellow ring marks the first corner: click it to close the outline.
- **Blockout: shapes per mode; an arch in cutter mode is the opening.** In cutter mode the shapes are 1 Block, 2 Polygon, 3 Arch, 4 Cylinder, and an arch drawn in a wall is the round opening itself. In normal mode they are 1 Block, 2 Polygon, 3 Arch, 4 Stairs, 5 Ramp, 6 Cylinder, 7 Room. Doorway and Window are off the lists for now (walls with an opening already in them are gone: draw a wall, then cut the opening with a Block cutter).
- Blockout: **Apply Cutters** in the Blockout panel makes every cutter's hole permanent and removes the cutters.
- **Blockout: cutter mode.** Tap Ctrl in the blockout tool (tap again to go back). Shapes drawn in it are cutters: they stay as wireframes (shown in cutter mode only: in normal mode you see just the holes) and are cut out of every blockout object they reach, and the walls keep their whole shape underneath. Move a cutter (M), change it, duplicate it or delete it (Ctrl+right click) and the hole follows; delete it and the wall is whole again. In cutter mode the tools only see cutters, in normal mode only blockouts; changing a cut wall changes its whole shape and the holes stay. Cutters are never built into the map. This replaces holding Ctrl to carve a block for good; holding Ctrl still snaps to brushes. Direct edits to a cut result now pause recutting until Apply Cutters commits them.
- Blockout: Move has **4 = a whole brush** (next to 1 corner, 2 edge, 3 side): click a brush and move it on the grid of the face you clicked.
- Blockout: a **Polygon** shape (key 2). Click a corner at a time on the grid; click the first corner again or press Enter to close it, then set its height. It is always one convex brush: a corner that would make it concave or cross itself turns the outline red and can't be clicked. Backspace takes a corner back. Ctrl at its first click carves it, like a Block.
- Blockout: Wall and Floor are gone from the shape list (a Block does both). Keys are now 1 Block, 2 Polygon, 3 Doorway, 4 Window, 5 Arch, 6 Stairs, 7 Ramp, 8 Cylinder, 9 Room.
- **Blockout: delete, hide and show brushes with the right mouse button.** In the blockout tool, Ctrl+right click deletes the brush under the mouse (one brush of its object; the object goes with its last brush). Shift+right click hides that brush in the view (it becomes a hidden object of its own, named after its object with .hidden): the mouse then goes through it, and it is still built into the map. Alt+right click shows every hidden brush again and puts it back in its object (it used to put the grid back to the world's: Alt+click on empty space does that).
- **Blockout: Duplicate (D) and Extrude (E), and Move takes corners and edges.** D: click a shape, move the copy on the grid (the picked face's grid, else level on the world's), click; the mouse wheel sets how many more copies go evenly in between. E: click a face, pull it out, click: a new brush on that face. In Move, 1 = a corner, 2 = an edge, 3 = a side (as before); a corner or edge moves on the grid of the face it was picked on and stops where the brush would stop being convex. Esc in one of these tools goes back to drawing the shape you had.
- **Blockout: four tools to change shapes already drawn, inside the blockout tool.** M moves a side: point at it (every face of the object in that plane lights up), click, move, click; Ctrl takes the level of what the mouse is on. C cuts (C no longer switches add / carve: Ctrl at a block's first click carves, or start the tool from Carve): click two points on a face and the object is cut along that line, straight in from the face (only that object). H hollows: click a shape, move for the wall thickness (it starts at Wall Thickness), click. B bevels: point at an edge, click, move for the size, click (a flat cut across the corner). All on the grid, Shift off it; after one change the tool goes back to drawing (so do the same key again, Esc and right mouse). Brushes stay convex, and only blockout objects are changed.
- **Blockout: the grid on blockouts is on by default** (O turns it off), a shape stays a flat outline until its height is drawn, and Alt+click on empty space goes back to the world's grid.
- **Blockout: shapes are drawn as a line, then a width, then a height.** Click where the shape starts, click where its length ends (anywhere on the grid, so the line can be at any angle), then move and click for its width, then for its height. Angled walls and blocks are drawn directly. Stairs and ramps climb from the first point to the second (R, turn, is gone; F still flips them). Walls, doorways and windows skip the width step: theirs is Wall Thickness. The width is counted on the grid from the line.
- **Blockout: an arch can be drawn straight into a wall.** With Arch, click one end of the opening's top edge on the wall's face, click the other end, move down and click for how far the arch comes down, then click again: it starts as deep as the wall is thick ("Through the wall"), or move the mouse to set another depth.
- **Blockout: Arch is now only the round top of an opening.** It used to be a whole wall with an arched doorway in it. Now it is the curved piece alone, as long and as tall as you draw it, so it goes over a doorway of any size. New setting Arch Crown: solid left above the top of the opening (0 by default).
- **Blockout: Ctrl snaps to the brush you point at.** Hold Ctrl at any step of drawing a shape. At the first click and while drawing the footprint: on a corner of another brush the shape's corner goes to it; near an edge it lines up across the edge and still follows the mouse along it; on a face it sits flush with the face. While setting the height: near the top edge of a wall gives that wall's height, on a floor or a top face gives that level. A yellow mark shows the point taken.
- **Blockout: Shift draws off the grid** (this was Ctrl).
- **Blockout: Ctrl held at a block's first click carves it.** The marker turns red while Ctrl is down; click, let go of Ctrl, and that block is cut out of the brushes it touches. The next shape is added as usual. Blocks only: the other shapes are still carved with `C`. For the other shapes, Ctrl at the first click snaps the starting corner.
- **Blockout: a ruler and named heights while drawing.** The footprint's length and width are written on its edges. While the height is set, a ruler stands on the shape's nearest corner (a tick per grid step, numbered every fourth, the height at its top). A height close to one the game cares about is taken exactly, with a blue line round the shape and its name by the mouse: Step up 18, Window sill 40, Crouched player 55, Jump onto 64, Player 71, Window top 88, Door 104 (from the Sizes and Player settings). Ruler and Snap to Heights can each be turned off in the Blockout panel; Shift also skips the named heights.
- **Blockout: a grid on blockout objects (O).** While the tool is on, O (or Grid on Blockouts in the Blockout panel) shows the drawing grid on every blockout object, like a grid texture would, but nothing is added to the objects. A faint line per grid step, a strong line every 64 units. On the wall under the mouse the strong lines are numbered from the wall's bottom left corner, and the mouse's place is written next to it ("48 across, 40 up"). On a turned block or a slope the grid runs along the block's own edges from its corner, and the tool draws on that same grid there.
- **Blockout: shapes are tagged, and only blockout objects are carved.** Every shape the tool makes is marked as a blockout object. Carving leaves every other mesh alone (a sculpt, a model) and says so. Shapes drawn with an older version are not marked: select them and press Mark as Blockout in the Blockout panel (Unmark takes it off again).

## 0.20.41 (test release, 2026-11-30)

- **Blockout (new panel): draw shapes that are convex brushes.** Draw Brush has grown into a blockout tool. Click a surface, move and click for the footprint, move and click for the height, and the tool stays on for the next shape. Ten shapes: Block, Wall, Doorway, Window, Archway, Floor, Stairs, Ramp, Cylinder and Room. Each is built from convex pieces from the start, one brush each: a doorway is three boxes, stairs a box per step, an archway a brush per segment.
  - Keys while drawing: `1`-`0` or `Tab` pick the shape, `C` switches between adding and carving, `F` flips (stairs and ramps climb the other way, a wall's thickness goes to its other side), `R` turns a quarter, `[` `]` change the grid, `Ctrl` turns snapping off, right mouse or `Backspace` drops the shape being drawn, `Esc` leaves. The view can be moved while the tool is on.
  - Carve works with every shape: the brushes it touches are cut into the convex pieces round it.
  - Sizes and Player settings, with the game's own as defaults: the survivor is 32 wide and 71 tall (55 crouched), walks up steps of 18 and gets onto ledges of 64; the door opening is the game's interior door, 56 x 104. Stairs take their step count from Step Rise and never pass the player's Step Height. While you set a block's height the header says whether the player walks up it, jumps onto it, or can't.
  - Player and Crouched reference boxes at the 3D cursor, never built into the map.
  - Changed from Draw Brush: the mouse wheel zooms the view again (use `[` `]` for the grid), and the tool no longer ends after one shape unless Keep Drawing is off.
- **Blockout: undo and redo.** Ctrl+Z while the tool is on takes back the last shape or carve and the tool stays on; Ctrl+Shift+Z brings it back; Ctrl+Z while a shape is being drawn drops that shape. After leaving the tool, each Ctrl+Z takes back one shape (the first one used to do nothing).
- **Blockout: draw on a face's grid.** Alt+click any face while the tool is on and shapes are drawn on that face's plane from then on, past its edges and over empty space, with the grid lined up with the face's longest edge and counted from one of its corners (so a turned or sloped brush gets a grid that fits it). The grid shows round the mouse. Alt+right click goes back to drawing on whatever is under the mouse, on the world's grid.
- **Blockout: click, not drag.** A shape is drawn with clicks: click where it starts, move, click for its footprint, move, click for its height. Nothing has to be held down.

## 0.20.40 (test release, 2026-11-20)

- **Custom see-through textures no longer cast solid shadows.** The light compiler read materials and textures only from the game's packed files and the `left4dead2` folder, so a prop or brush whose alpha-tested or translucent material lives in your own content folder (one added to `gameinfo.txt`) was treated as solid: decal planes on a window prop threw dark blocks on the wall, tree cards cast solid shadows. The build now tells the light compiler those folders (also for live lighting).
- **Light bake on slower graphics cards.** The GPU light compiler sent its work in jobs sized for a very fast card; on a card many times slower one job could run past the two seconds Windows allows, the driver was reset and the bake stopped with `GPU: vkQueueWaitIdle(queue) failed (-4)`. Jobs are now sent in parts sized to the card: they start small and follow the time they take. The lighting is the same to the byte whatever the parts (checked against the previous build, and with the parts forced tiny).
- A GPU failure during the bake now says what happened and what to try, in place of the raw Vulkan call.
- **Quiet until used.** In a Blender file that doesn't use the add-on, it now does nothing you can see: the Sky view (Environment > Show in Viewport) is off by default, so no skybox appears in every new file and the game's files aren't read at startup. Turn it on in a map file as before; a file where you never changed it now opens with it off.
- **No build folder until something is built.** Looking at the Hammerless panels or views in a saved file no longer creates `hammerless_build` beside it; Build, Export and bakes make it when they write.
- **"patch name too long" says what to do.** The compiler names its copies of some materials with the map's name in front, sometimes twice, and the whole name has a 127 character limit. The error now names the material and says by how many characters to shorten the Map Name.

## 0.20.39 (test release, 2026-11-20)

- **A failed build keeps its logs.** When a build fails (the map's checks, the compile, an unexpected error), its logs are copied to `failed builds/<date time> <map name>/` in the build folder before the next build writes over them: the build log text, the compile's step-by-step log, the problem list, and the versions and settings it was built with. The newest 30 are kept. Cancelling a build keeps nothing.
- **Settings > Developer.** Buttons that open where each log is: Failed Builds, the Build Folder, Save Build Log (writes the `hammerless_log` text to a file and shows it), the Freeze Log, and the game's console log.
- **Compiler errors take you to the spot.** When a compiler error says where it is (for example `Overlay touching too many faces`, which names the overlay's material and position on its next line), the Problems list entry now carries that place: clicking it moves the 3D cursor and the view there and selects the entity standing at it (the overlay, a prop). The message also shows the compiler's detail line. Before, only errors naming a brush could be clicked.

## 0.20.38 (test release, 2026-11-20)

- **Export VMF: All or Selected.** Settings > Game & Folders now has two buttons. All writes the whole map as before. Selected writes only the selected objects to `<map name>_selected.vmf` in the build folder, to open or paste into another map in Hammer: just those brushes, terrain, props, entities and lights. Nothing a whole map needs is added (no sky box, sun, Director, spawns or helper entities), logic graphs aren't compiled into it, and the map's own file and the game aren't touched. In an imported map the selected brushes are written as they were imported, with your edits; selecting one part of a brush entity brings the entity with just that part.

## 0.20.37 (test release, 2026-11-20)

- **Your own content folders are found.** Folders added to the game's `gameinfo.txt` search paths (the usual way to keep custom textures and models apart, e.g. `left4dead2_custom`) are now read like the game reads them: an imported Hammer map shows its custom textures and props, and they appear in the material and model browsers and pass Build's checks. Before, only the game's packed files and loose files in `left4dead2` itself were seen. Editing `gameinfo.txt` is picked up without restarting Blender.

## 0.20.36 (test release, 2026-11-19)

- **Logic: the Vector Math node no longer stops the script when a position is missing.** A graph that measured the distance to an entity that had gone (killed, removed, swapped for another) threw a script error every time it ran; the Sleepers example did so on every tick once a sleeper woke. A distance to nothing is "very far", a length or dot product 0.
- **The "Witch Guards the Gate" example works again** (it exported nothing: its Behaviour sat on an empty that isn't built). It is a world graph again.
- The build warns when a Behaviour is on an object that isn't built into the map (it did nothing, silently).
- Tests: the in-game example regression knows Behaviour-based examples (50 pass, 2 fail, 10 need real play); a new check builds and exports every example on its own.

## 0.20.35 (test release, 2026-11-19)

Fixes from an audit on Blender 5.2 and 4.4.

- Blender 5: a particle effect converted from the old card kind kept its class and keys (they were lost).
- Blender 5.2: converting a preset to its single object, a particle card to a marker, or a light entity to a Blender light no longer leaves the new object linked twice in a collection (Organize Scene then stopped with an error).
- Texturing one of Make Collision's props textures its whole set again (only the picked one got the texture).
- Converting presets to their single object works again on Blender 4.x (every preset was skipped).
- Add Entity, presets, Draw Brush, the model browser, lamps and placed characters no longer stop with an error when the active collection is unticked in the Outliner.
- Example models keep their texture and glow on a Blender in another language.
- The build warns, by name, when the build folder, the Windows temporary folder, the add-on's folder or the game folder has characters the map compilers can't read, and says what to do.

## 0.20.34 (test release, 2026-11-19)

- **Convert to Brushes works on Blender 5.2**: its geometry library is now bundled for Blender 5.2's Python (3.13) as well as Blender 4.2-4.5's (3.11). The brush tools' tests (Convert to Brushes in every method, its worker processes, Carve / Clip / Hollow / Merge, Draw Brush) pass on Blender 5.2.4, 4.4 and 4.2.

## 0.20.33 (test release, 2026-11-19)

- **Fixed: Build & Play stopped with "'NoneType' object has no attribute 'lower'"** on a Windows in a language other than English (the check for a running game couldn't read Windows' answer).
- Unexpected build errors now name the kind of error and the add-on's file, line and function, and put the full details in the `hammerless_log` text for bug reports.
- Blender 5.2 LTS: the add-on loads, exports and runs Build & Play there. Known problem in this release: Convert to Brushes doesn't work on Blender 5.x (fixed in 0.20.34).
- The items below are new in this release and still very much work in progress.

- **L4D2 Preview render engine: live lighting.** In a Rendered viewport the engine shows the last build's map (game textures, its lightmaps, props, sky). *Lighting: Live* keeps the Hammerless light compiler running on that map (`hlvrad -live`) and the lighting follows light edits at a bake's quality: on a 2.4M-sample map with an RTX 4090 a moved lamp shows in about 0.04 s and settles in about 1 s, a sun edit in about 3 s. *Lighting: Baked* shows the last bake with a Bake button and runs nothing in the background. When Live can't start, the last bake is shown with the reason.
- Live settings: Live Quality (As Baked / Draft) and Update Pace (Fast / Balanced / Light, for slower machines).
- While L4D2 Preview is the scene's engine, the scene's Colour Management is kept at Standard, exposure 0, gamma 1, no look or curves (Blender applies those to what an engine draws); the scene's own settings are put back when another engine is chosen.
- Blender's material, light, world and data panels show while L4D2 Preview is the scene's engine.
- Every build writes each light entity's object name into the map (`_hlobject`), which live lighting uses to follow the scene's lights. The first build after updating is a full one.
- Known limits: only run on one NVIDIA RTX card so far (it uses Vulkan hardware ray tracing; AMD and Intel are untested); shows the last build's geometry; props keep the bake's light; area lights and emissive surfaces aren't followed live; a light with a pattern or switch makes all direct light again; about 1-2 GB of memory while live.

## 0.20.32 (test release, 2026-10-31)

- Expand reusable logic nodes with typed list tools, per-action cooldowns and change detection, and movement-goal observations.
- Add socket-connected Choose Action, Priority Actions, Sequence Actions and Finish Action nodes, with editable Wait and experimental Move to Position templates.
- Add shared position signals and action-owned destination claims, including expiry and automatic cleanup.
- Fix blood and other modulate decal previews disappearing over solid surfaces. Verified in the affected saved scene; modulation color is approximated for Blender's transparent overlay buffer.
- Add sampled area-light baking with shape, size, transform and power support, plus an Area Light entry in Add > Lights.
- Automatically bake connected material emission from supported shader inputs and game self-illuminated materials. Includes evaluated mesh geometry and instances; no separate emission toggle is required.
- Default new/unset scenes to Ray Traced (GPU) bounce lighting. Explicit saved bounce choices are preserved.
- Surface-light limitations: complex unsupported procedural emission graphs report warnings; moving emitters bake at their starting position; area/material emission requires rebuilding and is outside Live Light Mixing. Sampling is bounded for bake cost.
- The existing Fear Baked Light example remains experimental.

## 0.20.31 (test release, 2026-10-29)

- Add reusable World Queries nodes for navigation areas, nearby areas, path checks, and baked ambient lighting, plus a Game Time node.
- Add an **experimental Fear Baked Light example** for common infected, built from editable action nodes. It seeks darker reachable areas and holds a shaded position rather than immediately resuming the chase.
- Improve example defaults and setting help, and fix baked-light queries failing across map-script and action scopes.
- Experimental limitations: uses baked ambient probes, not flashlights or dynamic lights; holds position rather than finding a safe approach. Native AI can still interfere, and failed searches can release movement control.
- Existing saved examples retain their nodes and settings. Replace the old example and its unused action group to use the updated behavior.

## 0.20.30 (test release, 2026-10-29)

- Add reusable nodes for AI bot behavior: typed bot selections, update loops, socket-connected action groups, per-bot state, and editable Start/Update/Stop logic.
- Add managed property overrides with ownership checks, cleanup, and optional restoration on death, plus bot movement and attack commands.
- Validate incompatible bot/action selections and invalid execution paths at build time.
- Add human-only viewers to Seen By and improve obstruction checks.
- Fix addon startup by deferring automatic graph repair until registration has completed.

## 0.20.29 (test release, 2026-10-28)

- Fix intermittent missing map geometry caused by GPU visibility batch tuning skipping unfinished work. Preserve the dispatched endpoint when adjusting the next batch size.
- Verified against saved failing and working maps: controlled reproduction matched the failed visibility exactly, and the corrected compiler restored the working visibility exactly. Confirmed with an in-game build test.

## 0.20.28 (test release, 2026-10-28)

- Add a Model Browser panel with 5,501 packaged, unlit textured thumbnails, automatic framing, search, folder and feature filters, favourites, recent models, and models used in the map. Browsing does not render thumbnails.
- Place models at the 3D cursor as Auto, Static, Physics, or Dynamic props, or replace selected props of the active type while retaining settings and transforms.
- Fix decal preview slowdowns during duplication, undo, and redo: retain GPU textures and preview batches, check only nearby receivers for changes, and avoid rebuilding unrelated brush geometry.
- Include an offline thumbnail generator and support a custom destination for preview ZIP builds.
- Known limitation: Physics placement does not yet validate model prop_data or override authored multiplayer physics behavior. Some scenery models disappear as ordinary physics props; some physics models intentionally do not collide with players. Static placement remains suitable for fixed compatible scenery.

## 0.20.27 (test release, 2026-10-28)

- Unify patch and GPU GI limits under Max Bounces; GPU GI no longer has a hidden eight-pass ceiling. Preserve the effective limit from the experimental two-control settings.
- Stop GPU GI after three consecutive settled passes, checking absolute changes in individual RGB, bump, and light-layer samples. Reuse ray directions between passes and report convergence versus the bounce limit in the build log.

## 0.20.26 (test release, 2026-10-28)

- Apply decal spatial invalidation to Edit Mode mesh updates as well as object transforms. Unrelated edits do not schedule preview rebuilds; entering/leaving receivers and linked mesh users are checked.

## 0.20.25 (test release, 2026-10-28)

- Skip decal preview rebuilds for brush transforms outside every decal projection volume; check old and new bounds so entering/leaving surfaces still update. In the saved-map check, 100 unrelated brush moves caused zero conversions/rebuilds, with approximately 0.14 ms per notification handler (not a viewport FPS guarantee).
- Cache overlay receiver geometry per brush: moving or editing one brush no longer reconverts the whole map. Material changes invalidate only dependent receivers.

- Respect cancellation during deployment retries; report accurately when cancellation arrives after a copy already started.
- Scope assigned overlay receivers to their collection instance so reusable assets export correctly.
- Refresh decal receiver caches when game-material paths or material datablocks change, without invalidating them on projector movement.

## 0.20.24 (test release, 2026-10-28)

- Add brush overlays with projected/clipped viewport previews and native `info_overlay` export. Resolve receiving side IDs after brush export; expose dimensions, UV repeats, receiver depth, render order, nearest-brush alignment and optional brush assignment. Preview uses transient GPU drawing and pauses during builds/bakes.
- Add a searchable thumbnail Decal Browser for the selected overlay, with an all-materials option. Native game materials remain unchanged; the panel identifies preview material limitations.

- Automatically align new overlays to nearby brushes. Reconstruct full brush sides for triangulated receivers and draw above the baked-light preview.
- Cache receiver geometry across decal transforms, including collection update notifications; bounds-filter nearby faces before clipping. The saved-map CPU profile improved from approximately 1,030 ms to 11 ms per transform update; this is not a viewport FPS guarantee.
- Project from the empty along local -Z. Add Stop at Surface, on by default, to exclude receivers occluded by nearer surfaces in both preview and export. Native overlays select whole sides, so partially occluded faces are excluded entirely; disable the toggle for multi-layer projection.
- Validation: projection/export tests, background Blender creation/alignment/cache tests, and native overlay fixtures. User confirmed preview and interaction improvements. Material shading remains approximate; no new in-game visual comparison.

Restart Blender after installing. Brush receivers only; terrain, props and moving brush entities are not supported yet.

## 0.20.23 (test release, 2026-10-28)

- Fix tonemapper startup ordering: reset exposure before applying custom limits so reversed Source output order cannot clear them. Fixed exposure uses matching networked min/max limits; remove the unsupported initial-blend control.

- Add Tonemapper under Add > Lights with exposed exposure modes/limits, adaptation speed, fixed exposure, bloom strength/exponent/saturation, histogram brightness targeting and master priority. Generate native startup I/O; blank values preserve engine settings.

- Always enable texture shadows and full-model prop shadow geometry for bakes, without a checkbox or manual compiler options. Check every static-prop model for material alpha; no model flag or forcetextureshadow RAD entry is required. Opaque materials remain solid. Also check solid and window brush materials, not only grate brushes; preserve non-shadowing windows when no usable alpha texture exists.

## 0.20.22 (test release, 2026-10-27)

- Convert to Brushes now preserves source materials and affine UV alignment on matching surfaces, with Keep Materials & UVs enabled by default. New interior faces stay nodraw; merged seams and simplified surfaces may need adjustment.
- Fix converted textures being hidden by legacy Solid viewport display. Use original material datablocks rather than temporary evaluated references, fixing crashes during deletion, unparenting, or dependency-graph rebuilds.
- Generated output is independent and never parented. Add Remove Original (off by default); conversion and source removal undo together. Remove the obsolete Blocks Vis setting and helper generation: brush output is ordinary World brushes.
- Allow fractional Sky Light Brightness values, including 0.5 and smaller, through export.
- Validation: background Blender checks cover transformed/mirrored UV transfer, materials, internal nodraw, source removal, undo and redo. The saved wall was checked for conversion and material-lifetime crashes. No new in-game testing.

Restart Blender after installing. Recreate conversions made with the temporary material-reference bug from a pre-conversion save.

## 0.20.21 (test release, 2026-10-27)

- Add optional Adaptive Lightmaps, off by default. Use freshly predicted navigation areas, adjustable Nav Edge Leeway and crouch-to-jump viewing heights to reduce resolution on unseen and distant static surfaces before baking. Keep existing fine detail where needed, retain shadow geometry, and preserve a minimum radiosity patch density.
- Group touching coplanar surfaces for resolution decisions. Check occlusion even for nearby surfaces; accept harmless material-browser keywords without relaxing transparency checks. Missing usable nav and unsupported moving-world configurations retain original scales.
- Add Show/Hide Baked Resolution: a viewport toggle displaying the compiled map's actual lightmap spacing and cell grid, with a colour legend and measured spacing range. Existing bakes can be inspected without rebuilding. Uses compiled axes to avoid false readings on tiny triangles.
- Add a Selected Object particle-effect picker that preserves placement and settings.
- Stop automatic fallback to Valve compilers after a Hammerless compiler failure; report the failure instead. Explicitly selected Valve compilers remain available.
- Validation: the user confirmed improved results in their map. Focused visibility, density and receiver checks pass; the native lightmapper was rebuilt. No claim of universal bake-time or file-size savings; unusual scripted viewpoints may need more nav leeway or adaptive scaling disabled.

Restart Blender after installing. Adaptive Lightmaps remains disabled until enabled in Lighting. Rebuild to apply changed resolution settings; the resolution overlay reads the last completed bake.

## 0.20.20 (test release, 2026-10-27)

- Pause particle simulation, traces and viewport drawing during build/export, nav generation and baking, avoiding preview contention. Particle entities remain point entities without lightmap brush geometry.
- Add animated particle previews from the user's installed game definitions and textures. Place effects in the Particles panel; select an effect to play it, restart short bursts, or stop playback. Continuous effects run continuously and completed bursts replay for preview only. Build & Play exports the same native particle entity.
- Replace generated particle preview cards with empty markers, preserving entity settings and references. Animation/constraint-bearing legacy markers retain their object identity and use a wire marker. No automatic map save.
- Add batched sprite geometry, animated atlases, child effects, control points, trails and ribbons. Fix fire material crop factors and preserve water texture proportions in the plain, non-refractive preview. User confirmed the final hydrant scaling works.
- Surface unsupported rules/material settings. This is an approximate preview, not complete engine parity: no refraction; path/collision and several shading features remain limited. Playback is selected-effect only; global playback is deferred.
- Add particle knowledge-base documentation, coverage audits, CPU profiling and optional comparison tools. 76 focused particle tests passed; background Blender checks cover entity placement, lifecycle, legacy migration and export. The fog CPU benchmark improved from about 137 to 3 ms/frame under profiling, excluding GPU/scene overhead; this is not a map-wide FPS guarantee.

Restart Blender after installing. Existing maps receive marker conversion when opened; save only when you want to retain it.

- Add the static Laser Trap damage example to Custom. Editable damage, range, hit radius and independent damage budgets; idle time does not drain the budget. Fire damage applies to all intersecting damageable targets, including survivors. Existing laser graphs receive compatibility fixes on export.
- Removing a Light Pattern behaviour now resets Pattern to Steady, preventing continued native flickering and recreation of the removed behaviour on file load.

- Add Custom to the Add panel with Swelling Pod and Emergency Knife, including search and favorites. Entries are registered by object-example metadata and place the complete editable behaviour assembly. Pods expose independent radius, timing, growth and damage settings; repeated placement and duplication preserve separate owner references. Pod armatures are selected with the mesh for complete duplication.
- Emergency Knife shops now expose independent Smoker, Hunter, Jockey and Charger escape toggles. Purchased charges remember their shop's allowed enemies, share the two-charge cap, and consume only a compatible charge. Smoker/Hunter default on; Jockey/Charger default off. Charger support is limited to ground pummels: release also invokes the survivor's native stagger to end the pin. Carry/charge does not activate the knife.
- Add Purchase - Emergency Knife as an object-owned example. Buy up to two escape charges with personal points, then hold Reload for one second during a Smoker or Hunter pin to stagger the attacker and consume one charge after release. Shops have independent prices and share each human's carry limit; stock resets on death and round lifecycle events.
- Preserve material, dimensions and coordinates from multiline Bad Surface Extents compiler errors. Match reported face vertices to exported brush sources so error rows can select the Blender object and center the view/cursor at the failing surface. Missing source mappings retain location-only diagnostics; ambiguous matches are labeled as candidates.
- Recognize Valve's unprefixed surface-extents error and prefer its located report over the earlier, less detailed Hammerless fallback error. Regression checks cover parsing, source matching and Blender object selection.

## 0.20.19 (test release, 2026-10-24)

- Fix Self and explicit script object references selecting the first entity when multiple objects share a targetname. Export per-entity handle registrations for ambiguous names, preserving shared-name I/O and existing entity scripts. This fixes automatic Witch spawners all spawning at the first spawner; existing placed objects receive the fix on rebuild.
- Newly added Zombie Spawners carry an editable Automatic Spawn behaviour made from existing nodes. Spawn Automatically defaults to off; enable it and choose Infected Type and Delay Seconds to spawn once on map load. Normal SpawnZombie inputs remain available, and Infected Spawn Spots and existing objects are unchanged.
- Duplicated spawners have independent settings. Blender checks cover defaults, duplicate settings, compilation and save/reload; in-game spawning has not yet been tested.
- Validation: object identity regression checks and Blender spawner/purchase export checks passed; core suite ran 230 tests with one skipped. Release syntax, version and ZIP integrity checks passed.

Restart Blender after installing and rebuild/play. Existing spawners with automatic-spawn behaviours receive the targeting fix without being recreated.

## 0.20.18 (test release, 2026-10-24)

- Add native look-at outlines to buyable weapon and item displays, using the same Use Range as their purchase prompts. Initialize glow at map and round start through existing event and Set Entity Property nodes; no custom node or shared focus-toggle logic is needed.
- Untouched shipped Purchase: Rules groups update when a map reopens, preserving object settings. Customized rule groups remain unchanged.
- Validation: Blender export, independent duplicate settings, save/reload and safe group-upgrade checks passed. The user confirmed the outline works in-game. Release Python syntax, version and ZIP integrity checks passed.

Restart Blender after installing, reopen the map, and rebuild/play to include the updated purchase rules.

## 0.20.17 (test release, 2026-10-24)

- Add the 13 missing individual weapon pickups, including Counter-Strike weapons, M60, Grenade Launcher and Chainsaw, with matching model previews.
- Reset the Slow Motion Headshots example on round start, round end and mission loss. Cancel pending delayed stops and gate headshots outside active rounds. Existing saved examples must be removed and re-added to receive this graph change.
- Insert manual Nav Areas before automatic and explicit climb generation. Retain body clearance checks for automatic climbs.
- Validate manual-area step and drop connections with crouching body hull casts and landing support checks. Reject routes through walls, intervening floors and ceilings. Check island-drop departure clearance and landing slope as well.
- Prevent stale link IDs when overlapping manual Nav Areas replace one another. Manual areas use their bottom face as nav height; place that face on the walkable surface, not inside it.
- Validation: 42 focused unit checks passed, including manual navigation, climb clearance, ladders, elevators, prediction and packaging. Weapon identities and previews were checked against Valve's installed FGD. Earlier Blender checks covered slow-motion lifecycle export. User verified that raising the manual area onto the sill restored its connections; no fresh automated in-game run was performed for this release.

Restart Blender after installing and rebuild navigation. Explicitly placed Zombie Climb links still trust mapper placement. Survivor-only nav behaviour selection and texture-browser expansion are not included.

## 0.20.16 (test release, 2026-10-24)

- Single-part presets now use their actual object instead of an empty wrapper. Organize gameplay objects into Survival, Spawn Areas, Navigation, Triggers and Assemblies collections. Provide an explicit conversion for older single-part presets.
- Add a master visibility eye to Bake, preserving each overlay's individual settings. Draw climb-side arrows on selected survivor and zombie ladders using their actual ladder faces.
- Attach 29 older object examples as Behaviours. Use Self for the owner, exposed Object references for assembly partners, and This Object variable scope for independent runtime state. Sleepers, husks and reactive lights no longer depend on shared target names. Duplicate all assembly parts together to remap partner targets. Existing saved examples are not automatically rewritten.
- Open existing object-owned purchase, barrier and pod examples directly in their Behaviours without creating an extra scene graph.
- Reject Auto Climb Links when the climber cannot rise and cross onto the landing, including walls continuing above the destination and low ceilings. Rebuild navigation to replace old links.
- Validation: focused unit and Blender checks for valid/blocked climbs, example construction and flattening, independent targets and variables, duplicate/delete/undo/redo, save/reload, and modular purchase compilation. Earlier direct-preset and visualization checks also passed. Character asset importing and gameplay were not retested for this release.

## 0.20.15 (test release, 2026-10-24)

- Capture Use input every server tick and buffer short presses for purchase stations and paid barriers. Consume one interaction per press/hold, prioritize actual entity surface hits, and clear stale prompts when focus is lost.
- Add a reusable Lost Focus output to Look / Use Target and build prompt cleanup from ordinary editable nodes.
- Add Survivor Assist rewards (default 25 points for the game's protection award) and a common-infected headshot multiplier (default 2) to Personal Points. Existing reward values and connections are preserved when untouched example groups upgrade.
- Add Map > Game Mode Settings with searchable categories, opt-in overrides and independent Campaign/Survival values. Export supported map-level settings through MapOptions; unchecked values retain game defaults. Native Survival wave timing and escalation remain server-controlled and are not exposed as map settings.
- Packaging validation: Python syntax, version consistency and ZIP integrity checks. No automated regression suite or in-game tests were run for these changes; gameplay verification remains pending.

## 0.20.14 (test release, 2026-10-24)

- Add the editable paid-barrier example and navigation blocking while the barrier is present.
- Use larger private instructor hints for purchases and barriers, and a shared persistent points HUD.
- Support the HUD through Hammerless's Survival wrapper and update untouched shipped economy groups when older files reopen.

## 0.20.13 (test release, 2026-10-23)

- Rebuild Personal Kill Points and all purchase examples as editable node groups. Rewards, balance checks, deductions, refunds and messages are visible as ordinary nodes.
- Add reusable Human Identity, Look / Use Target, Inventory Item, Has Inventory Item, Give Inventory Item and Reset Key Variable nodes, plus Per Key variable storage, whole-number arithmetic and case-insensitive text comparisons.
- Expand legacy economy nodes on file open while preserving reward values, existing exposed-setting IDs and independent object overrides. Linked library graphs remain unchanged; files on disk are unchanged until saved.
- Preserve model previews, export orientation, delivery confirmation and refund behavior. Deferred inventory outputs retain the initiating player's context; messages guard against disconnected players.
- Validation: 328 unit tests (one skipped), 83 Blender regression checks, focused migration/preview/undo tests, and in-game scoring, round reset, inventory delivery and refund checks.

## 0.20.12 (test release, 2026-10-23)

- Add stock Survival mode, a native start button and arena regions, mode-aware validation, and navigation spawn-candidate visualization. Campaign remains the default.
- Add Personal Kill Points and wall purchase examples, including a generic station with 48 weapon/item choices, private price prompts, balance checks and failed-delivery refunds.
- Behaviours can expose numbers, text, checkboxes, colors, vectors and custom dropdowns in Selected Object. Overrides belong to each object; duplicated stations can share a graph while retaining independent settings.
- Purchase displays update their Blender model when the item changes. Export compensates for the model's rigid idle-pose transform, keeping the in-game display aligned with Blender, including tilted placements. Custom displays can opt out.
- Audit fixes: copy behaviour settings atomically and preserve the preview preference; ignore muted setting groups in the panel; retire stale in-game error results after scene edits; preserve unchanged imported sky key ordering.
- Detect missing example node registrations before modifying the scene, with an actionable restart message.
- Existing imported-map limitations remain documented in docs/knowledge/known-issues.md.

## 0.20.11 (test release, 2026-10-21)

- Imported output conversion creates separate Behaviour graphs on the source objects. Selecting an original imported brush exposes its owning entity's settings and Behaviours without requiring Blender parenting. Imported entities participate in logic compilation, so graphs reuse the existing Director and entity blocks.
- Original imported object references survive renaming, deletion and undo/redo without promoting duplicates to originals. Initialize these references after Blender's restricted addon-registration phase, restoring sidebar panels on normal startup.
- Export evaluated Blender Smooth by Angle results as brush smoothing groups, including explicitly hard faces and the signed hard-edge flag required by the map compiler.
- Add Bake and visibility controls to bake subpanel headers, plus sky visibility and control-volume controls. Map headers expose text-only Build & Play, Build and Play buttons. Entity wire previews no longer default to In Front.
- The experimental Player Flashlight Fill example was withdrawn after the local player's light remained unreliable in game; it is not included.
- Known limitations: imported trigger duplication, explicit Ignore handling, imported-light style controls, conversion of imported world brushes into volumes, cross-scene ownership lookup, selection lookup performance, and finite output counts remain under investigation. See docs/knowledge/known-issues.md.

- Skybox/HDRI ambient lighting no longer inherits the hidden flat-colour swatch. A black swatch can no longer cancel Sky Light Brightness when the sky supplies the colour.
- Sky Brightness now controls the visible sky in both Blender and exported maps. Nonzero exposure generates map-local sky materials with the original HDR textures and tint, packs them into the BSP, and changes the sky name to avoid stale material caching. Zero restores the original sky; sun and ambient bake intensity remain independent.
- Invalid or unsampled lightmap texels no longer inject bright red error colours into bounce lighting, props and character ambient lighting. Geometry warnings remain. Radial sampling also rejects non-finite coordinates and exclusive upper bounds before indexing. Existing bakes are invalidated for relighting.
- Non-rendering fog, trigger and logical-volume faces no longer receive lightmap samples or radiosity patches in Hammerless CPU/GPU lighting. Light-blocking geometry still casts shadows. Baked previews and Cycles receiver lists also exclude these faces in older BSPs. Existing Hammerless bakes are invalidated for relighting.

## 0.20.10 (test release, 2026-10-21)

- Output validation recognizes case-insensitive names, wildcard targets, and explicit runtime renames. Unresolved outputs that were already present in the original imported map are grouped into one informational note; newly missing targets still warn with repair steps. Template declarations alone do not excuse a missing entity, and arbitrary script-created targets are reported as unverified rather than definitely absent.

- Defer saved game-result invalidation until after addon registration. Blender startup restricts scene access during registration; all panels now register normally. Add a restricted-registration and re-enable regression test.

- Play now checks the current scene, builds changed content, and verifies the deployed BSP before launching. Unchanged builds are reused. Nav previews explicitly say when Build & Play is needed to deploy current geometry and entities.
- Flow diagnostics distinguish missing campaign exits, missing start/end nav markings, disconnected navigation, and a connected route with zero Director flow. Messages explain the relevant repair, including why a CHECKPOINT region alone is not a campaign endpoint.
- The in-game fallback route check uses the engine path search, including elevators and ladders. It no longer presents the nearest reached area as a blocking object or places a misleading marker at an unrelated dead end.
- Previous game results become stale after scene edits, exports, nav baking, or reopening a file. Stale reports lose their error markers and are replaced by fresh game results.

- Zombie spawn simulation and population diagnostics follow elevator travel links, matching the nav reachability preview. Elevator maps no longer show an empty simulation solely because their route uses a lift.

- Treat tools/toolsblocklight as non-solid during navigation baking, matching its game material. Hidden light-blocking brushes no longer cut doorway routes. Collision-code changes invalidate cached nav builds.

- Builds and bakes include hidden objects and excluded subcollections inside the assigned Map Collection. Viewport hiding no longer removes map geometry, entities, lights or acoustic inputs. Editing visibility is restored after extraction, including on failure; outside objects and explicit Ignore roles remain excluded.

- Bake navigation for vertical `func_elevator` platforms at their initial and destination landings, including `info_elevator_floor` markers. Include elevator travel in reachability and spawn-island checks, without exporting fictitious walk or drop connections across the shaft. L4D2 supplies the actual elevator connections at runtime.
- Show elevator travel links in purple and report missing boarding areas. Saved-nav previews recover elevator associations from the matching BSP. End-room warnings distinguish missing nav markings from an unreachable end room.
- World brushes organize into material subcollections. Nodraw backs and skip sides do not hide the main material; genuinely mixed brushes have a Mixed Materials collection. Geometry and materials are unchanged.

- Organize Scene sorts imported VMF and game/BSP maps into the usual collections instead of keeping the entire import together. Brush entity geometry stays with its parent; fog, triggers and visibility volumes go into Volumes. Original entity identities, parenting and exported map data are preserved. Existing imports can be organized again without reimporting.
- Imported brush ownership is resolved from stored VMF IDs even when Blender parenting has been cleared. Individually hidden imported brushes are sorted while preserving their hidden state.

## 0.20.9 (test release, 2026-10-21)

- **Imported maps: spawn and safe-room metadata reaches navigation and validation.** Imported entities are recognized without exporting duplicates. End-room volumes contribute their checkpoint markings, and imported spawns no longer produce a false missing-spawn warning.
- **Correct starting nav flags.** When no explicit start region exists, Blender nav generation marks the floor beneath survivor spawns as PLAYER_START. It does not infer CHECKPOINT from a spawn point: that extra flag caused under-map spawning in Deadline. Original spawn coordinates are preserved.
- **Native entity previews on import.** Survivors, weapons, checkpoint doors and other supported entities use the same model previews as native entities. Point, spot and sun lights become Blender lights. Untouched entity properties and outputs remain preserved.
- **Empty export protection.** Imported maps with no exported geometry report a collection/visibility error before compilation. Instance-only maps remain allowed.

Validation: 79 Blender tests passed; core tests passed with native code and Python fallbacks. Deadline chapter 1 retained all 199 original entity blocks. In-game testing verified all four survivors spawn on the floor; user playtesting also confirmed spawning works.

A VMF does not contain every manually painted attribute from its original .nav. Full-room markings and other custom nav attributes may still require authored regions. Map events and chapter transitions have not been exhaustively verified by this release's tests.

After updating, restart Blender and rebuild the navmesh before Build & Play. Existing imported scenes do not need to be reimported for the nav fix; reimport to get the new entity representations.

## 0.20.8 (test release, 2026-10-20)

- **Hard Surface: no more overlapping pieces.** A hair-thin leftover of a cut was joined to the nearest piece even when it only sat beside that piece's corner, across a tiny gap; the joined piece's hull then bridged the gap into its neighbours (a gear: one block overlapping four others, up to 82% of one). Now a leftover joins a piece only when it lies flat against it, and a piece made of separate solids is never hulled as one. On the gear: 52 -> 53 brushes, no overlaps; the hard-surface test props are unchanged.
- **General: Fine Tuning** (a sub-panel under Convert to Brushes, with tooltips): a **Preset** - **Fast** (quick previews: one candidate cut per step, stops early, coarse checks, no clean-up passes), **Balanced** (the default, General as before) or **High** (cuts longer, aims finer; helps only while Max Pieces has room to spare) - and the knobs behind it: Stop When Gain Below, Max Candidates, Fit Check Tolerance, Aim Precision, Merge Pass and Sliver Pass. A statue at 3 cores: Fast 11 s, High 30 s.

## 0.20.7 (test release, 2026-10-20)

- **General: no more overlapping wedges from thin leftovers.** At fine Fits, cutting a curved arc leaves strips thinner than a game unit (the smallest safe brush). They used to be forced into a neighbour whatever the joined brush looked like, which made wedges poking through other pieces and loose spots. Now such a strip joins a neighbour only when the joined brush stays within Fit of the whole mesh; otherwise it is thickened to one unit into the neighbouring solid, where it can't be seen. Tiny specks join as before. A user's gear (Fit 0.1%): extra collision 2.3% -> 0.8%, visible overlap 0.64% -> 0.003%, 44 -> 52 pieces.
- General: the exact Fit check no longer mistakes a hull point buried inside the solid for one outside it.

## 0.20.6 (test release, 2026-10-20)

- **General's cut scorer is compiled** (`core/_hlgeneral.dll`, Windows): candidate cuts are scored in C, about 2x faster on big pieces and 3-12x on small ones, with the same pieces as before. A user's 26,000-face statue (Fit 1%, Max 32): 14.3 s -> 10.2 s, the same 35 brushes and 8.7% extra collision (24 s in 0.20.4).
- **More exact scores**: the compiled scorer has its own exact convex hull; the geometry kernel's hull was found up to 6-10% too big on some sculpt parts.
- **Python fallback**: on other systems, when the DLL is missing or can't load, or after a crash in it, the Python scorer runs. *Settings > Map & Model Compilers > General: Compiled Scorer* (on by default) switches it off.
- General scores the next piece's cuts while the worker processes would otherwise sit idle (same result).
- The release zip no longer packs build leftovers.

## 0.20.5 (test release, 2026-10-20)

- **General is faster on dense sculpts, with the same result**: new pieces are checked against Fit in the worker processes while cutting carries on, the cheap worst-air search runs before the exact Fit check, cuts that don't depend on the aim are scored ahead of time, the workers start with the conversion, and the merge pass and cut scorer do less work. A user's 26,000-face statue (Fit 1%, Max 32): 24 s -> 14 s, the same 35 brushes and 8.7% extra collision.

## 0.20.4 (test release, 2026-10-20)

- **General: Fit is checked exactly**: whether a piece is within Fit is now decided against the mesh's own triangles, not voxels, so Fit means the same at any size; the panel minimum is 0.1% (half a game unit is still the floor, and the message says so).
- **General: faster, and no memory blowups on dense sculpts**: candidate cuts are scored without the boolean engine on big pieces, cuts are aimed by an exact worst-air search, nearest-triangle lookups skip whole regions that can't hold the answer, and the within-Fit check runs its quickest test first. A 26,000-face statue body that needed about 16 GB now peaks under 2 GB; the user's statue (Fit 2%, Max 16) converts in about 31 s instead of 40-52 s.
- **General: no more stray box pieces**: when rounding a curved piece down to its side limit, a rounding hair in the geometry kernel made it fall back to the piece's bounding box (a cube in a statue's chest, 4.5x the piece; extra collision 45% -> 15%). It now keeps the rounded piece, nudges its sides out, or keeps the exact piece - never the box.
- **Time Limit (s)** setting for General (default 60): pieces still uncut when it runs out are kept as their hulls, and the message says to raise it.
- **Max Sides** setting for General and Hard Surface (6-128, default 64): curved pieces are rounded off to at most this many sides.

## 0.20.3 (test release, 2026-10-19)

- **General: thin shells keep their shape at any size**: a piece 1-2 units thin joins a neighbour only if the joined piece stays within Fit (under 1 unit it always joins: the smallest safe brush). A statue's hat at its real size had its cavity filled (1 piece, 57% extra collision); now 12 pieces at 10%, about the same at any scale.
- **General: Fit down to 0.25% again**: the voxel grid is as fine as Fit needs, up to a memory budget; past it, or below half a game unit, Fit is raised and the message says so. Very fine Fits on big meshes take longer.
- General's time limit also holds in its last passes (a fine Fit could overrun it).

## 0.20.2 (test release, 2026-10-19)

- **Convert to Brushes, General is much faster**: pieces work out their voxels and hull planes only when needed (about 2x), and candidate cuts are scored on several cores (dense meshes about 3x more; a 14,000-triangle Suzanne in Blender: 24 s -> 9 s), with the same result.
- **General: no more freezes on detailed sculpts** (a user's 10k-triangle statue used to eat all memory and stall the PC; now 59 brushes in 7 s): tiny dust bits a welded sculpt carries no longer trigger a slow repair on every cut; the bits a cut slices off aren't joined one by one; a cut that shatters a piece is refused; a small loose part no longer gets a huge voxel grid; the time limit also applies inside a cut step; worker processes use at most half the cores at below-normal priority.
- **General: loose parts on their own**: each loose part of the mesh, including overlapping closed meshes in one object and solids joined only at single points, is converted on its own (hollows stay with their shell); Max Pieces is shared out by volume. The message says when parts joined at single points were found.
- **General: Fit** can't go below what the voxels can measure (the panel minimum is now 1%); the message says when Fit was raised.
- Fixes: when a cut left several parts on one side, a part could get another part's voxels.

## 0.20.1 (test release, 2026-10-18)

- **Convert to Brushes**: the Algorithm options are now named for what they're for: **Hard Surface** (Extend-or-Fill) and **General** (was Organic: any closed shape, curved or boxy). Files already set keep their choice.

## 0.20.0 (test release, 2026-10-18)

- **Convert to Brushes, Organic** (new, experimental): for curved, sculpted or scanned meshes (rocks, creatures, stumps) that Extend-or-Fill refuses. The solid is cut with planes, always where the most collision would stand off it, until every piece is within **Fit** of the mesh (no point of its collision farther than Fit from the surface; Fit is a share of the object's size, 2.5% by default, so small and large meshes come out alike), up to **Max Pieces**; nothing is ever missing. A few seconds on 2-3k-triangle meshes (a hand: 7 pieces, about 5% extra collision); at most 64 sides per brush. Hollow and walled shapes (a dumpster, window frames) are peeled along their faces.
- **Convert to Brushes, Auto** (the new default): Extend-or-Fill when the mesh is clean enough for it, else Organic; the message says which ran. Each can still be chosen by hand.
- **Convert to Brushes fixes**: no more overlapping faces on a piece (a sliver triangle a hair off its face's plane made a second face) and no loose points in the result; Organic folds hair-thin slivers into a neighbour, lands cuts exactly on the mesh's own faces when they're close (a post under a beam stays a box), and no longer changes its answer with the object's position.
- **Convert to Brushes, Extend-or-Fill on all cores**: bigger shapes (12+ creases) test their candidate cuts in up to 8 worker processes, about 3x faster on curved props with the same pieces. Workers start per press (about 0.2 s) and close after; if they fail it carries on in one process. Machines under 4 cores stay single-process.

## 0.19.0 (test release, 2026-10-18)

- **Convert to Brushes** (Selected Object, a collapsible panel, for any mesh): collision brushes or invisible props that collide like the mesh. Make Collision moved here from the Custom Model panel. **Algorithm**:
  - **Extend-or-Fill** (new, experimental): few clean convex pieces the way a mapper would build them, with faces on the mesh's own planes and no overlaps. Exact, curves included (one piece per curve segment), except shallow detail up to **Detail** deep (grooves, notches, hand-holds), which is covered over. On 12 test props it used the fewest pieces (or tied) on every straight-edged one with no invisible collision, against CoACD and V-HACD at their default settings. The mesh must be a closed solid; meshes with too many creases (over 300) or runs over 30 s stop with a message.
  - **Slabs**: the earlier Make Collision (a thin slab behind each flat area), for big shells like a house.
  - Both keep **As** (brushes or props) and **Blocks Vis**. Geometry kernel: manifold3d 3.5.4 (Apache-2.0), bundled.
- **Combat & Physics logic nodes**: Trace Line, Seen By, Find Nearby, Player View, Damage, Push, Aim At, Explosion, Beam and Particle Effect - building blocks for turrets, mines, jump pads, grappling hooks and stalker enemies. Checked in the game. The game protects survivors from script damage and pushes until someone leaves the safe room (explosions still hurt them).

## 0.18.0 (test release, 2026-10-17)

- **Brush tools** (new Brush panel): **Draw Brush** (drag a rectangle on any surface, then move the mouse for the height; snaps to a grid in game units, Ctrl to stop snapping, mouse wheel or [ ] to change the grid) and **Draw Carve** (the same, but the box cuts what it passes through). **Carve** cuts the selected brushes out of the active one, **Intersect** keeps only their overlap, **Clip** cuts a brush by a plane, **Hollow** makes a box into walls, **Merge** joins brushes whose union is convex. Every result is convex pieces (what the game needs), made by Hammerless's own CSG code in the native library; faces that are flush or nearly flush are treated as one plane, so carving along an existing face works.
- **Behaviours**: an object can carry its own logic graphs, with a **Self** node for "this object" (Entity Events can be Self too). Copy one graph onto many objects with Copy to Selected; each copy runs on its own object with its own variables. Example 49 (Swelling Pod) is now a behaviour each pod carries.
- **Brains**: every map-wide logic graph lives on an empty in the map. Hide the empty or take it out of the map and its graph is off; Self in a world graph is its brain. Older files get their brains on load.
- **Light Patterns are behaviours**: choosing a Pattern (flicker, pulse, strobe and the rest of Valve's styles) adds a preset behaviour you can open and edit. Lights with the same pattern share one light style, so the map's 32-style limit isn't used up.
- **One light system**: the Add panel's lights are ordinary Blender lights (point, spot, sun); old light entities convert on load.
- **Weather Volume** (Add panel): rain, storm, snow, ash, bugs or smoke inside a volume, with settings for the chosen weather and an optional wind. As in Valve's maps (Hard Rain), particles stop under roofs by themselves. Glass and other see-through faces no longer block vis.
- **Control Volumes always apply**: to bakes, nav, vis and analysis alike, each with an **Enabled** switch, and a new **Control Volumes** panel lists them all.
- **Vis: Fast (the default) / Tight.** Fast runs the GPU vis's first pass only: about 2.3x faster, drawing about 9% more than Tight. It never hides anything visible.
- **Builds update the previews**: the nav mesh a build makes is shown, and the lighting preview reloads. **Build Nav Mesh** now puts its nav in the game when the game's map is the one it analyzed. The nav overlay stays visible over the lighting preview at a distance.
- "Zombies Climb Walls" is now **Auto Climb Links**: it links every walkable climb, so it affects the survivors' route too.
- **Animation Preview** (an animated Custom Model's panel): pick an animation and it loops in the viewport.
- Swelling Pod: a burst kills every common infected within Burst Radius.
- Imported maps: a brush with modifiers is built as it looks in the viewport (a brush resized by another add-on's modifier was built at its original size and blocked a doorway).
- **Bake panel**: Lighting, Visibility, Nav Mesh, Sound and Control Volumes are its subpanels; the panels inside them are indented.

## 0.17.0 (test release, 2026-10-13)

- **Make Collision** (a Custom Model's panel, Static props): smart collision for a big model like a house. It finds the mesh's flat areas (walls, floors, roof, stairs) and puts one thin slab just behind each: players stand exactly on the floors and doorways keep their width. Walls are covered by a few rectangles, a wall with two faces is one piece, closed boxy parts are one piece each, and nothing is thinner than one game unit. **Collision As**: invisible brushes, or invisible props of up to 20 pieces each (as fast as brushes with a horde, measured; they use none of the map's 8,192 brushes). **Blocks Vis**: the walls also hide what's behind them, as world walls do; with props this uses Hammerless's new Vis Only brushes, so it still costs no brushes. The collision is parented to the model, so it moves with it and a duplicated house keeps its own; press again after editing the mesh. Smallest Face leaves out small details.
- **Vis Only brushes** (a brush's Detail: Vis Only): block visibility like a world brush, but nothing collides with them and they don't count toward the 8,192 brushes. Hammerless's map compiler puts them in the map's tree and leaves them out of its brush list (checked: the same visibility as a world wall, byte for byte).
- **Invisible Custom Models**: a material set to `tools/toolsnodraw` is never drawn but still collides; `tools/toolsinvisible` is drawn fully see-through, so bullet holes can stick to it.
- **Apply to Selected** in Object Mode gives each selected object just that one texture (its other material slots go) instead of adding a slot; it also works on Make Collision's props.
- Build & Play freezes less on maps with many textures: each file's hash is remembered, and unchanged textures aren't written again.
- Top-Down Camera: Cursor Light (a light riding the cursor), and full Move Speed is reached with Move Acceleration on.

- **Self-lit model materials**: a Custom Model material with Emission turned on (Principled BSDF Emission Strength above 0, or an Emission shader) shows full bright in the game (UnlitGeneric), glowing in the dark.
- **Top-Down Camera**: bots are never touched (no camera, their aim and walking as usual); the cursor is a glowing red ring (Example 62 adds it, hidden in the map, and reads its model) and glides after the mouse (Cursor Smoothing). The ring is drawn smoothly between ticks, the camera follows every tick, and screen movement speeds up gradually (Move Acceleration) instead of jumping to full speed.

- **Build & Play barely freezes Blender** on a big map (an imported map with 32 animated props, measured in a Blender window): 9 s to 4.6 s on a first build, 4.9 s to 1.2 s on later builds. Copies of an animated prop share one model (one to read and compile, not 32); an imported map's file is read once and kept; the game starts after the export instead of during it.
- **Map Name: at most 31 characters.** With a longer name the game loads the map but can't join it (measured in game); longer names are trimmed as you type, and a build with one says so.
- A build folder deep enough to pass Windows' 260-character path limit gets a warning (the light compiler's files couldn't be written there, so Valve's vrad lit the map).

- **Build & Play doesn't freeze on animated models**: a rig's animation is sampled once and shared by its copies (32 animated pods: 21 s to about 1 s); Check the Map doesn't sample animations at all. Long Map Names no longer break Custom Model names (the game's 63-character limit).
- **Bake Lighting / Compute Visibility, then Play keep your nav mesh**: the game no longer regenerates it (two extra map loads); after a visibility change only its visibility data is redone.
- **A failed, leaking or cancelled build leaves the game as it was**: the map's scripts go into the game only with the new map (the old map no longer runs new logic), the nav generator and analysis stop, and the cancel message says what's true.
- Imported maps with accented characters build (they failed until Start Fresh).
- Cycles lighting no longer freezes Blender while the nav mesh is being made.
- Faster rebuilds: the sound analysis, packed textures, the sky picture and custom files are only redone when they changed; a repainted texture no longer remakes the nav mesh. Scene sorting no longer goes through every object on each change.
- Extra vrad Options left out are listed in the build log; `-extra` is known; Valve's vrad never gets options it refuses. Files saved with the old Fast lighting get the new Fast settings.
- Bottomless Clip (Example 57) leaves weapons without a clip (melee, throwables, pills) alone. Numbers typed on sockets keep their digits (12345.67 was cut to 12345.7).

- **Set Entity Property keeps whole numbers exact**: a whole-number property (a colour with its see-through amount, flags, counts) gets a Whole Number input that keeps every digit; a Number input rounds past about 7 digits, which turned colours with alpha into other colours.
- Hammerless's light compiler now does vrad's `-softsun`, `-textureshadows` (alpha-tested foliage and fences casting partial shadows), `-scale` and `-ambient` in Extra vrad Options (they used to be left out); Exact lighting matches Valve's vrad to the byte with them (no supersampling). A map with no vis now gets vrad's faint ambient light, as Valve's vrad gives it.
- **Fast lighting is Hammerless's own**: the Fast quality is Normal's lighting with cheaper settings (no supersampling, 2 bounces, no prop lighting), no longer Valve's vrad in its rough `-fast` mode. The Fast Lighting checkbox is gone.
- **No more LDR lighting setting**: L4D2 only uses HDR lighting (Valve's own maps have none in LDR), and choosing LDR made Valve's vrad light the map. Every build is HDR.
- **Get / Set Entity Property** (logic nodes): read and change anything the game keeps on an entity: a player's health, speed, gravity, field of view, revive count; any entity's outline glow and its colour, colour and see-through amount, model scale, skin, animation frame, collision; a weapon's clip and upgrades. The search button lists all 2,631 properties L4D2 has, taken from the game itself (the networked ones from a recorded demo's tables, the rest by asking the running game on each of 335 entity classes), the useful ones first with a description; **For** narrows it to one class. Sockets follow the property's type, with an Index for list properties. Checked in game: the described properties stick when set, except HUD hiding, which the game puts back (set it on a timer). **Example 55: Speed Boost** uses both.
- **Six new logic examples (56 to 61)** built from Get / Set Entity Property, each doing what the game has no script function or input for: Sonar Pulse (commons glow through walls), Bottomless Clip, Progress Bar Gate (the game's own progress bar, no holding), No Guns in Here, Ghost Survivors (see-through) and Tunnel Vision (field of view narrows with health). All checked in the running game.
- **Example 62: Top-Down Camera**: one node (Height, Smoothing, Facing on it) gives every survivor a camera of their own straight above them that follows them smoothly without turning (a point_viewcontrol switched on for each player, moved by its speed every tick); on from map start like a camera mode (Turn Off / Turn On switch it during play). Checked in the running game.
- The build log no longer shows a harmless "can't load ... dll" warning from the light compiler. The lighting is unchanged.
- Entity-only smart builds now run Hammerless's own map compiler (`hlvbsp -onlyents`) instead of Valve's `vbsp -onlyents`. It writes the same map byte for byte (checked on the test maps and Valve's sample maps, lit and unlit, over a series of entity edits); Valve's runs only if it fails.

## 0.16.0 (test release, 2026-10-12)

- Logic groups no longer pile up: re-adding an example reuses its groups (no '.001' copies) and clears stale example groups nothing uses; examples' groups aren't kept once their nodes are deleted. **Remove Unused Groups** (Add > Groups) deletes every logic group no graph uses and gives '.001' copies their plain names back.
- **Swelling Pod (Example 49) is one node** with its settings on it: Burst When Near, Radius, Swell Time (Near), Shrink Time, Shooting Sets It Off, Shot: Swell First, Swell Time (Shot), Grow To, Burst Radius, Damage. Pods now swell while you're near and **shrink back when you leave**; the swell animation and size follow how far they've got (the animation always matches Swell Time). A shot pod keeps swelling to its burst, or bursts at once. Tested in game.
- **Car Alarm** (Add > L4D2 > Car Alarm): the campaigns' alarm car, Valve's own instance (the car, its glass, blinking lights, headlights, alarm and chirp sounds, random colour). Shoot it or bump it: the alarm goes off and a horde comes. The build copies the instance from the game's sdk_content beside the map (any instance a map names that the game has). Tested in game: a shot sets that car off (not another), and the horde comes.
- Logic node headers always show the node's type ("Text Check: A pod?"); example titles are a Note after it. Older files convert when opened.

## 0.15.0 (test release, 2026-10-12)

- **Flickering and switchable lights** (Selected Object > Light, on point and spot lights): **Pattern** makes the baked light flicker, waver, pulse or strobe in the game (the game's 12 patterns, or your own *Custom* brightness steps); **Switchable** lets logic turn it on and off (TurnOn, TurnOff, Toggle, SetPattern on an Entity Events node, which now accepts Blender lights); **Starts Off** keeps it dark until turned on. Each such light is baked into a layer of its own by Hammerless's compilers (no fallback to Valve's). Tested in game: on, off, back on, a pattern, a flicker, starting off; characters in the room dim with it.
- **Live Light Mixing** (Lighting panel): bake once, then change any light's colour or brightness (or the sun's and the sky's) and the Baked Lighting view follows at once, no rebake; **Build then keeps the mix**: when only lights' colour or brightness changed, the smart build mixes the lighting from its layers instead of baking (every lightmap page, bump pages and switchable lights' styles included; the light models and props get is worked out from the result, as a bake does). Each light is baked into a layer of its own alongside the normal bake (the Hammerless light compiler, on the GPU: about half a second more a light on a big map, instead of a bake per light). Light adds up, bounces included, so it's what baking again gives: measured against a real bake, lightmaps median 0.5% off and every luxel within 2% (two remixes in a row too), model lighting 0.2%; in game the remixed map looks the same as the bake. Normal bakes are unchanged, byte for byte.
- **New example: Lights Flicker While a Tank Lives**: lamps flicker from a Tank's spawn until no Tank is left.
- Light entities' colour keys (_light, _ambient) show a colour swatch (the colour wheel) and a brightness field.
- **New example: Power Goes Out**: a button makes the lights stutter, then die as a horde comes; 30 seconds later the power returns.

## 0.14.1 (test release, 2026-10-12)

- **Placed characters** (Add > Placed Character): one of the game's characters (commons, survivors, specials) playing one of its own animations in a loop: sitting, lying, leaning, banging on a door, in a chair... (a searchable list of the character's animations). In Blender the preview is the real character posed at a frame of that animation. Shots reach it; nothing is compiled (the game's own model).
- **New example: Sleepers**: bodies lying and sitting until disturbed. A survivor walking close, a gunshot within hearing or a shot at one wakes it: it gets up with the right animation for its pose, becomes a real common in the same clothes and rushes the closest survivor. Built from node groups: Sleeper, Wake Sleeper, Stand Up Animation, Replace With Common. Tested in game: walk-up and gunshot wakes, the woken commons attacked.
- **New example: Husks**: half-dead bodies that only fill the scene; one hit and they fall like a killed common (a real common in their place, killed at once). Tested in game.
- Audit fixes: husks fall once (not once per shotgun pellet); woken sleepers rush the survivor closest to them (the rush range counts from the survivor); a damage override caused again inside another (damage dealt from it) no longer mixes up their details, and game events put the details back; previews decode one frame; Placed Character's menu fixed; the panel says a model on a game skeleton borrows the game's animations; the game-mesh reader skips degenerate triangles. Tested in game: all 42 automated examples pass.

## 0.14.0 (test release, 2026-10-12)

- **Import Game Mesh** (on a game skeleton): the character's own mesh (body / head variant), standing on the skeleton, weighted to its bones, with its materials, as a Custom Model to edit into your own. Its game materials are used as they are (the commons' Infected shader, with their colour gradients). Tested in game: commons wearing our rebuilt copy of the common look like the originals.
- **Load Game Animation** (on a game skeleton): any of the character's game animations as a preview action in Blender (exact to the game); not built (the game has it).
- Custom Models: one of the game's own model materials is used as it is (a material that includes it), not just its texture.
- **Game skeletons** (Add > Game Skeleton): an armature with the bones of one of the game's characters (common infected, survivors, Hunter, Smoker, Boomer, Tank, Witch), standing, facing -Y as in the game's files. A mesh weighted to it (vertex groups named after the bones) becomes a model that borrows that character's whole animation library, its hitboxes (head, chest, arms, legs), attachments and IK; your own actions on the armature are added as extra animations. Tested: our compiled model's bones, hitboxes, attachments and animation libraries match the game's own common exactly; in game, a real common infected wearing it walks, sits, gets shot and plays its death animation.
- **New example: Reskinned Commons** (Examples 3): a mannequin (a stand-in mesh) on the common-infected skeleton, and logic that puts every common infected in it (For Each, Set Model). Tested in game: all ~35 commons on the map wore it within half a second and kept walking, sitting and lying down as commons do.
- Fixes to node groups (from an audit):
  - an event passed straight through a group (input wired to output) fired twice, four times when nested;
  - Make Group (Ctrl+G) gave an input the type of the node inside, not of what's wired in, which could break the wire;
  - Make Group could copy a selected Group Input / Output or frame in;
  - re-adding an example reused its group even after you edited it (now a fresh copy, and the groups that use it too);
  - two Group Outputs feeding one value output now warn;
  - a group's problems are reported once, not once per copy.
- Fixes to the new nodes:
  - Text Check with nothing to look for is false;
  - Fire Input takes numbers wired into Input / Value;
  - Split Text leaves out empty pieces.
- **Animated Custom Models**: a Custom Model whose mesh has an Armature modifier becomes an animated game model. Its deform bones, vertex weights (the strongest 3 per vertex) and every action of the armature (its action and the actions on its NLA tracks) become animations named after the actions; Cyclic Animation on makes one loop. Empties parented to a bone become attachment points. The prop is a prop_dynamic playing `idle` (or its first animation) on its own; logic plays others by name. Built through the game's studiomdl (our own model writer still makes the static props). Tested in game: a pod plays its idle and swell animations, its bones move.
- **New example: Swelling Pod** (Examples 3): an animated pod made by the example (mesh, armature, 'idle' and 'swell' actions), its behaviour a node group. A survivor who comes close sets it off: it swells, grows and bursts (an explosion, damage and a green flash of spores for survivors close by); shot, it bursts at once. Duplicates work too. Tested in game: walk-up (swell, grow, burst, 20 damage, removed) and shooting (bursts on the next tick, with nobody near).
- Per Player variables also work per entity (a prop, an infected wired into Player); a player's and an entity's values are kept apart now (before, a player's user id and an entity's number could share one).
- Research for reusing the game's own skeletons and animations: docs/dev/research (what the game's models contain, an animation decoder, how to compile animated models).

## 0.13.5 (test release, 2026-10-11)

- **Node groups for logic graphs** (like Blender's shader / Geometry Nodes groups): Ctrl+G puts the selected nodes into a group used by one Group node (wires in and out become its inputs and outputs), Tab goes in and out, Ctrl+Alt+G ungroups; Group Input / Output inside, the sidebar's Group tab edits the sockets; Shift+A > Groups adds any group again. Each copy is built on its own (values typed on a Group node reach the nodes inside; Set / Get Variable *This Group Copy* is per copy). Tested in a real Blender window (make, enter, edit sockets, leave, ungroup: the built graph stays the same).
- **Every example is built from plain nodes now**: the Script / Script Value code in Flashlight Battery, Third Person Muzzle Flash, Power-Up: Nuke and 8 other examples is replaced by nodes, with node groups where a part is reused (Flashlight Battery, Flashlight Is On, Flashlight Off, Muzzle Light, Explosion, Explode Common, Is a Survivor, Is a Special). The Nuke's wave is now a growing ring (the commons inside it explode, one with sound per tick). Tested in game: battery drain / empty / recharge, muzzle lights per shooter on the gun, the nuke wave.
- **New generic nodes**: Pick Value (one of two values by a condition), Fire Input (an input sent to an entity wired in, e.g. one just spawned), Text Check (contains / starts with / ends with / equals), Split Text (text into a list); Math bit operations (And, Or, Without: flags such as the flashlight bit); Set Variable's Add adds text on to the end.
- Fix: the add-on's version for Blender 4.0 / 4.1 (bl_info) said 0.13.3 in 0.13.4.

## 0.13.4 (test release, 2026-10-11)

- **Fix: example objects on maps with a map collection** (imported maps, or after Organize Scene): Add Example put its objects (e.g. Slow Motion Headshots' Time Scale entity) outside the map collection, so they weren't built and the example did nothing. They now go into the map collection. The build warning for a logic node whose object isn't built now says it may be outside the map collection (it said 'plain mesh').
- **New example: Flashlight Battery** (Examples 3): flashlights drain while on and recharge just as slowly while off (Lasts, 60 s); empty, the flashlight switches off and stays dead for Empty For (10 s), then comes back at 5% and recharges. One HUD line across the top shows every survivor's battery. No cheats; tested in the game (drain, switched off when empty, back at 5%, recharge).
- **New example: Third Person Muzzle Flash** (Examples 3): in third person the game's muzzle flashes light only models; this gives every player a point light on their gun's muzzle plus an extra light for zombies and survivors only (models need more light to look lit), flashed for one server tick per shot (full-auto flickers). Brightness, Model Brightness and Reach are Value nodes. Tested in the game: lights per shooter, parented to the gun, no cheats.
- **Sky light without a sun:** Sky Light Brightness is editable with Add Sun if Missing off; the build then adds the sky light alone (its entity's sun part at 0; brightness 0 adds nothing). Imported maps with no sun of their own get it too (before, the Sun settings did nothing on them).
- **New example: Random Zombie Sizes** (Examples 3): every common infected gets a random size between Min and Max (0.5 = half size, 2 = twice as big), with hitboxes that follow the new size. No cheats; tested in the game (30 commons, sizes 0.54-1.98, shots hit a giant's and a tiny one's whole body).
- **Slow Motion Headshots needs no cheats any more** (publishable, achievements stay on): it uses the game's Time Scale entity (func_timescale), which the example adds: Start blends the game to its Desired Timescale, Stop back to normal. Tested in game with cheats off: 30% speed after a headshot, normal again after the Delay.
- Nav Mesh panel: Show Game's Nav is hidden for now.

## 0.13.3 (test release, 2026-10-11)

- **The commons-only mark only goes where infected can't get out to the survivors** (sealed spots, roofs too high to drop from): commons on a roof or car with a way down jump down when they hear the survivors, so they're no longer lost picks.
- **Drop links off cars, crates and balconies:** the nav generator (the game's own too: 33 such islands on a real map) leaves the tops of props and small ledges with no link down, so commons placed there were lost picks. Now an area nothing can get out of gets a one-way drop link wherever a crouching player-sized box can move off its edge and fall clear (400 units at most). On a real map: 164 links, prop tops with the commons-only mark 61 -> 4, lost commons picks 32 -> 13.
- **Build Nav Mesh builds and analyzes** in one go, as Build does (the separate Analyze button is gone). Without the Authoring Tools it builds the nav only.
- **Nav Area (Add > Volumes):** one nav area exactly where you put it, at its outline from above and its bottom height. The nav made there is replaced by it; it's linked both ways to level nav beside its edges and one way to nav a drop below them (up to 400 units, like the generator). One big area on a roof is one pick in the Director's draw instead of dozens, and smokers and the other specials use it like any roof (commons stay off where survivors can't walk). Only for nav made in Blender.
- **Nav Culling (Nav Mesh panel), on by default:** like the game's own generator, nav grows only from the item spawns and Landmarks, so put a Landmark on each roof you want (smoker spots). Off, every flat top inside the map gets nav (0.13.2's behaviour). The Director spreads its commons over every nav area, so lots of roof areas cost street commons: on a real map the preview shows ~30 starting commons with culling on and landmarks on the roofs you want, ~17 with it off.
- **Copies of an imported map's props and other point entities are built** (Shift+D on a van, a light, a spawn): they used to be left out with only a warning. Copies of brush entities still aren't (add a new one, or duplicate it in Hammer).

## 0.13.2 (test release, 2026-10-11)

- **Roofs, ledges and walkways get nav automatically:** every flat top big enough to stand on inside the map seeds the nav, so places the flood from the item spawns never climbs onto (the game's own nav_generate leaves them empty too) get nav without a landmark on each. On a real map: 628 -> 1425 areas, roofs covered, built in 2.7 s. Areas survivors can't walk to are marked EMPTY, which (read from the game's code) only the wandering commons' placement reads: smokers, the other specials and hordes still use the roofs. The Director spreads its commons over all areas by count, so roof areas still cost street commons: the preview on that map goes from 30 to about 17 starting commons.
- **Smokers and the other specials can spawn on roofs again:** 0.13.1 marked areas survivors can't walk to EMPTY | NO_MOBS, which kept them off. The mark is now EMPTY alone, which keeps only the wandering commons off (they'd fill hidden roofs first).
- A new Landmark gets a free name (`landmark_2`, ...) instead of a second `landmark_1` (two with one name stop the build). 

## 0.13.1 (test release, 2026-10-11)

**Zombies**
- **Zombie Spawns preview** (Nav Mesh > Preview): where the AI Director puts its wandering common infected, from a seed (Reroll for another), with the survivors at the start or any point along the route. It shows which appear right away, which wait until the survivors come near, and which are lost to areas that can't hold zombies. It uses the Director panel's Max Common Infected as its cap. Checked against the game on a real map: the predicted counts matched what spawned closely.
- **Zombie report in Problems:** why a map has few zombies: budget lost to areas that can't hold wanderers (roofs, ledges, no-spawn marks), a short route, no horde in a normal run-through, and **dead zones** (stretches with almost nowhere hidden ahead of the survivors for zombies to come from). A new nav colour mode, *Hidden spawn spots ahead*, shows them on the map.
- **Areas survivors can't walk to from the start get no zombies** (the game wasted spawns on them).
- **The nav mesh goes around static props, like the game's own nav_generate:** nav under big props went from 74% to 8% (the game: 9%), which also splits open streets into the smaller areas the Director spawns in.

**Faster builds**
- **Build & Play keeps the nav mesh when only logic changed** (a new node, a delay): before, any change rebuilt and re-analyzed it.
- **Nav mesh 4-7x faster:** on styleguide_urban generation 12.7 s -> 1.7 s and analysis 11.4 s -> about 3 s; on Valve's big outdoor maps analysis about halves (c2m1 53 s -> 26 s, c3m1 61 s -> 31 s). The nav file is byte-for-byte the same as before.
- **Adding logic nodes never forces a full compile:** on maps where the map origin is solid (logic entities sit there) every new node recompiled geometry, visibility and lighting.
- **Builds use your Light Baking Control Volumes again:** with a Control Volume set to *Only inside* + *Light Baking*, Build and Build & Play bake only inside it (inside all such volumes); the rest of the map keeps its last bake. (For a while builds baked the whole map.)
- **Build & Play no longer bakes again what a bake just did:** after *Bake Lighting* (a volume, the view, the selection or the whole map), a build with nothing changed baked the whole map again, because the bake's area counted as a changed lighting setting. A partial bake made after lights or the map changed still leaves the next build to bake the rest.
- Each build's messages (what it compiled and why, timings, nav kept) are kept in `<map>.lastbuild.log` in the build folder.

**Other**
- **Add Example puts the example into your main logic graph** (the one open in the node editor), in a frame named after it, right of your nodes, instead of a graph of its own.
- **Deleting logic (or other features) now removes their files from the game:** a build deletes this map's script files the last build wrote and it doesn't (deleting every logic graph used to leave the old logic script in the game).
- Nav Mesh panel: Build Nav Mesh, Show Game's Nav and Analyze sit above the Preview.
- Visibility: the claim about the fast vis is now exact (it never hides a view through an opening wider than vvis's own 0.01-unit tolerance), with tools that check it.
- A build's warning count points at Problems, not the log text block.

## 0.13.0 (test release, 2026-10-11)

- **Import the game's own maps** (File > Import > *L4D2 Map (from the game)* or *Compiled Map (.bsp)*): decompiled into brushes, terrain, entities, props and decals, to study or remix. Checked by compiling the result again and comparing it with Valve's: on c1m1_hotel every brush comes back with the same planes, every terrain vertex and prop is the same, and 149 of 156 decals (the other 7 draw nothing). Lost in a compiled map: instances, visgroups, brush grouping.
- **Hammerless's own compilers are now the defaults for everything:** the vis and light compilers join the map and model compilers (Valve's are still in the menus). Maps and settings you already changed keep your choice.
- The Nav Mesh preview buttons say what they do: **Build Nav Mesh** and **Show Game's Nav**.
- **Visibility is many times faster** (Hammerless's vis compiler; styleguide_urban 47 s -> 4.8 s, c5m1_waterfront 18 s -> 3 s): areas that look through the same opening are worked out together instead of one route at a time. It never hides a view through an opening wider than vvis's own tolerance (0.01 units): the area pairs it hides that vvis shows are proven hidden, or seen only through a gap thinner than that (one on c1m1: 0.0003 units), and it draws about 1% more than vvis. *Visibility > Match vvis Exactly* gives vvis's own result instead.
- **The nav mesh is made in its own process:** Blender stays responsive while it's built and analyzed, the build doesn't wait for it to start, and Cancel stops it at once.
- **Closing Blender stops the build:** the compilers, light baking and nav mesh end with it, even mid-build or after a crash (the game keeps running).
- **Build timeline:** the build log ends with a chart of when each step ran (map compiler, vis, light, nav, game load) and which ones the build waited on.

## 0.12.3 (test release, 2026-10-10)

- **Camera node (Actions):** switches players to the game's over-the-shoulder third person view or back to first person, no cheats needed. With Player empty it acts on whoever set it off (walked into a Volume, pressed a Button), or everyone. New examples: Third Person Zone and Third Person Everywhere. Tested in game.
- **Warning when logic needs cheats:** a graph using a cheat-only console setting or command, or turning cheats on, gets one "Needs cheats" warning in Problems naming its nodes (public servers usually don't allow cheats; achievements are off once they're on). The list of cheat-only names comes from the game itself.
- **New logic example, Slow Motion Headshots (Examples 3):** every headshot slows the whole game to 30% for about two seconds. Built only from existing nodes (Game Event, If, Game Function, Delay). The game only changes its speed with cheats on, so they are on during the slow motion (the game says so, and achievements are off for that game). Tested in game.
- **Cancel any build or bake:** while Build & Play, Build, Bake Lighting or Compute Visibility runs, a red **Cancel** button replaces its button (Esc does the same). The compilers are stopped at once, the nav mesh and its analysis stop at their next stage, and nothing is copied to the game; the next build compiles the map again. Before, Esc only stopped watching and the compile carried on in the background. The navmesh's Build and Analyze have their own Cancel, which now also stops the compile Analyze started.
- **The Cycles bake no longer freezes Blender:** it runs in a background Blender (about half a second to start), so you can keep working while it bakes, and Cancel stops it.

## 0.12.2 (test release, 2026-10-10)

- **Crescendos no longer wipe the map's Director settings** (measured in game). After any crescendo the map used to run on the Director's defaults: No Random Hordes, the Tank, Witch and common limits and spawn timing were all gone. The map's settings are now its own, and a crescendo only changes what it needs (hordes on, the Tank limit raised) while it runs.
- **GI lighting:** with GI on, the ambient light on characters and props had no sky (56% of the right brightness). It is now within 0.4% of the result without GI.
- **Terrain lighting:** the lighting view and the Cycles bake laid displacement lightmaps out the wrong way. Terrain looked transposed or stretched, and the bake wrote it into other faces' lightmaps.
- **Smart builds no longer keep an outdated map when:**
  - you move a light's aim target, or a brush entity a light aims at;
  - you change the fog's far Z;
  - you edit an instance file in Hammer;
  - you place an entity in a room the compiler had filled;
  - you change detail sprites, no-shadow areas or area portal windows;
  - a compiler fell back to Valve's after a crash (the next build now compiles everything again).
- **The map compiler stops at the game's limits** (brushes, materials, areas, area portals and more) instead of writing a map the game rejects, and it fails cleanly on a disk or vphysics error. It still matches Valve's vbsp byte for byte on all 23 test maps.
- **Logic nodes:**
  - Script nodes wired in a loop call each other in order; an endless loop stops after 32 calls with a console message (tested in game).
  - Changing a node's function or setting gives its new defaults.
  - Event fields like `class` work.
  - Two graphs can't silently turn one object into two different entities.
  - HUD text from Random Value or Progress keeps updating.
- **A co-op map always loads in co-op**, even right after a scripted map. A Map Name that is one of the game's own maps is refused.
- **Auto-sort:**
  - Appended or imported reference collections stay outside the map.
  - Selecting everything no longer re-sorts every object.
  - Undo doesn't move restored objects.
  - Linked objects and hidden kind collections are left alone.
- **Terrain:**
  - Blend paint comes from the face it lands on, with the same result for byte and float colours.
  - Terrain uses its material's texture and lightmap scale.
  - An imported map's displacements count toward the 2048 limit.
- **Custom assets:**
  - Model materials follow the game's patch materials (no more purple checkerboard).
  - Texture names that differ only in case no longer collide.
  - Physics props with no solid part are warned about.
  - Models are remade when the model writer changes, and deleting every Custom Model removes its files.
- **Imported maps:**
  - Comments only count outside quotes.
  - Mirrored brushes come out right side out.
  - Instances that include themselves no longer hang the build.
  - Wall and slope displacements collide in the nav analysis.
  - Outputs keep their fire counts and delays.
  - Copies of imported entities are warned about instead of built wrongly.
- **Views:**
  - The Rendering Load view includes displacements and counts each face once.
  - 268 game materials that name their texture with `.vtf` show their texture.
  - Material Preview shows fences, glass and foliage as see-through.
- **Also:**
  - Physics Class is saved by name.
  - Old cubemaps read correctly.
  - The nav library's out-of-memory path and empty nav meshes no longer crash.
  - Smaller fixes from four audit rounds and a review of the fixes.
- Checked in game: 38 logic examples, the map compiler and custom model tests, crescendo settings before, during and after, the endless-loop guard, and a fog-distance map with GI lighting.

## 0.12.1 (test release, 2026-10-10)

- **Light compiler:** no more memory leak when bouncing light on the GPU. A mid-size map could use several GB and fall back to Valve's vrad. Lighting that runs alongside vis now takes vis's changes to the map's leaves (fog and water). It also no longer starts early on maps with fog distance (radial vis), where it can't be right: those light after vis. hlvrad and hlvbsp now fail on a write error instead of leaving a cut-short map.
- **Builds:**
  - Valve's tools running instead of ours is now listed in Problems. A build where that happened after a crash isn't counted as up to date, so the next build tries again.
  - Repainting a custom texture or editing a custom model now rebuilds the map.
  - A second Build can't start while the first is still making the nav, analyzing it or baking.
- **Brushes:** faces a fraction of a degree apart (a shallow roof or ramp) are no longer merged into one plane. That could put a long brush tens of units off. Faces with many corners always get a valid plane. Painted texture alignment is written more precisely, so textures far from the origin stay exact.
- **Imported maps:**
  - Copies of imported objects are built (they used to vanish), and renamed ones are still written back.
  - Mirrored imported brushes are no longer inside out.
  - `//` inside a value (a URL) no longer breaks the file, and an instance that includes itself no longer hangs the build.
  - Wall and slope displacements collide correctly in the nav analysis.
  - Moved entities, outputs' fire counts and delays are written exactly.
- **Logic nodes:**
  - Changing a node's settings no longer deletes its wires.
  - Script nodes wired in a loop take a step per frame instead of crashing the script.
  - Event fields named like a script keyword (`class`) work.
  - Two graphs turning one object into different entities is reported.
  - HUD text from Random Value or Progress keeps updating.
- **Other fixes:**
  - A collection instance set to Ignore isn't built.
  - A mesh with any game class becomes that brush entity.
  - Game material paths with `materials/` or `.vmt` work.
  - Damaged game VPKs are skipped.
  - The add-on shows its right version in Blender 4.0 and 4.1.

## 0.12.0 (test release, 2026-10-10)

- **Audit fixes.** *Texturing:* painting and export always use the same texture size, remembered on the material; a custom texture uses its exported power-of-two size. Faces far from the origin keep their alignment, because UVs stay near 0..1. Mirrored objects paint and read back right. World alignment on sloped faces reads back with the right scale and shift. Painting an object with modifiers hits the object's own face. Replace keeps painted faces' texel size. An imported map's materials keep their look. *Control Volumes:* Visibility needs Auto Seal, and warns when it's off, since func_detail doesn't seal. An Only Inside nav volume with no floor in it is reported. A volume without a closed brush acts as its box. *Partial bakes:* the last build's lighting is copied when the build starts, and only if it has lighting. The light compiler's keep-light matching is stricter: the full face key, the model checksum and bounds checks. Not Inside volumes win over kept lighting. *UI:* Clear Navmesh asks first; the Bake dropdown and the Map panel redraw less; tooltips and docs now use the new panel names.
- **Control Volume** replaces No Nav Volume and No Bake Volume: one volume, *Not Inside* or *Only Inside*, with toggles for what it controls: Nav Mesh (the nav generator, in Python and native, can now also make nav *only* inside), Light Baking, Visibility (brushes inside become func_detail), Sound (the trace skips it) and Zombie Spawns (no-spawn marks). Older volumes convert when a file opens and are still read.
- **Texturing panel** (Hammer's Texture Browser and Face Edit): browse every L4D2 texture with thumbnails (search, in the map, favourites, recent, folders), **Paint Faces** by clicking them (Shift: whole object, Alt: pick, right-click / Esc: stop), Apply to Selected faces or objects, per-face alignment (scale, shift, rotation, World / Face, justify and Fit, rotate 90, flip) live on the selected faces, and Replace one texture across the map. Painted faces export exactly the alignment they show (their UVs become Hammer's texture axes); unpainted faces stay world-aligned. Works on imported maps (a painted face rewrites just its side).
- **Bake Selected Objects, and partial bakes keep the rest:** Lighting's Bake dropdown has *Selected Objects* (re-bake around what you changed). Every partial bake (the view, the selection, a Bake-only volume) now keeps the last bake's lighting everywhere else instead of a flat colour: the light compiler copies it from the previous build for each face, room and prop that's unchanged (matched by its exact geometry, so a recompile doesn't lose it). On a real map: 6,410 faces outside the area kept exactly, lighting in 1.7 s. Bounce inside the area now comes from the real lighting around it.
- **Bake choices:** Lighting's Bake dropdown lists Whole Map, What the View Sees, and every No Bake Volume set to *Bake only inside* (by name). Those volumes now apply only when picked there: Build and Build & Play always bake the whole map, so a test volume can't cut a real build short.
- **Compute Visibility** (Visibility panel): compiles and works out visibility without lighting or the nav mesh; Build and Build & Play then reuse it.
- **Nav Mesh preview tidied:** *From the Scene* / *The Game's* side by side (a bin button clears the nav mesh), Analyze with its own clear button, a shorter summary and legend; what's shown is in the Preview header, the nav mesh's state under the settings.
- The Map panel shows only the Quality preset; the Lighting and Visibility levels are in their own panels.
- **Reorganized sidebar: each panel has everything for its job.** *Map* (was Build & Play): Map Name with the Organize Scene button beside it, Quality, Build & Play, Build, Play, Problems. *Lighting*: the everyday settings and one **Bake Lighting** button with what to bake (*Whole Map* or *What the View Sees*, replacing Bake View); under it *Baked Lighting* (the preview), *Environment* (sky, shown in the viewport, sky light, sun, fog), *Quality Details* and *Advanced* (the light compiler, HDR, vrad options). *Visibility*: quality, vis compiler and its views. *Nav Mesh*: its settings and *Preview*. *Sound*: its mode and Trace Sound. *AI Director* and *Logic Graphs*: panels of their own. *Settings*: folders, map and model compilers, *Map Defaults* (Auto Seal, Auto Detail, scale), game window, debug. Selected Object's Kind and Detail say what *Auto* means in the dropdown itself. Most explanation text moved into tooltips.
- **The map collection and Organize Scene** (Build panel, under Map Name): Organize Scene puts the map in a collection named after it (renaming the map renames it), sorted by kind: World, Detail, Terrain, Lights, Props, Custom Models, Entities (by the Add menu's categories), Brush Entities, Volumes, Prefabs (a preset with its parts), Instances; an imported map's collection goes in whole. Then **only what's inside the map collection is built** (exported, compiled, baked, given nav and sound): cameras, reference models, hidden collections and asset kits that collection instances copy stay outside, and the build log lists anything outside that would have been built. Settings that came from a collection (role, Detail) are copied onto the objects first, so the map builds the same. A scene without a map collection is built whole, as before. Ctrl+Z undoes it. After that the map stays sorted: anything added (Shift+A, the Add panel, presets with their parts, pasted or imported meshes, even when the active collection is outside the map) goes where its kind goes, and an object whose kind changes (a mesh made into a trigger) moves with it. Objects in collections you made inside the map stay where you put them.
- Fix: notes from reading the scene (like "Sound is off for an imported map") were left out of the build log.
- **Fix: imported maps ignored the Sky setting:** they wrote back the map's own `skyname`, so a different sky never reached the built map (nor the sky light). Import now sets Sky to the map's sky, and Build writes the Sky setting.
- **Sky dropdown and the sky in the viewport:** Sky & Sun's Sky is a dropdown of every skybox in Left 4 Dead 2, plus *Custom* to type a name. *Show in Viewport* draws the sky behind the scene in the 3D viewport (any shading mode, with a Brightness setting), oriented as the game shows it. Nothing is added to the .blend.
- **Lightmap Scale on imported maps:** an imported map's brushes keep the lightmap scale each face had in the map, so the Lightmap Scale setting didn't change them. New option under it, *Imported Brushes Too*: uses the scene's Lightmap Scale (or a material's own) for the imported brushes as well. Off by default, so an unchanged map still builds exactly as it was. A displacement too big for the scale (its lightmap is at most 125 luxels a side, and it can't be split like a brush face) gets the finest scale that fits instead of failing the build.
- **Bake View** (Lighting > Baked Lighting): bakes only what the 3D viewport sees, out to a distance you set (its view as a *Bake only inside* volume); the rest gets the flat ambient colour. For a quick look at one spot: on a real map, a view holding a quarter of the map's surfaces lit in 1.6 s instead of 3.2 s. Build & Play bakes the whole map again (a view bake is never reused for it).
- **Fix: changing No Bake Volumes didn't relight the map**, and a bake made with them could be reused by Build & Play. They now count as a lighting setting: changing them relights (without recompiling the map). Rooms wholly inside a skipped area also skip their ambient lighting.
- **Textured baked lighting view:** the lighting view's new *Textured* mode shows the compiled map as the game draws it: every surface's game texture times its baked light, props with their model textures and baked vertex light, see-through parts (fences, foliage) cut out. Textures go straight to the graphics card: nothing is added to the .blend.
- **Props in the baked lighting view:** static props are drawn with the light baked at their vertexes (Prop Lighting), next to the lightmaps, from the compiled map and the game's model files (the view's new *Props* checkbox). Works for Valve's vrad and the Hammerless light compiler.
- **No Bake Volume** (Add > Volumes): the light compiler doesn't bake surfaces inside it: they get the map's ambient colour (the Sun's ambient) and cost next to nothing, while still casting shadows on what is baked. Put it under the map or around anything never seen. Mode *Bake only inside* turns it around: only what's inside is baked, for quick test bakes of one area. Partly-covered faces are cut at the volume's edge; props' vertices and the per-room ambient light inside it get the ambient colour too. Bounced light from skipped surfaces is their ambient colour. Only for the Hammerless light compiler (Valve's vrad bakes everything, and the log says so); it isn't written into the map.
- **The Hammerless vis compiler does fog-distance (radial) visibility:** maps with an `env_fog_controller` far Z (or the `-radius_override` vvis option) no longer fall back to Valve's vvis. Decoded from L4D2's vvis and byte-identical to it; on Valve's styleguide_swamp about 10 times faster in Fast mode (2 s instead of 23 s) and 4 times in full (120 s instead of 475 s).
- **Fix: Auto Seal was ignored on imported maps.** Deleting a Valve map's outer shell (its giant sky walls, ceiling and floor) with Auto Seal on leaked the map, which broke vis and lighting. Auto Seal now wraps imported maps too (around the map's own brushes and entities as well as yours). Import leaves it off while the map has its own seal.
- **Fix: the Sound system on imported maps** placed its soundscape spots in the void (it only sees the scene's own brushes) and leaked the map: it's off for imported maps, which keep their own soundscapes.
- **No Nav Volume** (Add > Volumes): no nav mesh is made inside it. Put it around roofs, ledges, skybox floors and anything outside the playable space: the nav builder stops at it like a wall, so big maps build faster and stay under its limit (500,000 nav points). For nav made in Blender; it isn't written into the map.
- **Import Hammer maps (File > Import > Hammer Map (.vmf)).** Brushes (one object each, textured with their real alignment), displacements, entities with all their keyvalues and outputs, brush entities (an Empty with their brushes), props as their models. Build writes the map back exactly: what you didn't change is written as it was read (a moved face gets a new plane and keeps its texture settings), new objects are added the usual way, and the map's own sky, sun, spawns, Director and soundscapes are kept (Build adds none of its own). Instances are copied next to the built map. All 134 of Valve's sample maps come back identical. Not yet: editing displacements (they keep their imported shape).
- **Water overlays** (`info_overlay_transition`, the strips along a water's edge) in the Hammerless map compiler, byte-identical to vbsp: nothing falls back to Valve's vbsp any more.
- **The Hammerless map compiler does instances (`func_instance`)** the way Valve's vbsp does: the instance's brushes, displacements, overlays and entities moved and turned into the map, names prefixed or suffixed per the game's .fgd, `replace` parameters, outputs' targets, nested instances. Maps with instances no longer fall back to Valve's vbsp. Valve's sample maps: 132 of 134 byte-identical to vbsp (all 9 with instances), the 2 left are older, unrelated differences.
- **Lighting runs alongside vis.** With the Hammerless light compiler on the GPU and ray-traced bounce, the lighting starts as soon as the map is compiled instead of after vis: the faces' light and bounce don't need vis (it only spares rays a light can't reach: measured the same lightmaps to the byte), and the light compiler waits for vis only for what does (props' light, the sky's leaves). The map comes out byte-identical to lighting after vis. vrad's patch bounce still waits for vis.
- **Build steps no longer slow each other:** the nav mesh starts after the map compiler's preparation (both are Python: it took 3.8 s instead of 0.3 s). The light compiler takes `-visfrom <map>` and `-visthreads <n>`.
- Measured on a real map from nothing (FINAL, full vis, Build & Play to survivors in game): 35.3 s at the start of these changes, 26.6 s now.
- **About 6 s faster Build & Play:** a freshly built map has no *stringtable dictionary* (a list of the game's precached files it uses to compress network data), so the game built one at every load: about 10 s. Each build now keeps the dictionary the game saved into the previous build of the map (or, for a new map, the last one it saved for any Hammerless map). Measured on a real map: map start 9.1 s to 2.6 s after the compile, Build & Play 35 s to 30 s. The very first build on a computer still pays it once.

## 0.11.0 (test release, 2026-10-09)

- **Bounce lighting's links on the graphics card:** working out which surfaces bounce light to which (millions of visibility rays) now runs on the GPU: on a real map that step went from 0.26 s to 0.11 s; Normal lighting takes 1.0 s, Final 1.4 s, Ultra 2.2 s (RTX 4090).
- **Smoother Normal lighting on the GPU:** Normal casts 4 times vrad's sky rays when the Hammerless light compiler uses the graphics card (measured: half the error of vrad's 1 times, for 0.07 s more). With Valve's vrad or Exact Lighting it stays at 1.
- **Fix: big maps fell back to Valve's vrad.** The Hammerless light compiler stopped at 262,144 bounce patches (an older Source limit; L4D2's vrad takes more), so a large map quietly ran Valve's vrad instead: on a 2.6 million square foot map that was 27 s of lighting, now 4.7 s.
- **Lighting panel:** a warning when HDR isn't *HDR only*, since the Hammerless light compiler then hands the lighting to Valve's vrad.
- **Sky Rays** is a dropdown (1, 2, 4, 8, 16, 32, 64 times, or your own value).
- **Ray-traced bounced light (experimental):** Lighting's new *Bounce Method* can be *Ray Traced (GPU)* instead of vrad's patches. Every luxel sends rays (*Bounce Rays*, 1024 by default) and takes the light of whatever they hit, a bounce a pass, stopping once a pass adds under 0.2% (as vrad's bounces stop): bounced light in luxel detail rather than patch-sized blotches, without patches' light leaks, and even with Visibility off. It is as fast as vrad's way or faster (on a 2.6 million square foot map 1.3 s against 2.6 s, RTX 4090) and gives about the same overall brightness (1.04 to 1.08 times). Hammerless light compiler on the GPU only (not Exact). The light compiler takes `-gi <bounces>` and `-girays <n>`.

## 0.10.0 (test release, 2026-10-09)

- **A panel per system, each with its own Quality.** The sidebar now has *Lighting*, *Visibility*, *Nav Mesh* and *Sound* panels, each holding everything about it: the compiler, its settings and its view (the old *View* panel's parts moved into them; *Sky & Sun* moved from World to Lighting).
  - **Lighting Quality** (Off / Fast / Normal / Final / Ultra / Custom) fills in settings you can see and change: sky rays, supersampling (points, passes, edge threshold), bounces, bounce patch size, prop lighting, prop shadows from the full model, and *Fix vrad's Quirks*. Changing one makes it Custom.
  - **Visibility Quality** (Off / Fast / Full), with the vis compiler and Auto Detail.
  - **Build & Play's Quality** sets them all at once (Quick / Fast / Normal / Final / Ultra), and shows *Mixed* when they're on different levels. Files saved before are translated on load and build the same as before.
  - Changing only lighting settings relights the map without rebuilding its geometry.
- **Ultra lighting** (Hammerless light compiler): Final plus 8 × 8 supersampling points, more passes, a lower edge threshold, and vrad's quirks fixed: edge luxels vrad leaves dark (a stale value in its supersampling drops valid points), bounced light picked up from a face's lightmap rectangle instead of the face, far displacements hiding nearer faces, and props' bounced light missing far surfaces. It goes beyond vrad's look on purpose (it is not vrad-identical). On a real map on an RTX 4090: 2.6 s (15 s on the CPU).
- The light compiler takes `-sspoints`, `-sspasses`, `-ssthreshold`, `-fixquirks`, and vrad's `-chop` / `-maxchop` (bounce patch size, before ignored).
- **Fixes from a full audit:**
  - **Sky Light from an HDRI was turned half way round:** the sun in the image lit the map from the opposite side to where Blender shows it.
  - **Quality presets:** a scene made with this version could have its lighting settings reset when reopened; picking *Mixed* by hand now shows the real levels; an older file's own prop lighting choice is kept at every level.
  - **Smart builds:** changing Cycles' settings relights instead of rebuilding the whole map; the sky's picture only counts (and is only prepared) when the Hammerless light compiler lights the map; settings Fast lighting ignores don't relight.
  - **A Cycles bake that was skipped or failed** was recorded as done, so later builds never baked again.
  - **Build & Play:** a game you close while it's still starting no longer leads, a minute and a half later, to a bare game with the wrong window; an earlier build's console steps can't reach a newer launch; an installed Hammerless game mode is updated before the game starts.
  - **Crashes:** a Detail brush (or a brush entity without a name) used by a Button, Move or Show/Hide node; Sky Light *From the Skybox* with a sky that can't be read; a survivor start that reaches no floor (sound).
  - **Baked Lighting view:** it kept showing after opening another file, could show one map's lighting over another, and re-read the map every second after a build without lighting.
  - **Custom Models:** collision pieces too detailed for the game's format are left out with a warning (they were written broken); objects sharing a mesh but with different modifiers no longer share one model; alpha (Cutout / Blended) materials; game-path materials with a Surface keep their texture.
  - **Export:** Geometry Nodes instances of geometry export their own shape; Outputs with a comma are left out with a warning (they split into the wrong fields); a Director Settings node can't replace a crescendo's script; script functions from nodes with similar names no longer clash.
  - **Light compiler:** a map without visibility is lit directly only (as vrad does) instead of reading past its tables; very big maps stop with a clear message instead of overflowing; a graphics driver that refuses the GPU programs falls back to the CPU; GPU work is split so Windows never resets a busy graphics card.
  - **Map compiler:** maps over Valve's limits (leaf faces, leaf brushes, brush entities, primitives) stop with vbsp's message instead of writing a broken map.

## 0.9.0 (test release, 2026-10-08)

- **Lighting on the graphics card:** the Hammerless light compiler now lights the map on the GPU (Vulkan ray tracing: NVIDIA RTX, AMD RX 6000 and newer, Intel Arc). Direct light, supersampling, the light for moving models (leaf ambient) and static prop lighting all run there. Measured on a real map with an RTX 4090: Normal quality 2.2 s → 1.2 s, Final 7.3 s → 1.5 s. It looks the same as vrad's: 99.99% of lightmap pixels come out byte-identical (Final 99.92%; the rest are near-black pixels and single pixels on shadow edges), 99.996% of prop vertices, and the leaf ambient differs from vrad's no more than two vrad runs differ from each other. Without a capable card it lights on the CPU as before.
- **Exact Lighting (match vrad)** (*Settings > Compile*, under Light Compiler: Hammerless): ticked, the light compiler reproduces vrad's lighting bit for bit on the CPU instead (slower). Switching it relights the next build.
- The light compiler is now 64-bit; prop collision for shadows comes from a small helper (`hlphys.exe`) that runs the game's 32-bit physics library. The output is unchanged.

## 0.8.0 (test release, 2026-10-08)

- **Sky light from the sky (World > Sky & Sun > Sky Light):** instead of one colour from every direction, each part of the sky lights the map with its own colour, taken from the map's skybox (so the light matches the sky you see: warm from a sunset horizon, blue from above) or from an HDRI image (the picked one or the World's Environment Texture, with a rotation). The overall level stays your Sky Light Brightness: a floor under open sky gets as much light as before. Bounced light, props, grass and the light on zombies and survivors follow it. Needs the Hammerless light compiler (Valve's vrad lights the sky with one colour, with a note in the log).
- **Faster Build & Play:** the game starts as soon as you press Build & Play, so it boots while the map exports and compiles, and the map is sent to it once it reaches its menu. **Fast Map Loading** (*Settings > Game Window*, on by default) tests as a LAN-only game (`sv_lan 1`): measured, the map loads about 6 seconds faster, because the game no longer registers with Steam's servers on every load (untick it to let friends join online). From pressing the button to the map loaded: 18 s before, 8 s now (with a 4-second build).
- **Props lit per vertex by default:** Normal quality now bakes static prop lighting (`-StaticPropLighting`), so the game doesn't do it at every map load and props are lit better (Fast quality still skips it; Custom quality has it ticked by default).
- **Our own light compiler (Settings > Compile > Light Compiler: Hammerless):** a replacement for Valve's vrad: direct light (point, spot, sun with its spread, sky, light-emitting textures), bounced light, supersampling, displacements, prop shadows, the light for moving models (leaf ambient), grass and detail props, static prop vertex lighting, and Final quality (16 times the sky rays, props shadowing with their full model). Checked against vrad: test maps come out byte-identical with supersampling off; with it on, a few shadow-edge pixels differ slightly. About 3 times faster than vrad on all cores (a real map: 2.1 s against 6 s; Final 8 s against 16 s). Fast quality, LDR, extra vrad options and any failure use Valve's vrad, with a note in the log.

- **Our own map compiler (Settings > Compile > Map Compiler: Hammerless):** a replacement for Valve's vbsp, built the way Quake 2's map tools work (GPL) and checked against vbsp lump by lump: brushes and CSG, the BSP tree, portals, the leak check (with the same leak line), faces, detail brushes, displacements (neighbours, LOD vertices, lightmap samples), brush entities, areaportals (with their clip outlines and vbsp's areaportal leak line), physics collision (through the game's own vphysics.dll, like vbsp), static props, the default cubemap, detail props (grass from materials' %detailtype on faces and terrain, with the same random placement as vbsp, and prop_detail entities), overlays (info_overlay, on brushes and terrain; named ones stay for the game's scripts), water (water volumes and their fog data, the per-depth water materials in the map, the material seen from below, fluid physics, the automatic water_lod_control), cubemaps (env_cubemap: each shiny surface gets its own material patched to the cubemap it was given or the nearest one, and a placeholder cubemap texture until the game's buildcubemaps), info_no_dynamic_shadow, func_viscluster (the leaves it covers share one vis cluster), func_occluder, 3D skyboxes (sky_camera: its area left out of the world bounds, one vis cluster), blend materials on ordinary brush faces (their LightmappedGeneric copies, as vbsp writes them). On the test maps and the demo level the map comes out identical to vbsp's (the displacement physics differs only as much as vbsp's own runs do; on a 29,000-prop grass map every detail prop is byte-identical: Valve's x87 float maths was read from vbsp and vstdlib and reproduced step by step), and plays in the game. Not done yet: water overlays, instances; maps with those (and any failure) are compiled by Valve's vbsp, with a note in the log. Hammerless's map compiler is now the default. Checked on Valve's own sample maps (the Authoring Tools' sdk_content): 124 of 125 come out identical to vbsp's (the last differs by 0.002 units in one vertex); this found and fixed ladders (they stay climbable func_simpleladder brush models, as L4D2's vbsp makes them), no grass under water or inside func_detail_blocker, and several small rounding differences.
- **Custom Models face the way they do in Blender.** studiomdl turns every model 90 degrees about the vertical axis (measured: the stored vertices of a compiled model); Hammerless now writes them turned back, so model space is exactly the object's space.
- **Our own model compiler (the default):** Hammerless writes Custom Models' .mdl, .vvd, .dx90.vtx and collision .phy itself, no studiomdl or Authoring Tools needed (*Settings > Compile > Model Compiler* can switch back to studiomdl). Checked against studiomdl: identical vertices, normals, UVs and triangles, tangents matching (548 of 555 on a smooth monkey, the rest in the last digit), the same .mdl sections; the collision files have the same layout, sizes, mass centre, bounding spheres and edge structure. Known difference: the physics engine's own inertia approximation isn't public, so physics props store the true inertia of their shape. In the game: static props solid (multi-piece), physics props fall and settle, the nav goes around them, all draw like studiomdl's.
- **Custom Models (object role):** any mesh becomes a game model placed as a prop: Static, Dynamic (logic can move it) or Physics (falls, gets pushed; the game's own physics classes). Collision from each loose part's convex hull; linked copies share one model; materials (game textures or your own images) are made into model materials. Compiled with the game's studiomdl for now (our own model writer comes next). Tested in game: solid, nav goes around static ones, physics ones fall.

- **In-game test bench (for development, in `tests/ingame`):** drives the running game from Python (about 0.1 s per request), builds test maps without lighting in about 30 s, reads which logic wires fired, takes screenshots. `tests/ingame/test_examples.py` plays every logic example in the game and checks it: 38 of 42 automated (the rest need real play). It found the fixes below.
- **Debug Log** wire lines now say which graph they're in (`[Example 21: Two-Step Gate] button.pressed -> steps.in`), for maps with several graphs.
- **Fixes:**
  - Override questions the game asks while it creates the map's entities (Convert / Allow Weapon Spawn, Get Default Item) were answered before the map's logic existed, so most got the game's own answer (measured: every weapon spawn but one late one). The mode script now loads the logic early.
  - **Keep Across Maps** saved every map variable, entities included, instead of only the kept ones; on the next map the restored junk broke checks (a script error several times a second, and the Nuke never dropped). Only the kept variables, and only plain values, are saved now.
  - **Compare Values: Is Set** and the guard on entity functions only ask real entities whether they still exist.
  - Example 12 (Countdown to a Horde) started its horde when the map loaded: its When saw the countdown at 0 before it started. It now also waits for a 'counting' variable.

## 0.7.0 (test release, 2026-10-08)

- **Logic examples (Shift+A > Examples):** 20 ready-made graphs, from a hello message to an ambush that picks hidden nav areas ahead of the survivors. Each has notes on what it does and how, numbered frames, and any objects it needs (button, gate, room) at the 3D cursor.
- **Logic examples 2 (Shift+A > Examples 2):** 21 more (21-41), chosen so that between the two sets every node and every Override is used: map parts (sequences, lifts, fuses, power, teleporters, secret walls), zombies and the Director, scripting (vectors, lists, For Each) and all the Override questions.
- **Examples 3 (Shift+A > Examples 3):** special modes, starting with **Power-Up: Nuke** (Call of Duty style: a kill may drop a glowing pickup; walking over it blows up the common infected within an adjustable radius, nearest first, a few per tick; a 30 s cooldown before the next drop). Test map: `tests/fixtures/nuke_test.py` makes `demo/hl_test_nuke.blend`.
- **Branch: Toggle, Then Test** (flips the value, then fires If True / If False: a lever with one wire).
- **Logic editor menus:** one place per purpose (Events, Flow, Values, Scene, Actions, Director, HUD & Messages, Overrides, Script); the game's full function and event lists sit under Actions and Events.
- **Answer node:** works an Override's answer out from what the game asked (Blender doesn't allow wires from an Override back into itself). With If nodes, different answers for different cases.
- **Fixes:**
  - Override questions were answered outside the logic script's own scope: an Asked chain that reached a node like Spawn Zombie (or the debug log) failed with a script error (measured). And because the game keeps scripts' globals from map to map, a previous map's answers could answer the next map's questions. Now only the current map's logic answers, in its own scope.
  - **Can Pickup Object** answered yes by default, which would have let survivors carry every physics prop; the game's own answer is no (Valve's Holdout uses it to allow chosen props). For it and **Should Avoid Item** any yes now wins (before, their answers could never become yes).
  - **Spawn Zombie** (Where empty) could never give a second Tank: the game only places a Tank by itself while none is alive (measured, whatever the Tank limit). Hammerless now picks a spot like the Director's own (near the leading survivor, 600-1500 units away, out of sight) when the game won't. The Director's limits it lifts for the spawn are now changed on the table the Director actually reads.
  - The **Script** node's Result output didn't reach other nodes (anything wired from it read 0).
  - The game's **EntFire** function had no input types (its help lists names), so its delay went in empty and the game refused the call.
  - An event input took only one wire: wiring a second event into it (three buttons into one Counter) silently replaced the first. Event inputs now take any number, also in graphs saved before.
  - Overrides on the map's own weapon spawns (Convert / Allow Weapon Spawn) were only asked for spawns created after Hammerless's logic, so most were left as they were (measured). The logic is now created first.
  - Event wires that loop back (a Timer whose tick ends up stopping it) were dropped because Blender draws them red. They now work; a circle of value wires is still left out, with a warning.
  - **If** now runs inside script chains, so an event's details (the player, the item...) are still there after it.
  - A game function giving a value from nothing (no player yet, a removed entity) gives nothing instead of a script error.
  - The infected death event's `infected_id` is an entity, not a player.

## 0.6.0 (test release, 2026-10-07)

- **Light Compiler: Cycles (optional, Build & Play).** vrad still lays out the lighting, then Blender's Cycles bakes the lightmaps with the same lights and units vrad uses, on the GPU when there is one, and writes them into the map. Prop and character lighting and switchable lights stay vrad's.
  - **Matches vrad.** Samples are placed and filtered the way vrad's source does it. Measured on a real level against vrad: correlation 0.976, the same overall brightness within 1-3%, no fitting.
  - **Seam stitching.** Where two faces meet within 45 degrees, the lightmap texels next to the shared edge are adjusted (least squares) so both sides show the same light. Mean difference across edges: 1.6% for vrad, 0.02% stitched.
  - **Surfaces baked as one picture.** Connected faces in one plane are baked as a single continuous image at twice the lightmap resolution, so a floor vbsp cut into many faces can't disagree with itself.
  - **Faces nobody sees are skipped.** Using the nav mesh and the map's visibility data, faces no player position can see keep vrad's lighting and aren't baked; they still block and bounce light (22% of the lightmap on a real level).
  - **Settings:** Samples (default 1024; 256 is already within 0.3% of 4096), Stitch (on), Denoise (off: Blender's denoiser smears the packed bake, measured), and the log shows the time per step.
- **Lights fade with distance.** Point and spot lights were exported without falloff settings, so vrad lit everything they could see at full strength, however far away (the safe room light lit the whole map). They now get Hammer's default inverse-square falloff, and a Blender light's watts give the brightness Cycles would show. **Existing maps' lights look different (correct) after rebuilding.**
- **Logic nodes: all of L4D2's scripting.** New Add menus in the logic editor:
  - **Game Functions:** all 419 of the game's script functions (Player, Director, Nav Mesh, Entity, Find Entities, Entity Properties, Spawning, Sound, HUD...), with named inputs and descriptions, built from the game's own script help (`scripts/vscript_catalog.py` rebuilds the list).
  - **Game Events:** all 381 game events, their details as values (user ids become players).
  - **Script Blocks:** For Each, Set / Get Variable (map or per player, optionally kept across maps), Make Table, Get Field, Format Text, vectors, Compare Values, and Script / Script Value for your own code.
  - **Director, HUD & Overrides:** Director Setting (any of ~140 Director settings, changed while playing), Director Mood (the Director's intensity and warnings before a mob), HUD Text / Hide, and Override (the game asks the map before damage, chat, weapon spawns, zombie types...).
  - New wire types: text, vector, entity / player / nav area, and any value.
- **Co-op (Hammerless) game mode.** The game only uses overrides and a custom HUD in scripted mode, which plain co-op never turns on (tested). Maps that use those nodes are started in Hammerless's own co-op mode, installed as `addons/hammerless_mode.vpk`. The first time, restart the game once (it reads game modes when it starts).
- **Automatic sound (World > Sound):** Build ray traces the map from every floor survivors can reach and adds soundscapes. *Automatic Reverb* (the default) turns on the engine's own room reverb everywhere, which traces the space around you while playing (Valve's maps use it almost everywhere; a map without soundscapes didn't get it). *Reverb + City Ambience* also plays city ambience outdoors, and indoors a room tone with the outside coming in through the doorways and windows ("sound portals", placed where indoor spaces open to the outside, louder through wider openings), so the engine's 3D sound places it correctly as you move. *View > Sound* shows the result: outdoors, sheltered, indoors and the sound portals (**Trace Sound** works without building).

## 0.5.6 (test release, 2026-10-07)

- **View panel:** everything drawn over the viewport in one place, with three sections: *Nav Mesh* (the nav viewer with Build Navmesh, Analyze and Clear), *Baked Lighting* (Bake Lighting, the lighting view, Bake Settings) and *Visibility*. Rebuild Nav Next Time joins the other nav settings in Build & Play; Problems stays there too.
- **View > Visibility:** three views of the last build. *Portals*: the openings vis works through, showing how the map was split up, with tiny slivers (usually two brushes that almost line up) in red. *Rendering Load*: the map's faces coloured by how many faces the game draws from there, red where frame rate suffers first, and a button that puts the 3D cursor on the heaviest spot. *Vis Cost* (with Vis Compiler: Hammerless): portals coloured by the time vis spent on them, and the objects whose brushes those portals were split along, with their share of the vis time and a Select button.
- **Vis progress:** with Vis Compiler: Hammerless, Build shows how far vis has got and the time left ("Vis 42%, about 3 s left") in the Build & Play header and the status bar.

## 0.5.5 (test release, 2026-10-07)

- **Build settings at the top:** Nav Mesh, Nav Analysis, Zombies Climb Walls and Vis Compiler moved into the Build & Play panel, under the Build and Play buttons (Rebuild Next Time stays in Nav Mesh > Settings).

- **Faster visibility compile (optional):** *Vis Compiler: Hammerless (faster)* (in the Build & Play panel) runs Hammerless's own visibility compiler (`hlvvis.exe`) instead of L4D2's vvis, with the same results. Tested against vvis on 8 maps (a real level, the two demo maps, the level with water, with Auto Detail off and with Everything, rooms with an area portal, outdoor terrain), 3 runs each: every map file was byte-identical to vvis's, full and fast, except the heaviest map (Auto Detail off), where a borderline pair or two differed, as vvis's own runs differ from each other. About 3 times faster: 14.1 s to 5.2 s on the real level, 118 s to 38 s with Auto Detail off. If it ever fails, Valve's vvis runs instead; maps with fog-distance (radial) visibility, which Hammerless never writes itself, also use Valve's vvis for now. Valve's vvis stays the default. Build & Play on a real level, from scratch until playable in game: 45 s with Valve's vvis, 32 s with Hammerless vis; all Valve (nav made and analyzed by the game) 99 s.

## 0.5.4 (test release, 2026-10-06)

- **Detail per object or collection:** a brush's new **Detail** setting (*Selected Object* panel, under Role) makes it func_detail (*Detail*), keeps it a world brush (*World*), or follows the map's Auto Detail rule (*Auto*, as before). Collections have the same setting in their Properties tab. Use *Detail* on big furniture and piles of overlapping boxes, which the automatic rule (round or under 256 units) left as world brushes: in a test room, 36 overlapping boxes as detail cut the map's visibility pieces from 190 to 48. It works with Auto Seal off too, with a note listing those brushes (detail can't seal a map). Tool brushes and brushes touching an area portal stay world.

## 0.5.3 (test release, 2026-10-05)

- **Setup warning:** Build & Play now says up front when Left 4 Dead 2 wasn't found (it's found in any Steam library on its own, so this is rare), with the folder setting right there, or when the L4D2 Authoring Tools aren't installed, with where to get them. Before, you only found out when a build failed.
## 0.5.2 (test release, 2026-10-05)

- **Works in Blender 4.0 to 4.5 from one zip** (checked in 4.0.2: all tests, every panel and the viewport views; the zip installs, enables and draws its panels in 4.0, 4.2, 4.3, 4.4 and 4.5). Blender 4.0 / 4.1 predate extensions: install from *Preferences > Add-ons > Install*; 4.2+ from *Get Extensions > Install from Disk* as before. Two calls only Blender 4.1+ has (the Add panel's search hint, Start Fresh's confirm text) fall back on 4.0. Before, the zip installed in 4.0 but never showed in the add-ons list.
- Every compiled map counted as having baked lighting (the check read a lump's position instead of its size), so after an Analyze or a Quick build the Baked Lighting panel said "Baked" and offered to show lighting that wasn't there, and the game launch decided about fullbright from the same wrong answer.
- **Freeze recorder:** if Blender stops responding for 20 seconds, Hammerless writes where it was stuck to `hammerless_freeze.log` in the temp folder (see Troubleshooting), so freezes can be traced to the exact line.
- **Nav mesh memory cap:** the nav builder's step memory was capped by the biggest map built in the session, so after one huge or leaky build it could grow to about 1 GB and stall the next build after a scene switch. It now follows the current map, with a ceiling.
- **Native code hardening:** an out-of-memory in the nav builder or analysis now stops it with an error instead of crashing Blender; a damaged or half-written compiled map is reported instead of read past its end; positions that aren't valid numbers can't send a trace into an endless loop. The nav meshes and analysis it produces are unchanged (checked byte for byte, and 99.922% visibility match with the game as before).

## 0.5.1 (test release, 2026-10-05)

- **Terrain edges sank into a cliff, and the terrain's far edges were in the wrong place in game.** The terrain's patch grid started on a whole Hammer unit and used fixed-size cells, so its outer samples fell just off the terrain mesh and were sunk like holes: a sloped, unwalkable strip up to a cell (about 1.2 m) wide along the edges, which cut off safe room doors built against them, and compiled terrain that reached 1.6 m past the mesh. The grid now spans the terrain exactly (patches a little smaller than the Patch Size to fit): measured on a user map, the compiled terrain covers exactly the mesh's area, with heights within 1 mm of it.
- **Check (and Build) froze Blender on a high-poly object used as a brush** (a subdivided or rounded mesh with thousands of faces): checking it compared every face with every other. It's now fast at any size (a 32,000-face mesh: about 6 s), with the same verdicts on ordinary brushes. A new check catches what really breaks the map compiler: a brush side with more than 64 corners (for example a cylinder's cap with many segments) crashes it without a message; measured with L4D2's vbsp, which compiled brushes with 4,000 sides fine.

## 0.5.0 (test release, 2026-10-05)

- **Analyze Navmesh no longer bakes lighting.** When the walls changed it compiled the whole map, lighting included, which the analysis never uses; it now compiles only the walls and visibility (about 7 s less on a medium map), and doesn't put that unlit map into the game. The next Build bakes just the lighting. After a Bake Lighting, Analyze adds only the full visibility, and analyzes on it (before, it analyzed the bake's fast visibility, which can differ from the game's result). Analyze reuses a nav mesh Build Navmesh already made.
- When lights change and the full visibility is still to be added, the lighting is now baked after the visibility, so it uses the final one.
- The nav analysis starts as soon as the map's visibility is compiled, alongside the lighting step, instead of after it (it doesn't use the lighting). Same nav file; about 0.5 to 2 s faster per build (both steps share the CPU).
- **Clear buttons that really clear**: *Clear Navmesh* deletes the map's nav mesh, *Clear Analysis* removes its visibility data and hiding spots (keeping the areas), and *Clear Bake* deletes the baked lighting (with the compiled map that holds it), so the next build makes each again. Before, the nav buttons only cleared the viewport. *Settings > Folders & Game Data > Start Fresh* clears all of them at once.

## 0.4.0 (test release, 2026-10-05)

- **Reorganised sidebar.** Collapsible panels by category: Build & Play (with Problems), Add, Selected Object (only the sub-panels that apply: Material, Model, Terrain, Settings, Outputs), World (Sky & Sun, Fog, AI Director, Logic Graphs), Nav Mesh (Settings, Viewer), Baked Lighting (Bake Settings) and Settings (Compile, Game Window, Folders & Game Data, Scene, Debug). Collapsed panels show their status in the header. Labels line up, groups are spaced, and Settings > Compile summarises what the chosen Quality does.

## 0.3.0 (test release, 2026-10-05)

- **Bake Lighting** (Baked Lighting Viewer panel): bakes just the lighting, with the visibility step in its fast mode, and shows it: about 8 s instead of ~29 s on a medium map. Build and Build & Play reuse the bake and only add the full visibility (the lighting stays byte-identical).
- **Lighting is baked in HDR only**, which is what L4D2 uses (Valve's own maps have no LDR lighting): the lighting step takes half the time, with the same result in game. The Fast preset bakes HDR too (it baked the unused LDR copy).

## 0.2.0 (test release, 2026-10-05)

- **Baked Lighting Viewer**: shows the last build's lightmaps in the viewport (Lighting Only / Lit, exposure, X-ray), read straight from the compiled map. It tells you when there's nothing to show or the scene changed since the build, with a Build button right there.
- **Build** (was Compile Only) sits under Build & Play next to **Play** (was Launch Game), and now also makes and analyzes the nav mesh when needed. Export VMF moved to Advanced; Load Leak only appears when the last build leaked.
- The demo .blend no longer carries game textures and model previews (23 MB to 0.2 MB); *Refresh Previews* rebuilds them from your install.
- Preview meshes at the default scale got a stray `@52.49` in their names (a rounding check was too strict).
- README: not affiliated with Valve; credits for the Source SDK 2013 nav algorithms.
- Cleanup: unused functions and imports removed from the add-on; the zip holds only the add-on. Developer docs: a Contributing section, the demo maps and a guide to the in-game probes (`tests/ingame/README.md`).

## 0.1.0 (test release, 2026-10-03)

First version: Blender scenes to L4D2 maps with Build & Play, presets, game materials and models, logic nodes, Director / lighting / fog settings.

### Added
- **Nav mesh made in Blender**: a port of L4D2's nav generator (with native code) builds the nav while the map compiles.
- **Nav analysis in Blender**: visibility and hiding spots computed like the game's `nav_analyze` (visibility matches 99.92% of area pairs, hiding spots exactly), so the game loads the map once. Solid props, doors and brush entities block sight as they do in game.
- **Smart builds**: entity-only changes skip geometry and lighting; unchanged maps skip the compile.
- Nav views: *Where zombies can spawn*, *Zombie spawn marks* (EMPTY / NO_MOBS / OBSCURED), *What can be seen from the 3D cursor*, hiding spots.
- **Build Navmesh / Analyze Navmesh** buttons that turn into **Clear Navmesh / Clear Analysis**. Analyze compiles the map first when walls changed.
- A nav whose analysis never got saved is analyzed on the next launch.

### Fixed
- **Pre-release audit, round 1 (export and compile):**
  - A map built away from the world origin leaked from Hammerless's own helper entities.
  - Material *Surface* was ignored on the first build after opening Blender.
  - Collection instances and geometry-node instances were dropped; they now export.
  - Transparent textures rendered opaque (now `$alphatest` / `$translucent`). Different materials could overwrite each other's texture, and the wrong image (e.g. a normal map) could be used as the colour.
  - A stale map could be marked up to date when the scene changed during a compile; two compiles of one map could run at once.
  - After *Compile Only* the old nav mesh was kept; now the next Build & Play makes a new one.
  - Brush planes from three points on a line; terrain patches near the size limit broke the compile; tool brushes (hint, clip, areaportal) were made func_detail; spawns snapped up onto tables.
  - Map Name is cleaned up (lowercase, `a-z 0-9 _`).
- **Pre-release audit, round 2 (entities and presets):**
  - Triggers made from the catalog or *Make Brush Entity* never fired (no "touched by" flag); old scenes are fixed at build time.
  - Hidden or excluded entities and presets were still exported.
  - *Turn Selected into* also converted point entities, reset settings and changed materials on shared meshes.
  - A second copy of a preset (Tank Ambush, Gate + Button, Zombie Climb) shared names with the first, so either copy set off both.
  - Rotated safe rooms marked nav outside the room; marks now follow the room's real shape.
  - Crescendo names with capitals or spaces never started; bad stage values broke the script; the map's Director settings weren't restored after a crescendo, and No Random Hordes / Tank limit 0 cancelled crescendo stages.
  - Object names with quotes broke the generated nav-marking and Bot Walkthrough scripts.
  - Model previews with long paths were duplicated on every refresh and ignored *Units per Meter*.
  - The search button next to an entity's Class now changes that entity instead of adding a new one.
  - New warnings: no End Safe Room (no wandering zombies), Next Map not installed, renamed Director.
- **Pre-release audit, round 3 (logic nodes):**
  - Crescendo *On Finished* fired after every stage (measured: once per stage); now once, after the last. Horde and Crescendo nodes no longer hear each other's "finished".
  - A Director Settings node applied at Map Start was overwritten by the map-wide settings a second later.
  - Math *Modulo* used a function the game doesn't have, which stopped every When check in the map.
  - Delays and event relays ignored triggers while a delay was running (e.g. several kills in one moment counted once).
  - Graphs leaked into every scene's map, could be lost on save, ignored reroutes and muted nodes, and kept deleted objects; *Graph from Outputs* dropped delays, "only once" and parameters.
  - Logic entities sat slightly off the origin (could leak maps built elsewhere); several naming clashes between nodes and graphs; When "only once" stopped *On False*; Special Killed counted Tanks.
- **Pre-release audit, round 4 (nav):**
  - **Visibility analysis in Blender was off in real use**: the nav generator's world was also treated as a sight blocker (glass, fences, ladders), so after building the nav only 96.2% of area pairs matched the game. Now 99.92% in real use too (measured).
  - Running the analysis twice in a session on a bigger mesh could crash Blender (native memory bug).
  - Detailed prop models made the analysis take minutes (a train tank: 466 s, now 0.07 s); a damaged model or odd prop keyvalues no longer abort the analysis.
  - The game's flow-error row in the Problems list was deleted as soon as it appeared; repeated Build Navmesh stacked warnings; rooftops with drops were reported as unreachable islands.
  - Analyze could write its nav for whichever scene was active when it finished; the nav view showed another file's or map's nav; Build/Analyze/Clear could run on top of each other (now one at a time, Esc stops them).
  - Very large maps hitting the nav builder's limit are reported; the nav builder's cache no longer grows without limit across edits.
- **Pre-release audit, round 5 (panels, operators, packaging):**
  - L4D2 is found in any Steam library; a folder set to the `left4dead2` subfolder works. The L4D2 folder can be set once in the add-on's Preferences for every file, and is stored as a full path.
  - Check for Problems reported "L4D2 wasn't found" for game materials; Launch Game ran on maps that weren't compiled or were still compiling.
  - Build & Play no longer launches (or writes the nav for) a different scene or map name if you switch during the compile.
  - Logic graphs refer to their scene by name, so appending a graph from another file doesn't bring that file's scene along. Undo works for New Logic Graph and Graph from Outputs.
  - Changing an entity's Class keeps its name and shared settings; Difficulty *Keep Current* can be chosen; the monitor choice survives unplugging another screen; min/max pairs entered the wrong way round are swapped.
  - A warning when the .blend isn't saved (builds go to a folder Blender deletes on quit); a Work Folder or game folder that can't be written gives a clear error instead of a traceback; timers are removed when the add-on is turned off; the add-on is marked Windows-only.
- **Pre-release audit, round 6 (launching the game):**
  - Build & Play with Steam closed (or still signing in) failed with "Steam is not running". Hammerless now starts Steam and waits until it's ready (up to two minutes), then starts the game.
  - Closing the game while it was making its nav mesh made Hammerless start the game again later. It now stops and says so.
  - Two commands sent to the game in quick succession could lose the first.
  - Messages from the game steps (nav step failed, Steam not ready) now pop up in Blender instead of only going to the log; the in-game path report is collected for the whole nav generation, not only the first 5 minutes.
- **Pre-release audit, round 7 (docs and first run):**
  - Two .blend files with the same Map Name (e.g. the default `my_map`) silently replaced each other's map in the game; the build now warns.
  - Getting Started: delete the default cube first (a safe room placed at the origin ends up inside it), and give the map its own name.
  - The docs now match the add-on's labels: the Nav Mesh Viewer sub-panel (was "Nav Mesh (from the game)"), the problem list's Check button, the Material box in Selected Object, Custom Director Settings, Horde Every Min/Max, Turn Selected into Button, Shift+A > L4D2 > Start Safe Room. Undocumented settings (Export VMF, Auto Detail, Fog and Director header checkboxes, Launch Options, collection roles, Select All Parts…) are described.
  - Rebuild Nav Mesh's tooltip said to tick it after every geometry change; it's rebuilt automatically.
- **Rooms behind a gate got no wandering zombies**: Mover gates no longer block the nav by default (L4D2 blocks from map load, before the Director places zombies).
- A lit map loaded into a running game after an unlit one looked unlit (`mat_fullbright` stayed on).
- Build Navmesh and Analyze Navmesh now export the map exactly as Build does.

