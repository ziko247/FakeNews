import argparse
import json
import sys
from pathlib import Path

import pandas as pd
import pandera.pandas as pa
import psycopg
from psycopg.types.json import Jsonb


TEXT = pa.Column(str, pa.Check.str_matches(r"^\s*\S"))
DATE = pa.Column(str, pa.Check.str_matches(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$"))
COUNTRY = pa.Check.str_matches(r"^[A-Z]{2}$")

# Annotations des anciens lots, dont les fichiers suivis par DVC restent inchangés.
LEGACY = {
    "conflits": ("reko-diq-briefing-2026-12-21", "cachemire-2025-05-10", "minab-2026-02-28",
                 "caracas-2026-01-03", "gaza-2023-10-17", "kakhovka-2023-06-06"),
    "catastrophes": ("mandalay-2025-03-28", "valence-2024-10-29", "derna-2023-09-11",
                     "haouz-2023-09-08", "pazarcik-2023-02-06"),
    "accidents": ("potomac-2025-01-29", "muan-2024-12-29", "titan-2023-06-22",
                  "adamuz-2026-01-18", "ahmedabad-2025-06-12", "baltimore-pont-2024-03-26"),
    "incendies": ("palisades-2025-01-07", "crans-2026-01-01", "lahaina-2023-08-08", "notre-dame-2019-04-15"),
}
LEGACY_CATEGORY = {key: category for category, keys in LEGACY.items() for key in keys}
MEDIA_TYPES = {
    "broadcast": ["abc-news-au", "al-jazeera", "amu-tv", "cbs-news"],
    "newspaper": ["dawn", "el-pais", "hurriyet", "le-matin", "le-monde", "la-times", "the-guardian",
                  "indian-express", "korea-times", "the-statesman", "times-of-israel"],
    "independent": ["civil-beat", "kyiv-independent", "global-voices"],
    "agency": ["iran-press"],
}
LEGACY_TYPES = {key: kind for kind, ids in MEDIA_TYPES.items() for key in ids}
LEGACY_GENRES = {"minab-the-guardian": "analysis", "minab-toi-reuters": "news", "minab-cbs-afp": "news",
                 "dawn-2052793": "news", "abc-news-107527212": "news", "the-statesman-1503677182": "news"}

SCHEMAS = {
    "events": pa.DataFrameSchema({
        "id": TEXT,
        "category": pa.Column(str, pa.Check.isin(list(LEGACY))),
        "title": TEXT,
        "search_titles": pa.Column(str),
        "date": DATE,
        "city": TEXT,
        "country_code": pa.Column(str, COUNTRY),
        "concerned_country_codes": pa.Column(object),
        "summary": TEXT,
        "reported_in_common": pa.Column(object),
        "disputed_claims": pa.Column(object),
    }, unique=["id"], strict=True),
    "media": pa.DataFrameSchema({
        "id": TEXT,
        "name": TEXT,
        "media_type": pa.Column(str, pa.Check.isin(["broadcast", "newspaper", "magazine", "independent", "agency", "unknown"]), required=False),
        "country_code": pa.Column(str, COUNTRY, nullable=True),
    }, unique=["id"], strict=True),
    "articles": pa.DataFrameSchema({
        "id": TEXT,
        "media_id": TEXT,
        "title": TEXT,
        "url": pa.Column(str, pa.Check.str_matches(r"^https?://[^\s/]+(?:[/?#][^\s]*)?$"), unique=True),
        "publication_date": DATE,
        "language": TEXT,
        "reporting_credit": pa.Column(str, nullable=True),
        "genre": pa.Column(str, pa.Check.isin(["news", "analysis", "editorial", "opinion", "verification", "unknown"]), required=False),
        "original_url": pa.Column(str, pa.Check.str_matches(r"^https?://[^\s/]+(?:[/?#][^\s]*)?$"), nullable=True, required=False),
    }, unique=["id"], strict=True),
    "coverages": pa.DataFrameSchema({
        "event_id": TEXT,
        "article_id": TEXT,
        "angle": TEXT,
        "annotation_basis": pa.Column(str, pa.Check.isin(["article_body", "excerpt", "title"])),
    }, unique=["event_id", "article_id"], strict=True),
}


def validate_corpus(corpus):
    language = corpus["annotation_language"]
    if not isinstance(language, str) or not language.strip():
        raise ValueError("La langue des annotations est obligatoire.")

    tables = {name: corpus[name] for name in SCHEMAS}
    normalized_events = []
    for event in tables["events"]:
        row = event.copy()
        row.setdefault("category", LEGACY_CATEGORY.get(row["id"]))
        row.setdefault("search_titles", "")
        location = row.pop("location")
        row["city"] = location["city"]
        row["country_code"] = location["country_code"]
        normalized_events.append(row)
    tables["events"] = normalized_events

    for name, schema in SCHEMAS.items():
        frame = pd.DataFrame(tables[name])
        # pandas infère « object » quand toute la colonne facultative est inconnue.
        for column in ("country_code", "reporting_credit", "original_url"):
            if column in frame and frame[column].isna().all():
                frame[column] = frame[column].astype("string")
        schema.validate(frame, lazy=True)

    for event in tables["events"]:
        covered = {
            row["article_id"] for row in tables["coverages"] if row["event_id"] == event["id"]
        }
        statements = [
            statement for claim in event["disputed_claims"] for statement in claim["statements"]
        ]
        for statement in statements:
            if not statement["attributed_to"].strip():
                raise ValueError("Une déclaration contestée doit être attribuée.")
        for item in event["reported_in_common"] + statements:
            references = item["article_ids"]
            if not references or not covered.issuperset(references):
                raise ValueError(f"Référence hors des couvertures de l’événement {event['id']}.")

    return language, tables


def migrate_categories(connection):
    with connection.transaction():
        connection.execute(Path(__file__).with_name("schema.sql").read_text(encoding="utf-8"))
        for category, ids in LEGACY.items():
            connection.execute("UPDATE events SET category=%s WHERE category IS NULL AND id=ANY(%s)",
                               (category, list(ids)))
        for kind, ids in MEDIA_TYPES.items():
            connection.execute("UPDATE media SET media_type=%s WHERE media_type IS NULL AND id=ANY(%s)", (kind, ids))
        for key, genre in LEGACY_GENRES.items():
            connection.execute("UPDATE articles SET genre=%s WHERE genre IS NULL AND id=%s", (genre, key))


def write_catalog(connection, language, tables, *, editorial=False):
    events = [
        dict(event, annotation_language=language,
             reported_in_common=Jsonb(event["reported_in_common"]),
             disputed_claims=Jsonb(event["disputed_claims"]))
        for event in tables["events"]
    ]
    # Les contraintes SQL annulent le lot entier si un rattachement est invalide.
    with connection.transaction(), connection.cursor() as cursor:
        if not editorial:
            migrate_categories(connection)
            if connection.execute("SELECT 1 FROM editor_account").fetchone():
                raise ValueError("Administration active. Publiez depuis /admin.")
        cursor.executemany("""
            INSERT INTO events (id, category, title, search_titles, event_date, city, country_code, concerned_country_codes,
                                summary, annotation_language, reported_in_common, disputed_claims)
            VALUES (%(id)s, %(category)s, %(title)s, %(search_titles)s, %(date)s, %(city)s, %(country_code)s, %(concerned_country_codes)s,
                    %(summary)s, %(annotation_language)s, %(reported_in_common)s, %(disputed_claims)s)
            ON CONFLICT (id) DO UPDATE SET category = COALESCE(events.category, excluded.category),
                title = excluded.title, event_date = excluded.event_date,
                city = excluded.city, country_code = excluded.country_code, search_titles = excluded.search_titles,
                concerned_country_codes = excluded.concerned_country_codes, summary = excluded.summary,
                annotation_language = excluded.annotation_language, reported_in_common = excluded.reported_in_common,
                disputed_claims = excluded.disputed_claims
        """, events)
        write_coverages(cursor, tables)


def write_coverages(cursor, tables):
    cursor.executemany("""
        INSERT INTO media (id, name, country_code, media_type)
        VALUES (%(id)s, %(name)s, %(country_code)s, %(media_type)s)
        ON CONFLICT (id) DO UPDATE SET name = excluded.name, country_code = excluded.country_code,
            media_type = COALESCE(NULLIF(excluded.media_type,'unknown'), media.media_type)
    """, ({"media_type": LEGACY_TYPES.get(row["id"]), **row} for row in tables["media"]))
    cursor.executemany("""
        INSERT INTO articles (id, media_id, title, url, publication_date, language, reporting_credit, genre, original_url)
        VALUES (%(id)s, %(media_id)s, %(title)s, %(url)s, %(publication_date)s, %(language)s, %(reporting_credit)s,
                %(genre)s, %(original_url)s)
        ON CONFLICT (id) DO UPDATE SET media_id = excluded.media_id, title = excluded.title, url = excluded.url,
            publication_date = excluded.publication_date, language = excluded.language,
            reporting_credit = excluded.reporting_credit, genre = COALESCE(excluded.genre, articles.genre),
            original_url = COALESCE(excluded.original_url, articles.original_url)
    """, ({"genre": LEGACY_GENRES.get(row["id"]), "original_url": None, **row} for row in tables["articles"]))
    cursor.executemany("""
        INSERT INTO coverages (event_id, article_id, angle, annotation_basis)
        VALUES (%(event_id)s, %(article_id)s, %(angle)s, %(annotation_basis)s)
        ON CONFLICT (event_id, article_id) DO UPDATE SET angle = excluded.angle,
            annotation_basis = excluded.annotation_basis
    """, tables["coverages"])


def main():
    parser = argparse.ArgumentParser(description="Importer un corpus annoté dans PostgreSQL.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("corpus", type=Path, nargs="?")
    mode.add_argument("--migrate-categories", action="store_true")
    args = parser.parse_args()
    try:
        if args.migrate_categories:
            with psycopg.connect() as connection:
                migrate_categories(connection)
            return 0
        language, tables = validate_corpus(json.loads(args.corpus.read_text(encoding="utf-8")))
        with psycopg.connect() as connection:
            write_catalog(connection, language, tables)
            from targeted import publish_local_sources
            publish_local_sources(connection)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, pa.errors.SchemaErrors, psycopg.Error) as error:
        print(f"Échec de l’import. {error}", file=sys.stderr)
        return 1

    print(f"Import terminé. {len(tables['events'])} événement(s), {len(tables['coverages'])} couverture(s).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
