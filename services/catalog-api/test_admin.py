import json
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import psycopg
from fastapi import HTTPException

from admin import Decision, decide
from groups import enqueue
from import_demo import migrate_categories, write_catalog
from test_api import BASE_URL


class EditorialTest(unittest.TestCase):
    def setUp(self):
        self.db = psycopg.connect()
        self.addCleanup(self.db.close)
        self.db.execute("CREATE SCHEMA editorial_test")
        self.db.execute("SET LOCAL search_path TO editorial_test")
        migrate_categories(self.db)
        self.db.execute("INSERT INTO editor_account (salt,password_hash) VALUES ('test','test')")
        self.add_source("a")
        self.add_source("b")
        enqueue(self.db)
        self.key, self.draft = self.db.execute("SELECT id,draft FROM reviews").fetchone()
        self.draft.update(date="2026-11-01", city="Paris", country="FR", summary="Test privé")
        for s in self.draft["sources"]:
            s.update(angle="Un angle vérifié", selected=True)

    def add_source(self, name):
        url = "https://example.org/" + name
        self.db.execute("INSERT INTO news_groups VALUES (%s,'https://example.org/a','accident')", (url,))
        self.db.execute("""INSERT INTO coverage_candidates
            (provider,event_key,url,title,source_name,language,published_at)
            VALUES ('newsapi','news:en',%s,'Train crash',%s,'en',now())""", (url, name))

    def act(self, action, version=1, **kwargs):
        decision = Decision(action=action, draft=self.draft, version=version, **kwargs)
        with self.db.transaction():
            return decide(self.db, self.key, decision)

    def test_visitor_and_csrf(self):
        for method, headers, code in [("GET", {}, 401), ("POST", {}, 403), ("POST", {"X-FakeNews":"editor"}, 401)]:
            path = "/admin/reviews"
            data = None
            if method == "POST":
                path += "/" + str(self.key)
                data = json.dumps({"action":"reject","version":1,"reason":"test"}).encode()
            with self.assertRaises(HTTPError) as e:
                urlopen(Request(BASE_URL+path, data, headers), timeout=4)
            self.assertEqual(e.exception.code, code)

    def test_publish_once_then_withdraw(self):
        self.act("save")
        self.assertEqual(self.db.execute("SELECT count(*) FROM events").fetchone(), (0,))
        self.act("publish", 2)
        for version in (2, 3):
            with self.assertRaises(HTTPException):
                self.act("publish", version)
        self.assertEqual(self.db.execute("SELECT count(*) FROM coverages").fetchone(), (2,))
        self.act("withdraw", 3)
        self.assertEqual(self.db.execute("SELECT visible FROM events").fetchone(), (False,))
        self.assertEqual(self.db.execute("SELECT count(*) FROM review_log").fetchone(), (3,))

    def test_publication_genre_credit_and_wire(self):
        first, second = self.draft["sources"]
        first.update(genre="analysis", media_type="magazine", credit="Test Auteur")
        second.update(genre="opinion", media_type="independent")
        with self.assertRaisesRegex(HTTPException, "signature"):
            self.act("publish")
        second.update(genre="news", credit="Agence", wire_url=first["url"])
        with self.assertRaisesRegex(HTTPException, "dépêche"):
            self.act("publish")
        second["wire_url"] = "https://example.org/wire"
        self.act("publish")
        self.assertCountEqual(self.db.execute("""
            SELECT m.media_type, a.genre, a.reporting_credit, a.original_url
            FROM articles a JOIN media m ON m.id=a.media_id
        """).fetchall(), [("magazine","analysis","Test Auteur",None),
                          ("independent","news","Agence","https://example.org/wire")])

    def test_reject_survives_refresh(self):
        with self.assertRaises(HTTPException):
            self.act("reject")
        self.act("reject", reason="Hors sujet")
        enqueue(self.db)
        self.assertEqual(self.db.execute("SELECT status FROM reviews").fetchall(), [("rejected",)])
        self.add_source("c")
        enqueue(self.db)
        self.assertEqual(self.db.execute("SELECT parent FROM reviews WHERE status='pending'").fetchone(),
                         (self.key,))

    def test_split_merge_and_provenance(self):
        self.draft["sources"][1]["selected"] = False
        self.act("split")
        child, = self.db.execute("SELECT id FROM reviews WHERE parent IS NOT NULL").fetchone()
        self.draft, = self.db.execute("SELECT draft FROM reviews WHERE id=%s", (self.key,)).fetchone()
        self.act("merge", 2, target=child)
        self.draft, = self.db.execute("SELECT draft FROM reviews WHERE id=%s", (self.key,)).fetchone()
        self.assertEqual(len(self.draft["sources"]), 2)
        self.draft["sources"][0]["url"] = "https://invalid.example"
        with self.assertRaises(HTTPException):
            self.act("publish", 3)

    def test_atomic_failure_and_import_guard(self):
        with self.assertRaises(ValueError):
            write_catalog(self.db, "fr", {"events":[]})
        self.db.execute("ALTER TABLE articles ADD CONSTRAINT simulated_failure CHECK (false)")
        with self.assertRaises(psycopg.IntegrityError):
            self.act("publish")
        self.assertEqual(self.db.execute("SELECT count(*) FROM events").fetchone(), (0,))
        self.assertEqual(self.db.execute("SELECT status FROM reviews").fetchone(), ("pending",))

    def test_attachment_does_not_replace_event(self):
        from psycopg.types.json import Jsonb
        self.act("publish")
        parent = str(self.key)
        self.draft["sources"] = [dict(self.draft["sources"][0], url="https://example.org/new")]
        self.draft["attachment"] = parent
        self.key, = self.db.execute("INSERT INTO reviews (draft) VALUES (%s) RETURNING id",
                                    (Jsonb(self.draft),)).fetchone()
        self.act("publish")
        self.assertEqual(self.db.execute("SELECT count(*) FROM coverages").fetchone(), (3,))
        self.act("withdraw", 2)
        self.assertEqual(self.db.execute("SELECT count(*) FROM coverages").fetchone(), (2,))
        self.assertEqual(self.db.execute("SELECT id FROM events WHERE visible").fetchall(), [(parent,)])
