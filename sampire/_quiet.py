"""Keep C libraries (ALSA, PortAudio, JACK, RtMidi) from scribbling on the terminal.

They write warnings straight to file descriptor 2, which corrupts a curses screen. `quiet_stderr()` silences it for one
call; `capture_stderr(path)` sends it to a log file for the whole session (`~/.cache/sampire/stderr.log`)."""

from __future__ import annotations

import contextlib
import os
import sys
import threading

_lock = threading.Lock()


@contextlib.contextmanager
def quiet_stderr():
    with _lock:
        try:
            sys.stderr.flush()
            saved = os.dup(2)
            null = os.open(os.devnull, os.O_WRONLY)
            os.dup2(null, 2)
            os.close(null)
        except OSError:
            yield
            return
        try:
            yield
        finally:
            try:
                os.dup2(saved, 2)
            finally:
                os.close(saved)


def capture_stderr(path: str):
    """Redirect fd 2 to a log file. Returns a function that restores it (call it on exit)."""
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        sys.stderr.flush()
        saved = os.dup(2)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        os.dup2(fd, 2)
        os.close(fd)
    except OSError:
        return lambda: None

    def restore():
        try:
            os.dup2(saved, 2)
            os.close(saved)
        except OSError:
            pass

    return restore


def cache_dir() -> str:
    base = os.environ.get("XDG_CACHE_HOME") or os.path.join(os.path.expanduser("~"), ".cache")
    return os.path.join(base, "sampire")
