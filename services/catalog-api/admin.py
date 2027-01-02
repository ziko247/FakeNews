"""Administration locale. Un compte, une session active et une file privée."""
import hashlib
import secrets
import sys
from datetime import date as Date
from typing import Literal
from urllib.parse import urlsplit
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import FileResponse
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field, SecretStr
from comparisons import Revision, save_comparison
from groups import media_type

router = APIRouter(prefix="/admin", include_in_schema=False)
COOKIE = "fn_editor"
HEADERS = {"Cache-Control": "no-store", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer",
           "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"}


def digest(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2**17, r=8, p=1, maxmem=256*1024**2)


def setup(db, password, reset=False):
    from groups import enqueue
    from import_demo import migrate_categories
    migrate_categories(db)
    enqueue(db)
    salt = secrets.token_bytes(16)
    if reset:
        db.execute("DELETE FROM editor_account")
    db.execute("INSERT INTO editor_account (salt,password_hash) VALUES (%s,%s)", (salt, digest(password, salt)))


def protect(request: Request):
    # Un formulaire tiers ne peut pas ajouter cet en-tête. Aucune origine CORS autorisée.
    if request.headers.get("X-FakeNews") != "editor" or request.headers.get("sec-fetch-site") == "cross-site":
        raise HTTPException(403, "Requête refusée.")


def logged_in(request):
    token = request.cookies.get(COOKIE)
    if not token:
        return False
    with psycopg.connect() as db:
        return bool(db.execute("SELECT 1 FROM editor_account WHERE expires_at>now() AND session_hash=%s",
                               (hashlib.sha256(token.encode()).digest(),)).fetchone())


def require_editor(request: Request, response: Response):
    if request.method != "GET":
        protect(request)
    if not logged_in(request):
        raise HTTPException(401, "Connexion requise.")
    response.headers["Cache-Control"] = "no-store"


@router.get("")
def page(request: Request):
    return FileResponse("admin.html" if logged_in(request) else "login.html", headers=HEADERS)


@router.get("/app.js")
def script():
    return FileResponse("admin.js", headers=HEADERS, media_type="text/javascript")


class Login(BaseModel):
    password: SecretStr


@router.post("/login", dependencies=[Depends(protect)])
def login(body: Login, response: Response):
    with psycopg.connect() as db:
        account = db.execute("""SELECT salt,password_hash,blocked_until>now()
                                FROM editor_account FOR UPDATE""").fetchone()
        if not account:
            raise HTTPException(503, "Compte à initialiser dans le terminal.")
        salt, expected, blocked = account
        if blocked:
            raise HTTPException(429, "Trop de tentatives. Réessayez dans une minute.")
        password = body.password.get_secret_value()
        valid = len(password) <= 256 and secrets.compare_digest(digest(password, salt), expected)
        if valid:
            token = secrets.token_urlsafe(32)
            db.execute("""UPDATE editor_account SET failures=0, blocked_until=NULL,
                          session_hash=%s, expires_at=now()+interval '2 hours'""",
                       (hashlib.sha256(token.encode()).digest(),))
        else:
            db.execute("""UPDATE editor_account SET failures=(failures+1)%5,
                          blocked_until=CASE WHEN failures>=4 THEN now()+interval '1 minute' END""")
    if not valid:
        raise HTTPException(401, "Mot de passe incorrect.")
    response.set_cookie(COOKIE, token, httponly=True, samesite="strict", max_age=7200, path="/")
    return {"ok": True}


@router.post("/logout", dependencies=[Depends(require_editor)])
def logout(response: Response):
    with psycopg.connect() as db:
        db.execute("UPDATE editor_account SET session_hash=NULL,expires_at=NULL")
    response.delete_cookie(COOKIE)
    return {"ok": True}


@router.get("/reviews", dependencies=[Depends(require_editor)])
def reviews():
    with psycopg.connect(row_factory=psycopg.rows.dict_row) as db:
        known = {m["name"].casefold(): m for m in db.execute("SELECT name,country_code,media_type FROM media")}
        rows = db.execute("""
            SELECT r.*, COALESCE((SELECT jsonb_agg(jsonb_build_object('at',at,'action',action,'reason',reason)
                ORDER BY at DESC) FROM review_log WHERE review_id=r.id),'[]') AS history
            FROM reviews r ORDER BY created_at DESC,id
        """).fetchall()
    for row in rows:
        for source in row["draft"]["sources"]:
            if row["status"] != "pending":
                continue
            outlet = known.get(source["name"].casefold(), {})
            if not source.get("country"):
                source["country"] = outlet.get("country_code") or ""
            if source.get("media_type", "unknown") == "unknown":
                source["media_type"] = outlet.get("media_type") or media_type(source["url"])
            if source.get("genre", "unknown") == "unknown":
                sections = urlsplit(source["url"]).path.lower().split("/")
                for section, genre in (("editorial","editorial"), ("fact-check","verification"),
                                       ("analysis","analysis"), ("news","news")):
                    if section in sections:
                        source["genre"] = genre
                        break
    return rows


class Annotation(BaseModel, str_strip_whitespace=True):
    url: str
    selected: bool = True
    angle: str = Field("", max_length=2000)
    credit: str = Field("", max_length=200)
    media_type: Literal["unknown", "broadcast", "newspaper", "magazine", "independent", "agency"] = "unknown"
    genre: Literal["unknown", "news", "analysis", "editorial", "opinion", "verification"] = "unknown"
    wire_url: str = Field("", max_length=2048)
    country: str = Field("", pattern="^([A-Z]{2})?$")
    basis: Literal["title", "excerpt", "article_body"] = "title"
    author: str = Field("", max_length=200)
    statement: str = Field("", max_length=1500)
    stance: Literal["unknown", "support", "oppose", "report"] = "unknown"


class Draft(BaseModel, str_strip_whitespace=True):
    title: str = Field(max_length=1000)
    category: Literal["", "conflits", "catastrophes", "accidents", "incendies"]
    summary: str = Field("", max_length=5000)
    date: Date | None = None
    city: str = Field("", max_length=150)
    country: str = Field("", pattern="^([A-Z]{2})?$")
    countries: str = Field("", pattern="^([A-Z]{2}(, *[A-Z]{2})*)?$")
    sources: list[Annotation]


class Decision(BaseModel, str_strip_whitespace=True):
    version: int
    action: Literal["save", "reject", "publish", "withdraw", "merge", "split"]
    reason: str = Field("", max_length=500)
    target: UUID | None = None
    draft: Draft | None = None


def check(condition, message, code=422):
    if not condition:
        raise HTTPException(code, message)


def publish(db, key, draft):
    from import_demo import validate_corpus, write_catalog, write_coverages, pa
    event_id = draft.get("attachment", str(key))
    check(all(draft[f] for f in ("title","date","city","country","summary","category")),
          "Complétez le titre, la date, la ville, le pays, le résumé et la catégorie.")
    event = dict(id=event_id, title=draft["title"], summary=draft["summary"], category=draft["category"],
                 date=draft["date"], location=dict(city=draft["city"], country_code=draft["country"]),
                 concerned_country_codes=[x.strip() for x in draft.get("countries", "").split(",") if x] or [draft["country"]],
                 reported_in_common=[], disputed_claims=[])
    corpus = dict(annotation_language="fr", events=[event], articles=[], coverages=[], media=[])
    origins = set()
    media = {}
    statements = []
    for index, item in enumerate(draft["sources"]):
        if not item["selected"]:
            continue
        url = item["url"]
        parsed = urlsplit(url)
        check(parsed.scheme in ("https","http") and parsed.hostname and not parsed.username, "Lien invalide.")
        check(item["angle"], "Résumez l’angle de chaque source retenue.")
        original = item.get("original") or item["wire_url"]
        if original:
            try:
                wire = urlsplit(original)
            except ValueError as exc:
                raise HTTPException(422, "Lien de dépêche invalide.") from exc
            check(wire.scheme in ("https","http") and wire.hostname and wire.username is None and original != url,
                  "Vérifiez le lien de la dépêche d’origine.")
        if item["genre"] == "opinion" or original:
            check(item["credit"], "Précisez la signature de la tribune ou le crédit de la dépêche.")
        origin = original or url
        if "attachment" in draft:
            check(not db.execute("""
                SELECT 1 FROM coverages c JOIN articles a ON a.id=c.article_id
                WHERE c.event_id=%s AND (a.url=%s OR a.original_url=%s OR a.original_url=%s)
            """, (event_id, origin, origin, url)).fetchone(), "Cette dépêche figure déjà dans le dossier.")
        check(origin not in origins, "Deux sources reprennent la même dépêche. Gardez une seule version.")
        origins.add(origin)
        name = item["name"]
        previous = db.execute("SELECT id,country_code,media_type FROM media WHERE name=%s ORDER BY id LIMIT 1",
                              (name,)).fetchone()
        country = item["country"] or None
        if previous:
            check(not country or country == previous[1], "Vérifiez le pays déjà enregistré pour " + name)
            country = previous[1]
        media_id = previous[0] if previous else "media-" + hashlib.sha256(name.encode()).hexdigest()
        check(media_id not in media or country == media[media_id]["country_code"], "Pays incohérent pour " + name)
        kind = item["media_type"]
        known = media.get(media_id, {}).get("media_type") or (previous and previous[2])
        if known and known != "unknown":
            check(kind in ("unknown", known), "Type de média incohérent pour " + name)
            kind = known
        media[media_id] = dict(id=media_id, name=name, country_code=country, media_type=kind)
        article_id = f"{key}-{index}"
        corpus["articles"].append(dict(id=article_id, media_id=media_id, title=item["title"], url=url,
                                      language=item["language"], publication_date=item["date"],
                                      reporting_credit=item["credit"] or None, genre=item["genre"],
                                      original_url=original or None))
        corpus["coverages"].append(dict(event_id=event_id, article_id=article_id, angle=item["angle"],
                                        annotation_basis=item["basis"]))
        check(bool(item["statement"]) == bool(item["author"]), "Précisez la déclaration et son auteur ensemble.")
        if item["statement"]:
            statements.append(dict(summary=item["statement"], attributed_to=item["author"], article_ids=[article_id]))
    check(media, "Sélectionnez au moins une source.")
    if statements:
        event["disputed_claims"].append(dict(topic="Déclarations attribuées", statements=statements))
    corpus["media"] = list(media.values())
    try:
        language, tables = validate_corpus(corpus)
        if "attachment" in draft:
            check(db.execute("SELECT 1 FROM events WHERE visible AND id=%s FOR UPDATE", (event_id,)).fetchone(),
                  "La fiche d’origine a été retirée.", 409)
            check(not statements, "Une source complémentaire conserve les déclarations de la fiche.")
            with db.cursor() as cursor:
                write_coverages(cursor, tables)
        else:
            write_catalog(db, language, tables, editorial=True)
    except (pa.errors.SchemaErrors, ValueError) as exc:
        raise HTTPException(422, "Vérifiez les métadonnées et les références.") from exc
    db.execute("""UPDATE collection_requests SET status='published',event_key=%s
                  WHERE status='review' AND id IN (SELECT request_id FROM feed_matches WHERE url=ANY(%s))""",
               (event_id, [a["url"] for a in corpus["articles"]]))


def log(db, key, action, reason=""):
    db.execute("INSERT INTO review_log VALUES (%s,clock_timestamp(),%s,%s)", (key, action, reason))


def decide(db, key, decision):
    action = decision.action
    db.execute("LOCK TABLE reviews IN SHARE ROW EXCLUSIVE MODE")
    row = db.execute("SELECT version,status,draft FROM reviews WHERE id=%s", (key,)).fetchone()
    check(row, "Dossier introuvable.", 404)
    version, status, draft = row
    check(version == decision.version, "Le dossier a changé. Rechargez la page.", 409)
    if action == "withdraw":
        check(status == "published", "Cette fiche n’est pas publiée.", 409)
        if "attachment" in draft:
            db.execute("DELETE FROM coverages WHERE event_id=%s AND article_id=%s",
                       (draft["attachment"], f"{key}-0"))
        else:
            db.execute("UPDATE events SET visible=false WHERE id=%s", (str(key),))
            db.execute("UPDATE collection_requests SET status='empty',event_key=NULL WHERE event_key=%s", (str(key),))
        status = "withdrawn"
    else:
        check(status in ("pending", "draft"), "Ce dossier a déjà été traité.", 409)
        if decision.draft:
            updated = decision.draft.model_dump(mode="json")
            check([s["url"] for s in updated["sources"]] == [s["url"] for s in draft["sources"]],
                  "Les liens de la collecte ne peuvent pas être remplacés.")
            for original, edits in zip(draft["sources"], updated["sources"]):
                original.update(edits)
            if "attachment" not in draft:
                updated["sources"] = draft["sources"]
                draft = updated
        check("attachment" not in draft or action not in ("split","merge"), "Source liée à une fiche existante.")
        status = "draft"
        if action == "reject":
            check(decision.reason, "Indiquez un motif de refus.")
            status = "rejected"
        elif action == "publish":
            check(decision.draft, "Relecture requise.")
            publish(db, key, draft)
            status = "published"
        elif action == "split":
            moved = [s for s in draft["sources"] if not s.get("selected", True)]
            check(0 < len(moved) < len(draft["sources"]), "Décochez une partie des sources à séparer.")
            for s in moved:
                s["selected"] = True
            draft["sources"] = [s for s in draft["sources"] if s not in moved]
            child = dict(title=moved[0]["title"], category=draft["category"], sources=moved)
            db.execute("INSERT INTO reviews (parent,draft) VALUES (%s,%s)", (key, Jsonb(child)))
        elif action == "merge":
            check(decision.target and decision.target != key, "Choisissez un autre dossier.")
            other = db.execute("""UPDATE reviews SET status='merged',version=version+1
                                  WHERE id=%s AND status IN ('pending','draft') AND NOT (draft ? 'attachment')
                                  RETURNING draft""",
                               (decision.target,)).fetchone()
            check(other, "Dossier indisponible.", 409)
            draft["sources"].extend(other[0]["sources"])
            log(db, decision.target, "merged", str(key))
    db.execute("UPDATE reviews SET status=%s,draft=%s,version=version+1 WHERE id=%s",
               (status, Jsonb(draft), key))
    if status in ("rejected", "published"):
        # Une demande peut porter sur plusieurs dossiers. Ne la fermer qu’après le dernier.
        db.execute("""
            UPDATE collection_requests r SET status='empty',event_key=NULL
            WHERE status='review' AND EXISTS (
                SELECT 1 FROM feed_matches m WHERE m.request_id=r.id AND m.url=ANY(%s)
            ) AND NOT EXISTS (
                SELECT 1 FROM feed_matches m JOIN reviews d ON d.status IN ('draft','pending')
                CROSS JOIN jsonb_array_elements(d.draft->'sources') s
                WHERE m.request_id=r.id AND s->>'url'=m.url
            )
        """, ([s["url"] for s in draft["sources"]],))
    log(db, key, action, decision.reason)
    return {"status": status}


@router.post("/comparisons/{event_id}", dependencies=[Depends(require_editor)])
def publish_comparison(event_id: str, body: Revision):
    with psycopg.connect() as db:
        return save_comparison(db, event_id, body)


@router.post("/reviews/{key}", dependencies=[Depends(require_editor)])
def update(key: UUID, decision: Decision):
    try:
        with psycopg.connect() as db:
            return decide(db, key, decision)
    except psycopg.IntegrityError as exc:
        raise HTTPException(409, "Publication annulée. Vérifiez les liens déjà publiés et les doublons.") from exc


if __name__ == "__main__":
    password = secrets.token_urlsafe(18)
    with psycopg.connect() as connection:
        if "--reset" not in sys.argv and connection.execute("SELECT to_regclass('editor_account')").fetchone()[0]:
            if connection.execute("SELECT 1 FROM editor_account").fetchone():
                sys.exit("Compte déjà configuré. Utilisez --reset pour le remplacer.")
        setup(connection, password, "--reset" in sys.argv)
    print(password)
