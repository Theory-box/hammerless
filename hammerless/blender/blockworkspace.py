"""Selection-first blockout workspace. Blender stays in Object Mode throughout."""
import time
from types import SimpleNamespace
from mathutils import Vector
import bpy
import blf
import gpu
from gpu_extras.batch import batch_for_shader
from bpy_extras import view3d_utils
from . import blockgrid, blockcut

active = None
menu_draws = 0
overlay_error = None

def capture_overlay(fn):
    def guarded():
        global overlay_error
        try: fn()
        except Exception as ex: overlay_error=repr(ex)
    return guarded
BINDINGS = {('D', False): 'DRAW', ('D', True): 'DUPLICATE', ('G', False): 'MOVE',
            ('R', False): 'ROTATE', ('S', False): 'SCALE', ('ESC', False): 'EXIT',
            ('TAB', False): 'EDIT', ('E', False): 'EXTRUDE', ('B', False): 'BEVEL',
            ('C', False): 'CUT', ('H', False): 'HIDE', ('H', True): 'ISOLATE', ('O', True): 'HOLLOW', ('X', False): 'DELETE'}


def in_scope(obj, owner, subtract=False):
    if obj is None or owner is None: return False
    if blockgrid.is_cutter(owner): return obj == owner
    return (blockgrid.is_cutter(obj) and obj.get(blockcut.SCOPE) == 'LOCAL'
            and obj.get(blockcut.OWNER) == owner) if subtract else obj == owner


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
    copies = {}
    for obj in originals:
        new = obj.copy(); new.data = obj.data.copy()
        src = blockcut.source(obj)
        if src is not None: new[blockcut.UNCUT] = src.copy()
        for collection in obj.users_collection or [context.collection]: collection.objects.link(new)
        new.hide_set(obj.hide_get())
        copies[obj] = new
    for obj, new in copies.items():
        if obj.parent in copies:
            new.parent = copies[obj.parent]
        if obj.get('hl_hidden_owner') in copies:
            new['hl_hidden_owner']=copies[obj.get('hl_hidden_owner')]
        if obj.get(blockcut.OWNER) in copies:
            new[blockcut.OWNER] = copies[obj.get(blockcut.OWNER)]
    for obj in context.selected_objects: obj.select_set(False)
    for obj in selected: copies[obj].select_set(True)
    if selected: context.view_layer.objects.active = copies[selected[-1]]
    blockgrid.touch()
    return [copies[o] for o in selected]


class HL_OT_shape_action(bpy.types.Operator):
    bl_idname = 'hammerless.shape_action'
    bl_label = 'Blockout Action'
    action: bpy.props.StringProperty()
    def execute(self, context):
        if active is None: return {'CANCELLED'}
        active.pending = self.action
        return {'FINISHED'}


class HL_MT_shape_context(bpy.types.Menu):
    bl_idname = 'HL_MT_shape_context'
    bl_label = 'Blockout Actions'
    def draw(self, context):
        global menu_draws
        menu_draws += 1
        actions = [('Draw — D', 'DRAW'), ('Toggle Add / Subtract — Ctrl', 'TOGGLE'),
                   ('Leave Edit Mode' if active and active.owner() else 'Edit Selected — Tab', 'EDIT'),
                   ('Move — G', 'MOVE'), ('Duplicate — Shift+D', 'DUPLICATE')]
        if active and active.owner():
            actions += [('Extrude — E', 'EXTRUDE'), ('Bevel — B', 'BEVEL'), ('Cut — C', 'CUT'), ('Hollow - Shift+O', 'HOLLOW')]
        else: actions += [('Rotate — R', 'ROTATE'), ('Scale — S', 'SCALE')]
        actions += [('Hide - H','HIDE'),('Reveal - Alt+H','REVEAL'),('Isolate - Shift+H','ISOLATE')]
        actions += [('Delete Whole Brush - X' if active and active.owner() else 'Delete Selected - X', 'DELETE'), ('Leave Workspace', 'LEAVE')]
        for title, action in actions:
            self.layout.operator('hammerless.shape_action', text=title).action = action


@capture_overlay
def draw_badge():
    if active is None or bpy.context.area != active.area: return
    from . import drawbrush
    op = drawbrush._draw['op']
    owner = active.owner()
    name=(owner.name[:24]+'...' if len(owner.name)>24 else owner.name) if owner else ''
    scope = 'EDIT · ' + name if owner else 'SHAPE'
    mode = 'SUBTRACT' if active.subtract else 'ADD'
    tool = 'PREVIEW '+active.transform.label if active.transform else op.tool if op else 'SELECT'
    if op and getattr(op,'constraint_axis',None): tool += ' ['+op.constraint_axis+'] '+getattr(op,'constraint_value','')
    if op and op.tool == 'DRAW': tool += ' · ' + op.shape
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

    hint = 'D Draw | G Move | R Rotate | S Scale | Shift+D Duplicate | Tab Edit | Ctrl Add/Sub | H Hide | Shift+H Isolate | Alt+H Reveal'
    if owner: hint='1 Vertex  2 Edge  3 Face  4 Brush | G Move | E Extrude | B Bevel | Shift+O Hollow | D Draw | Ctrl Add/Sub | H Hide | Shift+H Isolate | Alt+H Reveal'
    if op:
        hint='X/Y/Z Axis | Type distance | Ctrl Snap | Shift Free | Enter/Click Confirm | Esc Cancel'
        if op.tool in ('BEVEL','HOLLOW'):hint='Move mouse: thickness | Shift: off grid | Click: confirm | Esc: cancel'
        if op.tool=='DRAW':
            hint='  '.join(str(i+1)+' '+drawbrush.bs.NAMES[key] for i,key in enumerate(op._shapes()))+' | Ctrl Add/Sub | Shift Free | Esc Back'
    elif active.transform: hint='X/Y/Z Axis | Type a value | Ctrl Snap | Shift Free | Enter Confirm | Esc Cancel'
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
        shader = gpu.shader.from_builtin('UNIFORM_COLOR')
        gpu.state.blend_set('ALPHA'); gpu.state.depth_test_set('LESS_EQUAL'); gpu.state.depth_mask_set(False)
        shader.bind()
        if active.dim_batch is not None:
            shader.uniform_float('color', (0, 0, 0, .45))
            active.dim_batch.draw(shader)
        if active.owner():
            if active.component=='CORNER' and active.edit_points:
                gpu.state.point_size_set(5)
                shader.uniform_float('color',(.08,.08,.08,1))
                batch_for_shader(shader,'POINTS',{'pos':active.edit_points}).draw(shader)
            elif active.component=='EDGE' and active.edit_edges:
                gpu.state.line_width_set(1.5)
                shader.uniform_float('color',(.025,.025,.025,1))
                batch_for_shader(shader,'LINES',{'pos':active.edit_edges}).draw(shader)
        points=active.hover_points or (active.selected_component if active.selected_hit and active.component=='CORNER' else [])
        if active.owner() and active.component=='CORNER' and points:
            gpu.state.point_size_set(8)
            shader.uniform_float('color',(1,.55,.1,1))
            batch_for_shader(shader,'POINTS',{'pos':points}).draw(shader)
        fill=active.hover_fill or active.selected_fill
        if fill and not active.child and not active.transform:
            shader.uniform_float('color',(1,.55,.12,.28))
            batch_for_shader(shader,'TRIS',{'pos':fill}).draw(shader)
        lines = active.transform.lines if active.transform else active.hover_lines or active.selected_lines
        if lines:
            gpu.state.depth_test_set('NONE'); gpu.state.line_width_set(2)
            shader.uniform_float('color', (.3,1,.45,1) if active.transform else (1,.75,.15,1))
            batch_for_shader(shader, 'LINES', {'pos': lines}).draw(shader)
        from . import drawbrush
        from .blocktransform import AXES
        child=drawbrush._draw['op']
        axis=active.transform.axis if active.transform else getattr(child,'constraint_axis',None)
        anchor=active.transform.pivot if active.transform else child.ed['loc'] if child and child.ed else None
        if axis and anchor is not None:
            direction=AXES[axis]*1000/bpy.context.scene.hammerless.units_per_meter
            gpu.state.depth_test_set('NONE')
            shader.uniform_float('color',{'X':(1,.2,.2,.85),'Y':(.2,1,.2,.85),'Z':(.25,.5,1,.85)}[axis])
            batch_for_shader(shader,'LINES',{'pos':[tuple(anchor-direction),tuple(anchor+direction)]}).draw(shader)
    finally:
        gpu.state.point_size_set(1); gpu.state.line_width_set(1); gpu.state.depth_test_set('NONE')
        gpu.state.depth_mask_set(True); gpu.state.blend_set('NONE')


class HL_OT_shape_workspace(bpy.types.Operator):
    bl_idname = 'hammerless.shape_workspace'
    bl_label = 'Shape Workspace (Experimental)'
    bl_description = 'Select shapes; Tab edits one object; D draws; tap Ctrl switches solids and cutters'

    @classmethod
    def poll(cls, context):
        return context.area and context.area.type == 'VIEW_3D' and context.mode == 'OBJECT'

    def owner(self):
        return bpy.data.objects.get(self.owner_name) if self.owner_name else None

    def accepts(self, obj):
        owner = self.owner()
        if owner: return in_scope(obj, owner, self.subtract)
        return blockgrid.is_cutter(obj) if self.subtract else blockgrid.is_blockout(obj) and not blockgrid.is_cutter(obj)

    def visibility(self, context):
        for obj in context.view_layer.objects:
            if blockgrid.is_cutter(obj):
                visible = self.accepts(obj) and obj.get('hl_hidden_brush') is None
                if obj.hide_get() == visible: obj.hide_set(not visible)

    def rebuild_dim(self, context):
        self.dim_batch = None
        self.edit_points=[]; self.edit_edges=[];self.hover_points=[]
        owner = self.owner()
        if not owner: return
        for obj in context.view_layer.objects:
            if self.accepts(obj) and obj.visible_get():
                matrix=obj.matrix_world
                self.edit_points.extend(tuple(matrix @ v.co) for v in obj.data.vertices)
                self.edit_edges.extend(tuple(matrix @ obj.data.vertices[i].co) for e in obj.data.edges for i in e.vertices)
        points = []
        for obj in context.view_layer.objects:
            if not blockgrid.is_blockout(obj) or blockgrid.is_cutter(obj) or obj == owner or not obj.visible_get(): continue
            mesh = obj.data; mesh.calc_loop_triangles(); matrix = obj.matrix_world
            points.extend(tuple(matrix @ mesh.vertices[i].co) for tri in mesh.loop_triangles for i in tri.vertices)
        if points:
            self.dim_batch = batch_for_shader(gpu.shader.from_builtin('UNIFORM_COLOR'), 'TRIS', {'pos':points})

    def invoke(self, context, event):
        global active, overlay_error
        overlay_error=None
        from . import drawbrush
        if active is not None or drawbrush._draw['op'] is not None:
            self.report({'WARNING'}, 'Leave the current blockout tool first'); return {'CANCELLED'}
        active = self
        self.space = context.space_data
        self.gizmo_before = {key:getattr(self.space,key) for key in ('show_gizmo_tool','show_gizmo_object_translate',
            'show_gizmo_object_rotate','show_gizmo_object_scale') if hasattr(self.space,key)}
        for key in self.gizmo_before: setattr(self.space,key,False)
        self.area = context.area; self.pending = None; self.child = False
        self.transform = None; self.drag_start = None
        self.owner_name = ''; self.subtract = False; self.component = 'CORNER'
        self.ctrl_down = None; self.hover_lines = []; self.dim_batch = None
        self.selected_hit = None; self.selected_mouse = None; self.selected_lines = []; self.selected_face = -1; self.selected_component = None
        self.edit_points=[]; self.edit_edges=[]; self.hover_fill=[]; self.selected_fill=[];self.hover_points=[]
        self.visibility_before = {o.name: o.hide_get() for o in context.view_layer.objects if blockgrid.is_cutter(o)}
        self.timer = context.window_manager.event_timer_add(.1, window=context.window)
        self.badge = bpy.types.SpaceView3D.draw_handler_add(draw_badge, (), 'WINDOW', 'POST_PIXEL')
        self.overlay = bpy.types.SpaceView3D.draw_handler_add(draw_scope, (), 'WINDOW', 'POST_VIEW')
        context.window_manager.modal_handler_add(self)
        blockgrid.watch(True); blockgrid.rebuild(context)
        bpy.ops.ed.undo_push(message='Shape Workspace')
        self.visibility(context); self.status()
        return {'RUNNING_MODAL'}

    def status(self):
        owner = self.owner()
        scope = 'EDIT ' + owner.name if owner else 'SHAPE'
        help_text = '1 vertex / 2 edge / 3 face / 4 brush · G move · E extrude · B bevel' if owner else 'G/R/S transform · Shift+D duplicate'
        self.area.header_text_set(None)
        bpy.context.workspace.status_text_set(f'{scope} · {"SUBTRACT" if self.subtract else "ADD"} · SELECT | D draw · Tab scope · Ctrl toggle · {help_text} · Right click menu')
        self.area.tag_redraw()

    def finish(self, context):
        global active
        active = None
        self.transform = None
        try:
            for key,value in self.gizmo_before.items(): setattr(self.space,key,value)
        except ReferenceError: pass
        blockgrid.watch(False)
        context.window_manager.event_timer_remove(self.timer)
        for handle in (self.badge, self.overlay): bpy.types.SpaceView3D.draw_handler_remove(handle, 'WINDOW')
        for obj in context.view_layer.objects:
            if blockgrid.is_cutter(obj): obj.hide_set(True if obj.get('hl_hidden_brush') is not None else self.visibility_before.get(obj.name, True))
        self.area.header_text_set(None); context.workspace.status_text_set(None); self.area.tag_redraw()
        return {'CANCELLED'}

    def cancel(self, context): self.finish(context)

    def switch_scope(self, context):
        if self.owner(): self.owner_name = ''; self.subtract = False
        else:
            obj = context.view_layer.objects.active
            if obj is None or not (blockgrid.is_blockout(obj) or blockgrid.is_cutter(obj)):
                self.report({'INFO'}, 'Select a shape or cutter first'); return
            self.owner_name = obj.name; self.subtract = blockgrid.is_cutter(obj)
        self.hover_lines = []; self.selected_lines = []; self.selected_hit = None
        self.hover_fill=[]; self.selected_fill=[]
        self.visibility(context); self.rebuild_dim(context); self.status()

    def begin_transform(self, context, event, kind, duplicate=False):
        from .blocktransform import TransformSession
        objects=[o for o in context.selected_objects if self.accepts(o)]
        self.transform=TransformSession(objects,kind,context.scene.hammerless.units_per_meter,
            context.scene.hl_blockout.grid,(event.mouse_region_x,event.mouse_region_y),duplicate)
        point=view3d_utils.location_3d_to_region_2d(context.region,context.region_data,self.transform.pivot)
        if point is not None: self.transform.pivot_screen=point
        self.update_transform(context,event)

    def update_transform(self, context, event):
        xy=(event.mouse_region_x,event.mouse_region_y)
        origin=view3d_utils.region_2d_to_origin_3d(context.region,context.region_data,xy)
        direction=view3d_utils.region_2d_to_vector_3d(context.region,context.region_data,xy)
        self.transform.update(origin,direction,xy,event.shift)
        if event.ctrl and self.transform.kind=='MOVE' and not self.transform.numeric:
            excluded=set(self.transform.objects)
            for obj in self.transform.objects: excluded.update(obj.children_recursive)
            hit,location,_normal,_face,obj,matrix=blockgrid.cast(context,context.evaluated_depsgraph_get(),origin,direction,
                'SOLID',lambda o:o not in excluded)
            if hit:
                closest=None
                indices=obj.data.polygons[_face].vertices if 0 <= _face < len(obj.data.polygons) else ()
                for index in indices:
                    world=matrix @ obj.data.vertices[index].co
                    pixel=view3d_utils.location_3d_to_region_2d(context.region,context.region_data,world)
                    if pixel is not None:
                        distance=(pixel-Vector(xy)).length
                        if distance<12 and (closest is None or distance<closest[0]): closest=(distance,world)
                self.transform.snap_to(closest[1] if closest else location)
        text=self.transform.error or self.transform.label
        self.area.header_text_set(None)
        context.workspace.status_text_set(text+' | X/Y/Z axis | type value | Ctrl surface snap | Shift unsnapped | Enter/click confirm | Esc cancel')
        self.area.tag_redraw()

    def transform_event(self, context, event):
        if event.value=='PRESS':
            if event.type=='Z' and (event.ctrl or event.oskey):
                self.transform=None;self.status();return {'RUNNING_MODAL'}
            if event.type in ('ESC','RIGHTMOUSE'):
                self.transform=None;self.status();return {'RUNNING_MODAL'}
            if event.type in ('RET','NUMPAD_ENTER','LEFTMOUSE'):
                if self.transform.error:
                    self.report({'WARNING'},self.transform.error);return {'RUNNING_MODAL'}
                self.transform.commit(context,duplicate_objects)
                self.transform=None;self.selected_lines=[];self.hover_lines=[]
                bpy.ops.ed.undo_push(message='Transform Shapes')
                self.rebuild_dim(context);self.status();return {'RUNNING_MODAL'}
            if not event.ctrl and not event.alt and not event.oskey and self.transform.input(event):
                self.update_transform(context,event);return {'RUNNING_MODAL'}
        if event.type=='MOUSEMOVE' or event.type in ('LEFT_SHIFT','RIGHT_SHIFT','LEFT_CTRL','RIGHT_CTRL'):
            self.update_transform(context,event)
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        try:
            return self._modal(context, event)
        except Exception as ex:
            from . import drawbrush
            if drawbrush._draw['op'] is not None:
                drawbrush._draw['op']._end(context)
            self.finish(context)
            self.report({'ERROR'}, str(ex))
            return {'CANCELLED'}

    def _modal(self, context, event):
        from . import drawbrush, blockedit
        if context.mode != 'OBJECT': return self.finish(context)
        if self.child:
            if drawbrush._draw['op'] is not None:
                return {'PASS_THROUGH'} if event.type in drawbrush.NAVIGATION or context.region is None or context.region.type != 'WINDOW' else {'RUNNING_MODAL'}
            self.child = False; self.selected_lines = []; self.selected_hit = None
            self.hover_fill=[]; self.selected_fill=[]
            self.visibility(context); self.rebuild_dim(context); self.status()
            return {'RUNNING_MODAL'}
        if context.area != self.area or context.region is None or context.region.type != 'WINDOW': return {'PASS_THROUGH'}
        if event.type == 'TIMER' and blockgrid.dirty():
            blockgrid.rebuild(context); self.area.tag_redraw()
        if self.transform is not None:
            return self.transform_event(context,event)
        if self.owner_name and self.owner() is None:
            self.owner_name = ''; self.subtract = False; self.dim_batch = None; self.status()
        if event.value == 'PRESS' and event.type not in ('LEFT_CTRL','RIGHT_CTRL'): self.ctrl_down=None
        if event.type == 'Z' and (event.ctrl or event.oskey):
            if event.value == 'PRESS':
                try: (bpy.ops.ed.redo if event.shift else bpy.ops.ed.undo)()
                except RuntimeError as ex: self.report({'INFO'}, str(ex))
                self.selected_hit = None; self.selected_lines = []; self.hover_lines = []
                self.hover_fill=[];self.selected_fill=[]
                self.visibility(context); self.rebuild_dim(context); self.status()
            return {'RUNNING_MODAL'}
        action, self.pending = self.pending, None
        if event.type=='H' and event.alt and not event.ctrl and not event.shift and not event.oskey and event.value=='PRESS': action='REVEAL'
        drag = False
        if event.type == 'LEFTMOUSE' and event.value == 'RELEASE':
            self.drag_start = None
            return {'RUNNING_MODAL'}
        if self.drag_start and event.type == 'MOUSEMOVE':
            if (Vector((event.mouse_x,event.mouse_y))-Vector(self.drag_start)).length > 5:
                action='MOVE'; drag=True; self.drag_start=None
        if event.type in drawbrush.NAVIGATION:
            self.drag_start=None
            return {'PASS_THROUGH'}
        if event.type in ('LEFT_CTRL', 'RIGHT_CTRL'):
            if event.value == 'PRESS': self.ctrl_down = (time.monotonic(), event.mouse_x, event.mouse_y)
            elif event.value == 'RELEASE' and self.ctrl_down:
                when, x, y = self.ctrl_down; self.ctrl_down = None
                if time.monotonic()-when < .5 and abs(x-event.mouse_x)+abs(y-event.mouse_y) < 12: action = 'TOGGLE'
        elif event.value == 'PRESS' and event.type not in ('MOUSEMOVE','TIMER'): self.ctrl_down = None
        if event.value == 'PRESS' and not event.ctrl and not event.alt and not event.oskey:
            action = action or BINDINGS.get((event.type, event.shift))
            if event.type == 'RIGHTMOUSE':
                bpy.ops.wm.call_menu(name='HL_MT_shape_context'); return {'RUNNING_MODAL'}
            if event.type in ('ONE','TWO','THREE','FOUR') and self.owner():
                self.component = ('CORNER','EDGE','SIDE','BRUSH')[('ONE','TWO','THREE','FOUR').index(event.type)]
                self.selected_hit = None; self.selected_lines = []; self.hover_lines = []
                self.hover_fill=[];self.selected_fill=[]
                self.status(); return {'RUNNING_MODAL'}
        if action == 'LEAVE': return self.finish(context)
        if action == 'EXIT':
            if self.owner(): self.switch_scope(context); return {'RUNNING_MODAL'}
            return self.finish(context)
        if action == 'EDIT': self.switch_scope(context); return {'RUNNING_MODAL'}
        if action == 'TOGGLE':
            if not self.owner() or not blockgrid.is_cutter(self.owner()): self.subtract = not self.subtract
            self.selected_hit = None; self.selected_lines = []; self.hover_lines = []
            if not self.owner():
                for obj in list(context.selected_objects):
                    if not self.accepts(obj): obj.select_set(False)
            self.visibility(context); self.rebuild_dim(context); self.status(); return {'RUNNING_MODAL'}
        owner = self.owner()
        if action in ('DRAW','CUTTER'):
            subtract = self.subtract or action == 'CUTTER'
            if owner and blockgrid.is_cutter(owner): subtract = False
            bpy.ops.hammerless.draw_brush('INVOKE_DEFAULT', mode='CARVE' if subtract else 'ADD',
                workspace_draw=True, workspace_scope=owner.name if owner else '')
            self.child = drawbrush._draw['op'] is not None
            self.visibility(context)
            return {'RUNNING_MODAL'}
        edit_actions = {'MOVE':'MOVE','EXTRUDE':'EXTRUDE','BEVEL':'BEVEL','CUT':'CUT','HOLLOW':'HOLLOW','DUPLICATE':'DUP'}
        if owner and action in edit_actions:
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
                child._edit_hover(context, picked, True)
                if child.hot is not None: child._edit_begin(context)
                child._status(context)
            return {'RUNNING_MODAL'}
        if action in ('MOVE','ROTATE','SCALE','DUPLICATE'):
            if owner:
                self.report({'INFO'}, 'Use Shape Mode for object rotation and scaling')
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
                    only=[o for o in context.view_layer.objects if o==owner or o.get('hl_hidden_owner')==owner
                        or o.get(blockcut.OWNER)==owner]
                blockedit.show_all(context,upm,only)
            elif owner:
                if self.selected_hit is None:
                    self.report({'INFO'},'Select a brush first');return {'RUNNING_MODAL'}
                name,loc,normal=self.selected_hit;target=bpy.data.objects.get(name)
                if target is None: return {'RUNNING_MODAL'}
                parts,_records=blockcut.read(target,upm)
                found=blockedit.find_piece(parts,Vector(normal),Vector(loc).dot(Vector(normal))*upm,Vector(loc)*upm)
                if found is None:
                    self.report({'INFO'},'Pick a source face, or switch to its cutter');return {'RUNNING_MODAL'}
                indices=[found[0]] if action=='HIDE' else [i for i in range(len(parts)) if i!=found[0]]
                if action=='ISOLATE':
                    for other in context.view_layer.objects:
                        if other!=target and self.accepts(other):
                            other[blockedit.HIDDEN]='';other.hide_set(True)
                blockedit.hide_parts(target,indices,upm)
            else:
                selected=set(context.selected_objects)
                for obj in context.view_layer.objects:
                    if not self.accepts(obj):continue
                    if (obj in selected) == (action=='HIDE'):
                        obj[blockedit.HIDDEN]='';obj.hide_set(True)
            self.selected_hit=None;self.hover_lines=[];self.selected_lines=[];self.hover_fill=[];self.selected_fill=[]
            blockgrid.touch();self.visibility(context);self.rebuild_dim(context);self.status()
            bpy.ops.ed.undo_push(message='Hide/Reveal Brushes')
            return {'RUNNING_MODAL'}
        if action == 'DELETE':
            if owner:
                if self.selected_hit is None:
                    self.report({'INFO'}, 'Select a brush to delete first')
                    return {'RUNNING_MODAL'}
                name, loc, normal = self.selected_hit
                target = bpy.data.objects.get(name)
                if target is None or not self.accepts(target): return {'RUNNING_MODAL'}
                parts, recs = blockcut.read(target, context.scene.hammerless.units_per_meter)
                upm = context.scene.hammerless.units_per_meter
                found = blockedit.find_piece(parts, Vector(normal), Vector(loc).dot(Vector(normal))*upm, Vector(loc)*upm)
                if found is None:
                    self.report({'INFO'}, 'Select a source brush face, or switch to its cutter')
                    return {'RUNNING_MODAL'}
                remain = [raw for i, (_s,_c,raw) in enumerate(parts) if i != found[0]]
                if remain: blockedit.write(target, remain, recs, upm)
                else:
                    for cutter in owned_dependents(context,target): bpy.data.objects.remove(cutter,do_unlink=True)
                    bpy.data.objects.remove(target,do_unlink=True)
                    if name == self.owner_name: self.owner_name = ''; self.subtract = False
                    blockcut.sync(context)
                self.selected_hit = None; self.selected_lines = []; self.hover_lines = []
                self.hover_fill=[];self.selected_fill=[]
                self.rebuild_dim(context); self.status()
                bpy.ops.ed.undo_push(message='Delete Brush')
            else:
                objects = [o for o in context.selected_objects if self.accepts(o)]
                for obj in list(objects):
                    for cutter in owned_dependents(context,obj):
                        if cutter not in objects: objects.append(cutter)
                for obj in objects: bpy.data.objects.remove(obj, do_unlink=True)
                blockcut.sync(context); bpy.ops.ed.undo_push(message='Delete Shapes')
            return {'RUNNING_MODAL'}
        if event.type in ('MOUSEMOVE','LEFTMOUSE'):
            xy = (event.mouse_region_x, event.mouse_region_y)
            origin = view3d_utils.region_2d_to_origin_3d(context.region, context.region_data, xy)
            direction = view3d_utils.region_2d_to_vector_3d(context.region, context.region_data, xy)
            hit, _loc, _n, _face, obj, _matrix = blockgrid.cast(context, context.evaluated_depsgraph_get(), origin, direction,
                'CUTTER' if self.subtract else 'SOLID', self.accepts)
            self.hover_lines = []; self.hover_fill=[];self.hover_points=[]
            component_points = None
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
                        if found: self.hover_lines = [tuple(v) for v in blockedit.edges([parts[found[0]][2]],upm)]
                    else: self.hover_lines = [tuple(v) for pair in pairs for v in pair]
                else:
                    self.hover_lines = [tuple(matrix @ obj.data.vertices[i].co) for edge in obj.data.edges for i in edge.vertices]
            if not hit: self.hover_lines=[];self.hover_fill=[]
            self.area.tag_redraw()
            if event.type == 'LEFTMOUSE' and event.value == 'PRESS':
                if not owner and not event.shift:
                    for item in context.selected_objects: item.select_set(False)
                self.selected_hit = (obj.name, tuple(_loc), tuple(_n)) if hit else None
                self.selected_component = component_points if hit else None
                self.selected_face = _face if hit else -1
                self.selected_mouse = (event.mouse_x,event.mouse_y)
                self.selected_lines = list(self.hover_lines)
                self.selected_fill = list(self.hover_fill)
                self.drag_start = (event.mouse_x,event.mouse_y) if hit and owner else None
                if hit and not owner:
                    obj.select_set(not obj.select_get() if event.shift else True)
                    context.view_layer.objects.active = obj
                return {'RUNNING_MODAL'}
        # Keep Blender's native Edit Mode and object operations out of this modal scope.
        return {'RUNNING_MODAL'}

CLASSES = (HL_OT_shape_action, HL_MT_shape_context, HL_OT_shape_workspace)
