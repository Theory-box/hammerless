"""Rectangle selection of editable source components within the workspace scope.

Component selection looks through eligible objects, but never includes explicitly
hidden brushes or objects outside the active view layer / workspace owner.
"""
from mathutils import Vector
from bpy_extras import view3d_utils
from . import blockcut, blocksession


def rectangle(a, b):
    return (min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]))


def contains(rect, p):
    return p is not None and rect[0] <= p[0] <= rect[2] and rect[1] <= p[1] <= rect[3]


def crosses(rect, a, b):
    if a is None or b is None:
        return False
    low, high = 0.0, 1.0
    for axis in (0, 1):
        delta = b[axis] - a[axis]
        if abs(delta) < 1e-12:
            if not rect[axis] <= a[axis] <= rect[axis + 2]:
                return False
        else:
            first = (rect[axis] - a[axis]) / delta
            last = (rect[axis + 2] - a[axis]) / delta
            low, high = max(low, min(first, last)), min(high, max(first, last))
            if low > high:
                return False
    return True


def polygon_overlap(rect, points):
    if not points or any(p is None for p in points):
        return False
    if any(crosses(rect, p, points[(i + 1) % len(points)]) for i, p in enumerate(points)):
        return True
    # A large projected face can enclose the whole rectangle.
    x, y = (rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2
    inside = False
    for i, a in enumerate(points):
        b = points[(i + 1) % len(points)]
        if (a[1] > y) != (b[1] > y) and x < (b[0]-a[0]) * (y-a[1]) / (b[1]-a[1]) + a[0]:
            inside = not inside
    return inside


def eligible(context, obj, accept):
    return blocksession.target_valid(obj, context) and accept(obj)


def collect(context, accept, component, a, b, project=None):
    """Return selection dictionaries, or objects when component is None.

    Vertices use point inclusion, edges rectangle intersection, faces their
    centers, and whole brushes/objects their projected surfaces. No depth test
    is applied: a street cross-section includes its back-side vertices too.
    """
    rect = rectangle(a, b)
    if project is None:
        project = lambda p: view3d_utils.location_3d_to_region_2d(context.region, context.region_data, Vector(p))
    mouse = (b[0] + context.region.x, b[1] + context.region.y)
    return _collect(context, accept, component, rect, project, mouse)


def collect_all(context, accept, component):
    """Select every eligible object/source component, including offscreen ones.

    No viewport or projection is needed. The caller can replace the neutral
    mouse position with its current event coordinates before launching tools.
    """
    return _collect(context, accept, component, None, None, (0, 0))


def _collect(context, accept, component, rect, project, mouse):
    upm = context.scene.hammerless.units_per_meter
    found = []
    for obj in context.view_layer.objects:
        if not eligible(context, obj, accept):
            continue
        if component is None:
            if rect is None:
                found.append(obj)
                continue
            matrix = obj.matrix_world
            points = [project(matrix @ v.co) for v in obj.data.vertices]
            if any(polygon_overlap(rect, [points[i] for i in face.vertices]) for face in obj.data.polygons):
                found.append(obj)
            continue
        if blockcut.protected(obj):
            continue
        parts, _records = blockcut.read(obj, upm)
        for index, (_sides, convex, piece) in enumerate(parts):
            if not convex:
                continue
            seen = set()
            for face_index, (side, face) in enumerate(zip(piece.sides, piece.faces)):
                world = [tuple(Vector(p) / upm) for p in face]
                pixels = [project(p) for p in world] if rect is not None else None
                normal = tuple(side[0])
                center = tuple(sum((Vector(p) for p in world), Vector()) / len(world))
                candidates = []
                if component == 'CORNER':
                    candidates = [(('point', p), [p], p) for i, p in enumerate(world)
                                  if rect is None or contains(rect, pixels[i])]
                elif component == 'EDGE':
                    candidates = [(('edge', tuple(sorted((p, world[(i+1) % len(world)])))),
                                   [p, world[(i+1) % len(world)]],
                                   tuple((Vector(p)+Vector(world[(i+1) % len(world)]))/2))
                                  for i, p in enumerate(world)
                                  if rect is None or crosses(rect, pixels[i], pixels[(i+1) % len(pixels)])]
                elif component == 'SIDE' and (rect is None or contains(rect, project(center))):
                    candidates = [(('face', face_index), None, center)]
                elif component == 'BRUSH' and (rect is None or polygon_overlap(rect, pixels)):
                    candidates = [(('brush', index), None, center)]
                for token, points, location in candidates:
                    if token in seen:
                        continue
                    seen.add(token)
                    if component == 'CORNER':
                        lines, fill = [], []
                    elif component == 'EDGE':
                        lines, fill = points, []
                    else:
                        faces = piece.faces if component == 'BRUSH' else [face]
                        lines = [tuple(Vector(p)/upm) for f in faces for i, v in enumerate(f) for p in (v, f[(i+1) % len(f)])]
                        fill = [tuple(Vector(p)/upm) for f in faces for i in range(1, len(f)-1) for p in (f[0], f[i], f[i+1])]
                    found.append(dict(key=(obj.name, component, index, token), source_index=index,
                                      hit=(obj.name, location, normal), points=points, face=-1,
                                      point_epsilon=.9*blockcut.SNAP/upm,mouse=mouse, lines=lines, fill=fill))
    return found


def equivalent(a, b):
    if a['hit'][0] != b['hit'][0] or a['key'][1] != b['key'][1]:
        return False
    if a.get('source_index') != b.get('source_index'):
        return False
    if a['key'] == b['key']:
        return True
    component=a['key'][1]
    if component=='BRUSH' and a.get('source_index') is not None:
        return True
    if component=='SIDE' and a.get('source_index') is not None:
        an,bn=Vector(a['hit'][2]),Vector(b['hit'][2])
        return (an-bn).length<1e-5 and abs(Vector(a['hit'][1]).dot(an)-Vector(b['hit'][1]).dot(an))<1e-5
    if a.get('points') and b.get('points'):
        # Source brushes round coordinates to blockcut.SNAP; the displayed
        # mesh can retain float/rotation noise around those same corners. Stay
        # below one source-grid interval so distinct corners remain distinct.
        tolerance=max(a.get('point_epsilon',1e-5),b.get('point_epsilon',1e-5))
        remaining=list(b['points'])
        if len(a['points'])!=len(remaining):return False
        for point in a['points']:
            match=next((i for i,other in enumerate(remaining) if (Vector(point)-Vector(other)).length<=tolerance),None)
            if match is None:return False
            remaining.pop(match)
        return True
    return False


def combine(previous, incoming, mode):
    if mode == 'REPLACE':
        return list(incoming)
    if mode == 'SUBTRACT':
        return [a for a in previous if not any(equivalent(a, b) for b in incoming)]
    return list(previous) + [b for b in incoming if not any(equivalent(a, b) for a in previous)]
