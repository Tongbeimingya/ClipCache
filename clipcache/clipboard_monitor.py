"""Clipboard monitoring for ClipCache.

Core logic:
  - Read the clipboard ONCE per detection cycle.
  - Priority: file-URLs → pure-image → text → HTML
    (When hasUrls() is True, never trust hasImage() — it's a shell thumbnail,
    not the actual file; we read the full file from disk instead.)
  - Never raise into the event loop; every I/O step is guarded.
  - Dedupe cheaply and rate-limit to avoid clip-loop storms.
"""

import os
import time
from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import QObject, QTimer, Signal, Qt, QBuffer, QByteArray, QUrl
from PySide6.QtGui import QClipboard, QImage
from PySide6.QtWidgets import QApplication

from .utils import calculate_hash_text, calculate_hash, IMAGE_EXTS, get_logger

log = get_logger("clipboard_monitor")


# ── Priority decision (used by BOTH hash and content extraction) ─────

def _has_local_file_urls(mime) -> bool:
    """Check if MIME data contains any local file URLs (not remote URLs)."""
    if not mime.hasUrls():
        return False
    try:
        for url in mime.urls():
            try:
                lf = url.toLocalFile()
                if lf and os.path.exists(lf):
                    return True
            except Exception as e:
                log.debug("url.toLocalFile failed: %s", e)
                continue
    except Exception as e:
        log.debug("mime.urls() failed: %s", e)
    return False


def _classify_mime(mime) -> str:
    """Decide the content type class from a QMimeData instance.

    Returns one of: 'image' (clipboard image — screenshot, browser image, WeChat),
                    'file'  (local-file URLs from Explorer),
                    'text'  (plain text),
                    'html'  (HTML with no plain text),
                    ''      (nothing we care about).

    Priority rule:
      - Local file URLs (Explorer) → 'file'
      - Image data (screenshot, browser copy image, WeChat) → 'image'
        (even if remote URLs are also present — remote URLs are just metadata)
      - Plain text → 'text'
      - HTML → 'html'
    """
    if mime is None:
        return ''

    log.debug("classify_mime: hasUrls=%s, hasImage=%s, hasText=%s, hasHtml=%s",
              mime.hasUrls(), mime.hasImage(), mime.hasText(), mime.hasHtml())

    # 1) Check for local file URLs first (Explorer copy)
    if _has_local_file_urls(mime):
        log.debug("-> classified as 'file'")
        return 'file'

    # 2) Check for image data — this covers:
    #    - Screenshots (hasImage, no URLs)
    #    - Browser "copy image" (hasImage + remote URLs)
    #    - WeChat image paste (hasImage, possibly with other data)
    try:
        if mime.hasImage():
            img = mime.imageData()
            if img is not None and not img.isNull() and img.width() > 0:
                log.debug("-> classified as 'image'")
                return 'image'
    except Exception as e:
        log.debug("classify_mime image check failed: %s", e)

    # 3) Check for plain text
    try:
        if mime.hasText():
            text = mime.text()
            if text and text.strip():
                log.debug("-> classified as 'text' (first 50 chars: %s)", text[:50])
                return 'text'
    except Exception as e:
        log.debug("classify_mime text check failed: %s", e)

    # 4) HTML (rich-text) fallback — browsers set this
    try:
        if mime.hasHtml():
            html = mime.html()
            if html and html.strip():
                log.debug("-> classified as 'html'")
                return 'html'
    except Exception as e:
        log.debug("classify_mime html check failed: %s", e)

    return ''


class ClipboardMonitor(QObject):
    """Monitors the system clipboard for new text, image, and file content."""

    new_content = Signal(dict)

    def __init__(self, parent=None, on_content=None):
        super().__init__(parent)
        self._clipboard = QApplication.clipboard()
        self._last_hash: Optional[str] = None
        self._suppress_next = False
        self._min_interval_ms = 150
        self._last_emit_ms = 0
        self._on_content = on_content  # Direct callback to bypass signal issues

        # Poll timer as fallback — some clipboard changes don't fire dataChanged
        self._poll_timer = QTimer(self)
        self._poll_timer.timeout.connect(self._poll_clipboard)
        self._poll_timer.start(1000)  # 1 second polling interval

        try:
            self._clipboard.dataChanged.connect(self._on_clipboard_changed)
        except Exception as e:
            log.debug("dataChanged signal connection failed: %s", e)

        # Don't initialize _last_hash to current hash - this prevents the first clipboard
        # content from being ignored if it's already in the clipboard at startup.
        # Leave _last_hash as None, so the first clipboard change will always be processed.

    def suppress_next(self):
        """Suppress the next clipboard change (echo from our own writes)."""
        self._suppress_next = True

    # ── Helpers ───────────────────────────────────────────────────────

    @staticmethod
    def _normalize_local_path(url: QUrl) -> Optional[str]:
        """Convert QUrl to a local Windows path that os.path can use."""
        try:
            lf = url.toLocalFile()
            if not lf:
                return None

            # Try various normalizations to find one that exists.
            candidates = []
            try:
                p = Path(lf)
                candidates.append(str(p.resolve()))
            except Exception as e:
                log.debug("Path.resolve() failed for '%s': %s", lf, e)
            candidates.append(lf.replace('/', '\\'))
            candidates.append(lf.replace('\\', '/'))

            for c in candidates:
                try:
                    if os.path.exists(c):
                        return c
                except Exception as e:
                    log.debug("os.path.exists failed for '%s': %s", c, e)
                    continue

            # No candidate exists — return the raw value anyway
            # so upstream code can show meaningful info / retry later.
            return lf
        except Exception as e:
            log.debug("_normalize_local_path failed: %s", e)
            return None

    @staticmethod
    def _collect_local_paths(mime) -> List[str]:
        """Collect all valid local-file paths from the MIME URL list."""
        try:
            if not mime.hasUrls():
                return []
            result = []
            for url in mime.urls():
                lp = ClipboardMonitor._normalize_local_path(url)
                if lp:
                    result.append(lp)
            return result
        except Exception as e:
            log.debug("_collect_local_paths failed: %s", e)
            return []

    @staticmethod
    def _encode_image_to_png(img: QImage) -> Optional[bytes]:
        """Encode QImage to PNG bytes in memory."""
        try:
            if img is None or img.isNull():
                return None
            ba = QByteArray()
            buf = QBuffer(ba)
            buf.open(QBuffer.OpenModeFlag.WriteOnly)
            if img.save(buf, "PNG"):
                data = bytes(ba.data())
                if data:
                    return data
        except Exception as e:
            log.debug("PNG encoding failed: %s", e)
        return None

    @staticmethod
    def _read_local_image_file(path: str) -> Optional[bytes]:
        """Read a local image file — either via QImage (re-encoded to PNG)
        or as raw bytes (fallback)."""
        try:
            if not path or not os.path.isfile(path):
                return None
            img = QImage(path)
            if not img.isNull():
                return ClipboardMonitor._encode_image_to_png(img)
            # Fallback: raw bytes — at least we preserve the file
            with open(path, 'rb') as f:
                raw = f.read()
            if raw:
                return raw
        except Exception as e:
            log.debug("_read_local_image_file failed for '%s': %s", path, e)
        return None

    # ── Hash-based dedup ──────────────────────────────────────────────

    def _get_current_hash(self, mime) -> Optional[str]:
        """Cheap hash of the given MIME data. Reads clipboard only once per cycle."""
        if mime is None:
            return None

        kind = _classify_mime(mime)

        try:
            if kind == 'file':
                paths = self._collect_local_paths(mime)
                if paths:
                    return calculate_hash_text('|'.join(sorted(paths)))

            if kind == 'image':
                img = mime.imageData()
                if img is not None and not img.isNull():
                    try:
                        small = img.scaled(
                            32, 32,
                            Qt.AspectRatioMode.KeepAspectRatio,
                            Qt.TransformationMode.SmoothTransformation
                        )
                        if not small.isNull():
                            ba = QByteArray()
                            buf = QBuffer(ba)
                            buf.open(QBuffer.OpenModeFlag.WriteOnly)
                            if small.save(buf, "PNG"):
                                return calculate_hash(bytes(ba.data()))
                    except Exception as e:
                        log.debug("image hash computation failed: %s", e)

            if kind == 'text':
                text = mime.text()
                if text and text.strip():
                    return calculate_hash_text(text.strip())

            if kind == 'html':
                html = mime.html()
                if html and html.strip():
                    return calculate_hash_text(html.strip()[:2000])

        except Exception as e:
            log.debug("_get_current_hash failed: %s", e)

        return None

    # ── Clipboard change handlers ─────────────────────────────────────

    def _on_clipboard_changed(self):
        """Qt signal handler — clipboard content changed."""
        self._check_and_emit()

    def _poll_clipboard(self):
        """Poll timer handler — fallback for missed signals."""
        self._check_and_emit()

    def _check_and_emit(self):
        """Read the clipboard once and emit new content via callback.

        Uses hash-based dedup to prevent re-adding the same content on every poll.
        """
        now_ms = int(time.time() * 1000)

        # Rate limit: skip if too soon since last emission
        if now_ms - self._last_emit_ms < self._min_interval_ms:
            return

        # Read clipboard ONCE — both hash and extraction share this
        try:
            mime = self._clipboard.mimeData()
        except Exception as e:
            log.debug("clipboard.mimeData() failed: %s", e)
            return

        current_hash = self._get_current_hash(mime)
        if current_hash is None:
            return

        # Dedup: skip if same as last emitted content
        if self._last_hash is not None and current_hash == self._last_hash:
            return

        # Suppress check (for self-echo prevention)
        if self._suppress_next:
            self._suppress_next = False
            self._last_hash = current_hash
            self._last_emit_ms = now_ms
            return

        # Extract content from the same MIME data
        content = None
        try:
            content = self._extract_content(mime)
        except Exception as e:
            log.debug("_extract_content failed: %s", e)

        # Update state BEFORE callback to prevent re-entry from nested event loops
        self._last_hash = current_hash
        self._last_emit_ms = now_ms

        # Direct callback to handler
        if content and self._on_content:
            try:
                self._on_content(content)
            except Exception as e:
                log.debug("on_content callback failed: %s", e)

    # ── Content extraction ────────────────────────────────────────────

    def _extract_content(self, mime) -> Optional[dict]:
        """Extract clipboard content from the given MIME data."""
        if mime is None:
            return None

        kind = _classify_mime(mime)

        # ── 1. File URLs (from Explorer / file manager) ───────────────
        if kind == 'file':
            try:
                local_paths = self._collect_local_paths(mime)
                if not local_paths:
                    return None

                real_files: List[str] = []
                for p in local_paths:
                    try:
                        if p and os.path.exists(p) and os.path.isfile(p):
                            real_files.append(p)
                    except Exception as e:
                        log.debug("file path check failed: %s", e)
                        continue

                if not real_files:
                    return None

                # Single image file → read the full file as PNG image entry
                if len(real_files) == 1:
                    p = real_files[0]
                    try:
                        ext = Path(p).suffix.lower()
                        if ext in IMAGE_EXTS:
                            img_bytes = self._read_local_image_file(p)
                            if img_bytes:
                                return {
                                    'type': 'image',
                                    'data': img_bytes,
                                    'preview': '',
                                    'file_paths': [p],
                                }
                    except Exception as e:
                        log.debug("image file read failed: %s", e)

                # Multiple files or non-image → store as file entry
                return {
                    'type': 'file',
                    'data': b'',
                    'file_paths': real_files,
                    'preview': '',
                }
            except Exception as e:
                log.debug("file extraction failed: %s", e)
                return None

        # ── 2. Clipboard image (screenshot, WeChat image, paste) ──────
        if kind == 'image':
            try:
                img = mime.imageData()
                if img is not None and not img.isNull():
                    png_bytes = self._encode_image_to_png(img)
                    if png_bytes:
                        return {
                            'type': 'image',
                            'data': png_bytes,
                            'preview': '',
                        }
            except Exception as e:
                log.debug("image extraction failed: %s", e)
            return None

        # ── 3. Plain text ─────────────────────────────────────────────
        if kind == 'text':
            try:
                text = mime.text()
                if text and text.strip():
                    # Cap at 4 MB to avoid memory issues
                    if len(text) > 4 * 1024 * 1024:
                        text = text[:4 * 1024 * 1024]
                    return {
                        'type': 'text',
                        'data': text.encode('utf-8', errors='replace'),
                        'preview': text[:200],
                    }
            except Exception as e:
                log.debug("text extraction failed: %s", e)
            return None

        # ── 4. HTML (rich-text from browser / Office) ─────────────────
        if kind == 'html':
            try:
                from PySide6.QtGui import QTextDocumentFragment
                html = mime.html()
                if html:
                    plain = QTextDocumentFragment.fromHtml(html).toPlainText()
                    if plain and plain.strip():
                        if len(plain) > 4 * 1024 * 1024:
                            plain = plain[:4 * 1024 * 1024]
                        return {
                            'type': 'text',
                            'data': plain.encode('utf-8', errors='replace'),
                            'preview': plain[:200],
                        }
            except Exception as e:
                log.debug("html extraction failed: %s", e)
            return None

        return None
