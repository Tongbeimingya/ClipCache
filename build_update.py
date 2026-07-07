"""Build script for ClipCache update package.

Produces:
  - dist/ClipCache.exe          (new version)
  - dist/ClipCache_Updater.exe  (updater)
  - dist/ClipCache_Update_v{version}.zip  (distribution package)
"""

import PyInstaller.__main__
from pathlib import Path
import os
import zipfile
import shutil
import subprocess

from clipcache.version import __version__, EXE_NAME


UPDATER_EXE_NAME = "ClipCache_Updater.exe"
NEW_EXE_NAME = "ClipCache_new.exe"


def release_version() -> str:
    """Use v3.0 style names for patch-zero releases."""
    if __version__.endswith(".0"):
        return __version__.rsplit(".", 1)[0]
    return __version__


def _kill_running_process():
    """Kill ClipCache if it's running, so PyInstaller can overwrite the exe."""
    try:
        result = subprocess.run(
            ["taskkill", "/F", "/IM", EXE_NAME],
            capture_output=True, text=True, timeout=10
        )
        if result.returncode == 0:
            import time
            time.sleep(1)
    except Exception:
        pass


def build_main():
    """Build the main ClipCache executable."""
    project_root = Path(__file__).parent

    icon_path = project_root / "clipcache" / "resources" / "icons" / "app.ico"
    theme_dir = project_root / "clipcache" / "resources" / "styles"

    args = [
        str(project_root / "launcher.py"),
        f"--name={EXE_NAME.replace('.exe', '')}",
        "--onefile",
        "--windowed",
        "--clean",
        "--noconfirm",
        f"--paths={project_root}",
    ]

    if icon_path.exists():
        args.append(f"--icon={icon_path}")

    if theme_dir.exists():
        args.append(f"--add-data={theme_dir}{os.pathsep}resources/styles")

    skins_dir = project_root / "clipcache" / "resources" / "skins"
    if skins_dir.exists():
        for img in skins_dir.glob("*.png"):
            args.append(f"--add-data={img}{os.pathsep}clipcache_data")

    hidden_imports = [
        "PySide6.QtCore", "PySide6.QtGui", "PySide6.QtWidgets",
        "shiboken6", "clipcache", "clipcache.main", "clipcache.utils",
        "clipcache.settings_manager", "clipcache.history_store",
        "clipcache.clipboard_monitor", "clipcache.main_window",
        "clipcache.history_card", "clipcache.search_bar",
        "clipcache.system_tray", "clipcache.auto_cleanup",
        "clipcache.phrase_library", "clipcache.hotkey_manager",
        "clipcache.version",
    ]
    for mod in hidden_imports:
        args.append(f"--hidden-import={mod}")

    exclude_modules = [
        "PySide6.QtWebEngine", "PySide6.QtWebEngineCore",
        "PySide6.QtWebEngineWidgets", "PySide6.QtWebChannel",
        "PySide6.QtMultimedia", "PySide6.QtMultimediaWidgets",
        "PySide6.QtBluetooth", "PySide6.QtNfc", "PySide6.QtSensors",
        "PySide6.QtSerialPort", "PySide6.QtNetwork", "PySide6.QtQml",
        "PySide6.QtQuick", "PySide6.QtQuickWidgets", "PySide6.QtSql",
        "PySide6.QtTest", "PySide6.QtXml", "PySide6.QtHelp",
        "PySide6.QtLocation", "PySide6.QtPositioning",
        "PySide6.QtPrintSupport", "PySide6.QtRemoteObjects",
        "PySide6.QtScxml", "PySide6.QtTextToSpeech",
        "PySide6.QtWebSockets", "PySide6.QtStateMachine",
        "PySide6.QtCharts", "PySide6.QtDataVisualization",
        "PySide6.QtPdf", "PySide6.QtPdfWidgets",
    ]
    for mod in exclude_modules:
        args.append(f"--exclude-module={mod}")

    print("Building ClipCache...")
    print("-" * 60)
    PyInstaller.__main__.run(args)
    print("-" * 60)

    output = project_root / "dist" / EXE_NAME
    if output.exists():
        size_mb = output.stat().st_size / (1024 * 1024)
        print(f"[OK] {EXE_NAME} built: {size_mb:.1f} MB")
    else:
        print(f"[FAIL] {EXE_NAME} not found")
        return False
    return True


def build_updater():
    """Build the updater executable (tiny, no PySide6)."""
    project_root = Path(__file__).parent

    args = [
        str(project_root / "updater" / "updater.py"),
        f"--name={UPDATER_EXE_NAME.replace('.exe', '')}",
        "--onefile",
        "--console",
        "--clean",
        "--noconfirm",
    ]

    print("Building Updater...")
    print("-" * 60)
    PyInstaller.__main__.run(args)
    print("-" * 60)

    output = project_root / "dist" / UPDATER_EXE_NAME
    if output.exists():
        size_kb = output.stat().st_size / 1024
        print(f"[OK] {UPDATER_EXE_NAME} built: {size_kb:.0f} KB")
    else:
        print(f"[FAIL] {UPDATER_EXE_NAME} not found")
        return False
    return True


def package_update():
    """Package the update into a zip file.

    The zip contains:
      - ClipCache_new.exe  (the new version, renamed to avoid overwrite)
      - ClipCache_Updater.exe
    """
    project_root = Path(__file__).parent
    dist_dir = project_root / "dist"

    src_exe = dist_dir / EXE_NAME
    updater_exe = dist_dir / UPDATER_EXE_NAME
    new_exe = dist_dir / NEW_EXE_NAME

    if not src_exe.exists() or not updater_exe.exists():
        print("[FAIL] Missing files for packaging")
        return False

    # Rename ClipCache.exe → ClipCache_new.exe for the update package
    if new_exe.exists():
        new_exe.unlink()
    shutil.copy2(src_exe, new_exe)

    zip_name = f"ClipCache_Update_v{release_version()}.zip"
    zip_path = dist_dir / zip_name

    print(f"Packaging {zip_name}...")
    print("-" * 60)
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
        zf.write(new_exe, NEW_EXE_NAME)
        zf.write(updater_exe, UPDATER_EXE_NAME)
        print(f"  + {NEW_EXE_NAME}")
        print(f"  + {UPDATER_EXE_NAME}")

    # Clean up the renamed file
    new_exe.unlink()

    size_mb = zip_path.stat().st_size / (1024 * 1024)
    print("-" * 60)
    print(f"[OK] Update package: {zip_path} ({size_mb:.1f} MB)")
    return True


def main():
    print("=" * 60)
    print(f"  ClipCache Update Builder v{release_version()}")
    print("=" * 60)
    print()

    # Kill running ClipCache so PyInstaller can overwrite the exe
    print("  Checking for running ClipCache process...")
    _kill_running_process()

    if not build_main():
        return

    if not build_updater():
        return

    if not package_update():
        return

    print()
    print("=" * 60)
    print("  Build complete!")
    print(f"  Update package: dist/ClipCache_Update_v{release_version()}.zip")
    print("=" * 60)


if __name__ == "__main__":
    main()
