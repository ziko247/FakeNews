import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import HTTPError

import psycopg

from feeds import refresh
from targeted import process_pending, publish


ITEM = b"""<item><title>Festival de Tanger</title><link>https://fr.globalvoices.org/2026/12/29/1/</link>
<pubDate>Tue, 29 Dec 2026 11:34:25 +0000</pubDate></item>"""


class FeedTest(unittest.TestCase):
    def setUp(self):
        self.db = psycopg.connect()
        self.addCleanup(self.db.close)
        self.db.execute("CREATE SCHEMA feeds_test")
        self.db.execute("SET LOCAL search_path TO feeds_test")
        self.db.execute(Path("schema.sql").read_text(encoding="utf-8"))

    @patch("feeds.fetch", return_value=b"<rss><channel>" + ITEM * 2 + b"</channel></rss>")
    def test_budget_duplicate_and_review(self, fetch):
        refresh(self.db, "fr")
        refresh(self.db, "fr")
        fetch.assert_called_once()
        self.db.execute("UPDATE feed_state SET next_attempt=now()")
        refresh(self.db, "fr")
        self.assertEqual(self.db.execute("SELECT count(*) FROM coverage_candidates").fetchone(), (1,))
        self.db.execute("INSERT INTO collection_requests (query) VALUES ('festival tanger')")
        self.assertEqual(process_pending(self.db), 0)
        self.assertEqual(self.db.execute("SELECT status FROM collection_requests").fetchone(), ("review",))
        self.assertEqual(self.db.execute("SELECT count(*) FROM feed_matches").fetchone(), (1,))
        self.assertEqual(self.db.execute("SELECT count(*) FROM events").fetchone(), (0,))

    @patch("feeds.fetch", side_effect=HTTPError("url", 429, "limit", {"Retry-After": "86400"}, None))
    def test_rate_limit(self, fetch):
        with self.assertRaises(HTTPError):
            refresh(self.db, "ar")
        refresh(self.db, "ar")
        fetch.assert_called_once()
        self.assertTrue(self.db.execute("SELECT next_attempt >= now()+interval '23h' FROM feed_state").fetchone()[0])

    @patch("feeds.fetch", return_value=b"<rss><channel>" + ITEM + b"</channel></rss>")
    def test_manual_review(self, fetch):
        refresh(self.db, "fr")
        request_id, = self.db.execute(
            "INSERT INTO collection_requests (query) VALUES ('festival tanger') RETURNING id").fetchone()
        self.assertEqual(process_pending(self.db), 0)
        dossier = {
            "annotation_language": "fr",
            "events": [{"id": "festival", "title": "Festival", "date": "2026-12-29",
                        "location": {"city": "Tanger", "country_code": "MA"}, "concerned_country_codes": ["MA"],
                        "summary": "Exemple fictif", "disputed_claims": [], "reported_in_common": []}],
            "media": [{"id": "global-voices", "name": "Global Voices", "country_code": None}],
            "articles": [{"id": "gv-1", "media_id": "global-voices", "title": "Festival de Tanger",
                          "url": "https://example.org/1", "language": "fr", "publication_date": "2026-12-29",
                          "reporting_credit": None}],
            "coverages": [{"event_id": "festival", "article_id": "gv-1", "angle": "Annonce du festival",
                           "annotation_basis": "title"}],
        }
        with TemporaryDirectory() as folder:
            path = Path(folder) / "revue.json"
            path.write_text(json.dumps(dossier), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "candidat"):
                publish(self.db, path, request_id)
            dossier["articles"][0]["url"], = self.db.execute("SELECT url FROM feed_matches").fetchone()
            path.write_text(json.dumps(dossier), encoding="utf-8")
            publish(self.db, path, request_id)
            self.assertEqual(self.db.execute("SELECT status,event_key FROM collection_requests").fetchone(),
                             ("published", "festival"))
            self.db.execute("UPDATE collection_requests SET status='review', event_key=NULL")
            with self.assertRaisesRegex(ValueError, "remplacer"):
                publish(self.db, path, request_id)
