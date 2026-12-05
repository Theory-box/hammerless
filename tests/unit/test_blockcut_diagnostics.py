"""Exercise the diagnostic boundary without importing Blender or starting it."""
import ast
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch


SOURCE = Path(__file__).resolve().parents[2] / 'hammerless/blender/blockcut.py'
NAMES = {'_diagnostic_identity', '_clear_protected_diagnostic',
         '_record_protected_mismatch', 'protected'}
TREE = ast.Module(body=[node for node in ast.parse(SOURCE.read_text()).body
                        if isinstance(node, ast.FunctionDef) and node.name in NAMES], type_ignores=[])


class Object(dict):
    def __init__(self, uid=10):
        super().__init__(stamp='old', conflict='already protected', inputs='cut-inputs')
        self.name = 'Brush'; self.session_uid = uid; self.mode = 'OBJECT'
        self.data = SimpleNamespace(name='Result mesh', session_uid=20)


class DiagnosticsTest(unittest.TestCase):
    def setUp(self):
        self.events = []
        self.src = SimpleNamespace(name='Source mesh', session_uid=30)
        self.obj = Object()
        self.scope = dict(__package__='diagnostic_test', _protected_mismatches={},
                          STAMP='stamp', INPUTS='inputs', CONFLICT='conflict',
                          source=lambda obj: self.src,
                          fingerprint=lambda obj: 'changed',
                          blocktrace=SimpleNamespace(record=lambda event, **fields: self.events.append((event, fields))),
                          bpy=SimpleNamespace(context=SimpleNamespace(mode='OBJECT', active_operator=None,
                              window_manager=SimpleNamespace(operators=[SimpleNamespace(bl_idname='TRANSFORM_OT_translate')]))))
        exec(compile(TREE, str(SOURCE), 'exec'), self.scope)

    def test_first_mismatch_identity_tools_and_dedup(self):
        workspace = SimpleNamespace(owner_name='Brush', component='SIDE', subtract=False, child=True)
        drawing = SimpleNamespace(tool='MOVE', sub='SIDE', stage='EDIT', workspace_edit=True, workspace_draw=False)
        with patch.dict(sys.modules, {'diagnostic_test.blockworkspace': SimpleNamespace(active=workspace),
                                      'diagnostic_test.drawbrush': SimpleNamespace(_draw={'op': drawing})}):
            self.assertTrue(self.scope['protected'](self.obj))
            self.assertTrue(self.scope['protected'](self.obj))
        self.assertEqual(len(self.events), 1)
        event, fields = self.events[0]
        self.assertEqual(event, 'cut.result_mismatch')
        self.assertEqual(fields['object_uid'], ('UID', 10))
        self.assertEqual(fields['mesh_uid'], ('UID', 20))
        self.assertEqual(fields['source_uid'], ('UID', 30))
        self.assertEqual((fields['expected'], fields['current']), ('old', 'changed'))
        self.assertEqual(fields['drawing']['tool'], 'MOVE')
        self.assertEqual(fields['workspace']['component'], 'SIDE')
        self.assertEqual(fields['last_operator'], 'TRANSFORM_OT_translate')

    def test_new_mismatch_and_restored_result_rearm(self):
        self.scope['protected'](self.obj)
        self.scope['fingerprint'] = lambda obj: 'another change'
        self.scope['protected'](self.obj)
        self.assertEqual(len(self.events), 2)
        self.obj['stamp'] = 'another change'
        self.assertFalse(self.scope['protected'](self.obj))
        self.assertNotIn('conflict', self.obj)
        self.assertFalse(self.scope['_protected_mismatches'])
        self.obj.update(stamp='old', conflict='again')
        self.scope['protected'](self.obj)
        self.assertEqual(len(self.events), 3)

    def test_missing_ui_and_failing_logger_do_not_change_protection(self):
        self.scope['bpy'] = SimpleNamespace(context=None)
        self.assertTrue(self.scope['protected'](self.obj))
        self.assertEqual(len(self.events), 1)
        self.scope['_protected_mismatches'].clear()
        def fail(*args, **kwargs): raise RuntimeError('Logger unavailable')
        self.scope['blocktrace'].record = fail
        self.assertTrue(self.scope['protected'](self.obj))

    def test_guards_do_not_read_geometry_or_log(self):
        def fail(*args): raise AssertionError('Unexpected geometry read')
        self.scope['fingerprint'] = fail
        self.obj.mode = 'EDIT'
        self.assertTrue(self.scope['protected'](self.obj))
        self.scope['source'] = lambda obj: None
        self.assertFalse(self.scope['protected'](self.obj))
        self.assertFalse(self.events)

    def test_diagnostic_cache_is_bounded_and_uses_plain_identity(self):
        for index in range(300):
            self.scope['_record_protected_mismatch'](Object(index), self.src, 'old', 'changed')
        cache = self.scope['_protected_mismatches']
        self.assertEqual(len(cache), 256)
        self.assertNotIn(('UID', 0), cache)
        self.assertIn(('UID', 299), cache)


if __name__ == '__main__': unittest.main()
