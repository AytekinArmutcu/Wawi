"""
Serverseitige Rechtepruefung (AUDIT.md #3).

`UserPermissions` hatte 28 Flags, die **kein einziger Endpunkt** je gelesen
hat. Die Rechte wirkten nur im Frontend, und dort nur als Routenfilter: wer
die Adresse eines Endpunkts kannte, kam an allem vorbei.

Reiner Unit-Test, keine Datenbank. Der Wachdienst wird an einer Mini-App
durchgespielt; zusaetzlich wird die echte App daraufhin abgeklopft, dass keine
Route ohne Schutz durchrutscht.
"""
import os
import sys
from pathlib import Path

import pytest
from fastapi import APIRouter, Depends, FastAPI
from starlette.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from models import User, UserPermissions, UserRole  # noqa: E402
from routes.helpers.auth import get_current_user  # noqa: E402
from routes.helpers.permissions import (  # noqa: E402
    MODULE_ACTIONS,
    action_for,
    commission_resolver,
    module_guard,
    permission_flag,
    user_has_permission,
)


def mitarbeiter(**flags) -> User:
    return User(id="u1", email="m@test.de", role=UserRole.EMPLOYEE,
                permissions=UserPermissions(**flags))


ADMIN = User(id="a1", email="a@test.de", role=UserRole.ADMIN)
ALTBESTAND = User(id="l1", email="l@test.de", role=UserRole.EMPLOYEE, permissions=None)


# ---------------------------------------------------------------------------
# Methode + Pfad -> Handlung
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("method, path, erwartet", [
    ("GET", "/api/sales-quotes", "view"),
    ("HEAD", "/api/sales-quotes", "view"),
    ("POST", "/api/sales-quotes", "create"),
    ("POST", "/api/sales-quotes/combine", "create"),
    ("POST", "/api/sales-quotes/{quote_id}/approve", "edit"),
    ("POST", "/api/order-confirmations/{id}/pick-stock", "edit"),
    ("PUT", "/api/invoices/{invoice_id}", "edit"),
    ("PATCH", "/api/invoices/{invoice_id}", "edit"),
    ("DELETE", "/api/sales-quotes/{quote_id}", "delete"),
    ("POST", "/api/customers/bulk-delete", "delete"),        # AUDIT.md #100
    ("POST", "/api/sales-quotes/{id}/delete", "delete"),
    ("PUT", "/api/quote-folders/zuordnung", "edit"),          # Sammelzuordnung
    ("PUT", "/api/order-folders/zuordnung", "edit"),
])
def test_action_for(method, path, erwartet):
    assert action_for(method, path) == erwartet


def test_jede_sammelloeschung_laeuft_unter_loeschen():
    """AUDIT.md #100: `bulk-delete` kam als POST auf eine Sammlung und lief
    damit unter `can_create_*`. Heute pruefen alle drei zusaetzlich auf Admin -
    die naechste ohne diese Pruefung liefe sonst unter dem falschen Recht."""
    from server import app
    from _routen import api_routen

    funde = [r.path for r in api_routen(app)
             if "POST" in r.methods and "delete" in r.path.rstrip("/").rsplit("/", 1)[-1]]
    assert len(funde) >= 3, f"Sucher findet die Sammelloeschungen nicht mehr: {funde}"
    falsch = [pfad for pfad in funde if action_for("POST", pfad) != "delete"]
    assert not falsch, f"Loeschen laeuft unter einem anderen Recht: {falsch}"


def test_post_auf_ressource_ist_kein_anlegen():
    """Eine Freigabe legt nichts an - sie veraendert einen bestehenden Beleg."""
    assert action_for("POST", "/api/sales-quotes/{id}/approve") == "edit"
    assert action_for("POST", "/api/sales-quotes") == "create"


# ---------------------------------------------------------------------------
# Modul + Handlung -> Flag
# ---------------------------------------------------------------------------

def test_flag_fuer_vollstaendige_module():
    assert permission_flag("sales", "delete") == "can_delete_sales"
    assert permission_flag("accounting", "create") == "can_create_accounting"


@pytest.mark.parametrize("modul", ["stock", "settings"])
@pytest.mark.parametrize("aktion", ["create", "delete", "edit"])
def test_schmale_module_fallen_auf_edit(modul, aktion):
    """`stock` und `settings` kennen nur view und edit (models/user.py)."""
    assert permission_flag(modul, aktion) == "can_edit_" + modul


def test_alle_erzeugten_flags_existieren_im_modell():
    """Ein Tippfehler im Flagnamen wuerde sonst stillschweigend alles sperren."""
    bekannt = set(UserPermissions.model_fields)
    for modul in MODULE_ACTIONS:
        for aktion in ("view", "create", "edit", "delete"):
            flag = permission_flag(modul, aktion)
            assert flag in bekannt, flag + " gibt es im Modell nicht"


# ---------------------------------------------------------------------------
# Wer darf was
# ---------------------------------------------------------------------------

def test_admin_darf_alles():
    for flag in UserPermissions.model_fields:
        assert user_has_permission(ADMIN, flag)


def test_mitarbeiter_nur_mit_flag():
    u = mitarbeiter(can_view_sales=True)
    assert user_has_permission(u, "can_view_sales")
    assert not user_has_permission(u, "can_create_sales")
    assert not user_has_permission(u, "can_view_accounting")


def test_altbestand_darf_lesen_aber_nicht_schreiben():
    """Ohne Rechteobjekt gilt dieselbe Regel wie im Frontend."""
    assert user_has_permission(ALTBESTAND, "can_view_sales")
    assert not user_has_permission(ALTBESTAND, "can_delete_sales")


def test_commission_resolver():
    assert commission_resolver("/api/commissions") == "commissions"
    assert commission_resolver("/api/commission-partners/x") == "commissions"
    assert commission_resolver("/api/invoices") is None


# ---------------------------------------------------------------------------
# Der Waechter im Betrieb
# ---------------------------------------------------------------------------

@pytest.fixture
def mini_app():
    """Mini-App mit demselben Waechter wie die echten Router."""
    app = FastAPI()
    r = APIRouter()

    @r.get("/dinge")
    async def liste():
        return {"ok": "view"}

    @r.post("/dinge")
    async def anlegen():
        return {"ok": "create"}

    @r.post("/dinge/{ding_id}/freigeben")
    async def freigeben(ding_id: str):
        return {"ok": "edit"}

    @r.delete("/dinge/{ding_id}")
    async def loeschen(ding_id: str):
        return {"ok": "delete"}

    app.include_router(r, prefix="/api", dependencies=[Depends(module_guard("sales"))])
    return app


def _client(app, user):
    app.dependency_overrides[get_current_user] = lambda: user
    return TestClient(app)


def test_waechter_laesst_mit_recht_durch(mini_app):
    c = _client(mini_app, mitarbeiter(can_view_sales=True))
    assert c.get("/api/dinge").status_code == 200


def test_waechter_sperrt_ohne_recht(mini_app):
    c = _client(mini_app, mitarbeiter(can_view_sales=False))
    r = c.get("/api/dinge")
    assert r.status_code == 403
    assert "can_view_sales" in r.json()["detail"]


def test_lesen_erlaubt_kein_schreiben(mini_app):
    """Der Fall aus dem Befund: sehen duerfen heisst nicht aendern duerfen."""
    c = _client(mini_app, mitarbeiter(can_view_sales=True))
    assert c.get("/api/dinge").status_code == 200
    assert c.post("/api/dinge").status_code == 403
    assert c.delete("/api/dinge/abc").status_code == 403


def test_pfadvorlage_steht_dem_waechter_zur_verfuegung(mini_app):
    """Ohne die Vorlage waere /dinge/abc/freigeben nicht von einer Neuanlage
    zu unterscheiden - die Zuordnung POST->edit haengt genau daran."""
    nur_edit = mitarbeiter(can_view_sales=True, can_edit_sales=True)
    c = _client(mini_app, nur_edit)
    assert c.post("/api/dinge/abc/freigeben").status_code == 200, "edit muss reichen"
    assert c.post("/api/dinge").status_code == 403, "Neuanlage braucht create"


def test_admin_kommt_ueberall_durch(mini_app):
    c = _client(mini_app, ADMIN)
    assert c.get("/api/dinge").status_code == 200
    assert c.post("/api/dinge").status_code == 200
    assert c.delete("/api/dinge/abc").status_code == 200


# ---------------------------------------------------------------------------
# Abdeckung der echten App
# ---------------------------------------------------------------------------

#: Die Endpunkte, die ohne Anmeldung erreichbar sein muessen: der Login, die
#: Angaben fuer Impressum und Datenschutzerklaerung (AUDIT.md #121, was sie
#: herausgeben, prueft `test_oeffentliche_angaben.py`) und Firmenname und Logo
#: fuer Anmeldeseite und Seitenleiste (`test_firmenauftritt.py`).
OEFFENTLICH = {("POST", "/api/auth/login"), ("GET", "/api/public/imprint"),
               ("GET", "/api/public/branding")}


def test_jede_api_route_ist_geschuetzt():
    from server import app as echte_app
    from _routen import abhaengigkeiten, api_routen

    offen = []
    for route in api_routen(echte_app):
        pfad = getattr(route, "path", "") or ""
        if not pfad.startswith("/api"):
            continue
        namen = abhaengigkeiten(route)
        for methode in route.methods:
            if (methode, pfad) in OEFFENTLICH:
                continue
            if not namen:
                offen.append(methode + " " + pfad)

    assert not offen, "Routen ohne jede Zugriffspruefung: " + ", ".join(offen)


def test_fachrouter_tragen_den_waechter():
    """Stichprobe je Modul - eine Route ohne Waechter waere ein Loch."""
    from server import app as echte_app

    stichproben = ["/api/customers", "/api/sales-quotes", "/api/purchase-orders",
                   "/api/invoices", "/api/packing-items", "/api/settings/business-rules"]
    from _routen import abhaengigkeiten, api_routen

    gefunden = {}
    for route in api_routen(echte_app):
        pfad = getattr(route, "path", "")
        if pfad in stichproben:
            gefunden[pfad] = abhaengigkeiten(route)

    for pfad in stichproben:
        assert pfad in gefunden, pfad + " nicht gefunden"
        assert "_dep" in gefunden[pfad], pfad + " traegt keinen Modul-Waechter"
