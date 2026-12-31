"""Regroupements provisoires des titres récents, sans publication."""
import re
from datetime import timedelta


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
            SELECT url, title, published_at FROM coverage_candidates
            WHERE provider IN ('global_voices','newsapi') AND title IS NOT NULL
              AND published_at BETWEEN now() - interval '30 days' AND now()
            ORDER BY published_at, url
        """).fetchall()
        cursor.execute("DELETE FROM news_groups")
        cursor.executemany("INSERT INTO news_groups (url, anchor_url, topic) VALUES (%s,%s,%s)",
                           cluster(rows))
