"""History card widget for displaying a single clipboard entry.

Features:
- Adaptive height based on content (text cards grow to show full preview)
- Image cards show a rounded thumbnail loaded from the filesystem
- Click to copy to clipboard, drag to paste into external apps
- Pin/delete action buttons
"""

import os
import random

from PySide6.QtCore import Qt, Signal, QMimeData, QPoint, QSize, QUrl
from PySide6.QtGui import QPixmap, QImage, QDrag, QMouseEvent
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QVBoxLayout, QLabel, QPushButton,
    QSizePolicy, QApplication, QWidget
)

from .utils import format_timestamp, format_bytes, file_icon_for, get_logger

log = get_logger("history_card")

# Card sizing
TEXT_CARD_MIN_H = 48        # minimum height for text cards
IMAGE_CARD_MIN_H = 140      # fixed height for image cards (with thumbnail, size, time)
FILE_CARD_MIN_H = 140       # fixed height for file cards
THUMB_SIZE = 52             # thumbnail square side
TEXT_PREVIEW_CHARS = 200    # max characters in preview (display only, full text stored)


class HistoryCard(QFrame):
    """A card displaying a single clipboard history entry."""

    clicked = Signal(dict)       # Emitted when card body is clicked (copy)
    deleted = Signal(str)        # Emitted when delete button clicked (uuid)
    pin_toggled = Signal(str)    # Emitted when pin button clicked (uuid)
    drag_started = Signal(dict)  # Emitted when drag begins

    def __init__(self, entry: dict, store, skin: str = "cat", parent=None):
        super().__init__(parent)
        self.entry = entry
        self._store = store
        self._skin = skin
        self._drag_start_pos: QPoint | None = None

        self.setObjectName("card")
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        # ── Sizing ──
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(0)
        ctype = entry.get('content_type', 'text')
        if ctype == 'image':
            self.setMinimumHeight(IMAGE_CARD_MIN_H)
            self.setMaximumHeight(IMAGE_CARD_MIN_H)
        elif ctype == 'file':
            self.setMinimumHeight(FILE_CARD_MIN_H)
            self.setMaximumHeight(FILE_CARD_MIN_H)
        else:
            self.setMinimumHeight(TEXT_CARD_MIN_H)

        # Dynamic property for styling (pinned vs normal)
        self.setProperty("pinned", "true" if entry.get('pinned') else "false")
        self.style().unpolish(self)
        self.style().polish(self)

        self._setup_ui()

    # ── UI construction ─────────────────────────────────────────────

    def _setup_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 4, 4, 4)
        layout.setSpacing(4)
        layout.setSizeConstraint(QHBoxLayout.SizeConstraint.SetDefaultConstraint)

        content_type = self.entry.get('content_type', 'text')

        # Enable mouse tracking for drag detection
        self.setMouseTracking(True)
        # Install event filter on self to capture mouse events from child widgets
        self.installEventFilter(self)

        # ── Face decoration (random, skin-themed) ──
        from .palettes import get_kaomoji
        cat_faces = get_kaomoji(self._skin)
        cat_decor = QLabel(random.choice(cat_faces))
        cat_decor.setObjectName("catDecor")
        cat_decor.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        cat_decor.setFixedSize(80, 16)

        # ── Image thumbnail (image cards only) ──
        thumb_label = None
        if content_type == 'image':
            thumb_label = self._make_thumbnail()
        elif content_type == 'file':
            thumb_label = self._make_file_thumbnail()

        # ── Content area container ──
        content_widget = QWidget()
        content_widget.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        content_layout = QVBoxLayout(content_widget)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(2)

        content_layout.addWidget(cat_decor, alignment=Qt.AlignmentFlag.AlignLeft)

        if content_type == 'image':
            img_label = QLabel("📷 图片")
            img_label.setObjectName("cardImageLabel")
            img_label.setMinimumWidth(0)
            img_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            content_layout.addWidget(img_label)

            file_size = self.entry.get('file_size_bytes', 0)
            size_label = QLabel(f"大小: {format_bytes(file_size)}")
            size_label.setObjectName("cardImageSize")
            size_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            content_layout.addWidget(size_label)
        elif content_type == 'file':
            # File entry: show filenames and size
            try:
                stored_paths = self._store.get_entry_file_paths(self.entry)
            except Exception:
                stored_paths = []

            if stored_paths:
                # Display: first filename (or first few for multi-file entries)
                if len(stored_paths) == 1:
                    fname = os.path.basename(stored_paths[0])
                    # Remove UUID prefix to show original filename (format: {uuid}_{original_name})
                    parts = fname.split('_', 1)
                    display_name = parts[1] if len(parts) > 1 else fname
                    display_icon = file_icon_for(display_name)
                    filename_label = QLabel(f"{display_icon} {display_name}")
                else:
                    # Multi-file - extract original names from all paths
                    original_names = []
                    for p in stored_paths[:3]:
                        base = os.path.basename(p)
                        parts = base.split('_', 1)
                        original_names.append(parts[1] if len(parts) > 1 else base)
                    first_name = original_names[0]
                    display_icon = file_icon_for(first_name)
                    filename_label = QLabel(f"{display_icon} {len(stored_paths)} 个文件")
            else:
                filename_label = QLabel("📁 文件")

            filename_label.setObjectName("cardImageLabel")
            filename_label.setMinimumWidth(0)
            filename_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            filename_label.setWordWrap(True)
            # Allow label to expand vertically to show full content
            filename_label.setMinimumHeight(0)
            content_layout.addWidget(filename_label)

            # Show total file size
            total_size = self.entry.get('file_size_bytes', 0)
            size_label = QLabel(f"大小: {format_bytes(total_size)}")
            size_label.setObjectName("cardImageSize")
            size_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            content_layout.addWidget(size_label)

            # Multi-file: show names preview
            if stored_paths and len(stored_paths) > 1:
                names_preview = ", ".join(os.path.basename(p) for p in stored_paths[:2])
                if len(stored_paths) > 2:
                    names_preview += f" …"
                extra_label = QLabel(names_preview)
                extra_label.setObjectName("cardImageSize")
                extra_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
                content_layout.addWidget(extra_label)

        else:
            # Text preview
            preview_text = self.entry.get('text_preview', '') or ''
            if len(preview_text) > TEXT_PREVIEW_CHARS:
                truncated = preview_text[:TEXT_PREVIEW_CHARS]
                last_space = truncated.rfind(' ')
                last_newline = truncated.rfind('\n')
                break_point = max(last_space, last_newline)
                if break_point > TEXT_PREVIEW_CHARS * 0.8:
                    truncated = truncated[:break_point]
                preview_text = truncated + " …"

            preview_label = QLabel(preview_text)
            preview_label.setObjectName("cardPreview")
            preview_label.setWordWrap(True)
            preview_label.setMinimumWidth(0)
            preview_label.setSizePolicy(
                QSizePolicy.Policy.Ignored,
                QSizePolicy.Policy.Preferred
            )
            content_layout.addWidget(preview_label)

        # Timestamp
        ts = self.entry.get('timestamp', 0)
        time_label = QLabel(format_timestamp(ts))
        time_label.setObjectName("cardTime")
        time_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        content_layout.addWidget(time_label)

        layout.addWidget(content_widget, stretch=1)

        # ── Action buttons ──
        btn_layout = QVBoxLayout()
        btn_layout.setContentsMargins(0, 0, 0, 0)
        btn_layout.setSpacing(2)
        btn_layout.setSizeConstraint(QVBoxLayout.SizeConstraint.SetFixedSize)

        # Pin button
        is_pinned = self.entry.get('pinned', False)
        pin_icon = "📌" if is_pinned else "📍"
        self._pin_btn = QPushButton(pin_icon)
        self._pin_btn.setObjectName("pinBtn")
        self._pin_btn.setToolTip("取消置顶" if is_pinned else "置顶")
        self._pin_btn.setProperty("pinned", "true" if is_pinned else "false")
        self._pin_btn.setFixedSize(28, 28)
        self._pin_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._pin_btn.clicked.connect(self._on_pin_clicked)
        btn_layout.addWidget(self._pin_btn)

        btn_layout.addStretch()

        # Delete button
        self._delete_btn = QPushButton("✕")
        self._delete_btn.setObjectName("deleteBtn")
        self._delete_btn.setToolTip("删除")
        self._delete_btn.setFixedSize(28, 28)
        self._delete_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._delete_btn.clicked.connect(self._on_delete_clicked)
        btn_layout.addWidget(self._delete_btn)

        btn_widget = QWidget()
        btn_widget.setLayout(btn_layout)
        btn_widget.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Minimum)
        btn_widget.setFixedWidth(32)
        layout.addWidget(btn_widget)

        # Insert thumbnail at front AFTER content layout is built
        # (must be after so we can insert at index 0)
        if thumb_label is not None:
            layout.insertWidget(0, thumb_label)

        # ── Drag overlay layer (transparent, covers only left content area, not buttons) ──
        self._drag_overlay = QWidget(self)
        self._drag_overlay.setObjectName("dragOverlay")
        self._drag_overlay.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
        self._drag_overlay.setCursor(Qt.CursorShape.OpenHandCursor)
        # Install event filter to capture drag overlay's mouse events
        self._drag_overlay.installEventFilter(self)
        # Store reference to button widget for overlay sizing
        self._btn_widget = btn_widget
        # The overlay will be resized in resizeEvent

    def resizeEvent(self, event):
        """Handle resize to ensure width stays constrained and drag overlay covers only content area."""
        # Resize drag overlay to cover left 70% of card, leaving right 30% for buttons
        if hasattr(self, '_drag_overlay'):
            overlay_width = int(self.width() * 0.7)  # Cover left 70%
            self._drag_overlay.setGeometry(0, 0, overlay_width, self.height())
            self._drag_overlay.raise_()  # Keep on top of content area
        if self.parentWidget():
            max_width = self.parentWidget().width() - 20  # Account for margins
            if self.width() > max_width:
                self.setFixedWidth(max_width)
        super().resizeEvent(event)

    def _make_thumbnail(self) -> QLabel | None:
        """Create a rounded thumbnail label for image entries.

        Resolves the DB-relative file_path against the store's data
        directory, loads the image, and scales it to THUMB_SIZE.
        Returns the thumbnail QLabel, or None on failure.
        """
        file_path = self.entry.get('file_path', '')
        if not file_path:
            return None

        # DB stores relative paths (images/uuid.png); resolve against data dir
        full_path = self._store.get_data_dir() / file_path

        try:
            # Use QImageReader for robustness — handles corrupted files,
            # wrong formats, etc., without raising
            from PySide6.QtGui import QImageReader
            reader = QImageReader(str(full_path))
            reader.setAutoTransform(True)
            image = reader.read()
            if image.isNull():
                return None

            pixmap = QPixmap.fromImage(image)
            if pixmap.isNull():
                return None

            pixmap = pixmap.scaled(
                THUMB_SIZE, THUMB_SIZE,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation
            )

            thumb = QLabel()
            thumb.setObjectName("cardThumbnail")
            thumb.setPixmap(pixmap)
            thumb.setFixedSize(THUMB_SIZE, THUMB_SIZE)
            thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
            return thumb
        except Exception:
            return None

    def _make_file_thumbnail(self) -> QLabel | None:
        """Create a system file icon thumbnail for file entries."""
        stored_paths = self._store.get_entry_file_paths(self.entry)
        if not stored_paths:
            return None

        from PySide6.QtWidgets import QFileIconProvider

        # Get system icon for the first file
        first_path = stored_paths[0]
        file_info = __import__('PySide6.QtCore', fromlist=['QFileInfo']).QFileInfo(first_path)
        icon_provider = QFileIconProvider()
        icon = icon_provider.icon(file_info)

        # Create pixmap from icon
        thumb = QLabel()
        thumb.setObjectName("cardThumbnail")
        thumb.setFixedSize(THUMB_SIZE, THUMB_SIZE)
        thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)

        if not icon.isNull():
            # Scale icon to fit thumbnail size
            pixmap = icon.pixmap(THUMB_SIZE - 8, THUMB_SIZE - 8)
            thumb.setPixmap(pixmap)
        else:
            # Fallback to emoji
            first_name = os.path.basename(stored_paths[0])
            emoji_icon = file_icon_for(first_name)
            thumb.setText(emoji_icon)
            thumb.setStyleSheet("font-size: 30px;")

        return thumb

    # ── Mouse / interaction ─────────────────────────────────────────

    def showEvent(self, event):
        """Ensure drag overlay is properly positioned when card is shown."""
        super().showEvent(event)
        if hasattr(self, '_drag_overlay'):
            overlay_width = int(self.width() * 0.7)  # Cover left 70%
            self._drag_overlay.setGeometry(0, 0, overlay_width, self.height())
            self._drag_overlay.raise_()  # Keep on top of content area

    def eventFilter(self, obj, event):
        """Filter mouse events from child widgets and drag overlay to enable drag."""
        # Handle drag overlay events (only if overlay exists)
        if hasattr(self, '_drag_overlay') and obj == self._drag_overlay:
            if event.type() in (event.Type.MouseButtonPress, event.Type.MouseMove,
                               event.Type.MouseButtonRelease):
                if event.type() == event.Type.MouseButtonPress:
                    self.mousePressEvent(event)
                    return True  # Consume the event
                elif event.type() == event.Type.MouseMove:
                    self.mouseMoveEvent(event)
                    return True
                elif event.type() == event.Type.MouseButtonRelease:
                    self.mouseReleaseEvent(event)
                    return True
            return super().eventFilter(obj, event)

        # Don't filter events from self
        if obj == self:
            return super().eventFilter(obj, event)

        # Forward mouse press/move/release from other children to self
        if event.type() in (event.Type.MouseButtonPress, event.Type.MouseMove,
                           event.Type.MouseButtonRelease):
            if event.type() == event.Type.MouseButtonPress:
                self.mousePressEvent(event)
                return True  # Consume the event
            elif event.type() == event.Type.MouseMove:
                self.mouseMoveEvent(event)
                return True
            elif event.type() == event.Type.MouseButtonRelease:
                self.mouseReleaseEvent(event)
                return True

        return super().eventFilter(obj, event)

    def mousePressEvent(self, event: QMouseEvent):
        """Record press position for click-vs-drag detection."""
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_start_pos = event.position().toPoint()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent):
        """Initiate drag if mouse has moved far enough."""
        if self._drag_start_pos is None:
            return

        delta = event.position().toPoint() - self._drag_start_pos
        if delta.manhattanLength() < 10:
            return

        self._drag_start_pos = None
        self._start_drag()

    def mouseReleaseEvent(self, event: QMouseEvent):
        """Click (not drag) → emit clicked for copy-to-clipboard."""
        if self._drag_start_pos is not None:
            self._drag_start_pos = None
            self.clicked.emit(self.entry)
        super().mouseReleaseEvent(event)

    def _start_drag(self):
        """Initiate a drag-and-drop operation to external apps.

        Provides multiple MIME formats for maximum compatibility with target apps.
        Designed to never hang — every I/O step is guarded.
        """
        entry = self.entry
        if not entry:
            return

        from PySide6.QtCore import QUrl, QMimeData
        from PySide6.QtGui import QImage, QPixmap, QDrag
        from PySide6.QtWidgets import QApplication

        mime_data = QMimeData()
        content_type = entry.get('content_type', 'text')

        try:
            if content_type == 'text':
                content_bytes = self._store.read_entry_content(entry)
                if content_bytes:
                    try:
                        full_text = content_bytes.decode('utf-8', errors='replace')
                        mime_data.setText(full_text)
                        # Don't set HTML — most apps prefer plain text; setting
                        # both can confuse paste in some apps.
                    except Exception:
                        pass

            elif content_type == 'image':
                file_path = entry.get('file_path', '')
                if file_path:
                    full_path = self._store.get_data_dir() / file_path
                    try:
                        # Only set the file URL — this is what every
                        # windows app (Office, Paint, Explorer) understands
                        # for image paste. Loading very large images into
                        # QImage here could hang the UI.
                        url = QUrl.fromLocalFile(str(full_path))
                        mime_data.setUrls([url])
                    except Exception:
                        pass

            elif content_type == 'file':
                try:
                    stored_paths = self._store.get_entry_file_paths(entry)
                    if stored_paths:
                        urls = [QUrl.fromLocalFile(p) for p in stored_paths]
                        mime_data.setUrls(urls)
                        # Also provide text (path list) as fallback
                        mime_data.setText('\n'.join(stored_paths))
                except Exception:
                    pass
        except Exception:
            return

        # If we have nothing to offer, bail out silently — never execute
        # a drag with empty mime data (it hangs some targets).
        if not mime_data.hasText() and not mime_data.hasUrls():
            return

        try:
            drag = QDrag(self)
            drag.setMimeData(mime_data)

            # Drag preview — scaled to avoid huge pixmaps
            preview_pix = self.grab()
            if preview_pix.width() > 180:
                preview_pix = preview_pix.scaledToWidth(
                    180, Qt.TransformationMode.SmoothTransformation
                )
            drag.setPixmap(preview_pix)
            drag.setHotSpot(QPoint(preview_pix.width() // 2, preview_pix.height() // 2))

            self.drag_started.emit(entry)
            # exec() is modal but this is expected for drag; wrapping in
            # try/except prevents Qt exceptions from leaking.
            try:
                drag.exec(Qt.DropAction.CopyAction)
            except Exception:
                pass
        except Exception:
            pass

    # ── Button callbacks ────────────────────────────────────────────

    def _on_pin_clicked(self):
        self.pin_toggled.emit(self.entry['uuid'])

    def _on_delete_clicked(self):
        self.deleted.emit(self.entry['uuid'])

    # ── Public API ──────────────────────────────────────────────────

    def update_pin_state(self, pinned: bool):
        """Update the pin button appearance after toggle."""
        self.entry['pinned'] = pinned
        pin_icon = "📌" if pinned else "📍"
        self._pin_btn.setText(pin_icon)
        self._pin_btn.setToolTip("取消置顶" if pinned else "置顶")
        self._pin_btn.setProperty("pinned", "true" if pinned else "false")
        self.setProperty("pinned", "true" if pinned else "false")

        # Refresh styling
        self._pin_btn.style().unpolish(self._pin_btn)
        self._pin_btn.style().polish(self._pin_btn)
        self.style().unpolish(self)
        self.style().polish(self)