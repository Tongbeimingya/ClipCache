"""System tray integration for ClipCache."""

import os
import sys
from pathlib import Path

from PySide6.QtGui import QIcon, QAction, QPixmap, QPainter, QColor, QFont
from PySide6.QtWidgets import QSystemTrayIcon, QMenu, QApplication


def _create_tray_icon() -> QIcon:
    """Create a simple tray icon programmatically (a clipboard with a heart)."""
    pixmap = QPixmap(32, 32)
    pixmap.fill(QColor(0, 0, 0, 0))  # Transparent background

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    # Draw clipboard body (rounded rect)
    painter.setBrush(QColor("#4FC3F7"))
    painter.setPen(QColor("#0288D1"))
    painter.drawRoundedRect(4, 6, 24, 22, 4, 4)

    # Draw clip at top
    painter.setBrush(QColor("#B3E5FC"))
    painter.setPen(QColor("#0288D1"))
    painter.drawRoundedRect(10, 2, 12, 8, 3, 3)

    # Draw heart on clipboard
    painter.setBrush(QColor("#FF80AB"))
    painter.setPen(QColor("#F50057"))
    font = QFont("Segoe UI", 10)
    painter.setFont(font)
    painter.drawText(4, 4, 24, 26, 0, "♥")

    painter.end()
    return QIcon(pixmap)


class SystemTray(QSystemTrayIcon):
    """System tray icon with context menu."""

    def __init__(self, main_window, app, settings, parent=None):
        super().__init__(parent)

        self._main_window = main_window
        self._app = app
        self._settings = settings

        self.setIcon(_create_tray_icon())
        self.setToolTip("黏黏 ClipCache - 剪贴板历史")

        # Context menu
        self._menu = QMenu()

        show_action = QAction("显示/隐藏", self._menu)
        show_action.triggered.connect(self._toggle_window)
        self._menu.addAction(show_action)

        self._menu.addSeparator()

        phrases_action = QAction("常用语库", self._menu)
        phrases_action.triggered.connect(self._main_window.show_phrase_library)
        self._menu.addAction(phrases_action)

        self._menu.addSeparator()

        settings_action = QAction("设置...", self._menu)
        settings_action.triggered.connect(self._show_settings)
        self._menu.addAction(settings_action)

        self._menu.addSeparator()

        quit_action = QAction("退出", self._menu)
        quit_action.triggered.connect(self._quit_app)
        self._menu.addAction(quit_action)

        self.setContextMenu(self._menu)

        # Left-click toggles window
        self.activated.connect(self._on_activated)

    def _on_activated(self, reason):
        """Handle tray icon activation."""
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self._toggle_window()
        elif reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self._toggle_window()

    def _toggle_window(self):
        """Toggle main window visibility."""
        if self._main_window.isVisible():
            if hasattr(self._main_window, "end_paste_session"):
                self._main_window.end_paste_session()
            else:
                self._main_window.hide()
        else:
            self._main_window.show()
            self._main_window.raise_()
            self._main_window.activateWindow()

    def _show_settings(self):
        """Show the settings dialog."""
        self._main_window.show_settings()

    def _quit_app(self):
        """Quit the application."""
        # Save window position before quitting
        self._main_window.save_position()
        self._app.quit()

    @staticmethod
    def setup_autostart(enabled: bool) -> bool:
        """Enable or disable auto-start with Windows.

        Creates or removes a shortcut in the Startup folder.
        """
        import subprocess

        startup_folder = Path(os.environ.get('APPDATA', '')) / \
            'Microsoft' / 'Windows' / 'Start Menu' / 'Programs' / 'Startup'
        shortcut_path = startup_folder / 'ClipCache.lnk'

        if enabled:
            # Create shortcut using PowerShell
            if getattr(sys, 'frozen', False):
                target = sys.executable
                args = ''
                work_dir = str(Path(sys.executable).parent)
            else:
                target = sys.executable
                main_py = Path(__file__).parent / 'main.py'
                args = f'"{main_py}"'
                work_dir = str(Path(__file__).parent.parent)

            ps_script = f'''
$WshShell = New-Object -ComObject WScript.Shell
$Shortcut = $WshShell.CreateShortcut("{shortcut_path}")
$Shortcut.TargetPath = "{target}"
$Shortcut.Arguments = '{args}'
$Shortcut.WorkingDirectory = "{work_dir}"
$Shortcut.Description = "黏黏 ClipCache - 剪贴板历史管理器"
$Shortcut.Save()
'''
            try:
                startup_folder.mkdir(parents=True, exist_ok=True)
                # Use CREATE_NO_WINDOW to prevent console flash on Windows
                kwargs = {'capture_output': True, 'check': True}
                if sys.platform == 'win32':
                    kwargs['creationflags'] = 0x08000000  # CREATE_NO_WINDOW
                subprocess.run(
                    ['powershell', '-NoProfile', '-Command', ps_script],
                    **kwargs
                )
                return True
            except Exception:
                return False
        else:
            # Remove shortcut
            try:
                if shortcut_path.exists():
                    shortcut_path.unlink()
                return True
            except OSError:
                return False
