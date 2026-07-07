"""ClipCache — 黏黏剪贴板

A cute, floating clipboard history manager for Windows.
Tracks text and image clipboard entries, supports search, pin, drag-to-paste.
"""

import sys
import os
from pathlib import Path

from PySide6.QtCore import QSharedMemory, QSystemSemaphore
from PySide6.QtWidgets import QApplication, QMessageBox
from PySide6.QtGui import QIcon

# Safe print for Windows GBK console — replaces unencodable chars
_orig_print = print
def _safe_print(*args, **kwargs):
    if sys.stdout is None:
        return
    safe_args = []
    for a in args:
        s = str(a)
        try:
            s.encode(sys.stdout.encoding or 'gbk')
        except (UnicodeEncodeError, AttributeError):
            s = s.encode('gbk', errors='replace').decode('gbk')
        safe_args.append(s)
    _orig_print(*safe_args, **kwargs)

print = _safe_print

from .version import __version__
from .utils import ensure_data_dir
from .settings_manager import SettingsManager
from .history_store import HistoryStore
from .clipboard_monitor import ClipboardMonitor
from .main_window import MainWindow
from .system_tray import SystemTray
from .auto_cleanup import AutoCleanup
from .phrase_library import PhraseLibrary
from .hotkey_manager import GlobalHotkeyManager


def check_single_instance() -> QSharedMemory | None:
    """Ensure only one instance of ClipCache is running.

    Returns the QSharedMemory if this is the first instance, None otherwise.
    """
    # Use a system-wide semaphore for clean locking
    semaphore = QSystemSemaphore("ClipCache_Semaphore", 1)
    semaphore.acquire()

    shared_mem = QSharedMemory("ClipCache_Instance")
    if shared_mem.attach():
        # Another instance is already running
        semaphore.release()
        return None

    # Create the shared memory segment
    if not shared_mem.create(1):
        semaphore.release()
        return None

    semaphore.release()
    return shared_mem


def main():
    """Main entry point for ClipCache."""

    # High-DPI is enabled by default in Qt 6
    app = QApplication(sys.argv)
    app.setApplicationName("ClipCache")
    app.setApplicationDisplayName(f"黏黏 ClipCache v{__version__}")
    app.setOrganizationName("ClipCache")
    app.setQuitOnLastWindowClosed(False)  # Keep running in tray

    print(f"ClipCache v{__version__} starting...")

    # Set app icon
    from .utils import get_resource_path
    icon_path = get_resource_path("resources/icons/app.ico")
    if os.path.exists(icon_path):
        app.setWindowIcon(QIcon(icon_path))

    # Single-instance check
    shared_mem = check_single_instance()
    if shared_mem is None:
        QMessageBox.warning(
            None,
            "黏黏 ClipCache",
            "ClipCache 已经在运行中啦~\n请查看系统托盘中的图标。"
        )
        sys.exit(0)

    # Initialize data directory
    ensure_data_dir()

    # Initialize components
    settings = SettingsManager()
    store = HistoryStore()
    phrase_library = PhraseLibrary()
    # Mutable container to allow closure to reference window after it's created
    _state = {'window': None}
    def on_new_clipboard(content: dict):
        """Handle new clipboard content from monitor."""
        try:
            content_type = content['type']
            data = content.get('data', b'')
            text_preview = content.get('preview', '')
            file_paths = content.get('file_paths')
            entry = store.add_entry(content_type, data, text_preview, file_paths=file_paths)
            if entry and _state['window'] is not None:
                _state['window'].add_new_entry(entry)
        except Exception:
            # NEVER let an exception here kill the monitoring loop
            pass

    monitor = ClipboardMonitor(on_content=on_new_clipboard)

    # Create main window
    window = MainWindow(store, settings, monitor, phrase_library=phrase_library)
    _state['window'] = window

    hotkeys = GlobalHotkeyManager()

    def register_hotkeys():
        hotkeys.register_many({
            'panel': settings.get_hotkey_panel(),
            'phrases': settings.get_hotkey_phrases(),
        })

    def on_hotkey(action: str):
        if action == 'panel':
            window.summon_panel()
        elif action == 'phrases':
            window.summon_phrase_library()

    hotkeys.activated.connect(on_hotkey)
    window.hotkeys_changed.connect(register_hotkeys)
    register_hotkeys()

    # Create system tray
    tray = SystemTray(window, app, settings)
    tray.show()

    # Create auto-cleanup
    cleanup = AutoCleanup(store, settings)
    cleanup.cleanup_completed.connect(lambda count: window.refresh_card_list())

    # Show the window on startup
    window.show()

    # Run the event loop
    try:
        sys.exit(app.exec())
    finally:
        # Cleanup
        store.close()
        if shared_mem and shared_mem.isAttached():
            shared_mem.detach()


if __name__ == '__main__':
    main()
