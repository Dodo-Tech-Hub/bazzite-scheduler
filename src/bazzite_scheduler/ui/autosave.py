"""Autosave (research R10): one 1 s timer, flushed at the FR-062 points; each save is followed by a trigger sync."""

from collections.abc import Callable

import gi

gi.require_version("GLib", "2.0")
from gi.repository import GLib  # noqa: E402

from bazzite_scheduler.storage.workflows import (  # noqa: E402
    WorkflowLoadError,
    WorkflowNotFound,
    WorkflowStore,
)
from bazzite_scheduler.ui.model.document import WorkflowDocument  # noqa: E402

DELAY_MS = 1000


class Autosave:
    def __init__(
        self,
        document: WorkflowDocument,
        store: WorkflowStore,
        sync: Callable[[str | None], None],
        delay_ms: int = DELAY_MS,
    ) -> None:
        self.document = document
        self.store = store
        self._sync = sync
        self._delay = delay_ms
        self._timer = 0
        self._unsubscribe = document.subscribe_edits(self._edited)

    def _edited(self) -> None:
        # The timer starts at the first unsaved edit and is not restarted by later ones (SC-005).
        if not self._timer:
            self._timer = GLib.timeout_add(self._delay, self._fire)

    def _fire(self) -> bool:
        self._timer = 0
        self.flush()
        return False

    def flush(self) -> bool:
        """Save now when there are unsaved changes; True when nothing is left unsaved."""
        if self._timer:
            GLib.source_remove(self._timer)
            self._timer = 0
        document = self.document
        if not document.dirty:
            return document.save_error is None
        try:
            self._merge_outside_changes()
            modified = self.store.save(document.workflow)
        except (OSError, ValueError) as error:
            document.mark_save_failed(str(getattr(error, "strerror", None) or error))
            return False
        document.mark_saved(modified)
        self._sync(document.workflow.id)
        return True

    def _merge_outside_changes(self) -> None:
        """Take `trust` and `trigger.enabled` written elsewhere since our last save (001 research R21)."""
        try:
            on_disk = self.store.load(self.document.workflow.id)
        except WorkflowLoadError, WorkflowNotFound:
            return
        if on_disk.modified != self.document.saved_modified:
            self.document.merge_external(on_disk)

    def close(self) -> None:
        """Flush, then stop watching the document."""
        self.flush()
        self._unsubscribe()
