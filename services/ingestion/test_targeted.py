import unittest
from pathlib import Path
from unittest.mock import patch

import psycopg

from targeted import SOURCES, process_pending, publish, publish_local_sources


class TargetedTest(unittest.TestCase):
    def setUp(self):
        self.db = psycopg.connect()
        self.addCleanup(self.db.close)
        self.db.execute("CREATE SCHEMA targeted_test")
        self.db.execute("SET LOCAL search_path TO targeted_test")
        self.db.execute(Path("schema.sql").read_text(encoding="utf-8"))

    def test_review_before_publication(self):
        path = SOURCES / "notre_dame.json"
        with self.assertRaises(ValueError):
            publish(self.db, path)
        self.db.execute("INSERT INTO collection_requests (query) VALUES ('incendie paris'), ('jo paris')")
        self.assertEqual(process_pending(self.db), 0)
        self.assertEqual(process_pending(self.db), 0)
        self.assertEqual(dict(self.db.execute("SELECT query, status FROM collection_requests")),
                         {"incendie paris": "review", "jo paris": "empty"})
        self.assertEqual(self.db.execute("SELECT count(*) FROM coverage_candidates").fetchone(), (2,))
        self.assertEqual(self.db.execute("SELECT count(*) FROM events").fetchone(), (0,))
        publish(self.db, path)
        self.assertEqual(self.db.execute("SELECT count(*) FROM coverages").fetchone(), (2,))
        self.assertEqual(self.db.execute("SELECT status FROM collection_requests WHERE query='incendie paris'").fetchone(),
                         ("published",))

    def test_automatic_coverage_without_click_or_duplicate(self):
        from import_demo import validate_corpus, write_catalog
        import json

        corpus = json.loads(Path("/data/dossiers.json").read_text(encoding="utf-8"))
        write_catalog(self.db, *validate_corpus(corpus))
        publish_local_sources(self.db)
        publish_local_sources(self.db)
        self.assertEqual(self.db.execute("""
            SELECT count(*), count(DISTINCT m.country_code) FROM coverages c
            JOIN articles a ON a.id=c.article_id JOIN media m ON m.id=a.media_id
            WHERE c.event_id='minab-2026-02-28'
        """).fetchone(), (5, 5))
        self.assertEqual(self.db.execute("SELECT count(*) FROM collection_requests").fetchone(), (0,))

    def test_country_review_is_scoped_and_unpublished(self):
        for country, source in [("IR", "Iran Press"), ("US", "CBS News"), ("IL", "The Times of Israel")]:
            self.db.execute("INSERT INTO collection_requests (query, country_code) VALUES (%s, %s)",
                            ("minab-2026-02-28", country))
            self.assertEqual(process_pending(self.db), 0)
            self.assertEqual(self.db.execute(
                "SELECT status FROM collection_requests WHERE country_code=%s", (country,)).fetchone(), ("review",))
            self.assertEqual(self.db.execute(
                "SELECT source_name FROM coverage_candidates WHERE source_location #>> '{label,eng}'=%s",
                (country,)).fetchall(), [(source,)])
        self.assertEqual(self.db.execute("SELECT count(*) FROM coverages").fetchone(), (0,))

    def test_missing_country_and_failure(self):
        self.db.execute("""
            INSERT INTO collection_requests (query, country_code)
            VALUES ('notre-dame-2019-04-15', 'GB'), ('notre-dame-2019-04-15', 'AF')
        """)
        self.assertEqual(process_pending(self.db), 0)
        self.assertEqual(self.db.execute("SELECT source_name FROM coverage_candidates").fetchall(),
                         [("The Guardian",)])
        self.assertEqual(dict(self.db.execute("SELECT country_code, status FROM collection_requests")),
                         {"GB": "review", "AF": "empty"})
        self.db.execute("INSERT INTO collection_requests (query) VALUES ('incendie paris')")
        with patch("targeted.collect", side_effect=OSError), self.assertLogs(level="ERROR"):
            self.assertEqual(process_pending(self.db), 1)
        self.assertEqual(self.db.execute("SELECT count(*) FROM collection_requests WHERE status='failed'").fetchone(), (1,))
