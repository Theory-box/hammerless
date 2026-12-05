"""Atomic blockout geometry changes and deferred object deletion."""
import bpy
from mathutils import Vector
from . import blockcut, blockgrid, blocktrace


class GeometryTransaction:
    """Keep original mesh datablocks alive until all result/source commits succeed.

    Writers replace mesh datablocks (blockedit.write and blockcut._commit); they
    must not edit pinned originals in place. Nested transactions are supported.
    """
    def __init__(self, objects):
        self.objects=list(dict.fromkeys(o for o in objects if o is not None and o.type=='MESH'))

    def __enter__(self):
        blocktrace.record('geometry.begin', objects=[o.name for o in self.objects])
        self.before=set(bpy.data.meshes)
        self.snapshots={o:(o.data,{k:o.get(k) for k in (blockcut.UNCUT,blockcut.STAMP,blockcut.CONFLICT,blockcut.INPUTS)}) for o in self.objects}
        meshes={o.data for o in self.objects}
        meshes.update(source for o in self.objects if (source:=blockcut.source(o)) is not None)
        self.pins={m:m.use_fake_user for m in meshes}
        for mesh in meshes:mesh.use_fake_user=True
        self.known=dict(blockcut._known);self.dirty=set(blockcut._dirty)
        self.mesh_index={key:set(value) for key,value in blockcut._meshes.items()}
        self.error=blockcut.last_error
        return self

    def __exit__(self, kind, error, tb):
        blocktrace.record('geometry.restore' if kind is not None else 'geometry.finish',
                          objects=[o.name for o in self.objects], error=kind.__name__ if kind else None)
        if kind is not None:
            for obj,(mesh,flags) in self.snapshots.items():
                obj.data=mesh
                for key,value in flags.items():
                    if value is None:
                        if key in obj:del obj[key]
                    else:obj[key]=value
        for mesh,value in self.pins.items():mesh.use_fake_user=value
        # Object.data has changed, but the evaluated graph may still hold the
        # previous meshes. Retire those references before freeing their IDs.
        bpy.context.view_layer.update()
        # Includes sources allocated inside a failed first recut, not merely the
        # visible working mesh that the caller knows about.
        for mesh in set(self.pins) | (set(bpy.data.meshes)-self.before):
            if mesh.users==0:bpy.data.meshes.remove(mesh)
        if kind is not None:
            # The evaluation flush emits dependency updates of its own. Restore
            # transient cutter state afterwards, alongside the rolled-back IDs.
            blockcut._known.clear();blockcut._known.update(self.known)
            blockcut._dirty.clear();blockcut._dirty.update(self.dirty)
            blockcut._meshes.clear();blockcut._meshes.update(self.mesh_index)
            blockcut.last_error=self.error
        blockgrid.touch()
        blocktrace.record('geometry.end', rollback=kind is not None)
        return False


def _dependents(context, owner):
    objects=[o for o in context.scene.objects if o is not None]
    found=[];pending=[owner]
    while pending:
        parent=pending.pop()
        for child in objects:
            owned=child.get('hl_hidden_owner')==parent or (blockgrid.is_cutter(child)
                and child.get(blockcut.SCOPE)=='LOCAL' and child.get(blockcut.OWNER)==parent)
            if child!=owner and child not in found and owned:
                found.append(child);pending.append(child)
    return found


def _delete(context, objects, changes, upm):
    from . import blockedit
    doomed=list(dict.fromkeys(objects))
    if not doomed and not changes:return set()
    names={o.name for o in doomed}
    links={o:list(o.users_collection) for o in doomed}
    visible={o:o.hide_get() for o in doomed if o.name in context.view_layer.objects}
    selected=[o for o in context.view_layer.objects if o is not None and o.select_get()]
    active=context.view_layer.objects.active
    watched=[o for o in context.view_layer.objects if o is not None and
        (blockgrid.is_blockout(o) or blockgrid.is_cutter(o))]
    with GeometryTransaction(watched):
        try:
            for obj,remaining,records in changes:blockedit.write(obj,remaining,records,upm)
            # Defer datablock destruction until recutting has succeeded. Every
            # dependency is collected before unlinking, so no stale layer scan.
            for obj,collections in links.items():
                for collection in collections:collection.objects.unlink(obj)
            context.view_layer.update()
            blockcut.sync(context)
        except Exception:
            for obj,collections in links.items():
                for collection in collections:
                    if obj.name not in collection.objects:collection.objects.link(obj)
            context.view_layer.update()
            for obj,hidden in visible.items():obj.hide_set(hidden)
            for obj in selected:
                if obj.name in context.view_layer.objects:obj.select_set(True)
            if active is not None and active.name in context.view_layer.objects:context.view_layer.objects.active=active
            raise
    meshes={o.data for o in doomed}
    meshes.update(source for o in doomed if (source:=blockcut.source(o)) is not None)
    for obj in doomed:bpy.data.objects.remove(obj,do_unlink=True)
    for mesh in meshes:
        if mesh.users==0:bpy.data.meshes.remove(mesh)
    context.view_layer.update();blockgrid.touch()
    return names


def delete_objects(context, objects, upm):
    """Delete visible selected roots and their owned fragments/cutters atomically.

    Raise on recut failure with objects, meshes, links and selection restored.
    Caller records undo only on success. Return names of destroyed objects.
    """
    roots=list(dict.fromkeys(objects))
    if any(o is None or o.name not in context.view_layer.objects or not o.visible_get() for o in roots):
        raise ValueError('Selection changed; select visible shapes again')
    doomed=list(roots)
    for obj in roots:doomed.extend(_dependents(context,obj))
    return _delete(context,doomed,[],upm)


def delete_brushes(context, selections, accept, upm):
    """Delete selected source brushes atomically, preserving hidden dependents.

    Raise ValueError for stale/hidden/protected picks. Return destroyed names;
    an empty owner remains when it still owns hidden brush fragments.
    """
    from . import blockedit
    groups={}
    for item in selections:
        name,loc,normal=item['hit'];obj=bpy.data.objects.get(name)
        if obj is None or obj.name not in context.view_layer.objects or not accept(obj) or not obj.visible_get() or blockcut.protected(obj):
            raise ValueError('Selection changed or has protected edits; select visible brushes again')
        parts,records=blockcut.read(obj,upm)
        n=Vector(normal);point=Vector(loc)*upm
        source_index=item.get('source_index')
        pick_parts=parts
        if type(source_index) is int:
            if not 0<=source_index<len(parts):raise ValueError('Selected source brush changed; select it again')
            pick_parts=[(sides,convex and i==source_index,raw) for i,(sides,convex,raw) in enumerate(parts)]
        found=blockedit.find_piece(pick_parts,n,point.dot(n),point)
        if found is None:raise ValueError('Select source brushes before deleting')
        groups.setdefault(obj,[parts,records,set()])[2].add(found[0])
    changes=[];doomed=[]
    for obj,(parts,records,indices) in groups.items():
        remaining=[raw for index,(_s,_c,raw) in enumerate(parts) if index not in indices]
        children=_dependents(context,obj)
        preserve=any(child.get('hl_hidden_owner')==obj for child in children)
        if remaining or preserve:changes.append((obj,remaining,records))
        else:doomed.extend([obj]+children)
    return _delete(context,doomed,changes,upm)


def hide_brushes(context, selections, accept, upm, isolate=False):
    """Hide/isolate source brushes across the Edit group as one atomic operation.

    Mesh rollback alone is insufficient: hiding also creates fragment objects,
    changes visibility/hidden tags, and can change Blender's native selection.
    """
    from . import blockedit, blocksession
    groups = {}
    for item in selections:
        name, loc, normal = item['hit']
        uid = item.get('uid')
        obj = blocksession.resolve_object(uid) if uid else bpy.data.objects.get(name)
        if not blocksession.target_valid(obj, context) or not accept(obj) or blockcut.protected(obj):
            raise ValueError('Selection changed or has protected edits; select visible brushes again')
        parts, _records = blockcut.read(obj, upm)
        n, point = Vector(normal), Vector(loc) * upm
        source_index = item.get('source_index')
        pick_parts = parts
        if type(source_index) is int:
            if not 0 <= source_index < len(parts):
                raise ValueError('Selected source brush changed; select it again')
            pick_parts = [(sides, convex and i == source_index, raw)
                          for i, (sides, convex, raw) in enumerate(parts)]
        found = blockedit.find_piece(pick_parts, n, point.dot(n), point)
        if found is None:
            raise ValueError('Select source brushes before hiding')
        groups.setdefault(obj, [len(parts), set()])[1].add(found[0])
    if not groups:
        raise ValueError('Select at least one whole brush')
    watched = [obj for obj in context.view_layer.objects if obj is not None
               and (blockgrid.is_blockout(obj) or blockgrid.is_cutter(obj))]
    before_objects = set(bpy.data.objects)
    visibility = {obj: obj.hide_get() for obj in watched}
    hidden_flags = {obj: obj.get(blockedit.HIDDEN) for obj in watched}
    selected = {obj for obj in context.view_layer.objects if obj is not None and obj.select_get()}
    active = context.view_layer.objects.active
    try:
        with GeometryTransaction(watched):
            try:
                for obj, (count, indices) in groups.items():
                    hidden = [i for i in range(count) if i not in indices] if isolate else indices
                    blockedit.hide_parts(obj, hidden, upm)
                if isolate:
                    for obj in watched:
                        if obj not in groups and accept(obj) and blocksession.target_valid(obj, context):
                            obj[blockedit.HIDDEN] = ''
                            obj.hide_set(True)
            except Exception:
                # Remove operation-created fragments before the mesh transaction
                # releases pinned originals and disposes of replacement meshes.
                for obj in set(bpy.data.objects) - before_objects:
                    bpy.data.objects.remove(obj, do_unlink=True)
                raise
    except Exception:
        for obj, value in hidden_flags.items():
            if value is None:
                if blockedit.HIDDEN in obj: del obj[blockedit.HIDDEN]
            else:
                obj[blockedit.HIDDEN] = value
            obj.hide_set(visibility[obj])
        for obj in context.view_layer.objects:
            if obj is not None:
                obj.select_set(obj in selected)
        context.view_layer.objects.active = active
        blockgrid.touch()
        raise
    blockgrid.touch()
