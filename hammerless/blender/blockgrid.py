"""Blockout objects, and the grid shown on them.

A blockout object is a mesh the blockout tool made (or one marked as such): it carries TAG. Only those are carved by
the tool, and only those get the grid.

The grid is drawn over their faces like a texture would be, but it is an overlay: nothing is added to the objects.
It is the tool's own grid, in game units, so a line on a wall is a place a shape's edge can go. On a side square to
the world that is the world's grid. On a side that is not (a turned block, a slope) the grid runs along the side's
own edges and starts at its corner, never at a slant across it: frames() works that out for each side (all the
object's faces in one plane), and the tool draws on that same grid there. Every grid step is a faint line, every
MAJOR units a strong one. One shader draws all of them: the lines are worked out per pixel, so the grid costs the
same however fine it is, and thins out by itself with distance.

    blockgrid.rebuild(context)        # the objects' triangles, after something changed (not from a draw callback)
    blockgrid.draw(upm, grid)         # from a 3D view's POST_VIEW callback
"""
from __future__ import annotations

import bpy
from bpy.app.handlers import persistent
import gpu
import numpy as np
from gpu_extras.batch import batch_for_shader

TAG = "hl_blockout"
MAJOR = 64.0                  # (game units between strong lines: the height a survivor jumps onto)
SIDES = 4000                  # (objects with more faces than this get the world's grid: no blockout has that many)
_state = {"shader": None, "batch": None, "dirty": True, "triangles": 0, "error": None, "frames": {}}
_history_busy = False


def _schedule_rebuild():
    if _persistent_grid and not bpy.app.timers.is_registered(_rebuild_tick):
        bpy.app.timers.register(_rebuild_tick, first_interval=.02)


def _rebuild_tick():
    """Read scene geometry on the event loop, never from a drawing callback."""
    if _history_busy: return .05
    from . import blockworkspace, drawbrush
    op = blockworkspace.active or drawbrush._draw['op']
    if op is None: return None
    try:
        for window in bpy.context.window_manager.windows:
            area = next((a for a in window.screen.areas if a == op.area and a.type == 'VIEW_3D'), None)
            if area is None: continue
            region = next((r for r in area.regions if r.type == 'WINDOW'), None)
            if region is not None:
                with bpy.context.temp_override(window=window, area=area, region=region):
                    if dirty(): rebuild(bpy.context)
                area.tag_redraw()
            break
    except (ReferenceError, RuntimeError):
        # Closing an area or loading a file can precede the modal watchdog.
        return None
    return None


@persistent
def history_pre(*_args):
    global _history_busy, _grid_context
    _history_busy = True
    from . import blocktrace
    blocktrace.record('history.pre')
    _grid_context = None
    # The mesh and material RNA behind these records may be freed by history.
    # No Blender-data reads or writes belong in this pre-handler.
    _state.update(dirty=True, frames={}, batch=None, triangles=0)
    from . import blocksession
    blocksession.clear_history_cache()


@persistent
def history_post(*_args):
    global _history_busy
    _history_busy = False
    from . import blocktrace
    blocktrace.record('history.post')
    from . import blocksession
    blocksession.clear_history_cache()
    touch()

_VERT = """
void main()
{
  guv = uv;
  vec4 at = viewProjectionMatrix * vec4(pos, 1.0);
  /* Clip-space bias avoids grazing-angle fighting without expanding geometry. */
  at.z -= 0.000002 * at.w;
  gl_Position = at;
}
"""

_FRAG = """
float grid_lines(vec2 cell)
{
  vec2 w = max(fwidth(cell), vec2(1e-6));
  vec2 g = abs(fract(cell - 0.5) - 0.5) / w;
  float line = 1.0 - min(min(g.x, g.y), 1.0);
  /* lines nearer each other than about two pixels fade out */
  return line * (1.0 - smoothstep(0.15, 0.5, max(w.x, w.y)));
}

void main()
{
  /* guv: where the pixel is on its side's grid (frames()), in Blender units */
  vec2 uv = guv * upm;
  float a = max(grid_lines(uv / grid) * 0.22, grid_lines(uv / major) * 0.6);
  fragColor = vec4(colour.rgb, colour.a * a);
}
"""


def is_blockout(obj) -> bool:
    return obj is not None and obj.type == "MESH" and bool(obj.get(TAG))


def mark(obj, on: bool = True) -> None:
    if on:
        obj[TAG] = 1
    elif TAG in obj:
        del obj[TAG]
    _state["dirty"] = True
    _state["frames"] = {}


CUTTER = "hl_cutter"            # (on a cutter object: blockcut.py)


def is_cutter(obj) -> bool:
    return obj is not None and obj.type == "MESH" and bool(obj.get(CUTTER))


def make_cutter(obj) -> None:
    """The object as a cutter: a wireframe, not a blockout object, not built into the map."""
    mark(obj, False)
    obj[CUTTER] = 1
    obj.display_type = "WIRE"
    obj.hide_render = True
    obj.name = "Cutter"
    obj.hammerless.role = "IGNORE"


def show_cutters(context, on: bool) -> None:
    """Cutters are seen in the blockout tool's cutter mode only: otherwise just the holes they make."""
    for obj in context.view_layer.objects:
        if is_cutter(obj) and obj.hide_get() == on:
            obj.hide_set(not on)


def _world(co, m):
    return co.reshape(-1, 3).astype(np.float64) @ m[:3, :3].T + m[:3, 3]


def _axis(a) -> bool:
    return float(np.max(np.abs(a))) > 0.9999


def frames(obj):
    """The grid of each of a blockout object's faces: {"n", "u", "v": a row per face (world directions), "o": where
    the grid starts along u and v (Blender units), "own": True where that is not the world's grid}. Faces in one
    plane (a side) share one grid. Along a direction that is a world axis the grid is the world's; along one that
    is not, it starts at the side's corner. None when the object's shape cannot be read (scaled to nothing)."""
    hit = _state["frames"].get(obj.name)
    if hit is not None:
        return hit
    me = obj.data
    count = len(me.polygons)
    m = np.array(obj.matrix_world, np.float64)
    try:
        turn = np.linalg.inv(m[:3, :3]).T
    except np.linalg.LinAlgError:
        return None
    co = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("co", co)
    world = _world(co, m)
    normal = np.empty(count * 3, np.float32)
    me.polygons.foreach_get("normal", normal)
    n = normal.reshape(-1, 3).astype(np.float64) @ turn.T
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    # (the directions the tool draws in on a face when nothing else is known: drawbrush.frame_for's)
    up = np.where((np.abs(n[:, 2]) < 0.9)[:, None], (0.0, 0.0, 1.0), (1.0, 0.0, 0.0))
    u = np.cross(up, n)
    u /= np.maximum(np.linalg.norm(u, axis=1, keepdims=True), 1e-12)
    v = np.cross(n, u)
    for i, (j, k) in enumerate(((1, 2), (0, 2), (0, 1))):           # (square to the world: two world axes)
        square = np.abs(n[:, i]) > 0.999
        u[square], v[square] = np.eye(3)[j], np.eye(3)[k]
    o = np.zeros((count, 2))
    own = np.zeros(count, bool)
    out = {"n": n, "u": u, "v": v, "o": o, "own": own, "world": world}
    if 0 < count <= SIDES:
        start = np.empty(count, np.int32)
        total = np.empty(count, np.int32)
        me.polygons.foreach_get("loop_start", start)
        me.polygons.foreach_get("loop_total", total)
        lv = np.empty(len(me.loops), np.int32)
        me.loops.foreach_get("vertex_index", lv)
        if int(total.sum()) == len(lv) and np.array_equal(start, np.cumsum(total) - total):
            after = np.arange(len(lv)) + 1
            after[start + total - 1] = start
            edge = world[lv[after]] - world[lv]
            of = np.repeat(np.arange(count), total)                 # (the face of each loop)
            d = np.einsum("ij,ij->i", n, world[lv[start]])
            keys = np.round(np.column_stack([n * 1000.0, d * 1000.0])).astype(np.int64)
            _k, side = np.unique(keys, axis=0, return_inverse=True)
            side = side.ravel()
            order = np.argsort(side[of], kind="stable")
            cuts = np.searchsorted(side[of][order], np.arange(int(side.max()) + 2))
            first = np.zeros(int(side.max()) + 1, np.int64)
            first[side[::-1]] = np.arange(count)[::-1]
            for k in range(len(first)):
                loops = order[cuts[k]:cuts[k + 1]]
                f = int(first[k])
                nn, u0, v0 = n[f], u[f], v[f]
                if not len(loops):
                    continue
                e = edge[loops]
                e = e - nn * (e @ nn)[:, None]
                length = np.linalg.norm(e, axis=1)
                i = int(np.argmax(length))
                uu, vv = u0, v0
                real = length > 1e-9
                unit = e[real] / length[real][:, None]
                # (any edge along the world's directions: the world's grid, however the rest of the outline runs)
                squared = bool(len(unit)) and bool(np.any(np.maximum(np.abs(unit @ u0), np.abs(unit @ v0)) > 0.9999))
                if length[i] > 1e-9 and not squared:
                    along = e[i] / length[i]
                    a, b = float(along @ u0), float(along @ v0)
                    if max(abs(a), abs(b)) < 0.9999:                # (turned on its own plane: along its longest edge)
                        if abs(a) >= abs(b):
                            uu = along if a > 0 else -along
                            vv = np.cross(nn, uu)
                            vv = vv if float(vv @ v0) > 0 else -vv
                        else:
                            vv = along if b > 0 else -along
                            uu = np.cross(vv, nn)
                            uu = uu if float(uu @ u0) > 0 else -uu
                pts = world[lv[loops]]
                ou = 0.0 if _axis(uu) else float((pts @ uu).min())
                ov = 0.0 if _axis(vv) else float((pts @ vv).min())
                if uu is u0 and ou == 0.0 and ov == 0.0:
                    continue                                        # (square to the world: the world's grid)
                faces = side == k
                u[faces], v[faces], o[faces], own[faces] = uu, vv, (ou, ov), True
    _state["frames"][obj.name] = out
    return out


def frame_of(obj, index: int):
    """(n, u, v, ou, ov) of the grid on a blockout object's face, as frames() has it (tuples; ou, ov in Blender
    units), or None where it is simply the world's grid."""
    if not is_blockout(obj) or index < 0:
        return None
    got = frames(obj)
    if got is None or index >= len(got["own"]) or not got["own"][index]:
        return None
    return (tuple(got["n"][index]), tuple(got["u"][index]), tuple(got["v"][index]),
            float(got["o"][index][0]), float(got["o"][index][1]))


def cast(context, dg, origin, direction, kind: str = "SOLID", accept=None):
    """scene.ray_cast, past the faces that are hidden (a hidden brush is not there to point at) and, kind "SOLID":
    past the cutters (they are not there to draw on); kind "CUTTER": past everything but the cutters."""
    from mathutils import Vector
    origin, direction = Vector(origin), Vector(direction)
    if kind == "CUTTER":
        return _cast_cutters(context, dg, origin, direction, accept)
    got = (False, None, None, -1, None, None)
    for _ in range(64):
        got = context.scene.ray_cast(dg, origin, direction)
        hit, loc, _n, index, obj, _m = got
        if not hit:
            return got
        skip = is_cutter(obj) if kind == "SOLID" else not is_cutter(obj)
        if not skip and accept is not None and not accept(obj):
            skip = True
        if not skip and obj is not None and obj.type == "MESH":
            me = obj.data
            skip = 0 <= index < len(me.polygons) and me.polygons[index].hide
        if not skip:
            return got
        origin = Vector(loc) + direction.normalized() * 1e-4
    return (False, got[1], got[2], -1, None, got[5])


def _cast_cutters(context, dg, origin, direction, accept):
    """Pick cutter geometry directly, including faces coincident with a cut wall.

    Advancing a scene ray past rejected solid faces also skips the cutter face
    that made the hole. Each accepted cutter instead gets the original ray.
    Distances and normals are compared in world space, including scaled parents.
    """
    from . import blocksession
    direction = direction.normalized()
    best = (False, None, None, -1, None, None)
    distance = float('inf')
    for obj in context.view_layer.objects:
        if not is_cutter(obj) or obj.get('hl_hidden_brush') is not None or not blocksession._visible(obj, context):
            continue
        if accept is not None and not accept(obj):
            continue
        evaluated = obj.evaluated_get(dg)
        matrix = evaluated.matrix_world.copy()
        try:
            inverse = matrix.inverted()
        except ValueError:
            continue
        local_direction = (inverse.to_3x3() @ direction).normalized()
        local_origin = inverse @ origin
        for _ in range(64):
            hit, loc, normal, index = evaluated.ray_cast(local_origin, local_direction)
            if not hit:
                break
            world = matrix @ loc
            if 0 <= index < len(evaluated.data.polygons) and evaluated.data.polygons[index].hide:
                local_origin = inverse @ (world + direction * 1e-4)
                continue
            along = (world-origin).dot(direction)
            if 0 <= along < distance:
                distance = along
                best = (True, world, (inverse.transposed().to_3x3() @ normal).normalized(), index, obj, matrix)
            break
    return best


def major_for(grid: float) -> float:
    return MAJOR if grid < MAJOR else grid * 4.0


def _shader():
    if _state["shader"] is None:
        info = gpu.types.GPUShaderCreateInfo()
        info.push_constant("MAT4", "viewProjectionMatrix")
        info.push_constant("VEC4", "colour")
        info.push_constant("FLOAT", "upm")
        info.push_constant("FLOAT", "grid")
        info.push_constant("FLOAT", "major")
        info.vertex_in(0, "VEC3", "pos")
        info.vertex_in(1, "VEC2", "uv")
        iface = gpu.types.GPUStageInterfaceInfo("hl_blockgrid_iface")
        iface.smooth("VEC2", "guv")
        info.vertex_out(iface)
        info.fragment_out(0, "VEC4", "fragColor")
        info.vertex_source(_VERT)
        info.fragment_source(_FRAG)
        _state["shader"] = gpu.shader.create_from_info(info)
    return _state["shader"]


def triangles(context):
    """(points, normals, grid places) of every shown blockout object's triangles, in the world (Blender units):
    float32 arrays of n x 3, n x 3 and n x 2, a normal and a place on its side's grid per corner. None when there
    are none."""
    pos, nrm, uvs = [], [], []
    for obj in context.view_layer.objects:
        if not is_blockout(obj) or not obj.visible_get():
            continue
        me = obj.data
        me.calc_loop_triangles()
        count = len(me.loop_triangles)
        if not count or not len(me.polygons):
            continue
        got = frames(obj)
        if got is None:                                # (scaled to nothing)
            continue
        tri = np.empty(count * 3, np.int32)
        me.loop_triangles.foreach_get("vertices", tri)
        face = np.empty(count, np.int32)
        me.loop_triangles.foreach_get("polygon_index", face)
        hidden = np.empty(len(me.polygons), bool)
        me.polygons.foreach_get("hide", hidden)
        if hidden.any():                               # (a hidden brush has no grid either)
            keep = ~hidden[face]
            if not keep.any():
                continue
            face, tri = face[keep], tri.reshape(-1, 3)[keep].reshape(-1)
        at = got["world"][tri]
        of = np.repeat(face, 3)
        place = np.column_stack([np.einsum("ij,ij->i", at, got["u"][of]), np.einsum("ij,ij->i", at, got["v"][of])])
        pos.append(at.astype(np.float32))
        nrm.append(got["n"][of].astype(np.float32))
        uvs.append((place - got["o"][of]).astype(np.float32))
    if not pos:
        return None
    return np.concatenate(pos), np.concatenate(nrm), np.concatenate(uvs)


def rebuild(context) -> None:
    """The batch drawn by draw(), from the scene as it is now."""
    if _history_busy: return
    # Undo and cutter writes can leave evaluated data pending replacement.
    # Finish that update before touching an object's mesh wrapper.
    context.view_layer.update()
    _grid_objects.clear()
    _grid_objects.update(o.name for o in context.view_layer.objects if is_blockout(o))
    _state["dirty"] = False
    _state["batch"], _state["triangles"] = None, 0
    _state["frames"] = {}
    try:
        got = triangles(context)
        if got is None:
            return
        pos, nrm, uvs = got
        _state["batch"] = batch_for_shader(_shader(), "TRIS", {"pos": pos, "uv": uvs})
        _state["triangles"] = len(pos) // 3
    except Exception as ex:
        _state["error"] = repr(ex)


def dirty() -> bool:
    return _state["dirty"]


@persistent
def touch(*_args) -> None:
    """Something in the scene changed (a depsgraph handler): the batch is made again before it is next needed."""
    if len(_args) >= 2 and hasattr(_args[1], 'updates'):
        relevant = any(isinstance(u.id.original, bpy.types.Mesh) or
            (isinstance(u.id.original, bpy.types.Object) and (is_blockout(u.id.original) or is_cutter(u.id.original)))
            for u in _args[1].updates)
        if not relevant and not any(name not in bpy.data.objects for name in _grid_objects): return
    _state["dirty"] = True
    _state["frames"] = {}
    _schedule_rebuild()


def watch(on: bool) -> None:
    on = on or _persistent_grid
    handlers = bpy.app.handlers.depsgraph_update_post
    if on and touch not in handlers:
        handlers.append(touch)
    elif not on and touch in handlers:
        handlers.remove(touch)
    _state["dirty"] = True
    _state["frames"] = {}
    if not on:
        _state["batch"], _state["triangles"] = None, 0


def draw(upm: float, grid: float) -> None:
    """The grid over every blockout object, in the 3D view being drawn (a POST_VIEW callback)."""
    batch, rv3d = _state["batch"], bpy.context.region_data
    if batch is None or rv3d is None:
        return
    try:
        shader = _shader()
        gpu.state.depth_test_set("LESS_EQUAL")
        gpu.state.depth_mask_set(False)
        gpu.state.blend_set("ALPHA")
        gpu.state.face_culling_set("BACK")
        shader.bind()
        shader.uniform_float("viewProjectionMatrix", rv3d.perspective_matrix)
        from . import blockworkspace
        editing=blockworkspace.active is not None and blockworkspace.active.owner() is not None
        shader.uniform_float("colour", (1.0,.65,.3,1.0) if editing else (0.62, 0.86, 1.0, 1.0))
        shader.uniform_float("upm", float(upm))
        shader.uniform_float("grid", float(max(grid, 1)))
        shader.uniform_float("major", major_for(float(grid)))
        batch.draw(shader)
    except Exception as ex:
        _state["error"] = repr(ex)
    finally:
        gpu.state.face_culling_set("NONE")
        gpu.state.blend_set("NONE")
        gpu.state.depth_mask_set(True)
        gpu.state.depth_test_set("NONE")


_grid_objects = set()
_persistent_grid = False
_grid_handler = None
_grid_context = None


def draw_persistent():
    """Draw only in the active blockout viewport; background cutter updates stay independent."""
    global _grid_context
    context=bpy.context
    if _history_busy:return
    settings=getattr(context.scene,'hl_blockout',None)
    if settings is None or context.region_data is None: return
    from . import blockworkspace, drawbrush
    workspace=blockworkspace.active
    tool=drawbrush._draw['op']
    area=workspace.area if workspace else getattr(tool,'area',None)
    if area is None or context.area != area: return
    key=(context.scene.as_pointer(),context.view_layer.as_pointer())
    if key != _grid_context:
        _grid_context=key;touch()
    if dirty(): _schedule_rebuild()
    draw(context.scene.hammerless.units_per_meter,settings.grid)


def register():
    global _persistent_grid, _grid_handler
    _persistent_grid=True
    watch(True)
    for handlers in (bpy.app.handlers.undo_pre,bpy.app.handlers.redo_pre,bpy.app.handlers.load_pre):
        if history_pre not in handlers:handlers.append(history_pre)
    for handlers in (bpy.app.handlers.undo_post,bpy.app.handlers.redo_post,bpy.app.handlers.load_post):
        if history_post not in handlers:handlers.append(history_post)
    if _grid_handler is None:
        _grid_handler=bpy.types.SpaceView3D.draw_handler_add(draw_persistent,(),'WINDOW','POST_VIEW')


def unregister():
    global _persistent_grid, _grid_handler, _grid_context, _history_busy
    _persistent_grid=False
    _history_busy=False
    if bpy.app.timers.is_registered(_rebuild_tick):bpy.app.timers.unregister(_rebuild_tick)
    for handlers in (bpy.app.handlers.undo_pre,bpy.app.handlers.redo_pre,bpy.app.handlers.load_pre):
        if history_pre in handlers:handlers.remove(history_pre)
    for handlers in (bpy.app.handlers.undo_post,bpy.app.handlers.redo_post,bpy.app.handlers.load_post):
        if history_post in handlers:handlers.remove(history_post)
    if _grid_handler is not None:
        bpy.types.SpaceView3D.draw_handler_remove(_grid_handler,'WINDOW');_grid_handler=None
    _grid_context=None
    _grid_objects.clear()
    watch(False)
