"""
Die Stammdaten der Demo: Firma, Produkteinstellungen, Geschaeftsregeln,
Demo-Mitarbeiter, Handelsvertreter, Lieferanten, Kunden, Produkt-Templates,
Produkte und Lagerware.

Alles entsteht ueber die Endpunkte (`Motor.post` & Co.), also mit
Kundennummern aus dem Zaehler, Pruefung der Eingabemodelle und Rechten der
Zugaenge. Einzige Direktaufrufe:

* ``ensure_warehouse_customer`` - der Lager-Kunde legt sich im Betrieb beim
  Start selbst an (`server.startup_event`); laeuft das Skript auf einer
  Datenbank, auf der das Backend nie lief, fehlte er sonst.
* Rueckdatierung der Stammsaetze (`Motor.datieren`), damit Kunden und
  Produkte aelter sind als die Vorgaenge.

**Nur Fehlendes** bei den Einstellungen: Firmendaten nur, wenn keine
gepflegt sind (die Vorgabe "Mein Unternehmen", die `GET /company-settings`
selbst anlegt, zaehlt als keine). Produkteinstellungen: je Liste nur die
Optionen, deren Schluessel fehlt - vorhandene bleiben, wie sie sind.
Geschaeftsregeln: nur Bloecke, die es noch nicht gibt.

**Zugaenge.** Vier Demo-Mitarbeiter. Mit Passwort werden sie aktiv angelegt;
ohne (DB-Reset ohne ``DEMO_PASSWORD``) mit einem zufaelligen, nirgends
ausgegebenen Passwort angelegt, fuer die Vorgaenge benutzt und am Ende
**deaktiviert** - die Belege tragen trotzdem ihren Namen, Durchwahl und
Signatur (Kopfblock der PDFs, §5.5i). Ein Admin aktiviert sie bei Bedarf
unter Einstellungen -> Mitarbeiter und setzt dort ein Passwort. Gibt es einen
Zugang schon (Reset laesst `users` stehen), bleibt er unveraendert; war er
deaktiviert, wird er fuer die Dauer des Laufs aktiviert und danach wieder
deaktiviert.
"""
from __future__ import annotations

import secrets
from datetime import timedelta

from .motor import Motor, SeedFehler

#: Die Domain der Demo-Firma. Alle Adressen der Demo liegen unter `.example`
#: oder `example.com` (RFC 2606) - dort kommt nie Post an.
FIRMEN_DOMAIN = "muster-folien.example"

FIRMA = {
    "company_name": "Muster Folien",
    "legal_form": "GmbH",
    "brand_name": "Muster Folien",
    "street": "Hafenstraße 12",
    "postal_code": "23552",
    "city": "Lübeck",
    "country": "Deutschland",
    "phone": "+49 451 98765-0",
    "fax": "+49 451 98765-99",
    "email": f"info@{FIRMEN_DOMAIN}",
    "invoice_email": f"rechnung@{FIRMEN_DOMAIN}",
    "website": f"www.{FIRMEN_DOMAIN}",
    "terms_url": f"www.{FIRMEN_DOMAIN}/agb",
    "managing_director": "Henrik Mustermann",
    # Platzhalter, mit denen die E-Rechnung gueltig ist (§5.6): eine
    # USt-IdNr. im deutschen Format und die Beispiel-IBAN mit gueltiger
    # Pruefziffer. Echt ist keins davon.
    "tax_number": "22/123/45678",
    "vat_id": "DE123456789",
    "tax_office": "Finanzamt Lübeck",
    "bank_name": "Musterbank Lübeck",
    "iban": "DE89370400440532013000",
    "bic": "MUSTDE2LXXX",
    "commercial_register": "Amtsgericht Lübeck",
    "commercial_register_number": "HRB 12345 HL",
}

#: Woran die Vorgabe zu erkennen ist, die `GET /company-settings` anlegt,
#: wenn nichts gepflegt ist - sie zaehlt als "keine Firmendaten".
FIRMEN_VORGABE = {"company_name": "Mein Unternehmen", "street": "Musterstraße 1",
                  "postal_code": "12345"}


def _option(value, label, en, tr, **extra):
    return {"value": value, "label": label, "translations": {"en": en, "tr": tr},
            "is_active": True, **extra}


#: Produkteinstellungen der Demo (Schluessel, Wort, Uebersetzungen).
PRODUKTEINSTELLUNGEN = {
    "material_types": [
        _option("ldpe", "LDPE", "LDPE", "LDPE", density=0.923),
        _option("hdpe", "HDPE", "HDPE", "HDPE", density=0.94),
        _option("mdpe", "MDPE", "MDPE", "MDPE", density=0.95),
        _option("pe_recycled", "Recycling-PE", "Recycled PE", "Geri dönüşüm PE", density=0.923),
        _option("pp", "PP", "PP", "PP", density=0.91),
        _option("opp", "OPP", "OPP", "OPP", density=0.91),
        _option("cpp", "CPP", "CPP", "CPP", density=0.91),
        _option("pet", "PET", "PET", "PET", density=1.4),
        _option("paper", "Kraftpapier", "Kraft paper", "Kraft kağıt", density=1.0),
    ],
    "material_look_options": [
        _option("transparent", "transparent", "transparent", "şeffaf"),
        _option("weiss_opak", "weiß opak", "white opaque", "opak beyaz"),
        _option("schwarz_opak", "schwarz opak", "black opaque", "opak siyah"),
        _option("matt", "matt", "matt", "mat"),
    ],
    "print_sides_options": [
        _option("one_sided", "einseitig", "one side", "tek yüz"),
        _option("two_sided", "beidseitig", "both sides", "çift yüz"),
    ],
    # Klischees fallen je Farbe an (§5.4) - der Faktor ist die Farbanzahl.
    "color_count_options": [
        _option("1", "1-farbig", "1 colour", "1 renk", cliche_multiplier=1),
        _option("2", "2-farbig", "2 colours", "2 renk", cliche_multiplier=2),
        _option("3", "3-farbig", "3 colours", "3 renk", cliche_multiplier=3),
        _option("4", "4-farbig", "4 colours", "4 renk", cliche_multiplier=4),
        _option("6", "6-farbig", "6 colours", "6 renk", cliche_multiplier=6),
    ],
    "print_motif_options": [
        _option("logo", "Logo", "logo", "logo"),
        _option("schriftzug", "Schriftzug", "lettering", "yazı"),
        _option("vollflaechig", "vollflächig", "full surface", "tam yüzey"),
        _option("barcode", "Barcode", "barcode", "barkod"),
    ],
}

#: Bloecke der Geschaeftsregeln, die die Demo braucht - gespiegelt aus der
#: Vorbelegung des Formulars (`settings/BusinessRulesPage.js`). Gesetzt wird
#: nur ein Block, den es noch nicht gibt.
GESCHAEFTSREGELN = {
    "weight_calculation": {
        "enabled": True,
        "material_densities": [
            {"material": "cpp", "density": 0.91, "label": "CPP"},
            {"material": "opp", "density": 0.91, "label": "OPP"},
            {"material": "ldpe", "density": 0.923, "label": "LDPE"},
            {"material": "pe_recycled", "density": 0.923, "label": "Recyceltes PE"},
            {"material": "mdpe", "density": 0.95, "label": "MDPE"},
            {"material": "hdpe", "density": 0.94, "label": "HDPE"},
            {"material": "paper", "density": 1.0, "label": "Kraftpapier"},
            {"material": "pet", "density": 1.4, "label": "PET"},
            {"material": "pp", "density": 0.91, "label": "PP"},
        ],
        "formulas": [
            {"id": "beutel", "name": "Beutel (Standard)",
             "formula": "(Breite + Seitentasche + Falten) x ((Länge + Header + Bodenfalte) x 2 + Klappe)",
             "unit": "kg/1000 Stk", "product_types": []},
            {"id": "pro_1000m", "name": "Pro 1.000 Meter", "formula": "Breite x 1.000",
             "unit": "kg/1000 m", "product_types": []},
            {"id": "flach", "name": "Flach (Breite x Länge)", "formula": "Breite x Länge",
             "unit": "kg/1000 Stk", "product_types": []},
        ],
        "length_adjustments": [
            {"id": "opp_header", "name": "Längenzuschlag OPP/CPP", "add_mm": 3,
             "materials": ["opp", "cpp"], "product_types": ["headerbeutel"]},
        ],
    },
    "parcel_shipping": {
        "enabled": True, "max_total_weight": 100, "free_shipping_threshold": 900,
        "transport_min_threshold": 0,
        "providers": [{"name": "DPD", "key": "dpd_1paket", "max_per_parcel": 25},
                      {"name": "UPS", "key": "ups_1paket", "max_per_parcel": 25}],
    },
    "cliche_cost_rounding": {
        "enabled": True, "apply_on_conversion": True,
        "ranges": [{"from": 0, "to": 99, "round_to": 100},
                   {"from": 100, "to": 149, "round_to": 150},
                   {"from": 150, "to": 199, "round_to": 200},
                   {"from": 200, "to": 249, "round_to": 250},
                   {"from": 250, "to": 299, "round_to": 300}],
    },
    "unit_settings": {"weight_storage_unit": "g", "weight_display_unit": "kg",
                      "dimension_unit": "mm"},
}


# ---------------------------------------------------------------------------
# Zugaenge
# ---------------------------------------------------------------------------

#: Handlungen je Modul: v(iew), c(reate), e(dit), d(elete).
_HANDLUNG = {"v": "view", "c": "create", "e": "edit", "d": "delete"}


def rechte(**module: str) -> dict:
    """``rechte(sales="vced", stock="ve")`` -> vollstaendiges Rechteobjekt."""
    from models import UserPermissions

    alle = {name: False for name in UserPermissions.model_fields}
    for modul, kuerzel in module.items():
        for k in kuerzel:
            flag = f"can_{_HANDLUNG[k]}_{modul}"
            if flag not in alle:
                raise SeedFehler(f"Unbekanntes Recht: {flag}")
            alle[flag] = True
    return alle


def _signatur(name, funktion, durchwahl, adresse):
    return (f"{name}\n{funktion}\nMuster Folien GmbH · Hafenstraße 12 · 23552 Lübeck\n"
            f"Tel. {durchwahl} · {adresse}")


ZUGAENGE = [
    {"schluessel": "verkauf", "email": f"s.krueger@{FIRMEN_DOMAIN}",
     "first_name": "Sabine", "last_name": "Krüger", "salutation": "frau",
     "phone": "+49 451 98765-21", "job_title": "Verkauf / Sales",
     "rechte": rechte(sales="vced", master_data="vce", purchase="v", stock="v",
                      logistics="v")},
    {"schluessel": "einkauf", "email": f"m.demir@{FIRMEN_DOMAIN}",
     "first_name": "Murat", "last_name": "Demir", "salutation": "herr",
     "phone": "+49 451 98765-31", "job_title": "Einkauf / Purchasing",
     "rechte": rechte(purchase="vced", sales="v", master_data="vce", stock="ve",
                      logistics="v")},
    {"schluessel": "lager", "email": f"j.petersen@{FIRMEN_DOMAIN}",
     "first_name": "Jan", "last_name": "Petersen", "salutation": "herr",
     "phone": "+49 451 98765-41", "job_title": "Lager & Logistik",
     # Muster buchen haengt am Modul Stammdaten (samples.py, §5.5b).
     "rechte": rechte(stock="ve", logistics="vced", purchase="v", sales="v",
                      master_data="vce")},
    {"schluessel": "buchhaltung", "email": f"c.brandt@{FIRMEN_DOMAIN}",
     "first_name": "Claudia", "last_name": "Brandt", "salutation": "frau",
     "phone": "+49 451 98765-51", "job_title": "Buchhaltung / Accounting",
     "rechte": rechte(accounting="vced", commissions="vced", sales="v", purchase="v",
                      master_data="v", logistics="v")},
]
for _z in ZUGAENGE:
    _z["email_signature"] = _signatur(f"{_z['first_name']} {_z['last_name']}",
                                      _z["job_title"], _z["phone"], _z["email"])


# ---------------------------------------------------------------------------
# Handelsvertreter, Lieferanten, Kunden
# ---------------------------------------------------------------------------

VERTRETER = [
    {"schluessel": "nord", "name": "Holger Albrecht", "company": "Albrecht Handelsvertretung",
     "street": "Am Wall", "house_number": "48", "postal_code": "28195", "city": "Bremen",
     "vat_id": "DE287654321", "email": "h.albrecht@albrecht-hv.example",
     "phone": "+49 421 3344-10", "commission_rate_new": 5.0, "commission_rate_existing": 3.0},
    {"schluessel": "sued", "name": "Elena Vogt", "company": "Vogt Verpackungsagentur",
     "street": "Landsberger Straße", "house_number": "302", "postal_code": "80687",
     "city": "München", "vat_id": "DE276543210", "email": "e.vogt@vogt-agentur.example",
     "phone": "+49 89 5566-20", "commission_rate_new": 4.0, "commission_rate_existing": 2.5},
]


def _adresse(strasse, plz, ort, land="Deutschland", typ="billing", **extra):
    return {"address_type": typ, "street": strasse, "postal_code": plz, "city": ort,
            "country": land, **extra}


def _kontakt(anrede, vor, nach, funktion, email, telefon=None, primaer=False, **extra):
    return {"salutation": anrede, "first_name": vor, "last_name": nach, "function": funktion,
            "email": email, "phone": telefon, "is_primary": primaer, **extra}


LIEFERANTEN = [
    {"schluessel": "rhein", "name": "Rheinfolien Extrusion GmbH",
     "supplier_address": _adresse("Industriestraße 40", "41460", "Neuss"),
     "email_inquiries": "anfrage@rheinfolien.example", "email_orders": "bestellung@rheinfolien.example",
     "email_print_data": "druckdaten@rheinfolien.example",
     "contacts": [_kontakt("herr", "Stefan", "Becker", "sales_rep", "s.becker@rheinfolien.example",
                           "+49 2131 5550-12", True),
                  _kontakt("frau", "Julia", "Hoffmann", "technical", "j.hoffmann@rheinfolien.example",
                           "+49 2131 5550-30")],
     "language": "de", "payment_terms": "net_30", "vat_id": "DE811223344",
     "customer_number_at_supplier": "70412", "delivery_time_min": 2, "delivery_time_max": 3,
     "notes": "LDPE/HDPE-Extrusion, Flach- und Seitenfaltenbeutel. Kurze Lieferzeit."},
    {"schluessel": "weser", "name": "Weser Verpackungsdruck GmbH & Co. KG",
     "supplier_address": _adresse("Am Holzhafen 7", "28217", "Bremen"),
     "email_inquiries": "vertrieb@weser-druck.example", "email_orders": "auftrag@weser-druck.example",
     "email_print_data": "repro@weser-druck.example",
     "contacts": [_kontakt("frau", "Anke", "Meyer", "sales_rep", "a.meyer@weser-druck.example",
                           "+49 421 70809-15", True)],
     "language": "de", "payment_terms": "net_30", "vat_id": "DE299887766",
     "customer_number_at_supplier": "K-2231", "delivery_time_min": 3, "delivery_time_max": 4,
     "notes": "Flexodruck bis 6 Farben, Headerbeutel und Zuschnitte."},
    {"schluessel": "marmara", "name": "Marmara Ambalaj San. ve Tic. A.Ş.",
     "supplier_address": _adresse("İkitelli OSB Mah. Atatürk Bulvarı No. 18", "34490",
                                  "Başakşehir/İstanbul", "Türkei"),
     "email_inquiries": "teklif@marmara-ambalaj.example", "email_orders": "siparis@marmara-ambalaj.example",
     "email_print_data": "grafik@marmara-ambalaj.example",
     "contacts": [_kontakt("herr", "Mehmet", "Aydın", "sales_rep", "mehmet.aydin@marmara-ambalaj.example",
                           "+90 212 555 0118", True),
                  _kontakt("frau", "Zeynep", "Arslan", "technical", "zeynep.arslan@marmara-ambalaj.example",
                           "+90 212 555 0124")],
     "language": "tr", "payment_terms": "net_14",
     "customer_number_at_supplier": "MF-0815", "delivery_time_min": 4, "delivery_time_max": 5,
     "notes": "Versand- und Klappenbeutel, Coex weiß/schwarz."},
    {"schluessel": "ege", "name": "Ege Plastik Film Ltd. Şti.",
     "supplier_address": _adresse("Atatürk OSB 10003 Sk. No. 5", "35620", "Çiğli/İzmir", "Türkei"),
     "email_inquiries": "satis@egeplastik.example", "email_orders": "siparis@egeplastik.example",
     "email_print_data": "baski@egeplastik.example",
     "contacts": [_kontakt("frau", "Elif", "Koç", "sales_rep", "elif.koc@egeplastik.example",
                           "+90 232 555 0410", True)],
     "language": "tr", "payment_terms": "net_30",
     "customer_number_at_supplier": "2024-117", "delivery_time_min": 4, "delivery_time_max": 6,
     "notes": "Druckverschlussbeutel und Siegelrandbeutel."},
    {"schluessel": "ningbo", "name": "Ningbo Haitong Packaging Co., Ltd.",
     "supplier_address": _adresse("No. 88 Jinhai Road, Beilun District", "315800", "Ningbo", "China"),
     "email_inquiries": "sales@haitong-pack.example", "email_orders": "orders@haitong-pack.example",
     "email_print_data": "artwork@haitong-pack.example",
     "contacts": [_kontakt("frau", "Lily", "Chen", "sales_rep", "lily.chen@haitong-pack.example",
                           "+86 574 5555 0188", True),
                  _kontakt("herr", "Kevin", "Wang", "technical", "kevin.wang@haitong-pack.example")],
     "language": "en", "payment_terms": "net_30", "is_vat_free": True, "fob_to_dap": True,
     "customer_number_at_supplier": "EU-MF-031", "delivery_time_min": 8, "delivery_time_max": 10,
     "notes": "Seefracht ab Ningbo, Preise FOB. Druckverschlussbeutel in großen Mengen."},
    {"schluessel": "shenzhen", "name": "Shenzhen Brightpak Industrial Co., Ltd.",
     "supplier_address": _adresse("Building 5, Fuyong Industrial Park, Bao'an District", "518103",
                                  "Shenzhen", "China"),
     "email_inquiries": "inquiry@brightpak.example", "email_orders": "po@brightpak.example",
     "email_print_data": "prepress@brightpak.example",
     "contacts": [_kontakt("herr", "Jason", "Liu", "sales_rep", "jason.liu@brightpak.example",
                           "+86 755 5555 0321", True)],
     "language": "en", "payment_terms": "net_30", "fob_to_dap": True,
     "customer_number_at_supplier": "MF2026", "delivery_time_min": 9, "delivery_time_max": 12,
     "notes": "3-Rand-Siegelrandbeutel, Verbundfolien PET/PE."},
]

KUNDEN = [
    {"schluessel": "nordwind", "vertreter": "nord",
     "company": "Nordwind Feinkost GmbH", "salutation": "frau",
     "first_name": "Katrin", "last_name": "Albers",
     "billing_address": _adresse("Großer Burstah 21", "20457", "Hamburg"),
     "delivery_addresses": [_adresse("Pinkertweg 18", "22113", "Hamburg", typ="delivery",
                                     company="Nordwind Feinkost GmbH", name="Zentrallager Billbrook")],
     "email_order_confirmation": "einkauf@nordwind-feinkost.example",
     "email_invoices": "rechnungen@nordwind-feinkost.example",
     "contacts": [_kontakt("frau", "Katrin", "Albers", "buyer", "k.albers@nordwind-feinkost.example",
                           "+49 40 3344-210", True),
                  _kontakt("herr", "Ole", "Hansen", "accounting", "o.hansen@nordwind-feinkost.example",
                           "+49 40 3344-250")],
     "payment_terms": "net_30", "vat_id": "DE312345678", "language": "de",
     "delivery_times": "Mo-Fr 7:00-15:00", "has_loading_dock": True, "pallet_type": "euro_pallet",
     "max_pallet_height": 1.8, "notes": "Stammkunde, Feinkost und Delikatessen."},
    {"schluessel": "sonnenkorn", "company": "Bäckerei Sonnenkorn KG", "salutation": "frau",
     "first_name": "Maria", "last_name": "Wessel",
     "billing_address": _adresse("Ludgeristraße 44", "48143", "Münster"),
     "email_order_confirmation": "bestellung@sonnenkorn.example",
     "email_invoices": "buchhaltung@sonnenkorn.example",
     "contacts": [_kontakt("frau", "Maria", "Wessel", "managing_director",
                           "m.wessel@sonnenkorn.example", "+49 251 4455-10", True)],
     "payment_terms": "net_14", "vat_id": "DE298765432", "language": "de",
     "delivery_times": "Mo-Sa 5:00-11:00", "has_loading_dock": False, "frei_haus": True,
     "pallet_type": "disposable_pallet", "notes": "Anlieferung ohne Rampe, Hebebühne nötig."},
    {"schluessel": "loewenapotheke", "company": "Löwen-Apotheke Versand GmbH", "salutation": "herr",
     "first_name": "Thomas", "last_name": "Krämer",
     "billing_address": _adresse("Grimmaische Straße 9", "04109", "Leipzig"),
     "delivery_addresses": [_adresse("Am Alten Flughafen 3", "04356", "Leipzig", typ="delivery",
                                     company="Löwen-Apotheke Versand GmbH", name="Versandzentrum")],
     "email_order_confirmation": "einkauf@loewen-versand.example",
     "email_invoices": "kreditoren@loewen-versand.example",
     "contacts": [_kontakt("herr", "Thomas", "Krämer", "buyer", "t.kraemer@loewen-versand.example",
                           "+49 341 9988-41", True)],
     "payment_terms": "net_30", "vat_id": "DE301234567", "language": "de", "neutral_labels": True,
     "delivery_times": "Mo-Fr 8:00-16:00", "has_loading_dock": True,
     "notes": "Versandapotheke, Ware mit neutralen Etiketten."},
    {"schluessel": "gruenland", "vertreter": "sued",
     "company": "Grünland Gartenmarkt GmbH & Co. KG", "salutation": "herr",
     "first_name": "Jürgen", "last_name": "Pohl",
     "billing_address": _adresse("Herforder Straße 260", "33609", "Bielefeld"),
     "email_order_confirmation": "einkauf@gruenland-garten.example",
     "email_invoices": "rechnung@gruenland-garten.example",
     "contacts": [_kontakt("herr", "Jürgen", "Pohl", "department_head",
                           "j.pohl@gruenland-garten.example", "+49 521 7788-30", True)],
     "payment_terms": "prepayment", "vat_id": "DE289012345", "language": "de",
     "pallet_type": "disposable_pallet", "has_loading_dock": True,
     "notes": "Neukunde, Lieferung nur gegen Vorkasse."},
    {"schluessel": "kontor", "company": "Kontor Textilhandel e.K.", "salutation": "herr",
     "first_name": "Markus", "last_name": "Stadler",
     "billing_address": _adresse("Maximilianstraße 31", "86150", "Augsburg"),
     "email_order_confirmation": "auftrag@kontor-textil.example",
     "email_invoices": "rechnung@kontor-textil.example",
     "contacts": [_kontakt("herr", "Markus", "Stadler", "managing_director",
                           "m.stadler@kontor-textil.example", "+49 821 3456-0", True),
                  _kontakt("frau", "Sandra", "Lehner", "buyer", "s.lehner@kontor-textil.example",
                           "+49 821 3456-12")],
     "payment_terms": "net_60", "vat_id": "DE278901234", "language": "de",
     "has_loading_dock": True, "max_pallet_height": 1.6, "pallet_type": "both",
     "notes": "Headerbeutel für Textilien, Zahlungsziel 60 Tage."},
    {"schluessel": "alpenhof", "company": "Alpenhof Bio-Handel GmbH", "salutation": "frau",
     "first_name": "Verena", "last_name": "Gruber",
     "billing_address": _adresse("Annenstraße 52", "8020", "Graz", "Österreich"),
     "delivery_addresses": [_adresse("Lagerhausstraße 11", "1230", "Wien", "Österreich",
                                     typ="delivery", company="Alpenhof Bio-Handel GmbH",
                                     name="Auslieferungslager Wien")],
     "email_order_confirmation": "einkauf@alpenhof-bio.example",
     "email_invoices": "buchhaltung@alpenhof-bio.example",
     "contacts": [_kontakt("frau", "Verena", "Gruber", "buyer", "v.gruber@alpenhof-bio.example",
                           "+43 316 812233", True)],
     "payment_terms": "net_30", "vat_id": "ATU12345678", "is_vat_free": True, "language": "de",
     "has_loading_dock": True, "notes": "Innergemeinschaftliche Lieferung (AT), steuerfrei."},
    {"schluessel": "vanderlinden", "company": "Van der Linden Verpakkingen B.V.",
     "salutation": "herr", "first_name": "Pieter", "last_name": "van der Linden",
     "billing_address": _adresse("Atoomweg 63", "3542 AA", "Utrecht", "Niederlande"),
     "email_order_confirmation": "inkoop@vanderlinden-verpakkingen.example",
     "email_invoices": "facturen@vanderlinden-verpakkingen.example",
     "contacts": [_kontakt("herr", "Pieter", "van der Linden", "managing_director",
                           "p.vanderlinden@vanderlinden-verpakkingen.example", "+31 30 2445566", True)],
     "payment_terms": "net_30", "vat_id": "NL123456789B01", "is_vat_free": True, "language": "en",
     "neutral_labels": True, "has_loading_dock": True,
     "notes": "Großhändler NL, neutrale Etiketten, innergemeinschaftlich steuerfrei."},
    {"schluessel": "anadolu", "company": "Anadolu Gıda Ticaret A.Ş.", "salutation": "herr",
     "first_name": "Serkan", "last_name": "Yıldız",
     "billing_address": _adresse("Kemalpaşa Cad. No. 112", "35070", "Bornova/İzmir", "Türkei"),
     "email_order_confirmation": "satinalma@anadolu-gida.example",
     "email_invoices": "muhasebe@anadolu-gida.example",
     "contacts": [_kontakt("herr", "Serkan", "Yıldız", "buyer", "serkan.yildiz@anadolu-gida.example",
                           "+90 232 555 0712", True)],
     "payment_terms": "prepayment", "is_vat_free": True, "language": "tr",
     "notes": "Ausfuhr in die Türkei (Drittland), steuerfrei, Vorkasse."},
    {"schluessel": "bergkraeuter", "company": "Bergkräuter AG", "salutation": "frau",
     "first_name": "Claudia", "last_name": "Imhof",
     "billing_address": _adresse("Haldenstrasse 23", "6006", "Luzern", "Schweiz"),
     "email_order_confirmation": "einkauf@bergkraeuter.example",
     "email_invoices": "kreditoren@bergkraeuter.example",
     "contacts": [_kontakt("frau", "Claudia", "Imhof", "buyer", "c.imhof@bergkraeuter.example",
                           "+41 41 4102030", True)],
     "payment_terms": "net_30", "is_vat_free": True, "language": "de",
     "notes": "Ausfuhr in die Schweiz (Drittland), Verzollung durch den Kunden."},
    {"schluessel": "pfotenglueck", "vertreter": "nord",
     "company": "Pfotenglück Tierbedarf GmbH", "salutation": "herr",
     "first_name": "Daniel", "last_name": "Schäfer",
     "billing_address": _adresse("Hansaring 88", "50670", "Köln"),
     "delivery_addresses": [_adresse("Robert-Bosch-Straße 7", "50769", "Köln", typ="delivery",
                                     company="Pfotenglück Tierbedarf GmbH", name="Logistikzentrum Nord")],
     "email_order_confirmation": "einkauf@pfotenglueck.example",
     "email_invoices": "buchhaltung@pfotenglueck.example",
     "contacts": [_kontakt("herr", "Daniel", "Schäfer", "buyer", "d.schaefer@pfotenglueck.example",
                           "+49 221 6677-40", True)],
     "payment_terms": "net_30", "vat_id": "DE265432109", "language": "de",
     "neutral_labels": True, "frei_haus": True, "has_loading_dock": True,
     "delivery_times": "Mo-Do 7:00-14:00, Fr bis 12:00",
     "notes": "Online-Händler, neutrale Etiketten, frei Haus vereinbart."},
    {"schluessel": "hafenblick", "customer_type": "interessent",
     "company": "Café Hafenblick", "salutation": "frau", "first_name": "Jana", "last_name": "Möller",
     "billing_address": _adresse("Kiellinie 102", "24105", "Kiel"),
     "email_order_confirmation": "kontakt@cafe-hafenblick.example",
     "contacts": [_kontakt("frau", "Jana", "Möller", "managing_director",
                           "jana.moeller@cafe-hafenblick.example", "+49 431 556677", True)],
     "payment_terms": "net_14", "language": "de",
     "notes": "Interessent: Anfrage nach bedruckten Bäckertüten."},
    # Am Ende des Laufs inaktiv (`abschluss`) - so koennen die Vorgaenge
    # vorher noch alte Belege fuer ihn anlegen.
    {"schluessel": "elbdruck", "inaktiv": True, "company": "Druckhaus Elbe GmbH",
     "salutation": "herr", "first_name": "Rainer", "last_name": "Kühn",
     "billing_address": _adresse("Königsbrücker Straße 96", "01099", "Dresden"),
     "email_order_confirmation": "einkauf@druckhaus-elbe.example",
     "email_invoices": "rechnung@druckhaus-elbe.example",
     "contacts": [_kontakt("herr", "Rainer", "Kühn", "buyer", "r.kuehn@druckhaus-elbe.example",
                           "+49 351 8877-20", True)],
     "payment_terms": "net_30", "vat_id": "DE254321098", "language": "de",
     "notes": "Kunde ruht seit Betriebsaufgabe der Beutelfertigung."},
]


# ---------------------------------------------------------------------------
# Produkt-Templates und Produkte
# ---------------------------------------------------------------------------

def _wahl(value, label, en, tr, calc=None):
    return {"value": value, "label": label, "translations": {"en": en, "tr": tr},
            "calc_mapping": calc}


_BUENDELUNG = [
    _wahl("lose", "lose im Karton", "loose in carton", "kolide dökme"),
    _wahl("100er", "zu 100 Stück gebündelt", "bundled in 100s", "100'lü demet"),
    _wahl("500er", "zu 500 Stück gebündelt", "bundled in 500s", "500'lü demet"),
]

def _name(en: str, tr: str) -> dict:
    """Der Feldname in Englisch und Tuerkisch - so steht er in Mail und PDF
    dieser Sprache (seit 2026-12-04, `template_renderer.field_label`)."""
    return {"en": en, "tr": tr}


_VERPACKUNGSHINWEIS = {"key": "verpackungshinweis", "label": "Verpackungshinweis",
                       "type": "textarea",
                       "translations": _name("Packing note", "Paketleme notu")}

#: Bauformen: je eine Feldliste, aus der fuer jedes Produkt ein eigenes
#: Template entsteht - ein Produkt hat genau ein aktives Template (1:1, §5.1),
#: wie beim "Duplizieren" in der Template-Verwaltung. ``nachtrag`` sind
#: Felder, die erst nach dem Anlegen dazukommen: die echte Versionierung
#: hebt das Template dabei auf Version 2 und legt einen Snapshot ab.
BAUFORMEN = {
    "beutel": {
        "beschreibung": "Bauform „Beutel Standard“",
        "felder": [
            {"key": "buendelung", "label": "Bündelung", "type": "select",
             "translations": _name("Bundling", "Demetleme"),
             "allow_alternatives": True, "options": _BUENDELUNG},
            {"key": "stanzung", "label": "Stanzung", "type": "multiselect",
             "translations": _name("Punching", "Delik"), "options": [
                _wahl("euroloch", "Euroloch", "euro hole", "euro delik", "mit Euroloch"),
                _wahl("griffloch", "Griffloch", "handle hole", "tutma deliği", "mit griffsloch"),
                _wahl("luftloecher", "Luftlöcher", "air holes", "hava delikleri", "mit Luftloch"),
                _wahl("daumenloch", "Daumenloch", "thumb notch", "başparmak deliği", "Daumenloch."),
            ]},
            {"key": "aufreisskerbe", "label": "Aufreißkerbe", "type": "toggle",
             "translations": _name("Tear notch", "Yırtma çentiği")},
            {"key": "kerbe_position", "label": "Position der Aufreißkerbe", "type": "select",
             "translations": _name("Position", "Konum"),
             "condition": {"field_key": "aufreisskerbe", "values": ["true"]}, "options": [
                 _wahl("oben_links", "oben links", "top left", "sol üst"),
                 _wahl("oben_rechts", "oben rechts", "top right", "sağ üst"),
                 _wahl("beidseitig", "beidseitig", "both sides", "iki taraf"),
             ]},
        ],
        "nachtrag": [_VERPACKUNGSHINWEIS],
    },
    "verschluss": {
        "beschreibung": "Bauform „Verschlussbeutel“",
        "felder": [
            {"key": "verschluss", "label": "Verschluss", "type": "select", "required": True,
             "translations": _name("Closure", "Kapatma"),
             "options": [
                 _wahl("druckverschluss", "Druckverschluss", "press-to-close zipper", "kilitli ağız"),
                 _wahl("klebe_permanent", "Klebeverschluss permanent", "permanent adhesive strip",
                       "kalıcı yapışkan bant"),
                 _wahl("klebe_wiederverschliessbar", "Klebeverschluss wiederverschließbar",
                       "resealable adhesive strip", "tekrar kapanabilir bant"),
             ]},
            {"key": "beschriftungsfeld", "label": "Beschriftungsfeld", "type": "toggle",
             "translations": _name("Write-on panel", "Yazı alanı")},
            {"key": "buendelung", "label": "Bündelung", "type": "select",
             "translations": _name("Bundling", "Demetleme"), "options": _BUENDELUNG},
            _VERPACKUNGSHINWEIS,
        ],
        "nachtrag": [],
    },
    "zuschnitt": {
        "beschreibung": "Bauform „Zuschnitt“",
        "felder": [
            {"key": "schnitt", "label": "Schnittart", "type": "select",
             "translations": _name("Cut", "Kesim"), "options": [
                _wahl("gerade", "gerade geschnitten", "straight cut", "düz kesim"),
                _wahl("perforiert", "mit Perforation", "perforated", "perforeli"),
            ]},
            # Zahlenfeld mit Einheit: „Paketinhalt: 500 Blatt“ / „Pack size: 500 sheets“.
            {"key": "blatt_je_paket", "label": "Paketinhalt", "type": "number",
             "translations": _name("Pack size", "Paket içeriği"),
             "unit": "Blatt", "unit_translations": {"en": "sheets", "tr": "yaprak"}},
            _VERPACKUNGSHINWEIS,
        ],
        "nachtrag": [],
    },
}

PRODUKTE = [
    {"schluessel": "flachbeutel", "name": "Flachbeutel", "bauform": "beutel", "formel": "beutel",
     "translations": {"en": {"name": "Flat bag"}, "tr": {"name": "Düz poşet"}},
     "product_group": "Beutel", "customs_tariff_number": "3923 21 00"},
    {"schluessel": "seitenfaltenbeutel", "name": "Seitenfaltenbeutel", "bauform": "beutel",
     "formel": "beutel", "has_side_pocket": True,
     "translations": {"en": {"name": "Side gusset bag"}, "tr": {"name": "Körüklü poşet"}},
     "product_group": "Beutel", "customs_tariff_number": "3923 21 00"},
    {"schluessel": "headerbeutel", "name": "Headerbeutel", "bauform": "beutel", "formel": "beutel",
     "has_header": True,
     "translations": {"en": {"name": "Header bag"}, "tr": {"name": "Başlıklı poşet"}},
     "product_group": "Beutel", "customs_tariff_number": "3923 21 00"},
    {"schluessel": "druckverschlussbeutel", "name": "Druckverschlussbeutel", "bauform": "verschluss",
     "formel": "beutel",
     "translations": {"en": {"name": "Zipper bag"}, "tr": {"name": "Kilitli poşet"}},
     "product_group": "Beutel", "customs_tariff_number": "3923 21 00"},
    {"schluessel": "zuschnitt", "name": "Zuschnitt", "bauform": "zuschnitt", "formel": "flach",
     "translations": {"en": {"name": "Cut sheet"}, "tr": {"name": "Kesim folyo"}},
     "product_group": "Zuschnitte", "customs_tariff_number": "3920 10 25"},
    {"schluessel": "klappenbeutel", "name": "Klappenbeutel", "bauform": "verschluss",
     "formel": "beutel", "has_flap": True,
     "translations": {"en": {"name": "Flap bag"}, "tr": {"name": "Kapaklı poşet"}},
     "product_group": "Beutel", "customs_tariff_number": "3923 21 00"},
    {"schluessel": "versandbeutel", "name": "Versandbeutel", "bauform": "verschluss",
     "formel": "beutel", "has_flap": True,
     "translations": {"en": {"name": "Mailing bag"}, "tr": {"name": "Kargo poşeti"}},
     "product_group": "Versand", "customs_tariff_number": "3923 21 00"},
    {"schluessel": "siegelrandbeutel", "name": "3-Rand-Siegelrandbeutel", "bauform": "beutel",
     "formel": "beutel",
     "translations": {"en": {"name": "Three-side seal pouch"}, "tr": {"name": "3 kenar mühürlü poşet"}},
     "product_group": "Beutel", "customs_tariff_number": "3923 29 90"},
]

#: Lagerware (§5.5c): Produkt, Spezifikation des Artikels, Festpreis,
#: Mindestbestand, Lieferant. Den Bestand bucht der Vorgangsteil.
LAGERWARE = [
    {"schluessel": "dvb_100x150", "produkt": "druckverschlussbeutel", "lieferant": "ningbo",
     "spec": {"material": "ldpe", "material_thickness": 50, "material_look": "transparent",
              "width": 100, "length": 150},
     "template_values": {"verschluss": "druckverschluss", "beschriftungsfeld": True,
                         "buendelung": "100er"},
     "price_per_1000": 28.5, "purchase_price_per_1000": 16.9, "min_stock": 50000,
     "notes": "Standardgröße, ab Lager lieferbar."},
    {"schluessel": "versand_250x350", "produkt": "versandbeutel", "lieferant": "marmara",
     "spec": {"material": "ldpe", "material_thickness": 60, "material_look": "weiss_opak",
              "width": 250, "length": 350, "flap": 50},
     "template_values": {"verschluss": "klebe_permanent", "beschriftungsfeld": False,
                         "buendelung": "lose"},
     "price_per_1000": 89.0, "purchase_price_per_1000": 54.0, "min_stock": 20000,
     "notes": "Versandtasche weiß/grau coex, blickdicht."},
    {"schluessel": "flach_200x300", "produkt": "flachbeutel", "lieferant": "rhein",
     "spec": {"material": "ldpe", "material_thickness": 50, "material_look": "transparent",
              "width": 200, "length": 300},
     "template_values": {"buendelung": "lose", "aufreisskerbe": False},
     "price_per_1000": 39.0, "purchase_price_per_1000": 24.5, "min_stock": 30000,
     "notes": "Unbedruckter Flachbeutel, Grundsortiment."},
]


# ---------------------------------------------------------------------------
# Anlegen
# ---------------------------------------------------------------------------

def _ohne(daten: dict, *schluessel) -> dict:
    return {k: v for k, v in daten.items() if k not in schluessel}


def plan() -> dict:
    """Was `anlegen` anlegt - fuer den Probelauf, ohne Datenbank."""
    return {
        "Demo-Mitarbeiter": [f"{z['first_name']} {z['last_name']} ({z['job_title']}, {z['email']})"
                             for z in ZUGAENGE],
        "Handelsvertreter": [v["name"] for v in VERTRETER],
        "Lieferanten": [l["name"] for l in LIEFERANTEN],
        "Kunden": [k["company"] + (" (Interessent)" if k.get("customer_type") == "interessent" else "")
                   + (" (am Ende inaktiv)" if k.get("inaktiv") else "") for k in KUNDEN],
        "Produkt-Templates": [f"{p['name']} ({BAUFORMEN[p['bauform']]['beschreibung']})"
                              for p in PRODUKTE],
        "Produkte": [p["name"] for p in PRODUKTE],
        "Lagerware": [l["schluessel"] for l in LAGERWARE],
    }


async def firmendaten_fehlen(db) -> bool:
    firma = await db.company_settings.find_one({}, {"_id": 0})
    if not firma:
        return True
    return all(firma.get(k) == v for k, v in FIRMEN_VORGABE.items())


async def _firmendaten(m: Motor) -> str:
    if not await firmendaten_fehlen(m.db):
        return "Firmendaten vorhanden - unveraendert"
    await m.put("/api/company-settings", als="admin", json=FIRMA)
    return "Firmendaten der Demo-Firma gesetzt"


async def _produkteinstellungen(m: Motor) -> str:
    bestand = await m.get("/api/product-settings", als="admin")
    neu: dict = {}
    ergaenzt = 0
    for liste, optionen in PRODUKTEINSTELLUNGEN.items():
        vorhanden = list(bestand.get(liste) or [])
        werte = {o.get("value") for o in vorhanden}
        fehlend = [o for o in optionen if o["value"] not in werte]
        if fehlend:
            neu[liste] = vorhanden + fehlend
            ergaenzt += len(fehlend)
    if neu:
        await m.put("/api/product-settings", als="admin", json=neu)
    return f"Produkteinstellungen: {ergaenzt} Optionen ergaenzt"


async def _geschaeftsregeln(m: Motor) -> str:
    gespeichert = await m.db.business_rules.find_one({}, {"_id": 0}) or {}
    fehlend = {block: wert for block, wert in GESCHAEFTSREGELN.items() if block not in gespeichert}
    if fehlend:
        await m.put("/api/settings/business-rules", als="admin", json=fehlend)
    return f"Geschaeftsregeln: {', '.join(sorted(fehlend)) or 'nichts'} ergaenzt"


async def _zugaenge(m: Motor, passwort: str | None) -> list[str]:
    """Die vier Demo-Zugaenge anlegen oder vorhandene uebernehmen.

    Merkt sich je Zugang in ``m.stamm`` (Art ``nutzer``) die Antwort und in
    ``m.zugang_ende`` den Zustand, den er nach dem Lauf haben soll
    (``{id: (aktiv, email)}``); neu angelegte stehen in ``m.neue_zugaenge``.
    """
    from routes.helpers.nutzer import EMAIL_KOLLATION

    meldungen = []
    for z in ZUGAENGE:
        vorhanden = await m.db.users.find_one({"email": z["email"]}, {"_id": 0, "password_hash": 0},
                                              collation=EMAIL_KOLLATION)
        if vorhanden:
            if vorhanden.get("geloescht_am"):
                raise SeedFehler(f"Der Zugang {z['email']} ist pseudonymisiert - "
                                 "die Demo kann ihn nicht benutzen.")
            aktiv = vorhanden.get("is_active") is not False
            m.zugang_ende[vorhanden["id"]] = (aktiv, z["email"])
            if not aktiv:
                await m.put(f"/api/users/{vorhanden['id']}", als="admin", json={"is_active": True})
            m.stamm.merken("nutzer", z["schluessel"], vorhanden)
            meldungen.append(f"{z['email']}: vorhanden - Passwort und Rechte unveraendert")
            continue
        nutzer = await m.post("/api/auth/register", als="admin", json={
            "email": z["email"], "password": passwort or secrets.token_urlsafe(32),
            "role": "employee", "first_name": z["first_name"], "last_name": z["last_name"],
            "permissions": z["rechte"]})
        m.stamm.merken("nutzer", z["schluessel"], nutzer)
        m.neue_zugaenge.add(nutzer["id"])
        # Ohne Passwort aus der Umgebung kennt niemand das zufaellige - der
        # Zugang wird nach dem Lauf deaktiviert.
        m.zugang_ende[nutzer["id"]] = (passwort is not None, z["email"])
        # Profil setzt nur der Nutzer selbst (`PATCH /users/me`, §5.9c).
        profil = await m.patch("/api/users/me", als=z["schluessel"], json={
            k: z[k] for k in ("salutation", "phone", "job_title", "email_signature")})
        m.stamm.merken("nutzer", z["schluessel"], profil)
        meldungen.append(f"{z['email']}: angelegt"
                         + ("" if passwort else " (wird am Ende deaktiviert)"))
    return meldungen


async def _vertreter(m: Motor) -> None:
    for v in VERTRETER:
        partner = await m.post("/api/commission-partners", als="buchhaltung",
                               json=_ohne(v, "schluessel"))
        m.stamm.merken("vertreter", v["schluessel"], partner)


async def _lieferanten(m: Motor) -> None:
    for l in LIEFERANTEN:
        lieferant = await m.post("/api/suppliers", als="einkauf", json=_ohne(l, "schluessel"))
        m.stamm.merken("lieferanten", l["schluessel"], lieferant)


async def _kunden(m: Motor) -> None:
    for k in KUNDEN:
        daten = _ohne(k, "schluessel", "vertreter", "inaktiv")
        if k.get("vertreter"):
            daten["sales_representative"] = m.stamm.vertreter(k["vertreter"])["id"]
        kunde = await m.post("/api/customers", als="verkauf", json=daten)
        m.stamm.merken("kunden", k["schluessel"], kunde)


async def _alte_templates_deaktivieren(m: Motor) -> list[str]:
    """Aktive Templates mit dem Namen eines Demo-Produkts, deren Produkt es
    nicht mehr gibt (der Reset loescht Produkte, laesst Templates aber
    stehen). Sie sind ohne Produkt unbenutzbar; ohne Deaktivieren scheiterte
    die Anlage am Namen ("existiert bereits")."""
    namen = [p["name"] for p in PRODUKTE]
    meldungen = []
    async for t in m.db.product_templates.find({"name": {"$in": namen}, "is_active": True},
                                               {"_id": 0, "id": 1, "name": 1, "article_id": 1}):
        if t.get("article_id") and await m.db.articles.find_one({"id": t["article_id"]}, {"_id": 1}):
            raise SeedFehler(f"Template '{t['name']}' gehoert zu einem bestehenden Produkt.")
        await m.delete(f"/api/product-templates/{t['id']}", als="admin")
        meldungen.append(f"altes Template '{t['name']}' ohne Produkt deaktiviert")
    return meldungen


async def _produkte(m: Motor) -> list[str]:
    meldungen = await _alte_templates_deaktivieren(m)
    regeln = await m.db.business_rules.find_one({}, {"_id": 0, "weight_calculation": 1}) or {}
    formeln = {f.get("id") for f in (regeln.get("weight_calculation") or {}).get("formulas") or []}
    for p in PRODUKTE:
        daten = _ohne(p, "schluessel", "bauform", "formel")
        daten.update({"article_type": "packaging", "has_material": True, "has_printing": True})
        antwort = await m.post("/api/articles", als="admin", json=daten)
        produkt = m.stamm.merken("produkte", p["schluessel"], antwort["article"])

        bauform = BAUFORMEN[p["bauform"]]
        template = await m.post("/api/product-templates", als="admin", json={
            "name": p["name"], "description": bauform["beschreibung"],
            "article_id": produkt["id"], "is_active": True, "fields": bauform["felder"]})
        for feld in bauform["nachtrag"]:
            template = await m.post(f"/api/product-templates/{template['id']}/fields",
                                    als="admin", json=feld)
        m.stamm.merken("templates", p["schluessel"], template)

        if p["formel"] in formeln:
            await m.put(f"/api/articles/{produkt['id']}/weight-assignment", als="admin",
                        json={"formula_id": p["formel"], "length_adjustment_ids": []})
        else:
            meldungen.append(f"{p['name']}: Gewichtsformel '{p['formel']}' fehlt in den "
                             "Geschaeftsregeln - keine Zuordnung")
    return meldungen


async def _lagerware(m: Motor) -> None:
    for l in LAGERWARE:
        produkt = m.stamm.produkt(l["produkt"])
        template = m.stamm.template(l["produkt"])
        lieferant = m.stamm.lieferant(l["lieferant"])
        spec = dict(l["spec"])
        spec["weight_per_1000"] = await m.gewicht(l["produkt"], spec)
        # Der Artikel entsteht ueber `add-variant`: Fingerprint und
        # Artikelnummer kommen vom Server (`generate_variant_property_hash`,
        # `generate_variant_article_number`). Ein spaeteres Angebot mit
        # derselben Spezifikation findet ihn ueber `_auto_link_articles`.
        variante = (await m.post(f"/api/articles/{produkt['id']}/add-variant", als="einkauf", json={
            **spec, "template_id": template["id"], "template_version": template["version"],
            "template_values": l["template_values"]}))["variant"]
        stamm = await m.post("/api/stock-articles", als="einkauf", json={
            "article_id": produkt["id"], "variant_id": variante["id"],
            "price_per_1000": l["price_per_1000"],
            "purchase_price_per_1000": l["purchase_price_per_1000"],
            "min_stock": l["min_stock"], "supplier_id": lieferant["id"],
            "supplier_name": lieferant["name"], "notes": l["notes"]})
        m.stamm.merken("lagerware", l["schluessel"], {**stamm, "variante": variante})
    # Das Produkt mit seinen neuen Artikeln neu lesen.
    for l in LAGERWARE:
        produkt = m.stamm.produkt(l["produkt"])
        m.stamm.merken("produkte", l["produkt"], await m.get(f"/api/articles/{produkt['id']}"))


async def _rueckdatieren(m: Motor) -> None:
    """Stammsaetze vor die Vorgaenge datieren: ab rund sechs Monaten vor dem
    Laufdatum, ein Satz je Werktag **in der Reihenfolge der Anlage** - so
    steigen Kunden- und Lieferantennummern mit dem Datum. Ein Template
    entsteht eine halbe Stunde nach seinem Produkt, seine Version 2 zwei
    Wochen spaeter."""
    reihen = [
        ("users", "nutzer"), ("commission_partners", "vertreter"),
        ("suppliers", "lieferanten"), ("customers", "kunden"),
        ("articles", "produkte"), ("stock_articles", "lagerware"),
    ]
    zeit = m.tag(-180, stunde=8)
    for sammlung, art in reihen:
        for schluessel, daten in m.stamm.alle(art).items():
            # Der ausfuehrende Admin und bestehende Zugaenge (nach einem
            # Reset) behalten ihr Datum.
            if sammlung == "users" and daten["id"] not in m.neue_zugaenge:
                continue
            zeit = m.nach(zeit, werktage=1, stunde=8 + m.zufall.randrange(9),
                          minute=m.zufall.choice((0, 15, 30, 45)))
            await m.datieren(sammlung, daten["id"], zeit)
            if sammlung != "articles":
                continue
            template = m.stamm.template(schluessel)
            await m.datieren("product_templates", template["id"], zeit + timedelta(minutes=30))
            async for v in m.db.product_template_versions.find(
                    {"template_id": template["id"]}, {"_id": 0, "id": 1, "version": 1}):
                await m.datieren("product_template_versions", v["id"],
                                 zeit + timedelta(minutes=30, days=14 * ((v.get("version") or 1) - 1)))
            if (template.get("version") or 1) > 1:
                await m.datieren("product_templates", template["id"],
                                 zeit + timedelta(minutes=30, days=14 * (template["version"] - 1)),
                                 felder=("updated_at",))


async def anlegen(m: Motor, *, passwort: str | None) -> list[str]:
    """Alle Stammdaten der Demo, in dieser Reihenfolge. Liefert die Meldungen."""
    from services.logistics_service import ensure_warehouse_customer

    meldungen = [await _firmendaten(m), await _produkteinstellungen(m),
                 await _geschaeftsregeln(m)]
    lager = await ensure_warehouse_customer(m.db)
    meldungen.append(f"Lager-Kunde: {lager.get('company')} ({lager.get('customer_number')})")
    meldungen += await _zugaenge(m, passwort)
    await _vertreter(m)
    await _lieferanten(m)
    await _kunden(m)
    meldungen += await _produkte(m)
    await _lagerware(m)
    await _rueckdatieren(m)
    return meldungen


async def abschluss(m: Motor) -> list[str]:
    """Nach den Vorgaengen: inaktive Kunden sperren, Zugaenge in ihren
    Endzustand bringen (§5.12a "Kunde inaktiv", Zugaenge ohne Passwort)."""
    from models import CustomerCreate

    meldungen = []
    for k in KUNDEN:
        if not k.get("inaktiv"):
            continue
        kunde = await m.get(f"/api/customers/{m.stamm.kunde(k['schluessel'])['id']}", als="verkauf")
        daten = {f: kunde.get(f) for f in CustomerCreate.model_fields if f in kunde}
        daten["is_active"] = False
        m.stamm.merken("kunden", k["schluessel"],
                       await m.put(f"/api/customers/{kunde['id']}", als="verkauf", json=daten))
        meldungen.append(f"Kunde {kunde['company']} inaktiv gesetzt")
    for nutzer_id, (aktiv, email) in m.zugang_ende.items():
        if not aktiv:
            await m.put(f"/api/users/{nutzer_id}", als="admin", json={"is_active": False})
            meldungen.append(f"Zugang {email} deaktiviert")
    return meldungen
