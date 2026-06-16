"""History storage for ClipCache.

Uses SQLite for metadata and filesystem for content blobs.
"""

import os
import shutil
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from typing import Optional, List

from .utils import ensure_data_dir, calculate_hash_text, calculate_hash, format_bytes, file_icon_for, get_logger

log = get_logger("history_store")


# SQL to create the schema
CREATE_TABLES_SQL = """
CREATE TABLE IF NOT EXISTS entries (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    uuid            TEXT UNIQUE NOT NULL,
    content_type    TEXT NOT NULL CHECK(content_type IN ('text', 'image', 'file')),
    timestamp       INTEGER NOT NULL,
    pinned          INTEGER NOT NULL DEFAULT 0,
    pinned_at       INTEGER,
    text_preview    TEXT,
    file_path       TEXT NOT NULL,
    file_size_bytes INTEGER NOT NULL,
    content_hash    TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_entries_timestamp ON entries(timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_entries_pinned ON entries(pinned, pinned_at DESC);
CREATE INDEX IF NOT EXISTS idx_entries_hash ON entries(content_hash);

-- FTS5 virtual table for full-text search
-- Use contentless table (content='') so 'delete' command only needs rowid,
-- avoiding content-mismatch constraint failures.
CREATE VIRTUAL TABLE IF NOT EXISTS entries_fts USING fts5(
    text_content,
    content='',
    content_rowid='id'
);
"""


class HistoryStore:
    """Manages clipboard history entries in SQLite + filesystem."""

    def __init__(self):
        self._data_dir = ensure_data_dir()
        self._db_path = self._data_dir / "clipcache.db"
        self._lock = threading.Lock()
        self._local = threading.local()
        self._init_db()

    def get_data_dir(self) -> Path:
        """Return the data directory path."""
        return self._data_dir

    def _get_conn(self) -> sqlite3.Connection:
        """Get or create a thread-local database connection."""
        if not hasattr(self._local, 'conn') or self._local.conn is None:
            conn = sqlite3.connect(str(self._db_path))
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA foreign_keys=ON")
            self._local.conn = conn
        return self._local.conn

    def _init_db(self):
        """Initialize the database schema."""
        conn = self._get_conn()
        with self._lock:
            conn.executescript(CREATE_TABLES_SQL)
            conn.commit()

    # Safety cap — refuse to store any single blob larger than this
    _MAX_BLOB_BYTES = 500 * 1024 * 1024     # 500 MB hard cap per entry
    _RECENT_DEDUP_WINDOW = 20               # check last 20 entries for dedup

    def add_entry(self, content_type: str, data: bytes, text_preview: str = "",
                  file_paths: Optional[List[str]] = None) -> Optional[dict]:
        """Add a new clipboard entry.

        Args:
            content_type: 'text', 'image' or 'file'
            data: Raw content bytes (for text/image; ignored for file type
                  when file_paths is provided)
            text_preview: First 200 chars preview for text entries
            file_paths: For 'file' content_type — list of source file paths
                        to copy into our data directory. Each file becomes
                        its own stored blob (like images do).

        Returns:
            Entry dict if added, None if duplicate or error.
        """
        if content_type not in ('text', 'image', 'file'):
            return None

        conn = self._get_conn()

        # ── File entries: copy actual files ──────────────────────────
        if content_type == 'file' and file_paths:
            log.debug("processing file type, file_paths=%s", file_paths)
            # Validate — only keep paths that are real files
            valid_paths: List[Path] = []
            for p in file_paths:
                try:
                    if not p:
                        continue
                    src = Path(str(p))
                    if src.exists() and src.is_file():
                        valid_paths.append(src)
                        log.debug("valid path: %s", src)
                    else:
                        log.debug("invalid path: %s (exists=%s)", src, src.exists())
                except Exception as e:
                    log.debug("path validation exception for '%s': %s", p, e)
                    continue

            if not valid_paths:
                log.debug("no valid paths, returning None")
                return None

            # Compute hash from combined file metadata for dedup
            hash_parts = []
            total_size = 0
            for src in valid_paths:
                try:
                    stat = src.stat()
                    hash_parts.append(f"{src.name}|{stat.st_size}|{int(stat.st_mtime)}")
                    total_size += stat.st_size
                except OSError as e:
                    log.debug("stat exception for '%s': %s", src, e)
                    continue

            if not hash_parts:
                log.debug("no hash parts, returning None")
                return None

            log.debug("total_size=%d, MAX_BLOB_BYTES=%d", total_size, self._MAX_BLOB_BYTES)
            # Safety: refuse to add if total exceeds the hard cap
            if total_size > self._MAX_BLOB_BYTES:
                log.debug("total size exceeds limit, returning None")
                return None

            content_hash = calculate_hash_text("||".join(hash_parts))
            log.debug("content_hash=%s...", content_hash[:20])

            # ── Dedup check (quick DB read, lock held briefly) ──────
            with self._lock:
                cursor = conn.execute(
                    "SELECT content_hash FROM entries ORDER BY timestamp DESC LIMIT ?",
                    (self._RECENT_DEDUP_WINDOW,)
                )
                recent_hashes = [row['content_hash'] for row in cursor.fetchall()]
                log.debug("recent_hashes count=%d", len(recent_hashes))
                if content_hash in recent_hashes:
                    log.debug("content_hash already in recent entries, returning None")
                    return None

            # ── File copy OUTSIDE the lock (slow I/O must NOT block DB) ──
            entry_uuid = uuid.uuid4().hex
            timestamp = int(time.time() * 1000)

            log.debug("entry_uuid=%s, starting file copy (outside lock)", entry_uuid)

            stored_relative_paths = []
            copied_total = 0
            display_names = []

            for src in valid_paths:
                try:
                    safe_name = src.name
                    safe_name = "".join(c if c not in '\\/:*?"<>|' else '_' for c in safe_name)
                    dest_rel = f"files/{entry_uuid}_{safe_name}"
                    dest_full = self._data_dir / dest_rel

                    log.debug("copying: %s -> %s", src, dest_full)

                    dest_full.parent.mkdir(parents=True, exist_ok=True)

                    if dest_full.exists():
                        log.debug("destination already exists, skipping")
                        continue

                    shutil.copy2(str(src), str(dest_full))

                    if not dest_full.exists():
                        log.debug("copy failed: destination does not exist")
                        continue

                    stored_relative_paths.append(dest_rel)
                    display_names.append(src.name)
                    try:
                        copied_total += dest_full.stat().st_size
                    except OSError:
                        pass

                    log.debug("copy successful: %s", dest_full)
                except Exception as e:
                    log.debug("copy exception for '%s': %s", src, e)
                    continue

            log.debug("stored_relative_paths count=%d", len(stored_relative_paths))
            if not stored_relative_paths:
                log.debug("no files were successfully copied, returning None")
                return None

            # ── DB insert (lock held ONLY for this fast operation) ───
            file_path = stored_relative_paths[0]
            file_size = copied_total if copied_total > 0 else total_size

            if len(stored_relative_paths) == 1:
                preview = f"{file_icon_for(display_names[0])} {display_names[0]}"
            else:
                icon = file_icon_for(display_names[0])
                names_str = ", ".join(display_names[:3])
                if len(display_names) > 3:
                    names_str += "…"
                preview = f"{icon} {len(display_names)} 个文件: {names_str}"

            try:
                with self._lock:
                    log.debug("inserting into DB: uuid=%s, preview=%s", entry_uuid, preview[:50])
                    conn.execute(
                        """INSERT INTO entries (uuid, content_type, timestamp, pinned, text_preview,
                           file_path, file_size_bytes, content_hash)
                           VALUES (?, ?, ?, 0, ?, ?, ?, ?)""",
                        (entry_uuid, 'file', timestamp, preview, file_path, file_size, content_hash)
                    )
                    conn.commit()
                    log.debug("DB insert successful")
            except Exception as e:
                log.debug("DB insert exception: %s", e)
                for dest_rel in stored_relative_paths:
                    try:
                        fp = self._data_dir / dest_rel
                        if fp.exists():
                            fp.unlink(missing_ok=True)
                    except Exception:
                        pass
                return None

            log.debug("add_entry returning success with uuid=%s", entry_uuid)

            return {
                'uuid': entry_uuid,
                'content_type': 'file',
                'timestamp': timestamp,
                'pinned': 0,
                'pinned_at': None,
                'text_preview': preview,
                'file_path': file_path,
                'file_size_bytes': file_size,
                'content_hash': content_hash,
            }

        # ── Fallback: old-style file entry from data (path-list bytes) ──
        #     No longer supported — path-only entries used to create text files
        #     inside files/ which confused the user and were useless for paste.
        if content_type == 'file' and not file_paths:
            return None

        # ── Text / Image entries ────────────────────────────────────
        if data is None:
            return None

        # Safety cap for text/image blobs
        if len(data) > self._MAX_BLOB_BYTES:
            return None

        content_hash = calculate_hash_text(
            data.decode('utf-8', errors='replace') if content_type == 'text'
            else data.hex()
        )

        with self._lock:
            # Check recent entries (broader dedup window than just "last")
            cursor = conn.execute(
                "SELECT content_hash FROM entries ORDER BY timestamp DESC LIMIT ?",
                (self._RECENT_DEDUP_WINDOW,)
            )
            recent_hashes = [row['content_hash'] for row in cursor.fetchall()]
            if content_hash in recent_hashes:
                return None

            entry_uuid = uuid.uuid4().hex
            if content_type == 'text':
                ext = 'txt'
                file_path = f"text/{entry_uuid}.{ext}"
            elif content_type == 'image':
                ext = 'png'
                file_path = f"images/{entry_uuid}.{ext}"
            else:
                return None

            full_path = self._data_dir / file_path
            try:
                full_path.parent.mkdir(parents=True, exist_ok=True)
            except OSError:
                pass

            try:
                with open(full_path, 'wb') as f:
                    f.write(data)
            except OSError:
                return None

            file_size = len(data)
            timestamp = int(time.time() * 1000)

            if content_type == 'text' and text_preview:
                if len(text_preview) > 200:
                    truncated = text_preview[:200]
                    last_space = truncated.rfind(' ')
                    last_newline = truncated.rfind('\n')
                    break_point = max(last_space, last_newline)
                    if break_point > 160:
                        truncated = truncated[:break_point]
                    preview = truncated + " …"
                else:
                    preview = text_preview
            elif content_type == 'text':
                try:
                    full_text = data.decode('utf-8', errors='replace')
                    if len(full_text) > 200:
                        truncated = full_text[:200]
                        last_space = truncated.rfind(' ')
                        last_newline = truncated.rfind('\n')
                        break_point = max(last_space, last_newline)
                        if break_point > 160:
                            truncated = truncated[:break_point]
                        preview = truncated + " …"
                    else:
                        preview = full_text
                except Exception as e:
                    log.debug("text decode failed: %s", e)
                    preview = ""
            else:
                preview = ""

            # DB insert (and FTS for text) — both in same lock for atomicity
            try:
                conn.execute(
                    """INSERT INTO entries (uuid, content_type, timestamp, pinned, text_preview,
                       file_path, file_size_bytes, content_hash)
                       VALUES (?, ?, ?, 0, ?, ?, ?, ?)""",
                    (entry_uuid, content_type, timestamp, preview, file_path, file_size, content_hash)
                )

                if content_type == 'text':
                    try:
                        full_text = data.decode('utf-8', errors='replace')
                        rowid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
                        conn.execute(
                            "INSERT INTO entries_fts(rowid, text_content) VALUES (?, ?)",
                            (rowid, full_text)
                        )
                    except Exception as e:
                        log.debug("FTS insert failed (best-effort): %s", e)

                conn.commit()
            except Exception as e:
                log.debug("DB insert failed, rolling back: %s", e)
                try:
                    if full_path.exists():
                        full_path.unlink(missing_ok=True)
                except Exception:
                    pass
                return None

            return {
                'uuid': entry_uuid,
                'content_type': content_type,
                'timestamp': timestamp,
                'pinned': 0,
                'pinned_at': None,
                'text_preview': preview,
                'file_path': file_path,
                'file_size_bytes': file_size,
                'content_hash': content_hash,
            }

    def get_entries(self, limit: int = 100, offset: int = 0,
                    search_query: str = None, pinned_only: bool = False) -> list[dict]:
        """Get history entries, ordered by pinned first then timestamp descending.

        Args:
            limit: Max entries to return
            offset: Pagination offset
            search_query: FTS5 search query (None = all entries)
            pinned_only: Only return pinned entries

        Returns:
            List of entry dicts
        """
        conn = self._get_conn()
        with self._lock:
            if search_query and search_query.strip():
                like_pattern = '%' + search_query.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%'
                # Sanitize FTS5 query: wrap in double quotes to treat as literal phrase
                # Escape any existing double quotes in the user input
                fts_query = '"' + search_query.replace('"', '""') + '"'
                # Try FTS5 first for better ranking, using DISTINCT to avoid duplicates
                try:
                    cursor = conn.execute(
                        """SELECT DISTINCT e.* FROM entries e
                           WHERE e.id IN (
                               SELECT rowid FROM entries_fts
                               WHERE entries_fts MATCH ?
                           )
                           ORDER BY e.pinned DESC, e.pinned_at DESC, e.timestamp DESC
                           LIMIT ? OFFSET ?""",
                        (fts_query, limit, offset)
                    )
                    results = [dict(row) for row in cursor.fetchall()]
                    if results:
                        return results
                except sqlite3.OperationalError:
                    pass

                # Fall back to LIKE search (works for all languages including Chinese)
                cursor = conn.execute(
                    """SELECT * FROM entries
                       WHERE text_preview LIKE ? ESCAPE '\\'
                       ORDER BY pinned DESC, pinned_at DESC, timestamp DESC
                       LIMIT ? OFFSET ?""",
                    (like_pattern, limit, offset)
                )
            elif pinned_only:
                cursor = conn.execute(
                    """SELECT * FROM entries WHERE pinned = 1
                       ORDER BY pinned_at DESC, timestamp DESC
                       LIMIT ? OFFSET ?""",
                    (limit, offset)
                )
            else:
                cursor = conn.execute(
                    """SELECT * FROM entries
                       ORDER BY pinned DESC, pinned_at DESC, timestamp DESC
                       LIMIT ? OFFSET ?""",
                    (limit, offset)
                )

            return [dict(row) for row in cursor.fetchall()]

    def get_entry_by_uuid(self, entry_uuid: str) -> Optional[dict]:
        """Get a single entry by UUID."""
        conn = self._get_conn()
        with self._lock:
            cursor = conn.execute(
                "SELECT * FROM entries WHERE uuid = ?", (entry_uuid,)
            )
            row = cursor.fetchone()
            return dict(row) if row else None

    def pin_entry(self, entry_uuid: str) -> bool:
        """Pin an entry. Returns True if successful."""
        conn = self._get_conn()
        with self._lock:
            now = int(time.time() * 1000)
            cursor = conn.execute(
                "UPDATE entries SET pinned = 1, pinned_at = ? WHERE uuid = ?",
                (now, entry_uuid)
            )
            conn.commit()
            return cursor.rowcount > 0

    def unpin_entry(self, entry_uuid: str) -> bool:
        """Unpin an entry. Returns True if successful."""
        conn = self._get_conn()
        with self._lock:
            cursor = conn.execute(
                "UPDATE entries SET pinned = 0, pinned_at = NULL WHERE uuid = ?",
                (entry_uuid,)
            )
            conn.commit()
            return cursor.rowcount > 0

    def delete_entry(self, entry_uuid: str) -> bool:
        """Delete an entry and its blob file(s). Returns True if successful.

        File cleanup is performed outside the DB lock to avoid blocking.
        """
        if not entry_uuid:
            return False

        conn = self._get_conn()

        # Phase 1: DB operations inside lock (fast)
        row = None
        with self._lock:
            try:
                cursor = conn.execute(
                    "SELECT id, file_path, content_type FROM entries WHERE uuid = ? LIMIT 1",
                    (entry_uuid,)
                )
                row = cursor.fetchone()
            except Exception as e:
                log.debug("SELECT for delete failed: %s", e)
                row = None

            if not row:
                # Nothing to delete — try to clean up orphan files on disk
                self._cleanup_files_for_entry(entry_uuid, None)
                return False

            try:
                entry_id = row['id']
            except (KeyError, TypeError, IndexError):
                entry_id = None

            # FTS5 delete for text entries
            if entry_id is not None:
                try:
                    conn.execute(
                        "INSERT INTO entries_fts(entries_fts, rowid, text_content) "
                        "VALUES('delete', ?, '')",
                        (entry_id,)
                    )
                except Exception as e:
                    log.debug("FTS delete failed: %s", e)

            # DB row delete
            try:
                conn.execute("DELETE FROM entries WHERE uuid = ?", (entry_uuid,))
                conn.commit()
            except Exception as e:
                log.debug("DELETE failed, attempting rollback: %s", e)
                try:
                    conn.rollback()
                except Exception:
                    pass
                return False

        # Phase 2: File cleanup outside lock (slow I/O)
        try:
            self._cleanup_files_for_entry(entry_uuid, row)
        except Exception as e:
            log.debug("file cleanup failed for %s: %s", entry_uuid, e)

        return True

    def _cleanup_files_for_entry(self, entry_uuid: str, row):
        """Delete all blob files for an entry, safely ignoring every error.

        Works for text/image (single file_path) and file (uuid_* prefix in files/)
        entries. Also safe when row is None (orphan cleanup).
        Uses glob pattern matching instead of iterdir() for better performance.
        """
        # 1) Delete the primary file_path (for any entry type that has one)
        try:
            fp_rel = None
            if row is not None:
                try:
                    fp_rel = row['file_path']
                except (KeyError, TypeError, IndexError):
                    fp_rel = None
            if fp_rel:
                fp = self._data_dir / fp_rel
                if fp.is_file():
                    try:
                        fp.unlink(missing_ok=True)
                    except Exception:
                        pass
        except Exception:
            pass

        # 2) For 'file' type entries, also sweep files/ for uuid_* blobs
        try:
            ctype = None
            if row is not None:
                try:
                    ctype = row['content_type']
                except (KeyError, TypeError, IndexError):
                    ctype = None

            if ctype == 'file' or row is None:
                files_dir = self._data_dir / "files"
                if files_dir.is_dir() and entry_uuid:
                    prefix = f"{entry_uuid}_*"
                    for f in files_dir.glob(prefix):
                        try:
                            if f.is_file():
                                f.unlink(missing_ok=True)
                        except Exception:
                            continue
        except Exception:
            pass

    def get_total_size_bytes(self) -> int:
        """Get total size of all stored blob files."""
        conn = self._get_conn()
        with self._lock:
            cursor = conn.execute("SELECT COALESCE(SUM(file_size_bytes), 0) FROM entries")
            return cursor.fetchone()[0]

    def get_entry_count(self) -> int:
        """Get total number of entries."""
        conn = self._get_conn()
        with self._lock:
            cursor = conn.execute("SELECT COUNT(*) FROM entries")
            return cursor.fetchone()[0]

    def get_oldest_non_pinned(self, limit: int = 10) -> list[dict]:
        """Get the oldest non-pinned entries (for cleanup)."""
        conn = self._get_conn()
        with self._lock:
            cursor = conn.execute(
                """SELECT * FROM entries WHERE pinned = 0
                   ORDER BY timestamp ASC LIMIT ?""",
                (limit,)
            )
            return [dict(row) for row in cursor.fetchall()]

    def delete_batch(self, entries: list[dict]) -> int:
        """Delete multiple entries in a single transaction for efficiency.

        File cleanup is performed outside the DB lock to avoid blocking.
        """
        if not entries:
            return 0

        conn = self._get_conn()

        # Phase 1: DB DELETE inside lock (fast)
        to_cleanup = []
        with self._lock:
            for entry in entries:
                entry_uuid = entry.get('uuid')
                if not entry_uuid:
                    continue
                try:
                    if entry.get('content_type') == 'text':
                        entry_id = entry.get('id')
                        if entry_id is not None:
                            try:
                                conn.execute(
                                    "INSERT INTO entries_fts(entries_fts, rowid, text_content) "
                                    "VALUES('delete', ?, '')",
                                    (entry_id,)
                                )
                            except Exception as e:
                                log.debug("FTS delete failed in batch: %s", e)

                    conn.execute("DELETE FROM entries WHERE uuid = ?", (entry_uuid,))
                    to_cleanup.append((entry_uuid, entry))
                except Exception:
                    continue

            try:
                conn.commit()
            except Exception as e:
                log.debug("batch commit failed, rolling back: %s", e)
                try:
                    conn.rollback()
                except Exception:
                    pass

        # Phase 2: File cleanup outside lock (slow I/O)
        for entry_uuid, entry in to_cleanup:
            try:
                self._cleanup_files_for_entry(entry_uuid, entry)
            except Exception:
                pass

        return len(to_cleanup)

    def delete_older_than(self, cutoff_timestamp_ms: int) -> int:
        """Delete all non-pinned entries older than the given timestamp.

        File cleanup is performed outside the DB lock to avoid blocking.
        """
        if cutoff_timestamp_ms is None or cutoff_timestamp_ms <= 0:
            return 0

        conn = self._get_conn()

        # Phase 1: Collect + DB DELETE inside lock (fast)
        to_cleanup = []
        with self._lock:
            try:
                cursor = conn.execute(
                    """SELECT id, uuid, file_path, content_type FROM entries
                       WHERE pinned = 0 AND timestamp < ?""",
                    (cutoff_timestamp_ms,)
                )
                rows = [dict(r) for r in cursor.fetchall()]
            except Exception as e:
                log.debug("SELECT for cleanup failed: %s", e)
                return 0

            for row in rows:
                try:
                    entry_uuid = row.get('uuid')
                    if not entry_uuid:
                        continue

                    if row.get('content_type') == 'text':
                        entry_id = row.get('id')
                        if entry_id is not None:
                            try:
                                conn.execute(
                                    "INSERT INTO entries_fts(entries_fts, rowid, text_content) "
                                    "VALUES('delete', ?, '')",
                                    (entry_id,)
                                )
                            except Exception as e:
                                log.debug("FTS delete failed in cleanup: %s", e)

                    conn.execute("DELETE FROM entries WHERE uuid = ?", (entry_uuid,))
                    to_cleanup.append((entry_uuid, row))
                except Exception:
                    continue

            try:
                conn.commit()
            except Exception as e:
                log.debug("cleanup commit failed, rolling back: %s", e)
                try:
                    conn.rollback()
                except Exception:
                    pass

        # Phase 2: File cleanup outside lock (slow I/O)
        for entry_uuid, row in to_cleanup:
            try:
                self._cleanup_files_for_entry(entry_uuid, row)
            except Exception:
                pass

        return len(to_cleanup)

    def get_entry_file_paths(self, entry: dict) -> List[str]:
        """Return full file paths for an entry.

        For file-type entries, returns all stored files matching the entry
        uuid prefix. For text/image entries, returns the single file.
        Never raises — returns an empty list on any error.
        """
        paths: List[str] = []
        if not entry or not isinstance(entry, dict):
            return paths

        entry_uuid = entry.get('uuid', '') or ''
        content_type = entry.get('content_type', '') or ''

        if content_type == 'file':
            # Enumerate files/{entry_uuid}_*
            if not entry_uuid:
                return paths
            files_dir = self._data_dir / "files"
            try:
                if files_dir.is_dir():
                    prefix = f"{entry_uuid}_"
                    for f in sorted(files_dir.iterdir()):
                        try:
                            if f.is_file() and f.name.startswith(prefix):
                                paths.append(str(f.resolve()))
                        except Exception:
                            continue
            except Exception:
                pass
        else:
            file_path = entry.get('file_path', '') or ''
            if file_path:
                try:
                    full_path = self._data_dir / file_path
                    if full_path.is_file():
                        paths.append(str(full_path.resolve()))
                except Exception:
                    pass

        return paths

    def read_entry_content(self, entry: dict) -> Optional[bytes]:
        """Read the full content of an entry from its blob file.

        For file-type entries, returns the content of the primary (first)
        stored file. Returns None on any failure.
        """
        try:
            paths = self.get_entry_file_paths(entry)
        except Exception:
            return None

        if not paths:
            return None
        try:
            with open(paths[0], 'rb') as f:
                return f.read()
        except (OSError, IOError):
            return None

    def close(self):
        """Close the database connection."""
        if hasattr(self._local, 'conn') and self._local.conn:
            try:
                self._local.conn.close()
            except Exception:
                pass
            self._local.conn = None