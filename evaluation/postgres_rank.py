"""Exécuté dans le conteneur search avec le corpus en entrée standard."""
import json
import sys

import psycopg
from app import SEARCH_EVENTS


corpus = json.load(sys.stdin)
with psycopg.connect() as connection, connection.transaction(force_rollback=True):
    # La table de session masque le catalogue publié pour cette connexion seulement.
    connection.execute("CREATE TEMP TABLE events (id text PRIMARY KEY, title text, city text, summary text, event_date date, search_titles text, category text, visible boolean DEFAULT true)")
    with connection.cursor() as cursor:
        cursor.executemany("INSERT INTO pg_temp.events VALUES (%s, %s, %s, %s, %s, %s, NULL)", [
            (e["id"], e["title"], e.get("location", {}).get("city", ""), e["summary"], e.get("date"),
             e.get("search_titles", ""))
            for e in corpus["events"]
        ])
    results = [connection.execute(SEARCH_EVENTS, (q["text"], None, None)).fetchmany(3) for q in corpus["queries"]]
    print(json.dumps({"sql": SEARCH_EVENTS, "results": results}))
