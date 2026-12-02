"""Cache des paroles en SQLite : migration du JSON, aller-retour, écriture partielle."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import lyrics_source as ls


class LyricsCacheDbTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.enterContext(patch.object(ls, "_cache_db_path", lambda: self.dir / "lyrics_cache.db"))
        self.enterContext(patch.object(ls, "_saved_rows", {}))

    def test_migration_depuis_json(self):
        old = {"a|b|studio": {"artist": "a", "title": "b", "synced": [[1.0, "la"]], "offset": 0.5}}
        (self.dir / "lyrics_cache.json").write_text(json.dumps(old), encoding="utf-8")
        cache = ls._load_cache()
        self.assertEqual(cache["a|b|studio"]["plain"], "la")
        self.assertFalse((self.dir / "lyrics_cache.json").exists())
        self.assertTrue((self.dir / "lyrics_cache.json.migrated").exists())

    def test_seuls_les_morceaux_changes_sont_ecrits(self):
        cache = {"a|b|studio": {"artist": "a", "title": "b", "plain": "x"},
                 "c|d|studio": {"artist": "c", "title": "d", "plain": "y"}}
        self.assertTrue(ls._save_cache(cache))
        cache["a|b|studio"]["play_count"] = 2
        upserts, removed = ls._changed_rows(cache)
        self.assertEqual([k for k, _ in upserts], ["a|b|studio"])
        self.assertEqual(removed, [])
        self.assertTrue(ls._save_cache(cache))
        ls._saved_rows.clear()
        self.assertEqual(ls._load_cache(), cache)


if __name__ == "__main__":
    unittest.main()
