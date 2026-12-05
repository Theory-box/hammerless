"""Hammerless object transforms: grid-aware ghost previews, one atomic commit.
No Blender transform operators or live geometry mutation during mouse movement.
"""
import math
from mathutils import Matrix, Vector
from mathutils.geometry import intersect_line_plane
from . import blockcut, blockgrid

AXES = {'X': Vector((1,0,0)), 'Y': Vector((0,1,0)), 'Z': Vector((0,0,1))}
DIGITS = dict(zip(('ZERO','ONE','TWO','THREE','FOUR','FIVE','SIX','SEVEN','EIGHT','NINE'), '0123456789'))

def roots(objects):
    selected = set(objects)
    result = []
    for obj in objects:
        parent = obj.parent
        while parent is not None and parent not in selected: parent = parent.parent
        if parent is None: result.append(obj)
    return result


def _bake_residual(obj, residual, children):
    """Keep an affine preview when Blender's object TRS loses its shear.

    The residual belongs in private result/source geometry, not in unrelated
    linked users. Direct children retain the full affine parent relationship;
    their cutters and hidden fragments keep both their owners and exact motion.
    GeometryTransaction pins the old meshes until the following recut succeeds.
    """
    identity = Matrix.Identity(4)
    if max(abs(residual[i][j]-identity[i][j]) for i in range(4) for j in range(4)) <= 1e-6:
        return
    source = blockcut.source(obj)
    protected = source is not None and blockcut.protected(obj)
    for original, is_source in ((obj.data, False), (source, True)):
        if original is None:
            continue
        mesh = original.copy()
        mesh.use_fake_user = False
        mesh.transform(residual, shape_keys=True)
        mesh.update()
        if is_source:
            obj[blockcut.UNCUT] = mesh
        else:
            obj.data = mesh
    if source is not None and not protected:
        obj[blockcut.STAMP] = blockcut.fingerprint(obj)
    for child, parent_inverse in children.items():
        child.matrix_parent_inverse = residual @ parent_inverse


class TransformSession:
    def __init__(self, objects, kind, upm, grid, mouse, duplicate=False):
        self.objects = roots(objects)
        self.kind = kind; self.upm = upm; self.grid = max(grid,1)
        self.duplicate = duplicate; self.mouse = Vector(mouse)
        self.axis = None; self.numeric = ''; self.error = ''; self.label = kind
        self.matrix = Matrix.Identity(4)
        # Names remain editable in the Outliner while this preview is running.
        self.original = {o: o.matrix_world.copy() for o in self.objects}
        bounds = [blockcut.box(o,blockcut.source(o)) for o in self.objects]
        bounds = [b for b in bounds if b is not None]
        self.lo = Vector(tuple(min(b[0][i] for b in bounds) for i in range(3))) if bounds else Vector((0,0,0))
        self.hi = Vector(tuple(max(b[1][i] for b in bounds) for i in range(3))) if bounds else self.lo.copy()
        self.pivot = (self.lo+self.hi)*.5
        self.anchor = None; self.axis_anchor = None; self.pivot_screen = self.mouse.copy()
        self.wire = []
        for obj in self.objects:
            group = [obj] + [c for c in obj.children_recursive if blockgrid.is_cutter(c)]
            for item in group:
                self.wire.extend(item.matrix_world @ item.data.vertices[i].co for e in item.data.edges for i in e.vertices)
        self.lines = [tuple(v) for v in self.wire]

    def input(self, event):
        if event.type in AXES:
            self.axis = None if self.axis == event.type else event.type
            self.axis_anchor = None
            return True
        token = DIGITS.get(event.type)
        if token is None:
            token = {'PERIOD':'.','NUMPAD_PERIOD':'.','MINUS':'-','NUMPAD_MINUS':'-'}.get(event.type)
        if token is None and event.type.startswith('NUMPAD_') and event.type[-1:].isdigit(): token=event.type[-1]
        if token is not None: self.numeric += token; return True
        if event.type == 'BACK_SPACE': self.numeric=self.numeric[:-1]; return True
        return False

    def set_value(self, value):
        """Numeric units: Source units for translation, degrees for rotation, factor for scale."""
        axis = AXES.get(self.axis or ('X' if self.kind=='MOVE' else 'Z'))
        if not math.isfinite(value) or abs(value)>1000000: raise ValueError('Enter a finite value between -1000000 and 1000000')
        if self.kind == 'MOVE':
            self.matrix = Matrix.Translation(axis * value / self.upm)
        elif self.kind == 'ROTATE':
            self.matrix = Matrix.Translation(self.pivot) @ Matrix.Rotation(math.radians(value),4,axis) @ Matrix.Translation(-self.pivot)
        else:
            if value <= .0001: raise ValueError('Scale must be greater than zero')
            scale = [value if self.axis is None or k==self.axis else 1 for k in 'XYZ']
            self.matrix = Matrix.Translation(self.pivot) @ Matrix.Diagonal((*scale,1)) @ Matrix.Translation(-self.pivot)
        self.label = f'{self.kind} {self.axis or ""} {value:g}'
        self.lines = [tuple(self.matrix @ v) for v in self.wire]

    def update(self, origin, direction, mouse, shift=False):
        self.error = ''
        try:
            if self.numeric:
                self.set_value(float(self.numeric)); return
            mouse=Vector(mouse)
            if self.kind == 'MOVE':
                if self.axis:
                    axis=AXES[self.axis]; ray=direction.normalized(); w=origin-self.pivot
                    dot=axis.dot(ray); den=1-dot*dot
                    if den<1e-6:
                        self.error='Axis points into the view; type a distance'; return
                    distance=(axis.dot(w)-dot*ray.dot(w))/den
                    if self.axis_anchor is None: self.axis_anchor=distance
                    value=(distance-self.axis_anchor)*self.upm
                    if not shift: value=round(value/self.grid)*self.grid
                    self.set_value(value)
                else:
                    at=intersect_line_plane(origin,origin+direction,self.pivot,AXES['Z'])
                    if at is None:
                        self.error='View is parallel to the XY grid; choose X/Y/Z or type a distance'; return
                    if self.anchor is None: self.anchor=at.copy()
                    delta=(at-self.anchor)*self.upm
                    if not shift: delta=Vector(tuple(round(v/self.grid)*self.grid for v in delta))
                    self.matrix=Matrix.Translation(delta/self.upm)
                    self.label=f'MOVE XY {delta.x:g}, {delta.y:g}'
                    self.lines=[tuple(self.matrix @ v) for v in self.wire]
            elif self.kind == 'ROTATE':
                a=self.mouse-self.pivot_screen; b=mouse-self.pivot_screen
                value=math.degrees(math.atan2(a.x*b.y-a.y*b.x,a.dot(b))) if min(a.length,b.length)>3 else (mouse.x-self.mouse.x)*.5
                if not shift: value=round(value/15)*15
                self.set_value(value)
            else:
                factor=max(.01,1+(mouse.x-self.mouse.x)/100)
                extent=((self.hi-self.lo)['XYZ'.index(self.axis)] if self.axis else max(self.hi-self.lo))*self.upm
                if not shift and extent>1e-6: factor=max(self.grid,round(extent*factor/self.grid)*self.grid)/extent
                self.set_value(factor)
        except ValueError as ex:
            self.error = str(ex) if self.numeric not in ('-','.','-.') else 'Finish entering the value'

    def snap_to(self, point):
        delta=Vector(point)-self.pivot
        if self.axis:
            self.set_value(delta.dot(AXES[self.axis])*self.upm)
        else:
            self.matrix=Matrix.Translation(delta)
            self.lines=[tuple(self.matrix @ v) for v in self.wire]
        self.error='';self.label='MOVE - surface/vertex snap'

    def commit(self, context, duplicate_fn):
        if self.error: raise ValueError(self.error)
        from .blocktransaction import GeometryTransaction
        previous_active=context.view_layer.objects.active
        previous_selection=list(context.selected_objects)
        targets = duplicate_fn(context,self.objects) if self.duplicate else self.objects
        transforms = {target:(target.matrix_basis.copy(),
            {child:child.matrix_parent_inverse.copy() for child in target.children}) for target in targets}
        # sync may recut nearby solids as well as the transformed roots. Pin
        # their mesh associations too, so failure after either recut rolls back
        # the whole operation without a second (possibly failing) repair recut.
        watched = [obj for obj in context.view_layer.objects if obj is not None and
            (blockgrid.is_blockout(obj) or blockgrid.is_cutter(obj) or blockcut.source(obj) is not None)]
        try:
            with GeometryTransaction(watched):
                for original, target in zip(self.objects,targets):
                    target.matrix_world=self.matrix @ self.original[original]
                context.view_layer.update()
                for original, target in zip(self.objects,targets):
                    desired = self.matrix @ self.original[original]
                    residual = target.matrix_world.inverted() @ desired
                    _bake_residual(target, residual, transforms[target][1])
                context.view_layer.update()
                blockcut.sync(context)
        except Exception:
            if self.duplicate:
                import bpy
                from .blockworkspace import owned_dependents
                created=[];meshes=set()
                for target in targets:
                    for item in [target]+owned_dependents(context,target):
                        if item not in created:created.append(item)
                for item in created:
                    meshes.add(item.data)
                    source=blockcut.source(item)
                    if source is not None:meshes.add(source)
                for item in reversed(created):bpy.data.objects.remove(item,do_unlink=True)
                for mesh in meshes:
                    if mesh.users==0:bpy.data.meshes.remove(mesh)
                for original in previous_selection:original.select_set(True)
                context.view_layer.objects.active=previous_active
            else:
                for obj, (basis, children) in transforms.items():
                    obj.matrix_basis = basis
                    for child, parent_inverse in children.items():
                        child.matrix_parent_inverse = parent_inverse
            context.view_layer.update()
            raise
        blockgrid.touch()
        return targets
