"""
Article Routes für das ERP-System
"""
from fastapi import APIRouter, HTTPException, Depends, Body, Response
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from typing import List, Optional
from datetime import datetime, timezone
import uuid

from models import User, UserRole, Article, ArticleCreate, ArticleVariant
from .helpers import (
    MAX_LISTE, STANDARD_LISTE,
    get_db, get_current_user,
    generate_variant_property_hash, find_duplicate_variant,
    generate_variant_article_number,
    read_weight_assignment, set_weight_assignment,
    rename_product_assignments, remove_product_assignments,
    filter_update,
    suchmuster,
    alle_dokumente, load_cliche_multipliers, user_has_permission,
)
from services.article_history import BELEGARTEN, FELDER, eintraege, kennzahlen, sortiert
from .helpers import produkte as produkthilfe
from .helpers.artikel_verknuepfung import artikel_anhaengen
from .helpers.artikel_verweise import (
    artikel_bezeichnung, gemerkte_nummern_entfernen, verweise_auf_produkte,
    verweise_auf_varianten, verweise_text,
)
from .helpers.artikelnummer import (
    OFFENE_BELEGE, STAMM_KOPIEN, assert_frei, nummern_absichern, pruefe_format, vergeben_an,
)
router = APIRouter()

# `STANDARD_LISTE` und `MAX_LISTE` kommen seit AUDIT.md #41 aus
# `helpers/listen` - dort stehen sie fuer alle Uebersichten an einer Stelle.


# ============================================================================
# GEWICHTS-ZUORDNUNG (Geschäftsregeln ↔ Produkt)
# ============================================================================

async def _load_business_rules() -> tuple[dict, dict | None]:
    """Geschäftsregeln laden. Liefert (rules_ohne_id, mongo_id)."""
    doc = await get_db().business_rules.find_one()
    if not doc:
        return {}, None
    mongo_id = doc.pop("_id", None)
    return doc, mongo_id


async def _save_business_rules(rules: dict, mongo_id) -> None:
    db = get_db()
    if mongo_id is not None:
        await db.business_rules.update_one({"_id": mongo_id}, {"$set": rules})
    else:
        await db.business_rules.insert_one(rules)


async def _sync_assignments_on_rename(old_name: str, new_name: str) -> None:
    """Formel-/Zuschlag-Zuordnungen einem umbenannten Produkt nachziehen."""
    rules, mongo_id = await _load_business_rules()
    if rules and rename_product_assignments(rules, old_name, new_name):
        await _save_business_rules(rules, mongo_id)


async def _drop_assignments(names: List[str]) -> None:
    """Zuordnungen gelöschter Produkte aufräumen."""
    rules, mongo_id = await _load_business_rules()
    if rules and remove_product_assignments(rules, names):
        await _save_business_rules(rules, mongo_id)


# ============================================================================
# HELPER FUNCTIONS
# ============================================================================

def _doppelte_gruppen(variants: list) -> list:
    """Die Varianten je Fingerprint, in der Reihenfolge ihres ersten Auftretens:
    ``[(hash, [variante, ...]), ...]``."""
    gruppen: dict = {}
    for variant in variants:
        gruppen.setdefault(generate_variant_property_hash(variant), []).append(variant)
    return list(gruppen.items())


def process_variants_for_duplicates(variants: list, mit_verweisen=frozenset()) -> tuple:
    """Doppelte Varianten (gleicher Fingerprint, CLAUDE.md 5.2) zusammenlegen.

    Liefert ``(varianten, duplicate_info, nicht_zusammenlegbar)``.

    Je Gruppe bleibt **die Variante mit Verweisen** (``mit_verweisen``: ihre
    IDs, `helpers/artikel_verweise`), sonst wie bisher die erste - an der
    Stelle der ersten. Bis 2026-11-12 blieb immer die erste, und eine spaeter
    stehende verschwand, auch wenn Belege auf sie zeigten. Zeigen Verweise auf
    zwei Varianten einer Gruppe, laesst sie sich nicht zusammenlegen: sie
    steht in ``nicht_zusammenlegbar`` (je Gruppe die Varianten mit Verweisen),
    der Aufrufer lehnt ab.
    """
    processed = []
    duplicates_info = []
    nicht_zusammenlegbar = []

    for property_hash, gruppe in _doppelte_gruppen(variants):
        referenziert = [v for v in gruppe if v.get("id") and v["id"] in mit_verweisen]
        if len(referenziert) > 1:
            nicht_zusammenlegbar.append(referenziert)
        behalten = referenziert[0] if referenziert else gruppe[0]
        for variant in gruppe:
            if variant is behalten:
                continue
            duplicates_info.append({
                "duplicate_name": variant.get("name"),
                "kept_name": behalten.get("name"),
                "property_hash": property_hash
            })
        behalten["property_hash"] = property_hash
        if not behalten.get("id"):
            behalten["id"] = str(uuid.uuid4())
        processed.append(behalten)

    return processed, duplicates_info, nicht_zusammenlegbar


def _nicht_loeschbar(variante: dict, zaehler: dict) -> str:
    return (f"Artikel {artikel_bezeichnung(variante)} lässt sich nicht löschen – "
            f"er kommt vor in: {verweise_text(zaehler)}.")


async def _varianten_absichern(db, article_id: str, gespeichert: list, neu: list) -> tuple:
    """``PUT /articles/{id}``: es verschwindet keine Variante, auf die etwas
    zeigt (seit 2026-11-12, CLAUDE.md 5.1a).

    Geprueft werden die gespeicherten Varianten, die im Rumpf fehlen (ueber
    ihre ``id``), und die gespeicherten unter doppelten (gleicher
    Fingerprint). 409 ohne zu schreiben; sonst
    ``(varianten, duplicate_info, entfernte_ids)`` - ``entfernte_ids`` sind
    die gespeicherten Varianten, die danach fehlen.
    """
    gespeichert = [v for v in gespeichert if isinstance(v, dict)]
    gespeicherte_ids = {v["id"] for v in gespeichert if v.get("id")}
    neu = [v for v in neu if isinstance(v, dict)]
    neu_ids = {v["id"] for v in neu if v.get("id")}
    fehlend = [v for v in gespeichert if v.get("id") and v["id"] not in neu_ids]

    in_doppelten = {
        v["id"] for _, gruppe in _doppelte_gruppen(neu) if len(gruppe) > 1
        for v in gruppe if v.get("id") in gespeicherte_ids
    }
    zu_pruefen = {v["id"] for v in fehlend} | in_doppelten
    verweise = (await verweise_auf_varianten(db, article_id, zu_pruefen, gespeichert)
                if zu_pruefen else {})

    meldungen = [_nicht_loeschbar(v, verweise[v["id"]]) for v in fehlend if v["id"] in verweise]
    if meldungen:
        raise HTTPException(status_code=409, detail=" ".join(meldungen))

    varianten, duplicate_info, nicht_zusammenlegbar = process_variants_for_duplicates(
        neu, mit_verweisen=set(verweise))
    if nicht_zusammenlegbar:
        nach_id = {v["id"]: v for v in gespeichert if v.get("id")}
        meldungen = []
        for gruppe in nicht_zusammenlegbar:
            teile = [f"{artikel_bezeichnung(nach_id.get(v['id'], v))} "
                     f"({verweise_text(verweise[v['id']])})" for v in gruppe]
            meldungen.append(
                "Die Artikel " + " und ".join(teile) + " haben dieselbe Spezifikation, lassen sich "
                "aber nicht zusammenlegen – auf beide verweisen Belege oder Bestände.")
        raise HTTPException(status_code=409, detail=" ".join(meldungen))

    bleibt = {v.get("id") for v in varianten}
    entfernt = sorted(i for i in gespeicherte_ids if i not in bleibt)
    return varianten, duplicate_info, entfernt


# ============================================================================
# ARTICLE CRUD ROUTES
# ============================================================================

@router.post("/articles", response_model=dict)
async def create_article(article_data: ArticleCreate, current_user: User = Depends(get_current_user)):
    """Create a new article"""
    db = get_db()
    
    article_dict = article_data.dict()
    # Mitgebrachte Artikelnummern: gueltig und frei (helpers/artikelnummer).
    await nummern_absichern(db, article_dict.get("variants") or [])

    # Process variants for duplicates
    duplicate_info = []
    if article_dict.get('variants'):
        # Neue Varianten - auf sie zeigt noch nichts.
        processed_variants, duplicate_info, _ = process_variants_for_duplicates(article_dict['variants'])
        article_dict['variants'] = processed_variants
    
    article = Article(**article_dict)
    await db.articles.insert_one(article.dict())

    return {
        "article": article.dict(),
        "duplicate_variants_removed": duplicate_info,
        "message": "Produkt erstellt" + (f" ({len(duplicate_info)} Duplikat-Artikel wurden automatisch zusammengeführt)" if duplicate_info else "")
    }


@router.get("/articles", response_model=List[Article])
async def get_articles(antwort: Response, q: str = "", skip: int = 0,
                       limit: int = STANDARD_LISTE,
                       current_user: User = Depends(get_current_user)):
    """Produktliste.

    Wie bei den Kunden: das feste `limit(500)` kappte still (AUDIT.md #20).
    Hier war es sogar **ohne Sortierung** - welche Produkte fehlten, hing an
    der Speicherreihenfolge.
    """
    db = get_db()
    limit = max(1, min(limit, MAX_LISTE))

    filter_ = {}
    if q.strip():
        muster = suchmuster(q)
        filter_ = {"$or": [{"name": muster}, {"article_number": muster}]}

    gesamt = await db.articles.count_documents(filter_)
    antwort.headers["X-Total-Count"] = str(gesamt)
    if gesamt > skip + limit:
        antwort.headers["X-Truncated"] = "true"

    articles = await (db.articles.find(filter_, {"_id": 0})
                      .sort("name", 1).skip(max(0, skip)).limit(limit).to_list(limit))
    return [Article(**article) for article in articles]


# ============================================================================
# PRODUKTAUSWAHL UND ARTIKELSUCHE (seit 2026-11-24, CLAUDE.md §5.10)
# ============================================================================
# Die drei Pfade stehen **vor** `/articles/{article_id}`, sonst laesen sie
# sich als Produkt-ID ("lookup", "variant-search") - `test_produktauswahl`
# prueft die Reihenfolge.

@router.get("/articles/lookup")
async def lookup_articles(q: str = "", limit: int = MAX_LISTE, skip: int = 0,
                          beschreibung: bool = False, aktiv: Optional[bool] = None,
                          current_user: User = Depends(get_current_user)):
    """Die Produktauswahl: **alle** Produkte, je Produkt ohne Artikel.

    Vorher luden 14 Stellen im Frontend `GET /articles` - jedes Produkt samt
    allen Artikeln (`variants`). Bei 1.000 Produkten mit zusammen 100.000
    Artikeln ist das ein Vielfaches dessen, was eine Auswahl braucht. Hier
    geht je Produkt nur die Zeile aus `helpers/produkte.auswahl_zeile`
    hinaus: `id`, `name`, `is_active`, `variant_count` und die Kennzeichen
    der Positionsformulare (`AUSWAHL_KENNZEICHEN`). Die Artikel eines
    gewaehlten Produkts laedt eine Seite ueber `GET /articles/{id}`, eine
    Nummernsuche ueber `GET /articles/variant-search`.

    * **Inaktive bleiben drin** (`is_active: false`); das Frontend blendet sie
      ueber `waehlbareProdukte` aus, ein schon gewaehltes bleibt sichtbar.
    * `variant_count` rechnet MongoDB (`$size`), die Artikel werden nicht
      uebertragen.
    * Sortiert nach Name, deutsch und ohne Gross-/Kleinschreibung
      (`helpers/suche.sortierschluessel`), wie die Kundenauswahl.
    * `q` sucht im Namen; `limit` hat `MAX_LISTE` als Vorgabe und Deckel,
      `X-Total-Count` steht immer, `X-Truncated` bei einer Kappung.
    * Ohne Pydantic-Modell je Zeile, direkt als JSON.

    Fuer die Produktliste (Stammdaten → Produkte, seit 2026-11-25), die
    seitenweise blaettert wie die Kundenliste:

    * `skip` (kleiner 0 gilt als 0): `X-Total-Count` bleibt die Zahl aller
      Treffer, `X-Truncated` steht, wenn hinter `skip + limit` noch etwas
      liegt. Die Reihenfolge ist stabil (bei gleichem Namen die ID), Seiten
      ueberlappen also nicht.
    * `beschreibung=true` legt je Zeile `description` dazu.
    * `aktiv=true` nur aktive (Altbestand ohne Feld zaehlt als aktiv),
      `aktiv=false` nur stillgelegte, ohne alle.
    """
    db = get_db()
    filter_ = produkthilfe.auswahl_filter(q, aktiv)
    limit = max(1, min(limit, MAX_LISTE))
    skip = max(0, skip)
    projektion = dict(produkthilfe.AUSWAHL_PROJEKTION)
    if beschreibung:
        projektion["description"] = 1
    zeilen = [produkthilfe.auswahl_zeile(p, mit_beschreibung=beschreibung) async for p in
              db.articles.find(filter_, projektion)]
    kopf = {"X-Total-Count": str(len(zeilen))}
    if len(zeilen) > skip + limit:
        kopf["X-Truncated"] = "true"
    return JSONResponse(produkthilfe.auswahl_sortiert(zeilen)[skip:skip + limit], headers=kopf)


@router.get("/articles/variant-search")
async def search_variants(q: str = "", limit: int = produkthilfe.SUCHE_STANDARD,
                          current_user: User = Depends(get_current_user)):
    """Artikelsuche ueber alle Produkte - die Nummernsuche, die
    `shared/articleSearch.matchArticles` bisher im Browser ueber alle
    geladenen Artikel machte.

    Treffer ist ein Artikel, dessen Artikelnummer (`article_number_7`) oder
    Name den Begriff enthaelt: Teilstring, ohne Gross-/Kleinschreibung,
    Sonderzeichen als Text (`suchmuster`). Die Treffer ueber den
    **Produktnamen** bildet das Frontend selbst aus `GET /articles/lookup`.

    Antwort: ``[{"article": {id, name, is_active}, "variants": [{id,
    article_number_7, name, material, material_thickness, width, length}]}]``
    - je Produkt nur die treffenden Artikel, nach Produktname und
    Artikelnummer. `limit` (Vorgabe 20, Deckel 100) zaehlt **Artikel**;
    `X-Total-Count` ist die Zahl aller treffenden Artikel, `X-Truncated`
    steht, wenn es mehr gibt als geliefert. Ein leerer Begriff liefert eine
    leere Liste.
    """
    if not q.strip():
        return JSONResponse([], headers={"X-Total-Count": "0"})
    muster = suchmuster(q)
    limit = max(1, min(limit, produkthilfe.SUCHE_MAX))
    db = get_db()
    ergebnis = await db.articles.aggregate(produkthilfe.suche_pipeline(muster, limit)).to_list(1)
    facette = ergebnis[0] if ergebnis else {}
    gesamt = (facette.get("gesamt") or [{}])[0].get("n", 0)
    zeilen = facette.get("zeilen") or []
    kopf = {"X-Total-Count": str(gesamt)}
    if gesamt > len(zeilen):
        kopf["X-Truncated"] = "true"
    return JSONResponse(produkthilfe.suche_ergebnis(zeilen), headers=kopf)


@router.get("/articles/variants/{variant_id}")
async def get_variant(variant_id: str, current_user: User = Depends(get_current_user)):
    """Ein Artikel ueber seine ID, ohne die uebrigen Artikel seines Produkts.

    Fuer Stellen, die eine Variante bisher in der global geladenen
    Produktliste suchten (Bestellimport, Lagerware, Nachbestellen). Antwort
    ``{"article": <Zeile wie in /articles/lookup>, "variant": <der volle
    Artikel>}``, 404 wenn es ihn nicht gibt. MongoDB sucht ueber den Index
    `variants.id` und gibt nur diesen Artikel heraus (`$filter`).
    """
    db = get_db()
    treffer = await db.articles.aggregate(produkthilfe.variante_pipeline(variant_id)).to_list(1)
    if not treffer or not isinstance(treffer[0].get("variant"), dict):
        raise HTTPException(status_code=404, detail="Artikel nicht gefunden")
    variante = treffer[0]["variant"]
    # Wie `GET /articles`: durch das Modell, also mit allen Feldern. Ein
    # Altbestand, den das Modell nicht liest, geht so hinaus, wie er steht.
    try:
        variante = ArticleVariant(**variante).model_dump(mode="json")
    except ValidationError:
        variante = jsonable_encoder(variante)
    return JSONResponse({"article": produkthilfe.auswahl_zeile(treffer[0]), "variant": variante})


@router.get("/articles/{article_id}", response_model=Article)
async def get_article(article_id: str, current_user: User = Depends(get_current_user)):
    """Get a specific article"""
    db = get_db()
    article = await db.articles.find_one({"id": article_id})
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")
    return Article(**article)


@router.get("/articles/{article_id}/history")
async def get_article_history(article_id: str, variant_id: str = "", jahr: str = "",
                              current_user: User = Depends(get_current_user)):
    """Belegverlauf und Kennzahlen eines Produkts (Reiter „Historie“).

    Je Belegart nur mit ihrem Leserecht (`BELEGARTEN[..]["recht"]`): Angebot
    und AB mit Verkauf, Bestellung (Einkaufspreis) mit Einkauf, Rechnung und
    Umsatz mit Buchhaltung. Der Modul-Waechter `master_data` allein haette
    jedem, der Produkte sehen darf, Einkaufspreise und Umsatz gezeigt.
    `variant_id` filtert auf einen Artikel, `jahr` auf ein Jahr.
    """
    db = get_db()
    if jahr and not (len(jahr) == 4 and jahr.isdigit()):
        raise HTTPException(status_code=422, detail="Jahr bitte vierstellig angeben.")
    produkt = await db.articles.find_one({"id": article_id}, {"_id": 0, "id": 1, "variants": 1})
    if not produkt:
        raise HTTPException(status_code=404, detail="Article not found")
    artikel = [{"id": v.get("id"), "nummer": v.get("article_number_7") or v.get("name")}
               for v in produkt.get("variants") or []]
    variante = None
    if variant_id:
        variante = next((a for a in artikel if a["id"] == variant_id), None)
        if not variante:
            raise HTTPException(status_code=404, detail="Artikel nicht gefunden")

    sichtbar = {typ: user_has_permission(current_user, art["recht"])
                for typ, art in BELEGARTEN.items()}
    faktoren = await load_cliche_multipliers(db)
    zeilen = []
    for typ, art in BELEGARTEN.items():
        if not sichtbar[typ]:
            continue
        belege = await alle_dokumente(db, art["sammlung"], {"items.article_id": article_id},
                                      projektion=FELDER, zweck="Die Produkthistorie")
        zeilen += eintraege(typ, belege, article_id, variante, faktoren)

    jahre = sorted({z["datum"][:4] for z in zeilen if z["datum"]}, reverse=True)
    if jahr:
        zeilen = [z for z in zeilen if (z["datum"] or "").startswith(jahr)]
    return {
        "article_id": article_id,
        "artikel": artikel,
        "sichtbar": sichtbar,
        "jahre": jahre,
        "kennzahlen": kennzahlen(zeilen, sichtbar),
        "eintraege": sortiert(zeilen),
    }


#: Antwort von ``PUT /articles/{id}`` mit ``variants``, wenn sich das Produkt
#: seit dem Lesen geaendert hat (seit 2026-11-25).
ARTIKEL_INZWISCHEN_GEAENDERT = ("Das Produkt wurde inzwischen geändert, die mitgeschickten "
                                "Artikel sind nicht mehr aktuell. Bitte die Seite neu laden.")


class ArticleUpdate(ArticleCreate):
    """Rumpf von ``PUT /articles/{id}``: wie ``ArticleCreate``, dazu
    ``updated_at`` - der Stand des Produkts, gegen den der Aufrufer die
    mitgeschickten ``variants`` gelesen hat (``GET /articles/{id}`` liefert
    ihn, die Detailseite schickte ihn bis 2026-11-25 mit). Geschrieben wird
    er nie; der Server setzt ``updated_at`` selbst."""
    updated_at: Optional[datetime] = None


def _zeitpunkt(wert):
    """Ein ``updated_at`` als naive UTC-Zeit auf Millisekunden (so speichert
    MongoDB), ``None`` wenn nicht lesbar."""
    if isinstance(wert, str):
        try:
            wert = datetime.fromisoformat(wert.replace("Z", "+00:00"))
        except ValueError:
            return None
    if not isinstance(wert, datetime):
        return None
    if wert.tzinfo is not None:
        wert = wert.astimezone(timezone.utc).replace(tzinfo=None)
    return wert.replace(microsecond=wert.microsecond // 1000 * 1000)


@router.put("/articles/{article_id}", response_model=dict)
async def update_article(article_id: str, article_data: ArticleUpdate, current_user: User = Depends(get_current_user)):
    """Stammdaten eines Produkts setzen; die Artikel nur, wenn sie mitkommen.

    Seit 2026-11-25 (CLAUDE.md 5.1a, 5.10):

    * **Ohne** den Schluessel ``variants`` im Rumpf bleiben die Artikel
      unberuehrt - so speichert die Detailseite. Ein gleichzeitig
      angehaengter Artikel (``artikel_anhaengen``) bleibt erhalten. Alle
      anderen Felder des Modells gelten weiter als ganz gesetzt: was fehlt,
      faellt auf seine Vorgabe zurueck (CLAUDE.md 5.15, Warennummer).
    * **Mit** ``variants`` (auch ``[]`` = alle entfernen) wie bisher -
      Nummern, Verweise, Dubletten -, aber nur auf den gelesenen Stand, sonst
      409 (:data:`ARTIKEL_INZWISCHEN_GEAENDERT`) ohne zu schreiben:

      1. Kommt ``updated_at`` mit, muss es dem gespeicherten entsprechen.
         Das deckt die Zeit zwischen dem Lesen beim Aufrufer und dieser
         Anfrage ab: ``add-variant``, das Aendern einer Artikelnummer, das
         Loeschen eines Artikels und jedes ``PUT`` setzen ``updated_at``.
         Ein von ``auto_link_articles`` angehaengter Artikel setzt es
         **nicht** - der ist verknuepft, sobald sein Beleg steht, und dann
         sperrt die Verweispruefung (409 „lässt sich nicht löschen“).
      2. Das Update traegt im Filter das ganze gelesene Array. Das deckt die
         Zeit zwischen Lesen und Schreiben in dieser Anfrage ab, fuer jeden
         Schreiber.
    """
    db = get_db()

    existing_article = await db.articles.find_one({"id": article_id})
    if not existing_article:
        raise HTTPException(status_code=404, detail="Article not found")

    mit_artikeln = "variants" in article_data.model_fields_set
    stand = article_data.updated_at
    update_data = article_data.dict(exclude={"updated_at"})
    update_data["updated_at"] = datetime.now(timezone.utc)
    duplicate_info, entfernt = [], []
    filter_ = {"id": article_id}
    if not mit_artikeln:
        update_data.pop("variants", None)
    else:
        # 1. Der Stand des Aufrufers. Ohne gespeichertes oder lesbares
        # `updated_at` wird nicht verglichen: das Lesemodell setzt dann beim
        # Abruf jedes Mal "jetzt" ein, der Vergleich schluege immer fehl.
        gespeichert_am = _zeitpunkt(existing_article.get("updated_at"))
        if stand is not None and gespeichert_am is not None \
                and _zeitpunkt(stand) != gespeichert_am:
            raise HTTPException(status_code=409, detail=ARTIKEL_INZWISCHEN_GEAENDERT)
        gelesen = existing_article.get("variants")
        # Die Nummer eines bestehenden Artikels aendert nur der eigene Endpunkt
        # (Doppelpruefung, offene Belege); neue Artikel werden geprueft.
        await nummern_absichern(db, update_data.get("variants") or [], gelesen or [])

        # Fehlende und doppelte Varianten: nur ohne Verweise (409 sonst, nichts
        # wird geschrieben). Auch ein leeres `variants` laeuft hier durch - es
        # entfernt alle.
        update_data["variants"], duplicate_info, entfernt = await _varianten_absichern(
            db, article_id, gelesen or [], update_data.get("variants") or [])

        # 2. Nur auf den gelesenen Stand: das ganze Array muss noch gleich sein
        # (Gleichheit eines Arrays vergleicht in MongoDB jedes Element samt
        # Feldern und Reihenfolge). Ein inzwischen angehaengter, entfernter
        # oder umnummerierter Artikel bricht die Bedingung, ebenso ein neu
        # berechneter Fingerprint. Ein fehlendes oder `null`-Feld trifft
        # `None`. Die Pruefungen oben laufen gegen genau diesen Stand.
        filter_["variants"] = gelesen

    ergebnis = await db.articles.update_one(filter_, {"$set": update_data})
    if not ergebnis.matched_count:
        if not await db.articles.find_one({"id": article_id}, {"_id": 1}):
            raise HTTPException(status_code=404, detail="Article not found")
        raise HTTPException(status_code=409, detail=ARTIKEL_INZWISCHEN_GEAENDERT)
    if entfernt:
        await gemerkte_nummern_entfernen(db, article_id, entfernt)

    # Umbenennung: Formel-/Zuschlag-Zuordnung in den Geschäftsregeln mitziehen,
    # sie hängt am Produktnamen und würde sonst still verloren gehen.
    if update_data.get("name") and update_data["name"] != existing_article.get("name"):
        await _sync_assignments_on_rename(existing_article.get("name"), update_data["name"])
    
    article = await db.articles.find_one({"id": article_id}, {"_id": 0})
    return {
        "article": article,
        "duplicate_variants_removed": duplicate_info,
        "message": "Produkt aktualisiert" + (f" ({len(duplicate_info)} Duplikat-Artikel wurden automatisch zusammengeführt)" if duplicate_info else "")
    }


def _produkt_nicht_loeschbar(name, zaehler: dict) -> str:
    return (f"Produkt {name or 'ohne Namen'} lässt sich nicht löschen – es kommt vor in: "
            f"{verweise_text(zaehler)}; stattdessen stilllegen.")


@router.delete("/articles/{article_id}")
async def delete_article(article_id: str, current_user: User = Depends(get_current_user)):
    """Produkt loeschen - nur Admin, und nur solange nichts darauf zeigt.

    Seit 2026-11-12 (CLAUDE.md 5.1a): zeigt ein Beleg, eine Lagerposition,
    ein Lagerware-Stammsatz, ein Muster oder eine Schmueckung auf das Produkt
    (`helpers/artikel_verweise`), 409 - stattdessen stilllegen
    (``is_active``). Bedingt loeschen geht hier nicht, die Verweise liegen in
    anderen Sammlungen; geprueft wird direkt davor.
    """
    db = get_db()

    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")

    article = await db.articles.find_one({"id": article_id}, {"_id": 0, "name": 1})
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")
    verweise = (await verweise_auf_produkte(db, [article_id])).get(article_id)
    if verweise:
        raise HTTPException(status_code=409,
                            detail=_produkt_nicht_loeschbar(article.get("name"), verweise))
    result = await db.articles.delete_one({"id": article_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Article not found")
    await gemerkte_nummern_entfernen(db, article_id)
    if article.get("name"):
        await _drop_assignments([article["name"]])
    return {"message": "Article deleted successfully"}


#: Wie viele nicht geloeschte Produkte die Meldung des Mehrfach-Loeschens
#: beim Namen nennt.
NICHT_GELOESCHT_IN_DER_MELDUNG = 3


@router.post("/articles/bulk-delete")
async def bulk_delete_articles(article_ids: List[str], current_user: User = Depends(get_current_user)):
    """Mehrere Produkte loeschen (nur Admin): die freien gehen, die anderen
    bleiben stehen.

    Seit 2026-11-12: ein Produkt, auf das etwas zeigt (wie bei
    ``DELETE /articles/{id}``), steht mit Grund in ``nicht_geloescht``
    (``[{id, name, grund}]``); ``deleted_count`` zaehlt wie bisher die
    geloeschten. Die IDs prueft das Modell (``List[str]``) - ein Operator
    kommt so nicht in die Abfrage (CLAUDE.md 7).
    """
    db = get_db()

    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")

    ids = list(dict.fromkeys(i for i in article_ids if i))
    produkte = await db.articles.find({"id": {"$in": ids}}, {"_id": 0, "id": 1, "name": 1}).to_list(len(ids) or 1)
    verweise = await verweise_auf_produkte(db, [p["id"] for p in produkte])
    nicht_geloescht = [
        {"id": p["id"], "name": p.get("name"),
         "grund": f"kommt vor in: {verweise_text(verweise[p['id']])}"}
        for p in produkte if p["id"] in verweise
    ]
    frei = [p for p in produkte if p["id"] not in verweise]

    deleted_count = 0
    if frei:
        result = await db.articles.delete_many({"id": {"$in": [p["id"] for p in frei]}})
        deleted_count = result.deleted_count
        for p in frei:
            await gemerkte_nummern_entfernen(db, p["id"])
        await _drop_assignments([p.get("name") for p in frei if p.get("name")])

    meldung = f"{deleted_count} Produkt{'e' if deleted_count != 1 else ''} gelöscht"
    if nicht_geloescht:
        namen = [n.get("name") or n["id"] for n in nicht_geloescht]
        genannt = ", ".join(namen[:NICHT_GELOESCHT_IN_DER_MELDUNG])
        rest = len(namen) - NICHT_GELOESCHT_IN_DER_MELDUNG
        if rest > 0:
            genannt += f" und {rest} weitere"
        meldung += (f", {len(nicht_geloescht)} nicht gelöscht (Belege oder Bestände "
                    f"verweisen darauf): {genannt}")
    return {"message": meldung, "deleted_count": deleted_count,
            "nicht_geloescht": nicht_geloescht}


# ============================================================================
# GEWICHTSFORMEL & LÄNGENZUSCHLÄGE JE PRODUKT
# ============================================================================

@router.get("/articles/{article_id}/weight-assignment")
async def get_article_weight_assignment(article_id: str, current_user: User = Depends(get_current_user)):
    """Gewichtsformel + Längenzuschläge eines Produkts inkl. Auswahlmöglichkeiten."""
    db = get_db()
    article = await db.articles.find_one({"id": article_id}, {"_id": 0, "name": 1})
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")

    rules, _ = await _load_business_rules()
    wc = rules.get("weight_calculation") or {}
    assignment = read_weight_assignment(rules, article.get("name") or "")

    return {
        "article_name": article.get("name"),
        **assignment,
        "formulas": [
            {"id": f.get("id"), "name": f.get("name"), "formula": f.get("formula"), "unit": f.get("unit")}
            for f in (wc.get("formulas") or []) if f.get("id")
        ],
        "length_adjustments": [
            {"id": a.get("id"), "name": a.get("name"), "add_mm": a.get("add_mm"), "materials": a.get("materials") or []}
            for a in (wc.get("length_adjustments") or []) if a.get("id")
        ],
    }


@router.put("/articles/{article_id}/weight-assignment")
async def update_article_weight_assignment(
    article_id: str,
    data: dict = Body(...),
    current_user: User = Depends(get_current_user)
):
    """Produkt genau einer Gewichtsformel und n Längenzuschlägen zuordnen.

    Body: ``{"formula_id": str | None, "length_adjustment_ids": [str]}``

    Geschrieben wird in ``business_rules.weight_calculation`` – dieselbe Stelle,
    die Einstellungen → Geschäftsregeln pflegt. Es gibt bewusst keine Kopie am
    Artikel, sonst gäbe es zwei Wahrheiten für dieselbe Zuordnung.
    """
    db = get_db()
    article = await db.articles.find_one({"id": article_id}, {"_id": 0, "name": 1})
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")
    if not article.get("name"):
        raise HTTPException(status_code=400, detail="Produkt hat keinen Namen – Zuordnung nicht möglich")

    rules, mongo_id = await _load_business_rules()
    wc = rules.get("weight_calculation") or {}
    formulas = wc.get("formulas") or []
    adjustments = wc.get("length_adjustments") or []
    if not formulas:
        raise HTTPException(
            status_code=400,
            detail="In den Geschäftsregeln ist noch keine Gewichtsberechnung gespeichert. "
                   "Bitte einmal unter Einstellungen → Geschäftsregeln → Gewichtsberechnung speichern.",
        )

    formula_id = data.get("formula_id") or None
    adjustment_ids = data.get("length_adjustment_ids") or []
    if not isinstance(adjustment_ids, list):
        raise HTTPException(status_code=400, detail="length_adjustment_ids muss eine Liste sein")

    known_formulas = {f.get("id") for f in formulas}
    if formula_id and formula_id not in known_formulas:
        raise HTTPException(status_code=400, detail=f"Unbekannte Formel: {formula_id}")
    known_adjustments = {a.get("id") for a in adjustments}
    unknown = [a for a in adjustment_ids if a not in known_adjustments]
    if unknown:
        raise HTTPException(status_code=400, detail=f"Unbekannter Längenzuschlag: {', '.join(map(str, unknown))}")

    set_weight_assignment(rules, article["name"], formula_id, adjustment_ids)
    await _save_business_rules(rules, mongo_id)

    return {
        "message": "Zuordnung gespeichert",
        **read_weight_assignment(rules, article["name"]),
    }


# ============================================================================
# VARIANT ROUTES
# ============================================================================

@router.post("/articles/{article_id}/add-variant")
async def add_variant_to_article(article_id: str, variant_data: dict, current_user: User = Depends(get_current_user)):
    """
    Add a new variant to an existing article.
    Checks for duplicates and uses existing variant if found.
    """
    db = get_db()

    article = await db.articles.find_one({"id": article_id}, {"_id": 0, "id": 1, "variants": 1})
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")

    # Nur bekannte Variantenfelder (AUDIT.md #4). Vorher landete jedes
    # mitgeschickte Feld im Artikel-Dokument.
    variant_data = filter_update(variant_data, ArticleVariant, ())

    gelesen = article.get("variants")
    existing_variants = gelesen if isinstance(gelesen, list) else []
    await nummern_absichern(db, [variant_data], existing_variants)
    mitgebracht = variant_data.get('article_number_7')

    def _dublette(duplicate: dict) -> dict:
        return {
            "variant": duplicate,
            "is_duplicate": True,
            "message": f"Ein Artikel mit diesen Eigenschaften existiert bereits: '{duplicate.get('article_number_7', duplicate.get('name'))}'. Der existierende Artikel wird verwendet."
        }

    # Check for duplicate
    duplicate = find_duplicate_variant(existing_variants, variant_data)

    if duplicate:
        return _dublette(duplicate)

    # No duplicate - create new variant
    variant_data['property_hash'] = generate_variant_property_hash(variant_data)

    if not variant_data.get('id'):
        variant_data['id'] = str(uuid.uuid4())

    # Auto-generate 7-digit article number if not present
    if not variant_data.get('article_number_7'):
        variant_data['article_number_7'] = await generate_variant_article_number()

    # Use the 7-digit number as name if no name given
    if not variant_data.get('name'):
        variant_data['name'] = variant_data['article_number_7']

    # Angehaengt, nicht das ganze Array ueberschrieben (seit 2026-11-24,
    # `artikel_anhaengen`): ein gleichzeitiges Speichern verliert keinen
    # Artikel mehr, dieselbe Spezifikation entsteht nur einmal.
    angelegt_oder_vorhanden, angelegt, _ = await artikel_anhaengen(
        db, article_id, variant_data, gelesen,
        setzen={"updated_at": datetime.now(timezone.utc)})
    if angelegt_oder_vorhanden is None:
        # Zwischen Lesen und Schreiben geloescht - ein verlorener Wettlauf
        # (409, die Nummer war schon gezogen, CLAUDE.md 5.3).
        raise HTTPException(status_code=409, detail="Das Produkt wurde gerade gelöscht.")
    if not angelegt:
        return _dublette(angelegt_oder_vorhanden)

    # Eine mitgebrachte Nummer: vor dem Schreiben geprueft
    # (`nummern_absichern`), hier noch einmal danach - wie beim Umbenennen.
    # Zwei gleichzeitige Aufrufe mit derselben Nummer sahen sie beide frei;
    # wer danach nicht allein ist, nimmt seinen Artikel zurueck.
    if mitgebracht and await vergeben_an(db, mitgebracht, ausser_variante=variant_data['id']):
        await db.articles.update_one({"id": article_id},
                                     {"$pull": {"variants": {"id": variant_data['id']}}})
        await assert_frei(db, mitgebracht, ausser_variante=variant_data['id'])
        raise HTTPException(status_code=409,
                            detail=f"Die Artikelnummer {mitgebracht} wurde gerade gleichzeitig "
                                   "vergeben. Bitte erneut speichern.")

    return {
        "variant": variant_data,
        "is_duplicate": False,
        "message": "Neuer Artikel erfolgreich hinzugefügt."
    }


@router.put("/articles/{article_id}/variants/{variant_id}/number")
async def change_variant_number(article_id: str, variant_id: str, data: dict = Body(...),
                                current_user: User = Depends(get_current_user)):
    """Die Artikelnummer eines Artikels aendern (seit 2026-10-07).

    Frei waehlbar bis 40 Zeichen (seit 2026-10-12, vorher genau 7 Ziffern),
    ueber alle Produkte nur einmal, ohne Ruecksicht auf Gross-/Kleinschreibung
    (409 sonst; Regeln in `helpers/artikelnummer`). Offene Belege
    (`OFFENE_BELEGE`) und die Stammkopien (`STAMM_KOPIEN`) bekommen die neue
    Nummer ueber die `variant_id`; bestellte, bestaetigte, gelieferte und
    berechnete Belege behalten die alte - so wurden sie verschickt.
    """
    db = get_db()
    neu = pruefe_format(data.get("article_number_7"))

    produkt = await db.articles.find_one({"id": article_id}, {"_id": 0})
    if not produkt:
        raise HTTPException(status_code=404, detail="Article not found")
    variante = next((v for v in produkt.get("variants") or [] if v.get("id") == variant_id), None)
    if not variante:
        raise HTTPException(status_code=404, detail="Artikel nicht gefunden")
    alt = variante.get("article_number_7")
    if alt == neu:
        return {"article_number_7": neu, "nachgezogen": {}}
    await assert_frei(db, neu, ausser_variante=variant_id)

    setzen = {"variants.$[v].article_number_7": neu,
              "updated_at": datetime.now(timezone.utc)}
    # Der Name ist bei automatisch angelegten Artikeln die Nummer selbst.
    if not variante.get("name") or variante.get("name") == alt:
        setzen["variants.$[v].name"] = neu
    # Nur auf den gelesenen Stand schreiben: zwei gleichzeitige Aenderungen
    # derselben Nummer gewinnt die erste, die zweite bekommt 409.
    ergebnis = await db.articles.update_one(
        {"id": article_id, "variants": {"$elemMatch": {"id": variant_id, "article_number_7": alt}}},
        {"$set": setzen},
        array_filters=[{"v.id": variant_id}],
    )
    if not ergebnis.matched_count:
        raise HTTPException(status_code=409,
                            detail="Die Artikelnummer wurde gerade geaendert. Bitte neu laden.")
    # Zwei Aenderungen auf dieselbe neue Nummer zur selben Zeit: beide sahen
    # sie frei. Wer danach nicht allein ist, nimmt seine zurueck.
    if await vergeben_an(db, neu, ausser_variante=variant_id):
        zurueck = {"variants.$[v].article_number_7": alt}
        if "variants.$[v].name" in setzen:
            zurueck["variants.$[v].name"] = variante.get("name")
        await db.articles.update_one({"id": article_id}, {"$set": zurueck},
                                     array_filters=[{"v.id": variant_id}])
        await assert_frei(db, neu, ausser_variante=variant_id)

    nachgezogen = {}
    for sammlung, offen in OFFENE_BELEGE.items():
        r = await db[sammlung].update_many(
            {**offen, "items.variant_id": variant_id},
            {"$set": {"items.$[p].variant_number": neu}},
            array_filters=[{"p.variant_id": variant_id}],
        )
        nachgezogen[sammlung] = r.modified_count
    for sammlung in STAMM_KOPIEN:
        r = await db[sammlung].update_many(
            {"variant_id": variant_id}, {"$set": {"variant_number": neu}})
        nachgezogen[sammlung] = r.modified_count
    return {"article_number_7": neu, "vorher": alt, "nachgezogen": nachgezogen}


@router.delete("/articles/{article_id}/variants/{variant_id}")
async def delete_variant(article_id: str, variant_id: str,
                         current_user: User = Depends(get_current_user)):
    """Einen Artikel loeschen - ueber seine ID (seit 2026-11-25, CLAUDE.md 5.1a).

    Nur Admin, wie das Loeschen eines Produkts (``DELETE /articles/{id}``,
    ``bulk-delete``); der Waechter am Router verlangt ausserdem
    ``can_delete_master_data``. Vorher lief es ueber ``PUT /articles/{id}``
    mit dem ganzen Array, also mit dem Bearbeiten-Recht, und ein
    inzwischen angehaengter Artikel ging dabei verloren.

    * 404, wenn Produkt oder Artikel fehlen.
    * 409, wenn etwas auf den Artikel zeigt - dieselbe Pruefung und Meldung
      wie beim Entfernen ueber ``PUT`` (``verweise_auf_varianten`` mit den
      gespeicherten Artikeln, ``_nicht_loeschbar``). Nichts wird geschrieben.
    * Entfernt wird per ``$pull`` ueber die ID, nur solange der Artikel noch
      die gelesene Nummer traegt (gegen sie liefen die Verweise auf die
      Artikelnummer); ein gleichzeitig angehaengter anderer Artikel bleibt.
      Danach gehen die gemerkten Kunden-Artikelnummern dazu.

    Antwort ``{article, message}``: das Produkt mit seinen Artikeln danach.

    **Bekannte Luecke:** Zwischen Verweispruefung und ``$pull`` kann ein
    gleichzeitig gespeicherter Beleg genau diesen Artikel verknuepfen
    (``auto_link_articles`` liest das Produkt, findet den Artikel ueber den
    Fingerprint und schreibt die Position danach). Die Verweise liegen in
    anderen Sammlungen, ohne Transaktion laesst sich das nicht schliessen -
    dasselbe gilt fuer ``DELETE /articles/{id}``.
    """
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")
    db = get_db()

    produkt = await db.articles.find_one({"id": article_id}, {"_id": 0, "variants": 1})
    if not produkt:
        raise HTTPException(status_code=404, detail="Article not found")
    gespeichert = [v for v in (produkt.get("variants") or []) if isinstance(v, dict)]
    variante = next((v for v in gespeichert if v.get("id") == variant_id), None)
    if not variante:
        raise HTTPException(status_code=404, detail="Artikel nicht gefunden")

    verweise = (await verweise_auf_varianten(db, article_id, [variant_id], gespeichert)).get(variant_id)
    if verweise:
        raise HTTPException(status_code=409, detail=_nicht_loeschbar(variante, verweise))

    ergebnis = await db.articles.update_one(
        {"id": article_id, "variants": {"$elemMatch": {
            "id": variant_id, "article_number_7": variante.get("article_number_7")}}},
        {"$pull": {"variants": {"id": variant_id}},
         "$set": {"updated_at": datetime.now(timezone.utc)}},
    )
    if not ergebnis.matched_count:
        jetzt = await db.articles.find_one(
            {"id": article_id}, {"_id": 0, "variants": {"$elemMatch": {"id": variant_id}}})
        if not jetzt or not jetzt.get("variants"):
            raise HTTPException(status_code=404, detail="Artikel nicht gefunden")
        # Die Nummer wurde gerade geaendert - die Verweise liefen gegen die alte.
        raise HTTPException(status_code=409, detail="Die Artikelnummer wurde gerade geändert. "
                                                    "Bitte neu laden und erneut löschen.")
    await gemerkte_nummern_entfernen(db, article_id, [variant_id])

    article = await db.articles.find_one({"id": article_id}, {"_id": 0})
    return {"article": article,
            "message": f"Artikel {artikel_bezeichnung(variante)} gelöscht"}


@router.post("/articles/{article_id}/check-variant-duplicate")
async def check_variant_duplicate(article_id: str, variant_data: dict, current_user: User = Depends(get_current_user)):
    """
    Check if a variant with the same properties already exists.
    Useful for frontend preview before saving.
    """
    db = get_db()
    
    article = await db.articles.find_one({"id": article_id})
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")
    
    existing_variants = article.get("variants", [])
    duplicate = find_duplicate_variant(existing_variants, variant_data)
    
    if duplicate:
        return {
            "is_duplicate": True,
            "existing_variant": duplicate,
            "message": f"Ein Artikel mit diesen Eigenschaften existiert bereits: '{duplicate.get('article_number_7', duplicate.get('name'))}'"
        }
    
    return {
        "is_duplicate": False,
        "existing_variant": None,
        "message": "Keine Duplikate gefunden. Artikel kann erstellt werden."
    }


@router.post("/articles/migrate-article-numbers")
async def migrate_variant_article_numbers(current_user: User = Depends(get_current_user)):
    """Assign 7-digit article numbers to all existing variants that don't have one."""
    db = get_db()
    articles = await db.articles.find({}, {"_id": 0}).to_list(5000)
    
    migrated = 0
    for article in articles:
        variants = article.get("variants", [])
        changed = False
        for variant in variants:
            if not variant.get("article_number_7"):
                variant["article_number_7"] = await generate_variant_article_number()
                if not variant.get("name") or variant["name"] == "":
                    variant["name"] = variant["article_number_7"]
                changed = True
                migrated += 1
        if changed:
            await db.articles.update_one(
                {"id": article["id"]},
                {"$set": {"variants": variants}}
            )
    
    return {"success": True, "migrated": migrated}
