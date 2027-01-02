"""Déclarations publiques et lecture des articles par rapport à chacune."""
import json
from datetime import date, datetime
from pathlib import Path
from typing import Annotated, Literal

from fastapi import HTTPException
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field, HttpUrl, StringConstraints, model_validator

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1500)]
Stance = Literal["support", "oppose", "report", "unknown"]


class Rating(BaseModel):
    stance: Stance
    reason: Text
    kind: Literal["article", "wire", "opinion"] = "article"


class Declaration(BaseModel):
    country: str = Field(pattern="^[A-Z]{2}$")
    author: Text
    summary: Text
    form: Literal["citation", "paraphrase"]
    source_article_id: str = ""
    official_url: HttpUrl | None = None
    official_date: date | None = None
    ratings: dict[str, Rating] = {}

    @model_validator(mode="after")
    def source(self):
        if self.source_article_id:
            if self.official_url or self.official_date:
                raise ValueError("Une seule provenance par déclaration.")
        elif not self.official_url or not self.official_date or self.official_url.username:
            raise ValueError("Document officiel et date requis.")
        return self


class Revision(BaseModel):
    revision: int = Field(ge=0)
    declarations: list[Declaration] = Field(max_length=30)


class Analysis(Declaration):
    media_positions: dict[str, Stance]
    counts: dict[Stance, int]


class Comparison(BaseModel):
    revision: int
    validated_by: str | None = None
    validated_at: datetime | None = None
    declarations: list[Analysis]


def save_comparison(db, event_id, body):
    if not db.execute("SELECT id FROM events WHERE id=%s AND visible FOR UPDATE", (event_id,)).fetchone():
        raise HTTPException(404, "Dossier introuvable.")
    latest = db.execute("SELECT COALESCE(max(revision),0) FROM event_comparisons WHERE event_id=%s",
                        (event_id,)).fetchone()[0]
    if latest != body.revision:
        raise HTTPException(409, "La comparaison a changé. Actualisez la fiche.")
    articles = {key: (credit, genre, origin) for key, credit, genre, origin in db.execute("""
        SELECT c.article_id, a.reporting_credit, a.genre, a.original_url FROM coverages c JOIN articles a ON a.id=c.article_id
        WHERE c.event_id=%s FOR SHARE
    """, (event_id,))}
    for ref in body.declarations:
        if (ref.source_article_id and ref.source_article_id not in articles) or ref.ratings.keys() - articles.keys():
            raise HTTPException(422, "Chaque article doit appartenir à ce dossier.")
        for key, rating in ref.ratings.items():
            credit, genre, origin = articles[key]
            if genre == "opinion":
                rating.kind = "opinion"
            elif origin:
                rating.kind = "wire"
            if rating.kind in ("opinion", "wire") and not credit:
                raise HTTPException(422, "La tribune ou la dépêche doit être créditée.")
    db.execute("""
        INSERT INTO event_comparisons (event_id,revision,validated_by,declarations)
        VALUES (%s,%s,'Rédaction locale',%s)
    """, (event_id, latest + 1, Jsonb(body.model_dump(mode="json")["declarations"])))
    return {"revision": latest + 1}


def analyse(ref, articles):
    # Un article retiré ne doit plus figurer dans le détail public.
    ratings = {key: r for key, r in ref.ratings.items() if key in articles}
    groups = {}
    for key, rating in ratings.items():
        media = articles[key]["media"]["id"]
        groups.setdefault(media, set()).add(rating.stance)
    positions = {media: next(iter(values)) if len(values) == 1 else "unknown"
                 for media, values in groups.items()}
    counts = dict.fromkeys(("support", "oppose", "report", "unknown"), 0)
    for stance in positions.values():
        counts[stance] += 1
    return Analysis(**ref.model_dump(exclude={"ratings"}), ratings=ratings,
                    media_positions=positions, counts=counts)


DEMO = json.loads(Path(__file__).with_name("demo_comparisons.json").read_text(encoding="utf-8"))


def demo(event):
    # Seules les attributions explicitement sélectionnées ont une comparaison.
    statements = {(item["attributed_to"], key): item["summary"]
                  for claim in event["disputed_claims"] for item in claim["statements"]
                  for key in item["article_ids"]}
    return [Declaration(**ref, form="paraphrase", summary=summary)
            for ref in DEMO.get(event["id"], [])
            if (summary := statements.get((ref["author"], ref["source_article_id"])))]


def read_comparison(db, event, coverages):
    row = db.execute("""
        SELECT revision,validated_by,validated_at,declarations FROM event_comparisons
        WHERE event_id=%s ORDER BY revision DESC LIMIT 1
    """, (event["id"],)).fetchone()
    articles = {item["article_id"]: item for item in coverages}
    refs = [Declaration(**ref) for ref in row.pop("declarations")] if row else demo(event)
    return Comparison(**(row or {"revision": 0}), declarations=[
        analyse(ref, articles) for ref in refs if not ref.source_article_id or ref.source_article_id in articles
    ])
