"""Thread-safe audit logger with optional JSON Lines persistence."""

from copy import deepcopy
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
from threading import Lock
from uuid import uuid4
from collections.abc import Mapping


class AuditLogger:
    """Centralized audit history for security decisions.

    ``output_file`` is optional. When provided, each event is appended as one
    JSON object per line (JSONL). Persistence failures never disable the
    security decision itself; they are exposed through ``last_persistence_error``.
    """

    DEFAULT_SENSITIVE_KEYS = {
        "password",
        "passwd",
        "token",
        "access_token",
        "refresh_token",
        "api_key",
        "apikey",
        "secret",
        "client_secret",
        "authorization",
        "cookie",
    }

    def __init__(self, output_file=None, max_events: int = 10_000):
        if max_events is not None and (
            not isinstance(max_events, int) or max_events <= 0
        ):
            raise ValueError("max_events must be a positive integer or None")

        self.events = []  # Kept public for backwards compatibility.
        self._lock = Lock()
        self.output_file = Path(output_file) if output_file else None
        self.max_events = max_events
        self.last_persistence_error = None

    @classmethod
    def _sanitize(cls, value, key=None, depth=0):
        """Convert event data to bounded, JSON-safe values and redact secrets."""
        if key is not None and str(key).lower() in cls.DEFAULT_SENSITIVE_KEYS:
            return "[REDACTED]"

        if depth > 8:
            return "[MAX_DEPTH]"

        if value is None or isinstance(value, (bool, int)):
            return value

        if isinstance(value, float):
            return value if math.isfinite(value) else f"[NON_FINITE:{value}]"

        if isinstance(value, str):
            return value[:2_000] + ("...[TRUNCATED]" if len(value) > 2_000 else "")

        if isinstance(value, Mapping):
            sanitized = {}
            for index, (child_key, child_value) in enumerate(value.items()):
                if index >= 100:
                    sanitized["_truncated_items"] = len(value) - 100
                    break
                safe_key = str(child_key)[:200]
                sanitized[safe_key] = cls._sanitize(
                    child_value,
                    key=safe_key,
                    depth=depth + 1,
                )
            return sanitized

        if isinstance(value, (list, tuple, set)):
            items = list(value)
            result = [cls._sanitize(item, depth=depth + 1) for item in items[:100]]
            if len(items) > 100:
                result.append(f"[TRUNCATED:{len(items) - 100} more items]")
            return result

        try:
            representation = repr(value)
        except Exception:
            representation = f"<{type(value).__name__}: unavailable representation>"
        return representation[:500]

    def log_event(
        self,
        *,
        tool,
        allowed,
        executed,
        reason,
        arguments=None,
        event_type="tool_event",
        error_type=None,
    ):
        """Record a security event in memory and, when configured, on disk."""
        event = {
            "event_id": uuid4().hex,
            "timestamp": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "event_type": str(event_type),
            "tool": self._sanitize(tool),
            "arguments": self._sanitize(arguments),
            "allowed": bool(allowed),
            "executed": bool(executed),
            "reason": self._sanitize(str(reason)),
            "error_type": self._sanitize(error_type),
        }

        with self._lock:
            self.events.append(event)
            if self.max_events is not None and len(self.events) > self.max_events:
                del self.events[: len(self.events) - self.max_events]

            if self.output_file is not None:
                try:
                    self.output_file.parent.mkdir(parents=True, exist_ok=True)
                    with self.output_file.open("a", encoding="utf-8") as file:
                        file.write(json.dumps(event, ensure_ascii=False, allow_nan=False))
                        file.write("\n")
                        file.flush()
                    self.last_persistence_error = None
                except OSError as error:
                    self.last_persistence_error = f"{type(error).__name__}: {error}"

        return deepcopy(event)

    def get_events(self):
        """Return a deep copy of the in-memory audit history."""
        with self._lock:
            return deepcopy(self.events)

    def export_json(self, output_file):
        """Export the current in-memory history as a JSON array."""
        destination = Path(output_file)
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_name(destination.name + ".tmp")
        with self._lock:
            snapshot = deepcopy(self.events)
        with temporary.open("w", encoding="utf-8") as file:
            json.dump(snapshot, file, ensure_ascii=False, indent=2, allow_nan=False)
            file.write("\n")
        os.replace(temporary, destination)
        return destination

    def clear(self, clear_persisted: bool = False):
        """Clear memory; persisted JSONL is retained unless explicitly requested."""
        with self._lock:
            self.events.clear()
            if clear_persisted and self.output_file is not None:
                try:
                    self.output_file.unlink(missing_ok=True)
                    self.last_persistence_error = None
                except OSError as error:
                    self.last_persistence_error = f"{type(error).__name__}: {error}"
