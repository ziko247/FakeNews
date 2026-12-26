import json
import unittest
from datetime import datetime, timezone
from pathlib import Path

import pandera.pandas as pa
import psycopg

from import_candidates import import_batch, normalize_batch


class ImportCandidatesTest(unittest.TestCase):
    def test_event_registry_dates_and_duplicates(self):
        batch = {
            "event_uri": "event-1",
            "articles": [{
                "uri": "article-2",
                "url": "https://media.example/article",
                "indexed_at": "2026-12-21T13:15:00Z",
                "is_duplicate": True,
                "original_article_uri": "article-1",
                "source": {"uri": "media.example"},
            }],
        }
        row, = normalize_batch(batch)
        self.assertEqual((row["event_key"], row["original_article_uri"]), ("event-1", "article-1"))
        self.assertIsNone(row["published_at"])
        self.assertEqual(row["observed_at"], datetime(2026, 12, 21, 13, 15, tzinfo=timezone.utc))
        self.assertIs(row["is_duplicate"], True)
        self.assertEqual(normalize_batch({"event_uri": "event-1", "articles": []}), [])

    def test_retry_validation_and_rollback(self):
        batch = json.loads(Path("/data/source_benchmark.json").read_text(encoding="utf-8"))
        with psycopg.connect() as connection, connection.transaction(force_rollback=True):
            connection.execute("CREATE SCHEMA candidates_test")
            connection.execute("SET LOCAL search_path TO candidates_test")
            self.assertEqual(import_batch(connection, batch), 5)
            self.assertEqual(import_batch(connection, batch), 5)
            count = "SELECT count(*), count(published_at), count(observed_at) FROM coverage_candidates"
            self.assertEqual(connection.execute(count).fetchone(), (5, 0, 5))

            two_articles = {
                "event_uri": "event-1",
                "articles": [
                    {"uri": "article-1", "url": "https://media.example/first", "source": {}},
                    {"uri": "article-2", "url": "invalid", "source": {}},
                ],
            }
            with self.assertRaises(pa.errors.SchemaErrors):
                import_batch(connection, two_articles)
            self.assertEqual(connection.execute(count).fetchone(), (5, 0, 5))

            connection.execute("ALTER TABLE coverage_candidates ADD CHECK (url <> 'https://media.example/second')")
            two_articles["articles"][1]["url"] = "https://media.example/second"
            with self.assertRaises(psycopg.errors.CheckViolation):
                import_batch(connection, two_articles)
            self.assertEqual(connection.execute(count).fetchone(), (5, 0, 5))
