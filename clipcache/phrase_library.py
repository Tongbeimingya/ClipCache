"""Local reusable phrase library for ClipCache."""

import json
import os
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

from .utils import ensure_data_dir


DEFAULT_PHRASES = [
    "收到，我稍后处理。",
    "这里需要再确认一下。",
    "建议补充具体原因和依据。",
    "这段内容可以再精简一点。",
]


class PhraseLibrary:
    """JSON-backed local phrase library."""

    def __init__(self):
        self._data_dir = ensure_data_dir()
        self._file_path = self._data_dir / "phrases.json"
        self._legacy_file_path = self._data_dir / "comments.json"
        self._phrases: list[dict[str, Any]] = []
        self._load()

    def _load(self):
        source = self._file_path
        if not source.exists() and self._legacy_file_path.exists():
            source = self._legacy_file_path

        if source.exists():
            try:
                with open(source, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                if isinstance(loaded, list):
                    self._phrases = [c for c in loaded if isinstance(c, dict) and c.get("text")]
                    if source != self._file_path:
                        self._save()
                    return
            except (OSError, json.JSONDecodeError):
                pass

        now = int(time.time() * 1000)
        self._phrases = [
            {"uuid": uuid.uuid4().hex, "text": text, "created_at": now + i}
            for i, text in enumerate(DEFAULT_PHRASES)
        ]
        self._save()

    def _save(self):
        try:
            fd, tmp_path = tempfile.mkstemp(
                dir=str(self._data_dir),
                prefix=".phrases_tmp_",
                suffix=".json",
            )
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(self._phrases, f, indent=2, ensure_ascii=False)
            os.replace(tmp_path, str(self._file_path))
        except OSError:
            pass

    def all(self) -> list[dict[str, Any]]:
        return list(self._phrases)

    def add(self, text: str) -> dict[str, Any] | None:
        text = text or ""
        if not text.strip():
            return None
        for item in self._phrases:
            if item.get("text") == text:
                return item
        item = {
            "uuid": uuid.uuid4().hex,
            "text": text,
            "created_at": int(time.time() * 1000),
        }
        self._phrases.insert(0, item)
        self._save()
        return item

    def import_bulk(self, raw_text: str) -> int:
        """Import one phrase per line; ignores blank lines and duplicates."""
        count = 0
        for line in (raw_text or "").splitlines():
            before = len(self._phrases)
            if self.add(line) and len(self._phrases) > before:
                count += 1
        return count

    def update(self, phrase_uuid: str, text: str) -> bool:
        """Update an existing phrase."""
        text = text or ""
        if not phrase_uuid or not text.strip():
            return False
        for item in self._phrases:
            if item.get("uuid") == phrase_uuid:
                item["text"] = text
                item["updated_at"] = int(time.time() * 1000)
                self._save()
                return True
        return False

    def delete(self, phrase_uuid: str) -> bool:
        before = len(self._phrases)
        self._phrases = [c for c in self._phrases if c.get("uuid") != phrase_uuid]
        changed = len(self._phrases) != before
        if changed:
            self._save()
        return changed

    def file_path(self) -> Path:
        return self._file_path
