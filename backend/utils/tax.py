"""Umsatzsteuer-Fälle — eine Wahrheit für Rechnungs-PDF, ZUGFeRD-XML und DATEV.

Bis 2026-08-12 rechnete jede Stelle für sich: das PDF-Template schrieb fest
„zzgl. MwSt (19%)", ``pdf_service`` multiplizierte mit 0.19 und der
E-Rechnungs-Generator setzte ``CategoryCode`` immer auf ``S``. Rechnungen an
MwSt-freie Kunden (Ausfuhr, innergemeinschaftliche Lieferung) wiesen damit
19 % aus — auf dem Papier und in der XML.

Regel (bewusst ohne Automatik, damit nichts stillschweigend umdeklariert wird):

1. ``customer.is_vat_free`` ist **nicht** gesetzt → Inlandsfall mit dem am
   Beleg erfassten Steuersatz (19/7/0).
2. ``customer.is_vat_free`` ist gesetzt → steuerfrei; **welche** Befreiung,
   ergibt sich aus dem Land der Rechnungsanschrift:
   EU-Ausland → innergemeinschaftliche Lieferung (``K``),
   Drittland → Ausfuhrlieferung (``G``), Inland → sonstige Befreiung (``E``).

Ein EU-Kunde mit USt-ID, der nicht als MwSt-frei markiert ist, wird also
weiterhin mit 19 % berechnet — das steht so in seinen Stammdaten. Auffällig
ist es trotzdem, deshalb meldet es ``tax_hints`` als Hinweis.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

# ISO-3166-1 alpha-2 der EU-Mitgliedstaaten (Stand 2026, ohne GB).
EU_COUNTRY_CODES = {
    "AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR", "DE", "GR",
    "HU", "IE", "IT", "LV", "LT", "LU", "MT", "NL", "PL", "PT", "RO", "SK",
    "SI", "ES", "SE",
}

# EN 16931 / UNTDID 5305 — Umsatzsteuer-Kategorien, die hier vorkommen können.
CATEGORY_STANDARD = "S"          # Regelsatz
CATEGORY_INTRA_COMMUNITY = "K"   # steuerfreie innergemeinschaftliche Lieferung
CATEGORY_EXPORT = "G"            # steuerfreie Ausfuhrlieferung
CATEGORY_EXEMPT = "E"            # sonstige Steuerbefreiung
CATEGORY_ZERO = "Z"              # Nullsatz


@dataclass(frozen=True)
class TaxCase:
    """Steuerliche Einordnung einer Position bzw. eines Belegs."""

    rate: float
    category_code: str
    #: Schlüssel für die Kontenzuordnung im DATEV-Export
    datev_key: str
    #: Beschriftung der Steuerzeile im PDF
    label: str
    #: Begründung der Steuerbefreiung (EN 16931 BT-120), None im Regelfall
    exemption_reason: str | None = None
    #: Code aus der VATEX-Liste (EN 16931 BT-121)
    exemption_reason_code: str | None = None

    @property
    def is_exempt(self) -> bool:
        return self.category_code != CATEGORY_STANDARD


@dataclass
class TaxGroup:
    """Alle Positionen eines Steuerfalls, zusammengefasst für Ausweis und Buchung."""

    case: TaxCase
    basis: float = 0.0
    tax_amount: float = field(default=0.0)

    def add(self, net: float) -> None:
        self.basis = round(self.basis + float(net or 0), 2)
        self.tax_amount = round(self.basis * self.case.rate / 100, 2)


def country_code(value: Any) -> str | None:
    """ISO-2-Code aus einem Länderfeld. ``None``, wenn nicht auflösbar."""
    if not value:
        return None
    raw = str(value).strip()
    if len(raw) == 2 and raw.isalpha():
        return raw.upper()
    return _COUNTRY_NAMES.get(raw.lower())


def customer_country_code(customer: dict | None) -> str | None:
    """Land der Rechnungsanschrift eines Kunden."""
    if not customer:
        return None
    billing = customer.get("billing_address") or {}
    return country_code(
        customer.get("country_code")
        or customer.get("country")
        or billing.get("country")
    )


def resolve_tax_case(tax_rate: Any, customer: dict | None, seller_country: str = "DE") -> TaxCase:
    """Steuerfall einer Position. Siehe Modul-Docstring für die Regel."""
    try:
        rate = float(tax_rate if tax_rate is not None else 19)
    except (TypeError, ValueError):
        rate = 19.0

    if not (customer or {}).get("is_vat_free"):
        if rate > 0:
            return TaxCase(
                rate=rate,
                category_code=CATEGORY_STANDARD,
                datev_key=f"domestic_{rate:g}".replace(".", "_"),
                label=f"zzgl. MwSt ({rate:g}%)",
            )
        return TaxCase(
            rate=0.0,
            category_code=CATEGORY_EXEMPT,
            datev_key="exempt",
            label="ohne MwSt",
            exemption_reason="Steuerfreier Umsatz",
        )

    land = customer_country_code(customer)
    if land and land != seller_country and land in EU_COUNTRY_CODES:
        return TaxCase(
            rate=0.0,
            category_code=CATEGORY_INTRA_COMMUNITY,
            datev_key="intra_community",
            label="Steuerfreie innergemeinschaftliche Lieferung",
            exemption_reason="Steuerfreie innergemeinschaftliche Lieferung (§ 4 Nr. 1b UStG)",
            exemption_reason_code="VATEX-EU-IC",
        )
    if land and land not in EU_COUNTRY_CODES:
        return TaxCase(
            rate=0.0,
            category_code=CATEGORY_EXPORT,
            datev_key="export",
            label="Steuerfreie Ausfuhrlieferung",
            exemption_reason="Steuerfreie Ausfuhrlieferung (§ 4 Nr. 1a UStG)",
            exemption_reason_code="VATEX-EU-G",
        )
    return TaxCase(
        rate=0.0,
        category_code=CATEGORY_EXEMPT,
        datev_key="exempt",
        label="ohne MwSt",
        exemption_reason="Steuerfreier Umsatz",
    )


def build_tax_groups(lines: list, customer: dict | None, seller_country: str = "DE") -> list:
    """Positionen zu Steuergruppen bündeln.

    ``lines`` sind Dicts mit ``net`` (Nettobetrag) und optional ``tax_rate``.
    Klischeekosten müssen als eigene Zeile mit dem Satz ihrer Position
    übergeben werden — sie zählen zum steuerpflichtigen Umsatz.
    Rückgabe: Gruppen in der Reihenfolge ihres ersten Auftretens.
    """
    groups: list[TaxGroup] = []
    index: dict[tuple, TaxGroup] = {}
    for line in lines or []:
        case = resolve_tax_case(line.get("tax_rate"), customer, seller_country)
        key = (case.category_code, case.rate)
        group = index.get(key)
        if group is None:
            group = TaxGroup(case=case)
            index[key] = group
            groups.append(group)
        group.add(line.get("net"))
    return groups


def totals_from_groups(groups: list) -> tuple:
    """(netto, steuer, brutto) über alle Gruppen."""
    net = round(sum(g.basis for g in groups), 2)
    tax = round(sum(g.tax_amount for g in groups), 2)
    return net, tax, round(net + tax, 2)


def document_totals(items: list, customer: dict | None, multipliers: dict = None,
                    seller_country: str = "DE", transport_costs=0) -> tuple:
    """Summen eines Belegs: ``(netto, steuer, brutto, gruppen)``.

    **Inklusive Klischeekosten und Fracht** — beide sind Teil des Nettoumsatzes
    und stehen im PDF als eigene Zeile. Wer sie hier ausließe, zeigte in der
    Liste einen anderen Betrag als auf dem Papier und buchte einen anderen nach
    DATEV.

    ``transport_costs`` ist ein Belegfeld und kommt deshalb als Parameter. Die
    Aufteilung auf die Steuersätze macht ``pricing.transport_lines``.
    """
    from .pricing import document_lines

    lines = document_lines(items, multipliers, transport_costs)
    groups = build_tax_groups(
        [{"net": ln["net"], "tax_rate": ln["tax_rate"]} for ln in lines],
        customer, seller_country,
    )
    net, tax, gross = totals_from_groups(groups)
    return net, tax, gross, groups


def tax_hints(items: list, customer: dict | None, seller_country: str = "DE") -> list:
    """Auffälligkeiten, die niemand stillschweigend übergehen sollte.

    Kein Fehler — die Beträge bleiben, wie sie erfasst wurden. Der Text landet
    in der E-Rechnungs-Validierung und in der DATEV-Vorschau.
    """
    hints: list[str] = []
    if not customer:
        return hints

    land = customer_country_code(customer)
    is_free = bool(customer.get("is_vat_free"))
    has_vat_id = bool(customer.get("vat_id"))
    rates = {float(i.get("tax_rate") or 0) for i in (items or [])}

    if is_free and land and land != seller_country and land in EU_COUNTRY_CODES and not has_vat_id:
        hints.append(
            "Innergemeinschaftliche Lieferung ohne USt-ID des Kunden — "
            "die Steuerbefreiung ist ohne sie nicht nachweisbar."
        )
    if is_free and any(r > 0 for r in rates):
        hints.append(
            "Der Kunde ist als MwSt-frei geführt, an der Rechnung stehen aber "
            "Positionen mit Steuersatz — ausgewiesen wird steuerfrei."
        )
    if not is_free and has_vat_id and land and land != seller_country and land in EU_COUNTRY_CODES:
        hints.append(
            f"Kunde sitzt in {land} und hat eine USt-ID, ist aber nicht als "
            "MwSt-frei markiert — es wird Umsatzsteuer berechnet."
        )
    if not land:
        hints.append("Land der Rechnungsanschrift fehlt oder ist unbekannt — Steuerfall nicht sicher bestimmbar.")
    return hints


# Namen → ISO-2. Bewusst großzügig (deutsch, englisch, Landessprache), weil die
# Adressen als Freitext gepflegt werden. Unbekanntes ergibt None statt „DE“:
# ein stillschweigend auf Deutschland geratenes Drittland kippt die
# Steuerbefreiung.
_COUNTRY_NAMES = {
    "deutschland": "DE", "germany": "DE", "brd": "DE",
    "österreich": "AT", "oesterreich": "AT", "austria": "AT",
    "schweiz": "CH", "switzerland": "CH", "suisse": "CH",
    "belgien": "BE", "belgium": "BE", "belgique": "BE",
    "bulgarien": "BG", "bulgaria": "BG",
    "dänemark": "DK", "daenemark": "DK", "denmark": "DK",
    "estland": "EE", "estonia": "EE",
    "finnland": "FI", "finland": "FI",
    "frankreich": "FR", "france": "FR",
    "griechenland": "GR", "greece": "GR",
    "irland": "IE", "ireland": "IE",
    "italien": "IT", "italy": "IT", "italia": "IT",
    "kroatien": "HR", "croatia": "HR",
    "lettland": "LV", "latvia": "LV",
    "litauen": "LT", "lithuania": "LT",
    "luxemburg": "LU", "luxembourg": "LU",
    "malta": "MT",
    "niederlande": "NL", "netherlands": "NL", "holland": "NL", "nederland": "NL",
    "polen": "PL", "poland": "PL", "polska": "PL",
    "portugal": "PT",
    "rumänien": "RO", "rumaenien": "RO", "romania": "RO",
    "schweden": "SE", "sweden": "SE",
    "slowakei": "SK", "slovakia": "SK",
    "slowenien": "SI", "slovenia": "SI",
    "spanien": "ES", "spain": "ES", "españa": "ES",
    "tschechien": "CZ", "czech republic": "CZ", "czechia": "CZ",
    "ungarn": "HU", "hungary": "HU",
    "zypern": "CY", "cyprus": "CY",
    # Häufige Drittländer
    "türkei": "TR", "tuerkei": "TR", "turkey": "TR", "türkiye": "TR", "turkiye": "TR",
    "vereinigtes königreich": "GB", "grossbritannien": "GB", "großbritannien": "GB",
    "united kingdom": "GB", "england": "GB", "uk": "GB",
    "norwegen": "NO", "norway": "NO",
    "usa": "US", "vereinigte staaten": "US", "united states": "US",
    "china": "CN", "volksrepublik china": "CN",
    "indien": "IN", "india": "IN",
    "serbien": "RS", "serbia": "RS",
    "bosnien und herzegowina": "BA", "bosnien": "BA",
    "ukraine": "UA",
    "russland": "RU", "russia": "RU",
}
