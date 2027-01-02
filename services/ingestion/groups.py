"""Regroupements provisoires des titres récents, sans publication."""
import re
from datetime import timedelta
from urllib.parse import urlsplit
from psycopg.types.json import Jsonb


# Sélection éditoriale pour NewsAPI. Le genre de chaque article reste à vérifier.
DOMAINS = {
    "bbc.co.uk": "broadcast", "bbc.com": "broadcast", "cbsnews.com": "broadcast",
    "aljazeera.com": "broadcast", "theguardian.com": "newspaper", "reuters.com": "agency",
    "theatlantic.com": "magazine", "newrepublic.com": "magazine", "newlinesmag.com": "magazine",
    "foreignpolicy.com": "magazine", "time.com": "magazine", "bellingcat.com": "independent",
    "globalvoices.org": "independent", "civilbeat.org": "independent", "kyivindependent.com": "independent",
    "snopes.com": "independent",
}


def media_type(url):
    host = urlsplit(url).hostname or ""
    return next((kind for domain, kind in DOMAINS.items()
                 if host == domain or host.endswith("." + domain)), "unknown")


TOPICS = {
    "conflit": "war wars guerre حرب attack attacks attaque attaques هجوم airstrike airstrikes strike strikes frappe frappes invasion bombing bombings bombardement قصف conflict conflit نزاع",
    "catastrophe": "earthquake earthquakes séisme زلزال flood floods inondation inondations فيضان cyclone hurricane tsunami",
    "accident": "crash accident explosion انفجار collision fire incendie حريق",
    "information": "propaganda propagande دعاية disinformation désinformation misinformation censorship censure répression repression protest protests manifestations",
}
STOP = set("the and for from after with over into how why this that des les une dans après pour sur par aux avec عن على في من".split())


def cluster(rows):
    anchors = []
    for url, title, date in rows:
        words = set(re.findall(r"[^\W_]+", title.casefold()))
        topic = next((k for k, v in TOPICS.items() if words.intersection(v.split())), None)
        if not topic:
            continue
        if words & {"stocks", "bitcoin", "gameplay", "season", "trailer", "crypto", "film", "movie"}:
            continue
        names = {w.casefold() for w in re.findall(r"[^\W_]+", title)
                 if w[0].isupper() and len(w) >= 3}
        strikes = bool(words & {"strike", "strikes", "airstrike", "airstrikes", "attack", "attacks"})
        terms = words - STOP - set(TOPICS[topic].split())
        names &= terms
        numbers = {w for w in terms if w.isdecimal()}
        best, anchor = 0, url
        for other, previous, when, category, counts, entities, attack in anchors:
            if category != topic or abs(date - when) > timedelta(hours=48):
                continue
            if numbers and counts and numbers != counts:
                continue
            shared = terms & previous
            # Deux noms propres communs et une même action sur une fenêtre courte.
            if strikes and attack and len(names & entities) >= 2 and abs(date - when) <= timedelta(hours=12):
                if best < 0.6:
                    best, anchor = 0.6, other
            if len(shared) < 3:
                continue
            score = len(shared) / len(terms | previous)
            if score >= 0.6 and score > best:
                best, anchor = score, other
        if anchor == url:
            anchors.append((url, terms, date, topic, numbers, names, strikes))
        yield url, anchor, topic


def regroup(db):
    with db.transaction(), db.cursor() as cursor:
        cursor.execute("LOCK TABLE news_groups IN SHARE ROW EXCLUSIVE MODE")
        rows = db.execute("""
            SELECT DISTINCT url, title, published_at FROM coverage_candidates
            WHERE provider IN ('global_voices','newsapi') AND title IS NOT NULL
              AND published_at BETWEEN now() - interval '30 days' AND now()
            ORDER BY published_at, url
        """).fetchall()
        cursor.execute("DELETE FROM news_groups")
        cursor.executemany("INSERT INTO news_groups (url, anchor_url, topic) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
                           cluster(rows))
        enqueue(db)


def enqueue(db):
    """Conserver une copie privée des pistes, même après expiration du groupe."""
    with db.transaction(), db.cursor() as cur:
        cur.execute("LOCK TABLE reviews IN SHARE ROW EXCLUSIVE MODE")
        cur.execute("""SELECT id, draft FROM reviews ORDER BY created_at""")
        seen = {s["url"]: key for key, draft in cur for s in draft["sources"]}
        cur.execute("""
            SELECT DISTINCT ON (g.url) g.anchor_url, g.topic, c.url, c.title, c.source_name,
                   c.language, c.published_at, c.original_article_uri, c.observed_at, c.reporting_credit
            FROM news_groups g JOIN coverage_candidates c USING(url)
            WHERE c.provider IN ('newsapi','global_voices') AND c.published_at IS NOT NULL
            ORDER BY g.url, c.observed_at DESC
        """)
        batches = {}
        for anchor, topic, url, title, name, lang, date, original, observed, credit in cur:
            batch = batches.setdefault(anchor, {"topic": topic, "sources": [], "parent": None})
            if url in seen:
                batch["parent"] = seen[url]
                continue
            batch["sources"].append(dict(url=url, title=title, name=name, language=lang,
                                         credit=credit or "", media_type=media_type(url),
                                         date=date.date().isoformat(), original=original,
                                         observed=observed.isoformat() if observed else None))
        for batch in batches.values():
            if not batch["sources"]:
                continue
            first = batch["sources"][0]
            category = {"conflit": "conflits", "catastrophe": "catastrophes",
                        "accident": "accidents"}.get(batch["topic"], "")
            if re.search(r"\b(fire|incendie|حريق)\b", first["title"], re.I):
                category = "incendies"
            draft = dict(title=first["title"], category=category, sources=batch["sources"])
            cur.execute("INSERT INTO reviews (draft, parent) VALUES (%s,%s)", (Jsonb(draft), batch["parent"]))
