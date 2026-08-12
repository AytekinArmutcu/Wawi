"""DATEV-Export: Buchungsstapel (EXTF) und Debitorenliste.

Reine Erzeugung ohne Datenbank — was aus Mongo kommt, liefert
``routes/helpers/datev.py``, was gebucht wird, entscheidet ``routes/datev.py``.
So lässt sich der heikle Teil (Feldreihenfolge, Vorzeichen, Kodierung) ohne
laufende API prüfen.

Format: **DATEV-Format 7.0**, Kennzeichen ``EXTF``, Formatkategorie 21
(Buchungsstapel), Formatversion 13. Semikolon als Trenner, CRLF als
Zeilenende, Textfelder in Anführungszeichen, Beträge mit Dezimalkomma,
Kodierung **Windows-1252** (DATEV liest kein UTF-8 in diesem Format).

> Die Spaltenliste unten muss beim ersten Import einmal gegen die Vorgabe des
> Steuerberaters gehalten werden. Sie steht bewusst an genau einer Stelle,
> damit eine Korrektur eine Zeile ist.
"""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass, field
from datetime import datetime

DELIMITER = ";"
LINE_END = "\r\n"
ENCODING = "cp1252"

#: Buchungsstapel, Formatversion 13 — 125 Spalten in dieser Reihenfolge.
BOOKING_COLUMNS = [
    "Umsatz (ohne Soll/Haben-Kz)", "Soll/Haben-Kennzeichen", "WKZ Umsatz", "Kurs",
    "Basis-Umsatz", "WKZ Basis-Umsatz", "Konto", "Gegenkonto (ohne BU-Schlüssel)",
    "BU-Schlüssel", "Belegdatum", "Belegfeld 1", "Belegfeld 2", "Skonto", "Buchungstext",
    "Postensperre", "Diverse Adressnummer", "Geschäftspartnerbank", "Sachverhalt",
    "Zinssperre", "Beleglink",
    *[f"Beleginfo - Art {i}" if j == 0 else f"Beleginfo - Inhalt {i}"
      for i in range(1, 9) for j in range(2)],
    "KOST1 - Kostenstelle", "KOST2 - Kostenstelle", "KOST-Menge",
    "EU-Land u. UStID (Bestimmung)", "EU-Steuersatz (Bestimmung)",
    "Abw. Versteuerungsart", "Sachverhalt L+L", "Funktionsergänzung L+L",
    "BU 49 Hauptfunktionstyp", "BU 49 Hauptfunktionsnummer", "BU 49 Funktionsergänzung",
    *[f"Zusatzinformation - Art {i}" if j == 0 else f"Zusatzinformation- Inhalt {i}"
      for i in range(1, 21) for j in range(2)],
    "Stück", "Gewicht", "Zahlweise", "Forderungsart", "Veranlagungsjahr",
    "Zugeordnete Fälligkeit", "Skontotyp", "Auftragsnummer", "Buchungstyp",
    "USt-Schlüssel (Anzahlungen)", "EU-Land (Anzahlungen)",
    "Sachverhalt L+L (Anzahlungen)", "EU-Steuersatz (Anzahlungen)",
    "Erlöskonto (Anzahlungen)", "Herkunft-Kz", "Buchungs GUID", "KOST-Datum",
    "SEPA-Mandatsreferenz", "Skontosperre", "Gesellschaftername", "Beteiligtennummer",
    "Identifikationsnummer", "Zeichnernummer", "Postensperre bis",
    "Bezeichnung SoBil-Sachverhalt", "Kennzeichen SoBil-Buchung", "Festschreibung",
    "Leistungsdatum", "Datum Zuord. Steuerperiode", "Fälligkeit", "Generalumkehr (GU)",
    "Steuersatz", "Land", "Abrechnungsreferenz", "BVV-Position",
    "EU-Land u. UStID (Ursprung)", "EU-Steuersatz (Ursprung)", "Abw. Skontokonto",
]

#: Spaltenindex (0-basiert) der Felder, die wir tatsächlich füllen.
COL = {name: i for i, name in enumerate(BOOKING_COLUMNS)}

#: Debitorenliste — bewusst **kein** EXTF-Stammdatenstapel (dessen 243 Spalten
#: müssten exakt getroffen werden), sondern eine sprechende Liste zum Anlegen
#: bzw. Abgleichen der Konten.
DEBITOR_COLUMNS = [
    "Konto", "Name", "Kundennummer", "Straße", "PLZ", "Ort", "Land", "EU-Land",
    "USt-IdNr.", "Zahlungsbedingung", "E-Mail Rechnung", "MwSt-frei",
]


@dataclass
class Booking:
    """Eine Buchungszeile."""

    amount: float                 # Bruttobetrag, immer positiv
    debit_credit: str             # "S" oder "H"
    account: str                  # Konto
    contra_account: str           # Gegenkonto
    document_date: datetime
    document_field_1: str         # Belegnummer
    booking_text: str
    due_date: datetime | None = None
    eu_country_vat_id: str = ""   # bei innergemeinschaftlicher Lieferung
    tax_rate: float = 0.0
    performance_date: datetime | None = None
    order_number: str = ""
    document_type: str = ""       # nur für die Vorschau, nicht für DATEV
    source_id: str = ""           # Beleg-ID, für die Exportmarkierung
    source_partner_id: str = ""   # Kunde/Lieferant, für die Kontenvergabe
    warnings: list = field(default_factory=list)


@dataclass
class ExportResult:
    bookings: list = field(default_factory=list)
    warnings: list = field(default_factory=list)


# ---------------------------------------------------------------------------
# Formatierung
# ---------------------------------------------------------------------------

def _amount(value: float) -> str:
    """Betrag mit Dezimalkomma, ohne Tausenderpunkt, immer positiv."""
    return f"{abs(round(float(value or 0), 2)):.2f}".replace(".", ",")


def _ddmm(value: datetime) -> str:
    """Belegdatum als TTMM — das Jahr steckt im Kopf des Stapels."""
    return value.strftime("%d%m")


def _ddmmyyyy(value: datetime | None) -> str:
    return value.strftime("%d%m%Y") if value else ""


def to_cp1252(text: str) -> str:
    """Text auf Windows-1252 bringen.

    Zeichen außerhalb (z. B. das türkische ``Ş``) werden zerlegt und ohne
    diakritisches Zeichen geschrieben — ``Ş`` wird ``S``. Besser ein leicht
    vereinfachter Name als ein Fragezeichen in der Buchhaltung.
    """
    if not text:
        return ""
    try:
        text.encode(ENCODING)
        return text
    except UnicodeEncodeError:
        pass
    out = []
    for char in text:
        try:
            char.encode(ENCODING)
            out.append(char)
        except UnicodeEncodeError:
            stripped = "".join(
                c for c in unicodedata.normalize("NFKD", char)
                if not unicodedata.combining(c)
            )
            try:
                stripped.encode(ENCODING)
                out.append(stripped)
            except UnicodeEncodeError:
                out.append("?")
    return "".join(out)


class RawValue(str):
    """Wert ohne Anführungszeichen — Beträge und Kennzeichen sind für DATEV Zahlen."""


def _csv_line(values: list) -> str:
    """Eine Zeile. Texte in Anführungszeichen, Zahlen und ``RawValue`` roh."""
    parts = []
    for value in values:
        if value is None:
            parts.append("")
        elif isinstance(value, RawValue):
            parts.append(str(value))
        elif isinstance(value, (int, float)):
            parts.append(str(value))
        else:
            text = to_cp1252(str(value)).replace('"', "''")
            parts.append(f'"{text}"' if text != "" else "")
    return DELIMITER.join(parts)


# ---------------------------------------------------------------------------
# Buchungsstapel
# ---------------------------------------------------------------------------

def build_header(config: dict, date_from: datetime, date_to: datetime, count: int) -> str:
    """Kopfzeile des Buchungsstapels (Zeile 1)."""
    now = datetime.now().strftime("%Y%m%d%H%M%S") + "000"
    year = date_from.year
    fy_start = str(config.get("fiscal_year_start") or "0101")
    fiscal_year_start = f"{year}{fy_start[2:4]}{fy_start[0:2]}" if len(fy_start) == 4 else f"{year}0101"

    # Datums-, Nummern- und Kennzeichenfelder erwartet DATEV als Zahlen, also
    # ohne Anführungszeichen — deshalb RawValue statt String.
    values = [
        "EXTF", 700, 21, "Buchungsstapel", 13, RawValue(now), "", "RE",
        to_cp1252(str(config.get("label") or "Business Central")), "",
        RawValue(str(config.get("consultant_number") or "")),
        RawValue(str(config.get("client_number") or "")),
        RawValue(fiscal_year_start), int(config.get("account_length") or 4),
        RawValue(date_from.strftime("%Y%m%d")), RawValue(date_to.strftime("%Y%m%d")),
        f"Buchungsstapel {date_from.strftime('%d.%m.%Y')}-{date_to.strftime('%d.%m.%Y')} ({count} Buchungen)",
        "", 1, 0, 1 if config.get("fixate") else 0, "EUR",
        "", "", "", "",
        RawValue(str(config.get("chart_of_accounts") or "SKR03").upper().replace("SKR", "")),
        "", "", "", "",
    ]
    return _csv_line(values)


def booking_row(booking: Booking, config: dict) -> str:
    """Eine Buchung als CSV-Zeile mit allen 125 Spalten."""
    row = [""] * len(BOOKING_COLUMNS)
    row[COL["Umsatz (ohne Soll/Haben-Kz)"]] = _amount(booking.amount)
    row[COL["Soll/Haben-Kennzeichen"]] = booking.debit_credit
    row[COL["WKZ Umsatz"]] = "EUR"
    row[COL["Konto"]] = booking.account
    row[COL["Gegenkonto (ohne BU-Schlüssel)"]] = booking.contra_account
    row[COL["Belegdatum"]] = RawValue(_ddmm(booking.document_date))
    row[COL["Belegfeld 1"]] = booking.document_field_1[:36]
    row[COL["Buchungstext"]] = booking.booking_text[:60]
    if booking.eu_country_vat_id:
        row[COL["EU-Land u. UStID (Bestimmung)"]] = booking.eu_country_vat_id
    if booking.order_number:
        row[COL["Auftragsnummer"]] = booking.order_number[:30]
    if booking.due_date:
        row[COL["Fälligkeit"]] = RawValue(_ddmmyyyy(booking.due_date))
    if booking.performance_date:
        row[COL["Leistungsdatum"]] = RawValue(_ddmmyyyy(booking.performance_date))
    # Betrag und Festschreibung sind für DATEV Zahlen — ohne Anführungszeichen.
    row[COL["Umsatz (ohne Soll/Haben-Kz)"]] = RawValue(_amount(booking.amount))
    row[COL["Festschreibung"]] = RawValue("1" if config.get("fixate") else "0")
    return _csv_line(row)


def build_buchungsstapel(bookings: list, config: dict,
                         date_from: datetime, date_to: datetime) -> bytes:
    """Vollständige EXTF-Datei als Bytes (Windows-1252)."""
    lines = [
        build_header(config, date_from, date_to, len(bookings)),
        _csv_line(BOOKING_COLUMNS),
    ]
    lines.extend(booking_row(b, config) for b in bookings)
    return (LINE_END.join(lines) + LINE_END).encode(ENCODING, errors="replace")


def build_debitor_list(rows: list) -> bytes:
    """Debitorenliste als CSV (Semikolon, Windows-1252)."""
    lines = [_csv_line(DEBITOR_COLUMNS)]
    lines.extend(_csv_line([r.get(c, "") for c in DEBITOR_COLUMNS]) for r in rows)
    return (LINE_END.join(lines) + LINE_END).encode(ENCODING, errors="replace")
