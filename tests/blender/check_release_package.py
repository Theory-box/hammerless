"""Smoke-test the exact release ZIP, without changing installed addon preferences."""
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import sys
import tempfile
import tomllib
import traceback
import zipfile

import bpy


def run():
    archive_path = Path(sys.argv[sys.argv.index('--') + 1]).resolve()
    # Windows holds the native DLL open until process exit; report any residue
    # so the caller can remove it after this isolated Blender has exited.
    with tempfile.TemporaryDirectory(prefix='hammerless_release_smoke_', ignore_cleanup_errors=True) as tmp:
        target = Path(tmp)
        with zipfile.ZipFile(archive_path) as archive:
            names = archive.namelist()
            assert names and len(names) == len(set(names)), 'Empty or duplicate members'
            for name in names:
                member = PurePosixPath(name)
                assert not member.is_absolute() and '..' not in member.parts
                assert member.parts[0] == 'hammerless'
                assert member.suffix.lower() not in {'.pyc', '.pdb', '.lib', '.exp'}
            assert archive.testzip() is None, 'Archive CRC failure'
            archive.extractall(target)
        sys.path.insert(0, str(target))
        import hammerless
        assert Path(hammerless.__file__).resolve().is_relative_to(target)
        manifest = tomllib.loads((target / 'hammerless/blender_manifest.toml').read_text())
        assert manifest['version'] == '.'.join(map(str, hammerless.bl_info['version']))
        hammerless.register()
        try:
            from hammerless.blender import blockedit, blockgrid, blocksession
            from hammerless.core import csg, fastnav
            assert bpy.ops.hammerless.shape_workspace.get_rna_type() is not None
            bpy.ops.mesh.primitive_cube_add(size=1)
            obj = bpy.context.object
            blockgrid.mark(obj)
            obj[blockedit.HIDDEN] = ''
            assert blocksession.target_valid(obj, bpy.context)
            blocksession.reconcile_revealed_objects(bpy.context)
            assert blockedit.HIDDEN not in obj
            assert fastnav.available(), 'Packaged native geometry library unavailable'
            offset = 11 / 1024
            floor = csg.box((792, -816, 8 + offset), (800, -336, 16 + offset))
            door = sorted(csg.box((792, -792, 16), (904, -720, 136), 100),
                          key=lambda side: -abs(side[0][2]))
            pieces = csg.subtract_stable(floor, door)
            assert len(pieces) == 3
            for piece in pieces:
                points = [point for face in piece.faces for point in face]
                assert min(max(p[k] for p in points) - min(p[k] for p in points)
                           for k in range(3)) >= 1
        finally:
            hammerless.unregister()
        return {'version': manifest['version'], 'blender': bpy.app.version_string,
                'archive_sha256': hashlib.sha256(archive_path.read_bytes()).hexdigest(),
                'files': len(names), 'extracted_to': str(target)}


try:
    print('RELEASE PACKAGE PASS ' + json.dumps(run()), flush=True)
except Exception:
    traceback.print_exc()
    sys.stderr.flush()
    os._exit(1)
os._exit(0)
