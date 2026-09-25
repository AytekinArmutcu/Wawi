"""
Konfiguration ist Admins vorbehalten und wird geprueft (AUDIT.md #11).

An den Geschaeftsregeln haengen Nummernkreise, DATEV-Konten samt Berater- und
Mandantennummer, Materialdichten und die Gewichtsformel. Bis 2026-09-09 durfte
das **jeder angemeldete Mitarbeiter** aendern, und der Rumpf ging als rohes
`dict` per `$set` in die Datenbank.

Die E-Mail-Anlagen gehen mit jedem Angebot und jeder Rechnung an Kunden
(z. B. die AGB). Geprueft wurde davon nur die Dateiendung - der Inhalt konnte
beliebig sein.

Reiner Unit-Test, keine Datenbank.
"""
import base64
import os
import sys
from pathlib import Path

import pytest
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from routes.settings import (  # noqa: E402
    BUSINESS_RULE_BLOCKS,
    _pruefe_nummernkreise,
    _pruefe_pdf_anlage,
)

WURZEL = Path(__file__).resolve().parents[2]


# ---------------------------------------------------------------------------
# Nummernkreis-Praefixe
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("praefix", ["AR", "ANG", "BEST", "PRJ", "K", "INV", "A1"])
def test_gueltige_praefixe(praefix):
    _pruefe_nummernkreise({"invoice_outgoing": {"prefix": praefix}})


@pytest.mark.parametrize("praefix", [
    "../../etc",        # Pfad - landet im Dateinamen des erzeugten PDFs
    "..",
    "a/b",
    "mit leerzeichen",
    "kleinbuchstaben",
    "ZUUUUULANG",
    "",
    123,
    None if False else "AR-",   # Bindestrich waere in der Nummer mehrdeutig
])
def test_ungueltige_praefixe(praefix):
    with pytest.raises(HTTPException) as exc:
        _pruefe_nummernkreise({"invoice_outgoing": {"prefix": praefix}})
    assert exc.value.status_code == 422


def test_praefix_mit_pfad_ist_der_kern():
    """Das Praefix wandert in den Dateinamen des PDFs (AUDIT.md #28)."""
    with pytest.raises(HTTPException):
        _pruefe_nummernkreise({"quote": {"prefix": "../../app/routes/x"}})


def test_eintrag_ohne_praefix_ist_erlaubt():
    """Ein Block darf andere Felder tragen, ohne ein Praefix zu setzen."""
    _pruefe_nummernkreise({"invoice_outgoing": {"start": 100}})


def test_keine_nummernkreise_ist_kein_fehler():
    _pruefe_nummernkreise(None)


@pytest.mark.parametrize("kaputt", ["kein dict", 5, ["liste"]])
def test_nummernkreise_muessen_ein_objekt_sein(kaputt):
    with pytest.raises(HTTPException):
        _pruefe_nummernkreise(kaputt)


# ---------------------------------------------------------------------------
# Bloecke der Geschaeftsregeln
# ---------------------------------------------------------------------------

def test_bekannte_bloecke_sind_vollstaendig():
    """Die im echten Dokument vorhandenen Bloecke muessen erlaubt sein -
    sonst schlaegt das Speichern der Einstellungsseite fehl."""
    im_betrieb = {
        "cliche_cost_rounding", "die_cut_mapping", "druck_mapping",
        "extra_beutel_rules", "folientyp_mapping", "material_mapping",
        "number_sequences", "parcel_shipping", "print_cost_defaults",
        "unit_settings", "weight_calculation",
    }
    assert im_betrieb <= BUSINESS_RULE_BLOCKS
    assert "datev" in BUSINESS_RULE_BLOCKS


# ---------------------------------------------------------------------------
# E-Mail-Anlagen
# ---------------------------------------------------------------------------

class Anlage:
    def __init__(self, filename, file_data):
        self.filename = filename
        self.file_data = file_data


def _pdf(groesse: int = 100) -> str:
    return base64.b64encode(b"%PDF-1.4" + b"x" * groesse).decode()


def test_echtes_pdf_geht_durch():
    _pruefe_pdf_anlage(Anlage("AGB.pdf", _pdf()))


def test_falsche_endung():
    with pytest.raises(HTTPException) as exc:
        _pruefe_pdf_anlage(Anlage("AGB.exe", _pdf()))
    assert exc.value.status_code == 400


def test_inhalt_ist_kein_pdf():
    """Der Kern: `AGB.pdf` mit ganz anderem Inhalt ging vorher an jeden Kunden."""
    fremd = base64.b64encode(b"<html><script>nicht harmlos</script></html>").decode()
    with pytest.raises(HTTPException) as exc:
        _pruefe_pdf_anlage(Anlage("AGB.pdf", fremd))
    assert exc.value.status_code == 422
    assert "keine PDF" in exc.value.detail


def test_kaputte_base64_daten():
    with pytest.raises(HTTPException) as exc:
        _pruefe_pdf_anlage(Anlage("AGB.pdf", "das ist kein base64!!!"))
    assert exc.value.status_code == 422


def test_zu_grosse_anlage():
    from routes.settings import MAX_ANLAGE_BYTES
    with pytest.raises(HTTPException) as exc:
        _pruefe_pdf_anlage(Anlage("AGB.pdf", _pdf(MAX_ANLAGE_BYTES + 1)))
    assert exc.value.status_code == 413


def test_grenze_passt_ins_mongo_dokument():
    """AUDIT.md #112: die Anlage liegt als Base64 im Dokument, und das fasst
    16 MB. Mit 25 MB endeten 12-25 MB grosse Anlagen in einem 500."""
    from routes.settings import MAX_ANLAGE_BYTES
    base64_laenge = (MAX_ANLAGE_BYTES + 2) // 3 * 4
    assert base64_laenge + 64 * 1024 < 16 * 1024 * 1024


def test_zwoelf_mb_werden_abgelehnt():
    """Der Fall aus dem Befund - vorher ein 500 beim Speichern."""
    with pytest.raises(HTTPException) as exc:
        _pruefe_pdf_anlage(Anlage("AGB.pdf", _pdf(12 * 1024 * 1024)))
    assert exc.value.status_code == 413


def test_groesse_vor_dem_dekodieren(monkeypatch):
    """Zu grosse Daten werden abgelehnt, bevor sie dekodiert im Speicher liegen."""
    import routes.settings as settings

    def nicht_dekodieren(*a, **kw):
        raise AssertionError("zu grosse Anlage wurde dekodiert")
    monkeypatch.setattr(settings.base64, "b64decode", nicht_dekodieren)
    with pytest.raises(HTTPException) as exc:
        _pruefe_pdf_anlage(Anlage("AGB.pdf", "A" * (settings.MAX_ANLAGE_BYTES * 2)))
    assert exc.value.status_code == 413


def test_groesse_kommt_aus_den_daten():
    """`file_size` aus dem Request ist nur eine Behauptung des Browsers."""
    assert _pruefe_pdf_anlage(Anlage("AGB.pdf", _pdf(100))) == len(b"%PDF-1.4") + 100


def test_ohne_daten_nur_endungspruefung():
    """Beim Umbenennen ohne neuen Inhalt gibt es nichts zu pruefen."""
    _pruefe_pdf_anlage(Anlage("AGB.pdf", None))


# ---------------------------------------------------------------------------
# Admin-Gate am Endpunkt
# ---------------------------------------------------------------------------

def test_geschaeftsregeln_verlangen_admin():
    from server import app
    from _routen import abhaengigkeiten, api_routen

    for route in api_routen(app):
        if getattr(route, "path", "") == "/api/settings/business-rules" and "PUT" in route.methods:
            namen = abhaengigkeiten(route)
            assert "require_admin" in namen, f"kein Admin-Gate, nur: {namen}"
            return
    pytest.fail("PUT /api/settings/business-rules nicht gefunden")


def test_oberflaeche_zeigt_die_seite_nur_admins():
    """Sonst saehe ein Mitarbeiter die Seite und bekaeme beim Speichern 403."""
    app_js = (WURZEL / "frontend/src/App.js").read_text(encoding="utf-8")
    stelle = app_js.index('path="/settings/business-rules"')
    assert "adminOnly" in app_js[stelle:stelle + 400]

    sidebar = (WURZEL / "frontend/src/components/Sidebar.js").read_text(encoding="utf-8")
    zeile = next(z for z in sidebar.splitlines() if "/settings/business-rules" in z)
    assert "adminOnly: true" in zeile
