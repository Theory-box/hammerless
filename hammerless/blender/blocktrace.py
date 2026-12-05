"""Small, crash-surviving Blockout breadcrumbs; no Blender data access.

Call record() at operation boundaries, not on redraw or mouse movement. Callers
provide ordinary strings/numbers captured before a risky operation: the logger
never follows mesh/RNA references. Each record is flushed to the OS immediately.
This helps with a Blender process crash, not a power failure (no costly fsync).

Three OS-locked slots keep concurrent Blender sessions separate. An active slot
is never pruned. An inactive slot may be reused by a later process. Each retains
the latest two 1 MiB files, bounding storage to about 6 MiB in total.
"""
from __future__ import annotations

import atexit
from contextlib import contextmanager
from datetime import datetime, timezone
import itertools
import json
import math
import os
from pathlib import Path
import tempfile
import threading
import time
import traceback


def _try_lock(path):
    """Hold the lock file open; the OS releases it even after a native crash."""
    handle = path.open('a+b')
    try:
        if handle.tell() == 0:
            handle.write(b'0')
            handle.flush()
        handle.seek(0)
        if os.name == 'nt':
            import msvcrt
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return handle
    except OSError:
        handle.close()
        return None


def _safe(value, depth=0):
    """Do not call arbitrary __str__, iterate RNA, or serialize scene contents."""
    kind = type(value)
    if value is None or kind in (bool, int):
        return value
    if kind is float:
        return value if math.isfinite(value) else str(value)
    if kind is str:
        return value[:2048]
    if depth < 3 and kind in (tuple, list):
        return [_safe(item, depth + 1) for item in value[:32]]
    if depth < 3 and kind is dict:
        return {key[:80]: _safe(item, depth + 1)
                for key, item in itertools.islice(value.items(), 32) if type(key) is str}
    return '<' + kind.__name__ + '>'


class _Trace:
    def __init__(self, directory=None, max_bytes=1024 * 1024, slots=3):
        self.directory = Path(directory) if directory is not None else (
            Path(tempfile.gettempdir()) / 'hammerless' / 'blockout-logs')
        self.max_bytes = max_bytes
        self.slots = slots
        self._path = self._lock = self._stream = None
        self._failed = False
        self._sequence = itertools.count(1)
        self._mutex = threading.RLock()

    def _open(self):
        if self._stream is not None or self._failed:
            return
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            locks = [self.directory / f'blockout-{slot}.lock' for slot in range(self.slots)]
            # Prefer empty/old slots, preserving the more recent crash logs.
            locks.sort(key=lambda p: p.stat().st_mtime if p.exists() else 0)
            for lock_path in locks:
                handle = _try_lock(lock_path)
                if handle is None:
                    continue
                self._lock = handle
                os.utime(lock_path, None)
                prefix = lock_path.stem
                # This slot is exclusively ours. Never touch other/active slots.
                for old in self.directory.glob(prefix + '-*.jsonl*'):
                    if old.is_file():
                        old.unlink()
                self._path = self.directory / f'{prefix}-{os.getpid()}.jsonl'
                self._stream = self._path.open('ab')
                return
            self._failed = True          # All slots busy: do not steal an active log.
        except Exception:
            self._failed = True
            self.close()

    def path(self):
        with self._mutex:
            self._open()
            return self._path if self._stream is not None else None

    def record(self, event, **fields):
        """Best effort only: logging errors cannot break an edit or its rollback."""
        with self._mutex:
            try:
                self._open()
                if self._stream is None:
                    return
                record = dict(time=datetime.now(timezone.utc).isoformat(timespec='milliseconds'),
                              monotonic=round(time.monotonic(), 6), pid=os.getpid(),
                              seq=next(self._sequence), event=_safe(event), fields=_safe(fields))
                line = json.dumps(record, ensure_ascii=True, allow_nan=False).encode('utf8') + b'\n'
                if len(line) > 16 * 1024:
                    record['fields'] = {'truncated': True}
                    line = json.dumps(record).encode('utf8') + b'\n'
                if self._stream.tell() and self._stream.tell() + len(line) > self.max_bytes:
                    self._stream.close()
                    self._stream = None
                    self._path.replace(self._path.with_suffix('.jsonl.1'))
                    self._stream = self._path.open('ab')
                self._stream.write(line)
                self._stream.flush()
            except Exception:
                self._failed = True
                self.close()

    def close(self):
        with self._mutex:
            for attribute in ('_stream', '_lock'):
                handle = getattr(self, attribute)
                setattr(self, attribute, None)
                if handle is not None:
                    try:
                        handle.close()
                    except Exception:
                        pass


_trace = _Trace()
_operations = itertools.count(1)
atexit.register(_trace.close)


def path():
    """Path to this process's current JSONL file, or None if logging failed."""
    return _trace.path()


def record(event, **fields):
    _trace.record(event, **fields)


@contextmanager
def span(event, **fields):
    """Log begin/end/failure without changing or suppressing the caller's error."""
    operation = next(_operations)
    started = time.monotonic()
    fields['operation'] = operation
    record(event + '.begin', **fields)
    try:
        yield operation
    except BaseException as exc:
        # Exception formatting is also best effort; never mask the original.
        try:
            detail = ''.join(traceback.format_exception(type(exc), exc, exc.__traceback__, limit=8))[-2048:]
        except Exception:
            detail = '<exception formatting failed>'
        record(event + '.failed', operation=operation, error=type(exc).__name__, detail=detail)
        raise
    else:
        record(event + '.end', operation=operation, elapsed_ms=round((time.monotonic() - started) * 1000, 3))
