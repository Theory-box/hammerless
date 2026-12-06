"""Selection-first blockout workspace. Blender stays in Object Mode throughout."""
import time
from types import SimpleNamespace
from mathutils import Vector
import bpy
import blf
import gpu
from gpu_extras.batch import batch_for_shader
from bpy_extras import view3d_utils
from . import blockgrid, blockcut, blocksession, blockselect

active = None
menu_draws = 0
overlay_error = None

def history_changed(*_args):
    # Rebuild on the next viewport event, not inside Blender's undo handler.
    if active is not None: active.history_dirty = True

def capture_overlay(fn):
    def guarded():
        global overlay_error
        try: fn()
        except Exception as ex: overlay_error=repr(ex)
    return guarded
BINDINGS = {('A', False): 'SELECT_ALL', ('D', False): 'DRAW', ('D', True): 'DUPLICATE', ('G', False): 'MOVE',
            ('R', False): 'ROTATE', ('S', False): 'SCALE', ('ESC', False): 'EXIT',
            ('TAB', False): 'EDIT', ('E', False): 'EXTRUDE', ('B', False): 'BEVEL',
            ('C', False): 'CUT', ('P', False): 'INSET', ('H', False): 'HIDE', ('H', True): 'ISOLATE', ('O', True): 'HOLLOW', ('X', False): 'DELETE'}


_overlay_shader = None

def surface_shader():
    """Depth-tested tint with a small clip-space offset; no world-space inflation."""
    global _overlay_shader
    if _overlay_shader is None:
        info=gpu.types.GPUShaderCreateInfo()
        info.push_constant('MAT4','viewProjectionMatrix')
        info.push_constant('VEC4','color')
        info.vertex_in(0,'VEC3','pos')
        info.fragment_out(0,'VEC4','fragColor')
        info.vertex_source('void main(){gl_Position=viewProjectionMatrix*vec4(pos,1.0); gl_Position.z-=0.000002*gl_Position.w;}')
        info.fragment_source('void main(){fragColor=color;}')
        _overlay_shader=gpu.shader.create_from_info(info)
    return _overlay_shader

EDIT_ACTIONS={'EXTRUDE':{'SIDE'},'INSET':{'SIDE'},'BEVEL':{'EDGE'},'HOLLOW':{'BRUSH'},
              'DUPLICATE':{'BRUSH'},'DELETE':{'BRUSH'},'HIDE':{'BRUSH'},'ISOLATE':{'BRUSH'}}

def whole_cut_targets(context):
    """Explicit whole-object apply in Edit scope, including protected results.

    Component indices are intentionally irrelevant here. Never use a stale
    selection name as a fallback for a captured object identity.
    """
    if active is None or not active.owner() or active.subtract:return []
    selected=getattr(active,'selections',())
    objects=[]
    for item in selected:
        obj=blocksession.resolve_object(item['uid']) if 'uid' in item else bpy.data.objects.get(item['hit'][0])
        if obj is None or not active.accepts(obj) or not blocksession.target_valid(obj,context):return []
        if blockgrid.is_cutter(obj):return []
        if obj not in objects:objects.append(obj)
    if not selected:
        obj=active.owner()
        if active.accepts(obj) and blocksession.target_valid(obj,context) and not blockgrid.is_cutter(obj):
            objects=[obj]
    return objects

def available(action):
    if active is None: return False
    if action in ('WALK','FLY'):return active.owner() is None
    if action=='JOIN':
        return not active.owner() and sum(active.accepts(o) for o in bpy.context.selected_objects)>=2
    if action=='SEPARATE':
        return bool(active.owner() and active.component=='BRUSH' and active.selections)
    if action=='APPLY_OBJECT_CUTS':return bool(whole_cut_targets(bpy.context))
    if action=='APPLY_CUTS':
        if active.subtract:return False
        if active.owner():return active.component=='BRUSH' and bool(active.selections) and not blockgrid.is_cutter(active.owner())
        return any(active.accepts(o) and not blockgrid.is_cutter(o) for o in bpy.context.selected_objects)
    if action=='CONVERT_SUBTRACT':return bool(active.owner() and not active.subtract and not blockgrid.is_cutter(active.owner()) and active.component=='BRUSH' and active.selections)
    if action.startswith('COMPONENT:'):return active.owner() is not None
    if not active.owner():
        if action in ('EXTRUDE','INSET','BEVEL','HOLLOW','CUT'):return False
        if action in ('MOVE','ROTATE','SCALE','DUPLICATE','DELETE','HIDE','ISOLATE','EDIT'):
            return any(active.accepts(o) for o in bpy.context.selected_objects)
        return True
    if action in ('ROTATE','SCALE'): return active.component=='BRUSH' and bool(active.selections)
    if action=='MOVE': return active.selected_hit is not None
    if action in EDIT_ACTIONS:
        return (active.component in EDIT_ACTIONS[action] and active.selected_hit is not None
                and (action in ('HIDE','ISOLATE','DUPLICATE','EXTRUDE','HOLLOW','DELETE','BEVEL') or len(active.selections)==1))
    return True

def selection_hint():
    if active is None:return ''
    options=['1 Vertex  2 Edge  3 Face  4 Brush'] if active.owner() else ['2 Walk','3 Fly']
    options+=['A All','Alt+A Deselect','Drag empty: Box','Shift+Drag Add','Ctrl+Drag Remove','D Draw']
    candidates=[('MOVE','G Move'),('ROTATE','R Rotate'),('SCALE','S Scale'),
        ('DUPLICATE','Shift+D Duplicate'),('EXTRUDE','E Extrude'),('INSET','P Inset'),('BEVEL','B Bevel'),
        ('HOLLOW','Shift+O Hollow'),('CUT','C Cut'),('HIDE','H Hide'),('ISOLATE','Shift+H Isolate')]
    options += [label for action,label in candidates if available(action)]
    if available('EDIT'):options.append('Tab Scope')
    options+=['Ctrl Add/Sub','Alt+H Reveal']
    return ' | '.join(options)


def pointer_in_view(context,event):
    if event.type=='TIMER' or not hasattr(event,'mouse_x'):return True
    region=context.region
    if not (region.x<=event.mouse_x<region.x+region.width and region.y<=event.mouse_y<region.y+region.height):return False
    return not any(r.type!='WINDOW' and r.width>1 and r.height>1 and
                   r.x<=event.mouse_x<r.x+r.width and r.y<=event.mouse_y<r.y+r.height
                   for r in context.area.regions)


def navigation_active(context):
    """Read native modal lifetime so highlights return on its very first redraw."""
    kind=getattr(active,'navigation',None)
    return bool(kind and context.window and any(op.bl_idname==kind for op in context.window.modal_operators))


def invoke_player_walk(context):
    """Give native Walk a map-scaled eye height without changing user defaults."""
    from .drawbrush import sizes
    scene=context.scene
    # Preview eye point: 9 units below the reference hull (default 71 -> 62).
    eye_height=max(1.0,sizes(scene).player_height-9.0)/scene.hammerless.units_per_meter
    units=scene.unit_settings
    # Blender internally multiplies Walk distances by 1 / scale_length when
    # scene units are enabled. Our geometry already uses Hammerless' scale.
    height=eye_height*(units.scale_length if units.system!='NONE' else 1.0)
    prefs=context.preferences.inputs.walk_navigation
    limit=prefs.bl_rna.properties['view_height']
    if not limit.hard_min<=height<=limit.hard_max:
        raise RuntimeError('Player eye height is outside Blender Walk limits at this scene scale')
    previous=prefs.view_height
    try:
        prefs.view_height=height
        return bpy.ops.view3d.walk('INVOKE_DEFAULT')
    finally:
        # Walk copies this setting into its own modal state during invoke.
        # Restore immediately, including refusal/error: no exit timer or
        # persistent global preference override is needed.
        prefs.view_height=previous


def piece_fill(piece, upm):
    return [tuple(Vector(v)/upm) for face in piece.faces for i in range(1,len(face)-1)
            for v in (face[0],face[i],face[i+1])]


def in_scope(obj, owner, subtract=False):
    if obj is None or owner is None: return False
    if blockgrid.is_cutter(owner): return obj == owner
    return (blockgrid.is_cutter(obj) and obj.get(blockcut.SCOPE) == 'LOCAL'
            and obj.get(blockcut.OWNER) == owner) if subtract else obj == owner


def display_object(obj):
    return blockgrid.is_blockout(obj) or blockgrid.is_cutter(obj)


def append_shape(target, addition, upm):
    from . import blockedit
    mine, records = blockcut.read(target, upm)
    theirs, records = blockcut.read(addition, upm, records)
    blockedit.write(target, [raw for _s, _c, raw in mine + theirs], records, upm)
    mesh = addition.data
    bpy.data.objects.remove(addition, do_unlink=True)
    if mesh.users == 0: bpy.data.meshes.remove(mesh)
    target.select_set(True)
    bpy.context.view_layer.objects.active = target


def owned_dependents(context,obj):
    found=[];queue=[obj]
    while queue:
        owner=queue.pop()
        for child in context.view_layer.objects:
            if child is None: continue
            owned=child.get('hl_hidden_owner')==owner or (blockgrid.is_cutter(child)
                and child.get(blockcut.SCOPE)=='LOCAL' and child.get(blockcut.OWNER)==owner)
            if child != obj and child not in found and owned:
                found.append(child);queue.append(child)
    return found


def duplicate_objects(context, objects):
    """Copy an ownership group without sharing its editable source meshes."""
    selected = list(objects)
    originals = list(selected)
    for obj in selected:
        for cutter in owned_dependents(context, obj):
            if cutter not in originals: originals.append(cutter)
    copies = {};created=[];meshes=set()
    previous_selection=list(context.selected_objects);previous_active=context.view_layer.objects.active
    try:
        for obj in originals:
            new = obj.copy();created.append(new)
            new.data = obj.data.copy();meshes.add(new.data)
            src = blockcut.source(obj)
            if src is not None:
                copied_source=src.copy();meshes.add(copied_source);new[blockcut.UNCUT]=copied_source
            for collection in obj.users_collection or [context.collection]: collection.objects.link(new)
            new.hide_set(obj.hide_get())
            copies[obj] = new
        for obj, new in copies.items():
            if obj.parent in copies:
                new.parent = copies[obj.parent]
                new.matrix_parent_inverse = obj.matrix_parent_inverse.copy()
            if obj.get('hl_hidden_owner') in copies:new['hl_hidden_owner']=copies[obj.get('hl_hidden_owner')]
            if obj.get(blockcut.OWNER) in copies:new[blockcut.OWNER] = copies[obj.get(blockcut.OWNER)]
        for obj in context.selected_objects: obj.select_set(False)
        for obj in selected: copies[obj].select_set(True)
        if selected: context.view_layer.objects.active = copies[selected[-1]]
    except Exception:
        for obj in reversed(created):bpy.data.objects.remove(obj,do_unlink=True)
        for mesh in meshes:
            if mesh.users==0:bpy.data.meshes.remove(mesh)
        for obj in previous_selection:obj.select_set(True)
        context.view_layer.objects.active=previous_active
        blockgrid.touch()
        raise
    blockgrid.touch()
    return [copies[o] for o in selected]



class HL_OT_shape_action(bpy.types.Operator):
    bl_idname = 'hammerless.shape_action'
    bl_label = 'Blockout Action'
    action: bpy.props.StringProperty()
    def execute(self, context):
        if active is None: return {'CANCELLED'}
        if self.action=='SELECT':
            from . import drawbrush
            child=drawbrush._draw['op']
            if child is not None:
                child.menu_action='EXIT'
            elif active.transform is not None:
                active.transform=None
                active.status()
            return {'FINISHED'}
        active.pending = self.action
        return {'FINISHED'}


class HL_MT_shape_context(bpy.types.Menu):
    bl_idname = 'HL_MT_shape_context'
    bl_label = 'Blockout Actions'
    def draw(self, context):
        global menu_draws
        menu_draws += 1
        actions = [('Draw — D', 'DRAW'), ('Toggle Add / Subtract — Ctrl', 'TOGGLE'),
                   ('Select All — A', 'SELECT_ALL'), ('Deselect All — Alt+A', 'DESELECT_ALL'),
                   ('Leave Edit Mode' if active and active.owner() else 'Edit Selected — Tab', 'EDIT'),
                   ('Move — G', 'MOVE'), ('Duplicate — Shift+D', 'DUPLICATE')]
        if active and active.owner():
            actions += [('Extrude — E', 'EXTRUDE'), ('Inset — P', 'INSET'), ('Bevel — B', 'BEVEL'), ('Cut — C', 'CUT'), ('Hollow - Shift+O', 'HOLLOW'), ('Separate Selected Brushes','SEPARATE')]
        else: actions += [('Rotate — R', 'ROTATE'), ('Scale — S', 'SCALE'), ('Join Selected Objects','JOIN'), ('Walk — 2','WALK'), ('Fly — 3','FLY')]
        actions += [('Vertex - 1','COMPONENT:CORNER'),('Edge - 2','COMPONENT:EDGE'),('Face - 3','COMPONENT:SIDE'),('Brush - 4','COMPONENT:BRUSH'),('Convert to Subtract','CONVERT_SUBTRACT')]
        actions += [('Hide - H','HIDE'),('Reveal - Alt+H','REVEAL'),('Isolate - Shift+H','ISOLATE')]
        actions += [('Apply Cuts to Selected Brushes' if active and active.owner() else 'Apply Cuts to Selected Objects','APPLY_CUTS')]
        if active and active.owner():
            actions += [('Apply Cuts to Whole Edited Object(s)','APPLY_OBJECT_CUTS')]
        actions += [('Delete Whole Brush - X' if active and active.owner() else 'Delete Selected - X', 'DELETE'), ('Leave Workspace', 'LEAVE')]
        for title, action in actions:
            if not available(action): continue
            self.layout.operator('hammerless.shape_action', text=title).action = action


@capture_overlay
def draw_badge():
    if active is None or bpy.context.area != active.area: return
    from . import drawbrush
    op = drawbrush._draw['op']
    owner = active.owner()
    name=active.scope_label()
    scope = 'EDIT · ' + name if owner else 'SHAPE'
    mode = 'SUBTRACT' if active.subtract else 'ADD'
    tool = 'PREVIEW '+active.transform.label if active.transform else op.tool if op else 'SELECT'
    navigating=navigation_active(bpy.context)
    if navigating:tool='BLENDER '+('WALK' if active.navigation=='VIEW3D_OT_walk' else 'FLY')
    if op and getattr(op,'constraint_axis',None):
        from .blocktransform import constraint_name
        tool += ' ['+constraint_name(op.constraint_axis,getattr(op,'constraint_plane',False))+'] '+getattr(op,'constraint_value','')
    if op and op.tool == 'DRAW':
        tool += ' · ' + op.shape
        if getattr(op,'draw_target_locked',False): tool += ' → ' + op.workspace_scope
    if op and op.tool=='CUT':tool+=' | '+('ALL BRUSHES IN CLICKED OBJECT' if getattr(op,'cut_all',False) else 'CLICKED BRUSH')
    if op and op.tool=='INSET':
        tool+=f' | Border {op.amount:g}'
        if op.plan is None: tool+=' (no valid inset)'
    if op and op.tool=='BEVEL':
        actual=getattr(op,'actual_segments',op.bevel_segments)
        tool+=f' | {actual} segments'
        if actual<op.bevel_segments:tool+=' (size limit)'
    if op and op.tool=='MOVE' and op.sub=='SIDE':tool+=' | COPLANAR' if op.coplanar else ' | SELECTED BRUSH'
    text = f'{scope}  |  {mode}  |  {tool}'
    if owner and not op and not active.transform: text += ' · ' + {'CORNER':'VERTEX','SIDE':'FACE'}.get(active.component,active.component)
    scale=bpy.context.preferences.system.ui_scale
    blf.size(0, 13 * scale)
    limit=max(80,bpy.context.region.width-48*scale)
    while blf.dimensions(0,text)[0]>limit and len(text)>12: text=text[:-4]+'...'
    width,height=blf.dimensions(0,text)
    x,y=20*scale,42*scale
    shader=gpu.shader.from_builtin('UNIFORM_COLOR')
    gpu.state.blend_set('ALPHA')
    try:
        shader.bind();shader.uniform_float('color',(.035,.035,.035,.88))
        batch_for_shader(shader,'TRI_FAN',{'pos':[(x-8*scale,y-7*scale),(x+width+8*scale,y-7*scale),
            (x+width+8*scale,y+height+9*scale),(x-8*scale,y+height+9*scale)]}).draw(shader)
    finally: gpu.state.blend_set('NONE')
    blf.position(0,x,y,0)
    blf.color(0,1,.75 if active.subtract else .95,.3 if active.subtract else 1,1)
    blf.draw(0,text)

    hint = selection_hint()
    if navigating:
        hint='Blender navigation | See status bar for controls'
    elif op:
        hint='X/Y/Z Axis | Shift+X/Y/Z Plane | Type distance | Ctrl Snap | Shift Free | Enter/Click Confirm | Esc Cancel'
        if op.tool in ('BEVEL','HOLLOW'):hint='Move mouse: thickness | Shift: off grid | Click: confirm | Esc: cancel'
        if op.tool=='BEVEL': hint='Wheel: segments | '+hint
        if op.tool=='INSET': hint='Move mouse / Type: border width | Shift: off grid | Enter/Click: slice | Esc: cancel'
        if op.tool=='CUT': hint='1: Clicked brush | 2: All brushes in clicked object | X/Y/Z: axis | Ctrl: snap | Click: cut | Right-click: cancel'
        if op.tool=='MOVE' and op.sub=='SIDE': hint='L: toggle coplanar faces | '+hint
        if op.tool=='DRAW':
            hint='  '.join(str(i+1)+' '+drawbrush.bs.NAMES[key] for i,key in enumerate(op._shapes()))+' | Ctrl Add/Sub | Shift Free | Esc Back'
            if op.stage=='LINE':hint='A Straight '+('ON' if op.straight_line else 'OFF')+' | X/Y/Z Axis | Ctrl Snap | '+hint
    elif active.transform: hint='X/Y/Z Axis | Shift+X/Y/Z Plane | Type a value | Ctrl Snap | Shift Free | Enter Confirm | Esc Cancel'
    box=getattr(active,'box_drag',None)
    if box and box['moved']:
        hint='Box: '+box['mode'].title()+' | Through visible brushes | Release: select | Right-click/Esc: cancel'
        x0,y0,x1,y1=blockselect.rectangle(box['start'],box['end'])
        corners=[(x0,y0),(x1,y0),(x1,y1),(x0,y1)]
        gpu.state.blend_set('ALPHA')
        try:
            shader.bind();shader.uniform_float('color',(.9,.55,.12,.12))
            batch_for_shader(shader,'TRI_FAN',{'pos':corners}).draw(shader)
            shader.uniform_float('color',(1,.65,.2,.95))
            batch_for_shader(shader,'LINE_STRIP',{'pos':corners+[corners[0]]}).draw(shader)
        finally:gpu.state.blend_set('NONE')
    blf.size(0,11*scale)
    while blf.dimensions(0,hint)[0]>limit and len(hint)>12: hint=hint[:-4]+'...'
    hw,hh=blf.dimensions(0,hint); hy=y+height+20*scale
    gpu.state.blend_set('ALPHA')
    try:
        shader.bind();shader.uniform_float('color',(.035,.035,.035,.88))
        batch_for_shader(shader,'TRI_FAN',{'pos':[(x-8*scale,hy-5*scale),(x+hw+8*scale,hy-5*scale),
            (x+hw+8*scale,hy+hh+6*scale),(x-8*scale,hy+hh+6*scale)]}).draw(shader)
    finally: gpu.state.blend_set('NONE')
    blf.position(0,x,hy,0);blf.color(0,.9,.9,.9,1);blf.draw(0,hint)



@capture_overlay
def draw_scope():
    if active is None or bpy.context.area != active.area: return
    try:
        shader = surface_shader()
        gpu.state.blend_set('ALPHA'); gpu.state.depth_test_set('LESS_EQUAL'); gpu.state.depth_mask_set(False)
        shader.bind()
        shader.uniform_float('viewProjectionMatrix',bpy.context.region_data.perspective_matrix)
        selection_mode=not active.child and not active.transform and not navigation_active(bpy.context)
        if active.dim_batch is not None:
            shader.uniform_float('color', (0, 0, 0, .45))
            active.dim_batch.draw(shader)
        # Edges identify the Edit scope even while a child tool is running.
        # Component markers remain specific to selection, not drawing/edit previews.
        if active.owner():
            if active.edit_edges:
                gpu.state.line_width_set(1.5)
                shader.uniform_float('color',(.025,.025,.025,1))
                batch_for_shader(shader,'LINES',{'pos':active.edit_edges}).draw(shader)
            if selection_mode and active.component=='CORNER' and active.edit_points:
                gpu.state.point_size_set(6.5)
                shader.uniform_float('color',(1,.55,.1,1))
                batch_for_shader(shader,'POINTS',{'pos':active.edit_points}).draw(shader)
        points=active.hover_points+active.selected_points
        if selection_mode and active.owner() and active.component=='CORNER' and points:
            gpu.state.point_size_set(10.4)
            shader.uniform_float('color',(1,.55,.1,1))
            batch_for_shader(shader,'POINTS',{'pos':points}).draw(shader)
        if selection_mode:
            # Draw both sets, rather than replacing selection with hover.
            for fill in (active.selected_fill,active.hover_fill):
                if fill:
                    shader.uniform_float('color',(1,.55,.12,.28))
                    batch_for_shader(shader,'TRIS',{'pos':fill}).draw(shader)
        lines = active.transform.lines if active.transform else (active.selected_lines+active.hover_lines if selection_mode else [])
        if lines:
            gpu.state.line_width_set(2)
            shader.uniform_float('color', (.3,1,.45,1) if active.transform else (1,.75,.15,1))
            batch_for_shader(shader, 'LINES', {'pos': lines}).draw(shader)
        from . import drawbrush
        from .blocktransform import AXES, constraint_axes
        child=drawbrush._draw['op']
        axis=active.transform.axis if active.transform else getattr(child,'constraint_axis',None)
        plane=active.transform.plane if active.transform else getattr(child,'constraint_plane',False)
        anchor=active.transform.pivot if active.transform else child.ed['loc'] if child and child.ed else None
        if axis and anchor is not None:
            gpu.state.depth_test_set('NONE')
            for name in constraint_axes(axis,plane):
                direction=AXES[name]*1000/bpy.context.scene.hammerless.units_per_meter
                shader.uniform_float('color',{'X':(1,.2,.2,.85),'Y':(.2,1,.2,.85),'Z':(.25,.5,1,.85)}[name])
                batch_for_shader(shader,'LINES',{'pos':[tuple(anchor-direction),tuple(anchor+direction)]}).draw(shader)
    finally:
        gpu.state.point_size_set(1); gpu.state.line_width_set(1); gpu.state.depth_test_set('NONE')
        gpu.state.depth_mask_set(True); gpu.state.blend_set('NONE')


class HL_OT_shape_workspace(bpy.types.Operator):
    bl_idname = 'hammerless.shape_workspace'
    bl_label = 'Shape Workspace'
    bl_description = 'Select shapes; Tab edits the selected objects together; D draws; tap Ctrl switches solids and cutters'

    @classmethod
    def poll(cls, context):
        return blocksession.enabled() and context.area and context.area.type == 'VIEW_3D' and context.mode == 'OBJECT'

    def owner(self):
        return blocksession.owner(self)

    def owners(self):
        return blocksession.owners(self)

    def scope_label(self):
        owner = self.owner()
        count = len(self.owners())
        return (owner.name + (f' + {count-1} objects' if count > 1 else '')) if owner else ''

    def accepts(self, obj):
        owners = self.owners()
        if owners: return any(in_scope(obj, owner, self.subtract) for owner in owners)
        if getattr(self, 'owner_uids', ()): return False
        return blockgrid.is_cutter(obj) if self.subtract else blockgrid.is_blockout(obj) and not blockgrid.is_cutter(obj)

    def visibility(self, context):
        blocksession.reconcile_revealed_objects(context)
        for obj in context.view_layer.objects:
            if blockgrid.is_cutter(obj):
                visible = self.accepts(obj) and obj.get('hl_hidden_brush') is None
                if obj.hide_get() == visible: obj.hide_set(not visible)

    def toggle_subtract(self, context):
        self.subtract = not self.subtract
        owner=self.owner()
        if not self.subtract and owner and blockgrid.is_cutter(owner):
            home=owner.get(blockcut.OWNER)
            homes=[obj.get(blockcut.OWNER) for obj in self.owners() if obj.get(blockcut.SCOPE)=='LOCAL']
            homes=[obj for obj in homes if obj is not None and not blockgrid.is_cutter(obj)]
            blocksession.bind_owners(self,homes,home)
        self.clear_selection();self.hover_lines=[];self.hover_fill=[];self.hover_points=[]
        for obj in list(context.selected_objects):
            if not self.accepts(obj):obj.select_set(False)
        self.visibility(context);self.rebuild_dim(context);self.selection_visuals(context);self.status()

    def refresh_history(self, context):
        self.history_dirty=False
        self.pending_selection=None
        self.transform=None;self.drag_start=None;self.box_drag=None;self.ctrl_down=None;self.pending=None
        if self.owner_name and self.owner() is None:
            blocksession.bind_owner(self,None);self.subtract=False
        self.clear_selection();self.hover_lines=[];self.hover_fill=[];self.hover_points=[]
        self.visibility(context);self.rebuild_dim(context);self.selection_visuals(context);self.status()

    def rebuild_dim(self, context):
        self.display_stamp=blocksession.display_stamp(context,display_object)
        self.dim_batch = None
        self.edit_points=[]; self.edit_edges=[];self.hover_points=[]
        owner = self.owner()
        if not owner: return
        members = self.owners()
        for obj in context.view_layer.objects:
            if self.accepts(obj) and blocksession.target_valid(obj,context):
                matrix=obj.matrix_world
                self.edit_points.extend(tuple(matrix @ v.co) for v in obj.data.vertices)
                self.edit_edges.extend(tuple(matrix @ obj.data.vertices[i].co) for e in obj.data.edges for i in e.vertices)
        points = []
        for obj in context.view_layer.objects:
            if not blockgrid.is_blockout(obj) or blockgrid.is_cutter(obj) or obj in members or not blocksession._visible(obj,context): continue
            mesh = obj.data; mesh.calc_loop_triangles(); matrix = obj.matrix_world
            points.extend(tuple(matrix @ mesh.vertices[i].co) for tri in mesh.loop_triangles for i in tri.vertices)
        if points:
            self.dim_batch = batch_for_shader(surface_shader(), 'TRIS', {'pos':points})

    def selection_visuals(self, context):
        self.selected_lines=[]; self.selected_fill=[]; self.selected_points=[]
        if not self.owner():
            for obj in context.selected_objects:
                if not self.accepts(obj) or not blocksession.target_valid(obj,context): continue
                matrix=obj.matrix_world; mesh=obj.data; mesh.calc_loop_triangles()
                self.selected_lines.extend(tuple(matrix@mesh.vertices[i].co) for edge in mesh.edges for i in edge.vertices)
                self.selected_fill.extend(tuple(matrix@mesh.vertices[i].co) for tri in mesh.loop_triangles for i in tri.vertices)
        else:
            for item in self.selections:
                self.selected_lines.extend(item['lines']); self.selected_fill.extend(item['fill'])
                if self.component=='CORNER': self.selected_points.extend(item['points'] or [])

    def clear_selection(self):
        self.selections=[];self.selected_points=[]
        self.selection_sources={}
        self.selected_hit=None;self.selected_lines=[];self.selected_fill=[]
        self.selected_component=None;self.selected_mouse=None

    def choose_primary(self):
        chosen=self.selections[-1] if self.selections else None
        self.selected_hit=chosen['hit'] if chosen else None
        self.selected_component=chosen['points'] if chosen else None
        self.selected_face=chosen['face'] if chosen else -1
        self.selected_mouse=chosen['mouse'] if chosen else None

    def switch_component(self, context, component):
        if component==self.component or not self.owner():return
        from . import blockselection_mode
        self.validate_selection(context)
        self.selections=blockselection_mode.convert(context,self.selections,self.component,component,self.accepts)
        self.component=component
        self.remember_selection(context);self.choose_primary()
        self.hover_lines=[];self.hover_fill=[];self.hover_points=[]
        self.rebuild_dim(context);self.selection_visuals(context);self.status()

    def select_all(self, context, event, deselect=False):
        """Select the current scope, independent of view direction or zoom."""
        if self.owner():
            self.selections=[] if deselect else blockselect.collect_all(context,self.accepts,self.component)
            for item in self.selections:item['mouse']=(event.mouse_x,event.mouse_y)
            self.remember_selection(context);self.choose_primary()
        else:
            selected=[] if deselect else blockselect.collect_all(context,self.accepts,None)
            wanted=set(selected)
            # Remove native selections outside the current add/subtract scope
            # too, so deselect really leaves nothing selected in Object mode.
            for obj in list(context.selected_objects):
                if obj not in wanted:obj.select_set(False)
            for obj in selected:obj.select_set(True)
            if context.view_layer.objects.active not in wanted:
                context.view_layer.objects.active=selected[-1] if selected else None
            self.clear_selection()
        self.drag_start=None;self.hover_lines=[];self.hover_fill=[];self.hover_points=[]
        self.selection_visuals(context);self.status()

    def remember_selection(self, context):
        self.selection_sources={}
        for item in self.selections:
            obj=bpy.data.objects.get(item['hit'][0]);uid=blocksession.identity(obj)
            item['uid']=uid
            if uid not in self.selection_sources:self.selection_sources[uid]=blocksession.snapshot(obj,context)

    def validate_selection(self, context):
        from .blockselection_result import selection_snapshot_matches
        for uid,stamp in getattr(self,'selection_sources',{}).items():
            obj=blocksession.resolve_object(uid)
            if not selection_snapshot_matches(obj,stamp,context) or not self.accepts(obj):
                # A popup action belongs to that selection. In particular,
                # whole-object Apply must not fall back to the active owner
                # after its intended component targets become invalid.
                self.pending=None
                self.clear_selection();return False
        for item in self.selections:
            if item.get('uid'):
                obj=blocksession.resolve_object(item['uid'])
                if obj is None:self.pending=None;self.clear_selection();return False
                item['hit']=(obj.name,*item['hit'][1:])
                item['key']=(obj.name,*item['key'][1:])
        self.choose_primary()
        return True

    def apply_box(self, context, box):
        incoming=blockselect.collect(context,self.accepts,self.component if self.owner() else None,box['start'],box['end'])
        if self.owner():
            self.selections=box['selections'];self.selection_sources=box['sources']
            self.validate_selection(context)
            self.selections=blockselect.combine(self.selections,incoming,box['mode'])
            self.remember_selection(context);self.choose_primary()
        else:
            previous={blocksession.resolve_object(uid) for uid in box['objects']}
            incoming=set(incoming)
            selected=(incoming if box['mode']=='REPLACE' else previous-incoming if box['mode']=='SUBTRACT' else previous|incoming)
            for obj in context.view_layer.objects:
                if obj is not None and obj.select_get() and obj not in selected:obj.select_set(False)
            eligible=[obj for obj in selected if blocksession.target_valid(obj,context) and self.accepts(obj)]
            for obj in eligible:obj.select_set(True)
            context.view_layer.objects.active=eligible[-1] if eligible else None
        self.hover_lines=[];self.hover_fill=[];self.hover_points=[]
        self.selection_visuals(context);self.status()

    def cancel_box(self, context):
        box=getattr(self,'box_drag',None)
        if box is None:return
        self.box_drag=None
        self.selections=box['selections']
        self.selection_sources=box['sources']
        self.validate_selection(context)
        if not self.owner():
            selected=set(box['objects'])
            for obj in context.view_layer.objects:
                if obj is not None and blocksession.target_valid(obj,context):
                    obj.select_set(blocksession.identity(obj) in selected)
            old=blocksession.resolve_object(box['active'])
            if old is not None and old.name in context.view_layer.objects:context.view_layer.objects.active=old
        self.selection_visuals(context);self.status()

    def box_event(self, context, event):
        box=getattr(self,'box_drag',None)
        if box is None:return None
        if event.type in ('ESC','RIGHTMOUSE') and event.value=='PRESS':
            self.cancel_box(context);return {'RUNNING_MODAL'}
        if event.type=='MOUSEMOVE':
            box['end']=(event.mouse_x-self.region.x,event.mouse_y-self.region.y)
            box['moved']=box['moved'] or (Vector(box['end'])-Vector(box['start'])).length>5
            self.area.tag_redraw();return {'RUNNING_MODAL'}
        if event.type=='LEFTMOUSE' and event.value=='RELEASE':
            self.box_drag=None
            if box['moved']:self.apply_box(context,box)
            self.area.tag_redraw();return {'RUNNING_MODAL'}
        # Do not launch another operation halfway through a selection gesture.
        return {'RUNNING_MODAL'}

    def invoke(self, context, event):
        global active, overlay_error
        overlay_error=None
        from . import drawbrush
        if active is not None or drawbrush._draw['op'] is not None:
            self.report({'WARNING'}, 'Leave the current blockout tool first'); return {'CANCELLED'}
        active = self
        self.space = context.space_data;self.region=context.region
        self.gizmo_before = {key:getattr(self.space,key) for key in ('show_gizmo_tool','show_gizmo_object_translate',
            'show_gizmo_object_rotate','show_gizmo_object_scale') if hasattr(self.space,key)}
        for key in self.gizmo_before: setattr(self.space,key,False)
        self.area = context.area; self.pending = None; self.child = False
        self.transform = None; self.drag_start = None; self.box_drag = None
        self.navigation=None
        self.pending_selection=None
        blocksession.bind_owner(self,None)
        self.subtract = False; self.component = 'CORNER'
        self.finished=False
        # ViewLayer RNA is embedded in Scene and can become dangling after
        # native undo. Keep identity/name and resolve the current layer at exit.
        self.entry_scene_uid=blocksession.identity(context.scene)
        self.entry_layer_name=context.view_layer.name
        self.entry_workspace=context.workspace
        self.window_manager=context.window_manager
        self.history_dirty=False
        for handlers in (bpy.app.handlers.undo_post,bpy.app.handlers.redo_post):
            if history_changed not in handlers:handlers.append(history_changed)
        self.ctrl_down = None; self.hover_lines = []; self.dim_batch = None
        self.selected_hit = None; self.selected_mouse = None; self.selected_lines = []; self.selected_face = -1; self.selected_component = None
        self.edit_points=[]; self.edit_edges=[]; self.hover_fill=[]; self.clear_selection();self.hover_points=[]
        self.selections=[];self.selected_points=[]
        self.visibility_before = {blocksession.identity(o): o.hide_get() for o in context.view_layer.objects if blockgrid.is_cutter(o)}
        self.timer = context.window_manager.event_timer_add(.1, window=context.window)
        self.badge = bpy.types.SpaceView3D.draw_handler_add(draw_badge, (), 'WINDOW', 'POST_PIXEL')
        self.overlay = bpy.types.SpaceView3D.draw_handler_add(draw_scope, (), 'WINDOW', 'POST_VIEW')
        blocksession.start(self,context)
        context.window_manager.modal_handler_add(self)
        blockgrid.watch(True); blockgrid.rebuild(context)
        bpy.ops.ed.undo_push(message='Shape Workspace')
        self.visibility(context); self.rebuild_dim(context); self.selection_visuals(context); self.status()
        return {'RUNNING_MODAL'}

    def status(self):
        owner = self.owner()
        scope = 'EDIT ' + self.scope_label() if owner else 'SHAPE'
        self.area.header_text_set(None)
        bpy.context.workspace.status_text_set(f'{scope} | {"SUBTRACT" if self.subtract else "ADD"} | SELECT | '+selection_hint()+' | Right click menu')
        self.area.tag_redraw()

    def finish(self, context):
        global active
        if getattr(self,'finished',False):return {'CANCELLED'}
        self.finished=True
        blocksession.stop(self)
        if active is self:active = None
        for handlers in (bpy.app.handlers.undo_post,bpy.app.handlers.redo_post):
            if history_changed in handlers:handlers.remove(history_changed)
        self.transform = None;self.box_drag=None;self.drag_start=None
        try:
            for key,value in self.gizmo_before.items(): setattr(self.space,key,value)
        except ReferenceError: pass
        blockgrid.watch(False)
        try:self.window_manager.event_timer_remove(self.timer)
        except (ReferenceError,RuntimeError):pass
        for handle in (self.badge, self.overlay):
            try:bpy.types.SpaceView3D.draw_handler_remove(handle, 'WINDOW')
            except (ReferenceError,ValueError,RuntimeError):pass
        try:
            scene=next((s for s in bpy.data.scenes if blocksession.identity(s)==self.entry_scene_uid),None)
            layer=scene.view_layers.get(self.entry_layer_name) if scene is not None else None
            for obj in layer.objects if layer is not None else ():
                if obj is None:continue
                if blockgrid.is_cutter(obj):
                    obj.hide_set(True if obj.get('hl_hidden_brush') is not None else self.visibility_before.get(blocksession.identity(obj),True),view_layer=layer)
        except (ReferenceError,RuntimeError):pass
        try:self.area.header_text_set(None);self.area.tag_redraw()
        except ReferenceError:pass
        try:self.entry_workspace.status_text_set(None)
        except ReferenceError:pass
        return {'CANCELLED'}

    def cancel(self, context):
        self.finish(context);blocksession.retired(self)

    def switch_scope(self, context):
        if self.owner():
            # Drawing may have changed Blender's native active/selected set.
            # Return to Add mode with the solid owners selected, even when
            # leaving a cutter Edit group. Global cutters have no solid owner.
            primary=self.owner()
            solid=lambda obj:obj.get(blockcut.OWNER) if blockgrid.is_cutter(obj) else obj
            primary=solid(primary)
            selected=list(dict.fromkeys(solid(obj) for obj in self.owners()))
            selected=[obj for obj in selected if blocksession.target_valid(obj,context) and not blockgrid.is_cutter(obj)]
            for obj in list(context.selected_objects):obj.select_set(False)
            for obj in selected:obj.select_set(True)
            context.view_layer.objects.active=primary if primary in selected else next(iter(selected),None)
            blocksession.bind_owner(self,None)
            self.subtract=False
        else:
            selected=[obj for obj in context.selected_objects if self.accepts(obj) and obj.visible_get()]
            obj = context.view_layer.objects.active
            if obj not in selected:obj=selected[-1] if selected else None
            if obj is None:
                self.report({'INFO'}, 'Select a shape or cutter first'); return
            blocksession.bind_owners(self,selected,obj); self.subtract = blockgrid.is_cutter(obj)
        self.hover_lines = []; self.selected_lines = []; self.selected_hit = None
        self.hover_fill=[]; self.clear_selection()
        self.visibility(context); self.rebuild_dim(context); self.selection_visuals(context); self.status()

    def begin_transform(self, context, event, kind, duplicate=False):
        from .blocktransform import TransformSession, BrushTransformSession
        try:
            if self.owner():
                self.transform=BrushTransformSession(context,self.selections,kind,context.scene.hammerless.units_per_meter,
                    context.scene.hl_blockout.grid,(event.mouse_region_x,event.mouse_region_y))
                objects=self.transform.objects
            else:
                objects=[o for o in context.selected_objects if self.accepts(o) and blocksession.target_valid(o,context)]
                self.transform=TransformSession(objects,kind,context.scene.hammerless.units_per_meter,
                    context.scene.hl_blockout.grid,(event.mouse_region_x,event.mouse_region_y),duplicate)
        except (ValueError,RuntimeError) as ex:
            self.transform=None;self.report({'WARNING'},str(ex));return
        self.transform_sources=[(blocksession.identity(o),blocksession.snapshot(o,context)) for o in objects]
        point=view3d_utils.location_3d_to_region_2d(context.region,context.region_data,self.transform.pivot)
        if point is not None: self.transform.pivot_screen=point
        self.update_transform(context,event)

    def update_transform(self, context, event):
        from .drawbrush import SNAP_PIXELS
        xy=(event.mouse_region_x,event.mouse_region_y)
        origin=view3d_utils.region_2d_to_origin_3d(context.region,context.region_data,xy)
        direction=view3d_utils.region_2d_to_vector_3d(context.region,context.region_data,xy)
        self.transform.update(origin,direction,xy,event.shift)
        if event.ctrl and self.transform.kind=='MOVE' and not self.transform.numeric:
            excluded=set(self.transform.objects)
            for obj in self.transform.objects: excluded.update(obj.children_recursive)
            dg=context.evaluated_depsgraph_get()
            hit,location,_normal,_face,obj,matrix=blockgrid.cast(context,dg,origin,direction,
                'SOLID',lambda o:o not in excluded)
            if hit:
                closest=None
                mesh=obj.evaluated_get(dg).data
                indices=mesh.polygons[_face].vertices if 0 <= _face < len(mesh.polygons) else ()
                points=[matrix @ mesh.vertices[index].co for index in indices]
                for world in points:
                    pixel=view3d_utils.location_3d_to_region_2d(context.region,context.region_data,world)
                    if pixel is not None:
                        distance=(pixel-Vector(xy)).length
                        if distance<=SNAP_PIXELS and (closest is None or distance<closest[0]): closest=(distance,world)
                # Match drawing/component edits: vertices first, then nearby
                # edges, then the face. Object moves and Shift+D share this path.
                if closest is None:
                    for i,a in enumerate(points):
                        edge=points[(i+1)%len(points)]-a
                        if edge.length_squared<1e-12: continue
                        point=a+edge*max(0,min(1,(location-a).dot(edge)/edge.length_squared))
                        pixel=view3d_utils.location_3d_to_region_2d(context.region,context.region_data,point)
                        if pixel is not None:
                            distance=(pixel-Vector(xy)).length
                            if distance<=SNAP_PIXELS and (closest is None or distance<closest[0]):closest=(distance,point)
                self.transform.snap_to(closest[1] if closest else location)
        text=self.transform.error or self.transform.label
        self.area.header_text_set(None)
        context.workspace.status_text_set(text+' | X/Y/Z axis | Shift+X/Y/Z plane | type value | Ctrl surface snap | Shift unsnapped | Enter/click confirm | Esc cancel')
        self.area.tag_redraw()

    def transform_event(self, context, event):
        if event.type=='TIMER' or (event.value=='PRESS' and event.type in ('RET','NUMPAD_ENTER','LEFTMOUSE')):
            if any(not blocksession.snapshot_matches(blocksession.resolve_object(uid),stamp,context)
                   for uid,stamp in getattr(self,'transform_sources',())):
                self.transform=None;self.rebuild_dim(context);self.selection_visuals(context);self.status()
                self.report({'WARNING'},'Shapes changed or became hidden; start the transform again')
                return {'RUNNING_MODAL'}
        if event.value=='PRESS':
            if event.type=='Z' and (event.ctrl or event.oskey):
                self.transform=None;self.status();return {'RUNNING_MODAL'}
            if event.type in ('ESC','RIGHTMOUSE'):
                self.transform=None;self.status();return {'RUNNING_MODAL'}
            if event.type in ('RET','NUMPAD_ENTER','LEFTMOUSE'):
                if self.transform.error:
                    self.report({'WARNING'},self.transform.error);return {'RUNNING_MODAL'}
                transform=self.transform
                try:
                    transform.commit(context,duplicate_objects)
                except (ValueError,RuntimeError) as ex:
                    self.report({'WARNING'},str(ex));return {'RUNNING_MODAL'}
                if hasattr(transform,'selection_results'):
                    self.selections=transform.selection_results(context)
                    self.remember_selection(context);self.choose_primary()
                self.transform=None;self.selected_lines=[];self.hover_lines=[];self.hover_fill=[];self.hover_points=[]
                bpy.ops.ed.undo_push(message='Transform Shapes')
                self.rebuild_dim(context);self.selection_visuals(context);self.status();return {'RUNNING_MODAL'}
            if not event.ctrl and not event.alt and not event.oskey and self.transform.input(event):
                self.update_transform(context,event);return {'RUNNING_MODAL'}
        if event.type=='MOUSEMOVE' or event.type in ('LEFT_SHIFT','RIGHT_SHIFT','LEFT_CTRL','RIGHT_CTRL'):
            self.update_transform(context,event)
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        if not blocksession.is_current(self):
            blocksession.retired(self);return {'CANCELLED'}
        try:
            result=self._modal(context,event)
            if result & {'CANCELLED','FINISHED'}:blocksession.retired(self)
            return result
        except Exception as ex:
            from . import drawbrush
            if drawbrush._draw['op'] is not None:
                drawbrush._draw['op']._end(context)
            self.finish(context)
            blocksession.retired(self)
            self.report({'ERROR'}, str(ex))
            return {'CANCELLED'}

    def _modal(self, context, event):
        from . import drawbrush, blockedit
        if not blocksession.context_valid(self,context) or getattr(self.area,'type','VIEW_3D')!='VIEW_3D' or context.mode!='OBJECT':
            if drawbrush._draw['op'] is not None:drawbrush._draw['op']._end(context)
            return self.finish(context)
        if self.navigation:
            if navigation_active(context):return {'PASS_THROUGH'}
            self.navigation=None;self.status();self.area.tag_redraw()
        if blocksession.is_save_event(event):
            self.ctrl_down=None;self.drag_start=None
            return {'PASS_THROUGH'}
        if event.type=='WINDOW_DEACTIVATE':
            if getattr(self,'box_drag',None) is not None:self.cancel_box(context)
            self.ctrl_down=None;self.drag_start=None;return {'PASS_THROUGH'}
        if (getattr(self,'history_dirty',False) and context.area==self.area
                and context.region is not None and context.region.type=='WINDOW'
                and pointer_in_view(context,event) and drawbrush._draw['op'] is None):
            self.child=False
            self.refresh_history(context)
            return {'RUNNING_MODAL'}
        if self.child:
            if drawbrush._draw['op'] is not None:
                if context.area!=self.area or context.region is None or context.region.type!='WINDOW' or not pointer_in_view(context,event):
                    self.ctrl_down=None;self.drag_start=None
                    return {'PASS_THROUGH'}
                if event.type in ('WHEELUPMOUSE','WHEELDOWNMOUSE','WHEELINMOUSE','WHEELOUTMOUSE') and drawbrush._draw['op'].tool=='BEVEL': return {'RUNNING_MODAL'}
                return {'PASS_THROUGH'} if event.type in drawbrush.NAVIGATION or context.region is None or context.region.type != 'WINDOW' else {'RUNNING_MODAL'}
            self.child = False
            self.hover_lines=[];self.hover_fill=[];self.hover_points=[]
            payload=getattr(self,'pending_selection',None)
            self.pending_selection=None
            if payload is not None:
                from . import blockselection_result
                self.selections=blockselection_result.take_package(payload,context,self.accepts) or []
                self.remember_selection(context);self.choose_primary()
            else:
                # Cancel leaves the previous selection intact if its sources
                # still exist unchanged. A failed/externally invalidated plan
                # must not leave stale source indices behind.
                self.validate_selection(context)
            self.visibility(context); self.rebuild_dim(context); self.selection_visuals(context); self.status()
            return {'RUNNING_MODAL'}
        if getattr(self,'box_drag',None) is not None:
            if context.area!=self.area or not pointer_in_view(context,event):
                self.cancel_box(context);return {'RUNNING_MODAL'}
            return self.box_event(context,event)
        if context.area != self.area or context.region is None or context.region.type != 'WINDOW' or not pointer_in_view(context,event):
            self.ctrl_down=None;self.drag_start=None
            return {'PASS_THROUGH'}
        if event.type == 'TIMER' and blockgrid.dirty():
            blockgrid.rebuild(context); self.area.tag_redraw()
        if event.type=='TIMER':
            stamp=blocksession.display_stamp(context,display_object)
            if stamp!=getattr(self,'display_stamp',None):
                self.validate_selection(context)
                self.hover_lines=[];self.hover_fill=[];self.hover_points=[]
                self.rebuild_dim(context);self.selection_visuals(context);self.status()
        if self.transform is not None:
            return self.transform_event(context,event)
        if self.owner_name and self.owner() is None:
            blocksession.bind_owner(self,None); self.subtract = False; self.dim_batch = None
            self.clear_selection();self.hover_lines=[];self.hover_fill=[];self.hover_points=[]
            self.visibility(context);self.selection_visuals(context);self.status()
        if event.value == 'PRESS' and event.type not in ('LEFT_CTRL','RIGHT_CTRL'): self.ctrl_down=None
        if (event.value=='PRESS' or self.pending) and getattr(self,'selection_sources',None):
            if not self.validate_selection(context):
                self.selection_visuals(context);self.rebuild_dim(context);self.status()
                self.report({'INFO'},'Selection changed or became hidden; select the components again')
                return {'RUNNING_MODAL'}
        if event.type == 'Z' and (event.ctrl or event.oskey):
            if event.value == 'PRESS':
                try: blocksession.perform_history(event.shift)
                except RuntimeError as ex: self.report({'INFO'}, str(ex))
                self.selected_hit = None; self.selected_lines = []; self.hover_lines = []
                self.hover_fill=[];self.clear_selection()
                self.visibility(context); self.rebuild_dim(context); self.selection_visuals(context); self.status()
                self.history_dirty=False
            return {'RUNNING_MODAL'}
        # Popup clicks end with a release; keep queued actions until dispatch can run.
        deferred = (event.type in drawbrush.NAVIGATION or
                    (event.type=='LEFTMOUSE' and event.value=='RELEASE'))
        action = None if deferred else self.pending
        if not deferred:self.pending=None
        if event.type=='H' and event.alt and not event.ctrl and not event.shift and not event.oskey and event.value=='PRESS': action='REVEAL'
        if event.type=='A' and event.alt and not event.ctrl and not event.shift and not event.oskey and event.value=='PRESS': action='DESELECT_ALL'
        drag = False
        if event.type == 'LEFTMOUSE' and event.value == 'RELEASE':
            self.drag_start = None
            return {'RUNNING_MODAL'}
        if self.drag_start and event.type == 'MOUSEMOVE':
            if (Vector((event.mouse_x,event.mouse_y))-Vector(self.drag_start)).length > 5:
                action='MOVE'; drag=True; self.drag_start=None
        if event.type in drawbrush.NAVIGATION:
            self.drag_start=None;self.ctrl_down=None
            return {'PASS_THROUGH'}
        if event.type in ('LEFT_CTRL', 'RIGHT_CTRL'):
            if event.shift or event.alt or event.oskey:self.ctrl_down=None
            elif event.value == 'PRESS': self.ctrl_down = (time.monotonic(), event.mouse_x, event.mouse_y)
            elif event.value == 'RELEASE' and self.ctrl_down:
                when, x, y = self.ctrl_down; self.ctrl_down = None
                if time.monotonic()-when < .5 and abs(x-event.mouse_x)+abs(y-event.mouse_y) < 12: action = 'TOGGLE'
        elif event.value == 'PRESS' and event.type not in ('MOUSEMOVE','TIMER'): self.ctrl_down = None
        if event.value == 'PRESS' and not event.ctrl and not event.alt and not event.oskey:
            action = action or BINDINGS.get((event.type, event.shift))
            if event.type == 'RIGHTMOUSE':
                bpy.ops.wm.call_menu(name='HL_MT_shape_context'); return {'RUNNING_MODAL'}
            if event.type in ('ONE','TWO','THREE','FOUR') and self.owner():
                self.switch_component(context,('CORNER','EDGE','SIDE','BRUSH')[('ONE','TWO','THREE','FOUR').index(event.type)])
                return {'RUNNING_MODAL'}
            if not self.owner() and not event.shift and event.type in ('TWO','THREE'):
                action='WALK' if event.type=='TWO' else 'FLY'
        if action in ('WALK','FLY'):
            if not available(action):return {'RUNNING_MODAL'}
            self.ctrl_down=None;self.drag_start=None
            self.hover_lines=[];self.hover_fill=[];self.hover_points=[]
            # Blender's nested modal owns navigation and its confirm/cancel
            # events. Keep this workspace alive underneath it, with no custom
            # movement, keymap, view restoration or selection changes.
            try:
                result=invoke_player_walk(context) if action=='WALK' else bpy.ops.view3d.fly('INVOKE_DEFAULT')
                if 'RUNNING_MODAL' in result:
                    self.navigation='VIEW3D_OT_walk' if action=='WALK' else 'VIEW3D_OT_fly'
            except RuntimeError as ex:self.report({'WARNING'},str(ex))
            self.area.tag_redraw()
            return {'RUNNING_MODAL'}
        if action and action.startswith('COMPONENT:') and self.owner():
            self.switch_component(context,action.split(':',1)[1]);return {'RUNNING_MODAL'}
        if action in ('SELECT_ALL','DESELECT_ALL'):
            self.select_all(context,event,deselect=action=='DESELECT_ALL');return {'RUNNING_MODAL'}
        if action=='CONVERT_SUBTRACT':
            if not available(action):return {'RUNNING_MODAL'}
            from . import blockconvert
            try:
                cutter=blockconvert.convert_many(context,self.selections,self.owners(),context.scene.hammerless.units_per_meter)
            except ValueError as ex:
                self.report({'WARNING'},str(ex));return {'RUNNING_MODAL'}
            self.clear_selection();self.hover_lines=[];self.hover_fill=[];self.hover_points=[]
            self.visibility(context);self.rebuild_dim(context);self.status()
            bpy.ops.ed.undo_push(message='Convert Brush to Cutter')
            self.report({'INFO'},'Converted to a local cutter; tap Ctrl to view it')
            return {'RUNNING_MODAL'}
        if action in ('JOIN','SEPARATE'):
            if not available(action):return {'RUNNING_MODAL'}
            from . import blockstructure
            upm=context.scene.hammerless.units_per_meter
            try:
                if action=='JOIN':
                    objects=[o for o in context.selected_objects if self.accepts(o)]
                    blockstructure.join_objects(context,objects,context.view_layer.objects.active,upm)
                else:
                    blockstructure.separate_brushes(context,self.selections,self.accepts,upm)
            except (ValueError,RuntimeError) as ex:
                self.report({'WARNING'},str(ex));return {'RUNNING_MODAL'}
            self.clear_selection();self.hover_lines=[];self.hover_fill=[];self.hover_points=[]
            self.visibility(context);self.rebuild_dim(context);self.selection_visuals(context);self.status()
            bpy.ops.ed.undo_push(message='Join Blockout Objects' if action=='JOIN' else 'Separate Blockout Brushes')
            return {'RUNNING_MODAL'}
        if action in ('APPLY_CUTS','APPLY_OBJECT_CUTS'):
            if not available(action):return {'RUNNING_MODAL'}
            from . import blockapply
            try:
                kwargs = ({'objects':whole_cut_targets(context)} if action=='APPLY_OBJECT_CUTS' else
                          {'selections':self.selections} if self.owner() else
                          {'objects':[o for o in context.selected_objects if self.accepts(o)]})
                count, removed = blockapply.apply_selected(context,context.scene.hammerless.units_per_meter,
                    accept=self.accepts,**kwargs)
            except (ValueError,RuntimeError) as ex:
                self.report({'WARNING'},str(ex));return {'RUNNING_MODAL'}
            if count:
                self.clear_selection();self.hover_lines=[];self.hover_fill=[];self.hover_points=[]
                self.visibility(context);self.rebuild_dim(context);self.selection_visuals(context);self.status()
                bpy.ops.ed.undo_push(message='Apply Selected Cuts')
                self.report({'INFO'},f'Applied cuts to {count} object(s); removed {removed} unshared cutter(s)')
            else:self.report({'INFO'},'No cuts to apply to the selection')
            return {'RUNNING_MODAL'}
        if action in (*EDIT_ACTIONS,'MOVE','ROTATE','SCALE') and not available(action):
            self.report({'INFO'},'Select a compatible component first')
            return {'RUNNING_MODAL'}
        if action == 'LEAVE': return self.finish(context)
        if action == 'EXIT':
            if self.owner(): self.switch_scope(context); return {'RUNNING_MODAL'}
            return self.finish(context)
        if action == 'EDIT': self.switch_scope(context); return {'RUNNING_MODAL'}
        if action == 'TOGGLE':
            self.toggle_subtract(context)
            return {'RUNNING_MODAL'}
        owner = self.owner()
        if action in ('DRAW','CUTTER'):
            subtract = self.subtract or action == 'CUTTER'
            if owner and blockgrid.is_cutter(owner): subtract = False
            bpy.ops.hammerless.draw_brush('INVOKE_DEFAULT', mode='CARVE' if subtract else 'ADD',
                workspace_draw=True, workspace_scope=owner.name if owner else '')
            self.child = drawbrush._draw['op'] is not None
            self.visibility(context)
            return {'RUNNING_MODAL'}
        edit_actions = {'MOVE':'MOVE','EXTRUDE':'EXTRUDE','INSET':'INSET','BEVEL':'BEVEL','CUT':'CUT','HOLLOW':'HOLLOW','DUPLICATE':'DUP'}
        if owner and action in edit_actions:
            if action not in ('MOVE','CUT','DUPLICATE','EXTRUDE','HOLLOW','BEVEL') and len(self.selections)>1:
                self.report({'INFO'},'Select one component for this operation');return {'RUNNING_MODAL'}
            bpy.ops.hammerless.draw_brush('INVOKE_DEFAULT', mode='CARVE' if self.subtract else 'ADD',
                workspace_scope=owner.name, workspace_edit=edit_actions[action], workspace_sub=self.component, workspace_drag=drag)
            child = drawbrush._draw['op']
            self.child = child is not None; self.visibility(context)
            self.hover_lines = []; self.selected_lines = []
            if child is not None and self.selected_mouse and self.selected_hit and action != 'CUT':
                point = view3d_utils.location_3d_to_region_2d(context.region, context.region_data, Vector(self.selected_hit[1]))
                x, y = (point.x+context.region.x,point.y+context.region.y) if point is not None else self.selected_mouse
                picked = SimpleNamespace(mouse_x=x, mouse_y=y, ctrl=False, shift=False)
                child.mouse_px = (x, y)
                name, loc, normal = self.selected_hit
                target = bpy.data.objects.get(name)
                if target is not None:
                    child.workspace_pick = (True, Vector(loc), Vector(normal), self.selected_face, target, target.matrix_world.copy())
                child.workspace_points = self.selected_component if action in ('MOVE','BEVEL') else None
                child.workspace_piece=self.selections[-1].get('source_index') if self.selections else None
                child._edit_hover(context, picked, True)
                if child.hot is None:
                    child._end(context);self.child=False
                    self.report({'WARNING'},'The selected component is no longer editable; select source geometry or edit its cutter')
                    self.rebuild_dim(context);self.selection_visuals(context);self.status();return {'RUNNING_MODAL'}
                if child.hot is not None:
                    primary=child.hot;group=[];invalid=False
                    if action in ('MOVE','DUPLICATE','EXTRUDE','HOLLOW','BEVEL'):
                        for item in self.selections[:-1]:
                            target=bpy.data.objects.get(item['hit'][0])
                            if target is None:
                                invalid=True;break
                            loc,normal=Vector(item['hit'][1]),Vector(item['hit'][2])
                            child.workspace_pick=(True,loc,normal,item['face'],target,target.matrix_world.copy())
                            child.workspace_points=item['points']
                            child.workspace_piece=item.get('source_index')
                            child._edit_hover(context,picked,True)
                            if child.hot is not None:group.append(child.hot)
                            else:invalid=True;break
                        if invalid:
                            child._end(context);self.child=False
                            self.report({'WARNING'},'A selected component is no longer editable; select the group again')
                            self.rebuild_dim(context);self.selection_visuals(context);self.status();return {'RUNNING_MODAL'}
                        # Restore the active face's construction plane after preparing other selections.
                        target=bpy.data.objects.get(self.selected_hit[0])
                        child.workspace_pick=(True,Vector(self.selected_hit[1]),Vector(self.selected_hit[2]),self.selected_face,target,target.matrix_world.copy())
                        child.workspace_points=self.selected_component
                        child.workspace_piece=self.selections[-1].get('source_index') if self.selections else None
                        child._edit_hover(context,picked,True)
                        primary=child.hot
                        child.workspace_group=group+[primary]
                    child.hot=primary
                    child._edit_begin(context)
                child._status(context)
            return {'RUNNING_MODAL'}
        if action in ('MOVE','ROTATE','SCALE','DUPLICATE'):
            if owner and action in ('ROTATE','SCALE'):
                self.begin_transform(context,event,action)
            elif any(self.accepts(o) for o in context.selected_objects):
                for obj in list(context.selected_objects):
                    if not self.accepts(obj): obj.select_set(False)
                self.begin_transform(context,event,'MOVE' if action=='DUPLICATE' else action,action=='DUPLICATE')
            return {'RUNNING_MODAL'}
        if action in ('HIDE','REVEAL','ISOLATE'):
            upm=context.scene.hammerless.units_per_meter
            if action=='REVEAL':
                only=None
                if owner:
                    members=self.owners()
                    only=[o for o in context.view_layer.objects if o in members or o.get('hl_hidden_owner') in members
                        or o.get(blockcut.OWNER) in members]
                blockedit.show_all(context,upm,only)
            elif owner:
                if self.selected_hit is None:
                    self.report({'INFO'},'Select a brush first');return {'RUNNING_MODAL'}
                from . import blocktransaction
                try:
                    blocktransaction.hide_brushes(context,self.selections,self.accepts,upm,isolate=action=='ISOLATE')
                except (ValueError,RuntimeError) as ex:
                    self.report({'WARNING'},str(ex));return {'RUNNING_MODAL'}
            else:
                selected=set(context.selected_objects)
                for obj in context.view_layer.objects:
                    if not self.accepts(obj):continue
                    if (obj in selected) == (action=='HIDE'):
                        # A legacy detached fragment may record its owner only
                        # in this marker. Object Isolate must not erase it.
                        if obj.get(blockedit.HIDDEN) is None:obj[blockedit.HIDDEN]=''
                        obj.hide_set(True)
            self.selected_hit=None;self.hover_lines=[];self.selected_lines=[];self.hover_fill=[];self.clear_selection()
            blockgrid.touch();self.visibility(context);self.rebuild_dim(context);self.selection_visuals(context);self.status()
            bpy.ops.ed.undo_push(message='Hide/Reveal Brushes')
            return {'RUNNING_MODAL'}
        if action == 'DELETE':
            from . import blocktransaction
            upm=context.scene.hammerless.units_per_meter
            try:
                deleted=(blocktransaction.delete_brushes(context,self.selections,self.accepts,upm) if owner else
                    blocktransaction.delete_objects(context,[o for o in context.selected_objects if self.accepts(o)],upm))
            except (ValueError,RuntimeError) as ex:
                self.report({'WARNING'},str(ex));return {'RUNNING_MODAL'}
            if self.owner_name in deleted and self.owner() is None:
                blocksession.bind_owner(self,None);self.subtract=False
            self.clear_selection();self.hover_lines=[];self.hover_fill=[];self.hover_points=[]
            self.visibility(context);self.rebuild_dim(context);self.selection_visuals(context);self.status()
            bpy.ops.ed.undo_push(message='Delete Brushes' if owner else 'Delete Shapes')
            return {'RUNNING_MODAL'}
        if event.type in ('MOUSEMOVE','LEFTMOUSE'):
            xy = (event.mouse_region_x, event.mouse_region_y)
            origin = view3d_utils.region_2d_to_origin_3d(context.region, context.region_data, xy)
            direction = view3d_utils.region_2d_to_vector_3d(context.region, context.region_data, xy)
            hit, _loc, _n, _face, obj, _matrix = blockgrid.cast(context, context.evaluated_depsgraph_get(), origin, direction,
                'CUTTER' if self.subtract else 'SOLID', self.accepts)
            self.hover_lines = []; self.hover_fill=[];self.hover_points=[]
            component_points = None; brush_index=None
            if hit:
                matrix = obj.matrix_world
                if not owner or self.component=='SIDE':
                    obj.data.calc_loop_triangles()
                    self.hover_fill=[tuple(matrix @ obj.data.vertices[i].co) for tri in obj.data.loop_triangles
                        if not owner or tri.polygon_index==_face for i in tri.vertices]
                if owner and 0 <= _face < len(obj.data.polygons):
                    verts = [matrix @ obj.data.vertices[i].co for i in obj.data.polygons[_face].vertices]
                    pairs = [(v, verts[(i+1)%len(verts)]) for i,v in enumerate(verts)]
                    def pixel_distance(point):
                        projected=view3d_utils.location_3d_to_region_2d(context.region,context.region_data,point)
                        return (projected-Vector(xy)).length if projected is not None else float('inf')
                    if self.component == 'CORNER':
                        at = min(verts, key=pixel_distance)
                        if pixel_distance(at)>drawbrush.SNAP_PIXELS: hit=False
                        component_points = [tuple(at)]
                        if hit:self.hover_points=list(component_points)
                        size = .04
                        self.hover_lines = [tuple(at + axis*sign*size) for axis in (Vector((1,0,0)),Vector((0,1,0)),Vector((0,0,1))) for sign in (-1,1)]
                    elif self.component == 'EDGE':
                        def distance(pair):
                            a,b = pair; ab=b-a
                            t=max(0,min(1,(_loc-a).dot(ab)/max(ab.length_squared,1e-15)))
                            return pixel_distance(a+ab*t)
                        pair=min(pairs,key=distance)
                        if distance(pair)>drawbrush.SNAP_PIXELS: hit=False
                        component_points = [tuple(v) for v in pair]
                        self.hover_lines = list(component_points)
                    elif self.component == 'BRUSH':
                        parts,_recs=blockcut.read(obj,context.scene.hammerless.units_per_meter)
                        upm=context.scene.hammerless.units_per_meter
                        found=blockedit.find_piece(parts,Vector(_n),Vector(_loc).dot(Vector(_n))*upm,Vector(_loc)*upm)
                        if found:
                            brush_index=found[0]
                            self.hover_lines = [tuple(v) for v in blockedit.edges([parts[found[0]][2]],upm)]
                            self.hover_fill = piece_fill(parts[found[0]][2],upm)
                        else:hit=False
                    else: self.hover_lines = [tuple(v) for pair in pairs for v in pair]
                else:
                    self.hover_lines = [tuple(matrix @ obj.data.vertices[i].co) for edge in obj.data.edges for i in edge.vertices]
            if not hit: self.hover_lines=[];self.hover_fill=[]
            self.area.tag_redraw()
            if event.type == 'LEFTMOUSE' and event.value == 'PRESS':
                # Empty-space drag boxes; Shift/Ctrl also allow starting a box
                # over geometry. A plain component drag keeps moving it.
                if not (owner and hit and not event.shift and not event.ctrl):
                    self.box_drag=dict(start=xy,end=xy,moved=False,
                        mode='SUBTRACT' if event.ctrl else 'ADD' if event.shift else 'REPLACE',
                        selections=list(self.selections),sources=dict(getattr(self,'selection_sources',{})),
                        objects=[blocksession.identity(o) for o in context.selected_objects],
                        active=blocksession.identity(context.view_layer.objects.active))
                if not owner and not event.shift:
                    if not event.ctrl:
                        for item in context.selected_objects: item.select_set(False)
                if owner:
                    if not event.shift and not event.ctrl: self.clear_selection()
                    if hit:
                        parts,_records=blockcut.read(obj,context.scene.hammerless.units_per_meter)
                        found=blockedit.find_piece(parts,Vector(_n),Vector(_loc).dot(Vector(_n))*context.scene.hammerless.units_per_meter,Vector(_loc)*context.scene.hammerless.units_per_meter)
                        source_index=found[0] if found else None
                        key=(obj.name,self.component,tuple(sorted(component_points)) if component_points else brush_index if self.component=='BRUSH' else _face)
                        selected=dict(key=key,source_index=source_index,hit=(obj.name,tuple(_loc),tuple(_n)),
                                points=component_points,face=_face,mouse=(event.mouse_x,event.mouse_y),
                                point_epsilon=.9*blockcut.SNAP/context.scene.hammerless.units_per_meter,
                                lines=list(self.hover_lines),fill=list(self.hover_fill))
                        old=next((item for item in self.selections if blockselect.equivalent(item,selected)),None)
                        if old is not None and (event.shift or event.ctrl): self.selections.remove(old)
                        elif old is None and not event.ctrl:self.selections.append(selected)
                    self.remember_selection(context);self.choose_primary()
                    self.drag_start=(event.mouse_x,event.mouse_y) if hit and not event.shift and not event.ctrl else None
                elif hit:
                    obj.select_set(False if event.ctrl else not obj.select_get() if event.shift else True)
                    context.view_layer.objects.active = obj
                self.selection_visuals(context)
                self.status()
                return {'RUNNING_MODAL'}
        # Keep Blender's native Edit Mode and object operations out of this modal scope.
        return {'RUNNING_MODAL'}

class VIEW3D_OT_hammerless_shape_workspace(bpy.types.Operator):
    """Button adapter: Blender recognizes view3d operators for Assign Shortcut.

    Keep the original modal operator as the single workspace implementation and
    preserve existing Quick Favorites, scripts and user keymaps that call it.
    """
    bl_idname = 'view3d.hammerless_shape_workspace'
    bl_label = 'Shape Workspace'
    bl_description = HL_OT_shape_workspace.bl_description
    bl_options = {'INTERNAL'}  # The original command already appears in F3 search.

    @classmethod
    def poll(cls, context):
        return HL_OT_shape_workspace.poll(context)

    def execute(self, context):
        region = next((r for r in context.area.regions if r.type == 'WINDOW'), None)
        if region is None:
            return {'CANCELLED'}
        with context.temp_override(region=region):
            result = bpy.ops.hammerless.shape_workspace('INVOKE_DEFAULT')
        # The child owns its modal handler. This launcher must not remain modal.
        return {'FINISHED'} if 'RUNNING_MODAL' in result else {'CANCELLED'}


CLASSES = (HL_OT_shape_action, HL_MT_shape_context, HL_OT_shape_workspace,
           VIEW3D_OT_hammerless_shape_workspace)
