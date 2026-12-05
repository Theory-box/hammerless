"""Crash breadcrumbs are flushed/bounded and cannot interfere with editing."""
import json
from pathlib import Path
import sys
import subprocess
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from hammerless.blender import blocktrace


class BlockTraceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)

    def trace(self, **options):
        trace = blocktrace._Trace(self.directory, **options)
        self.addCleanup(trace.close)
        return trace

    def test_flush_visible_before_close_and_no_rna_introspection(self):
        class NotSafeToRead:
            def __str__(self):
                raise AssertionError('Do not inspect Blender references')
        trace = self.trace()
        trace.record('cutter.write.begin', name='Cutter', mesh=NotSafeToRead(), count=124)
        data = json.loads(trace.path().read_text())
        self.assertEqual(data['fields']['mesh'], '<NotSafeToRead>')
        self.assertEqual(data['fields']['count'], 124)
        self.assertEqual(data['event'], 'cutter.write.begin')

    def test_rotation_keeps_latest_two_files(self):
        trace = self.trace(max_bytes=600)
        for i in range(60):
            trace.record('step', index=i, text='x' * 50)
        files = list(self.directory.glob('*.jsonl*'))
        self.assertEqual(len(files), 2)
        self.assertLessEqual(sum(p.stat().st_size for p in files), 1200)
        current = [json.loads(line) for line in trace.path().read_text().splitlines()]
        self.assertEqual(current[-1]['fields']['index'], 59)

    def test_concurrent_sessions_never_prune_active_logs(self):
        first, second, third = self.trace(slots=2), self.trace(slots=2), self.trace(slots=2)
        first.record('first'); second.record('second'); third.record('third')
        self.assertNotEqual(first.path(), second.path())
        self.assertIsNone(third.path())
        self.assertIn('first', first.path().read_text())
        self.assertIn('second', second.path().read_text())
        first.close()
        replacement = self.trace(slots=2)
        replacement.record('replacement')
        self.assertIsNotNone(replacement.path())
        self.assertIn('second', second.path().read_text())
        self.assertEqual(len(list(self.directory.glob('*.jsonl*'))), 2)

    def test_read_only_or_unusable_directory_is_harmless(self):
        file = self.directory / 'file'
        file.write_text('Not a directory')
        trace = blocktrace._Trace(file)
        self.addCleanup(trace.close)
        trace.record('edit.begin')
        self.assertIsNone(trace.path())

    def test_abrupt_process_exit_keeps_record_and_releases_slot(self):
        code = (
            'import os, sys; from hammerless.blender.blocktrace import _Trace; '
            'trace=_Trace(sys.argv[1], slots=1); '
            'trace.record("before_native_crash", pieces=184); os._exit(3)'
        )
        result = subprocess.run([sys.executable, '-c', code, str(self.directory)],
                                cwd=Path(__file__).resolve().parents[2], timeout=10,
                                capture_output=True)
        self.assertEqual(result.returncode, 3, result.stderr)
        logs = list(self.directory.glob('*.jsonl'))
        self.assertEqual(len(logs), 1)
        self.assertEqual(json.loads(logs[0].read_text())['event'], 'before_native_crash')
        replacement = self.trace(slots=1)
        replacement.record('next_session')
        self.assertIsNotNone(replacement.path())
        self.assertEqual(len(list(self.directory.glob('*.jsonl'))), 1)

    def test_write_failure_closes_handles_without_raising(self):
        trace = self.trace()
        trace.record('before')
        trace._stream.close()
        trace.record('after')
        self.assertIsNone(trace.path())
        self.assertIsNone(trace._lock)

    def test_span_preserves_original_exception_and_logs_failure(self):
        trace = self.trace()
        error = ValueError('CSG failed')
        with patch.object(blocktrace, '_trace', trace):
            with self.assertRaises(ValueError) as caught:
                with blocktrace.span('cutter.commit', target='House'):
                    raise error
        self.assertIs(caught.exception, error)
        records = [json.loads(line) for line in trace.path().read_text().splitlines()]
        self.assertEqual([r['event'] for r in records], ['cutter.commit.begin', 'cutter.commit.failed'])
        self.assertEqual(records[0]['fields']['operation'], records[1]['fields']['operation'])
        self.assertIn('CSG failed', records[1]['fields']['detail'])

    def test_span_failure_when_logging_unavailable_preserves_error(self):
        trace = self.trace(slots=0)
        with patch.object(blocktrace, '_trace', trace):
            with self.assertRaisesRegex(ValueError, 'original'):
                with blocktrace.span('undo'):
                    raise ValueError('original')

    def test_success_span_has_timing_and_matching_operation(self):
        trace = self.trace()
        with patch.object(blocktrace, '_trace', trace):
            with blocktrace.span('undo'):
                pass
        records = [json.loads(line) for line in trace.path().read_text().splitlines()]
        self.assertEqual([r['event'] for r in records], ['undo.begin', 'undo.end'])
        self.assertEqual(records[0]['fields']['operation'], records[1]['fields']['operation'])
        self.assertGreaterEqual(records[1]['fields']['elapsed_ms'], 0)


if __name__ == '__main__':
    unittest.main()
