"""
Business-rule helpers: payment terms, skonto and commission math.
"""
from datetime import datetime, timedelta

from models import PaymentTerms, CommissionType


#: Zahlungsziel in Tagen je Zahlungsbedingung. Eine Stelle fuer die
#: Faelligkeit der Rechnung (`calculate_due_date`) und den Text "Zahlungsart"
#: auf der Auftragsbestaetigung (`zahlungsart_text`, CLAUDE.md 5.5h).
ZAHLUNGSZIEL_TAGE = {
    PaymentTerms.IMMEDIATE: 0,
    PaymentTerms.NET_7: 7,
    PaymentTerms.NET_14: 14,
    PaymentTerms.NET_30: 30,
    PaymentTerms.NET_60: 60,
}


def calculate_due_date(payment_terms: PaymentTerms, invoice_date: datetime) -> datetime:
    return invoice_date + timedelta(days=ZAHLUNGSZIEL_TAGE.get(payment_terms, 30))


def get_skonto_config(payment_terms: PaymentTerms) -> dict:
    """Skonto-Konfiguration basierend auf Zahlungsbedingungen.
    Standard: 14 Tage 2% Skonto bei net_30 und net_60.
    """
    skonto_map = {
        PaymentTerms.NET_30: {"skonto_days": 14, "skonto_percentage": 2.0},
        PaymentTerms.NET_60: {"skonto_days": 14, "skonto_percentage": 2.0},
    }
    return skonto_map.get(payment_terms, {"skonto_days": None, "skonto_percentage": None})


#: "Zahlungsart" auf der Auftragsbestaetigung je Sprache (CLAUDE.md 5.5h):
#: mit Skonto, ohne Skonto, sofort faellig, Vorkasse.
ZAHLUNGSART_TEXTE = {
    "de": {"skonto": "{s} Tage {p}% Skonto, {n} Tage ohne Abzug",
           "netto": "{n} Tage ohne Abzug", "sofort": "sofort ohne Abzug",
           "vorkasse": "Vorkasse"},
    "en": {"skonto": "{s} days {p}% cash discount, {n} days net",
           "netto": "{n} days net", "sofort": "due immediately, net",
           "vorkasse": "Payment in advance"},
    "tr": {"skonto": "{s} gün içinde %{p} iskonto, {n} gün içinde iskontosuz",
           "netto": "{n} gün içinde iskontosuz", "sofort": "peşin, iskontosuz",
           "vorkasse": "Peşin ödeme"},
}

#: Schluessel bzw. Texte, unter denen ein Beleg "Vorkasse" fuehrt.
#: `PaymentTerms` kennt (Stand 2026-10-21) **keinen** solchen Wert; am Beleg
#: (`payment_terms` ist dort freier Text) kommen sie vor - "prepaid" aus der
#: Laufzettel-Vorbelegung, "Vorkasse" als Freitext.
VORKASSE_SCHLUESSEL = frozenset({"prepaid", "prepayment", "vorkasse"})


def zahlungsart_text(payment_terms, sprache: str = "de", vorkasse: bool = False) -> str:
    """"14 Tage 2,0% Skonto, 30 Tage ohne Abzug" aus einer Zahlungsbedingung.

    Zahlungsziel aus `ZAHLUNGSZIEL_TAGE`, Skonto aus `get_skonto_config` -
    dieselben Quellen, aus denen `create_invoice` Faelligkeit und Skontofrist
    der Rechnung setzt. **Vorkasse** (``vorkasse=True``, etwa `is_vorkasse` an
    der AB, oder ein Wert aus `VORKASSE_SCHLUESSEL`) heisst "Vorkasse", ohne
    Skonto-Text. Ein Wert, der keine bekannte Zahlungsbedingung ist (freier
    Text eines Altbelegs), kommt unveraendert zurueck; leer bleibt leer.
    """
    texte = ZAHLUNGSART_TEXTE.get(sprache) or ZAHLUNGSART_TEXTE["de"]
    roh = getattr(payment_terms, "value", payment_terms)
    text = "" if roh is None else str(roh).strip()
    if vorkasse or text.lower() in VORKASSE_SCHLUESSEL:
        return texte["vorkasse"]
    if not text:
        return ""
    try:
        bedingung = PaymentTerms(text)
    except ValueError:
        return text
    tage = ZAHLUNGSZIEL_TAGE.get(bedingung, 30)
    if not tage:
        return texte["sofort"]
    skonto = get_skonto_config(bedingung)
    if skonto.get("skonto_days") and skonto.get("skonto_percentage"):
        prozent = f"{float(skonto['skonto_percentage']):.1f}"
        if sprache != "en":
            prozent = prozent.replace(".", ",")
        return texte["skonto"].format(s=skonto["skonto_days"], p=prozent, n=tage)
    return texte["netto"].format(n=tage)


def calculate_commission(invoice_amount: float, commission_rate: float, commission_type: CommissionType) -> float:
    if commission_type == CommissionType.PERCENTAGE:
        return invoice_amount * (commission_rate / 100)
    if commission_type == CommissionType.FIXED_AMOUNT:
        return commission_rate
    return 0.0
