"""Selection-mode conversion follows complete SOURCE boundaries without edits."""
import os
from pathlib import Path
import sys
import traceback
from unittest.mock import patch

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockcut, blockedit, blockgrid, blocksession, blockselect
from hammerless.blender import blockselection_mode as mode, blockworkspace as ws


def cube(name, loc=(0, 0, 0), size=4, cutter=False):
    bpy.ops.mesh.primitive_cube_add(size=size, location=loc)
    obj = bpy.context.object; obj.name = name
    (blockgrid.make_cutter if cutter else blockgrid.mark)(obj)
    bpy.context.view_layer.update()
    return obj


def pick(obj, index=0, component='SIDE'):
    upm = bpy.context.scene.hammerless.units_per_meter
    piece = blockcut.read(obj, upm)[0][index][2]
    fi = max(range(len(piece.sides)), key=lambda i: piece.sides[i][0][2])
    center = sum((Vector(p) for p in piece.faces[fi]), Vector()) / len(piece.faces[fi]) / upm
    return dict(key=(obj.name, component, index, ('face', fi)), uid=blocksession.identity(obj),
                source_index=index, hit=(obj.name, tuple(center), tuple(piece.sides[fi][0])),
                points=None, face=-1, point_epsilon=.9*blockcut.SNAP/upm, mouse=(123, 456))


def convert(items, source, dest, accept=lambda o: True):
    result = mode.convert(bpy.context, items, source, dest, accept)
    upm = bpy.context.scene.hammerless.units_per_meter
    for item in result:
        obj = blocksession.resolve_object(item['uid'])
        part = blockcut.read(obj, upm)[0][item['source_index']]
        p, n = Vector(item['hit'][1])*upm, Vector(item['hit'][2])
        assert blockedit.find_piece([part], n, p.dot(n), p) is not None
        assert item['key'][1] == dest and item['face'] == -1
        assert item['mouse'] == (123, 456)
        if dest == 'CORNER':
            assert len(item['points']) == 1 and not item['lines'] and not item['fill']
        elif dest == 'EDGE':
            assert len(item['points']) == 2 and len(item['lines']) == 2 and not item['fill']
        else:
            assert item['points'] is None and item['lines'] and item['fill']
    return result


def top_quad(obj, index=0):
    face = [pick(obj, index)]
    vertices = convert(face, 'SIDE', 'CORNER')
    edges = convert(face, 'SIDE', 'EDGE')
    assert len(vertices) == 4 and len(edges) == 4
    assert len(convert(vertices, 'CORNER', 'SIDE')) == 1
    assert len(convert(edges, 'EDGE', 'SIDE')) == 1
    assert len(convert(vertices, 'CORNER', 'EDGE')) == 4
    assert len(convert(edges, 'EDGE', 'CORNER')) == 4
    assert not convert(vertices[:-1], 'CORNER', 'SIDE')
    assert not convert(edges[:-1], 'EDGE', 'SIDE')
    assert not convert(face, 'SIDE', 'BRUSH')
    assert len(convert(face*2, 'SIDE', 'CORNER')) == 4, 'duplicate faces duplicated vertices'
    # Two selected diagonal corners cannot produce an edge.
    diagonal = max(((a, b) for a in vertices for b in vertices),
                   key=lambda pair: (Vector(pair[0]['points'][0])-Vector(pair[1]['points'][0])).length_squared)
    assert not convert(diagonal, 'CORNER', 'EDGE')
    assert len(convert(edges[:1], 'EDGE', 'CORNER')) == 2
    return vertices, edges


try:
    bpy.ops.object.select_all(action='SELECT'); bpy.ops.object.delete(use_global=False)
    bpy.context.scene.hammerless.units_per_meter = 1
    a = cube('First'); b = cube('Second', (12, 0, 0))
    before = {o.name: blockcut.fingerprint(o) for o in (a, b)}
    vertices, edges = top_quad(a)
    # Mouse-picking uses a different key layout; Shift-click must still match.
    for converted in vertices + edges:
        picked = dict(converted, key=(a.name, converted['key'][1], tuple(sorted(converted['points']))))
        assert blockselect.equivalent(converted, picked)
    top_quad(b)
    brush = [pick(a, component='BRUSH')]
    for component, count in (('CORNER', 8), ('EDGE', 12), ('SIDE', 6)):
        selected = convert(brush, 'BRUSH', component)
        assert len(selected) == count
        assert len(convert(selected, component, 'BRUSH')) == 1
        assert not convert(selected[:-1], component, 'BRUSH')
    assert len(convert([pick(a), pick(b)], 'SIDE', 'CORNER')) == 8
    assert len(convert([pick(a), pick(b)], 'SIDE', 'CORNER', lambda o: o == a)) == 4
    assert before == {o.name: blockcut.fingerprint(o) for o in (a, b)}, 'conversion changed source geometry'

    # Only selected objects are read, once per owner rather than once per vertex.
    read, calls = blockcut.read, []
    def counted(obj, *args, **kwargs):
        calls.append(obj.name); return read(obj, *args, **kwargs)
    both = convert([pick(a), pick(b)], 'SIDE', 'CORNER')
    with patch.object(blockcut, 'read', counted):
        got = mode.convert(bpy.context, both*3, 'CORNER', 'SIDE', lambda o: True)
    assert len(got) == 2 and sorted(calls) == sorted((a.name, b.name)), calls

    old = pick(a); a.name = 'Renamed'
    renamed = convert([old], 'SIDE', 'EDGE')
    assert len(renamed) == 4 and all(s['hit'][0] == a.name and s['key'][0] == a.name for s in renamed)
    a.hide_set(True)
    assert not convert([old], 'SIDE', 'CORNER')
    a.hide_set(False)
    a['hl_hidden_brush'] = 'Owner'
    assert not convert([old], 'SIDE', 'CORNER')
    del a['hl_hidden_brush']
    invalid = dict(old, source_index=999)
    assert not convert([invalid], 'SIDE', 'CORNER')
    invalid = dict(old, uid=None)
    assert not convert([invalid], 'SIDE', 'CORNER'), 'invalid UID redirected by name'
    invalid = dict(vertices[0], points=[(1000, 1000, 1000)])
    assert not convert([invalid], 'CORNER', 'EDGE')
    old = pick(b); name = b.name; bpy.data.objects.remove(b, do_unlink=True)
    replacement = cube(name, (12, 0, 0))
    assert not convert([old], 'SIDE', 'CORNER'), 'same-name replacement inherited selection'

    # Coincident vertices belong to separate brush indices, not one shared face.
    ws.append_shape(a, cube('Touching brush', (4, 0, 0)), 1)
    assert len(blockcut.read(a, 1)[0]) == 2
    got = convert([pick(a, 0), pick(a, 1)], 'SIDE', 'CORNER')
    assert len(got) == 8 and {s['source_index'] for s in got} == {0, 1}
    assert len(convert(got, 'CORNER', 'SIDE')) == 2

    # Live cuts fragment visible geometry; mode conversion still targets SOURCE.
    cutter = cube('Cut', (0, 0, 0), 1, True)
    cutter.scale = (1, 8, 8); bpy.context.view_layer.update()
    blockcut.set_owner(cutter, a); blockcut.sync(bpy.context)
    assert blockcut.source(a) is not None and len(a.data.polygons) > 12
    top_quad(a)
    a.data.vertices[0].co.x += .5; a.data.update()
    assert not convert([pick(a)], 'SIDE', 'CORNER'), 'protected generated result accepted'

    # Unit conversion and non-axis-aligned source faces retain exact boundaries.
    bpy.context.scene.hammerless.units_per_meter = 64
    rotated = cube('Rotated', (10, 8, 4))
    rotated.rotation_euler = (.2, .3, .4); rotated.scale = (1.2, .7, 1.1)
    bpy.context.view_layer.update(); top_quad(rotated)
    print('SELECTION MODE PASS: complete boundaries, partial rejection, per-brush/owner scope, source cuts, UID safety, read-once conversion', flush=True)
except Exception:
    traceback.print_exc(); sys.stdout.flush(); os._exit(1)
os._exit(0)
