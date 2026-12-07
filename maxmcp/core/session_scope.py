"""Per-MCP-session routing isolation and worker-to-event-loop progress streaming.

Compatible with Python 3.9+ so modules shared between the MCP server and in-Max
scripts import cleanly across 3ds Max 2023-2027.
"""

from __future__ import annotations

import threading
from contextlib import contextmanager
from typing import Any, Callable, Iterator

DEFAULT_SESSION_ID = "default"
_local = threading.local()

ProgressCallback = Callable[[float, float | None, str | None], None]


def current_session_id() -> str:
    """Active MCP session identifier on this thread, or 'default' outside a request."""
    return getattr(_local, "session_id", DEFAULT_SESSION_ID) or DEFAULT_SESSION_ID


def register_progress_key(progress_key: str) -> None:
    """Expose an active native C++ `progress_key` to the async progress watcher."""
    if not progress_key:
        return
    tracker = getattr(_local, "tracker", None)
    if isinstance(tracker, dict):
        tracker["progress_key"] = progress_key


def report_progress(progress: float, total: float | None = None, message: str | None = None) -> bool:
    """Emit an MCP progress notification from a synchronous tool/script worker thread."""
    cb: ProgressCallback | None = getattr(_local, "progress_cb", None)
    if cb is None:
        return False
    try:
        cb(float(progress), float(total) if total is not None else None, message)
        return True
    except Exception:
        return False


@contextmanager
def bind_session(
    session_id: str | None = None,
    *,
    progress_cb: ProgressCallback | None = None,
    tracker: dict[str, Any] | None = None,
) -> Iterator[None]:
    """Bind the calling worker thread to an MCP session ID and optional progress sink."""
    prev_session = getattr(_local, "session_id", DEFAULT_SESSION_ID)
    prev_cb = getattr(_local, "progress_cb", None)
    prev_tracker = getattr(_local, "tracker", None)
    _local.session_id = session_id or DEFAULT_SESSION_ID
    _local.progress_cb = progress_cb
    _local.tracker = tracker
    try:
        yield
    finally:
        _local.session_id = prev_session
        _local.progress_cb = prev_cb
        _local.tracker = prev_tracker
