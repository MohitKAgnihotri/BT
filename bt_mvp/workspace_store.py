"""Atomic private snapshots and rollback for synchronous workspace mutations."""
import copy
from functools import wraps
import json
import os
import tempfile


def save_workspace(snapshot: dict, path: str) -> None:
    fd, temporary = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(path)),
                                     prefix=".bt-workspace-", suffix=".tmp")
    try:
        os.chmod(temporary, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(snapshot, handle, ensure_ascii=False)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def load_workspace(path: str) -> dict:
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict) or data.get("format_version", 1) not in (1, 2, 3, 4):
        raise ValueError("unsupported workspace format")
    rich = data.get("document", {}).get("kind") == "rich"
    if ((data.get("format_version") in {3, 4}) != rich
            or ("rich_source" in data and not rich)):
        raise ValueError("inconsistent workspace document kind")
    return data


def mutation(method):
    @wraps(method)
    def apply(self, *args, **kwargs):
        if self._pending_events is not None:
            return method(self, *args, **kwargs)
        names = ("specs", "document", "threads", "messages", "decision", "participants",
                 "publish_receipt", "source_binding", "source", "peer_collaboration")
        previous = {name: copy.deepcopy(getattr(self, name)) for name in names}
        tasks = set(self._tasks)
        self._pending_events = []
        try:
            result = method(self, *args, **kwargs)
            if self.store_path:
                self._persist()
            events = self._pending_events
        except BaseException:
            for name, value in previous.items():
                if getattr(self, name) != value:
                    setattr(self, name, value)
            for task in self._tasks - tasks:
                task.cancel()
            raise
        finally:
            self._pending_events = None
        for event_type, payload in events:
            self._emit(event_type, **payload)
        return result
    return apply
