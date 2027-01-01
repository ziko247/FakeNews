import unittest

import psycopg

from app import SEARCH_EVENTS


class SearchTest(unittest.TestCase):
    def test_filter_before_top_ten(self):
        with psycopg.connect() as db, db.transaction(force_rollback=True):
            db.execute("""
                CREATE TEMP TABLE events AS
                SELECT n > 0 AS visible, 'test-' || n AS id, 'Paris' AS title, '' AS city, '' AS summary,
                       '' AS search_titles, current_date - n AS event_date,
                       CASE WHEN n=101 THEN 'incendies' ELSE 'accidents' END AS category
                FROM generate_series(0,101) n
            """)
            first = db.execute(SEARCH_EVENTS, ("Paris", None, None)).fetchall()
            self.assertEqual([row[0] for row in first], [f"test-{n}" for n in range(1, 11)])
            filtered = db.execute(SEARCH_EVENTS, ("Paris", "incendies", "incendies")).fetchall()
            self.assertEqual(filtered, [("test-101", 4)])
