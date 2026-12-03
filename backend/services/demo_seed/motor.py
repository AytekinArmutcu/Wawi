"""
Der Motor der Demodaten: Endpunkte in-process aufrufen, Belege rückdatieren,
Stammdaten über sprechende Schlüssel nachschlagen.

Architektur
===========

**Entscheidung: ein ASGI-Client gegen die echten Router** (``httpx`` mit
``ASGITransport``, ohne Netzwerk, im selben Prozess). Jeder Schritt der
Demodaten ist ein HTTP-Aufruf eines Endpunkts, mit dem Anmelde-Token eines
echten Zugangs – genau der Weg, den die Oberfläche nimmt. Damit laufen bei
jedem Schritt mit:

* die Eingabemodelle (Pydantic) und die Prüfungen der Endpunkte,
* der Modul-Wächter am Router (``can_*``, CLAUDE.md §5.8) – ein Demo-Zugang
  ohne Recht scheitert hier genauso wie in der Oberfläche,
* die Middleware ``StrengesJson`` (NaN, Längen, Tiefe),
* Nummernkreise, ``recalculate_totals``/``bestellsumme``,
  ``_auto_link_articles``, AB über „Bestellt“ usw. – alles, was der Endpunkt
  im Betrieb tut.

``httpx`` steht bereits in ``requirements.txt`` (Transport- und
Preis-Webhook); es kommt **keine** Abhängigkeit dazu.

Verworfen:

* **(a) Endpunktfunktionen direkt aufrufen.** Sie tragen ``Depends``-Parameter
  (``Request``, ``Response``, ``versandschutz`` …), die man von Hand nachbauen
  müsste, und der Modul-Wächter hängt am *Router*, nicht an der Funktion – er
  liefe nie mit. Jede Signaturänderung bräche die Demodaten still.
* **Gegen ``server.app``.** Der Import von ``server`` baut beim Laden einen
  eigenen Mongo-Client aus ``MONGO_URL``/``DB_NAME`` und hängt den
  Hintergrund-Worker an den Lebenszyklus. Der Motor baut sich deshalb eine
  eigene, schlanke App aus ``routes.api_router`` (plus ``StrengesJson``) und
  setzt die Datenbank über ``set_database`` – im Skript die eigene
  Verbindung, im laufenden Backend (DB-Reset, Teil 3) dieselbe, die dort
  ohnehin gesetzt ist. Ohne Lebenszyklus läuft kein zweiter Worker.

**Direkt geschrieben** wird nur, wofür es im Betrieb ein *äußeres Ereignis*
und deshalb keinen Endpunkt gibt:

1. **Rückdatierung** (`Motor.datieren`): der Betrieb stempelt „jetzt“, die
   Demo braucht Belege über rund 90 Tage. Verschoben werden nach dem Aufruf
   genau die Datumsfelder, die zusammengehören (Feldlisten unten).
2. **Versand** (`Motor.als_versendet`): eine Mail ist ein Ereignis
   außerhalb der Anwendung. Statt ``send-email`` (verschickt über Resend
   echte Post, CLAUDE.md §5.9) ruft der Motor die beiden Helfer, die der
   Versand *nach* einer gelungenen Mail ruft: ``versand.markiere_versendet``
   und ``versand.protokolliere`` – nur an ``example.com``-/``.example``-
   Adressen.
3. **Zugangstoken** (`Motor._token`): statt ``/auth/login`` (zählt in die
   Login-Bremse, braucht das Passwort im Klartext) stellt der Motor das Token
   mit ``create_access_token`` aus, wie der Login es tut.

Was der Motor **nie** aufruft (`AUSSENWIRKUNG`, harte Sperre vor jedem
Aufruf): ``send-email`` und die beiden Make-Webhooks.

**Entschärft** statt gesperrt (`ENTSCHAERFT`) ist
``purchase-inquiries/{id}/convert-to-quote`` - der Hauptweg zum Angebot
(CLAUDE.md §5.1b). Der Endpunkt startet im Hintergrund die automatische
Transportkalkulation über Make (``routes.purchase._auto_calculate_transport``,
CLAUDE.md §7). Für die **Dauer genau dieses einen Aufrufs** setzt der Motor
dort eine Attrappe ein, die nichts tut; danach steht die echte Funktion
wieder. Der Endpunkt legt den Hintergrundauftrag noch während der Anfrage
an (``asyncio.ensure_future(_auto_calculate_transport(...))`` liest den
Namen beim Aufruf), deshalb genügt das Fenster der Anfrage. Die
Transportkalkulation trägt die Demo danach selbst ein, wie der Dialog sie
speichert (`transportkalkulation`, ``PUT /sales-quotes/{id}``).

Rückdatierung
=============

`Motor.tag` rechnet ein Datum relativ zum **Laufdatum** (deutsche Zeit,
Werktag, feste Uhrzeit) – derselbe Lauf am selben Tag ergibt dieselben Daten.
`Motor.datieren` verschiebt danach die Felder eines Belegs um *eine*
Differenz: ``ziel - <Ankerfeld>``. So bleiben die Abstände erhalten, die der
Endpunkt gerechnet hat (Fälligkeit = Rechnungsdatum + Zahlungsziel,
Skontofrist, Gültigkeit des Angebots, Frist der Mahnung). Datentypen bleiben
erhalten: ein ``datetime`` bleibt ``datetime`` (§5.10), ein ISO-Text bleibt
Text in derselben Schreibweise, ein reines Datum (``JJJJ-MM-TT``) wandert um
ganze Kalendertage.

`KOPFDATEN` sind die Felder, die ein Endpunkt **beim Anlegen** gemeinsam
stempelt; Anker ist das erste. Felder späterer Ereignisse (Freigabe, Versand,
Zahlung …) gibt der Aufrufer mit ``felder=`` an, Anker ist dann das erste
dieser Felder. Fehlende oder leere Felder werden übersprungen.

**Bestellung** (``purchase_orders``): Versanddatum, Liefertermin und KW sind
Wochenwerte (Versand immer ein Montag, Liefertermin der Freitag der
Folgewoche, §5.5f) und werden nicht verschoben, sondern mit derselben Regel
neu gerechnet – ``utils/liefertermine.termine_bei_bestellt`` mit dem
rückdatierten „Bestellt“-Zeitpunkt (``bestellt_am``, sonst ``ziel``). Ist
ein Termin von Hand gesetzt (``*_auto`` falsch), wandert er um ganze Wochen,
die KW folgt.

**Grenzen**, die der Aufrufer kennen muss:

* Belegnummern kommen aus den Zählern **des Laufjahrs** (§5.3). Ein Lauf im
  Januar datiert Belege ins Vorjahr zurück, ihre Nummer trägt aber das neue
  Jahr.
* Die Nummern steigen in der Reihenfolge der Aufrufe. Damit Nummer und Datum
  zusammenpassen, laufen die Schritte aller Vorgänge über den `Zeitplan`
  (`Motor.schritt`, `Motor.zeitplan_ausfuehren`) in zeitlicher Reihenfolge.
* Werte, die ein Endpunkt aus „jetzt“ *ableitet* und nicht als Datum
  speichert, stimmen nur zum echten Zeitpunkt: ``days_overdue`` am Mahnlauf
  zieht `buchhaltung.mahnlauf` deshalb nach; was aus "jetzt" *filtert*
  (Mahnlauf: Rechnung faellig vor jetzt; Skontofrist in ``payment-info``)
  muss am echten Tag gelten oder wird im Baustein selbst gerechnet
  (`bausteine.zahlung`).
* Freitexte mit Datum (Lagernotizen "[10.11.2026 14:03 UTC] Zugang …")
  schreibt der Endpunkt mit dem echten Zeitpunkt; sie bleiben, wie sie sind.

Schnittstelle für die Vorgänge
==============================

Die Vorgaenge melden ihre Schritte beim Zeitplan an (`Motor.schritt`);
`seed_demo` ruft danach `Motor.zeitplan_ausfuehren`. Aufbau und Bausteine:
``vorgaenge.py`` und ``bausteine.py``.
"""
from __future__ import annotations

import random
import re
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Awaitable, Callable, Iterable

#: Fester Startwert fuer jeden Zufall der Demodaten (Mengen, Preise, Streuung
#: der Tage). Derselbe Lauf am selben Tag ergibt denselben Bestand.
SEED = 20261110

#: Uhrzeit, zu der ein rueckdatierter Schritt "passiert" (deutsche Zeit).
STANDARD_STUNDE = 10

#: Pfade, die der Motor nie aufruft - sie wirken nach aussen (CLAUDE.md §5.9,
#: §7). Geprueft vor jedem Aufruf, nicht erst im Endpunkt.
AUSSENWIRKUNG = (
    # `send-email` und `send-deviation-email` (Wareneingang) - jeder Endpunkt,
    # der `send_email` ruft (`tests/test_demo_seed.py` prueft das nach).
    (re.compile(r"/send-(?:[a-z]+-)*email(?:$|[/?])"), "verschickt ueber Resend echte Post"),
    (re.compile(r"/webhook(?:$|[/?])"), "ruft einen Make-Webhook"),
    (re.compile(r"^/api/auth/login"), "zaehlt in die Login-Bremse - der Motor stellt Tokens selbst aus"),
)


async def _keine_transportkalkulation(db, quote) -> None:
    """Attrappe fuer `routes.purchase._auto_calculate_transport`: kein
    Make-Webhook, kein Netzwerk, nichts geschrieben."""
    return None


#: Pfade, deren Aussenwirkung der Motor fuer die Dauer des Aufrufs durch eine
#: Attrappe ersetzt: ``(Muster, Modul, Name, Attrappe, Grund)``.
ENTSCHAERFT = (
    (re.compile(r"^/api/purchase-inquiries/[^/]+/convert-to-quote(?:$|[/?])"),
     "routes.purchase", "_auto_calculate_transport", _keine_transportkalkulation,
     "startet im Hintergrund die Transportkalkulation ueber Make"),
)

#: Adressen, an die der Motor einen Versand protokollieren darf.
_DEMO_ADRESSE = re.compile(r"^[^@\s]+@(?:[a-z0-9-]+\.)*(?:example\.com|[a-z0-9-]+\.example)$", re.I)


def ist_demo_adresse(adresse: str) -> bool:
    """Nur ``…@example.com`` oder eine Domain unter ``.example`` (RFC 2606)."""
    return bool(_DEMO_ADRESSE.match((adresse or "").strip()))


#: Die Datumsfelder, die ein Endpunkt **beim Anlegen** gemeinsam stempelt -
#: je Sammlung, Anker zuerst. `Motor.datieren` verschiebt sie um eine
#: Differenz. Felder spaeterer Ereignisse gibt der Aufrufer mit `felder=` an:
#:
#: ============================ ==================================================
#: Sammlung                     spaetere Ereignisse (Beispiele)
#: ============================ ==================================================
#: sales_quotes                 Freigabe ``approved_at``; Versand ``sent_at``
#: purchase_orders              "Bestellt" ``ordered_at``; Versand ``sent_at``;
#:                              Termine per ``bestellt_am``
#: order_confirmations          Versand ``sent_at``
#: invoices                     Versand ``sent_at``; Zahlung ``payments[-1].date``,
#:                              ``paid_date``; DATEV ``datev_exported_at``
#: packing_items                ``scheduled_send_at``, ``stock_movements[].at``
#: ============================ ==================================================
KOPFDATEN: dict[str, tuple[str, ...]] = {
    # Stammdaten
    "customers": ("created_at", "updated_at"),
    "suppliers": ("created_at", "updated_at"),
    "articles": ("created_at", "updated_at"),
    "commission_partners": ("created_at",),
    "stock_articles": ("created_at", "updated_at"),
    "product_templates": ("created_at", "updated_at"),
    "product_template_versions": ("created_at",),
    "users": ("created_at",),
    # Verkauf
    "sales_inquiries": ("created_at", "updated_at"),
    "sales_quotes": ("created_at", "updated_at", "valid_until"),
    "order_confirmations": ("created_at", "updated_at"),
    "running_sheets": ("created_at", "updated_at", "date"),
    # Einkauf (Termine der Bestellung: siehe `_termine_der_bestellung`)
    "purchase_inquiries": ("created_at", "updated_at"),
    "purchase_orders": ("created_at", "updated_at"),
    # Lager und Logistik
    # ``arrival_date`` stempelt "an die Logistik" (warehouse.send_to_logistics).
    "packing_items": ("created_at", "updated_at", "arrival_date"),
    "registered_freight": ("created_at", "updated_at", "pickup_date"),
    "delivery_notes": ("created_at", "updated_at", "delivery_date"),
    # Buchhaltung
    "invoices": ("invoice_date", "created_at", "updated_at", "due_date", "skonto_deadline"),
    "credit_notes": ("credit_date", "created_at", "updated_at"),
    "dunning_processes": ("dunning_date", "created_at", "payment_deadline"),
    "dunning_runs": ("run_date", "created_at", "payment_deadline"),
    "commissions": ("commission_date", "created_at"),
    "sent_emails": ("sent_at",),
}


class SeedFehler(RuntimeError):
    """Ein Schritt der Demodaten ist gescheitert - mit Pfad und Antwort."""


# ---------------------------------------------------------------------------
# Transportpreise ohne Make
# ---------------------------------------------------------------------------

#: Laendername der Rechnungsanschrift -> Schluessel der Spediteurspreise,
#: gespiegelt aus ``COUNTRY_MAP`` (``sales/quote/transportConstants.js``).
TRANSPORT_LAENDER = {
    "deutschland": "de", "germany": "de", "österreich": "au", "austria": "au",
    "schweiz": "ch", "switzerland": "ch", "niederlande": "nl", "netherlands": "nl",
    "belgien": "be", "belgium": "be", "frankreich": "fr", "france": "fr",
    "dänemark": "dk", "denmark": "dk", "schweden": "swe", "sweden": "swe",
    "tschechien": "cze", "czech": "cze", "türkei": "tr", "turkey": "tr",
}

#: Anzeigenamen der Anbieter (``PL`` in ``transportConstants.js``).
TRANSPORT_ANBIETER = {"raben": "Raben", "hellmann": "Hellmann", "pm_logitics": "PM Logistics",
                      "paul_weidlich": "Paul Weidlich"}


def _komma(betrag: float) -> str:
    return f"{betrag:.2f}".replace(".", ",")


def _preis_aus_text(text) -> float:
    """``pp`` aus ``transportConstants.js``: "12,34" -> 12.34."""
    try:
        return float(str(text).replace(",", "."))
    except (TypeError, ValueError):
        return 0.0


def transport_preise(gewicht_kg: float, land: str) -> dict:
    """Ein Ergebnis-``daten``-Eintrag, wie der Make-Webhook ihn liefert - mit
    festen Preisen aus dem Gewicht (Demo, kein Tarif). Paketdienste je Paket
    (``dpd_1paket``/``ups_1paket``), Spediteure je Land, in Deutschland dazu
    Paletten- und Next-Day-Aufschlaege. Inland billiger als Ausland."""
    g = max(float(gewicht_kg or 0), 1.0)
    faktor = 1.0 if land == "de" else 1.75
    daten = {"dpd_1paket": _komma(6.90 * faktor), "ups_1paket": _komma(7.45 * faktor)}
    daten["raben"] = {land: _komma((41.0 + 0.19 * g) * faktor)}
    daten["hellmann"] = {land: _komma((44.5 + 0.16 * g) * faktor)}
    if land == "de":
        daten["raben"]["next_day_12"] = _komma(69.0 + 0.22 * g)
        daten["pm_logitics"] = {"de": _komma(38.0 + 0.21 * g),
                                "2xeuropalette": _komma(92.0 + 0.05 * g),
                                "3xeuropalette": _komma(128.0 + 0.05 * g),
                                "next_day_18": _komma(24.0)}
        daten["paul_weidlich"] = {"de": _komma(43.0 + 0.18 * g),
                                  "2xeuropalette": _komma(98.0 + 0.04 * g)}
    return daten


# ---------------------------------------------------------------------------
# Datum
# ---------------------------------------------------------------------------

def _utc(wert: datetime) -> datetime:
    """MongoDB liefert Datumswerte ohne Zeitzone zurueck - gemeint ist UTC."""
    return wert.replace(tzinfo=timezone.utc) if wert.tzinfo is None else wert.astimezone(timezone.utc)


def _ortszeit_utc(tag: date, stunde: int, minute: int) -> datetime:
    """``tag`` um ``stunde:minute`` deutscher Zeit, als ``datetime`` in UTC."""
    from utils.liefertermine import deutsche_zeit

    ortszeit = datetime.combine(tag, time(stunde, minute))
    # Versatz der deutschen Zeit an diesem Tag (Winter +1, Sommer +2).
    probe = ortszeit.replace(tzinfo=timezone.utc)
    versatz = deutsche_zeit(probe).replace(tzinfo=None) - ortszeit
    return (ortszeit - versatz).replace(tzinfo=timezone.utc)


def _als_zeitpunkt(wert) -> datetime | None:
    if isinstance(wert, datetime):
        return _utc(wert)
    if isinstance(wert, str) and wert.strip():
        text = wert.strip()
        try:
            if len(text) == 10:
                return datetime.combine(date.fromisoformat(text), time(), timezone.utc)
            return _utc(datetime.fromisoformat(text.replace("Z", "+00:00")))
        except ValueError:
            return None
    return None


def verschoben(wert, delta: timedelta, tage: int):
    """``wert`` um ``delta`` verschoben, im selben Datentyp.

    ``datetime`` -> ``datetime`` (UTC), ISO-Text -> ISO-Text in derselben
    Schreibweise, ``JJJJ-MM-TT`` -> um ``tage`` Kalendertage. Alles andere
    (``None``, Zahlen, unlesbarer Text) bleibt unveraendert.
    """
    if isinstance(wert, datetime):
        return _utc(wert) + delta
    if not isinstance(wert, str) or not wert.strip():
        return wert
    text = wert.strip()
    if len(text) == 10:
        try:
            return (date.fromisoformat(text) + timedelta(days=tage)).isoformat()
        except ValueError:
            return wert
    try:
        zeit = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return wert
    if zeit.tzinfo is None:
        return (zeit + delta).isoformat()
    neu = (_utc(zeit) + delta).isoformat()
    return neu.replace("+00:00", "Z") if text.endswith("Z") else neu


_PFAD_TEIL = re.compile(r"^([A-Za-z0-9_]+)(?:\[(-?\d*)\])?$")


def _treffer(dokument: dict, pfad: str):
    """``(behaelter, schluessel)`` fuer jede Stelle, die ``pfad`` trifft.

    ``"a.b"``, ``"items[].x"`` (jedes Element), ``"payments[-1].date"``
    (das letzte).
    """
    teile = pfad.split(".")
    stellen = [dokument]
    for nummer, teil in enumerate(teile):
        m = _PFAD_TEIL.match(teil)
        if not m:
            raise SeedFehler(f"Unlesbarer Feldpfad: {pfad}")
        name, index = m.group(1), m.group(2)
        letzter = nummer == len(teile) - 1
        naechste = []
        for stelle in stellen:
            if not isinstance(stelle, dict) or name not in stelle:
                continue
            if index is None:
                if letzter:
                    yield stelle, name
                else:
                    naechste.append(stelle[name])
                continue
            liste = stelle[name]
            if not isinstance(liste, list) or not liste:
                continue
            indizes = range(len(liste)) if index == "" else [int(index)]
            for i in indizes:
                if -len(liste) <= i < len(liste):
                    if letzter:
                        yield liste, i
                    else:
                        naechste.append(liste[i])
        stellen = naechste


def _lesen(dokument: dict, pfad: str):
    for behaelter, schluessel in _treffer(dokument, pfad):
        return behaelter[schluessel]
    return None


# ---------------------------------------------------------------------------
# Register der angelegten Stammdaten
# ---------------------------------------------------------------------------

@dataclass
class Register:
    """Angelegte Stammdaten, je Art unter einem sprechenden Schluessel.

    Gespeichert wird die Antwort des Endpunkts (``dict``). Teil 2 liest
    ``m.stamm.kunde("nordwind")["id"]`` usw.; ein unbekannter Schluessel
    nennt die vorhandenen.
    """
    arten: dict[str, dict[str, dict]] = field(default_factory=dict)

    def merken(self, art: str, schluessel: str, daten: dict) -> dict:
        self.arten.setdefault(art, {})[schluessel] = daten
        return daten

    def hole(self, art: str, schluessel: str) -> dict:
        try:
            return self.arten[art][schluessel]
        except KeyError:
            vorhanden = ", ".join(sorted(self.arten.get(art, {}))) or "keine"
            raise KeyError(f"{art} '{schluessel}' gibt es nicht (vorhanden: {vorhanden})") from None

    def alle(self, art: str) -> dict[str, dict]:
        return dict(self.arten.get(art, {}))

    def anzahl(self) -> dict[str, int]:
        return {art: len(eintraege) for art, eintraege in sorted(self.arten.items())}

    # Kurzformen fuer die haeufigen Arten
    def nutzer(self, s: str) -> dict:
        return self.hole("nutzer", s)

    def kunde(self, s: str) -> dict:
        return self.hole("kunden", s)

    def lieferant(self, s: str) -> dict:
        return self.hole("lieferanten", s)

    def produkt(self, s: str) -> dict:
        return self.hole("produkte", s)

    def template(self, s: str) -> dict:
        return self.hole("templates", s)

    def vertreter(self, s: str) -> dict:
        return self.hole("vertreter", s)

    def lagerware(self, s: str) -> dict:
        return self.hole("lagerware", s)


@dataclass(order=True)
class _Schritt:
    ziel: datetime
    nummer: int
    name: str = field(compare=False)
    ausfuehren: Callable[[], Awaitable[Any]] = field(compare=False)


# ---------------------------------------------------------------------------
# Der Motor
# ---------------------------------------------------------------------------

def baue_app():
    """Eine App aus den echten Routern, ohne Lebenszyklus und ohne Worker.

    Dieselben Router und Waechter wie `server.app` und die Middleware, die
    Eingaben prueft (`StrengesJson`). CORS und Sicherheits-Header wirken nur
    im Browser und fehlen hier.
    """
    from fastapi import FastAPI

    from routes import api_router
    from utils.strenges_json import StrengesJson

    app = FastAPI(title="Demodaten", docs_url=None, redoc_url=None, openapi_url=None)
    app.include_router(api_router)
    app.add_middleware(StrengesJson)
    return app


class Motor:
    """Ruft Endpunkte als ein bestimmter Zugang auf, datiert zurueck und
    fuehrt den Zeitplan der Vorgaenge aus.

    Benutzung::

        async with Motor(db, admin_id=...) as m:
            kunde = await m.post("/api/customers", als="admin", json={...})

    ``als`` ist ein Schluessel aus ``m.stamm`` (Art ``nutzer``); ``"admin"``
    ist der ausfuehrende Administrator.
    """

    def __init__(self, db, *, admin_id: str, app=None, laufdatum: datetime | None = None,
                 ausgabe: Callable[[str], Any] = print, seed: int = SEED):
        self.db = db
        self.app = app
        self.jetzt = _utc(laufdatum) if laufdatum else datetime.now(timezone.utc)
        self.ausgabe = ausgabe
        self.zufall = random.Random(seed)
        self.stamm = Register()
        self.aufrufe = 0
        #: Zugaenge der Demo -> Zustand nach dem Lauf: ``{id: (aktiv, email)}``.
        self.zugang_ende: dict[str, tuple[bool, str]] = {}
        #: IDs der Zugaenge, die dieser Lauf angelegt hat.
        self.neue_zugaenge: set[str] = set()
        self._admin_id = admin_id
        self._tokens: dict[str, str] = {}
        self._client = None
        self._zeitplan: list[_Schritt] = []

    async def __aenter__(self) -> "Motor":
        import httpx

        from routes import set_database

        # Dieselbe Datenbank fuer alle Router - im laufenden Backend ist sie
        # das ohnehin, im Skript die eigene Verbindung.
        set_database(self.db)
        if self.app is None:
            self.app = baue_app()
        transport = httpx.ASGITransport(app=self.app, client=("127.0.0.1", 0))
        self._client = httpx.AsyncClient(transport=transport, base_url="http://demo-seed",
                                         timeout=120)
        admin = await self.db.users.find_one({"id": self._admin_id}, {"_id": 0, "password_hash": 0})
        if not admin:
            raise SeedFehler("Der ausfuehrende Admin existiert nicht.")
        self.stamm.merken("nutzer", "admin", admin)
        return self

    async def __aexit__(self, *exc) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    # -- Aufrufe -----------------------------------------------------------

    async def _token(self, nutzer_id: str) -> str:
        """Anmelde-Token wie nach `/auth/login` (`create_access_token`)."""
        from routes.helpers.auth import create_access_token, token_version

        if nutzer_id not in self._tokens:
            nutzer = await self.db.users.find_one({"id": nutzer_id},
                                                  {"_id": 0, "id": 1, "token_version": 1})
            if not nutzer:
                raise SeedFehler(f"Zugang {nutzer_id} gibt es nicht.")
            self._tokens[nutzer_id] = create_access_token(
                {"sub": nutzer_id}, version=token_version(nutzer))
        return self._tokens[nutzer_id]

    async def aufruf(self, methode: str, pfad: str, *, als: str = "admin", json=None,
                     params=None, files=None, data=None,
                     erwartet: Iterable[int] = (200, 201)):
        """Einen Endpunkt als Zugang ``als`` aufrufen und die Antwort liefern.

        ``files``/``data`` fuer Multipart-Uploads (wie ``httpx``). Wirft
        `SeedFehler`, wenn der Pfad nach aussen wirkt (`AUSSENWIRKUNG`) oder
        der Status nicht in ``erwartet`` liegt. Pfade aus `ENTSCHAERFT` laufen
        mit ihrer Attrappe.
        """
        import importlib

        for muster, grund in AUSSENWIRKUNG:
            if muster.search(pfad):
                raise SeedFehler(f"{methode} {pfad}: gesperrt - {grund}.")
        nutzer = self.stamm.nutzer(als)
        token = await self._token(nutzer["id"])
        tausch = [(importlib.import_module(modul), name, attrappe)
                  for muster, modul, name, attrappe, _ in ENTSCHAERFT if muster.search(pfad)]
        echt = [(modul, name, getattr(modul, name)) for modul, name, _ in tausch]
        for modul, name, attrappe in tausch:
            setattr(modul, name, attrappe)
        try:
            antwort = await self._client.request(
                methode, pfad, json=json, params=params, files=files, data=data,
                headers={"Authorization": f"Bearer {token}"})
        finally:
            for modul, name, original in echt:
                setattr(modul, name, original)
        self.aufrufe += 1
        if antwort.status_code not in tuple(erwartet):
            raise SeedFehler(f"{methode} {pfad} als {als}: {antwort.status_code} "
                             f"{antwort.text[:500]}")
        if not antwort.content:
            return None
        try:
            return antwort.json()
        except ValueError:
            return antwort.content

    async def get(self, pfad: str, **kw):
        return await self.aufruf("GET", pfad, **kw)

    async def post(self, pfad: str, **kw):
        return await self.aufruf("POST", pfad, **kw)

    async def put(self, pfad: str, **kw):
        return await self.aufruf("PUT", pfad, **kw)

    async def patch(self, pfad: str, **kw):
        return await self.aufruf("PATCH", pfad, **kw)

    async def delete(self, pfad: str, **kw):
        return await self.aufruf("DELETE", pfad, **kw)

    # -- Datum -------------------------------------------------------------

    def tag(self, tage: int, stunde: int = STANDARD_STUNDE, minute: int = 0, *,
            werktag: bool = True) -> datetime:
        """Zeitpunkt ``tage`` Tage vom Laufdatum aus (negativ: Vergangenheit),
        um ``stunde:minute`` deutscher Zeit, als ``datetime`` in UTC.

        Mit ``werktag`` faellt ein Samstag oder Sonntag auf den Freitag davor.
        """
        from utils.liefertermine import deutsche_zeit

        tag = deutsche_zeit(self.jetzt).date() + timedelta(days=tage)
        if werktag:
            while tag.weekday() >= 5:
                tag -= timedelta(days=1)
        return _ortszeit_utc(tag, stunde, minute)

    def nach(self, basis: datetime, *, werktage: int = 0, tage: int = 0,
             stunde: int | None = None, minute: int = 0) -> datetime:
        """Zeitpunkt ``werktage`` Werktage (bzw. ``tage`` Kalendertage) nach
        ``basis``, um ``stunde:minute`` deutscher Zeit (ohne ``stunde``: die
        Uhrzeit von ``basis``). Fuer die Folgeschritte eines Vorgangs - anders
        als `tag` faellt ein Wochenende hier **vorwaerts** auf den Montag, so
        kann ein Folgeschritt nie vor seinem Vorgaenger liegen.
        """
        from utils.liefertermine import deutsche_zeit

        lokal = deutsche_zeit(_utc(basis))
        tag = lokal.date() + timedelta(days=tage)
        schritte = werktage
        while schritte > 0 or tag.weekday() >= 5:
            tag += timedelta(days=1)
            if tag.weekday() < 5:
                schritte -= 1
        if stunde is None:
            stunde, minute = lokal.hour, lokal.minute
        return _ortszeit_utc(tag, stunde, minute)

    async def gewicht(self, produkt: str, spec: dict) -> float | None:
        """Gewicht je 1.000 Stueck (kg) nach den Geschaeftsregeln - dieselbe
        Rechnung wie im Betrieb (`utils/weight.calculate_weight_per_1000`)."""
        from utils.weight import calculate_weight_per_1000

        regeln = (await self.db.business_rules.find_one({}, {"_id": 0, "weight_calculation": 1})
                  or {}).get("weight_calculation") or {}
        return calculate_weight_per_1000(
            spec, self.stamm.produkt(produkt)["name"], regeln.get("formulas") or [],
            regeln.get("material_densities") or [], regeln.get("length_adjustments") or [])

    async def datieren(self, sammlung: str, beleg_id: str, ziel: datetime, *,
                       felder: Iterable[str] | None = None,
                       bestellt_am: datetime | None = None) -> dict:
        """Datumsfelder eines Datensatzes auf ``ziel`` zuruecksetzen.

        Ohne ``felder`` die `KOPFDATEN` der Sammlung (direkt nach dem Anlegen
        aufrufen); mit ``felder`` genau diese (nach einem spaeteren Ereignis).
        Das erste Feld ist der Anker: es steht danach auf ``ziel``, alle
        anderen wandern um dieselbe Differenz. Liefert ``{feld: neuer Wert}``.

        Bei ``purchase_orders`` ohne ``felder`` oder mit ``bestellt_am``
        rechnet der Motor zusaetzlich Versanddatum, Liefertermin und KW neu
        (Modul-Docstring); "Bestellt" ist dabei ``bestellt_am`` oder ``ziel``.
        """
        kopf = not felder
        felder = tuple(felder) if felder else KOPFDATEN.get(sammlung)
        if not felder:
            raise SeedFehler(f"Fuer {sammlung} gibt es keine Kopfdaten - felder= angeben.")
        dokument = await self.db[sammlung].find_one({"id": beleg_id}, {"_id": 0})
        if not dokument:
            raise SeedFehler(f"{sammlung}/{beleg_id} gibt es nicht.")
        anker = _als_zeitpunkt(_lesen(dokument, felder[0]))
        if anker is None:
            raise SeedFehler(f"{sammlung}/{beleg_id}: Ankerfeld {felder[0]} ist leer.")
        ziel = _utc(ziel)
        delta = ziel - anker
        tage = (ziel.date() - anker.date()).days

        geaendert: dict[str, Any] = {}
        oberste: set[str] = set()
        for pfad in felder:
            for behaelter, schluessel in _treffer(dokument, pfad):
                neu = verschoben(behaelter[schluessel], delta, tage)
                if neu is not behaelter[schluessel]:
                    behaelter[schluessel] = neu
                    geaendert[pfad] = neu
                    oberste.add(pfad.split(".")[0].split("[")[0])
        update = {name: dokument[name] for name in oberste}
        if sammlung == "purchase_orders" and (kopf or bestellt_am is not None):
            termine = _termine_der_bestellung(dokument, bestellt_am or ziel, delta)
            update.update(termine)
            geaendert.update(termine)
        if update:
            await self.db[sammlung].update_one({"id": beleg_id}, {"$set": update})
        return geaendert

    # -- Versand ohne Mail --------------------------------------------------

    async def als_versendet(self, belegart: str, beleg_id: str, *, als: str,
                            empfaenger: Iterable[str], ziel: datetime | None = None,
                            betreff: str | None = None, anhaenge: Iterable[str] = ()) -> dict:
        """Einen Beleg als verschickt vermerken, ohne eine Mail zu senden.

        Genau das, was der Versand nach einer gelungenen Mail tut
        (`versand.markiere_versendet`, `versand.protokolliere` je Empfaenger
        mit ihrer Herkunft), dann ``sent_at`` am Beleg und im Protokoll auf
        ``ziel``. Nur Demo-Adressen (`ist_demo_adresse`).
        """
        from routes.helpers import versand

        empfaenger = [str(a).strip() for a in empfaenger if a]
        if not empfaenger:
            raise SeedFehler("als_versendet: kein Empfaenger.")
        fremd = [a for a in empfaenger if not ist_demo_adresse(a)]
        if fremd:
            raise SeedFehler(f"als_versendet: nur Demo-Adressen erlaubt, nicht {fremd}.")
        sammlung, nummernfeld, wort = versand.BELEGARTEN[belegart]
        beleg = await self.db[sammlung].find_one({"id": beleg_id}, {"_id": 0})
        if not beleg:
            raise SeedFehler(f"{sammlung}/{beleg_id} gibt es nicht.")
        kunde_id = beleg.get("customer_id") if belegart in (
            "sales_quote", "order_confirmation", "invoice") else None
        lieferant_id = beleg.get("supplier_id") if belegart == "purchase_order" else None
        adressen, domains, interne = await versand.erlaubte_adressen(
            self.db, kunden_ids=(kunde_id,), lieferanten_ids=(lieferant_id,),
            alle_lieferanten=belegart == "purchase_inquiry")
        herkuenfte = {a: versand.herkunft_von(a, adressen, domains, interne) for a in empfaenger}
        frei = [a for a, h in herkuenfte.items() if h == versand.FREI]
        if frei:
            raise SeedFehler(f"als_versendet: {frei} gehoert nicht zum Beleg.")
        nummer = beleg.get(nummernfeld) or ""
        eintraege = await versand.protokolliere_viele(
            self.db, herkuenfte=herkuenfte, belegart=belegart, beleg_id=beleg_id,
            belegnummer=nummer, betreff=betreff or f"{wort} {nummer}",
            anhaenge=[{"filename": n} for n in (anhaenge or [f"{wort}_{nummer}.pdf"])],
            nutzer_id=self.stamm.nutzer(als)["id"],
            kunde_id=kunde_id, lieferant_id=lieferant_id)
        await versand.markiere_versendet(self.db, belegart, beleg_id)
        if ziel is not None:
            await self.datieren(sammlung, beleg_id, ziel, felder=("sent_at", "updated_at"))
            for eintrag in eintraege:
                await self.datieren("sent_emails", eintrag["id"], ziel)
        return {"herkuenfte": herkuenfte, "protokoll": [e["id"] for e in eintraege]}

    # -- Transportkalkulation ohne Make ------------------------------------

    async def transportkalkulation(self, angebot_id: str, *, als: str = "verkauf",
                                   auswahl: int | None = 0, ziel: datetime | None = None) -> dict:
        """Transportkalkulation eines Angebots so speichern, wie der Dialog sie
        speichert (`useTransportCalculator.saveSelectionToQuote`):
        ``PUT /sales-quotes/{id}`` mit ``transport_calculation_data``,
        ``transport_costs`` und ``transport_provider``.

        Statt des Make-Webhooks liefert `transport_preise` je Kombination
        feste, aus dem Gewicht gerechnete Preise in der Form, die Make
        liefert (``results[{titel, daten: [{anbieter: {land: "12,34"}, …}]}]``,
        Preise als Text mit Komma). Kombinationen bildet dieselbe Regel wie
        Dialog und Automatik (`utils.transport_kombinationen`), also findet
        der Dialog die Ergebnisse ueber ``titel == label`` wieder.

        ``auswahl``: Stelle der Kombination, deren Preis uebernommen wird
        (``None``: keine Auswahl, keine Transportkosten). Bis
        ``max_total_weight`` gewinnt der guenstigere Paketdienst, darueber in
        Deutschland der Paletten-Aufschlag von PM Logistics, im Ausland der
        guenstigste Spediteur des Landes - wie die Auswahl im Dialog.
        """
        import math

        from utils.transport_kombinationen import PAKETVERSAND_VORGABE, kombinationen

        angebot = await self.get(f"/api/sales-quotes/{angebot_id}", als=als)
        kunde = await self.get(f"/api/customers/{angebot['customer_id']}", als=als)
        anschrift = kunde.get("billing_address") or {}
        plz = str(anschrift.get("postal_code") or "")[:2]
        roh = str(anschrift.get("country") or "").strip().lower()
        land = TRANSPORT_LAENDER.get(roh, roh[:2] or "de")
        regeln = (await self.db.business_rules.find_one({}, {"_id": 0, "parcel_shipping": 1})
                  or {}).get("parcel_shipping") or PAKETVERSAND_VORGABE
        combos = kombinationen(angebot.get("items") or [])
        if not combos:
            raise SeedFehler(f"Angebot {angebot_id}: keine Transportkombination (Gewicht fehlt?)")
        ergebnisse = [{"titel": c["label"], "daten": [transport_preise(c["gewicht_kg"], land)]}
                      for c in combos]
        daten = {"plz": plz, "country": land, "combinations": combos, "results": ergebnisse,
                 "calculated_at": (ziel or self.jetzt).isoformat(),
                 "selected_for_quote": list(range(len(combos)))}
        rumpf = {"transport_calculation_data": daten}
        if auswahl is not None:
            combo, preise = combos[auswahl], ergebnisse[auswahl]["daten"][0]
            gewicht = combo["gewicht_kg"]
            wahl: dict = {"express": 0, "expressKey": None, "ndSlot": None, "palette": 0,
                          "paletteKey": None, "palType": None}
            if 0 < gewicht <= float(regeln.get("max_total_weight") or 100):
                pakete = []
                for anbieter in regeln.get("providers") or []:
                    einzeln = _preis_aus_text(preise.get(anbieter["key"]))
                    anzahl = math.ceil(gewicht / float(anbieter.get("max_per_parcel") or 25))
                    pakete.append((anzahl * einzeln, anzahl, anbieter))
                summe, anzahl, anbieter = min(pakete, key=lambda p: p[0])
                wahl.update(basePrice=round(summe, 2), baseName=f"{anbieter['name']} ({anzahl}x)",
                            baseProvider=anbieter["key"], finalPrice=round(summe, 2))
            elif land == "de":
                basis = _preis_aus_text(preise["pm_logitics"]["de"])
                palette = _preis_aus_text(preise["pm_logitics"]["2xeuropalette"])
                wahl.update(basePrice=basis, baseName="PM Logistics DE", baseProvider="pm_logitics",
                            palette=palette, paletteKey="pm_logitics-2xeuropalette",
                            palType="euro", euroCount="2", finalPrice=palette)
            else:
                anbieter, preis = min(((a, _preis_aus_text(w.get(land))) for a, w in preise.items()
                                       if isinstance(w, dict) and w.get(land)), key=lambda p: p[1])
                wahl.update(basePrice=preis, baseName=f"{TRANSPORT_ANBIETER[anbieter]} {land.upper()}",
                            baseProvider=anbieter, finalPrice=preis)
            daten["combo_selections"] = {combo["label"]: wahl}
            rumpf.update(transport_costs=wahl["finalPrice"], transport_provider=wahl["baseName"])
        daten["last_saved_at"] = (ziel or self.jetzt).isoformat()
        antwort = await self.put(f"/api/sales-quotes/{angebot_id}", als=als, json=rumpf)
        if ziel is not None:
            await self.datieren("sales_quotes", angebot_id, ziel, felder=("updated_at",))
        return antwort

    # -- Zeitplan ----------------------------------------------------------

    def schritt(self, ziel: datetime, name: str, ausfuehren: Callable[[], Awaitable[Any]]) -> None:
        """Einen Schritt fuer `zeitplan_ausfuehren` vormerken.

        Die Schritte aller Vorgaenge laufen nach ``ziel`` sortiert, bei
        gleichem Zeitpunkt in der Reihenfolge der Anmeldung - so steigen die
        Belegnummern mit dem Datum.
        """
        self._zeitplan.append(_Schritt(_utc(ziel), len(self._zeitplan), name, ausfuehren))

    async def zeitplan_ausfuehren(self) -> int:
        """Alle vorgemerkten Schritte in zeitlicher Reihenfolge ausfuehren."""
        from utils.liefertermine import deutsche_zeit

        schritte = sorted(self._zeitplan)
        self._zeitplan = []
        for nummer, schritt in enumerate(schritte, 1):
            datum = deutsche_zeit(schritt.ziel).strftime("%d.%m.%Y")
            self.ausgabe(f"  [{nummer}/{len(schritte)}] {datum} {schritt.name}")
            try:
                await schritt.ausfuehren()
            except SeedFehler as fehler:
                raise SeedFehler(f"Schritt '{schritt.name}': {fehler}") from fehler
            except Exception as fehler:  # noqa: BLE001 - jeder Fehler nennt seinen Schritt
                raise SeedFehler(f"Schritt '{schritt.name}': {type(fehler).__name__}: {fehler}") from fehler
        return len(schritte)


def _termine_der_bestellung(bestellung: dict, bestellt_am: datetime, delta: timedelta) -> dict:
    """Versanddatum, Liefertermin und KW einer rueckdatierten Bestellung.

    Automatische Termine rechnet `termine_bei_bestellt` mit dem rueckdatierten
    "Bestellt"-Zeitpunkt neu - dieselbe Regel wie der Endpunkt. Von Hand
    gesetzte wandern um ganze Wochen (Montag bleibt Montag), die KW folgt.
    """
    from utils.liefertermine import als_datum, als_speicherdatum, kw_aus_datum, termine_bei_bestellt

    update = termine_bei_bestellt(bestellung, _utc(bestellt_am))
    wochen = timedelta(days=round(delta.days / 7) * 7)
    if "shipping_date" not in update and bestellung.get("shipping_date"):
        versand = als_datum(bestellung["shipping_date"])
        if versand is not None:
            versand = versand + wochen
            update["shipping_date"] = als_speicherdatum(versand)
            update["delivery_week"], update["delivery_year"] = kw_aus_datum(versand)
            if bestellung.get("delivery_date_auto") is True:
                from utils.liefertermine import liefertermin
                update["delivery_date"] = als_speicherdatum(liefertermin(versand))
    if "delivery_date" not in update and bestellung.get("delivery_date"):
        liefer = als_datum(bestellung["delivery_date"])
        if liefer is not None:
            update["delivery_date"] = als_speicherdatum(liefer + wochen)
    return update
