"""Comprehensive bug verification test for ClipCache (all 4 bug fixes).

Covers:
- FTS5 content deletion (original crash)
- File URL handling (files copied as paths not content)
- Content/file path consistency
- Multiple add/delete cycles
- Pin/unpin
- Image entry lifecycle
- Stress test
"""
import sys
import os
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import clipcache.utils as clipcache_utils
import clipcache.history_store as history_store_module
from clipcache.history_store import HistoryStore


class TestEnv:
    """Sets up an isolated test data directory."""
    def __init__(self, prefix: str):
        self.temp_dir = Path(tempfile.mkdtemp(prefix=prefix))
        self._orig_utils = clipcache_utils.ensure_data_dir
        self._orig_hs = history_store_module.ensure_data_dir
        clipcache_utils.ensure_data_dir = self._ensure
        history_store_module.ensure_data_dir = self._ensure

    def _ensure(self):
        (self.temp_dir / "text").mkdir(parents=True, exist_ok=True)
        (self.temp_dir / "images").mkdir(parents=True, exist_ok=True)
        (self.temp_dir / "files").mkdir(parents=True, exist_ok=True)
        return self.temp_dir

    def cleanup(self):
        clipcache_utils.ensure_data_dir = self._orig_utils
        history_store_module.ensure_data_dir = self._orig_hs


def test_delete_entry():
    """Test 1: Basic delete actually removes entries."""
    print("=== Test 1: Delete entry actually removes entries ===")
    env = TestEnv("clipcache_del_")
    try:
        store = HistoryStore()

        long_text = "A" * 500 + " unique_marker_xyz"
        entry = store.add_entry('text', long_text.encode('utf-8'), long_text[:200])
        assert entry is not None, "Failed to add entry"

        entries = store.get_entries(limit=10)
        assert len(entries) == 1, f"Expected 1, got {len(entries)}"

        db_file_path = entries[0].get('file_path', '')
        assert entry['file_path'] == db_file_path, (
            f"file_path mismatch: returned={entry['file_path']} vs db={db_file_path}"
        )

        content = store.read_entry_content(entries[0])
        assert content is not None and len(content) > 0, "Content not readable"
        assert long_text.encode('utf-8') == content, "Content mismatch!"

        result = store.delete_entry(entry['uuid'])
        assert result is True, f"delete_entry returned {result} instead of True"

        entries = store.get_entries(limit=10)
        assert len(entries) == 0, f"After delete expected 0, got {len(entries)}"

        blob_file = env.temp_dir / entry['file_path']
        assert not blob_file.exists(), f"Blob file still exists: {blob_file}"

        e2 = store.add_entry('text', b"New content after delete", "New content after delete")
        assert e2 is not None, "Cannot add after delete"
        entries = store.get_entries(limit=10)
        assert len(entries) == 1 and entries[0]['uuid'] == e2['uuid']

        print("  ✅ Test 1 PASSED")
    finally:
        env.cleanup()


def test_multiple_delete_cycle():
    """Test 2: Multiple add/delete cycles — no corruption, no stuck state."""
    print("\n=== Test 2: Multiple add/delete cycles ===")
    env = TestEnv("clipcache_multi_")
    try:
        store = HistoryStore()

        added = []
        for i in range(10):
            text = f"Entry number {i} with some content for testing"
            entry = store.add_entry('text', text.encode('utf-8'), text)
            assert entry is not None
            added.append(entry['uuid'])

        assert len(store.get_entries(limit=100)) == 10

        for i, uuid in enumerate(added):
            if i % 2 == 0:
                assert store.delete_entry(uuid), f"Failed to delete {uuid}"

        assert len(store.get_entries(limit=100)) == 5

        for i in range(5):
            text = f"New entry after partial delete #{i}"
            assert store.add_entry('text', text.encode('utf-8'), text) is not None

        assert len(store.get_entries(limit=100)) == 10

        results = store.get_entries(limit=100, search_query="partial")
        assert len(results) == 5, f"Search expected 5, got {len(results)}"

        for e in store.get_entries(limit=100):
            assert store.delete_entry(e['uuid'])

        assert len(store.get_entries(limit=100)) == 0

        for i in range(3):
            assert store.add_entry('text', f"post-clear-{i}".encode(), f"post-clear-{i}") is not None
        assert len(store.get_entries(limit=100)) == 3

        print("  ✅ Test 2 PASSED")
    finally:
        env.cleanup()


def test_long_text_delete():
    """Test 3: Long text entries (content vs preview length mismatch) — original FTS5 bug."""
    print("\n=== Test 3: Long text delete (original bug scenario) ===")
    env = TestEnv("clipcache_long_")
    try:
        store = HistoryStore()

        texts = [
            "Short text",
            "This is a much longer text that definitely exceeds the preview limit of two hundred characters "
            + "so the stored full content is different from what the preview shows, which is exactly the scenario "
            + "that caused the original deletion bug in the SQLite FTS5 index.",
            "Another very long entry with important marker_mid content somewhere in the middle that should "
            + "be searchable through the full-text index, proving that storing complete text matters.",
            "Medium length text that's right around the boundary conditions of the preview.",
        ]

        uuids = []
        for t in texts:
            e = store.add_entry('text', t.encode('utf-8'), t[:200])
            assert e is not None
            uuids.append(e['uuid'])
        print(f"  Added {len(texts)} entries")

        r = store.get_entries(limit=10, search_query="marker_mid")
        assert len(r) > 0, "Search for deep content failed"
        print(f"  Deep-content search: {len(r)} hits")

        for uuid in uuids:
            assert store.delete_entry(uuid), f"Failed to delete {uuid}"

        assert len(store.get_entries(limit=100)) == 0
        print(f"  All long-text entries cleanly deleted")

        assert store.add_entry('text', b"fresh-start", "fresh-start") is not None

        print("  ✅ Test 3 PASSED")
    finally:
        env.cleanup()


def test_image_entries():
    """Test 4: Image entries add/read/delete."""
    print("\n=== Test 4: Image entry lifecycle ===")
    env = TestEnv("clipcache_img_")
    try:
        store = HistoryStore()

        for i in range(3):
            png = b'\x89PNG\r\n\x1a\n' + bytes([i + 1]) * 200
            e = store.add_entry('image', png, '')
            assert e is not None, f"Failed to add image {i}"
            assert e['content_type'] == 'image'

        entries = store.get_entries(limit=100)
        assert len(entries) == 3, f"Expected 3, got {len(entries)}"

        content = store.read_entry_content(entries[0])
        assert content is not None and len(content) > 0, "Image content not readable"

        assert store.delete_entry(entries[0]['uuid'])
        assert len(store.get_entries(limit=100)) == 2

        png = b'\x89PNG\r\n\x1a\n' + bytes([99]) * 200
        e = store.add_entry('image', png, '')
        assert e is not None
        assert len(store.get_entries(limit=100)) == 3

        print("  ✅ Test 4 PASSED")
    finally:
        env.cleanup()


def test_pinned_entries():
    """Test 5: Pin/unpin + delete pinned entries."""
    print("\n=== Test 5: Pin/unpin + delete pinned entries ===")
    env = TestEnv("clipcache_pin_")
    try:
        store = HistoryStore()

        e1 = store.add_entry('text', b"Pinned", "Pinned")
        e2 = store.add_entry('text', b"Normal", "Normal")
        e3 = store.add_entry('text', b"Another", "Another")
        assert e1 and e2 and e3

        assert store.pin_entry(e1['uuid'])
        entries = store.get_entries(limit=10)
        assert entries[0]['uuid'] == e1['uuid'], "Pinned entry not first"
        print(f"  Pin ordering: OK")

        assert store.delete_entry(e1['uuid'])
        entries = store.get_entries(limit=10)
        assert len(entries) == 2, f"Expected 2, got {len(entries)}"

        assert store.pin_entry(e3['uuid'])
        store.unpin_entry(e2['uuid'])
        assert store.delete_entry(e3['uuid'])
        assert store.delete_entry(e2['uuid'])
        assert len(store.get_entries(limit=10)) == 0

        print("  ✅ Test 5 PASSED")
    finally:
        env.cleanup()


def test_file_entries():
    """Test 6: 'file' content type — real file copy to data dir.

    This uses the REAL file-paths API (the bugfix: we copy actual files
    into data/, not text files that just contain paths).
    """
    print("\n=== Test 6: Real file entries (Bug 1 fix: files vs paths) ===")
    import tempfile
    env = TestEnv("clipcache_file_")
    try:
        store = HistoryStore()

        # Build real temp files on disk
        tmp = tempfile.mkdtemp(prefix="cc_src_")
        real_files = []
        for i, name in enumerate(["report.pdf", "photo.jpg", "notes.txt"]):
            p = Path(tmp) / name
            p.write_bytes(bytes([i + 65]) * (100 + i * 50))
            real_files.append(str(p))

        entry = store.add_entry(
            'file', b'',
            text_preview='',
            file_paths=real_files
        )
        assert entry is not None, "Failed to add file entry"
        assert entry['content_type'] == 'file', f"Wrong content_type: {entry['content_type']}"

        entries = store.get_entries(limit=10)
        assert len(entries) == 1, f"Expected 1, got {len(entries)}"

        # Confirm get_entry_file_paths returns real stored copies
        stored = store.get_entry_file_paths(entries[0])
        assert len(stored) == 3, f"Expected 3 stored files, got {len(stored)}"
        for sp in stored:
            assert Path(sp).is_file(), f"Stored file missing: {sp}"
        print(f"  Files stored/retrieved: {len(stored)}")

        # Add another entry — single file
        single = Path(tmp) / "installer.exe"
        single.write_bytes(b"EXE" * 200)
        e2 = store.add_entry('file', b'', '', file_paths=[str(single)])
        assert e2 is not None, "Single-file add failed"
        assert len(store.get_entries(limit=10)) == 2

        # Delete the multi-file entry — should remove all 3 stored blobs
        assert store.delete_entry(entry['uuid']), "Delete failed"
        entries = store.get_entries(limit=10)
        assert len(entries) == 1, f"Expected 1, got {len(entries)}"

        # Confirm leftover entry (single file) is still readable
        stored2 = store.get_entry_file_paths(entries[0])
        assert len(stored2) == 1
        assert Path(stored2[0]).is_file()

        # Clean delete remaining
        for e in store.get_entries(limit=10):
            assert store.delete_entry(e['uuid'])
        assert len(store.get_entries(limit=10)) == 0

        # Old "path-as-text" API must return None — no longer supported
        rejected = store.add_entry('file', b"old/path/entry.txt", '')
        assert rejected is None, "Old path-as-text API must be rejected"

        # Non-existent source paths must return None
        rejected2 = store.add_entry(
            'file', b'', '',
            file_paths=["C:\\does\\not\\exist.txt"]
        )
        assert rejected2 is None, "Non-existent source paths must return None"

        print("  ✅ Test 6 PASSED")
    finally:
        env.cleanup()


def test_mixed_content_types():
    """Test 7: Mixed text/image/file entries."""
    print("\n=== Test 7: Mixed content types (text/image/file) ===")
    import tempfile
    env = TestEnv("clipcache_mix_")
    try:
        store = HistoryStore()

        # Real source files for file entries
        tmp = tempfile.mkdtemp(prefix="cc_mix_")
        real_files = []
        for i in range(3):
            p = Path(tmp) / f"file_{i}.dat"
            p.write_bytes(bytes([i + 97]) * 200)
            real_files.append(str(p))

        entries_added = []
        file_idx = 0
        for i in range(15):
            if i % 3 == 0:
                text = f"Text entry #{i} with marker_t{i}"
                e = store.add_entry('text', text.encode('utf-8'), text)
            elif i % 3 == 1:
                png = b'\x89PNG\r\n\x1a\n' + bytes([i]) * 100
                e = store.add_entry('image', png, '')
            else:
                # File entry — use a real temp file
                p = Path(tmp) / f"file_real_{i}.dat"
                p.write_bytes(bytes([i]) * 300)
                e = store.add_entry('file', b'', '', file_paths=[str(p)])
                file_idx += 1
            assert e is not None, f"Failed to add entry {i}"
            entries_added.append(e['uuid'])

        assert len(store.get_entries(limit=1000)) == 15
        print(f"  15 mixed entries added (including {file_idx} file entries)")

        results = store.get_entries(limit=100, search_query="marker_t")
        assert len(results) == 5, f"Expected 5 text search results, got {len(results)}"
        for r in results:
            assert r['content_type'] == 'text', f"Non-text entry in search results: {r['content_type']}"
        print(f"  Search correctly filtered to text entries: {len(results)} hits")

        for i, uuid in enumerate(entries_added):
            assert store.delete_entry(uuid), f"Failed to delete mixed entry #{i}"

        assert len(store.get_entries(limit=1000)) == 0
        print(f"  All 15 mixed entries cleanly deleted")

        assert store.add_entry('text', b"after clear", "after clear") is not None
        assert len(store.get_entries(limit=1000)) == 1

        print("  ✅ Test 7 PASSED")
    finally:
        env.cleanup()


def test_stress_add_delete():
    """Test 8: Stress test — large number of adds/deletes."""
    print("\n=== Test 8: Stress test (200 add+delete cycle) ===")
    env = TestEnv("clipcache_stress_")
    try:
        store = HistoryStore()

        N = 200
        for i in range(N):
            text = f"Stress entry content number {i} with some unique data: unique_{i}"
            e = store.add_entry('text', text.encode('utf-8'), text[:200])
            assert e is not None, f"Add failed at i={i}"

        assert len(store.get_entries(limit=5000)) == N
        print(f"  Added {N} entries")

        for i in range(50):
            all_entries = store.get_entries(limit=5000)
            if all_entries:
                assert store.delete_entry(all_entries[0]['uuid']), f"Del failed at iter={i}"
            text = f"After-stress new entry #{i}"
            assert store.add_entry('text', text.encode('utf-8'), text) is not None

        count = len(store.get_entries(limit=5000))
        print(f"  After interleaved delete+add: {count} entries")
        assert count == N, f"Expected {N}, got {count}"

        for e in store.get_entries(limit=5000):
            assert store.delete_entry(e['uuid'])
        assert len(store.get_entries(limit=5000)) == 0
        print(f"  Full clear succeeded")

        print("  ✅ Test 8 PASSED")
    finally:
        env.cleanup()


def test_content_consistency():
    """Test 9: Content integrity."""
    print("\n=== Test 9: Content integrity ===")
    import tempfile
    env = TestEnv("clipcache_ct_")
    try:
        store = HistoryStore()

        # ── Text entries ─────────────────────────────────────
        texts = [
            "Hello, world!",
            "Line1\nLine2\nLine3",
            "Unicode: 中文 日本語 🦊 emoji ✓",
            "Special chars: \\ / : * ? \" < > | &",
            "Short text",
        ]
        for text in texts:
            e = store.add_entry('text', text.encode('utf-8'), text[:200])
            assert e is not None
            content = store.read_entry_content({'file_path': e['file_path']})
            recovered = content.decode('utf-8')
            assert recovered == text, (
                f"Content mismatch!\n  Original: {repr(text[:50])}\n  Got: {repr(recovered[:50])}"
            )
        print(f"  Text content integrity: OK")

        # ── Image entries ────────────────────────────────────
        for i in range(3):
            png_bytes = b'\x89PNG\r\n\x1a\n' + bytes(range(256)) * (i + 1)
            e = store.add_entry('image', png_bytes, '')
            assert e is not None
            content = store.read_entry_content({'file_path': e['file_path']})
            assert content == png_bytes, f"Image bytes mismatch at i={i}"
        print(f"  Image content integrity: OK")

        # ── File entries: real temp files, verify stored copy ──
        tmp = tempfile.mkdtemp(prefix="cc_cons_")
        src_paths = []
        original_bytes = []
        for i in range(3):
            src = Path(tmp) / f"data_{i}.dat"
            data = bytes([40 + i]) * (200 * (i + 1))
            src.write_bytes(data)
            src_paths.append(str(src))
            original_bytes.append(data)

        # Single-entry, multi-file
        e_multi = store.add_entry('file', b'', '', file_paths=src_paths)
        assert e_multi is not None

        # Verify each stored file matches the source
        stored = store.get_entry_file_paths(e_multi)
        assert len(stored) == len(src_paths), f"Expected {len(src_paths)} stored files, got {len(stored)}"
        for sp, ob in zip(sorted(stored), original_bytes):
            assert Path(sp).is_file(), f"Stored file missing: {sp}"
            assert Path(sp).read_bytes() == ob, f"File content mismatch in {sp}"
        print(f"  File reference integrity: OK (multi-file copy matches sources)")

        # Single-file entry
        single = Path(tmp) / "single_file.bin"
        single_data = b"AAAA" * 1024
        single.write_bytes(single_data)
        e_single = store.add_entry('file', b'', '', file_paths=[str(single)])
        assert e_single is not None
        stored_single = store.get_entry_file_paths(e_single)
        assert len(stored_single) == 1
        assert Path(stored_single[0]).read_bytes() == single_data
        print(f"  Single-file entry integrity: OK")

        print("  ✅ Test 9 PASSED")
    finally:
        env.cleanup()


def test_entry_count_and_size():
    """Test 10: Entry count / total size tracking."""
    print("\n=== Test 10: Entry count / size tracking ===")
    env = TestEnv("clipcache_count_")
    try:
        store = HistoryStore()

        assert store.get_entry_count() == 0
        assert store.get_total_size_bytes() == 0

        total = 0
        for i in range(5):
            text = f"entry-{i}" + "x" * (i * 100)
            e = store.add_entry('text', text.encode('utf-8'), text)
            assert e is not None
            total += len(text.encode('utf-8'))

        assert store.get_entry_count() == 5, f"Expected 5, got {store.get_entry_count()}"
        assert store.get_total_size_bytes() == total, (
            f"Expected {total} bytes, got {store.get_total_size_bytes()}"
        )
        print(f"  Count={store.get_entry_count()}, size={store.get_total_size_bytes()} bytes")

        entries = store.get_entries(limit=100)
        removed_size = entries[0]['file_size_bytes']
        assert store.delete_entry(entries[0]['uuid'])
        assert store.get_entry_count() == 4
        assert store.get_total_size_bytes() == total - removed_size

        print("  ✅ Test 10 PASSED")
    finally:
        env.cleanup()


def test_search_with_no_hits():
    """Test 11: Search edge cases."""
    print("\n=== Test 11: Search edge cases ===")
    env = TestEnv("clipcache_srch_")
    try:
        store = HistoryStore()

        r = store.get_entries(limit=10, search_query="anything")
        assert isinstance(r, list), "Search on empty DB should return list"
        assert len(r) == 0

        store.add_entry('text', b"hello world", "hello world")

        r = store.get_entries(limit=10, search_query="xyz_not_present_abc")
        assert isinstance(r, list)
        assert len(r) == 0

        r = store.get_entries(limit=10, search_query="hello")
        assert len(r) == 1

        print("  ✅ Test 11 PASSED")
    finally:
        env.cleanup()


if __name__ == '__main__':
    tests = [
        test_delete_entry,
        test_multiple_delete_cycle,
        test_long_text_delete,
        test_image_entries,
        test_pinned_entries,
        test_file_entries,
        test_mixed_content_types,
        test_stress_add_delete,
        test_content_consistency,
        test_entry_count_and_size,
        test_search_with_no_hits,
    ]

    passed = 0
    failed = 0
    try:
        for t in tests:
            try:
                t()
                passed += 1
            except AssertionError as e:
                failed += 1
                print(f"\n❌ {t.__name__} FAILED: {e}")
                import traceback
                traceback.print_exc()
            except Exception as e:
                failed += 1
                print(f"\n❌ {t.__name__} ERROR: {e}")
                import traceback
                traceback.print_exc()

        print(f"\n=== RESULTS: {passed} passed, {failed} failed ===")
        sys.exit(0 if failed == 0 else 1)
    except Exception as e:
        print(f"\n❌ UNEXPECTED ERROR: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)