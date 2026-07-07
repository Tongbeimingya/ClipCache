"""Windows global hotkey registration for ClipCache."""

import ctypes
import sys
from ctypes import wintypes

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, Signal
from PySide6.QtWidgets import QApplication


MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
WM_HOTKEY = 0x0312


KEY_CODES = {
    **{chr(i): i for i in range(ord("A"), ord("Z") + 1)},
    **{str(i): ord(str(i)) for i in range(10)},
    **{f"F{i}": 0x70 + i - 1 for i in range(1, 13)},
    "SPACE": 0x20,
    "TAB": 0x09,
    "`": 0xC0,
    "~": 0xC0,
    "BACKQUOTE": 0xC0,
    "GRAVE": 0xC0,
    "OEM_3": 0xC0,
    "PRINTSCREEN": 0x2C,
    "PRTSC": 0x2C,
}


def parse_hotkey(hotkey: str) -> tuple[int, int] | None:
    """Parse strings like Ctrl+Alt+A into RegisterHotKey flags."""
    if not hotkey:
        return None
    parts = [p.strip().upper() for p in hotkey.replace(" ", "").split("+") if p.strip()]
    if not parts:
        return None

    modifiers = 0
    key = None
    for part in parts:
        if part in ("CTRL", "CONTROL"):
            modifiers |= MOD_CONTROL
        elif part == "ALT":
            modifiers |= MOD_ALT
        elif part == "SHIFT":
            modifiers |= MOD_SHIFT
        elif part in ("WIN", "WINDOWS", "META"):
            modifiers |= MOD_WIN
        else:
            key = KEY_CODES.get(part)

    if key is None:
        return None
    return modifiers, key


class _MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("message", wintypes.UINT),
        ("wParam", wintypes.WPARAM),
        ("lParam", wintypes.LPARAM),
        ("time", wintypes.DWORD),
        ("pt", wintypes.POINT),
    ]


class GlobalHotkeyManager(QObject, QAbstractNativeEventFilter):
    """Registers hotkeys and emits action names when they fire."""

    activated = Signal(str)

    def __init__(self, parent=None):
        QObject.__init__(self, parent)
        QAbstractNativeEventFilter.__init__(self)
        self._registered: dict[int, str] = {}
        self._next_id = 1100
        self._installed = False

    def register_many(self, hotkeys: dict[str, str]) -> dict[str, bool]:
        self.unregister_all()
        results: dict[str, bool] = {}
        for action, hotkey in hotkeys.items():
            results[action] = self.register(action, hotkey)
        if not self._installed and sys.platform == "win32":
            app = QApplication.instance()
            if app is not None:
                app.installNativeEventFilter(self)
                self._installed = True
        return results

    def register(self, action: str, hotkey: str) -> bool:
        if sys.platform != "win32":
            return False
        parsed = parse_hotkey(hotkey)
        if parsed is None:
            return False
        modifiers, key = parsed
        hotkey_id = self._next_id
        self._next_id += 1
        ok = ctypes.windll.user32.RegisterHotKey(None, hotkey_id, modifiers, key)
        if ok:
            self._registered[hotkey_id] = action
            return True
        return False

    def unregister_all(self):
        if sys.platform == "win32":
            for hotkey_id in list(self._registered):
                try:
                    ctypes.windll.user32.UnregisterHotKey(None, hotkey_id)
                except Exception:
                    pass
        self._registered.clear()

    def nativeEventFilter(self, eventType, message):
        if sys.platform != "win32":
            return False, 0
        try:
            msg = _MSG.from_address(int(message))
        except Exception:
            return False, 0
        if msg.message == WM_HOTKEY:
            action = self._registered.get(int(msg.wParam))
            if action:
                self.activated.emit(action)
                return True, 0
        return False, 0

    def __del__(self):
        self.unregister_all()
