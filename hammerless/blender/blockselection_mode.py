"""Convert selected source components when the workspace changes selection mode.

Only selected objects/brushes are read. A larger component is selected only when
its whole boundary is covered; partial edge/vertex selections never grow into a
whole face. The workspace validates its geometry snapshots before calling this.
"""
import bpy
from mathutils import Vector

from . import blockcut, blockedit, blocksession


COMPONENTS = {'CORNER', 'EDGE', 'SIDE', 'BRUSH'}


def _topology(piece):
    vertices, indices, faces, edges = [], {}, [], {}
    for face_index, face in enumerate(piece.faces):
        loop = []
        for point in face:
            # Same weld precision as write_brushes, finer than source SNAP.
            key = tuple(round(value, 4) for value in point)
            if key not in indices:
                indices[key] = len(vertices)
                vertices.append(tuple(point))
            loop.append(indices[key])
        faces.append(tuple(loop))
        for i, vertex in enumerate(loop):
            edge = tuple(sorted((vertex, loop[(i+1) % len(loop)])))
            if edge[0] != edge[1]:
                edges.setdefault(edge, []).append(face_index)
    return vertices, faces, edges


def _point_index(point, vertices, tolerance):
    if not vertices:
        return None
    index = min(range(len(vertices)), key=lambda i: (Vector(vertices[i])-point).length_squared)
    return index if (Vector(vertices[index])-point).length <= tolerance else None


def _face_edges(face):
    return {tuple(sorted((point, face[(i+1) % len(face)]))) for i, point in enumerate(face)
            if point != face[(i+1) % len(face)]}


def _coverage(items, component, part, vertices, faces, edges, upm):
    selected_vertices, selected_edges, selected_faces = set(), set(), set()
    whole = False
    for item in items:
        hit = item.get('hit')
        if not hit:
            continue
        normal, location = Vector(hit[2]), Vector(hit[1])*upm
        found = blockedit.find_piece([part], normal, location.dot(normal), location)
        if found is None:
            continue
        if component == 'BRUSH':
            whole = True
        elif component == 'SIDE':
            # The visible mesh's polygon index is not a source-face index.
            selected_faces.update(i for i, side in enumerate(part[2].sides)
                                  if blockedit._match(side, normal, location.dot(normal)))
        else:
            points = item.get('points') or ()
            if len(points) != (1 if component == 'CORNER' else 2):
                continue
            tolerance = max(.9*blockcut.SNAP, item.get('point_epsilon', 0)*upm)
            indices = [_point_index(Vector(point)*upm, vertices, tolerance) for point in points]
            if None in indices:
                continue
            if component == 'CORNER':
                selected_vertices.add(indices[0])
            else:
                edge = tuple(sorted(indices))
                if edge in edges:
                    selected_edges.add(edge)
    if component == 'BRUSH' and whole:
        selected_vertices = set(range(len(vertices)))
        selected_edges = set(edges)
        selected_faces = set(range(len(faces)))
    elif component == 'SIDE':
        selected_vertices = {vertex for index in selected_faces for vertex in faces[index]}
        selected_edges = {edge for index in selected_faces for edge in _face_edges(faces[index])}
    elif component == 'EDGE':
        selected_vertices = {vertex for edge in selected_edges for vertex in edge}
        selected_faces = {index for index, face in enumerate(faces)
                          if _face_edges(face) <= selected_edges}
    else:
        selected_edges = {edge for edge in edges if set(edge) <= selected_vertices}
        selected_faces = {index for index, face in enumerate(faces) if set(face) <= selected_vertices}
    whole = (bool(vertices) and len(selected_vertices) == len(vertices) if component == 'CORNER' else
             bool(edges) and len(selected_edges) == len(edges) if component == 'EDGE' else
             bool(faces) and len(selected_faces) == len(faces) if component == 'SIDE' else whole)
    return selected_vertices, selected_edges, selected_faces, whole


def _selection(obj, source_index, piece, component, token, points, face_index, mouse, upm):
    face = piece.faces[face_index]
    world_points = [tuple(Vector(point)/upm) for point in points] if points else None
    location = tuple(sum((Vector(point) for point in points or face), Vector()) / len(points or face) / upm)
    if component == 'CORNER':
        lines, fill = [], []
    elif component == 'EDGE':
        lines, fill = list(world_points), []
    else:
        faces = piece.faces if component == 'BRUSH' else [face]
        lines = [tuple(Vector(point)/upm) for face in faces for i, vertex in enumerate(face)
                 for point in (vertex, face[(i+1) % len(face)])]
        fill = [tuple(Vector(point)/upm) for face in faces for i in range(1, len(face)-1)
                for point in (face[0], face[i], face[i+1])]
    return dict(key=(obj.name, component, source_index, token), uid=blocksession.identity(obj),
                source_index=source_index, hit=(obj.name, location, tuple(piece.sides[face_index][0])),
                points=world_points, face=-1, point_epsilon=.9*blockcut.SNAP/upm,
                mouse=mouse, lines=lines, fill=fill)


def convert(context, selections, from_component, to_component, accept):
    """Return current selection dictionaries without changing scene geometry.

    Invalid/hidden/protected sources are dropped. UID-bearing selections never
    fall back to their old names, and out-of-range brush indices never redirect.
    """
    if from_component not in COMPONENTS or to_component not in COMPONENTS:
        return []
    upm = context.scene.hammerless.units_per_meter
    groups = {}
    for item in selections:
        if not item.get('hit'):
            continue
        if item.get('key') and item['key'][1] != from_component:
            continue
        uid = item.get('uid')
        obj = blocksession.resolve_object(uid) if 'uid' in item else bpy.data.objects.get(item['hit'][0])
        if not blocksession.target_valid(obj, context) or not accept(obj):
            continue
        groups.setdefault(obj, {}).setdefault(item.get('source_index'), []).append(item)
    result = []
    for obj, brushes in groups.items():
        if blockcut.protected(obj):
            continue
        parts, _records = blockcut.read(obj, upm)
        for index, items in brushes.items():
            if type(index) is not int or not 0 <= index < len(parts) or not parts[index][1]:
                continue
            part = parts[index]; piece = part[2]
            vertices, faces, edges = _topology(piece)
            chosen_vertices, chosen_edges, chosen_faces, whole = _coverage(
                items, from_component, part, vertices, faces, edges, upm)
            mouse = items[-1].get('mouse', (0, 0))
            # Preserve a useful face normal for vertex/edge drag planes: prefer
            # the formerly selected face whenever that component lies on it.
            preferred = Vector(items[-1]['hit'][2])
            def face_for(candidates):
                return max(candidates, key=lambda fi: Vector(piece.sides[fi][0]).dot(preferred))
            if to_component == 'CORNER':
                for vertex in sorted(chosen_vertices):
                    face_index = face_for(i for i, face in enumerate(faces) if vertex in face)
                    point = vertices[vertex]
                    token = ('point', tuple(Vector(point)/upm))
                    result.append(_selection(obj, index, piece, to_component, token, [point], face_index, mouse, upm))
            elif to_component == 'EDGE':
                for edge in sorted(chosen_edges):
                    points = [vertices[i] for i in edge]
                    token = ('edge', tuple(sorted(tuple(Vector(point)/upm) for point in points)))
                    result.append(_selection(obj, index, piece, to_component, token, points,
                                             face_for(edges[edge]), mouse, upm))
            elif to_component == 'SIDE':
                for face_index in sorted(chosen_faces):
                    result.append(_selection(obj, index, piece, to_component, ('face', face_index),
                                             None, face_index, mouse, upm))
            elif whole:
                result.append(_selection(obj, index, piece, to_component, ('brush', index),
                                         None, face_for(range(len(faces))), mouse, upm))
    return result
