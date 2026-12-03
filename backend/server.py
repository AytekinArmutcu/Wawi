"""
Business Central ERP - Main Server v2.1
Refactored structure with separate models and routes
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
from dotenv import load_dotenv
from pathlib import Path
import os
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Load environment - explicitly don't override deployment env vars
ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env', override=False)

# MongoDB connection setup
def setup_mongodb():
    """Setup MongoDB connection with proper database selection"""
    original_url = os.environ.get('MONGO_URL', '')
    if not original_url:
        logger.error("MONGO_URL not set!")
        raise ValueError("MONGO_URL environment variable is required")
    
    db_name = os.environ.get('DB_NAME', 'business_central').strip()
    modified_url = original_url
    
    try:
        if 'mongodb+srv://' in original_url or 'mongodb://' in original_url:
            if 'mongodb+srv://' in original_url:
                prefix = 'mongodb+srv://'
                rest = original_url[len('mongodb+srv://'):]
            else:
                prefix = 'mongodb://'
                rest = original_url[len('mongodb://'):]
            
            if '@' in rest:
                at_pos = rest.find('@')
                after_at = rest[at_pos + 1:]
                
                if '/' in after_at:
                    slash_pos = after_at.find('/')
                    host_part = after_at[:slash_pos]
                    path_and_query = after_at[slash_pos + 1:]
                    
                    if '?' in path_and_query:
                        old_db, query = path_and_query.split('?', 1)
                        modified_url = f"{prefix}{rest[:at_pos + 1]}{host_part}/{db_name}?{query}"
                    else:
                        modified_url = f"{prefix}{rest[:at_pos + 1]}{host_part}/{db_name}"
                    
                    logger.info(f"Replaced database in URL: '{path_and_query.split('?')[0] if '?' in path_and_query else path_and_query}' -> '{db_name}'")
                else:
                    if '?' in after_at:
                        host, query = after_at.split('?', 1)
                        modified_url = f"{prefix}{rest[:at_pos + 1]}{host}/{db_name}?{query}"
                    else:
                        modified_url = f"{prefix}{rest[:at_pos + 1]}{after_at}/{db_name}"
                    logger.info(f"Added database to URL: '{db_name}'")
    except Exception as e:
        logger.warning(f"Could not modify MONGO_URL, using as-is: {e}")
    
    logger.info(f"Target database: {db_name}")
    
    client = AsyncIOMotorClient(modified_url)
    db = client[db_name]
    
    return client, db, db_name

client, db, db_name = setup_mongodb()
logger.info(f"MongoDB connection established for database: {db_name}")

# Create FastAPI app
#
# Die API-Doku (`/docs`, `/redoc`, `/openapi.json`) ist nur mit `API_DOCS=1`
# erreichbar (AUDIT.md #105). Bisher war sie immer an und auf dem Server nur
# verborgen, weil Caddy ausschliesslich `/api/*` weiterleitet - eine einzige
# Compose-Zeile trennte das vollstaendige Schema aller Endpunkte von der
# Oeffentlichkeit. Der Dev-Stack setzt die Variable (`docker-compose.yml`).
_API_DOKU = os.environ.get("API_DOCS", "").strip().lower() in ("1", "true", "ja", "yes")


@asynccontextmanager
async def lifespan(_app):
    """Start und Ende der Anwendung.

    Bis 2026-09-25 hingen beide an `@app.on_event`, das seit FastAPI 0.93
    veraltet ist und bei jedem Start eine Warnung schrieb. Ein kuenftiges
    Update entfernt es; dann liefen weder die Start-Indizes noch der Worker,
    und nichts meldete es. Die Reihenfolge bleibt: erst `startup_event`, am
    Ende `shutdown_event` - der Worker wird vor dem Mongo-Client beendet
    (AUDIT.md #125), auch wenn der Start mittendrin scheitert.
    """
    try:
        await startup_event()
        yield
    finally:
        await shutdown_event()


app = FastAPI(
    title="Business Central API", version="2.1.0",
    lifespan=lifespan,
    docs_url="/docs" if _API_DOKU else None,
    redoc_url="/redoc" if _API_DOKU else None,
    openapi_url="/openapi.json" if _API_DOKU else None,
)

# Import routes and set database
from routes import api_router, set_database
from routes.helpers.nutzer import EMAIL_KOLLATION
set_database(db)

# Include API router
app.include_router(api_router)

# Health check endpoint for Kubernetes
@app.get("/health")
async def health_check():
    return {"status": "healthy", "version": "2.1"}

def _parse_cors_origins(raw: str) -> list[str]:
    """Kommagetrennte Liste aus ``CORS_ORIGINS`` in eine Origin-Liste."""
    return [o.strip() for o in (raw or "").split(",") if o.strip()]


#: Fallback, wenn CORS_ORIGINS nicht gesetzt ist: das Frontend im
#: Entwicklungsmodus (`yarn start`). Im Server-Stack teilen sich Frontend und
#: API denselben Origin (Caddy reicht /api durch), dort entsteht gar kein
#: CORS-Preflight - der Wert stoert also nicht.
#: Beide Schreibweisen: fuer den Browser sind `localhost` und `127.0.0.1`
#: zwei verschiedene Herkuenfte, und der Dev-Stack veroeffentlicht seine
#: Ports seit AUDIT.md #21 auf `127.0.0.1`.
DEFAULT_CORS_ORIGINS = ["http://localhost:3000", "http://127.0.0.1:3000"]

# Bis 2026-09-09 stand hier `allow_origins=["*"]` fest im Code. Die Variable
# `CORS_ORIGINS`, die docker-compose.yml sorgfaeltig setzt, wurde nie gelesen -
# die Konfiguration war wirkungslos. Mit `allow_credentials=False` ist "*" zwar
# kein CSRF-Hebel (Cookies gibt es nicht, der Token liegt im localStorage),
# aber jede beliebige Seite durfte die API im Browser des Nutzers ansprechen
# und Antworten auslesen, sobald sie an einen Token kam.
_cors_origins = _parse_cors_origins(os.environ.get("CORS_ORIGINS", ""))
if not _cors_origins:
    _cors_origins = DEFAULT_CORS_ORIGINS
    logger.info(f"CORS_ORIGINS nicht gesetzt, Standard: {_cors_origins}")
elif "*" in _cors_origins:
    logger.warning("CORS_ORIGINS ist '*' - jede Website darf die API ansprechen.")
else:
    logger.info(f"CORS erlaubt: {_cors_origins}")

# `NaN`/`Infinity` sind kein JSON (AUDIT.md #77) - abgelehnt vor jedem
# Endpunkt. **Vor** CORS eingetragen: Starlette legt spaeter hinzugefuegte
# Middleware aussen herum, so traegt auch dieses 422 die CORS-Header.
from utils.strenges_json import StrengesJson  # noqa: E402
app.add_middleware(StrengesJson)

# Sicherheits-Header als zweite Lage hinter Caddy (AUDIT.md #108) - im
# Dev-Stack und ohne Caddy fehlten sie ganz. Aussen um StrengesJson, damit
# auch dessen 422 sie traegt; CORS liegt noch weiter aussen.
from utils.sicherheits_header import SicherheitsHeader  # noqa: E402
app.add_middleware(SicherheitsHeader)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    # Keine Cookies, kein Basic-Auth: der Token kommt als Bearer-Header bzw.
    # als Query-Parameter. Auf True gesetzt waere "*" nicht mehr erlaubt.
    allow_credentials=False,
    # Was die Anwendung tatsaechlich benutzt (OPTIONS beantwortet die
    # Middleware selbst).
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    # Das Frontend schickt nur diese beiden (Bearer-Token + JSON bzw.
    # multipart bei Uploads).
    allow_headers=["Authorization", "Content-Type"],
    # Eigene Antwort-Header sind fuer JavaScript sonst unsichtbar. Heute liest
    # sie niemand - die PDFs gehen ueber einen neuen Tab, nicht ueber XHR -,
    # aber wer den ZUGFeRD-Status kuenftig per fetch auswerten will, saehe
    # ohne diese Zeile stillschweigend nichts.
    # `X-Truncated`/`X-Total-Count` sagen der Oberflaeche, dass eine Liste
    # gekappt wurde (AUDIT.md #20) - ohne diese Zeile saehe sie im
    # Entwicklungs-Setup (anderer Origin) nichts davon.
    expose_headers=["Content-Disposition", "X-EInvoice-Status", "X-EInvoice-Errors",
                    "X-Total-Count", "X-Truncated",
                    # Belege, die sich nicht lesen lassen und deshalb aus der
                    # Liste fallen - ohne den Header bliebe das unsichtbar.
                    "X-Unreadable-Count", "X-Unreadable"],
)

async def startup_event():
    logger.info("=== Business Central API v2.1 STARTED ===")
    logger.info(f"Database: {db_name}")

    # Das eigene Lager gibt es immer – sonst müsste man es erst als Kunde
    # anlegen, bevor man Ware einlagern oder direkt dorthin bestellen kann.
    # Idempotent: ein vorhandenes Lager wird übernommen.
    from services.logistics_service import ensure_warehouse_customer
    warehouse = await ensure_warehouse_customer(db)
    logger.info(f"Lager-Kunde: {warehouse.get('company')} ({warehouse.get('customer_number')})")

    # Eine Lagerware darf nur einen Stammsatz haben, sonst gäbe es zwei
    # Festpreise für denselben Bestand. Der Endpunkt prüft das ohnehin; der
    # Index schützt gegen parallele Anlage. Idempotent.
    try:
        await db.stock_articles.create_index(
            [("article_id", 1), ("variant_id", 1)], unique=True, name="stock_article_key"
        )
    except Exception as exc:  # bestehende Dubletten sollen den Start nicht verhindern
        logger.warning(f"Index stock_article_key nicht angelegt: {exc}")

    # Ein Muster je Artikel und Spezifikation (AUDIT.md #86). Zwei
    # gleichzeitige Erstbuchungen legten sonst zwei Musterartikel an;
    # `book_sample_in` faengt den Konflikt ab und bucht auf den ersten.
    # Wie bei `stock_article_key`: bestehende Dubletten verhindern den Start
    # nicht, dann bleibt es beim alten Verhalten, bis sie zusammengelegt sind.
    try:
        await db.sample_articles.create_index(
            [("article_id", 1), ("property_hash", 1)], unique=True, name="sample_article_key"
        )
    except Exception as exc:
        logger.warning(f"Index sample_article_key nicht angelegt: {exc}")

    # Je Kunde und Artikel eine gemerkte Kunden-Artikelnummer (seit
    # 2026-11-11, `helpers/kundenartikel`). Eintraege gibt es nur mit
    # Variante - ohne sie wird nichts gemerkt. Wie oben: bestehende Dubletten
    # verhindern den Start nicht.
    try:
        await db.customer_article_numbers.create_index(
            [("customer_id", 1), ("article_id", 1), ("variant_id", 1)],
            unique=True, name="customer_article_number_key",
        )
    except Exception as exc:
        logger.warning(f"Index customer_article_number_key nicht angelegt: {exc}")

    # Je E-Mail-Adresse genau ein Zugang, ohne Gross-/Kleinschreibung
    # (AUDIT.md #101). Die Pruefung in `helpers.nutzer.assert_email_frei`
    # sieht zwei gleichzeitige Anlagen nicht - der Index schon. Bestehende
    # Dubletten verhindern den Start nicht; dann bleibt es bei der Pruefung.
    try:
        await db.users.create_index(
            "email", unique=True, name="user_email", collation=EMAIL_KOLLATION,
        )
    except Exception as exc:
        logger.warning(f"Index user_email nicht angelegt: {exc}")

    # Je Bestellung genau eine Auftragsbestaetigung (AUDIT.md #87) - als Netz
    # hinter der Anlage-Sperre am Angebot (`helpers.ab_anlage_sperre`), fuer
    # Bestellungen ohne Angebot die einzige Sicherung. Partiell: herrenlose
    # ABs aus "Angebot -> AB" tragen keine `purchase_order_id` und duerfen
    # nebeneinander stehen. Bestehende Dubletten verhindern den Start nicht.
    try:
        await db.order_confirmations.create_index(
            "purchase_order_id", unique=True, name="confirmation_purchase_order",
            partialFilterExpression={"purchase_order_id": {"$type": "string"}},
        )
    except Exception as exc:
        logger.warning(f"Index confirmation_purchase_order nicht angelegt: {exc}")

    # Belegnummern kommen aus persistenten Zählern (`routes/helpers/numbering.py`).
    # Der Unique-Index trägt die Nebenläufigkeit: legen zwei Anfragen denselben
    # Zähler gleichzeitig erstmalig an, scheitert eine und zieht stattdessen
    # regulär hoch — ohne ihn bekämen beide dieselbe Nummer.
    # **Hier bricht der Start ab, wenn der Index nicht steht** (AUDIT.md #40).
    # Ohne ihn erzeugen zwei gleichzeitige Erstzugriffe zwei Zaehlerdokumente
    # und damit zwei Belege mit derselben Nummer - in einer Buchhaltung nicht
    # mehr zu reparieren (CLAUDE.md 5.3). Ein laufender Dienst ohne diesen
    # Schutz ist schlechter als ein Dienst, der gar nicht erst startet: der
    # Fehler faellt beim Deploy auf statt Wochen spaeter beim Steuerberater.
    #
    # Scheitert er, liegen Dubletten in `number_counters`; die muessen von Hand
    # weg, bevor der Dienst wieder hochkommt.
    try:
        await db.number_counters.create_index("key", unique=True, name="number_counter_key")
    except Exception as exc:
        logger.error(f"Index number_counter_key nicht angelegt: {exc}")
        raise RuntimeError(
            "Der Unique-Index auf number_counters.key laesst sich nicht anlegen. "
            "Ohne ihn koennen doppelte Belegnummern entstehen. Vermutlich gibt es "
            "bereits Dubletten in der Sammlung - erst bereinigen, dann neu starten."
        ) from exc

    # Je Mail-Signatur (einkauf, verkauf, buchhaltung) genau ein Dokument
    # (CLAUDE.md 5.9c, „Mail-Signaturen“). Das erste Speichern legt es per
    # Upsert an; zwei gleichzeitige erste Speichern legten ohne den Index zwei
    # an. Bestehende Dubletten verhindern den Start nicht.
    try:
        await db.mail_signaturen.create_index("key", unique=True, name="mail_signatur_key")
    except Exception as exc:
        logger.warning(f"Index mail_signatur_key nicht angelegt: {exc}")

    # Versandprotokoll (AUDIT.md #7): gelesen wird es immer je Beleg, gesucht
    # wird darin nach Kunde, Lieferant und Absender. Kein Unique-Index - ein
    # Beleg darf mehrfach an dieselbe Adresse gehen, das ist keine Dublette,
    # sondern ein zweiter Versand und genau das, was das Protokoll zeigen soll.
    try:
        await db.sent_emails.create_index(
            [("document_type", 1), ("document_id", 1), ("sent_at", -1)],
            name="sent_email_beleg")
        await db.sent_emails.create_index("customer_id", name="sent_email_customer")
        await db.sent_emails.create_index("supplier_id", name="sent_email_supplier")
        await db.sent_emails.create_index("sent_by", name="sent_email_user")
    except Exception as exc:  # ein fehlender Index bremst, er verfaelscht nichts
        logger.warning(f"Indizes auf sent_emails nicht angelegt: {exc}")

    # Index auf `id` fuer Stammdaten, Belege und Logistik (seit 2026-11-24):
    # gelesen wird fast ueberall ueber `id`, und ohne Index las jeder Zugriff
    # die ganze Sammlung. Nicht eindeutig, Fehler nur als Warnung
    # (`routes/helpers/indizes.py`).
    from routes.helpers.indizes import feld_indizes_anlegen, id_indizes_anlegen
    await id_indizes_anlegen(db, logger)
    # Artikel-ID und Artikelnummer in den Produkten (seit 2026-11-24, §5.10).
    await feld_indizes_anlegen(db, logger)

    # Aufbewahrungsfrist des Versandprotokolls (AUDIT.md #120). Die Zahl legt
    # der Betreiber in SENT_EMAILS_AUFBEWAHRUNG_TAGE fest; leer heisst, es
    # bleibt alles stehen. Ein unlesbarer Wert haelt den Start an - still
    # ignoriert blieben die Adressen laenger als festgelegt.
    from routes.helpers.versand import (FRIST_VARIABLE, aufbewahrung_tage,
                                        versandprotokoll_frist)
    try:
        frist = aufbewahrung_tage(os.environ.get(FRIST_VARIABLE))
    except ValueError as exc:
        raise RuntimeError(str(exc)) from exc
    try:
        ergebnis = await versandprotokoll_frist(db, frist)
        logger.info(f"Versandprotokoll: Frist {frist or 'keine'} Tage ({ergebnis})")
    except Exception as exc:
        logger.error(f"Frist des Versandprotokolls nicht gesetzt: {exc}")

    # Start background worker for scheduled packing-item sends.
    #
    # **Die Referenz wird festgehalten** (AUDIT.md #44): asyncio haelt nur eine
    # schwache Referenz auf laufende Tasks, ein Task ohne eigene Referenz kann
    # laut CPython-Doku jederzeit vom Garbage Collector eingesammelt werden.
    # Der Worker stuerbe dann **still** - geplante Auslagerungen blieben auf
    # `offen` stehen, und niemand saehe warum (CLAUDE.md 5.5a).
    import asyncio
    app.state.scheduler_task = asyncio.create_task(_scheduled_packing_sends_worker())


async def _scheduled_packing_sends_worker():
    """Background worker: every 60 s flips packing_items with
    `scheduled_send_at <= now` and `status='offen'` to `in_verpackung`."""
    import asyncio
    from routes.logistics import _process_scheduled_sends_internal
    await asyncio.sleep(15)  # let startup settle
    while True:
        try:
            result = await _process_scheduled_sends_internal()
            if result.get("processed"):
                logger.info(f"[scheduled-send-worker] processed {result['processed']} items")
        except Exception as e:
            logger.warning(f"[scheduled-send-worker] error: {e}")
        await asyncio.sleep(60)


async def shutdown_event():
    logger.info("Shutting down Business Central API...")
    # Erst den Worker beenden, dann die Verbindung schliessen (AUDIT.md #125).
    # Vorher lief er beim Herunterfahren weiter: mitten in einem Durchgang
    # schrieb er auf einen geschlossenen Client, und bei jedem Reload des
    # Dev-Servers blieb ein Task als "destroyed but pending" liegen.
    import asyncio
    task = getattr(app.state, "scheduler_task", None)
    if task is not None and not task.done():
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
        except Exception as exc:  # beim Herunterfahren nur noch melden
            logger.warning(f"[scheduled-send-worker] beim Beenden: {exc}")
    client.close()
