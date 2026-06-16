"""Smoke test for file entry lifecycle (new implementation)."""
import os
import tempfile
import shutil
import threading
import sqlite3
from pathlib import Path

# Set a temp data dir BEFORE importing
tmp_dir = tempfile.mkdtemp(prefix="clipcache_test_")

# Monkey-patch ensure_data_dir to return our tmp dir
from clipcache import utils
_orig = utils.ensure_data_dir
def _patched_ensure():
    d = Path(tmp_dir) / "ClipCache"
    d.mkdir(parents=True, exist_ok=True)
    return d
utils.ensure_data_dir = _patched_ensure

from clipcache.history_store import HistoryStore

try:
    store = HistoryStore()
    print(f"[1] Store created; data dir: {store._data_dir}")

    # Create some fake source files
    src_dir = Path(tmp_dir) / "source_files"
    src_dir.mkdir()
    f1 = src_dir / "document.txt"
    f1.write_text("Hello world content" * 100, encoding='utf-8')
    f2 = src_dir / "image.png"
    f2.write_bytes(b"\x89PNG\r\n\x1a\n" + os.urandom(200))
    f3 = src_dir / "data.zip"
    f3.write_bytes(os.urandom(500))

    print(f"[2] Created {f1.name} ({f1.stat().st_size} bytes), "
          f"{f2.name} ({f2.stat().st_size} bytes), "
          f"{f3.name} ({f3.stat().st_size} bytes)")

    # Test single file entry
    e1 = store.add_entry('file', b'', file_paths=[str(f1)])
    assert e1 is not None, "Single file entry not created"
    print(f"[3] Single file entry: uuid={e1['uuid'][:8]}..., "
          f"preview={e1['text_preview']}, "
          f"size={e1['file_size_bytes']}")

    stored_paths_1 = store.get_entry_file_paths(e1)
    print(f"    Stored paths: {[Path(p).name for p in stored_paths_1]}")
    assert len(stored_paths_1) == 1, f"Expected 1 stored path, got {len(stored_paths_1)}"
    assert Path(stored_paths_1[0]).exists(), "Stored file missing"
    assert Path(stored_paths_1[0]).parent.name == "files", f"Not in files/ dir: {stored_paths_1[0]}"

    # Test multi-file entry
    e2 = store.add_entry('file', b'', file_paths=[str(f1), str(f2), str(f3)])
    assert e2 is not None, "Multi-file entry not created"
    print(f"[4] Multi-file entry: uuid={e2['uuid'][:8]}..., "
          f"preview={e2['text_preview']}, "
          f"size={e2['file_size_bytes']}")

    stored_paths_2 = store.get_entry_file_paths(e2)
    print(f"    Stored paths ({len(stored_paths_2)}): {[Path(p).name for p in stored_paths_2]}")
    assert len(stored_paths_2) == 3, f"Expected 3 stored paths, got {len(stored_paths_2)}"
    for p in stored_paths_2:
        assert Path(p).exists(), f"Stored file missing: {p}"

    # Test content read (returns first file content)
    content_bytes = store.read_entry_content(e1)
    assert content_bytes is not None, "read_entry_content returned None"
    print(f"[5] read_entry_content(e1) returned {len(content_bytes)} bytes")

    # Test delete + cleanup
    files_dir = store._data_dir / "files"
    all_files_before = [p for p in files_dir.iterdir() if p.is_file()]
    print(f"[6] Files in files/ before delete: {len(all_files_before)}")

    result = store.delete_entry(e2['uuid'])
    assert result, "Delete failed"

    all_files_after = [p for p in files_dir.iterdir() if p.is_file()]
    print(f"[7] Files in files/ after delete: {len(all_files_after)}")
    assert len(all_files_after) == len(all_files_before) - 3, \
        f"Delete didn't clean up properly: before={len(all_files_before)}, after={len(all_files_after)}"

    # Also ensure e1's files are still intact after e2 deletion
    stored_paths_1_after = store.get_entry_file_paths(e1)
    assert len(stored_paths_1_after) == 1, f"e1 corrupted after e2 delete"
    assert Path(stored_paths_1_after[0]).exists(), "e1 file missing after unrelated delete"
    print(f"[8] e1 still intact: {stored_paths_1_after[0]}")

    # Test text entry still works
    e_text = store.add_entry('text', b"Hello world", text_preview="Hello world")
    assert e_text is not None, "Text entry failed"
    assert store.read_entry_content(e_text) == b"Hello world"
    print(f"[9] Text entry still works: {e_text['text_preview']}")

    # Count entries
    entries = store.get_entries()
    print(f"[10] Total entries: {len(entries)}")
    assert len(entries) >= 2, "Expected at least 2 entries"

    # Test invalid file path (should not crash)
    e_bad = store.add_entry('file', b'', file_paths=["C:\\\\does\\not\\exist.txt"])
    print(f"[11] Non-existent file entry: {e_bad} (expected None or valid)")

    # Test empty list (should not crash)
    e_empty = store.add_entry('file', b'', file_paths=[])
    print(f"[12] Empty file list: {e_empty} (expected None)")

    # Cleanup
    store.close()

    print("\n✓ ALL TESTS PASSED!")

finally:
    try:
        shutil.rmtree(tmp_dir)
        print(f"(Cleaned up temp dir)")
    except Exception as e:
        print(f"(Cleanup failed: {e})")