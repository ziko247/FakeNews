import unittest
from pathlib import Path
from unittest.mock import patch

import psycopg

from targeted import SOURCES, process_pending, publish


class TargetedTest(unittest.TestCase):
    def setUp(self):
        self.db = psycopg.connect()
        self.addCleanup(self.db.close)
        self.db.execute("CREATE SCHEMA targeted_test")
        self.db.execute("SET LOCAL search_path TO targeted_test")
        self.db.execute(Path("schema.sql").read_text(encoding="utf-8"))

    def test_review_before_publication(self):
        path = SOURCES / "paris_opening.json"
        with self.assertRaises(ValueError):
            publish(self.db, path)
        self.db.execute("INSERT INTO collection_requests (query) VALUES ('jo paris'), ('ski alpin')")
        self.assertEqual(process_pending(self.db), 0)
        self.assertEqual(process_pending(self.db), 0)
        self.assertEqual(dict(self.db.execute("SELECT query, status FROM collection_requests")),
                         {"jo paris": "review", "ski alpin": "empty"})
        self.assertEqual(self.db.execute("SELECT count(*) FROM coverage_candidates").fetchone(), (2,))
        self.assertEqual(self.db.execute("SELECT count(*) FROM events").fetchone(), (0,))
        publish(self.db, path)
        self.assertEqual(self.db.execute("SELECT count(*) FROM coverages").fetchone(), (2,))
        self.assertEqual(self.db.execute("SELECT status FROM collection_requests WHERE query='jo paris'").fetchone(),
                         ("published",))

    def test_missing_country_and_failure(self):
        self.db.execute("""
            INSERT INTO collection_requests (query, country_code)
            VALUES ('paris-ouverture-jo-2024-07-26', 'GB'), ('paris-ouverture-jo-2024-07-26', 'AF')
        """)
        self.assertEqual(process_pending(self.db), 0)
        self.assertEqual(self.db.execute("SELECT source_name FROM coverage_candidates").fetchall(),
                         [("The Guardian",)])
        self.assertEqual(dict(self.db.execute("SELECT country_code, status FROM collection_requests")),
                         {"GB": "review", "AF": "empty"})
        self.db.execute("INSERT INTO collection_requests (query) VALUES ('jo paris')")
        with patch("targeted.collect", side_effect=OSError), self.assertLogs(level="ERROR"):
            self.assertEqual(process_pending(self.db), 1)
        self.assertEqual(self.db.execute("SELECT count(*) FROM collection_requests WHERE status='failed'").fetchone(), (1,))
