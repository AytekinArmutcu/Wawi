"""
Nachschlagedaten lesen darf jeder Angemeldete; die Seiten ueberleben, wenn
eine davon fehlt (2026-10-12).

Bis dahin hing alles aus `routes/settings.py` am Waechter `settings`. Ein
Mitarbeiter ohne "Einstellungen ansehen" (im Mitarbeiterformular
standardmaessig aus) bekam auf die Produkteinstellungen ein 403. Mehrere
Seiten holten sie in einem `Promise.all` ohne eigenes `.catch`, und das 403
riss das Laden der ganzen Seite mit:
- die Verkaufsanfragen standen leer da (im Browser nachgestellt),
- ebenso Einkaufsanfragen, das Formular "Neues Angebot", die Buchhaltung und
  die Schnellbestellung,
- die Detailseite einer Verkaufsanfrage meldete "konnte nicht geladen werden"
  und sprang zurueck auf die Liste.
Dazu fehlten Notizvorlagen, E-Mail-Anlagen, Gewichtsberechnung,
Frei-Haus-Grenze, die Zuordnungen der Preiskalkulation und der Absender auf
Lieferschein und Fracht.

Jetzt:
- `settings.lese_router` gibt Produkteinstellungen, Notizvorlagen und die
  Liste der E-Mail-Anlagen ohne Modul-Waechter heraus, dazu den Auszug
  `GET /business-rules/forms` (`FORMULAR_REGELN`, je Block mit Leserecht).
  Die ganzen Geschaeftsregeln (DATEV, Nummernkreise, Druckkosten) und die
  Firmendaten bleiben hinter `settings`.
- Lieferschein und Fracht holen den Absender aus `/public/imprint`.
- Ein Nachschlageabruf in einem `Promise.all` traegt sein eigenes `.catch`.
"""
import asyncio
import os
import re
import sys
import uuid
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

SRC = Path(__file__).resolve().parents[2] / "frontend" / "src"
BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
braucht_api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")
ADMIN = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}
PASSWORT = "Nachschlagen-" + uuid.uuid4().hex[:10]

#: Was aus `routes/settings.py` ohne "Einstellungen ansehen" lesbar ist.
FREI_LESBAR = {
    ("GET", "/api/product-settings"),
    ("GET", "/api/note-templates"),
    ("GET", "/api/note-templates/all"),
    ("GET", "/api/email-attachments/list"),
    ("GET", "/api/business-rules/forms"),
}


# ---------------------------------------------------------------------------
# Router
# ---------------------------------------------------------------------------

def _settings_routen():
    from _routen import abhaengigkeiten, api_routen
    from server import app

    ergebnis = []
    for route in api_routen(app):
        if getattr(route.endpoint, "__module__", "") != "routes.settings":
            continue
        for methode in route.methods or ():
            if methode != "HEAD":
                ergebnis.append(((methode, route.path), abhaengigkeiten(route)))
    return ergebnis


def test_lese_router_kennt_nur_get():
    from routes.settings import lese_router

    assert {m for r in lese_router.routes for m in r.methods} <= {"GET", "HEAD"}
    assert {("GET", "/api" + r.path) for r in lese_router.routes} == FREI_LESBAR


def test_nur_die_nachschlagedaten_sind_ohne_waechter():
    routen = _settings_routen()
    assert len(routen) >= 20, len(routen)  # Selbstprobe: der ganze Router
    ohne = {k for k, abh in routen if "_dep" not in abh}
    assert ohne == FREI_LESBAR
    for schluessel, abh in routen:
        if schluessel in FREI_LESBAR:
            assert "get_current_user" in abh, schluessel


def test_die_liste_der_anlagen_kommt_vor_dem_platzhalter():
    """Sonst faengt `/email-attachments/{attachment_id}` (mit Waechter) `/list` ab."""
    pfade = [k[1] for k, _ in _settings_routen() if k[0] == "GET"]
    assert pfade.index("/api/email-attachments/list") < pfade.index("/api/email-attachments/{attachment_id}")


# ---------------------------------------------------------------------------
# Der Auszug aus den Geschaeftsregeln
# ---------------------------------------------------------------------------

def test_der_auszug_gibt_nie_datev_oder_nummernkreise_heraus():
    from routes.settings import BUSINESS_RULE_BLOCKS, FORMULAR_REGELN

    assert set(FORMULAR_REGELN) <= BUSINESS_RULE_BLOCKS
    assert not {"datev", "number_sequences"} & set(FORMULAR_REGELN)


class _Sammlung:
    def __init__(self, doc):
        self.doc = doc

    async def find_one(self, *args, **kwargs):
        return dict(self.doc) if self.doc else None


class _Db:
    def __init__(self, doc):
        self.business_rules = _Sammlung(doc)


def _auszug(monkeypatch, doc, rolle="employee", **rechte):
    from models.user import User, UserPermissions
    from routes import settings

    monkeypatch.setattr(settings, "get_db", lambda: _Db(doc))
    nutzer = User(email="nachschlagen@example.com", role=rolle,
                  permissions=UserPermissions(**rechte))
    return asyncio.run(settings.get_business_rules_for_forms(current_user=nutzer))


def test_der_auszug_folgt_den_leserechten(monkeypatch):
    from routes.settings import BUSINESS_RULE_BLOCKS

    alle = {block: {"block": block} for block in BUSINESS_RULE_BLOCKS}
    alle["_id"] = "x"
    immer = {"weight_calculation", "folientyp_mapping"}
    kalkulation = {"print_cost_defaults", "extra_beutel_rules", "material_mapping", "druck_mapping"}

    assert set(_auszug(monkeypatch, alle)) == immer
    assert set(_auszug(monkeypatch, alle, can_view_sales=True)) == immer | {"parcel_shipping"}
    assert set(_auszug(monkeypatch, alle, can_view_purchase=True)) == immer | kalkulation
    admin = _auszug(monkeypatch, alle, rolle="admin")
    assert set(admin) == immer | kalkulation | {"parcel_shipping"}
    assert admin["weight_calculation"] == {"block": "weight_calculation"}


def test_der_auszug_ohne_gespeicherte_regeln(monkeypatch):
    # Die Vorgabe kennt nur die Klischee-Rundung, die keine Arbeitsseite liest.
    assert _auszug(monkeypatch, None, rolle="admin") == {}


# ---------------------------------------------------------------------------
# Sucher ueber das Frontend
# ---------------------------------------------------------------------------

def _frontend():
    for datei in sorted([*SRC.rglob("*.js"), *SRC.rglob("*.jsx")]):
        if ".test." not in datei.name:
            yield datei.relative_to(SRC).as_posix(), datei.read_text(encoding="utf-8")


AUFRUF = re.compile(r"apiClient\.get\(\s*['`](/[^'`?$]*)")
EINSTELLUNGSSEITEN = ("components/settings/", "components/company-settings/")


def test_ganze_regeln_und_firmendaten_nur_in_den_einstellungen():
    fremd = [f"{rel}: {m.group(1)}" for rel, text in _frontend()
             if not rel.startswith(EINSTELLUNGSSEITEN)
             for m in AUFRUF.finditer(text)
             if m.group(1) in ("/settings/business-rules", "/company-settings")]
    assert not fremd, fremd


def test_arbeitsseiten_lesen_nur_freigegebene_bloecke():
    """Liest eine Seite ausserhalb der Einstellungen einen weiteren Block, muss
    er in `FORMULAR_REGELN` - sonst fehlt er im Auszug still."""
    from routes.settings import BUSINESS_RULE_BLOCKS, FORMULAR_REGELN

    gelesen = {}
    for rel, text in _frontend():
        if rel.startswith(EINSTELLUNGSSEITEN):
            continue
        for block in BUSINESS_RULE_BLOCKS:
            if re.search(rf"\.{block}\b", text):
                gelesen.setdefault(block, []).append(rel)
    assert {"weight_calculation", "parcel_shipping", "print_cost_defaults"} <= set(gelesen)
    fehlt = {b: d for b, d in gelesen.items() if b not in FORMULAR_REGELN}
    assert not fehlt, fehlt


#: Abrufe, ohne die eine Seite trotzdem arbeiten kann - Beschriftungen,
#: Vorlagen, Regeln. Die Hauptdaten der Seite gehoeren nicht dazu.
NACHSCHLAGEN = ("/product-settings", "/business-rules/forms", "/settings/business-rules",
                "/product-templates", "/note-templates", "/email-attachments/list",
                "/public/imprint", "/company-settings")


def _klammer_ende(text, start):
    """Index hinter der Klammer, die zu `text[start]` gehoert; Zeichenketten zaehlen nicht."""
    tiefe, i, zeichen = 0, start, None
    while i < len(text):
        c = text[i]
        if zeichen:
            if c == "\\":
                i += 2
                continue
            if c == zeichen:
                zeichen = None
        elif c in "'\"`":
            zeichen = c
        elif c in "([{":
            tiefe += 1
        elif c in ")]}":
            tiefe -= 1
            if tiefe == 0:
                return i + 1
        i += 1
    return len(text)


def ungeschuetzt(text):
    """Nachschlageabrufe in einem `Promise.all` ohne eigenes `.catch`."""
    funde, bloecke = [], 0
    for m in re.finditer(r"Promise\.all\(", text):
        ende = _klammer_ende(text, m.end() - 1)
        for aufruf in AUFRUF.finditer(text, m.end(), ende):
            if not aufruf.group(1).startswith(NACHSCHLAGEN):
                continue
            bloecke += 1
            hinter = _klammer_ende(text, text.index("(", aufruf.start()))
            if not re.match(r"\s*\.catch\(", text[hinter:]):
                funde.append(aufruf.group(1))
    return funde, bloecke


def test_nachschlagen_im_promise_all_reisst_die_seite_nicht_mit():
    """Die Einstellungsseiten zaehlen nicht: dort sind Templates und Regeln
    die Hauptdaten der Seite, kein Nachschlagewert."""
    funde, gesamt = [], 0
    for rel, text in _frontend():
        if rel.startswith(EINSTELLUNGSSEITEN):
            continue
        ohne, anzahl = ungeschuetzt(text)
        gesamt += anzahl
        funde += [f"{rel}: {pfad}" for pfad in ohne]
    assert gesamt >= 10, gesamt  # Selbstprobe: der Sucher sieht die Stellen
    assert not funde, "Nachschlageabruf ohne eigenes .catch im Promise.all:\n  " + "\n  ".join(funde)


def test_der_sucher_sieht_den_alten_fall():
    alt = """const [a, b] = await Promise.all([
        apiClient.get('/sales-inquiries'), apiClient.get(`/x/${id}`),
        apiClient.get('/product-settings'),
        apiClient.get('/users').catch(() => ({ data: [] })),
      ]);"""
    assert ungeschuetzt(alt) == (["/product-settings"], 1)
    neu = alt.replace("apiClient.get('/product-settings'),",
                      "apiClient.get('/product-settings').catch(ladefehler(toast, 'X', { data: null })),")
    assert ungeschuetzt(neu) == ([], 1)


def test_lieferschein_und_fracht_nehmen_die_oeffentlichen_felder():
    from routes.oeffentlich import OEFFENTLICHE_FELDER

    for rel in ("components/logistics/DeliveryNoteTab.js",
                "components/logistics/freight/useFreightData.js"):
        assert "'/public/imprint'" in (SRC / rel).read_text(encoding="utf-8"), rel
    lieferschein = (SRC / "components/logistics/DeliveryNoteTab.js").read_text(encoding="utf-8")
    gelesen = set(re.findall(r"companyData\?\.([a-z_]+)", lieferschein))
    assert gelesen and gelesen <= set(OEFFENTLICHE_FELDER), gelesen
    fracht = "".join((SRC / "components/logistics/freight" / n).read_text(encoding="utf-8")
                     for n in ("FreightFormModal.jsx", "useFreightData.js"))
    gelesen = set(re.findall(r"companySettings\??\.([a-z_]+)", fracht))
    assert gelesen and gelesen <= set(OEFFENTLICHE_FELDER), gelesen


# ---------------------------------------------------------------------------
# Gegen die laufende API: Mitarbeiter mit Verkaufsrecht, ohne Einstellungen
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def admin():
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN, timeout=30)
    assert r.status_code == 200, r.text
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    angelegt = []
    yield s, angelegt
    for nutzer_id in angelegt:
        s.delete(f"{BASE_URL}/api/users/{nutzer_id}", timeout=30)


@pytest.fixture(scope="module")
def verkauf(admin):
    s, angelegt = admin
    email = f"nachschlagen-{uuid.uuid4().hex[:8]}@example.com"
    r = s.post(f"{BASE_URL}/api/auth/register", json={
        "email": email, "password": PASSWORT, "role": "employee",
        "first_name": "Nachschlagen", "last_name": "Test",
        "permissions": {"can_view_sales": True, "can_create_sales": True,
                        "can_view_settings": False, "can_edit_settings": False},
    }, timeout=30)
    assert r.status_code in (200, 201), r.text
    angelegt.append(r.json()["id"])
    m = requests.Session()
    r = m.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": PASSWORT}, timeout=30)
    assert r.status_code == 200, r.text
    m.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    return m


@braucht_api
def test_mitarbeiter_liest_die_nachschlagedaten(verkauf):
    for _, pfad in sorted(FREI_LESBAR):
        r = verkauf.get(f"{BASE_URL}{pfad}", timeout=30)
        assert r.status_code == 200, f"{pfad}: {r.status_code} {r.text}"
    auszug = verkauf.get(f"{BASE_URL}/api/business-rules/forms", timeout=30).json()
    assert set(auszug) <= {"weight_calculation", "folientyp_mapping", "parcel_shipping"}, set(auszug)


@braucht_api
def test_regeln_firmendaten_und_aendern_bleiben_zu(verkauf):
    versuche = [
        ("get", "/api/settings/business-rules", None),
        ("get", "/api/company-settings", None),
        ("get", "/api/email-attachments", None),
        ("get", "/api/email-attachments/irgendeine-id", None),
        ("get", "/api/settings/number-sequences/defaults", None),
        ("put", "/api/product-settings", {"material_types": []}),
        ("post", "/api/note-templates", {"name": "TEST_verboten", "text": "x"}),
        ("delete", "/api/note-templates/irgendeine-id", None),
    ]
    for methode, pfad, rumpf in versuche:
        r = getattr(verkauf, methode)(f"{BASE_URL}{pfad}", json=rumpf, timeout=30)
        assert r.status_code == 403, f"{methode.upper()} {pfad}: {r.status_code} {r.text}"


@braucht_api
def test_der_auszug_stimmt_mit_den_regeln_ueberein(admin):
    from routes.settings import FORMULAR_REGELN

    s, _ = admin
    regeln = s.get(f"{BASE_URL}/api/settings/business-rules", timeout=30).json()
    auszug = s.get(f"{BASE_URL}/api/business-rules/forms", timeout=30).json()
    assert auszug == {k: regeln[k] for k in FORMULAR_REGELN if k in regeln}
