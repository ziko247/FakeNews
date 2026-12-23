import json
import unittest
from pathlib import Path

import pandera.pandas as pa
import psycopg

from import_demo import validate_corpus, write_catalog


def load_fixture():
    return json.loads(Path("/data/events.json").read_text(encoding="utf-8"))


class ImportDemoTest(unittest.TestCase):
    def test_missing_title_is_rejected(self):
        corpus = load_fixture()
        for article in corpus["articles"]:
            del article["title"]
        with self.assertRaises(pa.errors.SchemaErrors):
            validate_corpus(corpus)

    def test_reimport_and_rollback(self):
        corpus = load_fixture()
        with psycopg.connect() as connection, connection.transaction(force_rollback=True):
            # Les tables de cet essai restent dans une transaction isolée du catalogue public.
            connection.execute("CREATE SCHEMA ingestion_test")
            connection.execute("SET LOCAL search_path TO ingestion_test")
            write_catalog(connection, *validate_corpus(corpus))
            write_catalog(connection, *validate_corpus(corpus))
            self.assertEqual(connection.execute("SELECT count(*) FROM events").fetchone(), (1,))
            self.assertEqual(connection.execute("SELECT count(*) FROM coverages").fetchone(), (3,))
            self.assertEqual(connection.execute("SELECT count(*) FROM articles").fetchone(), (3,))
            self.assertEqual(connection.execute("SELECT count(*) FROM media").fetchone(), (3,))

            initial_title = corpus["events"][0]["title"]
            corpus["events"][0]["title"] = "Modification à annuler"
            corpus["articles"][-1]["media_id"] = "missing-media"
            with self.assertRaises(psycopg.errors.ForeignKeyViolation):
                write_catalog(connection, *validate_corpus(corpus))
            title, claims = connection.execute("SELECT title, disputed_claims FROM events").fetchone()
            self.assertEqual(title, initial_title)
            self.assertEqual(claims, corpus["events"][0]["disputed_claims"])
