"""
Keine stillen Fehler mehr, wo ein Beleg darunter leidet (AUDIT.md #137).

`helpers/templates.load_templates_for_items` schluckte jeden Datenbankfehler
beim Laden der Template-Schnappschuesse mit `except Exception: pass`. PDF und
Mail entstanden dann ohne Feldbeschriftungen, und nirgends stand, warum.
Dazu neun nackte `except:` in `services/email_service.py` - die fangen auch
`CancelledError` und `KeyboardInterrupt`.

Ohne Datenbank: die Sammlung wird durch eine Attrappe ersetzt, die scheitert.
"""
import ast
import asyncio
import logging
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

BACKEND = Path(__file__).resolve().parents[1]


class _Kaputt:
    def find(self, *a, **kw):
        raise RuntimeError("Datenbank kurz weg")


class _DB:
    product_template_versions = _Kaputt()
    product_templates = _Kaputt()


def test_ladefehler_steht_im_log(monkeypatch, caplog):
    from routes.helpers import templates

    monkeypatch.setattr(templates, "get_db", lambda: _DB())
    items = [{"template_id": "t1", "template_version": 2}]
    with caplog.at_level(logging.WARNING):
        ergebnis = asyncio.run(templates.load_templates_for_items(items))
    assert ergebnis == {}, "der Beleg entsteht weiter - nur nicht mehr lautlos"
    assert "Feldbeschriftung" in caplog.text
    assert "Datenbank kurz weg" in caplog.text, "die Ursache gehoert mit ins Log"


def _stille_handler(baum):
    for knoten in ast.walk(baum):
        if not isinstance(knoten, ast.ExceptHandler):
            continue
        if knoten.type is None:
            yield knoten.lineno, "nacktes except:"
            continue
        breit = isinstance(knoten.type, ast.Name) and knoten.type.id in ("Exception", "BaseException")
        if breit and all(isinstance(s, ast.Pass) for s in knoten.body):
            yield knoten.lineno, f"except {knoten.type.id}: pass"


def test_sucher_kein_stiller_fehler():
    """Unter routes/, services/ und utils/: kein nacktes `except:` und kein
    `except Exception: pass`. Wer einen Fehler bewusst uebergeht, faengt ihn
    genau (`except ValueError`) oder protokolliert ihn."""
    funde, handler = [], 0
    for ordner in ("routes", "services", "utils"):
        for datei in (BACKEND / ordner).rglob("*.py"):
            baum = ast.parse(datei.read_text(encoding="utf-8"))
            handler += sum(isinstance(k, ast.ExceptHandler) for k in ast.walk(baum))
            funde += [f"{datei.relative_to(BACKEND)}:{zeile} ({art})" for zeile, art in _stille_handler(baum)]
    assert handler > 50, f"Sucher findet kaum except-Zweige ({handler})"
    assert not funde, funde


def test_sucher_erkennt_die_muster():
    quelle = "try:\n    x()\nexcept:\n    pass\ntry:\n    y()\nexcept Exception:\n    pass\n" \
             "try:\n    z()\nexcept ValueError:\n    pass\n"
    assert [a for _, a in _stille_handler(ast.parse(quelle))] == ["nacktes except:", "except Exception: pass"]


def test_datum_ohne_iso_format_bleibt_text():
    """Der Rueckfall der Datumsformatierung wirkt weiter - jetzt gezielt.

    Bis 2026-10-13 an der Angebotsmail geprueft; die fuehrt seitdem keine
    Belegdaten mehr (CLAUDE.md 5.9c). Die Bestellmail nennt nur noch das
    Versanddatum (`belegdatum`)."""
    from services.email_service import EmailService

    html = EmailService().generate_purchase_order_email_html(
        {"order_number": "BEST-1", "shipping_date": "Ende des Monats", "items": []}, {}, "de")
    assert "dass sie am Ende des Monats bei Ihnen versandt wird." in html
