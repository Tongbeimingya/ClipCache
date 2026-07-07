"""Build script for ClipCache — creates a single portable .exe using PyInstaller."""

import PyInstaller.__main__
from pathlib import Path
import os
import sys


def build():
    """Build ClipCache into a single-file executable."""
    project_root = Path(__file__).parent

    # Resource paths
    icon_path = project_root / "clipcache" / "resources" / "icons" / "app.ico"
    theme_dir = project_root / "clipcache" / "resources" / "styles"

    if not icon_path.exists():
        print(f"⚠ Warning: Icon not found at {icon_path}, using default icon")

    args = [
        str(project_root / "launcher.py"),  # Use launcher as entry point
        "--name=ClipCache",
        "--onefile",
        "--windowed",           # No console window
        "--clean",
        "--noconfirm",
        f"--paths={project_root}",  # Add project root to Python path
    ]

    if icon_path.exists():
        args.append(f"--icon={icon_path}")

    # Add QSS theme
    if theme_dir.exists():
        args.append(f"--add-data={theme_dir}{os.pathsep}resources/styles")

    # Add floating ball images from source tree
    skins_dir = project_root / "clipcache" / "resources" / "skins"
    if skins_dir.exists():
        for img in skins_dir.glob("*.png"):
            args.append(f"--add-data={img}{os.pathsep}clipcache_data")
    else:
        print(f"⚠ Warning: skins directory not found at {skins_dir}")

    # Hidden imports for PySide6 and main package
    hidden_imports = [
        "PySide6.QtCore",
        "PySide6.QtGui",
        "PySide6.QtWidgets",
        "shiboken6",
        "clipcache",
        "clipcache.main",
        "clipcache.utils",
        "clipcache.settings_manager",
        "clipcache.history_store",
        "clipcache.clipboard_monitor",
        "clipcache.main_window",
        "clipcache.history_card",
        "clipcache.search_bar",
        "clipcache.system_tray",
        "clipcache.auto_cleanup",
        "clipcache.phrase_library",
        "clipcache.hotkey_manager",
    ]
    for mod in hidden_imports:
        args.append(f"--hidden-import={mod}")

    # Exclude unnecessary Qt modules to reduce size
    exclude_modules = [
        "PySide6.QtWebEngine",
        "PySide6.QtWebEngineCore",
        "PySide6.QtWebEngineWidgets",
        "PySide6.QtWebChannel",
        "PySide6.QtMultimedia",
        "PySide6.QtMultimediaWidgets",
        "PySide6.QtBluetooth",
        "PySide6.QtNfc",
        "PySide6.QtSensors",
        "PySide6.QtSerialPort",
        "PySide6.QtNetwork",     # Keep this? Actually we might use it indirectly
        "PySide6.QtQml",
        "PySide6.QtQuick",
        "PySide6.QtQuickWidgets",
        "PySide6.QtSql",         # Don't exclude — we use SQL through stdlib, but Qt SQL driver might be needed
        "PySide6.QtTest",
        "PySide6.QtXml",
        "PySide6.QtHelp",
        "PySide6.QtLocation",
        "PySide6.QtPositioning",
        "PySide6.QtPrintSupport",
        "PySide6.QtRemoteObjects",
        "PySide6.QtScxml",
        "PySide6.QtTextToSpeech",
        "PySide6.QtWebSockets",
        "PySide6.QtStateMachine",
        "PySide6.QtCharts",
        "PySide6.QtDataVisualization",
        "PySide6.QtPdf",
        "PySide6.QtPdfWidgets",
    ]
    for mod in exclude_modules:
        args.append(f"--exclude-module={mod}")

    print("Building ClipCache...")
    print(f"Command: pyinstaller {' '.join(args)}")
    print("-" * 60)

    PyInstaller.__main__.run(args)

    print("-" * 60)
    output_path = project_root / "dist" / "ClipCache.exe"
    if output_path.exists():
        size_mb = output_path.stat().st_size / (1024 * 1024)
        print(f"[OK] Build complete: {output_path} ({size_mb:.1f} MB)")
    else:
        print("[FAIL] Build failed — output not found")


if __name__ == "__main__":
    build()
