"""Main floating window for ClipCache — frosted glass cute design."""

import sys
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QPoint, QPointF
from PySide6.QtGui import (
    QMouseEvent, QKeyEvent, QFont, QPainter, QColor, QPen, QBrush,
    QLinearGradient, QPainterPath, QPolygonF, QPixmap
)
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QScrollArea, QFrame, QApplication, QDialog,
    QDialogButtonBox, QComboBox, QCheckBox, QFormLayout, QSizePolicy
)

from .search_bar import SearchBar
from .history_card import HistoryCard
from .utils import format_bytes
from .palettes import SKIN_LABELS, SCHEME_LABELS
from .version import __version__

# Window dimensions
WINDOW_W = 330
WINDOW_H = 460


class SettingsDialog(QDialog):
    """Settings dialog for configuring ClipCache."""

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self._settings = settings
        self._main_window = parent
        self.setObjectName("settingsDialog")
        self.setWindowTitle("设置 · 黏黏 ClipCache")
        self.setFixedSize(340, 360)
        self.setWindowFlags(
            Qt.WindowType.Dialog |
            Qt.WindowType.WindowCloseButtonHint |
            Qt.WindowType.WindowTitleHint
        )

        layout = QFormLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(24, 20, 24, 20)

        # Skin selection
        self._skin_combo = QComboBox()
        for key, label in SKIN_LABELS.items():
            self._skin_combo.addItem(label, key)
        current_skin = self._settings.get_skin()
        for i in range(self._skin_combo.count()):
            if self._skin_combo.itemData(i) == current_skin:
                self._skin_combo.setCurrentIndex(i)
                break
        layout.addRow("悬浮球外观：", self._skin_combo)

        # Color scheme selection
        self._scheme_combo = QComboBox()
        for key, label in SCHEME_LABELS.items():
            self._scheme_combo.addItem(label, key)
        current_scheme = self._settings.get_color_scheme()
        for i in range(self._scheme_combo.count()):
            if self._scheme_combo.itemData(i) == current_scheme:
                self._scheme_combo.setCurrentIndex(i)
                break
        layout.addRow("配色方案：", self._scheme_combo)

        # Retention days
        self._retention_combo = QComboBox()
        self._retention_combo.addItem("1 天", 1)
        self._retention_combo.addItem("3 天 (推荐)", 3)
        self._retention_combo.addItem("5 天", 5)
        current_days = self._settings.get_retention_days()
        for i in range(self._retention_combo.count()):
            if self._retention_combo.itemData(i) == current_days:
                self._retention_combo.setCurrentIndex(i)
                break
        layout.addRow("保留天数：", self._retention_combo)

        # Auto-start
        self._autostart_check = QCheckBox("开机自动启动")
        self._autostart_check.setChecked(self._settings.get_autostart())
        layout.addRow("", self._autostart_check)

        # Buttons
        button_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok |
            QDialogButtonBox.StandardButton.Cancel
        )
        button_box.accepted.connect(self._save_and_close)
        button_box.rejected.connect(self.reject)
        layout.addRow(button_box)

    def _save_and_close(self):
        """Save settings and close."""
        days = self._retention_combo.currentData()
        self._settings.set_retention_days(days)

        new_skin = self._skin_combo.currentData()
        new_scheme = self._scheme_combo.currentData()
        new_autostart = self._autostart_check.isChecked()

        skin_changed = new_skin != self._settings.get_skin()
        scheme_changed = new_scheme != self._settings.get_color_scheme()
        autostart_changed = new_autostart != self._settings.get_autostart()

        self._settings.set_skin(new_skin)
        self._settings.set_color_scheme(new_scheme)

        if autostart_changed:
            self._settings.set_autostart(new_autostart)
            from .system_tray import SystemTray
            SystemTray.setup_autostart(new_autostart)

        # Apply changes to main window
        if self._main_window:
            if scheme_changed:
                self._main_window.reload_theme()
            if skin_changed:
                self._main_window._rebuild_floating_ball()

        self.accept()


class MainWindow(QWidget):
    """The main floating window — frosted glass, compact, cute."""

    def __init__(self, store, settings, monitor, parent=None):
        super().__init__(parent)
        self._store = store
        self._settings = settings
        self._monitor = monitor
        self._cards: list[HistoryCard] = []
        self._drag_pos: QPoint | None = None
        self._scroll = None
        self._current_search: str = ""
        self._floating_ball: QWidget | None = None  # floating ball widget
        self._is_ball_mode = False
        self._refreshing = False  # Guard against nested refresh_card_list calls
        self._focused_card = None  # Currently focused card for keyboard nav

        self.setObjectName("mainWindow")
        self.setWindowTitle(f"黏黏 ClipCache v{__version__}")
        self.setFixedSize(WINDOW_W, WINDOW_H)

        # Semi-transparent frameless always-on-top window
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool
        )

        self._setup_ui()
        self._apply_theme()

        # Restore saved position or default to top-right
        saved_x, saved_y = self._settings.get_window_position()
        if saved_x is not None and saved_y is not None:
            self.move(saved_x, saved_y)
        else:
            screen = QApplication.primaryScreen()
            if screen:
                geo = screen.availableGeometry()
                self.move(geo.right() - WINDOW_W - 20, geo.top() + 50)

        # Initial load
        self.refresh_card_list()

    def _setup_ui(self):
        """Build the UI — transparent window with a central frosted container."""
        # Outer layout (no margins — transparency needs edge-to-edge)
        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(0, 0, 0, 0)
        outer_layout.setSpacing(0)

        # Central frame — the visible frosted card
        central = QFrame()
        central.setObjectName("centralFrame")
        central_layout = QVBoxLayout(central)
        central_layout.setContentsMargins(0, 0, 0, 0)
        central_layout.setSpacing(0)

        # --- Title bar ---
        title_bar = QWidget()
        title_bar.setObjectName("titleBar")
        title_bar.setFixedHeight(38)
        title_bar.mousePressEvent = self._title_press
        title_bar.mouseMoveEvent = self._title_move
        title_bar.mouseReleaseEvent = self._title_release

        title_layout = QHBoxLayout(title_bar)
        title_layout.setContentsMargins(14, 0, 8, 0)
        title_layout.setSpacing(4)

        icon_label = QLabel("🧊")
        icon_label.setFixedWidth(20)
        title_layout.addWidget(icon_label)

        title_label = QLabel("黏黏 ClipCache")
        title_label.setObjectName("titleLabel")
        title_layout.addWidget(title_label)

        title_layout.addStretch()

        # Settings
        btn_settings = QPushButton()
        btn_settings.setText("⚙")
        btn_settings.setToolTip("设置")
        btn_settings.setFixedSize(26, 26)
        btn_settings.setObjectName("titleBtn")
        btn_settings.clicked.connect(self.show_settings)
        title_layout.addWidget(btn_settings)

        # Minimize → floating ball mode
        btn_min = QPushButton()
        btn_min.setText("▁")
        btn_min.setToolTip("收起为悬浮球")
        btn_min.setFixedSize(26, 26)
        btn_min.setObjectName("titleBtn")
        btn_min.clicked.connect(self._toggle_floating_ball)
        title_layout.addWidget(btn_min)

        # Close
        btn_close = QPushButton()
        btn_close.setText("✕")
        btn_close.setToolTip("关闭窗口")
        btn_close.setFixedSize(26, 26)
        btn_close.setObjectName("titleBtn")
        btn_close.clicked.connect(self.hide)
        title_layout.addWidget(btn_close)

        central_layout.addWidget(title_bar)

        # --- Search bar ---
        self._search_bar = SearchBar()
        self._search_bar.search_requested.connect(self._on_search)
        central_layout.addWidget(self._search_bar)

        # --- Scrollable card area ---
        self._scroll = QScrollArea()
        self._scroll.setObjectName("cardArea")
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setAlignment(Qt.AlignmentFlag.AlignLeft)

        self._card_container = QWidget()
        self._card_container.setObjectName("cardContainer")
        self._card_container.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self._card_layout = QVBoxLayout(self._card_container)
        self._card_layout.setContentsMargins(0, 4, 0, 4)
        self._card_layout.setSpacing(1)
        self._card_layout.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self._card_layout.addStretch()

        # Pinned section indicator
        self._pinned_header = QLabel("📌 已置顶")
        self._pinned_header.setStyleSheet(
            "color: rgba(255, 143, 0, 180); font-size: 11px; font-weight: 600; "
            "padding: 6px 14px 2px 14px; background: transparent;"
        )
        self._pinned_header.setVisible(False)
        self._card_layout.insertWidget(0, self._pinned_header)

        self._scroll.setWidget(self._card_container)
        central_layout.addWidget(self._scroll, stretch=1)

        # --- Status bar ---
        status_bar = QWidget()
        status_bar.setObjectName("statusBar")
        status_bar.setFixedHeight(30)

        status_layout = QHBoxLayout(status_bar)
        status_layout.setContentsMargins(14, 0, 14, 0)

        self._status_label = QLabel()
        status_layout.addWidget(self._status_label)

        # Add stretch to push the author label to the right
        status_layout.addStretch()

        # Author label
        author_label = QLabel("By 彤子酱 ^⦁᎑-^ ੭")
        author_label.setObjectName("authorLabel")
        status_layout.addWidget(author_label)

        central_layout.addWidget(status_bar)

        # Add central frame to outer layout
        outer_layout.addWidget(central)

    def _apply_theme(self):
        """Load the QSS stylesheet with the current color scheme."""
        from .utils import get_resource_path
        from .palettes import apply_palette
        theme_path = get_resource_path("resources/styles/theme.qss")
        try:
            with open(theme_path, 'r', encoding='utf-8') as f:
                template = f.read()
            scheme = self._settings.get_color_scheme()
            qss = apply_palette(template, scheme)
            self.setStyleSheet(qss)
        except FileNotFoundError as e:
            from .utils import get_logger
            get_logger("main_window").debug("theme file not found: %s", e)

    def reload_theme(self):
        """Reload the QSS theme with current color scheme. Called after settings change."""
        self._apply_theme()

    # --- Window dragging ---

    def _title_press(self, event: QMouseEvent):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = event.globalPosition().toPoint()

    def _title_move(self, event: QMouseEvent):
        if self._drag_pos is not None:
            self.move(self.pos() + event.globalPosition().toPoint() - self._drag_pos)
            self._drag_pos = event.globalPosition().toPoint()

    def _title_release(self, event: QMouseEvent):
        self._drag_pos = None

    def save_position(self):
        """Save window position for next launch."""
        if self._is_ball_mode and self._floating_ball is not None:
            pos = self._floating_ball.pos()
        else:
            pos = self.pos()
        self._settings.save_window_position(pos.x(), pos.y())

    # --- Settings ---

    def show_settings(self):
        """Open the settings dialog."""
        dialog = SettingsDialog(self._settings, self)
        dialog.exec()
        self.refresh_card_list()
        self._update_status()

    # --- Keyboard shortcuts ---

    def keyPressEvent(self, event: QKeyEvent):
        """Handle keyboard shortcuts for power-user navigation."""
        key = event.key()
        modifiers = event.modifiers()

        # Ctrl+F: focus search bar
        if key == Qt.Key.Key_F and modifiers == Qt.KeyboardModifier.ControlModifier:
            self._search_bar.setFocus()
            return

        # Escape: clear search or deselect card
        if key == Qt.Key.Key_Escape:
            if self._current_search:
                self._search_bar.clear()
                self._on_search("")
            elif self._focused_card is not None:
                self._set_focused_card(None)
            return

        # Card-level shortcuts (only when a card is focused)
        if self._focused_card is not None:
            if key == Qt.Key.Key_Return or key == Qt.Key.Key_Enter:
                # Copy focused card
                self._on_card_clicked(self._focused_card.entry)
                return
            if key == Qt.Key.Key_Delete or key == Qt.Key.Key_Backspace:
                # Delete focused card
                uuid = self._focused_card.entry.get('uuid', '')
                self._on_card_deleted(uuid)
                return
            if key == Qt.Key.Key_D and modifiers == Qt.KeyboardModifier.ControlModifier:
                # Toggle pin on focused card
                uuid = self._focused_card.entry.get('uuid', '')
                self._on_card_pin_toggled(uuid)
                return
            if key == Qt.Key.Key_Up or key == Qt.Key.Key_Down:
                # Navigate between cards
                self._navigate_focus(key)
                return

        super().keyPressEvent(event)

    def _set_focused_card(self, card):
        """Set the currently focused card and update visual state."""
        if self._focused_card is card:
            return
        # Unfocus previous
        if self._focused_card is not None:
            self._focused_card.setProperty("focused", "false")
            self._focused_card.style().unpolish(self._focused_card)
            self._focused_card.style().polish(self._focused_card)
        # Focus new
        self._focused_card = card
        if card is not None:
            card.setProperty("focused", "true")
            card.style().unpolish(card)
            card.style().polish(card)
            # Ensure focused card is visible in scroll area
            if self._scroll is not None:
                self._scroll.ensureWidgetVisible(card, 0, 20)

    def _navigate_focus(self, key: int):
        """Move focus up/down between visible cards."""
        visible_cards = [c for c in self._cards if c.isVisible()]
        if not visible_cards:
            return
        if self._focused_card is None or self._focused_card not in visible_cards:
            # Focus first card
            self._set_focused_card(visible_cards[0])
            return
        idx = visible_cards.index(self._focused_card)
        if key == Qt.Key.Key_Down:
            if idx + 1 < len(visible_cards):
                self._set_focused_card(visible_cards[idx + 1])
        elif key == Qt.Key.Key_Up:
            if idx - 1 >= 0:
                self._set_focused_card(visible_cards[idx - 1])

    # --- Floating ball mode ---

    def _toggle_floating_ball(self):
        """Toggle between full window and floating ball."""
        if self._is_ball_mode:
            self._expand_from_ball()
        else:
            self._collapse_to_ball()

    def _collapse_to_ball(self):
        """Collapse main window into a draggable floating ball at the minimize button position."""
        if self._floating_ball is None:
            self._create_floating_ball()

        # Position ball at the minimize button's global position
        # Find minimize button by its tooltip text (more reliable than objectName)
        btn_min = None
        for child in self.findChildren(QPushButton):
            if child.toolTip() and "悬浮球" in child.toolTip():
                btn_min = child
                break

        if btn_min:
            ball_pos = btn_min.mapToGlobal(btn_min.rect().topRight())
            ball_pos += QPoint(4, -16)
        else:
            ball_pos = self.pos() + QPoint(self.width() - 80, 10)

        self.hide()
        self._floating_ball.move(ball_pos)
        self._floating_ball.show()
        self._is_ball_mode = True

    def _expand_from_ball(self):
        """Expand from floating ball back to full window — window appears at ball's bottom-left."""
        if self._floating_ball is not None:
            # Position: window's top-right corner near the ball, so ball is at top-right of window
            ball_pos = self._floating_ball.pos()
            win_x = ball_pos.x() - self.width() + 64  # 64 = ball width
            win_y = ball_pos.y() + 64                   # below the ball
            self._floating_ball.hide()
            self.move(win_x, win_y)
        else:
            self.move(0, 0)

        self.show()
        self.raise_()
        self.activateWindow()
        self._is_ball_mode = False

    def _rebuild_floating_ball(self):
        """Destroy and recreate floating ball with the new skin image."""
        if self._floating_ball is not None:
            was_visible = self._floating_ball.isVisible()
            pos = self._floating_ball.pos() if was_visible else None
            was_ball_mode = self._is_ball_mode
            self._floating_ball.hide()
            self._floating_ball.deleteLater()
            self._floating_ball = None
            self._is_ball_mode = False
            if was_ball_mode and was_visible:
                self._create_floating_ball()
                if pos:
                    self._floating_ball.move(pos)
                self._floating_ball.show()
                self._is_ball_mode = True

    def _create_floating_ball(self):
        """Create floating ball using the selected skin PNG image."""
        from .palettes import SKIN_IMAGES

        ball = QWidget(None)
        ball.setObjectName("floatingBall")
        ball.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool
        )
        ball.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        img_label = QLabel(ball)

        # Determine which image file to use based on skin setting
        skin = self._settings.get_skin()
        filename = SKIN_IMAGES.get(skin, "ball.png")

        # Resolve image path — look in data dir, then bundled resources
        from .utils import get_data_dir, get_resource_path
        img_path = get_data_dir() / filename

        # Fallback: check resources/skins/ (source tree or bundled)
        if not img_path.exists():
            resource_skin = Path(get_resource_path(f"resources/skins/{filename}"))
            if resource_skin.exists():
                img_path = resource_skin

        # Fallback for dev mode: check dist/clipcache_data/
        if not img_path.exists():
            dev_candidates = [
                Path(__file__).resolve().parent.parent / "dist" / "clipcache_data" / filename,
                Path("dist") / "clipcache_data" / filename,
                Path("clipcache_data") / filename,
            ]
            for c in dev_candidates:
                if c.exists():
                    img_path = c
                    break

        pixmap = QPixmap(str(img_path))
        if not pixmap.isNull():
            # Scale to 80px max dimension, keep aspect ratio
            scaled = pixmap.scaled(80, 80, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            img_label.setPixmap(scaled)
            ball.setFixedSize(scaled.size())   # widget size = actual image size
        else:
            # Fallback: use default ball.png from the same data dir
            fallback_path = get_data_dir() / "ball.png"
            fallback_pixmap = QPixmap(str(fallback_path))
            if not fallback_pixmap.isNull():
                scaled = fallback_pixmap.scaled(80, 80, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                img_label.setPixmap(scaled)
                ball.setFixedSize(scaled.size())
            else:
                # Last resort: pink circle with transparency
                pixmap = QPixmap(80, 80)
                pixmap.fill(QColor(0, 0, 0, 0))
                painter = QPainter(pixmap)
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                painter.setBrush(QColor(255, 182, 203))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawEllipse(4, 4, 72, 72)
                painter.end()
                img_label.setPixmap(pixmap)
                ball.setFixedSize(80, 80)

        img_label.setGeometry(0, 0, ball.width(), ball.height())
        img_label.setScaledContents(False)  # never stretch

        # Ball drag support
        ball._ball_drag_pos = QPoint()
        ball._press_start = None

        def ball_press_with_timer(event: QMouseEvent):
            if event.button() == Qt.MouseButton.LeftButton:
                ball._press_start = event.globalPosition().toPoint()
                ball._ball_drag_pos = event.globalPosition().toPoint()

        def ball_move(event: QMouseEvent):
            if ball._ball_drag_pos is not None:
                ball.move(ball.pos() + event.globalPosition().toPoint() - ball._ball_drag_pos)
                ball._ball_drag_pos = event.globalPosition().toPoint()

        def ball_release_with_timer(event: QMouseEvent):
            if event.button() == Qt.MouseButton.LeftButton and ball._press_start is not None:
                delta = event.globalPosition().toPoint() - ball._press_start
                if delta.manhattanLength() < 10:  # click, not drag → expand
                    self._expand_from_ball()
            ball._ball_drag_pos = None
            ball._press_start = None

        ball.mousePressEvent = ball_press_with_timer
        ball.mouseMoveEvent = ball_move
        ball.mouseReleaseEvent = ball_release_with_timer
        ball.mouseDoubleClickEvent = lambda e: None

        self._floating_ball = ball

    # --- Card list management ---

    def refresh_card_list(self, search_query: str = ""):
        """Rebuild all cards from the store.

        Records the scroll position before rebuilding and restores it after,
        so deleting entries doesn't jump the view around.
        Guarded against re-entry to prevent nested rebuilds from processEvents().
        """
        # Re-entry guard — prevent nested calls from processEvents() or rapid triggers
        if self._refreshing:
            return
        self._refreshing = True

        # Clear focused card since widgets will be rebuilt
        self._set_focused_card(None)

        try:
            # Save current scroll position before rebuilding
            saved_scroll_pos = 0
            if self._scroll is not None:
                saved_scroll_pos = self._scroll.verticalScrollBar().value()

            # Save current search query
            self._current_search = search_query

            # Schedule all existing cards for deletion
            for card in self._cards:
                card.deleteLater()
            self._cards.clear()

            # Completely clear the layout (removes cards, stretch, and any stray items)
            while self._card_layout.count() > 0:
                item = self._card_layout.takeAt(0)
                if item is None:
                    break
                widget = item.widget()
                # Don't delete _pinned_header — we'll re-add it
                if widget is not None and widget is not self._pinned_header:
                    widget.setParent(None)

            # Re-add pinned header at the top
            entries = self._store.get_entries(limit=200, search_query=search_query)
            pinned = [e for e in entries if e.get('pinned')]
            unpinned = [e for e in entries if not e.get('pinned')]

            has_pinned = len(pinned) > 0
            self._pinned_header.setVisible(has_pinned)
            self._card_layout.addWidget(self._pinned_header)

            # Add cards in order
            for entry in pinned:
                self._add_card(entry)
            for entry in unpinned:
                self._add_card(entry)

            self._card_layout.addStretch()
            self._update_status()

            # Restore scroll position — use deferred callback to avoid processEvents()
            if self._scroll is not None:
                def _restore_scroll():
                    vbar = self._scroll.verticalScrollBar()
                    max_val = vbar.maximum()
                    if saved_scroll_pos <= max_val:
                        vbar.setValue(saved_scroll_pos)
                    else:
                        vbar.setValue(max_val)
                QTimer.singleShot(0, _restore_scroll)
        finally:
            self._refreshing = False

    def _add_card(self, entry: dict, index: int = -1):
        """Create and add a card widget to the layout."""
        skin = self._settings.get_skin()
        card = HistoryCard(entry, self._store, skin=skin)
        # Use a closure to capture the card for focus tracking
        def _focus_this_card(entry, c=card):
            self._set_focused_card(c)
        card.clicked.connect(_focus_this_card)
        card.clicked.connect(self._on_card_clicked)
        card.deleted.connect(self._on_card_deleted)
        card.pin_toggled.connect(self._on_card_pin_toggled)
        card.drag_started.connect(self._on_drag_started)

        if index >= 0:
            self._card_layout.insertWidget(index, card)
        else:
            self._card_layout.addWidget(card)
        self._cards.append(card)

    def _on_search(self, query: str):
        self.refresh_card_list(search_query=query.strip() or "")

    # --- Card interactions ---

    def _on_card_clicked(self, entry: dict):
        """Copy entry content back to clipboard.

        Robust against: None/empty entry, missing blob files, broken DB data.
        Never hangs — all I/O is guarded with try/except.
        """
        if not entry:
            return

        from PySide6.QtCore import QMimeData, QUrl
        from PySide6.QtGui import QImage
        from PySide6.QtWidgets import QApplication

        ctype = entry.get('content_type', 'text')

        try:
            self._monitor.suppress_next()
        except Exception as e:
            from .utils import get_logger
            get_logger("main_window").debug("suppress_next failed: %s", e)

        clipboard = QApplication.clipboard()
        if clipboard is None:
            return

        try:
            if ctype == 'text':
                data = self._store.read_entry_content(entry)
                if data:
                    try:
                        text = data.decode('utf-8', errors='replace')
                        if text:
                            clipboard.setText(text)
                            self._show_toast("已复制 ✓")
                            return
                    except Exception as e:
                        from .utils import get_logger
                        get_logger("main_window").debug("text clipboard set failed: %s", e)
                self._show_toast("复制失败")

            elif ctype == 'image':
                file_path = entry.get('file_path', '')
                if file_path:
                    full = self._store.get_data_dir() / file_path
                    try:
                        if not full.is_file():
                            self._show_toast("图片已丢失")
                            return
                        url = QUrl.fromLocalFile(str(full))
                        mime = QMimeData()
                        mime.setUrls([url])
                        # Also set image data for apps that need it
                        img = QImage(str(full))
                        if not img.isNull():
                            mime.setImageData(img)
                        clipboard.setMimeData(mime)
                        self._show_toast("图片已复制 ✓")
                        return
                    except Exception as e:
                        from .utils import get_logger
                        get_logger("main_window").debug("image clipboard set failed: %s", e)
                self._show_toast("复制失败")

            elif ctype == 'file':
                try:
                    stored_paths = self._store.get_entry_file_paths(entry)
                    if stored_paths:
                        urls = [QUrl.fromLocalFile(p) for p in stored_paths]
                        mime = QMimeData()
                        mime.setUrls(urls)
                        # Also provide text (path list) as fallback
                        mime.setText('\n'.join(stored_paths))
                        clipboard.setMimeData(mime)
                        self._show_toast(f"{len(stored_paths)} 个文件已复制 ✓")
                        return
                except Exception as e:
                    from .utils import get_logger
                    get_logger("main_window").debug("file clipboard set failed: %s", e)
                self._show_toast("复制失败")
        except Exception as e:
            from .utils import get_logger
            get_logger("main_window").debug("_on_card_clicked failed: %s", e)
            self._show_toast("复制失败")

    def _on_card_deleted(self, uuid: str):
        self._store.delete_entry(uuid)
        # Find and remove just this card widget instead of rebuilding all
        deleted_card = None
        for card in self._cards:
            if card.entry.get('uuid') == uuid:
                self._cards.remove(card)
                self._card_layout.removeWidget(card)
                deleted_card = card
                break

        # Clear focus if the deleted card was focused; navigate to neighbor
        if deleted_card is not None:
            if self._focused_card is deleted_card:
                # Find a neighbor to focus: next card, or previous, or None
                visible = [c for c in self._cards if c.isVisible()]
                if visible:
                    self._set_focused_card(visible[0])
                else:
                    self._set_focused_card(None)
            deleted_card.deleteLater()

        # Update pinned header visibility
        has_pinned = any(c.entry.get('pinned') for c in self._cards)
        self._pinned_header.setVisible(has_pinned)

        self._update_status()

    def _on_card_pin_toggled(self, uuid: str):
        """Toggle pin state and reposition the card without full rebuild."""
        entry = self._store.get_entry_by_uuid(uuid)
        if not entry:
            return

        new_pinned = not entry.get('pinned')
        if new_pinned:
            self._store.pin_entry(uuid)
        else:
            self._store.unpin_entry(uuid)

        # Re-read entry to get the accurate pinned_at timestamp from DB
        entry = self._store.get_entry_by_uuid(uuid)
        if not entry:
            self.refresh_card_list(search_query=self._current_search)
            return

        # Find the card widget
        card = None
        for c in self._cards:
            if c.entry.get('uuid') == uuid:
                card = c
                break

        if not card:
            self.refresh_card_list(search_query=self._current_search)
            return

        # Update entry dict and card styling in place (no destroy/recreate)
        card.entry = entry
        card.update_pin_state(new_pinned)

        # Remove from layout, then re-insert at the correct position
        self._card_layout.removeWidget(card)

        # Build ordered list of other cards by pin status
        pinned_cards = [c for c in self._cards
                        if c is not card and c.entry.get('pinned')]
        unpinned_cards = [c for c in self._cards
                          if c is not card and not c.entry.get('pinned')]

        if new_pinned:
            # Insert among pinned cards sorted by pinned_at DESC
            insert_idx = 1  # right after pinned header
            pinned_at = entry.get('pinned_at', 0) or 0
            for pc in pinned_cards:
                pc_at = pc.entry.get('pinned_at', 0) or 0
                if pc_at > pinned_at:
                    insert_idx += 1
        else:
            # Insert among unpinned cards sorted by timestamp DESC
            pinned_count = len(pinned_cards)
            insert_idx = 1 + pinned_count  # after header + pinned section
            ts = entry.get('timestamp', 0) or 0
            for uc in unpinned_cards:
                uc_ts = uc.entry.get('timestamp', 0) or 0
                if uc_ts > ts:
                    insert_idx += 1

        self._card_layout.insertWidget(insert_idx, card)

        # Update pinned header visibility
        has_pinned = len(pinned_cards) + (1 if new_pinned else 0) > 0
        self._pinned_header.setVisible(has_pinned)

        self._update_status()

    def _on_drag_started(self, entry: dict):
        pass

    # --- Status ---

    def _update_status(self):
        count = self._store.get_entry_count()
        size = self._store.get_total_size_bytes()
        self._status_label.setText(f"共 {count} 条 · {format_bytes(size)} / 200 MB")

    def _show_toast(self, msg: str):
        self._status_label.setText(msg)
        QTimer.singleShot(1800, self._update_status)

    def add_new_entry(self, entry: dict):
        """Called when clipboard monitor detects new content."""
        if self._refreshing:
            return
        # If there's an active search, fall back to full refresh
        if self._current_search:
            self.refresh_card_list(search_query=self._current_search)
            return
        # Insert the new card at the top of the unpinned section
        pinned_count = sum(1 for c in self._cards if c.entry.get('pinned'))
        # insertWidget index: 1 for pinned header + pinned_count cards + new card position
        insert_idx = 1 + pinned_count
        self._add_card(entry, index=insert_idx)
        # Show pinned header if needed
        if entry.get('pinned'):
            self._pinned_header.setVisible(True)
        self._update_status()