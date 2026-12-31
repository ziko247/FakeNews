import json
import unittest
from pathlib import Path

import pandera.pandas as pa
import psycopg

from import_demo import migrate_categories, validate_corpus, write_catalog


def load_fixture():
    return json.loads(Path("/data/events.json").read_text(encoding="utf-8"))


class ImportDemoTest(unittest.TestCase):
    def test_category_migration_preserves_corrections(self):
        with psycopg.connect() as db, db.transaction(force_rollback=True):
            db.execute("CREATE SCHEMA migration_test")
            db.execute("SET LOCAL search_path TO migration_test")
            db.execute("CREATE TABLE events (id text PRIMARY KEY)")
            db.execute("INSERT INTO events VALUES ('minab-2026-02-28'), ('minab-inconnu')")
            migrate_categories(db)
            self.assertEqual(dict(db.execute("SELECT id, category FROM events")),
                             {"minab-2026-02-28": "conflits", "minab-inconnu": None})
            db.execute("UPDATE events SET category='accidents' WHERE category IS NOT NULL")
            migrate_categories(db)
            self.assertEqual(db.execute("SELECT category FROM events WHERE id='minab-2026-02-28'").fetchone(),
                             ("accidents",))

    def test_new_category_required(self):
        corpus = load_fixture()
        event = corpus["events"][0]
        event["category"] = "sport"
        with self.assertRaises(pa.errors.SchemaErrors):
            validate_corpus(corpus)
        del event["category"]
        event["id"] = "reko-inconnu"
        with self.assertRaises(pa.errors.SchemaErrors):
            validate_corpus(corpus)

    def test_archive_has_two_distinct_media_per_event(self):
        corpus = json.loads(Path("/data/dossiers.json").read_text(encoding="utf-8"))
        _, tables = validate_corpus(corpus)
        articles = {a["id"]: a["media_id"] for a in tables["articles"]}
        for event in tables["events"]:
            ids = {c["article_id"] for c in tables["coverages"] if c["event_id"] == event["id"]}
            self.assertGreaterEqual(len({articles[key] for key in ids}), 2, event["id"])
            self.assertTrue(event["reported_in_common"])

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
