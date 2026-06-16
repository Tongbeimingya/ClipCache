"""Utility functions for ClipCache."""

import hashlib
import logging
import os
import sys
from datetime import datetime
from pathlib import Path


def get_logger(name: str) -> logging.Logger:
    """Get a configured logger for the given module name."""
    logger = logging.getLogger(f"clipcache.{name}")
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter(
            "[%(levelname)s] %(name)s: %(message)s"
        ))
        logger.addHandler(handler)
        # Default to WARNING; set to DEBUG in dev via environment variable
        if os.environ.get("CLIPCACHE_DEBUG"):
            logger.setLevel(logging.DEBUG)
        else:
            logger.setLevel(logging.WARNING)
    return logger


# ── File extension sets (consolidated — single source of truth) ──────
IMAGE_EXTS = {'.png', '.jpg', '.jpeg', '.gif', '.bmp', '.webp', '.svg', '.ico', '.tiff'}
DOC_EXTS = {'.pdf', '.doc', '.docx', '.odt', '.rtf', '.txt', '.md', '.epub'}
SHEET_EXTS = {'.xls', '.xlsx', '.ods', '.csv'}
PRESENTATION_EXTS = {'.ppt', '.pptx', '.odp'}
VIDEO_EXTS = {'.mp4', '.avi', '.mov', '.mkv', '.flv', '.wmv', '.webm', '.m4v'}
AUDIO_EXTS = {'.mp3', '.wav', '.flac', '.ogg', '.m4a', '.aac', '.wma', '.opus'}
ARCHIVE_EXTS = {'.zip', '.rar', '.7z', '.tar', '.gz', '.bz2', '.xz', '.tgz'}
CODE_EXTS = {'.py', '.js', '.ts', '.html', '.css', '.c', '.cpp', '.h', '.java',
             '.go', '.rs', '.rb', '.php', '.json', '.xml', '.yml', '.yaml', '.sh',
             '.bat', '.sql'}
EXEC_EXTS = {'.exe', '.msi', '.app', '.dmg', '.pkg', '.deb', '.rpm'}


def file_icon_for(filename: str) -> str:
    """Return a cute emoji for the given filename based on its extension."""
    ext = Path(filename).suffix.lower()
    if ext in IMAGE_EXTS:
        return '🖼️'
    if ext in VIDEO_EXTS:
        return '🎬'
    if ext in AUDIO_EXTS:
        return '🎵'
    if ext in ARCHIVE_EXTS:
        return '📦'
    if ext in SHEET_EXTS:
        return '📊'
    if ext in PRESENTATION_EXTS:
        return '📑'
    if ext in CODE_EXTS:
        return '💻'
    if ext in EXEC_EXTS:
        return '⚙️'
    if ext in DOC_EXTS:
        return '📄'
    return '📁'


def get_data_dir() -> Path:
    """Get the data directory (app-adjacent for portable mode).

    When running as a PyInstaller frozen exe, data lives next to the exe.
    When running from source, data lives in the project root.
    """
    if getattr(sys, 'frozen', False):
        # PyInstaller frozen exe
        exe_dir = Path(sys.executable).parent
    else:
        # Running from source: go up from clipcache/ to project root
        exe_dir = Path(__file__).parent.parent

    return exe_dir / "clipcache_data"


def ensure_data_dir() -> Path:
    """Ensure data directories exist and return the root data path."""
    data_dir = get_data_dir()
    (data_dir / "text").mkdir(parents=True, exist_ok=True)
    (data_dir / "images").mkdir(parents=True, exist_ok=True)
    (data_dir / "files").mkdir(parents=True, exist_ok=True)
    return data_dir


def calculate_hash(data: bytes) -> str:
    """Calculate SHA-256 hash of data for deduplication."""
    return hashlib.sha256(data).hexdigest()


def calculate_hash_text(text: str) -> str:
    """Calculate SHA-256 hash of text content."""
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def format_bytes(num_bytes: int) -> str:
    """Format bytes into human-readable string."""
    for unit in ['B', 'KB', 'MB', 'GB']:
        if num_bytes < 1024:
            return f"{num_bytes:.1f} {unit}"
        num_bytes /= 1024
    return f"{num_bytes:.1f} TB"


def format_timestamp(ts_ms: int) -> str:
    """Format a Unix timestamp in milliseconds to readable string."""
    dt = datetime.fromtimestamp(ts_ms / 1000.0)
    now = datetime.now()

    if dt.date() == now.date():
        return f"今天 {dt.strftime('%H:%M')}"
    elif (now - dt).days == 1:
        return f"昨天 {dt.strftime('%H:%M')}"
    elif (now - dt).days < 7:
        weekdays = ['周一', '周二', '周三', '周四', '周五', '周六', '周日']
        return f"{weekdays[dt.weekday()]} {dt.strftime('%H:%M')}"
    else:
        return dt.strftime('%Y-%m-%d %H:%M')


def get_resource_path(relative_path: str) -> str:
    """Get the path to a resource, handling both dev and PyInstaller frozen modes."""
    if getattr(sys, 'frozen', False):
        base = sys._MEIPASS  # type: ignore
    else:
        base = Path(__file__).parent

    return str(Path(base) / relative_path)


def truncate_text(text: str, max_chars: int = 200) -> str:
    """Truncate text at word boundary, appending ellipsis if truncated."""
    if len(text) <= max_chars:
        return text
    truncated = text[:max_chars]
    last_space = truncated.rfind(' ')
    last_newline = truncated.rfind('\n')
    break_point = max(last_space, last_newline)
    if break_point > max_chars * 0.8:
        truncated = truncated[:break_point]
    return truncated + " …"