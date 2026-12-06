"""Blockout: draw shapes that are convex brushes. Click a surface, move and click for the shape's length (a line at any
angle on the surface), move and click for its width, move and click for its height (nothing is held down; walls skip
the width: theirs is Wall Thickness): a block, wall, doorway, window, arch, floor, stairs, ramp, cylinder or room (core/blockshapes.py: every
piece is convex, one brush each), added as an object or carved out of the brushes it touches (the brushes are cut
into convex pieces round it, core/csg.py). On the grid (game units), aligned to the surface. The tool stays on
until Esc.

An arch drawn on a wall stands in the wall: its line is its top edge, the second step how far down it comes, the
third how deep it goes (it starts as deep as the wall is thick).

M, C, H, B, D, E = change a shape already there (blockedit.py): move a side, edge or corner, cut along a line,
hollow, bevel an edge, duplicate, extrude a face. Esc in one of those = back to drawing.

Keys: click = start, move + click = the line, move + click = the width, move + click = the height. 1-9 or Tab = the shape;
F = flip (stairs and ramps climb the other way, a wall's thickness goes to its other side; they climb from the
line's first point to its second);
[ ] = grid size; Shift = off the grid; a tap of Ctrl = cutter mode on or off (shapes drawn in it are cutters: blockcut.py; the tools then change cutters only); right mouse or Backspace = drop the shape being drawn; Esc = leave the tool.
Alt+click a face = draw on that face's grid from then on (its plane, carried on past its edges, lined up with its
longest edge and one of its corners), whatever is under the mouse; Alt+click on empty space = back to the
surface under the mouse and the world's grid. Ctrl+right click = delete the brush under the mouse (one brush of
its object); Shift+right click = hide it (only in the view: it is still built); Alt+right click = show every
hidden brush again.
Ctrl held while drawing the footprint (its first corner too) = the corner goes to what the mouse is on: a corner of another brush (both
ways), an edge (only across the edge: along it the corner still follows the mouse on the grid) or a face (flush
with it). While the height is set a ruler stands on the shape's nearest corner (a tick per grid step, numbered every
fourth) and the footprint's sizes are written on its edges; a height near one the game cares about (a step the
player walks up, a window's sill and top, the crouched and standing player, a jump, a door: the Sizes and Player
settings) is taken exactly, a blue line shows it and its name appears by the mouse. O = the grid on the blockout objects, on or off (blockgrid.py: an
overlay like a grid texture, on the objects this tool made or that were marked as blockout; on the face under the
mouse, numbers count from its bottom left corner, and the mouse's own place is written by it). Only blockout
objects are carved. Ctrl held while setting the height = the height of what the mouse is on: the nearest corner's of the face under it
(the top of a wall when the mouse is near its top edge, a floor's level when it is on the floor).
The view moves as usual (middle mouse, wheel, numpad)."""
from __future__ import annotations

import math
import time

import blf
import bpy

from .mapcollection import select_new
import gpu
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty
from bpy_extras import view3d_utils
from gpu_extras.batch import batch_for_shader
from mathutils import Vector
from mathutils.geometry import intersect_line_plane

from ..core import blockshapes as bs
from . import blockcut, blockedit, blockgrid, blocksession

GRIDS = (1, 2, 4, 8, 16, 32, 64, 128)
MAX_HEIGHT = 16384.0          # (game units: half the height of a Source map)
SNAP_PIXELS = 12.0            # (Ctrl: how near the mouse a corner or an edge is taken)
GUIDE_REACH = 3.0             # (game units: how near a named height the mouse's height is taken as it)
_draw = {"handler": None, "text": None, "op": None, "error": None}
SHAPE_ITEMS = [(key, name, text) for key, name, text in bs.SHAPES]
SHAPE_KEYS = [key for key, _n, _t in bs.SHAPES]
NUMBER_KEYS = ("ONE", "TWO", "THREE", "FOUR", "FIVE", "SIX", "SEVEN", "EIGHT", "NINE", "ZERO")
# left alone, so the view can be moved while the tool is on
NAVIGATION = {"MIDDLEMOUSE", "WHEELUPMOUSE", "WHEELDOWNMOUSE", "WHEELINMOUSE", "WHEELOUTMOUSE", "TRACKPADPAN",
              "TRACKPADZOOM", "MOUSEROTATE", "MOUSESMARTZOOM", "NDOF_MOTION", "NUMPAD_0", "NUMPAD_1", "NUMPAD_2",
              "NUMPAD_3", "NUMPAD_4", "NUMPAD_5", "NUMPAD_6", "NUMPAD_7", "NUMPAD_8", "NUMPAD_9", "NUMPAD_PERIOD",
              "NUMPAD_PLUS", "NUMPAD_MINUS", "NUMPAD_SLASH", "NUMPAD_ASTERIX", "HOME", "ACCENT_GRAVE"}


def frame_for(normal: Vector):
    """The drawing frame of a surface: (n, u, v), u and v world axes when the surface is axis-aligned."""
    a = [abs(c) for c in normal]
    i = a.index(max(a))
    if a[i] > 0.999:
        n = Vector((0.0, 0.0, 0.0))
        n[i] = math.copysign(1.0, normal[i])
        others = [k for k in range(3) if k != i]
        u = Vector((0.0, 0.0, 0.0))
        v = Vector((0.0, 0.0, 0.0))
        u[others[0]] = 1.0
        v[others[1]] = 1.0
        return n, u, v
    n = normal.normalized()
    up = Vector((0, 0, 1)) if abs(n.z) < 0.9 else Vector((1, 0, 0))
    u = up.cross(n).normalized()
    v = n.cross(u)
    return n, u, v


def _snap(x: float, grid: float, on: bool) -> float:
    return round(x / grid) * grid if on else x


def box_corners(n, u, v, d0, a0, a1, b0, b1, h, upm):
    """The 8 corners (Blender units) of a box on a surface: a, b along u, v; from the surface (d0 along n) up h
    (all in game units). Bottom four, then top four, each round the same way."""
    lo_a, hi_a = sorted((a0, a1))
    lo_b, hi_b = sorted((b0, b1))
    c0, c1 = sorted((0.0, h))
    out = []
    for c in (c0, c1):
        for a, b in ((lo_a, lo_b), (hi_a, lo_b), (hi_a, hi_b), (lo_a, hi_b)):
            out.append((u * a + v * b + n * (d0 + c)) / upm)
    return out


def box_sides(n, u, v, d0, a0, a1, b0, b1, h, tag):
    """The same box as planes in game units (+-u, +-v, +-n), each tagged."""
    lo_a, hi_a = sorted((a0, a1))
    lo_b, hi_b = sorted((b0, b1))
    c0, c1 = sorted((0.0, h))
    return [(tuple(u), hi_a, tag), (tuple(-u), -lo_a, tag), (tuple(v), hi_b, tag), (tuple(-v), -lo_b, tag),
            (tuple(n), d0 + c1, tag), (tuple(-n), -(d0 + c0), tag)]


# ---------------------------------------------------------------- settings
_D = bs.Sizes()            # (the defaults: the game's own)


class HL_BlockoutSettings(bpy.types.PropertyGroup):
    """What blockout shapes are sized by (game units). The defaults are core.blockshapes.Sizes': the game's own."""
    grid: IntProperty(name="Grid", default=8, min=1, max=128, description="The grid shapes are drawn on, in game "
                      "units ([ and ] change it while drawing)")
    keep_drawing: BoolProperty(name="Keep Drawing", default=True,
                               description="Stay in the tool after a shape, to draw the next (Esc leaves it)")
    show_ruler: BoolProperty(name="Ruler", default=True,
                             description="While drawing, show the footprint's sizes on its edges and a ruler up "
                                         "the shape's nearest corner")
    show_grid: BoolProperty(name="Grid on Blockouts", default=True,
                            description="While the tool is on, show its grid on every blockout object, like a grid "
                                        "texture (O while drawing). A faint line per grid step, a strong one every "
                                        "64 units; on the face under the mouse, numbers count from its bottom left")
    snap_guides: BoolProperty(name="Snap to Heights", default=True,
                              description="While setting a height, stop on the heights the game cares about (step, "
                                          "window sill and top, crouch, jump, player, door: the Sizes and Player "
                                          "settings) and show their names")
    wall_thickness: FloatProperty(name="Wall Thickness", default=_D.wall_thickness, min=1, max=512,
                                  description="How thick walls, doorways, windows, arches and a room's walls are")
    floor_thickness: FloatProperty(name="Floor Thickness", default=_D.floor_thickness, min=1, max=512,
                                   description="How thick a floor is, and a room's floor and ceiling")
    door_width: FloatProperty(name="Door Width", default=_D.door_width, min=1, max=1024,
                              description="The opening of a doorway. 56 x 104 is the game's "
                                          "interior door (doormain01); its saferoom door is 68 x 105")
    door_height: FloatProperty(name="Door Height", default=_D.door_height, min=1, max=1024,
                               description="How tall a doorway's opening is")
    window_width: FloatProperty(name="Window Width", default=_D.window_width, min=1, max=1024)
    window_height: FloatProperty(name="Window Height", default=_D.window_height, min=1, max=1024)
    window_sill: FloatProperty(name="Window Sill", default=_D.window_sill, min=0, max=1024,
                               description="How far above the floor a window starts")
    arch_segments: IntProperty(name="Arch Segments", default=_D.arch_segments, min=2, max=32,
                               description="Brushes round an arch's curve")
    arch_crown: FloatProperty(name="Arch Crown", default=_D.arch_crown, min=0, max=1024,
                              description="Solid left above the top of an arch's opening. 0: the opening reaches the "
                                          "top of the arch as drawn")
    step_rise: FloatProperty(name="Step Rise", default=_D.step_rise, min=1, max=64,
                             description="How tall a stair's steps are, at most (never over the player's Step Height)")
    cylinder_sides: IntProperty(name="Cylinder Sides", default=_D.cylinder_sides, min=3, max=64)
    player_width: FloatProperty(name="Width", default=_D.player_width, min=1, max=256,
                                description="The player's width. 32: a survivor's hull")
    player_height: FloatProperty(name="Height", default=_D.player_height, min=1, max=512,
                                 description="The player's standing height. 71: a survivor's hull")
    crouch_height: FloatProperty(name="Crouch Height", default=_D.crouch_height, min=1, max=512,
                                 description="The player's height crouched. 55: a survivor's hull")
    step_height: FloatProperty(name="Step Height", default=_D.step_height, min=1, max=128,
                               description="The tallest step the player walks up without jumping. 18: the game's")
    jump_height: FloatProperty(name="Jump Height", default=_D.jump_height, min=1, max=512,
                               description="The tallest ledge the player gets onto with a crouch-jump. 64: the height "
                                           "the game's navigation treats as jumpable")


def sizes(scene) -> bs.Sizes:
    s = getattr(scene, "hl_blockout", None)
    if s is None:
        return bs.Sizes()
    return bs.Sizes(**{k: getattr(s, k) for k in bs.Sizes.__dataclass_fields__})


# ---------------------------------------------------------------- a drawn shape
class Drawn:
    """A shape as drawn: the surface's frame (n, u, v, and d0 along n, game units), the drag from (a0, b0) to
    (a1, b1) along u, v, the height h (below the surface when negative), and how it is turned."""
    def __init__(self, shape, n, u, v, d0, a0, b0, a1, b1, h, upm, sz=None, flip=False, turn=False, lined=False,
                 own_width=False, poly=None):
        self.shape, self.n, self.u, self.v, self.d0 = shape, n, u, v, d0
        self.poly = poly                               # (a Polygon's corners, (a, b) along u, v)
        self.a0, self.b0, self.a1, self.b1, self.h, self.upm = a0, b0, a1, b1, h, upm
        self.sz, self.flip, self.turn = sz or bs.Sizes(), flip, turn
        # lined: the shape runs along u whatever its width (it was drawn as a line along u, then a width)
        # own_width: a wall shape as thick as drawn (b0 to b1), not as thick as Wall Thickness
        self.lined, self.own_width = lined, own_width

    def layout(self):
        """(length, width, height, to_frame): the shape's own box and how a point (l, w, h) of it sits in the
        surface's frame (a, b, c)."""
        da, db = self.a1 - self.a0, self.b1 - self.b0
        sign = lambda x: -1.0 if x < 0 else 1.0
        if self.shape == "POLYGON":                    # (its corners are in the frame already: only its sizes)
            pts = self.poly or [(0.0, 0.0)]
            return (max(q[0] for q in pts) - min(q[0] for q in pts), max(q[1] for q in pts) - min(q[1] for q in pts),
                    abs(self.h), lambda q: q)
        if self.shape in bs.DIRECTED:
            run_a = True if self.lined else (abs(da) >= abs(db)) != self.turn
            d_run, d_oth = (da, db) if run_a else (db, da)
            start_run, start_oth = (self.a0, self.b0) if run_a else (self.b0, self.a0)
            L, s_run, s_oth = abs(d_run), sign(d_run), sign(d_oth)
            if self.shape in bs.WALLS and self.own_width:
                W = abs(d_oth)
            elif self.shape in bs.WALLS:
                W = self.sz.wall_thickness
                if self.flip:                          # (a wall: its thickness to the other side)
                    s_oth = -s_oth
            else:
                W = abs(d_oth)
                if self.flip:                          # (stairs, a ramp: climbing the other way)
                    start_run, s_run = start_run + s_run * L, -s_run
        else:
            run_a = True
            L, W = abs(da), abs(db)
            start_run, start_oth, s_run, s_oth = min(self.a0, self.a1), min(self.b0, self.b1), 1.0, 1.0
        H = abs(self.h)
        base = 0.0 if self.shape in bs.NO_HEIGHT else min(0.0, self.h)

        def to_frame(p):
            run, oth = start_run + s_run * p[0], start_oth + s_oth * p[1]
            return (run, oth, base + p[2]) if run_a else (oth, run, base + p[2])
        return L, W, H, to_frame

    def ready(self) -> bool:
        """Its footprint has an area (a wall's: a length)."""
        L, W, _H, _f = self.layout()
        return L > 0 and W > 0

    def pieces(self):
        """[(points in game units (world), faces)] per convex piece."""
        L, W, H, to_frame = self.layout()
        if self.shape not in bs.NO_HEIGHT and H <= 0:
            return []
        if self.shape == "POLYGON":
            if not self.poly or not bs.can_close(self.poly):
                return []
            lo = min(0.0, self.h)
            out = []
            for part in bs.decompose(self.poly) or []:         # (an outline with dents: a brush per convex part)
                prism = bs.Prism(2, part, lo, lo + H)
                out.append(([self.u * a + self.v * b + self.n * (self.d0 + c) for a, b, c in prism.points()],
                            prism.faces()))
            return out
        out = []
        for p in bs.build(self.shape, L, W, H, self.sz):
            pts = []
            for q in p.points():
                a, b, c = to_frame(q)
                pts.append(self.u * a + self.v * b + self.n * (self.d0 + c))
            out.append((pts, p.faces()))
        return out

    def size_text(self) -> str:
        L, W, H, _f = self.layout()
        return f"{L:g} x {W:g}" + ("" if self.shape in bs.NO_HEIGHT else f" x {H:g}")


def add_shape(context, drawn: Drawn, material=None):
    """The drawn shape as a new brush object: each convex piece its own closed part (one brush each)."""
    pieces = drawn.pieces()
    if not pieces:
        return None
    verts, faces = [], []
    for pts, fs in pieces:
        base = len(verts)
        verts += [tuple(p / drawn.upm) for p in pts]
        faces += [[base + i for i in f] for f in fs]
    name = bs.NAMES.get(drawn.shape, "Brush") if drawn.shape != "BLOCK" else "Brush"
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.validate()
    if material is not None:
        me.materials.append(material)
    me.update()
    obj = bpy.data.objects.new(name, me)
    # A freshly drawn brush must not inherit Ignore/Entity from the active
    # Outliner collection. Detail inheritance still follows the normal sorter.
    obj.hammerless.role = 'BRUSH'
    blockgrid.mark(obj)
    context.collection.objects.link(obj)
    _outward(me)
    for o in context.selected_objects:
        o.select_set(False)
    select_new(context, obj)
    context.view_layer.objects.active = obj
    return obj


def carve_shape(context, drawn: Drawn, material=None) -> int:
    """The drawn shape cut out of every blockout brush it touches: each becomes the convex pieces round it.
    Returns how many objects were cut. Brushes that are not blockout objects are left alone; the ones the shape
    reaches are named in carve_shape.skipped."""
    carve_shape.skipped = []
    from ..core import csg
    from .brushtools import CUTTER_TAG, _Side, read_brushes, write_brushes
    from .extract import effective_role
    from .mapcollection import map_objects
    context.view_layer.update()
    pieces = drawn.pieces()
    if not pieces:
        return 0
    cutters = [[(n, d, CUTTER_TAG) for n, d in bs.planes([tuple(p) for p in pts], fs)] for pts, fs in pieces]
    every = [p / drawn.upm for pts, _f in pieces for p in pts]
    lo = Vector([min(c[i] for c in every) for i in range(3)])
    hi = Vector([max(c[i] for c in every) for i in range(3)])
    inside = map_objects(context.scene)
    n = 0
    for obj in context.scene.objects:
        if obj.type != "MESH" or obj.name not in inside or not obj.visible_get():
            continue
        if not (effective_role(obj) == "BRUSH" or obj.hammerless.classname == "func_detail"):
            continue
        bb = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
        if any(min(v[i] for v in bb) > hi[i] or max(v[i] for v in bb) < lo[i] for i in range(3)):
            continue
        if not blockgrid.is_blockout(obj):         # (not made for this: a model, a sculpt, another tool's brush)
            carve_shape.skipped.append(obj.name)
            continue
        recs = {CUTTER_TAG: _Side(material, None, False)}
        parts, recs = read_brushes(obj, drawn.upm, 0, recs)
        out, touched = [], False
        for sides, convex, raw in parts:
            if not convex:
                out.append(raw)
                continue
            whole = csg.intersect(sides, sides)
            if whole is None:                          # (no solid to cut, e.g. a flat part: kept as it is)
                out.append(raw)
                continue
            now = [whole]
            for cutter in cutters:                     # (each of the shape's pieces out of what is left)
                left = []
                for piece in now:
                    if piece is None:
                        continue
                    if csg.intersect(piece.sides, cutter) is None:
                        left.append(piece)
                    else:
                        left += csg.subtract(piece.sides, cutter)
                        touched = True
                now = left
            out += now
        if touched:
            if obj.data.users > 1:                     # (linked duplicates: only the one the shape touches is cut)
                obj.data = obj.data.copy()
            write_brushes(obj, [p for p in out if p is not None], recs, drawn.upm)
            n += 1
    return n


def constraint_allowed(op, name, plane=False):
    from .blocktransform import AXES, constrain_vector
    axis=AXES[name]
    if plane and op.tool not in ('MOVE','DUP','EXTRUDE'):return False
    if op.tool in ('CUT','DRAW'):return abs(axis.dot(op.n))<=1e-4
    if op.tool=='EXTRUDE' or (op.tool=='MOVE' and op.sub=='SIDE'):
        normals=[item['n'] for item in getattr(op,'workspace_group',[]) if item]
        if not normals and op.ed:normals=[op.ed['n']]
        valid=[constrain_vector(n,name,plane).length>1e-4 for n in normals]
        return not valid or (all(valid) if op.tool=='EXTRUDE' else any(valid))
    return True


def tool_menu_actions(op):
    """Actions available in the active child tool, independent of popup drawing."""
    actions=[]
    if op.tool=='CUT':
        actions += [('1: Clicked brush','CUT_SCOPE:BRUSH'),('2: All brushes in clicked object','CUT_SCOPE:OBJECT')]
    if op.tool=='DRAW':
        for index,key in enumerate(op._shapes()):
            prefix='Cancel current shape; draw ' if op.stage!='HOVER' else 'Draw '
            actions.append((prefix+bs.NAMES[key]+' - '+str(index+1),'SHAPE:'+key))
        if op.stage=='HOVER':
            actions.append(('Toggle Add / Subtract - Ctrl','TOGGLE'))
        if op.stage=='POLY':
            actions.append(('Close polygon - Enter','KEY:RET'))
            if len(op.poly or [])>1:actions.append(('Remove last point - Backspace','KEY:BACK_SPACE'))
        if op.stage=='LINE':
            actions.append(('Straight on drawing grid - A ('+('On' if getattr(op,'straight_line',False) else 'Off')+')','KEY:A'))
    elif op.stage=='EDIT':
        if op.plan is not None:actions.append(('Confirm current preview - Enter / Click','CONFIRM'))
        if op.tool=='BEVEL':
            actions += [('More bevel segments - Wheel Up','KEY:WHEELUPMOUSE'),('Fewer bevel segments - Wheel Down','KEY:WHEELDOWNMOUSE')]
        if op.tool=='DUP':
            actions += [('More copies between - Wheel Up','KEY:WHEELUPMOUSE'),('Fewer copies between - Wheel Down','KEY:WHEELDOWNMOUSE')]
        if op.tool=='MOVE' and op.sub=='SIDE':actions.append(('Toggle coplanar faces - L','KEY:L'))
    if op.tool in ('MOVE','DUP','EXTRUDE','CUT') or (op.tool=='DRAW' and op.stage=='LINE'):
        from .blocktransform import AXES, constraint_name
        for name,axis in AXES.items():
            if constraint_allowed(op,name):actions.append(('Constrain '+name+' - '+name,'KEY:'+name))
            if constraint_allowed(op,name,True):
                actions.append(('Constrain '+constraint_name(name,True)+' - Shift+'+name,'PLANE:'+name))
    actions += [('Finer grid - [','KEY:LEFT_BRACKET'),('Coarser grid - ]','KEY:RIGHT_BRACKET')]
    if op.workspace_draw and op.stage!='HOVER':actions.append(('Cancel current shape - Esc','RESET'))
    actions.append(('Cancel tool / Return to selection - Esc','EXIT'))
    return actions


class HL_OT_blockout_tool_menu_action(bpy.types.Operator):
    bl_idname='hammerless.blockout_tool_menu_action'
    bl_label='Blockout Tool Action'
    action:bpy.props.StringProperty()

    def execute(self,context):
        op=_draw['op']
        if op is None:return {'CANCELLED'}
        if self.action not in {action for _title,action in tool_menu_actions(op)}:
            return {'CANCELLED'}
        op.menu_action=self.action
        if op.area:op.area.tag_redraw()
        return {'FINISHED'}


class HL_MT_blockout_tool_context(bpy.types.Menu):
    bl_idname='HL_MT_blockout_tool_context'
    bl_label='Current Blockout Tool'

    def draw(self,context):
        op=_draw['op']
        if op is None:return
        for title,action in tool_menu_actions(op):
            self.layout.operator('hammerless.blockout_tool_menu_action',text=title).action=action
        self.layout.separator()
        self.layout.label(text='Hold Shift: off grid')
        if op.tool=='INSET':self.layout.label(text='Type border width; Enter to slice')
        elif op.tool not in ('BEVEL','HOLLOW'):self.layout.label(text='Hold Ctrl: surface / vertex snap')


class HL_OT_draw_brush(blockedit.EditTools, bpy.types.Operator):
    bl_idname = "hammerless.draw_brush"
    bl_label = "Draw Shape"
    bl_description = ("Draw a blockout shape made of convex brushes: click a surface, move and click for its length (a line "
                      "at any angle), then its width, then its height. 1-9 / Tab: the shape; F: flip; [ ]: grid; "
                      "Ctrl: snap to the brush under the mouse; Shift: off the grid; Alt+click a face: draw on its grid (Alt+click empty space: back to normal); Ctrl / Shift / Alt + right click: delete / hide a brush / show all; "
                      "right mouse: drop the shape; Esc: leave the tool")
    bl_options = {"REGISTER", "UNDO"}
    workspace_drag: bpy.props.BoolProperty(default=False, options={"SKIP_SAVE"})
    workspace_scope: bpy.props.StringProperty(options={"SKIP_SAVE"})
    workspace_edit: bpy.props.StringProperty(options={"SKIP_SAVE"})
    workspace_sub: bpy.props.StringProperty(default="SIDE", options={"SKIP_SAVE"})
    workspace_draw: bpy.props.BoolProperty(default=False, options={"SKIP_SAVE"})
    mode: EnumProperty(name="Mode", default="ADD", items=[
        ("ADD", "Add", "A new brush object"),
        ("CARVE", "Cutter", "The shape is a cutter: it stays, as a wireframe, and is cut out of every blockout "
                            "object it reaches. Move or delete it and the hole follows")])
    shape: EnumProperty(name="Shape", default="BLOCK", items=SHAPE_ITEMS)
    grid: IntProperty(name="Grid (units)", default=0, min=0, max=128, options={"SKIP_SAVE"},
                      description="0: the Blockout panel's grid")

    @classmethod
    def poll(cls, context):
        return blocksession.enabled() and context.area is not None and context.area.type == "VIEW_3D" and context.mode == "OBJECT"

    # ------------------------------------------------------------ the surface under the mouse
    def _mouse(self, event):
        return event.mouse_x - self.region.x, event.mouse_y - self.region.y

    def _pick_view(self, context, event) -> None:
        """The 3D view the mouse is in (quad view has four), while no shape is being drawn."""
        for r in context.area.regions:
            if r.type == "WINDOW" and r.data is not None and r.x <= event.mouse_x < r.x + r.width \
                    and r.y <= event.mouse_y < r.y + r.height:
                self.region, self.rv3d = r, r.data
                return

    def _over_view(self, context, event) -> bool:
        """The mouse is on the 3D view itself: inside it, and not on a sidebar, toolbar or header lying over it
        (Blender draws those on top of the view: a click there is theirs)."""
        x, y = self._mouse(event)
        if not (0 <= x < self.region.width and 0 <= y < self.region.height):
            return False
        for r in context.area.regions:
            if r.type != "WINDOW" and r.width > 1 and r.height > 1 and \
                    r.x <= event.mouse_x < r.x + r.width and r.y <= event.mouse_y < r.y + r.height:
                return False
        return True

    def _ray(self, context, event):
        co = self._mouse(event)
        return (view3d_utils.region_2d_to_origin_3d(self.region, self.rv3d, co),
                view3d_utils.region_2d_to_vector_3d(self.region, self.rv3d, co))

    def _pick_plane(self, context, event) -> None:
        """Alt+click: the face under the mouse becomes the grid (see the module's notes)."""
        origin, direction = self._ray(context, event)
        dg = context.evaluated_depsgraph_get()
        hit, loc, normal, index, obj, matrix = blockgrid.cast(context, dg, origin, direction)
        if not hit:                                   # (empty space: back to the world's grid)
            if self.plane is not None:
                self.plane = None
                self.report({"INFO"}, "Back to the world's grid")
            else:
                self.report({"INFO"}, "Alt+click a face to draw on its grid")
            return
        n, wu, wv = frame_for(Vector(normal))
        u, corner = None, Vector(loc)
        if obj is not None and obj.type == "MESH":
            me = obj.evaluated_get(dg).data
            if 0 <= index < len(me.polygons):
                pts = [matrix @ me.vertices[i].co for i in me.polygons[index].vertices]
                longest = 1e-6
                for i, a in enumerate(pts):
                    e = pts[(i + 1) % len(pts)] - a
                    e = e - n * e.dot(n)
                    if e.length > longest:
                        longest, u, corner = e.length, e.normalized(), a
        if u is None or abs(u.dot(wu)) > 0.9999 or abs(u.dot(wv)) > 0.9999:
            u, v = wu, wv                              # (square to the world: the world's own directions)
        else:
            v = n.cross(u).normalized()
            u = v.cross(n)
        g = corner * self.upm
        self.plane = {"n": n, "u": u, "v": v, "d0": g.dot(n), "ou": g.dot(u), "ov": g.dot(v),
                      "obj": obj.name if obj is not None else "", "index": index}
        self.report({"INFO"}, "Drawing on that face's grid (Alt+click empty space: back to normal)")

    def _hover(self, context, event):
        origin, direction = self._ray(context, event)
        if self.plane is not None:                    # (the picked face's plane, whatever is under the mouse)
            pl = self.plane
            loc = intersect_line_plane(origin, origin + direction, pl["n"] * (pl["d0"] / self.upm), pl["n"])
            if loc is None or (loc - origin).dot(direction) <= 0:
                return None
            return loc, pl["n"], bpy.data.objects.get(pl["obj"]), pl["index"]
        dg = context.evaluated_depsgraph_get()
        target = blocksession.resolve_object(getattr(self, 'default_scope_uid', None))
        kind = 'CUTTER' if target is not None and blockgrid.is_cutter(target) else 'SOLID'
        hit, loc, normal, index, obj, _m = blockgrid.cast(context, dg, origin, direction, kind)
        if not hit:                                   # (nothing under the mouse: the ground at the cursor's height)
            z = context.scene.cursor.location.z
            loc = intersect_line_plane(origin, origin + direction, Vector((0, 0, z)), Vector((0, 0, 1)))
            normal, obj, index = Vector((0, 0, 1)), None, -1
            if loc is None or direction.z >= -1e-4:   # (looking at the horizon or the sky)
                return None
        return loc, normal, obj, index

    def _to_plane(self, context, event):
        origin, direction = self._ray(context, event)
        return intersect_line_plane(origin, origin + direction, self.p0, self.n)

    def _coords(self, p: Vector, snap: bool):
        """A point on the surface as snapped (a, b) along u, v, in game units."""
        g = p * self.upm
        return (_snap(g.dot(self.u) - self.ou, self.grid, snap) + self.ou,
                _snap(g.dot(self.v) - self.ov, self.grid, snap) + self.ov)

    def _foot_from(self, context, event, snap: bool):
        """Ctrl while drawing the footprint: (a, b, the point taken) from what is under the mouse, or None. A corner
        within SNAP_PIXELS of the mouse gives both; else an edge that near gives the way across it (along it, the
        mouse on the grid); else the face gives the way through it. What a face or edge does not fix stays on the
        grid; a face or edge at a slant to the drawing's directions gives the point on it as it is."""
        origin, direction = self._ray(context, event)
        dg = context.evaluated_depsgraph_get()
        hit, loc, normal, index, obj, matrix = blockgrid.cast(context, dg, origin, direction)
        if not hit:
            return None
        point, free_u, free_v = Vector(loc), True, True
        mouse = Vector(self._mouse(event))

        def pixels(q) -> float:
            at = view3d_utils.location_3d_to_region_2d(self.region, self.rv3d, q)
            return (at - mouse).length if at is not None else 1e9

        def across(d: Vector) -> None:
            """What a direction lying in the thing fixes: nothing along it, everything across it."""
            nonlocal free_u, free_v
            cu, cv = abs(d.dot(self.u)), abs(d.dot(self.v))
            if cu > 1e-4 and cv > 1e-4:
                free_u = free_v = False                # (at a slant: the point as it is)
            else:
                free_u, free_v = cu > 1e-4, cv > 1e-4

        pts = []
        if obj is not None and obj.type == "MESH":
            me = obj.evaluated_get(dg).data
            if 0 <= index < len(me.polygons):
                pts = [matrix @ me.vertices[i].co for i in me.polygons[index].vertices]
        corner = min(pts, key=pixels) if pts else None
        if corner is not None and pixels(corner) <= SNAP_PIXELS:
            point, free_u, free_v = corner, False, False
        else:
            edge = None
            for i, a in enumerate(pts):
                e = pts[(i + 1) % len(pts)] - a
                if e.length_squared < 1e-12:
                    continue
                q = a + e * max(0.0, min(1.0, (point - a).dot(e) / e.length_squared))
                d = pixels(q)
                if d <= SNAP_PIXELS and (edge is None or d < edge[0]):
                    edge = (d, q, e.normalized())
            if edge is not None:
                point = edge[1]
                across(edge[2])
            else:                                      # (the face: the two directions lying in it)
                m = Vector(normal)
                cu, cv = abs(m.dot(self.u)), abs(m.dot(self.v))
                if cu > 0.9999:
                    free_u = False
                elif cv > 0.9999:
                    free_v = False
                elif cu > 1e-4 or cv > 1e-4:
                    free_u = free_v = False
        g = point * self.upm
        a, b = round(g.dot(self.u), 4), round(g.dot(self.v), 4)
        if free_u:
            a = _snap(a - self.ou, self.grid, snap) + self.ou
        if free_v:
            b = _snap(b - self.ov, self.grid, snap) + self.ov
        return a, b, point

    def _height_from(self, context, event):
        """Ctrl while setting the height: (height, the point it is taken from) of what is under the mouse, or None.
        The height is the nearest one, to the point under the mouse, among the corners of the face there: near a
        wall's top edge its top, on a floor or a top face that face's level."""
        origin, direction = self._ray(context, event)
        dg = context.evaluated_depsgraph_get()
        hit, loc, _normal, index, obj, matrix = blockgrid.cast(context, dg, origin, direction)
        if not hit:
            return None
        at = (loc * self.upm).dot(self.n) - self.d0
        best = at
        if obj is not None and obj.type == "MESH":
            me = obj.evaluated_get(dg).data
            if 0 <= index < len(me.polygons):
                levels = [((matrix @ me.vertices[i].co) * self.upm).dot(self.n) - self.d0
                          for i in me.polygons[index].vertices]
                best = min(levels, key=lambda x: abs(x - at))
        best = round(best, 3)
        best = max(-MAX_HEIGHT, min(MAX_HEIGHT, best))
        return best, loc + self.n * ((best - at) / self.upm)

    def _face_box(self, obj, index):
        """(a0, a1, b0, b1) of a blockout object's side, the one the face is part of, along u and v (game units),
        or None."""
        if self.plane is not None or not blockgrid.is_blockout(obj) or index < 0:
            return None
        me = obj.data
        if index >= len(me.polygons):
            return None
        # (every corner of the object in the face's plane: a wall cut into pieces is still measured as one wall)
        pts = [(obj.matrix_world @ v.co) * self.upm for v in me.vertices]
        pts = [q for q in pts if abs(q.dot(self.n) - self.d0) < 0.05]
        if len(pts) < 3:
            return None
        aa, bb = [q.dot(self.u) for q in pts], [q.dot(self.v) for q in pts]
        return min(aa), max(aa), min(bb), max(bb)

    def _face_labels(self) -> tuple:
        """([(point, text, colour)], the text by the mouse) for the face under the mouse while the grid is on: the
        strong lines numbered from the face's bottom left corner, and where the mouse is from that corner."""
        if self.stage != "HOVER" or self.face_box is None or self.marker is None or self.settings is None \
                or not self.settings.show_grid:
            return [], ""
        a0, a1, b0, b1 = self.face_box
        major = blockgrid.major_for(float(self.grid))
        base, pale, labels = self.n * self.d0, (0.75, 0.9, 1.0, 1.0), []

        def at(a, b):
            return (self.u * a + self.v * b + base) / self.upm

        k = math.ceil((a0 - self.ou + 1e-6) / major)
        while k * major + self.ou < a1 - 1e-6 and len(labels) < 30:
            labels.append((at(k * major + self.ou, b0 + 5.0), f"{round(k * major + self.ou - a0, 2):g}", pale))
            k += 1
        k, start = math.ceil((b0 - self.ov + 1e-6) / major), len(labels)
        while k * major + self.ov < b1 - 1e-6 and len(labels) - start < 30:
            labels.append((at(a0 + 7.0, k * major + self.ov), f"{round(k * major + self.ov - b0, 2):g}", pale))
            k += 1
        g = self.marker * self.upm
        da, db = round(g.dot(self.u) - a0, 3), round(g.dot(self.v) - b0, 3)
        text = f"{da:g} across, {db:g} up" if abs(self.n.z) < 0.5 else f"{da:g}, {db:g}"
        return labels, text

    def _guides(self) -> list:
        """The named heights [(name, height)], from the Sizes and Player settings."""
        z = self.sz
        return [("Step up", z.step_height), ("Window sill", z.window_sill), ("Crouched player", z.crouch_height),
                ("Jump onto", z.jump_height), ("Player", z.player_height),
                ("Window top", z.window_sill + z.window_height), ("Door", z.door_height)]

    def _guide_for(self, raw: float):
        """The named height the mouse's height is on, or None. Only for shapes added upwards from a level surface
        (these are heights above a floor)."""
        if self.settings is not None and not self.settings.snap_guides:
            return None
        if self.mode != "ADD" or self.n.z < 0.99 or self.shape in bs.NO_HEIGHT:
            return None
        near = [(abs(raw - value), name, value) for name, value in self._guides() if abs(raw - value) <= GUIDE_REACH]
        if not near:
            return None
        _d, name, value = min(near)
        return name, value

    def _bounds(self):
        """(a0, a1, b0, b1) round the shape drawn so far, along u and v (game units), or None."""
        if self.stage == "POLY":
            pts = self._poly_now()
            return (min(q[0] for q in pts), max(q[0] for q in pts), min(q[1] for q in pts), max(q[1] for q in pts))
        d = self._drawn(preview=True)
        if d is None:
            return None
        aa, bb = [], []
        for pts, _faces in (d.pieces() if d.ready() else []):
            for q in pts:
                aa.append(q.dot(self.u))
                bb.append(q.dot(self.v))
        if not aa:                                     # (a line so far, or a line and a width)
            if self.stage not in ("LINE", "WIDTH"):
                return None
            return self.a0, self.a1, min(self.b0, self.b1), max(self.b0, self.b1)
        return min(aa), max(aa), min(bb), max(bb)

    def _overlay(self, rv3d) -> dict:
        """The ruler for one view: {"ruler": point pairs, "guide": point pairs, "labels": [(point, text, colour)]}
        (Blender units). The footprint's two sizes on the edges at the corner nearest the eye; while the height is
        set, a ruler up that corner and, on a named height, a line round the shape at it."""
        out = {"ruler": [], "guide": [], "labels": []}
        if self.stage == "HOVER" or rv3d is None or (self.settings is not None and not self.settings.show_ruler):
            return out
        bd = self._bounds()
        if bd is None:
            return out
        a0, a1, b0, b1 = bd
        base = self.n * self.d0

        def at(a, b, c=0.0):
            return (self.u * a + self.v * b + base + self.n * c) / self.upm

        corners = [(a0, b0, -1, -1), (a1, b0, 1, -1), (a1, b1, 1, 1), (a0, b1, -1, 1)]
        view = rv3d.view_matrix
        ca, cb, sa, sb = max(corners, key=lambda c: (view @ at(c[0], c[1])).z)       # (the nearest: the eye is at +z)
        green, white = (0.3, 1.0, 0.45, 1.0), (0.92, 0.92, 0.92, 1.0)
        if a1 - a0 > 1e-6:
            out["labels"].append((at((a0 + a1) / 2, cb + sb * 10.0), f"{a1 - a0:g}", green))
        if b1 - b0 > 1e-6:
            out["labels"].append((at(ca + sa * 10.0, (b0 + b1) / 2), f"{b1 - b0:g}", green))
        if self.stage != "HEIGHT" or self.shape in bs.NO_HEIGHT or self.h == 0.0:
            return out
        way, top = (1.0 if self.h > 0 else -1.0), abs(self.h)
        step = float(self.grid)
        while step < 8.0:
            step *= 2.0
        while top / step > 160.0:
            step *= 2.0
        major = step * 4.0
        aside = (self.u * sa + self.v * sb).normalized()

        def up(c, r=0.0):
            return (self.u * ca + self.v * cb + base + self.n * (way * c) + aside * r) / self.upm

        out["ruler"] += [up(0.0), up(top)]
        k = 1
        while k * step <= top + 1e-6:
            c = k * step
            big = abs(c / major - round(c / major)) < 1e-6
            out["ruler"] += [up(c), up(c, 10.0 if big else 5.0)]
            if big and top - c >= step * 0.99:
                out["labels"].append((up(c, 16.0), f"{c:g}", white))
            k += 1
        out["labels"].append((up(top, 16.0), f"{top:g}", green))
        if self.guide is not None:
            g = 8.0
            ring = [at(a0 - g, b0 - g, self.h), at(a1 + g, b0 - g, self.h), at(a1 + g, b1 + g, self.h),
                    at(a0 - g, b1 + g, self.h)]
            for i in range(4):
                out["guide"] += [ring[i], ring[(i + 1) % 4]]
        return out

    def _grid_lines(self) -> list:
        """The picked grid round the mouse (Blender units, point pairs): shown while a face's grid is on."""
        if self.plane is None or self.marker is None or self.stage != "HOVER":
            return []
        step = float(self.grid)
        while step < 16:
            step *= 2
        g = self.marker * self.upm
        a = round((g.dot(self.u) - self.ou) / step) * step + self.ou
        b = round((g.dot(self.v) - self.ov) / step) * step + self.ov
        base, r, out = self.n * self.d0, 8 * step, []
        for k in range(-8, 9):
            out += [(self.u * (a + k * step) + self.v * (b - r) + base) / self.upm,
                    (self.u * (a + k * step) + self.v * (b + r) + base) / self.upm,
                    (self.u * (a - r) + self.v * (b + k * step) + base) / self.upm,
                    (self.u * (a + r) + self.v * (b + k * step) + base) / self.upm]
        return [tuple(q) for q in out]

    def _upright(self) -> bool:
        """An arch drawn on a wall: it stands in the wall. Its line is its top edge, the second step is how far
        down it comes, the third how deep it goes through the wall."""
        return self.shape == "ARCH" and abs(self.n.z) < 0.5

    def _needs_width(self) -> bool:
        """Whether the shape's width is drawn (walls take theirs from Wall Thickness)."""
        return self.shape not in bs.WALLS or self._upright()

    def _along(self, qa: float, qb: float) -> None:
        """The second point of the line, at (qa, qb) on the surface's grid: from here on u runs along the line from
        its first point, v across it, and the shape is measured from the line's first point."""
        bu, bv, bou, bov = self.base
        da, db = qa - self.pa, qb - self.pb
        length = math.hypot(da, db)
        if length < 1e-6:
            self.u, self.v, self.ou, self.ov = bu.copy(), bv.copy(), bou, bov
            self.a0 = self.a1 = self.pa
            self.b0 = self.b1 = self.pb
            return
        if abs(db) <= 1e-6 * length:                   # (along the grid: exactly its direction)
            u = bu * (1.0 if da > 0 else -1.0)
        elif abs(da) <= 1e-6 * length:
            u = bv * (1.0 if db > 0 else -1.0)
        else:
            u = ((bu * da + bv * db) / length).normalized()
        v = self.n.cross(u)
        first = bu * self.pa + bv * self.pb + self.n * self.d0
        self.u, self.v = u, v
        self.ou, self.ov = first.dot(u), first.dot(v)
        self.a0, self.a1 = self.ou, self.ou + length
        self.b0 = self.b1 = self.ov
        self.angle = math.degrees(math.atan2(db, da))

    def _first_height(self, context) -> None:
        """The height stage starts: a grid cell up (down when carving). An arch on a wall starts as deep as the
        wall is thick, and that depth is a named height (Through the wall)."""
        self.stage = "HEIGHT"
        self.h = float(self.grid) if self.mode == "ADD" else -float(self.grid)
        self.through = None
        if self._upright() and self.mode != "CARVE":   # (an arch in a wall. A cutter's depth is the user's to set)
            deep = -self.sz.wall_thickness
            obj = self.hit_obj
            try:
                if obj is not None and obj.type == "MESH":
                    lo = min(((obj.matrix_world @ q.co) * self.upm).dot(self.n) for q in obj.data.vertices) - self.d0
                    if lo < -0.5:
                        deep = max(-MAX_HEIGHT, round(lo, 3))
                    self.through = deep
            except (ReferenceError, ValueError):
                pass
            self.h = deep
        self.hold_px = self.mouse_px

    def _drawn(self, preview: bool = False):
        """The shape as drawn so far. preview: before its height is set, a grid cell tall (to show its footprint)."""
        if self.preset is not None and self.stage == "HOVER":
            return self.preset
        if self.a0 is None:
            return None
        h = self.h
        if preview and self.stage in ("LINE", "WIDTH") and self.shape not in bs.NO_HEIGHT:
            h = float(self.grid) if self.mode == "ADD" and not self._upright() else -float(self.grid)
        if self._upright():
            # (the arch's own up is from where the mouse came down to, back to the line; its thickness the depth)
            drop = self.b1 - self.b0
            way = -1.0 if drop < 0 else 1.0
            return Drawn("ARCHHOLE" if self.mode == "CARVE" else "ARCH", self.v * -way, self.u, self.n, -way * self.b1, self.a0, self.d0, self.a1,
                         self.d0 + h, abs(drop), self.upm, self.sz, lined=True, own_width=True)
        return Drawn(self.shape, self.n, self.u, self.v, self.d0, self.a0, self.b0, self.a1, self.b1, h,
                     self.upm, self.sz, self.flip, lined=True, poly=self.poly if self.shape == "POLYGON" else None)

    # ------------------------------------------------------------ a polygon: a click per corner
    def _poly_now(self) -> list:
        """The corners clicked so far and the one under the mouse (when it is a new one)."""
        pts = list(self.poly or [])
        if self.cand is not None and not self.closing:
            pts.append(self.cand)
        return pts

    def _poly_move(self, context, event, snap: bool) -> None:
        """The next corner follows the mouse. Near the first corner it is the first corner (a click there closes
        the outline). self.bad: the line to the corner would cross the outline, so a click does nothing."""
        p = self._to_plane(context, event)
        got = self._foot_from(context, event, snap) if event.ctrl else None
        self.level_from = None
        if got is not None:                            # (Ctrl: the corner goes to what the mouse is on)
            self.cand, self.level_from = (got[0], got[1]), got[2]
        elif p is not None:
            self.cand = self._coords(p, snap)
        if self.cand is None:
            return
        first = self.poly[0]
        at = view3d_utils.location_3d_to_region_2d(
            self.region, self.rv3d, (self.u * first[0] + self.v * first[1] + self.n * self.d0) / self.upm)
        near = at is not None and len(self.poly) >= 3 and (at - Vector(self._mouse(event))).length <= SNAP_PIXELS
        same = max(abs(self.cand[0] - first[0]), abs(self.cand[1] - first[1])) <= 1e-4
        self.closing = (near or same) and len(self.poly) >= 2
        if self.closing:
            self.cand = first
            self.bad = not bs.can_close(self.poly)
        else:
            last = self.poly[-1]                       # (still on the corner just clicked: nothing to add yet)
            still = max(abs(self.cand[0] - last[0]), abs(self.cand[1] - last[1])) <= 1e-4
            self.bad = not still and not bs.simple_ok(self.poly + [self.cand])

    def _poly_click(self, context) -> None:
        if self.bad or self.cand is None:
            return                                     # (crossing, or nothing to close yet: the click does nothing)
        if self.closing:
            self._poly_close(context)
        elif max(abs(self.cand[0] - self.poly[-1][0]), abs(self.cand[1] - self.poly[-1][1])) > 1e-4:
            self.poly.append(self.cand)

    def _poly_close(self, context) -> bool:
        """The outline is done (the first corner clicked, or Enter): on to its height."""
        if not bs.can_close(self.poly):
            return False
        self.poly = bs.tidy(self.poly)
        self.a0, self.a1 = min(q[0] for q in self.poly), max(q[0] for q in self.poly)
        self.b0, self.b1 = min(q[1] for q in self.poly), max(q[1] for q in self.poly)
        self.cand, self.closing, self.bad = None, False, False
        self._first_height(context)
        return True

    def _poly_edges(self) -> list:
        """The outline so far, flat on the surface (Blender units, point pairs): the corners clicked, the line to
        the mouse, and the line that would close it."""
        base = self.n * self.d0
        pts = [tuple((self.u * a + self.v * b + base) / self.upm) for a, b in self._poly_now()]
        out = [q for i in range(len(pts) - 1) for q in (pts[i], pts[i + 1])]
        if len(pts) >= 3:
            out += [pts[-1], pts[0]]
        return out

    def _line(self) -> list:
        """The line drawn so far, and its width (Blender units, point pairs)."""
        base = self.n * self.d0
        pts = [(self.u * a + self.v * b + base) / self.upm
               for a, b in ((self.a0, self.b0), (self.a1, self.b0), (self.a1, self.b1), (self.a0, self.b1))]
        if abs(self.b1 - self.b0) < 1e-6:
            return [tuple(pts[0]), tuple(pts[1])]
        return [tuple(q) for i in range(4) for q in (pts[i], pts[(i + 1) % 4])]

    def _edges(self):
        """The lines of the shape drawn so far (Blender units), as point pairs."""
        if self.stage == "POLY":
            return self._poly_edges()
        d = self._drawn(preview=True)
        if d is None:
            return []
        if self.stage in ("LINE", "WIDTH") and not self._upright():
            # (flat on the surface until its height is drawn: the line, then the footprint's outline)
            bd = self._bounds()
            if bd is None or (bd[3] - bd[2]) < 1e-6:
                return self._line()
            base = self.n * self.d0
            pts = [(self.u * a + self.v * b + base) / self.upm
                   for a, b in ((bd[0], bd[2]), (bd[1], bd[2]), (bd[1], bd[3]), (bd[0], bd[3]))]
            return [tuple(q) for i in range(4) for q in (pts[i], pts[(i + 1) % 4])]
        pieces = d.pieces() if d.ready() else []
        if not pieces:
            return self._line() if self.stage in ("LINE", "WIDTH") else []
        out, seen = [], set()
        for pts, faces in pieces:
            for f in faces:
                for i in range(len(f)):
                    a, b = pts[f[i]], pts[f[(i + 1) % len(f)]]
                    key = tuple(sorted((tuple(round(c, 3) for c in a), tuple(round(c, 3) for c in b))))
                    if key not in seen:
                        seen.add(key)
                        out += [tuple(a / self.upm), tuple(b / self.upm)]
        return out

    # ------------------------------------------------------------ modal
    def invoke(self, context, event):
        running = _draw["op"]
        if running is not None:                        # (already on: its shape and mode change, no second tool)
            try:
                running.shape, running.mode = self.shape, self.mode
                running.tool = "DRAW"
                running.sticky = self.mode
                if running.shape not in running._shapes():
                    running.shape = "BLOCK"
                running._start_over()
                running._status(context)
                return {"CANCELLED"}
            except ReferenceError:                     # (it died without leaving, e.g. a file was opened)
                _draw["op"] = None
        self.region = next((r for r in context.area.regions if r.type == "WINDOW"), context.region)
        self.rv3d = self.region.data if getattr(self.region, "data", None) is not None else context.space_data.region_3d
        self.upm = context.scene.hammerless.units_per_meter
        self.settings = getattr(context.scene, "hl_blockout", None)
        self.sz = sizes(context.scene)
        if not self.grid:
            self.grid = self.settings.grid if self.settings is not None else 8
        elif self.settings is not None:            # (asked for by the caller: the panel's follows)
            self.settings.grid = self.grid
        self.keep = self.settings.keep_drawing if self.settings is not None else False
        self.flip = self.turn = False
        self.made = 0
        self.tool = "DRAW"                         # (or one of blockedit's editing tools)
        self.cut_all = False
        self.constraint_axis = None
        self.constraint_plane = False
        self.straight_line = False
        self.area = context.area
        self.menu_action=None
        self.menu_event=None
        self.workspace_complete = False
        self.tool = self.workspace_edit or self.tool
        self.scope_uid = blocksession.identity(bpy.data.objects.get(self.workspace_scope)) if self.workspace_scope else None
        self.scope_required = bool(self.workspace_scope)
        workspace = blockworkspace.active
        self.edit_scope_uids = (tuple(blocksession.identity(obj) for obj in workspace.owners())
            if self.scope_required and workspace is not None else (self.scope_uid,) if self.scope_required else ())
        self.default_scope_uid = self.scope_uid
        self.sub = self.workspace_sub if self.workspace_edit else "SIDE" # (what Move moves: a SIDE, an EDGE, a CORNER)
        self.sticky = self.mode                    # (ADD, or CARVE: cutter mode. A tap of Ctrl switches)
        self.tap = None                            # (Ctrl went down: when, and where the mouse was)
        if self.shape not in self._shapes():
            self.shape = "BLOCK"
        blockcut.sync(context)
        self.plane = None
        self.ou = self.ov = 0.0
        self.mouse_px = (0, 0)
        _draw["error"] = None
        self._start_over()
        self.n, self.u, self.v = Vector((0, 0, 1)), Vector((1, 0, 0)), Vector((0, 1, 0))
        self.p0, self.d0 = Vector((0, 0, 0)), 0.0
        _draw["op"] = self
        if _draw["handler"] is None:
            _draw["handler"] = bpy.types.SpaceView3D.draw_handler_add(_draw_overlay, (), "WINDOW", "POST_VIEW")
        if _draw["text"] is None:
            _draw["text"] = bpy.types.SpaceView3D.draw_handler_add(_draw_text, (), "WINDOW", "POST_PIXEL")
        blockgrid.watch(True)
        blocksession.start(self, context)
        context.window_manager.modal_handler_add(self)
        self._status(context)
        return {"RUNNING_MODAL"}

    def _start_over(self):
        self.preview_sources=[]
        self.selection_delta=None
        if hasattr(self, 'default_scope_uid'):
            self.scope_uid = self.default_scope_uid
        self.draw_target_locked = False
        target = blocksession.resolve_object(getattr(self, 'scope_uid', None))
        self.scope_snapshot = blocksession.snapshot(target, bpy.context) if target is not None else None
        if target is not None:
            self.workspace_scope = target.name
        self.workspace_group=[]
        self.group_plans=None
        self.constraint_axis = None
        self.constraint_plane = False
        self.constraint_value = ''
        self.stage = "HOVER"
        self.mode = self.sticky
        self.a0 = self.b0 = self.a1 = self.b1 = None
        self.h = 0.0
        self.hit_obj, self.hit_index = None, -1
        self.marker = None
        self.level_from = None
        self.guide = None
        self.face_box = None
        self.base = None                               # (the surface's grid, while the line is drawn on it)
        self.pa = self.pb = self.qa = self.qb = 0.0
        self.angle = 0.0
        self.through = None
        self.hold_px = (0, 0)
        self.poly = None                               # (a Polygon's corners so far, (a, b) on the surface's grid)
        self.cand = None                               # (the corner under the mouse)
        self.closing = self.bad = False
        self.preset = None                             # (cutter mode's doorway or window as it would be here)
        self._edit_reset()
        if (self.workspace_draw or self.workspace_edit) and blockworkspace.active is not None:
            workspace = blockworkspace.active
            previous_subtract = workspace.subtract
            if not workspace.owner() or not blockgrid.is_cutter(workspace.owner()):
                workspace.subtract = self.sticky == 'CARVE'
            workspace.visibility(bpy.context)
            if workspace.subtract != previous_subtract:
                # Visibility and the cached Edit geometry must change together.
                # The drawing child stays alive across Add/Subtract switches.
                workspace.clear_selection()
                workspace.hover_lines=[];workspace.hover_fill=[]
                workspace.rebuild_dim(bpy.context)
                workspace.selection_visuals(bpy.context)
        else:
            blockgrid.show_cutters(bpy.context, self.sticky == "CARVE")

    def _status(self, context):
        if self.workspace_draw or self.workspace_edit:
            scope = 'EDIT ' + self.workspace_scope if self.workspace_scope else 'SHAPE'
            description = self._edit_status() if self.workspace_edit else f'DRAW {self.shape} · {self.stage} · 1–7 shape · Ctrl Add/Subtract'
            context.area.header_text_set(None)
            context.workspace.status_text_set(f'{scope} | {description} | Esc cancel / return to selection')
            context.area.tag_redraw()
            return
        if context.area is None:
            return
        if self.tool != "DRAW":
            context.area.header_text_set(
                ("CUTTERS: " if self.sticky == "CARVE" else "") + f"{self._edit_status()}   |   grid {self.grid} [ ]   M: move   C: cut   H: hollow   B: bevel   "
                "D: duplicate   E: extrude   Shift: off the grid   O: grid on blockouts   Ctrl+Z: undo   "
                "Esc, right mouse or the same key: back to drawing")
            context.area.tag_redraw()
            return
        what = bs.NAMES[self.shape] + (" cutter" if self.mode == "CARVE" else "")
        d = self._drawn()
        taken = ("   (taken from under the mouse)" if self.level_from is not None
                 else "   Ctrl: snap to what the mouse is on")
        if self.stage == "HOVER" or d is None:
            text = f"{what}: click where it starts, on " + ("the picked face's grid (Alt+click empty space: back to normal)"
                                                             if self.plane is not None else "a surface")
            if self.shape == "ARCH" and self.marker is not None and self._upright():
                text = f"{what} in a wall: click one end of its top edge"
            if self.mode == "CARVE" and self.shape in ("DOORWAY", "WINDOW"):
                text = (f"{what} {self.preset.size_text()}: click to put it there" if self.preset is not None
                        else f"{what}: point at a wall, one click puts the hole through it (its size: the Sizes panel)")
        elif self.stage == "POLY":
            last = self.poly[-1]
            side = math.hypot(self.cand[0] - last[0], self.cand[1] - last[1]) if self.cand is not None else 0.0
            if self.bad and self.closing:
                text = f"{what}: it cannot be closed from here (no area yet, or the closing line would cross it)"
            elif self.bad:
                text = f"{what}: a line to there would cross the outline, so it can't go there"
            elif self.closing:
                text = f"{what}, {len(self.poly)} corners: click to close it, then set the height"
            else:
                text = (f"{what}, {len(self.poly)} corner{'s' if len(self.poly) != 1 else ''}, this side {side:g}: "
                        "click the next corner; the first corner or Enter closes it; Backspace: a corner back") + taken
        elif self.stage == "LINE":
            length = self.a1 - self.a0
            off = abs(self.angle / 90.0 - round(self.angle / 90.0)) > 1e-6
            then = ("how far down it comes" if self._upright() else "its width" if self._needs_width()
                    else "its height")
            text = (f"{what} {length:g} long" + (f", turned {round(abs(self.angle) % 90.0, 1):g} degrees" if off else "")
                    + f": click its other end, then set {then}" + taken
                    + "   A: straight " + ('ON' if self.straight_line else 'OFF'))
        elif self.stage == "WIDTH":
            wide = abs(self.b1 - self.b0)
            if self._upright():
                text = f"{what} {self.a1 - self.a0:g} wide, {wide:g} tall: click, then set how deep it goes" + taken
            else:
                text = f"{what} {self.a1 - self.a0:g} x {wide:g}: click" + (
                    "" if self.shape in bs.NO_HEIGHT else ", then set the height") + taken
        elif self._upright():
            text = f"{what} {d.size_text()}: click to place" + (
                " (through the wall)" if self.guide is not None else "") + "   Ctrl: the depth of what the mouse is on"
        else:
            reach = {"step": "the player walks up it", "jump": "the player jumps onto it",
                     "wall": "too tall to get onto"}[bs.reach(self.h, self.sz)]
            text = f"{what} {d.size_text()}" + (f" ({reach})" if self.mode == "ADD" and self.shape in (
                "BLOCK", "CYLINDER", "FLOOR", "POLYGON") else "") + (
                ": click to place (height taken from under the mouse)" if self.level_from is not None
                else ": click to place   Ctrl: the height of what the mouse is on")
        context.area.header_text_set(
            f"{text}   |   grid {self.grid} [ ]   1-9 / Tab: shape   F: flip   M C H B D E: move, cut, hollow, bevel, duplicate, extrude   "
            "O: grid on blockouts   tap Ctrl: cutters on / off   hold Ctrl: snap to brushes   Shift: off the grid   Alt+click: grid from a face   Ctrl+Z: undo   right mouse: drop   Esc: done")
        context.area.tag_redraw()

    def _end(self, context):
        from . import blocktrace
        blocktrace.record('tool.end', tool=getattr(self,'tool',None), stage=getattr(self,'stage',None))
        valid_context = blocksession.context_valid(self, context)
        blocksession.stop(self)
        if _draw['op'] is not self:
            return
        _draw["op"] = None
        if context.workspace is not None and (self.workspace_draw or self.workspace_edit): context.workspace.status_text_set(None)
        if valid_context:
            if (self.workspace_draw or self.workspace_edit) and blockworkspace.active is not None:
                blockworkspace.active.visibility(context)
            else:
                blockgrid.show_cutters(context, False)
        for key in ("handler", "text"):
            if _draw[key] is not None:
                bpy.types.SpaceView3D.draw_handler_remove(_draw[key], "WINDOW")
                _draw[key] = None
        blockgrid.watch(blockworkspace.active is not None)
        if context.area is not None:
            context.area.header_text_set(None)
            context.area.tag_redraw()

    def cancel(self, context):
        self._end(context)
        blocksession.retired(self)

    def modal(self, context, event):
        if not blocksession.is_current(self):
            blocksession.retired(self)
            return {'CANCELLED'}
        try:
            result = self._modal(context, event)
            if self.workspace_complete:
                self._end(context)
                blocksession.retired(self)
                return {'CANCELLED'}  # The edit already pushed its undo step.
            if result & {'CANCELLED', 'FINISHED'}:
                blocksession.retired(self)
            return result
        except Exception as ex:                        # (never left half on: the overlay and header go)
            self._end(context)
            blocksession.retired(self)
            from .ops import error_text
            self.report({"ERROR"}, error_text("Draw Shape", ex))
            return {"CANCELLED"}

    def _modal(self, context, event):
        if not blocksession.context_valid(self, context):
            self._end(context)
            return {'CANCELLED'}
        if blocksession.is_save_event(event):
            self.tap=None
            return {'PASS_THROUGH'}
        if getattr(self, 'stage', '') == 'EDIT' and event.type == 'TIMER' and not blocksession.preview_valid(self, context):
            self.report({'WARNING'}, 'The edited geometry changed or is hidden; select it again')
            self._end(context)
            return {'CANCELLED'}
        if self.workspace_draw or self.workspace_edit:
            # Child modal handlers run before the parent. Scope all input here,
            # not just right-click, so sidebar/editor interactions stay native.
            if context.mode != 'OBJECT' or context.area is None or getattr(self.area,'type','VIEW_3D')!='VIEW_3D':
                self._end(context);return {'CANCELLED'}
            if event.type=='WINDOW_DEACTIVATE':
                self.tap=None;return {'PASS_THROUGH'}
            if context.area==self.area and self.stage=='HOVER' and event.type!='TIMER':
                self._pick_view(context,event)
            inside=(context.area==self.area and context.region is not None
                    and context.region.type=='WINDOW'
                    and (event.type=='TIMER' or self._over_view(context,event)))
            if not inside:
                self.tap=None
                # Releasing a direct drag outside the viewport cancels it; do
                # not leave a drag latched or confirm using sidebar coordinates.
                if self.workspace_drag and self.stage=='EDIT' and event.type=='LEFTMOUSE' and event.value=='RELEASE':
                    self._end(context);return {'CANCELLED'}
                return {'PASS_THROUGH'}
            if getattr(blockworkspace.active,'history_dirty',False):
                # External undo invalidates preview/source references. Return to
                # selection; the parent refreshes against the restored scene.
                self._end(context);return {'CANCELLED'}
        action=getattr(self,'menu_action',None)
        if action:
            self.menu_action=None
            if action not in {value for _title,value in tool_menu_actions(self)}:return {'RUNNING_MODAL'}
            if action=='EXIT':
                self._end(context);return {'CANCELLED'}
            if action.startswith('CUT_SCOPE:'):
                self.cut_all=action.endswith('OBJECT')
                if self.stage=='EDIT':
                    from types import SimpleNamespace
                    point=SimpleNamespace(mouse_x=self.mouse_px[0],mouse_y=self.mouse_px[1],ctrl=False,shift=False)
                    self._edit_adjust(context,point,True)
                self._status(context)
                return {'RUNNING_MODAL'}
            if action=='RESET':self._start_over()
            elif action.startswith('SHAPE:'):
                self._start_over();self._shape_to(action.split(':',1)[1])
            elif action=='TOGGLE':
                self._toggle_subtract(context)
                if self.shape not in self._shapes():self.shape='BLOCK'
                self._start_over()
            elif action=='CONFIRM':
                if self.plan is not None:self._edit_apply(context)
            elif action.startswith(('KEY:','PLANE:')):
                from types import SimpleNamespace
                values=dict(self.menu_event or {})
                values.update(type=action.split(':',1)[1],value='PRESS',ctrl=False,shift=action.startswith('PLANE:'),alt=False,oskey=False,is_repeat=False)
                return self._modal(context,SimpleNamespace(**values))
            self._status(context)
            return {'RUNNING_MODAL'}
        if (self.workspace_draw or self.workspace_edit) and event.type=='RIGHTMOUSE':
            if event.value=='PRESS':self.tap=None
            if context.area!=self.area or context.region is None or context.region.type!='WINDOW' or not self._over_view(context,event):return {'PASS_THROUGH'}
            if event.value=='PRESS':
                self._end(context)
                return {'CANCELLED'}
            return {'RUNNING_MODAL'}
        # Popup timer events must not reposition a preview using menu coordinates.
        if (self.workspace_draw or self.workspace_edit) and event.type=='TIMER':return {'RUNNING_MODAL'}
        if (self.tool=='DRAW' and self.stage=='LINE' and event.type=='A' and event.value=='PRESS'
                and not (event.ctrl or event.alt or event.oskey or event.shift)):
            self.straight_line=not self.straight_line
            self.constraint_axis=None
        # Any chord cancels a pending Ctrl tap, even when handled by an early return.
        if event.value == 'PRESS' and event.type not in ('LEFT_CTRL','RIGHT_CTRL'):
            self.tap = None
        if self.workspace_edit and self.tool=='CUT' and event.type in ('ONE','TWO') and event.value=='PRESS' and not (event.ctrl or event.alt or event.oskey):
            self.cut_all=event.type=='TWO'
            if self.stage=='EDIT':self._edit_adjust(context,event,not event.shift)
            self._status(context)
            return {'RUNNING_MODAL'}
        if self.workspace_edit and self.tool=='MOVE' and self.sub=='SIDE' and event.type=='L' and event.value=='PRESS' and not (event.ctrl or event.alt or event.oskey):
            self.coplanar=not self.coplanar
            if self.stage=='EDIT': self._edit_adjust(context,event,not event.shift)
            self._status(context)
            return {'RUNNING_MODAL'}
        if (self.workspace_edit or self.workspace_draw) and event.value == 'PRESS' and event.type in ('X','Y','Z') and not event.ctrl and not event.alt and not event.oskey:
            eligible = self.tool in ('MOVE','DUP','EXTRUDE','CUT') or (self.tool=='DRAW' and self.stage=='LINE')
            if eligible:
                plane=bool(getattr(event,'shift',False))
                same=self.constraint_axis==event.type and getattr(self,'constraint_plane',False)==plane
                if not same and not constraint_allowed(self,event.type,plane):
                    self.report({'INFO'}, 'That constraint cannot produce a valid change for this tool or face')
                    return {'RUNNING_MODAL'}
                self.constraint_axis = None if same else event.type
                self.constraint_plane = plane if self.constraint_axis else False
                if self.tool=='DRAW' and self.constraint_axis:
                    self.straight_line=False
                self.good = None
                self.constraint_value = ''
            else:
                self.report({'INFO'}, 'This tool uses a face-normal distance or thickness, not free-axis movement')
            self._status(context)
            return {'RUNNING_MODAL'}
        if (self.workspace_draw or self.workspace_edit) and context.mode != 'OBJECT':
            self._end(context)
            return {'CANCELLED'}
        snap = not event.shift                     # (Shift: off the grid)
        self.mouse_px = (event.mouse_x, event.mouse_y)
        if context.area is None:                       # (its view was closed)
            self._end(context)
            return {"CANCELLED"}
        if self.workspace_edit and self.stage=='EDIT' and event.value=='PRESS' and not event.ctrl and not event.alt:
            from .blocktransform import DIGITS
            token=DIGITS.get(event.type) or {'PERIOD':'.','MINUS':'-'}.get(event.type)
            if self.tool!='CUT' and (self.constraint_axis or self.tool=='INSET') and (token is not None or event.type=='BACK_SPACE'):
                self.constraint_value=self.constraint_value[:-1] if event.type=='BACK_SPACE' else self.constraint_value+token
                self._edit_adjust(context,event,not event.shift);self._status(context)
                return {'RUNNING_MODAL'}
            if event.type in ('RET','NUMPAD_ENTER'):
                self._edit_adjust(context,event,not event.shift)
                if self.plan is not None:self._edit_apply(context)
                else:self.report({'INFO'},'No valid change to confirm')
                return {'RUNNING_MODAL'}
            if event.type in NUMBER_KEYS: return {'RUNNING_MODAL'}
        if self.workspace_drag and self.stage == 'EDIT' and event.type == 'LEFTMOUSE' and event.value == 'RELEASE':
            self._edit_adjust(context, event, not event.shift)
            if self.plan is not None: self._edit_apply(context)
            else: self.workspace_complete = True
            return {'RUNNING_MODAL'}
        if self.workspace_edit and event.value == 'PRESS' and event.type in ('ESC', 'RIGHTMOUSE'):
            self._end(context)
            return {'CANCELLED'}
        if self.workspace_edit and event.value == 'PRESS' and event.type in blockedit.TOOLS:
            return {'RUNNING_MODAL'}
        if (self.workspace_draw or self.workspace_edit) and event.type == 'RIGHTMOUSE' and (event.ctrl or event.shift or event.alt):
            return {'RUNNING_MODAL'}
        if self.workspace_draw and event.value == "PRESS":
            if event.type == "ESC" and self.stage != "HOVER":
                self._start_over()
                self._status(context)
                return {"RUNNING_MODAL"}
            if event.type in blockedit.TOOLS or event.type == "TAB":
                return {"RUNNING_MODAL"}
        if event.type == "ESC" and event.value == "PRESS":
            if self.tool != "DRAW":                    # (out of a changing tool: back to drawing the same shape)
                self.tool = "DRAW"
                self._start_over()
                self._status(context)
                return {"RUNNING_MODAL"}
            self._end(context)
            return {"CANCELLED"}                       # (each shape has its undo step already: none added here)
        if event.type in ("WHEELUPMOUSE", "WHEELDOWNMOUSE", "WHEELINMOUSE", "WHEELOUTMOUSE") and self.tool != "DRAW" \
                and self._edit_wheel(event.type in ("WHEELUPMOUSE", "WHEELINMOUSE")):
            self._edit(context, event, False, snap)    # (Duplicate: the wheel is how many copies in between)
            self._status(context)
            return {"RUNNING_MODAL"}
        if event.type == "Z" and (event.ctrl or event.oskey) and not event.alt:
            if event.value == "PRESS":
                return self._undo(context, redo=event.shift)
            return {"RUNNING_MODAL"}
        if event.type in ("LEFT_CTRL", "RIGHT_CTRL"):
            # (a tap of Ctrl, nothing clicked or pressed meanwhile: cutter mode on or off. Held, it snaps as ever)
            if event.shift or event.alt or event.oskey:
                self.tap = None
            elif event.value == "PRESS" and not getattr(event, "is_repeat", False):
                self.tap = (time.monotonic(), self.mouse_px)
            elif event.value == "RELEASE" and self.tap is not None:
                when, px = self.tap
                self.tap = None
                if (not self.workspace_edit and time.monotonic() - when < 0.5 and self.stage == "HOVER"
                        and math.hypot(self.mouse_px[0] - px[0], self.mouse_px[1] - px[1]) < 12):
                    self._toggle_subtract(context)
                    if self.shape not in self._shapes():       # (not a shape of this mode)
                        self.shape = "BLOCK"
                    if self.tool == "HOLLOW":
                        self.tool = "DRAW"
                    self._start_over()
                    self._status(context)
                    return {"RUNNING_MODAL"}
        elif event.type not in ("MOUSEMOVE", "INBETWEEN_MOUSEMOVE", "TIMER", "TIMER_REPORT", "NONE",
                                "WINDOW_DEACTIVATE"):
            self.tap = None
        if event.type in NAVIGATION:
            return {"PASS_THROUGH"}                    # (the view: orbit, pan, zoom, numpad views)
        if self.settings is not None and self.settings.grid != self.grid:
            self.grid = self.settings.grid             # (changed in the panel)
        if self.stage == "HOVER":
            self._pick_view(context, event)
        click = event.type == "LEFTMOUSE" and event.value in ("PRESS", "DOUBLE_CLICK")
        if self.stage == "HOVER" and not self._over_view(context, event):
            return {"PASS_THROUGH"}                    # (over a panel: its settings can be changed meanwhile)
        if event.type == "RIGHTMOUSE" and self.stage == "HOVER" and (event.ctrl or event.shift or event.alt):
            # (Ctrl: delete the brush under the mouse; Shift: hide it; Alt: show every hidden brush again)
            if event.value in ("PRESS", "DOUBLE_CLICK"):
                self._brush_click(context, event, "DELETE" if event.ctrl else "HIDE" if event.shift else "SHOW")
                self._status(context)
            return {"RUNNING_MODAL"}
        if event.alt and self.stage == "HOVER" and event.type == "LEFTMOUSE":
            if event.value in ("PRESS", "DOUBLE_CLICK"):       # (the grid: from a face; on empty space, the world's)
                self._pick_plane(context, event)
                self._status(context)
            return {"RUNNING_MODAL"}
        if event.value == "PRESS":
            if event.type == "BACK_SPACE" and self.stage == "POLY" and len(self.poly) > 1:
                self.poly.pop()                        # (a polygon: a corner back)
                self._poly_move(context, event, snap)
            elif event.type in ("RET", "NUMPAD_ENTER") and self.stage == "POLY":
                if self._poly_close(context):          # (Enter: the outline is closed as it is)
                    self._status(context)
                    return {"RUNNING_MODAL"}
            elif event.type in ("RIGHTMOUSE", "BACK_SPACE"):
                if self.stage == "HOVER" and event.type == "RIGHTMOUSE":
                    if self.tool == "DRAW":
                        self._end(context)
                        return {"CANCELLED"}
                    self.tool = "DRAW"                 # (out of a changing tool: back to drawing)
                self._start_over()
            elif event.type in ("RIGHT_BRACKET", "LEFT_BRACKET"):
                up = event.type == "RIGHT_BRACKET"
                at = GRIDS.index(self.grid) if self.grid in GRIDS else GRIDS.index(8) - (1 if up else -1)
                self.grid = GRIDS[max(0, min(len(GRIDS) - 1, at + (1 if up else -1)))]
                if self.settings is not None:
                    self.settings.grid = self.grid
            elif event.type in NUMBER_KEYS and self.tool != "DRAW":
                self._edit_number(NUMBER_KEYS.index(event.type))       # (Move: 1 corner, 2 edge, 3 side)
            elif event.type in NUMBER_KEYS and NUMBER_KEYS.index(event.type) < len(self._shapes()):
                self._shape_to(self._shapes()[NUMBER_KEYS.index(event.type)])
            elif event.type in blockedit.TOOLS and not event.ctrl and not event.alt:
                self._edit_key(event.type)
            elif event.type == "TAB" and self.tool == "DRAW":
                keys = self._shapes()
                at = keys.index(self.shape) if self.shape in keys else 0
                self._shape_to(keys[(at + (-1 if event.shift else 1)) % len(keys)])
            elif event.type == "O" and self.settings is not None and blockworkspace.active is None:
                self.settings.show_grid = not self.settings.show_grid
                blockgrid.touch()
            elif event.type == "F":
                self.flip = not self.flip
        self.sz = sizes(context.scene)                 # (a size changed in the panel shows at once)
        if self.settings is not None and (self.settings.show_grid or blockworkspace.active is not None) and blockgrid.dirty():
            blockgrid.rebuild(context)                 # (the grid follows what was drawn, carved, moved, undone)
        if self.tool != "DRAW":                        # (changing a shape already there: blockedit.py)
            self.mode = self.sticky
            self._edit(context, event, click, snap)
            self._status(context)
            return {"RUNNING_MODAL"}
        if self.stage == "HOVER":
            self.mode = self.sticky                    # (ADD, or CARVE in cutter mode)
            got = self._hover(context, event)
            self.marker = None
            self.face_box = None
            self.preset = None
            if got is not None:
                loc, normal, obj, index = got
                if self.plane is not None:
                    pl = self.plane
                    self.n, self.u, self.v, self.ou, self.ov = pl["n"], pl["u"], pl["v"], pl["ou"], pl["ov"]
                else:
                    self.n, self.u, self.v = frame_for(normal)
                    self.ou = self.ov = 0.0
                    own = blockgrid.frame_of(obj, index)
                    if own is not None:                # (a turned blockout: its side's own grid, the one shown)
                        self.n, self.u, self.v = Vector(own[0]), Vector(own[1]), Vector(own[2])
                        self.ou, self.ov = own[3] * self.upm, own[4] * self.upm
                self.p0 = loc
                self.d0 = self.plane["d0"] if self.plane is not None else (loc * self.upm).dot(self.n)
                a, b = self._coords(loc, snap)
                got = self._foot_from(context, event, snap) if event.ctrl else None
                if got is not None:                    # (Ctrl: the first corner from what the mouse is on, too)
                    a, b = got[0], got[1]
                self.marker = (self.u * a + self.v * b + self.n * self.d0) / self.upm
                self.face_box = self._face_box(obj, index)
                if self.mode == "CARVE" and self.shape in ("DOORWAY", "WINDOW"):
                    # (a ready-sized hole: it shows on the wall under the mouse, one click puts it there)
                    self.preset = self._opening(obj, loc, normal, snap)
                    self.marker = None
                    if click and self.preset is not None:
                        self._lock_draw_target(context, event)
                        self.hit_obj, self.hit_index = obj, index
                        return self._place(context)
                elif click:
                    self._lock_draw_target(context, event)
                    self.hit_obj, self.hit_index = obj, index
                    self.base = (self.u.copy(), self.v.copy(), self.ou, self.ov)
                    self.pa, self.pb = self.qa, self.qb = a, b
                    self.a0, self.b0 = a, b
                    self.a1, self.b1 = a, b
                    self.stage = "LINE"
                    if self.shape == "POLYGON":        # (a click per corner, on this surface's grid)
                        self.stage, self.poly, self.cand = "POLY", [(a, b)], None
        elif self.stage == "POLY":
            self._poly_move(context, event, snap)
            if click:
                self._poly_click(context)
        elif self.stage == "LINE":
            # (the line's other end: any point of the surface's grid, so the line is at any angle)
            self.u, self.v, self.ou, self.ov = self.base[0].copy(), self.base[1].copy(), self.base[2], self.base[3]
            p = self._to_plane(context, event)
            got = self._foot_from(context, event, snap) if event.ctrl else None
            self.level_from = None
            if got is not None:                        # (Ctrl: the end goes to what the mouse is on)
                self.qa, self.qb, self.level_from = got
            elif p is not None:
                self.qa, self.qb = self._coords(p, snap)
            if self.constraint_axis:
                from .blocktransform import AXES
                axis=AXES[self.constraint_axis]
                if abs(axis.dot(self.n))>1e-4:
                    self.report({'INFO'}, 'Choose an axis in the drawing plane')
                    return {'RUNNING_MODAL'}
                start=self.u*self.pa+self.v*self.pb+self.n*self.d0
                end=self.u*self.qa+self.v*self.qb+self.n*self.d0
                end=start+axis*(end-start).dot(axis)
                self.qa,self.qb=end.dot(self.u),end.dot(self.v)
            elif self.straight_line:
                # Use the original face grid (base), not the direction rotated
                # by _along for the preview. Preserve Ctrl's exact distance.
                if abs(self.qa-self.pa)>=abs(self.qb-self.pb):self.qb=self.pb
                else:self.qa=self.pa
            self._along(self.qa, self.qb)
            if click and self.a1 - self.a0 > 1e-6:     # (the second click: the line is set)
                if self._needs_width():
                    self.stage = "WIDTH"
                    self.constraint_axis = None
                else:
                    self._first_height(context)
        elif self.stage == "WIDTH":
            p = self._to_plane(context, event)
            got = self._foot_from(context, event, snap) if event.ctrl else None
            self.level_from = None
            if got is not None:                        # (Ctrl: as wide as to what the mouse is on)
                self.b1, self.level_from = got[1], got[2]
            elif p is not None:
                self.b1 = self._coords(p, snap)[1]
            if click:                                  # (the third click: the footprint is set)
                d = self._drawn(preview=True)
                if not self._needs_width():            # (changed to a wall meanwhile: it has its thickness)
                    self._first_height(context)
                elif not (d.ready() and d.pieces()):
                    pass                               # (no width yet: still drawing it)
                elif self.shape in bs.NO_HEIGHT:
                    return self._place(context)
                else:
                    self._first_height(context)
        elif self.stage == "HEIGHT":
            origin, direction = self._ray(context, event)
            centre = self.u * ((self.a0 + self.a1) / 2) + self.v * ((self.b0 + self.b1) / 2) + self.n * self.d0
            centre /= self.upm
            # (the point on the line up through the footprint's centre nearest the mouse ray)
            w = origin - centre
            b = direction.dot(self.n)
            dd = direction.dot(w)
            e = self.n.dot(w)
            den = 1.0 - b * b
            got = self._height_from(context, event) if event.ctrl else None
            self.level_from = None
            self.guide = None
            still = (self._upright() or self.through is not None) and math.hypot(self.mouse_px[0] - self.hold_px[0],
                                                   self.mouse_px[1] - self.hold_px[1]) < SNAP_PIXELS
            if got is not None:                        # (Ctrl: as high as what the mouse is on)
                self.h, self.level_from = got
            elif still:                                # (an arch in a wall: as deep as the wall until the mouse moves)
                self.guide = ("Through the wall", self.through) if self.through is not None else None
            elif abs(den) > 0.003:                     # (looking nearly straight along it, the mouse says nothing)
                t = (e - b * dd) / den
                self.guide = self._guide_for(t * self.upm) if snap else None
                if snap and self.through is not None \
                        and abs(t * self.upm - self.through) <= max(GUIDE_REACH, float(self.grid)):
                    self.guide = ("Through the wall", self.through)
                if self.guide is not None:             # (a height the game cares about: exactly it)
                    self.h = self.guide[1]
                else:
                    self.h = max(-MAX_HEIGHT, min(MAX_HEIGHT, _snap(t * self.upm, self.grid, snap)))
            if click and self.h != 0.0:
                return self._place(context)
        self._status(context)
        return {"RUNNING_MODAL"}

    def _toggle_subtract(self, context):
        workspace=blockworkspace.active
        if self.workspace_draw and workspace is not None:
            workspace.toggle_subtract(context)
            owner=workspace.owner()
            self.workspace_scope=owner.name if owner else ''
            self.scope_uid=blocksession.identity(owner)
            self.default_scope_uid=self.scope_uid
            self.edit_scope_uids=tuple(blocksession.identity(obj) for obj in workspace.owners())
            self.scope_required=owner is not None
            self.sticky='CARVE' if workspace.subtract else 'ADD'
        else:
            self.sticky='ADD' if self.sticky=='CARVE' else 'CARVE'

    def _lock_draw_target(self, context, event):
        """Choose the destination once, from the actual first-click surface.

        A pinned grid supplies a plane, not ownership: empty space on that
        plane still belongs to the active object. Objects outside the captured
        Edit group never become editing targets through drawing.
        """
        if not getattr(self, 'scope_required', False) or self.draw_target_locked:
            return
        target = blocksession.resolve_object(self.default_scope_uid)
        origin, direction = self._ray(context, event)
        kind = 'CUTTER' if target is not None and blockgrid.is_cutter(target) else 'SOLID'
        hit, loc, _normal, _index, obj, _matrix = blockgrid.cast(
            context, context.evaluated_depsgraph_get(), origin, direction, kind)
        if (hit and blocksession.identity(obj) in self.edit_scope_uids
                and blocksession.target_valid(obj, context)
                and abs((loc * self.upm).dot(self.n) - self.d0) <= max(blockcut.SNAP * 2, 1e-4)):
            target = obj
        self.scope_uid = blocksession.identity(target)
        self.scope_snapshot = blocksession.snapshot(target, context) if target is not None else None
        self.workspace_scope = target.name if target is not None else ''
        self.draw_target_locked = True

    def _shapes(self) -> tuple:
        """The shapes of this mode, in the order of the keys 1, 2, 3..."""
        return bs.CUTTERS if self.sticky == "CARVE" else bs.DRAWN

    def _opening(self, obj, loc, normal, snap: bool):
        """Cutter mode's Doorway and Window: the hole as it would be in the wall under the mouse, or None when
        that is no wall. As wide and tall as the Sizes' door or window, through the wall. A door stands on the
        wall's bottom, where the mouse is along it; a window is centred on the mouse. All on the grid."""
        n = Vector(normal).normalized()
        if abs(n.z) >= 0.5 or obj is None or obj.type != "MESH":
            return None
        u = Vector((0.0, 0.0, 1.0)).cross(n).normalized()
        v = n.cross(u)                                 # (up the wall)
        g = Vector(loc) * self.upm
        d0 = g.dot(n)
        door = self.shape == "DOORWAY"
        wide = self.sz.door_width if door else self.sz.window_width
        tall = self.sz.door_height if door else self.sz.window_height
        me = blockcut.source(obj) or obj.data
        pts = [(obj.matrix_world @ q.co) * self.upm for q in me.vertices]
        if not pts:
            return None
        back = min(q.dot(n) for q in pts) - d0
        deep = max(-MAX_HEIGHT, round(back, 3)) if back < -0.5 else -float(self.sz.wall_thickness)
        a0 = _snap(g.dot(u), self.grid, snap) - wide / 2.0
        b0 = round(min(q.dot(v) for q in pts), 3) if door else _snap(g.dot(v) - tall / 2.0, self.grid, snap)
        return Drawn("BLOCK", n, u, v, d0, a0, b0, a0 + wide, b0 + tall, deep, self.upm, self.sz)

    def _shape_to(self, shape: str) -> None:
        """Another shape. One being drawn carries on as the new shape, except to or from a polygon (its corners are
        not a line and a width): that starts over."""
        if shape != self.shape and self.stage != "HOVER" and "POLYGON" in (shape, self.shape):
            self.shape = shape
            self._start_over()
        self.shape = shape

    def _undo(self, context, redo: bool):
        """Cancel previews first; the workspace owns undo of committed edits."""
        if self.workspace_edit:
            # First undo cancels this uncommitted preview. Return control to the
            # selection workspace; it owns undo of committed scene changes.
            self.workspace_group=[];self.group_plans=None
            self._end(context)
            return {'CANCELLED'}
        if self.stage != "HOVER":
            self._start_over()
            self._status(context)
            return {"RUNNING_MODAL"}
        try:
            blocksession.perform_history(redo)
        except RuntimeError:                           # (nothing to undo or redo)
            pass
        # (undo loads the scene again: nothing held from before it is used)
        self._start_over()
        self.settings = getattr(context.scene, "hl_blockout", None)
        if context.mode != "OBJECT":                   # (undone back into another mode: the tool is for this one)
            self._end(context)
            return {"CANCELLED"}
        if self.workspace_draw and blockworkspace.active is not None:
            workspace=blockworkspace.active
            workspace.clear_selection()
            workspace.hover_lines=[];workspace.hover_fill=[]
            workspace.rebuild_dim(context)
            workspace.selection_visuals(context)
            workspace.history_dirty=False
        self._status(context)
        return {"RUNNING_MODAL"}

    # ------------------------------------------------------------ the result
    def _edit_begin(self, context):
        super()._edit_begin(context)
        blocksession.capture_preview(self, context)

    def _edit_apply(self, context):
        if not blocksession.context_valid(self, context) or not blocksession.preview_valid(self, context):
            self.report({'WARNING'}, 'The edited geometry changed or is hidden; select it again')
            self.workspace_complete = True
            return
        from . import blocktrace
        with blocktrace.span('edit.commit', tool=self.tool, sub=self.sub):
            super()._edit_apply(context)

    def _material(self):
        if self.hit_obj is not None and self.hit_obj.type == "MESH" and self.hit_index >= 0:
            me = self.hit_obj.data
            if self.hit_index < len(me.polygons):
                mi = me.polygons[self.hit_index].material_index
                slots = self.hit_obj.material_slots
                return slots[mi].material if mi < len(slots) else None
        return None

    def _place(self, context):
        target = blocksession.resolve_object(getattr(self, 'scope_uid', None))
        if not blocksession.context_valid(self, context):
            self._end(context)
            return {'CANCELLED'}
        if getattr(self, 'scope_required', False):
            if (not blocksession.target_valid(target, context)
                    or not blocksession.snapshot_matches(target, self.scope_snapshot, context)):
                self.report({'WARNING'}, 'The editing object changed or is hidden; select it again')
                self._end(context)
                return {'CANCELLED'}
            self.workspace_scope = target.name
        drawn, mat = self._drawn(), self._material()
        if drawn is None or not drawn.ready() or not drawn.pieces():
            # (nothing to place: e.g. a wall drawn as a line, then switched to a block)
            self.report({"WARNING"}, f"That {bs.NAMES[self.shape].lower()} has no size: draw it again")
            self._start_over()
            self._status(context)
            return {"RUNNING_MODAL"}
        if self.mode == "ADD":
            obj = add_shape(context, drawn, mat)
            if obj is not None:
                self.made += 1
                try:
                    if self.workspace_scope:
                        target = blocksession.resolve_object(self.scope_uid)
                        if target is None: raise ValueError('The editing object was deleted')
                        blockworkspace.append_shape(target, obj, self.upm)
                        obj = target
                    else:
                        from .mapcollection import place_blockout
                        place_blockout(context, obj)
                        blockcut.recut(context, self.upm, objs=[obj])
                except ValueError:
                    me = obj.data; bpy.data.objects.remove(obj, do_unlink=True)
                    if me.users == 0: bpy.data.meshes.remove(me)
                    raise
                self.report({"INFO"}, f"{bs.NAMES[self.shape]} {drawn.size_text()}: {len(drawn.pieces())} brush(es)")
        else:
            obj = add_shape(context, drawn, mat)       # (a cutter: it stays, and what it reaches is cut)
            if obj is not None:
                blockgrid.make_cutter(obj)
                if self.workspace_scope:
                    target = blocksession.resolve_object(self.scope_uid)
                    if target is None or blockgrid.is_cutter(target):
                        me = obj.data; bpy.data.objects.remove(obj, do_unlink=True)
                        if me.users == 0: bpy.data.meshes.remove(me)
                        raise ValueError('Draw solid brushes when editing a cutter')
                    blockcut.set_owner(obj, target)
                from .mapcollection import place_blockout
                place_blockout(context, obj)
                try:
                    n = blockcut.recut(context, self.upm, boxes=[blockcut.box(obj)])
                except ValueError:
                    me = obj.data; bpy.data.objects.remove(obj, do_unlink=True)
                    if me.users == 0: bpy.data.meshes.remove(me)
                    raise
                if self.workspace_scope:
                    obj.select_set(False)
                    target.select_set(True)
                    context.view_layer.objects.active = target
                self.made += 1
                self.report({"INFO"}, f"Cutter {drawn.size_text()}: it cuts {n} blockout object{'s' if n != 1 else ''}"
                            if n else f"Cutter {drawn.size_text()}: it reaches no blockout object yet")
        if not self.workspace_draw and not (self.settings.keep_drawing if self.settings is not None else self.keep):
            self._end(context)
            return {"FINISHED"}
        primary = blocksession.resolve_object(getattr(self, 'default_scope_uid', None))
        if self.workspace_draw and blocksession.target_valid(primary, context):
            primary.select_set(True)
            context.view_layer.objects.active = primary
        try:
            bpy.ops.ed.undo_push(message=f"Draw {bs.NAMES[self.shape]}")       # (Ctrl+Z afterwards: a shape at a time)
        except RuntimeError:
            pass
        self._start_over()
        if self.workspace_draw and blockworkspace.active is not None:
            # Continuous drawing keeps the child alive, so the parent does not
            # get its usual child-exit opportunity to refresh Edit outlines.
            blockworkspace.active.rebuild_dim(context)
        self._status(context)
        return {"RUNNING_MODAL"}


class HL_OT_blockout_player(bpy.types.Operator):
    bl_idname = "hammerless.blockout_player"
    bl_label = "Player Reference"
    bl_description = ("Add a box the size of the player (the Blockout panel's Width and Height) at the 3D cursor, to "
                      "judge scale by. It isn't built into the map")
    bl_options = {"REGISTER", "UNDO"}
    crouched: BoolProperty(name="Crouched", default=False)

    def execute(self, context):
        sz = sizes(context.scene)
        upm = context.scene.hammerless.units_per_meter
        w = sz.player_width / 2 / upm
        h = (sz.crouch_height if self.crouched else sz.player_height) / upm
        verts = [(x, y, z) for z in (0.0, h) for x, y in ((-w, -w), (w, -w), (w, w), (-w, w))]
        faces = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
        name = "Player crouched (reference)" if self.crouched else "Player (reference)"
        me = bpy.data.meshes.new(name)
        me.from_pydata(verts, [], faces)
        me.update()
        obj = bpy.data.objects.new(name, me)
        obj.location = context.scene.cursor.location
        obj.hammerless.role = "IGNORE"
        obj.display_type = "WIRE"
        obj.show_in_front = True
        obj.hide_render = True
        context.collection.objects.link(obj)
        for o in context.selected_objects:
            o.select_set(False)
        select_new(context, obj)
        context.view_layer.objects.active = obj
        return {"FINISHED"}


class HL_OT_blockout_apply(bpy.types.Operator):
    bl_idname = "hammerless.blockout_apply"
    bl_label = "Apply Cutters"
    bl_description = ("Make every cutter's hole permanent: the blockout objects keep the shape they are cut to, "
                      "and the cutters are removed")
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        try:
            n = blockcut.apply(context, context.scene.hammerless.units_per_meter)
        except ValueError as ex:
            self.report({'ERROR'}, str(ex))
            return {'CANCELLED'}
        self.report({"INFO"}, f"{n} cutter{'s' if n != 1 else ''} applied" if n else "There are no cutters")
        return {"FINISHED"} if n else {"CANCELLED"}


class HL_OT_blockout_mark(bpy.types.Operator):
    bl_idname = "hammerless.blockout_mark"
    bl_label = "Mark as Blockout"
    bl_description = ("Make the selected mesh objects blockout objects (or stop them being so): the blockout tool "
                      "carves only those, and shows its grid only on those. Shapes the tool draws are marked already")
    bl_options = {"REGISTER", "UNDO"}
    on: BoolProperty(name="Blockout", default=True)

    @classmethod
    def poll(cls, context):
        return any(o.type == "MESH" for o in context.selected_objects)

    def execute(self, context):
        done = 0
        for o in context.selected_objects:
            if o.type == "MESH" and blockgrid.is_blockout(o) != self.on:
                blockgrid.mark(o, self.on)
                done += 1
        self.report({"INFO"}, f"{done} object{'s' if done != 1 else ''} "
                              f"{'marked as blockout' if self.on else 'no longer blockout'}")
        return {"FINISHED"}


def _outward(me) -> None:
    """Faces facing out (a piece's winding depends on which way it was drawn)."""
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.to_mesh(me)
    bm.free()
    me.update()


def _draw_overlay():
    op = _draw["op"]
    if op is None or bpy.context.area != op.area:
        return
    try:
        shader = gpu.shader.from_builtin("UNIFORM_COLOR")
        colour = (1.0, 0.35, 0.25, 1.0) if op.mode == "CARVE" else (0.3, 1.0, 0.45, 1.0)
        if op.stage == "POLY" and op.bad:              # (a corner there is not allowed: the outline goes red)
            colour = (1.0, 0.1, 0.1, 1.0)
        gpu.state.line_width_set(2.0)
        gpu.state.depth_test_set("NONE")
        pts = op._edges() if op.stage != "HOVER" or op.preset is not None else []
        if op.tool != "DRAW":                          # (what the mouse is on: yellow; the change as it will be: green)
            pts = [tuple(q) for q in op.edit_lines]
            colour = (1.0, 0.85, 0.2, 1.0) if op.stage == "HOVER" else (0.3, 1.0, 0.45, 1.0)
        if not pts and op.marker is not None:
            m, s = op.marker, 4.0 / op.upm
            pts = [tuple(m + op.u * s), tuple(m - op.u * s), tuple(m + op.v * s), tuple(m - op.v * s)]
        extra = op._overlay(bpy.context.region_data)
        for key, rgba, width in (("ruler", (0.92, 0.92, 0.92, 0.9), 1.0), ("guide", (0.35, 0.66, 1.0, 1.0), 2.0)):
            if extra[key]:
                gpu.state.blend_set("ALPHA")
                gpu.state.line_width_set(width)
                shader.bind()
                shader.uniform_float("color", rgba)
                batch_for_shader(shader, "LINES", {"pos": [tuple(q) for q in extra[key]]}).draw(shader)
                gpu.state.blend_set("NONE")
        gpu.state.line_width_set(2.0)
        grid = op._grid_lines()
        if grid:
            gpu.state.blend_set("ALPHA")
            gpu.state.line_width_set(1.0)
            shader.bind()
            shader.uniform_float("color", (0.45, 0.75, 1.0, 0.35))
            batch_for_shader(shader, "LINES", {"pos": grid}).draw(shader)
            gpu.state.blend_set("NONE")
            gpu.state.line_width_set(2.0)
        if pts:
            shader.bind()
            shader.uniform_float("color", colour)
            batch_for_shader(shader, "LINES", {"pos": pts}).draw(shader)
        if op.stage != "HOVER" and op.level_from is not None:       # (where the corner or height is taken from)
            m, r = op.level_from, 6.0 / op.upm
            mark = [tuple(m + op.u * r), tuple(m - op.u * r), tuple(m + op.v * r), tuple(m - op.v * r),
                    tuple(m + op.n * r), tuple(m - op.n * r)]
            shader.bind()
            shader.uniform_float("color", (1.0, 0.85, 0.2, 1.0))
            batch_for_shader(shader, "LINES", {"pos": mark}).draw(shader)
        gpu.state.line_width_set(1.0)
    except Exception as ex:      # (never an error out of the viewport's drawing)
        _draw["error"] = repr(ex)


def _draw_text():
    """The ruler's numbers, the footprint's sizes and a named height's name by the mouse (drawn in pixels)."""
    op = _draw["op"]
    if op is None or bpy.context.area != op.area:
        return
    try:
        region, rv3d = bpy.context.region, bpy.context.region_data
        if region is None or rv3d is None:
            return
        scale = bpy.context.preferences.system.ui_scale
        if op.stage == "POLY" and op.poly:             # (a polygon's first corner: a yellow ring, click it to close)
            a, b = op.poly[0]
            xy = view3d_utils.location_3d_to_region_2d(region, rv3d, (op.u * a + op.v * b + op.n * op.d0) / op.upm)
            if xy is not None:
                r = (9.0 if op.closing else 6.0) * scale
                ring = [(xy.x + r * math.cos(math.tau * k / 24), xy.y + r * math.sin(math.tau * k / 24)) for k in range(25)]
                shader = gpu.shader.from_builtin("UNIFORM_COLOR")
                gpu.state.line_width_set(3.0 if op.closing else 2.0)
                shader.bind()
                shader.uniform_float("color", (1.0, 0.85, 0.2, 1.0))
                batch_for_shader(shader, "LINE_STRIP", {"pos": ring}).draw(shader)
                gpu.state.line_width_set(1.0)
        size = 12.0 * scale
        blf.size(0, size)
        blf.enable(0, blf.SHADOW)
        blf.shadow(0, 3, 0.0, 0.0, 0.0, 0.9)
        blf.shadow_offset(0, 1, -1)
        face_labels, by_mouse = op._face_labels() if region == op.region else ([], "")
        if by_mouse:
            blf.position(0, op.mouse_px[0] - region.x + 18 * scale, op.mouse_px[1] - region.y + 14 * scale, 0)
            blf.color(0, 0.75, 0.9, 1.0, 1.0)
            blf.draw(0, by_mouse)
        for point, text, rgba in op._overlay(rv3d)["labels"] + face_labels:
            xy = view3d_utils.location_3d_to_region_2d(region, rv3d, point)
            if xy is None:
                continue
            w, h = blf.dimensions(0, text)
            blf.position(0, xy.x - w / 2, xy.y - h / 2, 0)
            blf.color(0, *rgba)
            blf.draw(0, text)
        if op.tool != "DRAW" and op.edit_text and region == op.region:
            blf.position(0, op.mouse_px[0] - region.x + 18 * scale, op.mouse_px[1] - region.y + 14 * scale, 0)
            blf.color(0, 1.0, 0.9, 0.5, 1.0)
            blf.draw(0, op.edit_text)
        if op.stage == "HEIGHT" and op.guide is not None and region == op.region:
            name, value = op.guide
            blf.size(0, 13.0 * scale)
            blf.position(0, op.mouse_px[0] - region.x + 18 * scale, op.mouse_px[1] - region.y + 14 * scale, 0)
            blf.color(0, 0.55, 0.78, 1.0, 1.0)
            blf.draw(0, f"{name} {value:g}")
        blf.disable(0, blf.SHADOW)
    except Exception as ex:
        _draw["error"] = repr(ex)


class HL_PT_blockout(bpy.types.Panel):
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Hammerless"
    bl_label = "Blockout"
    bl_order = 3
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        s = context.scene.hl_blockout
        entry=layout.row()
        entry.enabled=blockworkspace.active is None
        entry.operator("view3d.hammerless_shape_workspace", icon="RESTRICT_SELECT_OFF")
        workspace = blockworkspace.active
        local = workspace is not None and workspace.area == context.area
        op = _draw['op'] if local else None
        transforming = local and workspace.transform is not None
        busy = op is not None or transforming
        if workspace is not None and not local:
            layout.label(text="Workspace active in another viewport", icon="INFO")
            return
        if not local:
            layout.label(text="Start here to select, draw and edit shapes", icon="INFO")
        else:
            owner = workspace.owner()
            modes=layout.row(align=True)
            select=modes.row(align=True)
            select.enabled=busy
            select.operator('hammerless.shape_action',text='Select / Cancel' if busy else 'Select',icon='RESTRICT_SELECT_OFF',depress=not busy).action='SELECT'
            draw=modes.row(align=True)
            draw.enabled=not busy
            draw.operator('hammerless.shape_action',text='Draw (D)',icon='GREASEPENCIL',depress=bool(op and op.tool=='DRAW')).action='DRAW'
            box = layout.box()
            box.label(text=("Edit: " + workspace.scope_label()) if owner else "Object mode")
            box.label(text="Subtract / Cutters" if workspace.subtract else "Add / Solids")
            if not busy:
                count = len(workspace.selections) if owner else sum(workspace.accepts(o) for o in context.selected_objects)
                component = {"CORNER":"Vertex", "EDGE":"Edge", "SIDE":"Face", "BRUSH":"Brush"}.get(workspace.component, "")
                box.label(text=f"Select {component if owner else 'objects'} | {count} selected")
                for hint in blockworkspace.selection_hint().split(' | '):
                    if hint=='D Draw': continue
                    if hint=='1 Vertex  2 Edge  3 Face  4 Brush':
                        box.label(text='1 Vertex / 2 Edge')
                        box.label(text='3 Face / 4 Brush')
                        continue
                    box.label(text=hint.replace('Ctrl Add/Sub', 'Tap Ctrl: Add / Subtract'))
                box.label(text="Right-click: available actions")
                box.label(text="Esc: leave workspace")
            elif transforming:
                transform = workspace.transform
                box.label(text=transform.error or transform.label)
                for hint in ("X / Y / Z: constrain axis", "Shift + X / Y / Z: constrain plane", "Type a value", "Enter / Click: confirm", "Esc: cancel"):
                    box.label(text=hint)
                if transform.kind=='MOVE': box.label(text="Hold Ctrl: surface snap")
                box.label(text="Hold Shift: off grid")
            elif op.tool=='DRAW':
                box.label(text="Draw: " + bs.NAMES[op.shape])
                if owner:
                    box.label(text=('Destination: ' + op.workspace_scope) if getattr(op,'draw_target_locked',False)
                        else 'Start on an Edit object, or use active')
                stages={"HOVER":"Click: start shape", "LINE":"Click: set length", "WIDTH":"Click: set width", "HEIGHT":"Click: confirm height", "POLY":"Click: next corner; Enter: close"}
                if op._upright():
                    stages.update(LINE="Click: set top edge", WIDTH="Click: set opening height", HEIGHT="Click: confirm depth")
                box.label(text=stages.get(op.stage,op.stage))
                if op.stage=='LINE':
                    box.operator('hammerless.blockout_tool_menu_action',text='A  Straight',depress=op.straight_line).action='KEY:A'
                    box.label(text='X / Y / Z: choose world axis')
                grid=box.grid_flow(row_major=True, columns=2, even_columns=True, align=True)
                for i,key in enumerate(op._shapes()): grid.label(text=f"{i+1}  {bs.NAMES[key]}")
                if op.stage!='HOVER': box.label(text="Changing shape restarts the drawing")
                if any(action=='TOGGLE' for _,action in tool_menu_actions(op)): box.label(text="Tap Ctrl: Add / Subtract")
                box.label(text="Hold Ctrl: snap; Shift: off grid")
                if op.shape in bs.DIRECTED: box.label(text="F: flip direction")
                if op.stage=='HOVER':
                    box.label(text="Alt+click face: align grid")
                    box.label(text="Alt+click empty space: reset grid")
                box.label(text="Esc: stop drawing" if op.stage=='HOVER' else "Esc: cancel current shape")
                box.label(text="Right-click: return to selection")
            else:
                box.label(text=blockedit.NAMES.get(op.tool,op.tool))
                if op.tool=='CUT':
                    for title,scope in (('1  Clicked brush','BRUSH'),('2  All brushes in clicked object','OBJECT')):
                        box.operator('hammerless.blockout_tool_menu_action',text=title,depress=(getattr(op,'cut_all',False)==(scope=='OBJECT'))).action='CUT_SCOPE:'+scope
                if op.edit_text: box.label(text=op.edit_text)
                for title,action in tool_menu_actions(op):
                    if action.startswith('CUT_SCOPE:'):continue
                    if action=='EXIT': title="Esc: return to selection"
                    elif action=='CONFIRM': title="Enter / Click: confirm"
                    box.label(text=title)
                if op.tool=='INSET': box.label(text="Type border width")
                elif op.tool in ('MOVE','DUP','EXTRUDE'): box.label(text="Hold Ctrl: snap")
                box.label(text="Hold Shift: off grid")
                box.label(text="Right-click: cancel operation")
            layout.prop(s,"grid")
            if op and op.tool=='DRAW':
                layout.prop(s,"show_ruler",toggle=True)
                layout.prop(s,"snap_guides",toggle=True)
            layout.label(text="Grid stays on in the workspace", icon="MESH_GRID")
        # Scene utilities must not mutate geometry under an active preview.
        if not busy:
            if any(blockgrid.is_cutter(o) for o in context.view_layer.objects):
                layout.operator("hammerless.blockout_apply", icon="CHECKMARK")
            row=layout.row(align=True)
            row.enabled=not local or workspace.owner() is None
            row.operator("hammerless.blockout_mark",text="Mark as Blockout").on=True
            row.operator("hammerless.blockout_mark",text="Unmark").on=False
            row=layout.row(align=True)
            row.operator("hammerless.blockout_player",text="Player",icon="USER").crouched=False
            row.operator("hammerless.blockout_player",text="Crouched").crouched=True
        conflicts=[o.name for o in context.view_layer.objects if o.get(blockcut.CONFLICT)]
        if conflicts:
            box=layout.box();box.label(text="Edited results preserved; cuts paused",icon="ERROR")
            for name in conflicts[:4]: box.label(text=name)
            box.label(text="Apply Cutters to keep the visible edits")
        if blockcut.last_error: layout.label(text=blockcut.last_error,icon="ERROR")



def shape_panel_settings(op):
    settings = {
        'ARCH': ('wall_thickness','arch_segments','arch_crown'),
        'STAIRS': ('step_rise',),
        'CYLINDER': ('cylinder_sides',),
        'ROOM': ('wall_thickness','floor_thickness'),
    }.get(op.shape, ())
    if op.shape=='ARCH':
        settings=tuple(key for key in settings if not (key=='arch_crown' and op.sticky=='CARVE')
                       and not (key=='wall_thickness' and op._upright()))
    return settings


class HL_PT_blockout_sizes(bpy.types.Panel):
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Hammerless"
    bl_label = "Sizes"
    bl_parent_id = "HL_PT_blockout"
    bl_options = {"DEFAULT_CLOSED"}

    @classmethod
    def poll(cls, context):
        op=_draw['op']
        return bool(blockworkspace.active and blockworkspace.active.area==context.area and op and op.tool=='DRAW' and shape_panel_settings(op))

    def draw(self, context):
        s=context.scene.hl_blockout
        col=self.layout.column(align=True)
        col.use_property_split=True
        col.use_property_decorate=False
        for key in shape_panel_settings(_draw['op']): col.prop(s,key)



class HL_PT_blockout_player(bpy.types.Panel):
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Hammerless"
    bl_label = "Player"
    bl_parent_id = "HL_PT_blockout"
    bl_options = {"DEFAULT_CLOSED"}

    @classmethod
    def poll(cls, context):
        workspace=blockworkspace.active
        return workspace is None or (workspace.area==context.area and _draw['op'] is None and workspace.transform is None)

    def draw(self, context):
        s = context.scene.hl_blockout
        col = self.layout.column(align=True)
        col.use_property_split = True
        col.use_property_decorate = False
        for key in ("player_width", "player_height", "crouch_height", "step_height", "jump_height"):
            col.prop(s, key)
        self.layout.label(text="Defaults: Left 4 Dead 2's survivor", icon="INFO")


CLASSES = (HL_BlockoutSettings, HL_OT_blockout_tool_menu_action, HL_MT_blockout_tool_context, HL_OT_draw_brush, HL_OT_blockout_player, HL_OT_blockout_mark, HL_OT_blockout_apply, HL_PT_blockout, HL_PT_blockout_sizes,
           HL_PT_blockout_player)


from . import blockworkspace
CLASSES += blockworkspace.CLASSES


def register():
    blocksession.register_classes(CLASSES)
    bpy.types.Scene.hl_blockout = bpy.props.PointerProperty(type=HL_BlockoutSettings)
    blockcut.register()
    blockgrid.register()


def unregister():
    if _draw['op'] is not None:
        _draw['op']._end(bpy.context)
    if blockworkspace.active is not None:
        blockworkspace.active.finish(bpy.context)
    blockgrid.unregister()
    blockcut.unregister()
    for key in ("handler", "text"):
        if _draw[key] is not None:
            bpy.types.SpaceView3D.draw_handler_remove(_draw[key], "WINDOW")
            _draw[key] = None
    if hasattr(bpy.types.Scene, "hl_blockout"):
        del bpy.types.Scene.hl_blockout
    blocksession.unregister_classes(CLASSES)
