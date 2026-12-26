import io
import json
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

import psycopg

from find_coverage import find_coverage
from import_candidates import import_batch, normalize_batch
from import_demo import validate_corpus, write_catalog


class FindCoverageTest(unittest.TestCase):
    def test_country_query_and_reviewed_followup(self):
        corpus = json.loads(Path("/data/events.json").read_text(encoding="utf-8"))
        reviewed = json.loads(Path("/data/coverage_followup.json").read_text(encoding="utf-8"))
        event_id = corpus["events"][0]["id"]
        with psycopg.connect() as connection, connection.transaction(force_rollback=True):
            connection.execute("CREATE SCHEMA coverage_test")
            connection.execute("SET LOCAL search_path TO coverage_test")
            write_catalog(connection, *validate_corpus(corpus))

            with patch("find_coverage.urlopen") as fetch:
                covered = find_coverage(connection, event_id, "Reko Diq", "PK", "Pakistan")
                self.assertEqual(covered["cases"][0]["status"], "already_covered")
                fetch.assert_not_called()

                fetch.return_value = io.BytesIO(b'{"articles":[]}')
                empty = find_coverage(connection, event_id, "Reko Diq", "AF", "Afghanistan")
                self.assertEqual(empty["cases"][0]["status"], "no_results")
                self.assertIn("sourcecountry%3Aafghanistan", fetch.call_args.args[0])

                fetch.return_value = io.BytesIO(b'{"articles":[{"url":"https://media.example/report","sourcecountry":"Afghanistan"}]}')
                found = find_coverage(connection, event_id, "Reko Diq", "AF", "Afghanistan")
                self.assertEqual(found["cases"][0]["status"], "candidates")
                row, = normalize_batch(found)
                self.assertEqual(row["event_key"], event_id)

                fetch.side_effect = HTTPError("https://api.gdeltproject.org", 429, "Rate limited", {}, None)
                with self.assertRaises(HTTPError):
                    find_coverage(connection, event_id, "Reko Diq", "AF", "Afghanistan")

            self.assertEqual(import_batch(connection, reviewed), 4)
            rows = connection.execute("""
                SELECT COALESCE(original_article_uri, url), count(*)
                FROM coverage_candidates WHERE event_key = %s GROUP BY 1
            """, (event_id,)).fetchall()
            self.assertEqual(dict(rows), {
                "https://amu.tv/259294/": 1,
                "https://apnews.com/article/b780a1e7b1c8938d926273cc7975b034": 3,
            })
            self.assertEqual(connection.execute("SELECT count(*) FROM coverages").fetchone(), (3,))
