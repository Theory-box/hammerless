"""Hammerless object transforms: grid-aware ghost previews, one atomic commit.
No Blender transform operators or live geometry mutation during mouse movement.
"""
import math
from mathutils import Matrix, Vector
from mathutils.geometry import intersect_line_plane
from . import blockcut, blockgrid

AXES = {'X': Vector((1,0,0)), 'Y': Vector((0,1,0)), 'Z': Vector((0,0,1))}
DIGITS = dict(zip(('ZERO','ONE','TWO','THREE','FOUR','FIVE','SIX','SEVEN','EIGHT','NINE'), '0123456789'))

def constraint_axes(axis, plane=False):
    return tuple(k for k in AXES if (k != axis if plane else k == axis)) if axis else tuple(AXES)


def constrain_vector(value, axis, plane=False):
    allowed = constraint_axes(axis, plane)
    return Vector(tuple(value[i] if k in allowed else 0 for i,k in enumerate(AXES)))


def constraint_name(axis, plane=False):
    return ''.join(constraint_axes(axis, plane)) if axis else ''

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
        self.axis = None; self.plane = False; self.numeric = ''; self.error = ''; self.label = kind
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
            # A rotation still has one axis; Shift+axis describes its plane.
            plane = bool(getattr(event,'shift',False)) and self.kind != 'ROTATE'
            same = self.axis == event.type and self.plane == plane
            self.axis = None if same else event.type
            self.plane = plane if self.axis else False
            self.axis_anchor = None; self.anchor = None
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
            delta = constrain_vector(Vector((value,value,value)),self.axis,True) if self.axis and self.plane else axis * value
            self.matrix = Matrix.Translation(delta / self.upm)
        elif self.kind == 'ROTATE':
            self.matrix = Matrix.Translation(self.pivot) @ Matrix.Rotation(math.radians(value),4,axis) @ Matrix.Translation(-self.pivot)
        else:
            if value <= .0001: raise ValueError('Scale must be greater than zero')
            scale = [value if k in constraint_axes(self.axis,self.plane) else 1 for k in 'XYZ']
            self.matrix = Matrix.Translation(self.pivot) @ Matrix.Diagonal((*scale,1)) @ Matrix.Translation(-self.pivot)
        self.label = f'{self.kind} {constraint_name(self.axis,self.plane)} {value:g}'
        self.lines = [tuple(self.matrix @ v) for v in self.wire]

    def update(self, origin, direction, mouse, shift=False):
        self.error = ''
        try:
            if self.numeric:
                self.set_value(float(self.numeric)); return
            mouse=Vector(mouse)
            if self.kind == 'MOVE':
                if self.axis and not self.plane:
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
                    normal=AXES[self.axis] if self.axis else AXES['Z']
                    name=constraint_name(self.axis,True) if self.axis else 'XY'
                    at=intersect_line_plane(origin,origin+direction,self.pivot,normal)
                    if at is None or abs(direction.normalized().dot(normal))<.003:
                        self.error=f'View is parallel to {name}; change view or type a distance'; return
                    if self.anchor is None: self.anchor=at.copy()
                    delta=(at-self.anchor)*self.upm
                    if self.axis:delta=constrain_vector(delta,self.axis,True)
                    if not shift: delta=Vector(tuple(round(v/self.grid)*self.grid for v in delta))
                    self.matrix=Matrix.Translation(delta/self.upm)
                    values=', '.join(f'{delta[i]:g}' for i,k in enumerate(AXES) if k in name)
                    self.label=f'MOVE {name} {values}'
                    self.lines=[tuple(self.matrix @ v) for v in self.wire]
            elif self.kind == 'ROTATE':
                a=self.mouse-self.pivot_screen; b=mouse-self.pivot_screen
                value=math.degrees(math.atan2(a.x*b.y-a.y*b.x,a.dot(b))) if min(a.length,b.length)>3 else (mouse.x-self.mouse.x)*.5
                if not shift: value=round(value/15)*15
                self.set_value(value)
            else:
                factor=max(.01,1+(mouse.x-self.mouse.x)/100)
                allowed=constraint_axes(self.axis,self.plane)
                extent=max((self.hi-self.lo)[i] for i,k in enumerate(AXES) if k in allowed)*self.upm
                if not shift and extent>1e-6: factor=max(self.grid,round(extent*factor/self.grid)*self.grid)/extent
                self.set_value(factor)
        except ValueError as ex:
            self.error = str(ex) if self.numeric not in ('-','.','-.') else 'Finish entering the value'

    def snap_to(self, point):
        delta=Vector(point)-self.pivot
        if self.axis and not self.plane:
            self.set_value(delta.dot(AXES[self.axis])*self.upm)
        else:
            if self.axis:delta=constrain_vector(delta,self.axis,True)
            self.matrix=Matrix.Translation(delta)
            self.lines=[tuple(self.matrix @ v) for v in self.wire]
        self.error='';self.label='MOVE '+constraint_name(self.axis,self.plane)+' - surface/vertex snap'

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


class BrushTransformSession(TransformSession):
    """Use the same custom transform controls on selected source brushes only.

    The pivot is the selected brushes' shared bounding-box center. Objects and
    their hierarchy stay intact; unselected source pieces do not move with them.
    """
    def __init__(self, context, selections, kind, upm, grid, mouse):
        import bpy
        from . import blockedit, blocksession
        if kind not in ('ROTATE', 'SCALE'):
            raise ValueError('Brush transform supports rotation and scaling')
        super().__init__([], kind, upm, grid, mouse)
        self.groups = {}
        for item in selections:
            uid = item.get('uid')
            obj = blocksession.resolve_object(uid) if uid else bpy.data.objects.get(item['hit'][0])
            if not blocksession.target_valid(obj, context) or blockcut.protected(obj):
                raise ValueError('Select visible, editable source brushes first')
            if obj not in self.groups:
                parts, records = blockcut.read(obj, upm)
                self.groups[obj] = (parts, records, set())
            parts, _records, indices = self.groups[obj]
            index = item.get('source_index')
            normal = Vector(item['hit'][2]); point = Vector(item['hit'][1]) * upm
            if type(index) is int:
                if not 0 <= index < len(parts):
                    raise ValueError('Selected source brush changed; select it again')
                pick_parts = [(sides, convex and i == index, raw) for i, (sides, convex, raw) in enumerate(parts)]
            else:
                pick_parts = parts
            found = blockedit.find_piece(pick_parts, normal, normal.dot(point), point)
            if found is None or not parts[found[0]][1]:
                raise ValueError('Select convex source brushes before transforming')
            indices.add(found[0])
        if not self.groups:
            raise ValueError('Select at least one whole brush')
        self.objects = list(self.groups)
        self.sources = [(blocksession.identity(obj), blocksession.snapshot(obj, context)) for obj in self.objects]
        points = []
        self.wire = []
        for parts, _records, indices in self.groups.values():
            for index in sorted(indices):
                piece = parts[index][2]
                points.extend(Vector(p) / upm for face in piece.faces for p in face)
                self.wire.extend(Vector(p) / upm for face in piece.faces for i, a in enumerate(face)
                                 for p in (a, face[(i+1) % len(face)]))
        if not points:
            raise ValueError('Selected brushes have no geometry')
        self.lo = Vector(tuple(min(p[i] for p in points) for i in range(3)))
        self.hi = Vector(tuple(max(p[i] for p in points) for i in range(3)))
        self.pivot = (self.lo + self.hi) * .5
        self.lines = [tuple(p) for p in self.wire]

    def plans(self):
        from ..core.csg import Piece
        from .brushtools import _Side
        # Source pieces/UV projections use game units; controls use Blender units.
        matrix = Matrix.Scale(self.upm, 4) @ self.matrix @ Matrix.Scale(1 / self.upm, 4)
        inverse = matrix.inverted()
        normals = inverse.transposed().to_3x3()
        plans = []
        for obj, (parts, records, indices) in self.groups.items():
            result = [raw for _sides, _convex, raw in parts]
            mappings = dict(records)
            # Source reads normally assign unique face tags. Still keep every
            # transformed projection private: shared records must not rotate UVs
            # on an unselected brush or overwrite a special cutter-face record.
            selected_tags = sorted({tag for index in indices for _n, _d, tag in parts[index][2].sides})
            next_tag = max(records, default=0) + 1
            tags = {tag: next_tag + i for i, tag in enumerate(selected_tags)}
            for tag, new_tag in tags.items():
                rec = records.get(tag)
                if rec is not None:
                    uv = ((lambda p, mapping=rec.uv, inv=inverse: mapping(inv @ Vector(p)))
                          if rec.uv is not None else None)
                    mappings[new_tag] = _Side(rec.material, uv, rec.painted, rec.smooth,
                        (tags.get(adjacent, adjacent) for adjacent in rec.sharp_tags))
            for index in sorted(indices):
                raw = parts[index][2]
                faces = [[tuple(matrix @ Vector(p)) for p in face] for face in raw.faces]
                sides = []
                for (normal, _d, tag), face in zip(raw.sides, faces):
                    n = (normals @ Vector(normal)).normalized()
                    sides.append((tuple(n), n.dot(Vector(face[0])), tags[tag]))
                piece = Piece(sides, faces)
                if (any(not math.isfinite(v) for face in faces for p in face for v in p)
                        or abs(piece.volume()) < 1e-3):
                    raise ValueError('Transform would collapse a selected brush')
                result[index] = piece
            plans.append((obj, result, mappings))
        return plans

    def commit(self, context, duplicate_fn=None):
        from . import blockedit, blocksession
        from .blocktransaction import GeometryTransaction
        if self.error:
            raise ValueError(self.error)
        if any(not blocksession.target_valid(obj := blocksession.resolve_object(uid), context)
               or not blocksession.snapshot_matches(obj, stamp, context) for uid, stamp in self.sources):
            raise ValueError('Selected brushes changed or became hidden; start the transform again')
        plans = self.plans()  # Validate every brush before replacing any geometry.
        watched = [obj for obj in context.view_layer.objects if obj is not None and
                   (blockgrid.is_blockout(obj) or blockgrid.is_cutter(obj) or blockcut.source(obj) is not None)]
        with GeometryTransaction(watched):
            for obj, pieces, records in plans:
                blockedit.write(obj, pieces, records, self.upm)
        blockgrid.touch()
        return self.objects

    def selection_results(self, context):
        from .blockselection_result import brush_selection
        return [item for obj, (_parts, _records, indices) in self.groups.items()
                for index in sorted(indices) if (item := brush_selection(obj, index, context)) is not None]
