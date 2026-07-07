"""Auto-cleanup module for ClipCache.

Periodically removes expired entries and enforces storage cap.
"""

import time

from PySide6.QtCore import QObject, QTimer, Signal


class AutoCleanup(QObject):
    """Handles automatic cleanup of old clipboard entries.

    - Removes entries older than the configured retention period
    - Enforces the total storage cap by removing oldest non-pinned entries
    - Skips both rules when settings use 0 (unlimited / forever)
    """

    cleanup_completed = Signal(int)  # Emitted with number of entries removed

    def __init__(self, store, settings, parent=None):
        super().__init__(parent)
        self._store = store
        self._settings = settings

        # Run cleanup every 30 minutes
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.run_cleanup)
        self._timer.start(30 * 60 * 1000)  # 30 minutes

        # Also run once on startup (after a short delay)
        QTimer.singleShot(5000, self.run_cleanup)

    def run_cleanup(self):
        """Execute retention and storage cap cleanup."""
        total_removed = 0

        # 1. Retention-based cleanup
        retention_days = self._settings.get_retention_days()
        if retention_days > 0:
            cutoff_ms = int((time.time() - retention_days * 86400) * 1000)
            removed = self._store.delete_older_than(cutoff_ms)
            total_removed += removed

        # 2. Storage cap enforcement (batch delete for efficiency)
        max_bytes = self._settings.get_storage_cap_bytes()
        if max_bytes <= 0:
            if total_removed > 0:
                self.cleanup_completed.emit(total_removed)
            return
        current_size = self._store.get_total_size_bytes()

        while current_size > max_bytes:
            oldest = self._store.get_oldest_non_pinned(limit=10)
            if not oldest:
                break  # Only pinned items remain

            # Calculate how much to delete
            to_delete = []
            for entry in oldest:
                entry_size = entry.get('file_size_bytes', 0)
                if current_size - sum(e.get('file_size_bytes', 0) for e in to_delete) <= max_bytes:
                    break
                to_delete.append(entry)

            if to_delete:
                removed = self._store.delete_batch(to_delete)
                total_removed += removed
                current_size = self._store.get_total_size_bytes()

        if total_removed > 0:
            self.cleanup_completed.emit(total_removed)
