"""Search bar widget for ClipCache with permanent icon."""

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QWidget, QLineEdit, QLabel, QHBoxLayout


class SearchBar(QWidget):
    """A search input with debounced textChanged signal and permanent icon."""

    search_requested = Signal(str)  # Emitted after debounce

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("searchBarContainer")

        # Main layout
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Search icon (permanent)
        self._icon_label = QLabel("🔍")
        self._icon_label.setObjectName("searchIcon")
        self._icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._icon_label)

        # Search input
        self._line_edit = QLineEdit()
        self._line_edit.setObjectName("searchInput")
        self._line_edit.setPlaceholderText("搜索剪贴板历史...")
        self._line_edit.setClearButtonEnabled(True)
        layout.addWidget(self._line_edit, stretch=1)

        # Debounce timer: wait 250ms after user stops typing before searching
        self._debounce_timer = QTimer(self)
        self._debounce_timer.setSingleShot(True)
        self._debounce_timer.timeout.connect(self._emit_search)

        self._line_edit.textChanged.connect(self._on_text_changed)

    def _on_text_changed(self, text: str):
        """Restart the debounce timer on each keystroke."""
        self._debounce_timer.stop()
        self._debounce_timer.start(250)

    def _emit_search(self):
        """Emit the search request with the current text."""
        self.search_requested.emit(self._line_edit.text())

    def text(self) -> str:
        """Get the current text."""
        return self._line_edit.text()

    def setText(self, text: str):
        """Set the text."""
        self._line_edit.setText(text)

    def clear(self):
        """Clear the text."""
        self._line_edit.clear()

    def setFocus(self):
        """Set focus to the input."""
        self._line_edit.setFocus()
