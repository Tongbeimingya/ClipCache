# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['E:\\File\\Project\\spates\\launcher.py'],
    pathex=['E:\\File\\Project\\spates'],
    binaries=[],
    datas=[('E:\\File\\Project\\spates\\clipcache\\resources\\styles', 'resources/styles'), ('E:\\File\\Project\\spates\\clipcache\\resources\\skins\\alasijiaball.png', 'clipcache_data'), ('E:\\File\\Project\\spates\\clipcache\\resources\\skins\\ball.png', 'clipcache_data'), ('E:\\File\\Project\\spates\\clipcache\\resources\\skins\\dogball.png', 'clipcache_data'), ('E:\\File\\Project\\spates\\clipcache\\resources\\skins\\foxball.png', 'clipcache_data')],
    hiddenimports=['PySide6.QtCore', 'PySide6.QtGui', 'PySide6.QtWidgets', 'shiboken6', 'clipcache', 'clipcache.main', 'clipcache.utils', 'clipcache.settings_manager', 'clipcache.history_store', 'clipcache.clipboard_monitor', 'clipcache.main_window', 'clipcache.history_card', 'clipcache.search_bar', 'clipcache.system_tray', 'clipcache.auto_cleanup', 'clipcache.phrase_library', 'clipcache.hotkey_manager', 'clipcache.version'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['PySide6.QtWebEngine', 'PySide6.QtWebEngineCore', 'PySide6.QtWebEngineWidgets', 'PySide6.QtWebChannel', 'PySide6.QtMultimedia', 'PySide6.QtMultimediaWidgets', 'PySide6.QtBluetooth', 'PySide6.QtNfc', 'PySide6.QtSensors', 'PySide6.QtSerialPort', 'PySide6.QtNetwork', 'PySide6.QtQml', 'PySide6.QtQuick', 'PySide6.QtQuickWidgets', 'PySide6.QtSql', 'PySide6.QtTest', 'PySide6.QtXml', 'PySide6.QtHelp', 'PySide6.QtLocation', 'PySide6.QtPositioning', 'PySide6.QtPrintSupport', 'PySide6.QtRemoteObjects', 'PySide6.QtScxml', 'PySide6.QtTextToSpeech', 'PySide6.QtWebSockets', 'PySide6.QtStateMachine', 'PySide6.QtCharts', 'PySide6.QtDataVisualization', 'PySide6.QtPdf', 'PySide6.QtPdfWidgets'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='ClipCache',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['E:\\File\\Project\\spates\\clipcache\\resources\\icons\\app.ico'],
)
