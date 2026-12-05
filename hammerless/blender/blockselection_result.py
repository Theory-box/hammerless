"""Rebuild selections from committed source geometry, never stale mesh indices.

Describe a successful plan before its operator resets, resolve after writing it,
then package the result until the parent modal regains control. Geometry edits,
hiding, deletion, and undo invalidate a pending package instead of selecting an
unrelated face which happens to reuse the same index.
"""
from mathutils import Vector
from . import blockcut, blocksession


def _vertices(piece):
    # Match write_brushes' weld keys. CSG computes each face independently, so
    # the same corner can differ at the last few bits between adjacent faces.
    # This is finer than the source SNAP grid and does not merge its distinct
    # adjacent corners merely because our later comparison allows roundoff.
    vertices={}
    for face in piece.faces:
        for point in face:
            vertices.setdefault(tuple(round(v,4) for v in point),tuple(point))
    return tuple(vertices.values())


def _tolerance(points):
    magnitude=max((abs(v) for point in points for v in point), default=1)
    return max(blockcut.SNAP * 3, magnitude * 2e-7)


def _same_vertices(a, b):
    if len(a)!=len(b): return False
    tolerance=_tolerance(a+b)
    remaining=list(b)
    for point in a:
        index=next((i for i,other in enumerate(remaining)
                    if (Vector(point)-Vector(other)).length<=tolerance),None)
        if index is None:return False
        remaining.pop(index)
    return True


def _descriptor(obj, index, component, piece, normal=None, points=None, mouse=(0,0)):
    expected=_vertices(piece)
    result=dict(uid=blocksession.identity(obj),index=index,component=component,
        expected=expected,normal=tuple(normal) if normal is not None else None,
        points=tuple(tuple(p) for p in points) if points else None,mouse=tuple(mouse))
    if component=='SIDE' and normal is not None:
        side=max(piece.sides,key=lambda side:Vector(side[0]).dot(normal))
        if Vector(side[0]).dot(normal)<.9999:return None
        result['plane']=(tuple(side[0]),side[1])
    return result


def describe(child):
    """Selection descriptors for a child plan; MOVE uses exact selection_delta.

    A topology-changing bevel has no old edge to retain, so returns no selection.
    DUP keeps every newly created brush, including intermediate array copies.
    EXTRUDE keeps each new outer face rather than the now-covered starting face.
    """
    tool=child.tool
    targets=list(getattr(child,'workspace_group',()) or [child.ed])
    plans=list(getattr(child,'group_plans',()) or ())
    if not plans and child.plan is not None and tool!='DUP':
        plans=[(child.ed['obj'],child.plan[0],child.ed['recs'],child.ed['parts'])]
    if not plans:return []
    by_uid={blocksession.identity(obj):(obj,pieces,old) for obj,pieces,_records,old in plans}
    result=[]
    mouse=getattr(child,'mouse_px',(0,0))
    if tool=='DUP':
        for obj,pieces,_records,old in plans:
            result.extend(_descriptor(obj,index,'BRUSH',pieces[index],mouse=mouse)
                          for index in range(len(old),len(pieces)))
    elif tool=='MOVE':
        component=child.sub
        delta=getattr(child,'selection_delta',None)
        if component in ('CORNER','EDGE') and delta is None:return []
        for item in targets:
            obj,pieces,_old=by_uid[blocksession.identity(item['obj'])]
            index=item['index']
            points=[Vector(p)+Vector(delta) for p in item['points']] if component in ('CORNER','EDGE') else None
            result.append(_descriptor(obj,index,component,pieces[index],item['n'],points,mouse))
    elif tool=='EXTRUDE':
        grouped={}
        for item in targets:
            key=(item['found'][0],tuple(round(v,5) for v in item['n']),round(item['d'],4))
            grouped.setdefault(blocksession.identity(item['obj']),{})[key]=item
        for uid,items in grouped.items():
            obj,pieces,old=by_uid[uid]
            for offset,item in enumerate(items.values()):
                index=len(old)+offset
                if index<len(pieces):
                    result.append(_descriptor(obj,index,'SIDE',pieces[index],item['n'],mouse=mouse))
    elif tool=='HOLLOW':
        selected={}
        for item in targets:selected.setdefault(blocksession.identity(item['obj']),set()).add(item['index'])
        for uid,(obj,pieces,old) in by_uid.items():
            unchanged=[_vertices(raw) for index,(_s,_c,raw) in enumerate(old) if index not in selected.get(uid,set())]
            for index,piece in enumerate(pieces):
                if not any(_same_vertices(_vertices(piece),vertices) for vertices in unchanged):
                    result.append(_descriptor(obj,index,'BRUSH',piece,mouse=mouse))
    elif tool=='INSET':
        # plan_inset replaces the picked brush by border pieces, then the center.
        index=child.ed['found'][0]+len(child.plan[1])-1
        result.append(_descriptor(child.ed['obj'],index,'SIDE',child.plan[0][index],child.ed['n'],mouse=mouse))
    return [item for item in result if item is not None]


def _selection(obj, index, piece, descriptor, upm):
    component=descriptor['component']
    tolerance=_tolerance(_vertices(piece))
    requested=descriptor.get('points')
    candidates=list(enumerate(zip(piece.sides,piece.faces)))
    points=None
    if component in ('CORNER','EDGE'):
        vertices=_vertices(piece)
        points=[]
        for point in requested or ():
            match=next((p for p in vertices if (Vector(p)-Vector(point)).length<=tolerance),None)
            if match is None:return None
            points.append(match)
        if len(points)!=(1 if component=='CORNER' else 2):return None
        def contains(side_face):
            _side,face=side_face
            if component=='CORNER':return any((Vector(p)-Vector(points[0])).length<=tolerance for p in face)
            # Both endpoints must still form an actual edge, not a face diagonal.
            return any(_same_vertices((tuple(p),tuple(face[(i+1)%len(face)])),tuple(points)) for i,p in enumerate(face))
        candidates=[entry for entry in candidates if contains(entry[1])]
    elif component=='SIDE':
        normal,d=descriptor['plane']
        candidates=[entry for entry in candidates if Vector(entry[1][0][0]).dot(Vector(normal))>.9999
                    and abs(entry[1][0][1]-d)<=tolerance]
    if not candidates:return None
    preferred=Vector(descriptor.get('normal') or candidates[0][1][0][0])
    face_index,(side,face)=max(candidates,key=lambda entry:Vector(entry[1][0][0]).dot(preferred))
    normal=tuple(side[0])
    location=sum((Vector(p) for p in points or face),Vector())/len(points or face)/upm
    world_points=[tuple(Vector(p)/upm) for p in points] if points else None
    if component=='CORNER':lines,fill=[],[]
    elif component=='EDGE':lines,fill=world_points,[]
    else:
        faces=piece.faces if component=='BRUSH' else [face]
        lines=[tuple(Vector(p)/upm) for f in faces for i,v in enumerate(f) for p in (v,f[(i+1)%len(f)])]
        fill=[tuple(Vector(p)/upm) for f in faces for i in range(1,len(f)-1) for p in (f[0],f[i],f[i+1])]
    token=(('point',world_points[0]) if component=='CORNER' else
           ('edge',tuple(sorted(world_points))) if component=='EDGE' else
           ('brush',index) if component=='BRUSH' else ('face',face_index))
    return dict(key=(obj.name,component,index,token),uid=blocksession.identity(obj),source_index=index,
        hit=(obj.name,tuple(location),normal),points=world_points,face=-1,
        point_epsilon=.9*blockcut.SNAP/upm,mouse=descriptor.get('mouse',(0,0)),lines=lines,fill=fill)


def resolve(descriptors, context, accept=None):
    """Read committed source pieces once per object and return valid selections."""
    upm=context.scene.hammerless.units_per_meter
    cache={};result=[];seen=set()
    for descriptor in descriptors:
        uid=descriptor['uid']
        if uid not in cache:
            obj=blocksession.resolve_object(uid)
            cache[uid]=(obj,blockcut.read(obj,upm)[0]) if (blocksession.target_valid(obj,context)
                and not blockcut.protected(obj) and (accept is None or accept(obj))) else (None,[])
        obj,parts=cache[uid];index=descriptor['index']
        if obj is None or not 0<=index<len(parts) or not parts[index][1]:continue
        piece=parts[index][2]
        if not _same_vertices(descriptor['expected'],_vertices(piece)):continue
        item=_selection(obj,index,piece,descriptor,upm)
        if item is not None and item['key'] not in seen:
            result.append(item);seen.add(item['key'])
    return result


def brush_selection(obj, index, context, mouse=(0,0)):
    """Retain a source brush after a matrix-based rotation/scale commit."""
    if not blocksession.target_valid(obj,context) or blockcut.protected(obj):return None
    upm=context.scene.hammerless.units_per_meter
    parts,_records=blockcut.read(obj,upm)
    if not 0<=index<len(parts) or not parts[index][1]:return None
    piece=parts[index][2]
    return _selection(obj,index,piece,_descriptor(obj,index,'BRUSH',piece,mouse=mouse),upm)


def package(items, context):
    """Keep exact post-commit stamps until the parent receives its next event."""
    items=[item for item in items if item is not None]
    uids=dict.fromkeys(item['uid'] for item in items)
    return dict(items=items,sources={uid:blocksession.snapshot(blocksession.resolve_object(uid),context) for uid in uids})


def selection_snapshot_matches(obj, stamp, context):
    """Selections survive an identical internal recut, unlike pending edit plans.

    snapshot fields 2 and 4 identify the result/source mesh datablocks. A recut
    can replace those without changing geometry. Full fingerprints still check
    vertex/face ordering and appearance, and every other scope/lifetime field
    must match. Keep blocksession.snapshot_matches strict for preview commits.
    """
    current=blocksession.snapshot(obj,context)
    return (stamp is not None and current is not None and len(stamp)==len(current)
        and all(before==after for index,(before,after) in enumerate(zip(stamp,current)) if index not in (2,4)))


def take_package(payload, context, accept=None):
    """Return renamed current items, or None if any result became stale/hidden."""
    if payload is None:return None
    for uid,stamp in payload['sources'].items():
        obj=blocksession.resolve_object(uid)
        if not blocksession.target_valid(obj,context) or not selection_snapshot_matches(obj,stamp,context):return None
        if accept is not None and not accept(obj):return None
    result=[]
    for old in payload['items']:
        obj=blocksession.resolve_object(old['uid'])
        item=dict(old);item['key']=(obj.name,*old['key'][1:]);item['hit']=(obj.name,*old['hit'][1:])
        result.append(item)
    return result
