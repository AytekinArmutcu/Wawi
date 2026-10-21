"""Die E-Rechnung gegen einen echten Validator (CLAUDE.md 5.6).

`einvoice_generator.validate` prueft nur die eigene Plausibilitaet: Nummer,
Datum, Positionen, IBAN, Anschrift. Ob das PDF wirklich eine gueltige
ZUGFeRD-2.0-BASIC-Rechnung ist, sagt erst ein fremder Validator. Hier ist das
der **Mustang-Validator** (Mustangproject, Apache-2.0, Java): veraPDF fuer
PDF/A-3, dazu XSD und Schematron fuer Factur-X und EN 16931 (Regeln wie BR-27).

Ueber die laufende API entstehen eine **Rechnung** (Klischee mit Faktor,
Fracht, zwei Steuersaetze), eine **Gutschrift** dazu, eine zweite Rechnung
mit **Storno-Rechnung** und eine Rechnung an einen **steuerfreien EU-Kunden**
(Oesterreich, USt-IdNr., innergemeinschaftliche Lieferung mit Lieferland,
BR-IC-12). Ihre PDFs (`GET /invoices/{id}/pdf`,
`/credit-notes/{id}/pdf`) laufen einzeln durch

    java -jar Mustang-CLI-<v>.jar --disable-file-logging --action validate --source <pdf>

Ausgewertet wird der **XML-Bericht** auf stdout, nicht nur der Exit-Code:
jedes ``<error>``/``<fatal>``/``<exception>`` ist ein Fehler und steht mit
Regel-ID in der Meldung des Tests; ``<warning>`` geht als Python-Warnung ins
Testprotokoll; ``<notice>`` (etwa die XRechnung-Hinweise, die fuer B2B nicht
gelten) zaehlt nicht.

Ohne ``MUSTANG_CLI_JAR`` (Pfad zum Jar) oder ohne Java ueberspringt sich der
Test. Java kommt aus dem ``PATH``; fehlt es, laeuft der Validator mit
``MUSTANG_DOCKER_IMAGE`` (etwa ``eclipse-temurin:21-jre``) in einem
Wegwerf-Container - so laeuft er lokal unter Windows ohne Java-Installation
(CLAUDE.md 8, "Tests"). In der CI laedt der Workflow das Jar mit fester
Version und SHA-256 von Maven Central.

Die Firmendaten muessen fuer die E-Rechnung reichen (USt-IdNr. bzw.
Steuernummer, IBAN, CLAUDE.md 5.6). Fehlt dort etwas, setzt der Test
Platzhalter und stellt danach den alten Stand wieder her.
"""
import os
import re
import shutil
import subprocess
import sys
import uuid
import warnings
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")

#: Woran das Aufraeumen die Belege dieses Laufs erkennt.
MARKE = f"TEST_EVALID_{uuid.uuid4().hex[:8]}"

#: Hoechstdauer je Datei - veraPDF und Schematron brauchen ein paar Sekunden.
ZEITLIMIT = 300


# ---------------------------------------------------------------------------
# Teil 1: der Validator und sein Bericht
# ---------------------------------------------------------------------------

@dataclass
class Befund:
    """Was der Validator zu einer Datei meldet."""

    status: str
    fehler: list = field(default_factory=list)
    warnungen: list = field(default_factory=list)
    hinweise: list = field(default_factory=list)
    #: Die verletzten veraPDF-Regeln ("ISO 19005-3:2012 6.6.2.1-1: …"). Mustang
    #: meldet PDF/A-Verstoesse als *einen* Fehler ("Not a PDF/A-3") und legt
    #: den veraPDF-Bericht nur als Text in ``<pdf>``; die Regeln stehen hier
    #: zur Erklaerung, gezaehlt wird der Fehler.
    pdfa_regeln: list = field(default_factory=list)

    @property
    def gueltig(self) -> bool:
        return self.status == "valid" and not self.fehler


#: Eine verletzte Regel im veraPDF-Bericht (``TestAssertion [...]``).
PDFA_REGEL = re.compile(
    r"ruleId=RuleId \[specification=([^,\]]+), clause=([^,\]]+), testNumber=(\d+)\], "
    r"status=failed, message=(.*?), location=")


#: Schweregrade des Berichts (`org.mustangproject.validator.ESeverity`):
#: `fatal` schreibt Mustang als `<error>`, die uebrigen unter eigenem Namen.
FEHLER_TAGS = {"error", "fatal", "exception"}


def _lokal(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _meldung(element) -> str:
    """Eine Meldung als eine Zeile: ``[Teil] Text (Ort)``.

    Der Text traegt bei Schematron-Fehlern die Regel-ID (``[BR-27]-…``);
    ``type`` ist der Abschnitt des Validators (18 Schema, 24 Schematron …),
    ``location`` der XPath der Fundstelle.
    """
    text = " ".join("".join(element.itertext()).split())
    teile = []
    if element.get("type"):
        teile.append(f"type {element.get('type')}")
    if element.get("location"):
        teile.append(element.get("location"))
    return f"{text} ({', '.join(teile)})" if teile else text


def bericht_lesen(ausgabe: str) -> Befund:
    """Den XML-Bericht aus der Ausgabe der Kommandozeile lesen.

    Mustang schreibt ihn auf stdout; davor kann Log-Text stehen. Gesucht wird
    deshalb das Element ``<validation>``. Der Gesamtstatus steht im
    ``<summary>`` direkt darunter, die Meldungen in den Abschnitten ``<pdf>``
    und ``<xml>`` und in ``<messages>`` auf oberster Ebene - gelesen wird jedes
    Element mit dem Namen eines Schweregrads, egal wo.
    """
    treffer = re.search(r"<validation[\s>].*</validation>", ausgabe or "", re.S)
    if not treffer:
        raise AssertionError(f"Kein Validierungsbericht in der Ausgabe:\n{(ausgabe or '')[-3000:]}")
    wurzel = ET.fromstring(treffer.group(0))
    status = ""
    for kind in wurzel:
        if _lokal(kind.tag) == "summary":
            status = kind.get("status") or ""
    befund = Befund(status=status)
    gesehen = set()
    for element in wurzel.iter():
        name = _lokal(element.tag)
        if name in FEHLER_TAGS:
            ziel = befund.fehler
        elif name == "warning":
            ziel = befund.warnungen
        elif name == "notice":
            ziel = befund.hinweise
        else:
            continue
        zeile = _meldung(element)
        if (name, zeile) not in gesehen:       # pdf/xml und messages doppeln manches
            gesehen.add((name, zeile))
            ziel.append(zeile)
    for kind in wurzel:
        if _lokal(kind.tag) == "pdf":
            for norm, abschnitt, nummer, text in PDFA_REGEL.findall(kind.text or ""):
                regel = f"{norm} {abschnitt}-{nummer}: {text}"
                if regel not in befund.pdfa_regeln:
                    befund.pdfa_regeln.append(regel)
    return befund


def validator_befehl(jar: Path, pdf: Path) -> list | None:
    """Der Aufruf fuer eine Datei, oder ``None`` ohne Java.

    Java aus dem ``PATH``; sonst ``MUSTANG_DOCKER_IMAGE`` in einem
    Wegwerf-Container mit Jar und Datei als Volumes (CLAUDE.md 8).
    """
    argumente = ["-Xmx1G", "-Dfile.encoding=UTF-8"]
    aktion = ["--disable-file-logging", "--action", "validate"]
    if shutil.which("java"):
        return ["java", *argumente, "-jar", str(jar), *aktion, "--source", str(pdf)]
    image = os.environ.get("MUSTANG_DOCKER_IMAGE", "").strip()
    if image and shutil.which("docker"):
        return ["docker", "run", "--rm",
                "-v", f"{jar.parent.resolve()}:/mustang:ro",
                "-v", f"{pdf.parent.resolve()}:/beleg",
                "-w", "/beleg", image,
                "java", *argumente, "-jar", f"/mustang/{jar.name}", *aktion,
                "--source", f"/beleg/{pdf.name}"]
    return None


def validator_jar() -> Path | None:
    pfad = os.environ.get("MUSTANG_CLI_JAR", "").strip()
    if not pfad:
        return None
    jar = Path(pfad)
    return jar if jar.is_file() else None


def validieren(pdf: Path) -> Befund:
    jar = validator_jar()
    befehl = validator_befehl(jar, pdf) if jar else None
    if befehl is None:
        pytest.skip("Mustang-Validator nicht verfuegbar (MUSTANG_CLI_JAR, Java)")
    lauf = subprocess.run(befehl, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=ZEITLIMIT, cwd=str(pdf.parent))
    befund = bericht_lesen(lauf.stdout)
    if lauf.returncode != 0 and befund.gueltig:
        # Exit-Code und Bericht widersprechen sich - dann zaehlt der Fehler.
        befund.fehler.append(f"Exit-Code {lauf.returncode}: {lauf.stderr[-1500:]}")
    return befund


BERICHT_GUELTIG = """Validating...
<?xml version="1.0" encoding="UTF-8"?>
<validation filename="r.pdf" datetime="2026-10-21 10:00:00"><pdf><report>
<summary status="valid"/></report></pdf>
<xml><info><version>2</version><profile>urn:cen.eu:en16931:2017#compliant#urn:factur-x.eu:1p0:basic</profile></info>
<messages><notice type="27" location="/rsm:CrossIndustryInvoice" criterion="x">[BR-DE-1] Hinweis</notice>
<warning type="28">Eine Warnung</warning></messages><summary status="valid"/></xml>
<summary status="valid"/></validation>
"""

BERICHT_FEHLER = """<validation filename="s.pdf" datetime="2026-10-21 10:00:00">
<pdf>ValidationResult [flavour=1b, totalAssertions=7313, assertions=[TestAssertion [ruleId=RuleId [specification=ISO 19005-1:2005, clause=6.1.4, testNumber=3], status=failed, message=Xref streams shall not be used, location=Location [level=CosDocument, context=root/document[0]], locationContext=null, errorMessage=The document uses xref streams]], isCompliant=false]
<messages><error type="23">Not a PDF/A-3</error></messages><summary status="invalid"/></pdf>
<xml><messages>
<error type="24" location="/rsm:CrossIndustryInvoice/rsm:SupplyChainTradeTransaction/ram:IncludedSupplyChainTradeLineItem[1]" criterion="not(. &lt; 0)">[BR-27]-The Item net price (BT-146) shall NOT be negative.</error>
</messages><summary status="invalid"/></xml>
<messages><error type="24" location="/rsm:CrossIndustryInvoice/rsm:SupplyChainTradeTransaction/ram:IncludedSupplyChainTradeLineItem[1]" criterion="not(. &lt; 0)">[BR-27]-The Item net price (BT-146) shall NOT be negative.</error></messages>
<summary status="invalid"/></validation>"""


def test_bericht_gueltig_mit_hinweis_und_warnung():
    befund = bericht_lesen(BERICHT_GUELTIG)
    assert befund.gueltig and befund.status == "valid"
    assert befund.fehler == []
    assert befund.warnungen == ["Eine Warnung (type 28)"]
    assert len(befund.hinweise) == 1 and "[BR-DE-1]" in befund.hinweise[0]


def test_bericht_mit_fehler_nennt_die_regel_einmal():
    befund = bericht_lesen(BERICHT_FEHLER)
    assert not befund.gueltig and befund.status == "invalid"
    assert befund.fehler[0] == "Not a PDF/A-3 (type 23)"
    assert len(befund.fehler) == 2
    assert befund.fehler[1].startswith("[BR-27]-The Item net price")
    assert "IncludedSupplyChainTradeLineItem[1]" in befund.fehler[1]
    assert befund.pdfa_regeln == ["ISO 19005-1:2005 6.1.4-3: Xref streams shall not be used"]


def test_ungueltig_auch_ohne_fehlerzeile():
    """Der Status zaehlt, auch wenn keine Meldung dabeisteht."""
    befund = bericht_lesen('<validation><summary status="invalid"/></validation>')
    assert not befund.gueltig


def test_ohne_bericht_kein_stilles_gruen():
    with pytest.raises(AssertionError, match="Kein Validierungsbericht"):
        bericht_lesen("Exception in thread main java.lang.OutOfMemoryError")


def test_befehl_mit_java_und_mit_docker(monkeypatch, tmp_path):
    jar = tmp_path / "m" / "Mustang-CLI-2.26.0.jar"
    pdf = tmp_path / "b" / "Rechnung.pdf"
    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}" if name == "java" else None)
    befehl = validator_befehl(jar, pdf)
    assert befehl[:1] == ["java"] and befehl[-2:] == ["--source", str(pdf)]
    assert ["--action", "validate"] == befehl[befehl.index("--action"):befehl.index("--action") + 2]

    monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/docker" if name == "docker" else None)
    monkeypatch.delenv("MUSTANG_DOCKER_IMAGE", raising=False)
    assert validator_befehl(jar, pdf) is None
    monkeypatch.setenv("MUSTANG_DOCKER_IMAGE", "eclipse-temurin:21-jre")
    befehl = validator_befehl(jar, pdf)
    assert befehl[:3] == ["docker", "run", "--rm"]
    assert "eclipse-temurin:21-jre" in befehl
    assert befehl[-2:] == ["--source", "/beleg/Rechnung.pdf"]
    assert f"/mustang/{jar.name}" in befehl


# ---------------------------------------------------------------------------
# Teil 2: Rechnung, Gutschrift und Storno aus der API durch den Validator
# ---------------------------------------------------------------------------

#: Platzhalter, falls die Firmendaten fuer die E-Rechnung nicht reichen.
#: Die IBAN ist die Beispiel-IBAN mit gueltiger Pruefziffer.
FIRMA_PLATZHALTER = {
    "vat_id": "DE123456789",
    "iban": "DE02120300000000202051",
    "bic": "BYLADEM1001",
    "bank_name": "Testbank",
}

FARBE = f"fz-evalid-{uuid.uuid4().hex[:6]}"


def _aufraeumen_direkt():
    """Rechnungen, Storno und Gutschrift dieses Laufs aus der Datenbank: eine
    stornierte oder gutgeschriebene Rechnung loescht die API nicht (CLAUDE.md
    5.6a). Gefiltert hart ueber `MARKE`."""
    url = os.environ.get("MONGO_URL")
    if not url:
        return
    try:
        from pymongo import MongoClient

        client = MongoClient(url, serverSelectionTimeoutMS=3000)
        try:
            db = client[os.environ.get("DB_NAME", "business_central")]
            ids = [r["id"] for r in db.invoices.find({"notes": {"$regex": MARKE}}, {"id": 1})]
            ids += [r["id"] for r in db.invoices.find(
                {"storno_of_invoice_id": {"$in": ids}}, {"id": 1})]
            db.credit_notes.delete_many({"original_invoice_id": {"$in": ids}})
            db.invoices.delete_many({"id": {"$in": ids}})
        finally:
            client.close()
    except Exception:  # noqa: BLE001 - Aufraeumen darf den Lauf nicht kippen
        pass


@pytest.fixture(scope="module")
def validator():
    """Vor allen Testdaten: ohne Validator wird nichts angelegt."""
    jar = validator_jar()
    if jar is None:
        pytest.skip("MUSTANG_CLI_JAR nicht gesetzt oder Datei fehlt")
    if validator_befehl(jar, jar) is None:
        pytest.skip("Kein Java im PATH und kein MUSTANG_DOCKER_IMAGE")
    return jar


@pytest.fixture(scope="module")
def daten(validator):
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL nicht gesetzt")
    from tests._testdaten import Testdaten, sitzung
    d = Testdaten(sitzung(), "TEST_EValid")
    yield d
    _aufraeumen_direkt()
    d.aufraeumen()


@pytest.fixture(scope="module")
def firma(daten):
    """Firmendaten, mit denen eine E-Rechnung entsteht - danach wie vorher."""
    alt = daten.lesen("/api/company-settings")
    fehlend = {}
    if not (alt.get("vat_id") or alt.get("tax_number")):
        fehlend["vat_id"] = FIRMA_PLATZHALTER["vat_id"]
    if not alt.get("iban"):
        fehlend.update({k: FIRMA_PLATZHALTER[k] for k in ("iban", "bic", "bank_name")
                        if not alt.get(k)})
    if fehlend:
        r = daten.s.put(f"{BASE_URL}/api/company-settings", json={**alt, **fehlend}, timeout=30)
        assert r.status_code == 200, r.text
    yield {**alt, **fehlend}
    if fehlend:
        daten.s.put(f"{BASE_URL}/api/company-settings", json=alt, timeout=30)


@pytest.fixture(scope="module")
def farbe_mit_faktor(daten):
    """Farbanzahl-Option mit Klischee-Faktor 3 (wie `test_storno_pdf`)."""
    import copy
    original = daten.lesen("/api/product-settings")
    optionen = copy.deepcopy(original.get("color_count_options") or [])
    neu = optionen + [{"value": FARBE, "label": "3 Klischees (Validator)", "translations": {},
                       "cliche_multiplier": 3, "is_active": True}]
    r = daten.s.put(f"{BASE_URL}/api/product-settings", json={"color_count_options": neu},
                    timeout=30)
    assert r.status_code == 200, r.text
    yield FARBE
    daten.s.put(f"{BASE_URL}/api/product-settings", json={"color_count_options": optionen},
                timeout=30)


def _positionen(produkt: dict) -> list:
    """Zwei Positionen auf 19 und 7 %, die erste mit Klischee (Faktor 3)."""
    return [
        {"article_id": produkt["id"], "article_name": "Klappenbeutel",
         "article_number": "9100001", "quantity": 30000, "price_per_1000": 74.79,
         "total_price": 2243.70, "tax_rate": 19, "cliche_costs": 45.5,
         "color_count": FARBE, "width": 385, "length": 580, "material": "ldpe",
         "material_thickness": 40},
        {"article_id": produkt["id"], "article_name": "Flachbeutel",
         "article_number": "9100002", "quantity": 62000, "price_per_1000": 47.75,
         "total_price": 2960.50, "tax_rate": 7, "width": 300, "length": 500},
    ]


@pytest.fixture(scope="module")
def belege(daten, firma, farbe_mit_faktor):
    """Rechnung A mit Gutschrift, Rechnung B mit Storno - beide mit Klischee
    (Faktor 3), Fracht (aufgeteilt auf 19 und 7 %) und zwei Steuersaetzen.
    Dazu eine Rechnung an einen steuerfreien Kunden in Oesterreich mit
    USt-IdNr. und Lieferadresse in Graz: innergemeinschaftliche Lieferung
    (Kategorie K), Lieferland Pflicht (BR-IC-12)."""
    s = daten.s
    kunde = daten.kunde(vat_id="DE811203633")
    kunde_eu = daten.kunde(
        vat_id="ATU12345678", is_vat_free=True,
        billing_address={"address_type": "billing", "street": "Ringstrasse 1",
                         "postal_code": "1010", "city": "Wien", "country": "Österreich"},
        delivery_addresses=[{"address_type": "delivery", "company": "Lager Graz",
                             "street": "Lagerweg 2", "postal_code": "8010", "city": "Graz",
                             "country": "Österreich"}])
    produkt = daten.artikel(customs_tariff_number="3923 21 00")

    def rechnung(text: str, an: dict | None = None) -> dict:
        r = s.post(f"{BASE_URL}/api/invoices", timeout=30, json={
            "invoice_type": "outgoing", "customer_id": (an or kunde)["id"],
            "payment_terms": "net_30",
            "notes": f"{MARKE} {text}", "transport_costs": 35.55,
            "transport_provider": "Spedition Nord", "delivery_terms": "frei Haus",
            "items": _positionen(produkt),
        })
        assert r.status_code in (200, 201), r.text
        return r.json()

    rechnung_a = rechnung("Rechnung mit Gutschrift")
    positionen = rechnung_a["items"]
    r = s.post(f"{BASE_URL}/api/credit-notes", timeout=30, json={
        "original_invoice_id": rechnung_a["id"], "reason": "return",
        "settlement_type": "verrechnung", "reason_description": "Ruecksendung",
        "transport_costs": 35.55, "transport_provider": "Spedition Nord",
        "items": [{k: p.get(k) for k in (
            "article_id", "article_name", "article_number", "quantity", "price_per_1000",
            "total_price", "tax_rate", "cliche_costs", "color_count", "width", "length")}
            | {"invoice_item_id": p["id"]} for p in positionen],
    })
    assert r.status_code == 200, r.text
    gutschrift = r.json()

    rechnung_b = rechnung("Rechnung mit Storno")
    r = s.post(f"{BASE_URL}/api/invoices/{rechnung_b['id']}/storno", timeout=30)
    assert r.status_code == 200, r.text
    storno = r.json()
    rechnung_eu = rechnung("Rechnung an steuerfreien EU-Kunden", an=kunde_eu)
    return {
        "rechnung": f"/api/invoices/{rechnung_a['id']}/pdf",
        "gutschrift": f"/api/credit-notes/{gutschrift['id']}/pdf",
        "storno": f"/api/invoices/{storno['id']}/pdf",
        "eu_rechnung": f"/api/invoices/{rechnung_eu['id']}/pdf",
    }


@pytest.mark.parametrize("belegart", ["rechnung", "gutschrift", "storno", "eu_rechnung"])
def test_e_rechnung_besteht_den_validator(daten, belege, belegart, tmp_path):
    r = daten.s.get(f"{BASE_URL}{belege[belegart]}", timeout=120)
    assert r.status_code == 200, r.text[:300]
    from urllib.parse import unquote
    assert r.headers.get("X-EInvoice-Status") == "zugferd", (
        "PDF ohne factur-x.xml: " + unquote(r.headers.get("X-EInvoice-Errors", "")))
    pdf = tmp_path / f"{belegart}.pdf"
    pdf.write_bytes(r.content)

    befund = validieren(pdf)
    for warnung in befund.warnungen:
        warnings.warn(f"Mustang ({belegart}): {warnung}", UserWarning, stacklevel=1)
    assert befund.gueltig, (
        f"{belegart}: Validator meldet {befund.status or 'keinen Status'} mit "
        f"{len(befund.fehler)} Fehler(n) ({len(befund.hinweise)} Hinweis(e) nicht gezaehlt):\n"
        + "\n".join(f"- {f}" for f in befund.fehler)
        + ("\nveraPDF:\n" + "\n".join(f"  - {r}" for r in befund.pdfa_regeln)
           if befund.pdfa_regeln else ""))
