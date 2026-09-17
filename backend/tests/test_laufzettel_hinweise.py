"""Der Laufzettel sagt dem Lieferanten, was er wissen muss (CLAUDE.md 5.13).

Reine Unit-Tests: keine laufende API, keine Datenbank, **kein `send-email`**
(CLAUDE.md 5.9). Geprueft wird die Ableitung — dass aus einem Kennzeichen der
richtige Satz in der richtigen Sprache wird und dass ein fehlender Laufzettel
kein Fehler ist.

Braucht `JWT_SECRET` im Environment, weil der Import `routes/` nachzieht
(CLAUDE.md 8).
"""
import os
import re
import sys
from pathlib import Path

import pytest

os.environ.setdefault("JWT_SECRET", "test-secret-fuer-den-import")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from utils.laufzettel import (  # noqa: E402
    HINWEISE, NEUTRALE_ETIKETTEN, REIHENFOLGE, etiketten_text, hinweis,
    lieferanten_hinweise, sprache_des_lieferanten,
)
from routes.helpers.laufzettel import angebots_id  # noqa: E402


# ---------------------------------------------------------------------------
# Die Formulierungen
# ---------------------------------------------------------------------------

def test_jedes_kennzeichen_hat_alle_drei_sprachen():
    """Fehlt eine, bekaeme ein Lieferant stillschweigend Deutsch.

    Der Rueckfall ist Absicht (lieber verstaendlich als gar nichts), aber er
    soll nicht zum Normalfall werden, weil jemand eine Sprache vergisst.
    """
    for kennzeichen, texte in HINWEISE.items():
        fehlend = {"de", "en", "tr"} - set(texte)
        assert not fehlend, f"{kennzeichen}: {sorted(fehlend)} fehlt"
        for sprache, text in texte.items():
            assert text.strip(), f"{kennzeichen}/{sprache} ist leer"


def test_die_reihenfolge_kennt_nur_echte_kennzeichen():
    """Sonst stuende ein Kennzeichen in der Reihenfolge, das es nicht gibt."""
    assert set(REIHENFOLGE) <= set(HINWEISE)


def test_unbekannte_sprache_faellt_auf_deutsch():
    assert hinweis("neutral_labels", "fr") == HINWEISE["neutral_labels"]["de"]


def test_unbekanntes_kennzeichen_gibt_leer():
    assert hinweis("gibt-es-nicht", "de") == ""


# ---------------------------------------------------------------------------
# Die Ableitung
# ---------------------------------------------------------------------------

def test_angehaktes_kennzeichen_wird_zum_satz_in_der_lieferantensprache():
    sheet = {"neutral_labels": True}
    assert lieferanten_hinweise(sheet, "tr") == [HINWEISE["neutral_labels"]["tr"]]
    assert lieferanten_hinweise(sheet, "de") == [HINWEISE["neutral_labels"]["de"]]


def test_nicht_angehakt_gibt_keinen_hinweis():
    assert lieferanten_hinweise({"neutral_labels": False}, "tr") == []


def test_ohne_laufzettel_kein_fehler():
    """Eine Bestellung darf ohne Laufzettel entstehen.

    Ein fehlender Laufzettel ist keine Stoerung, sondern eine fehlende Angabe —
    er darf auch **nach** der Bestellung noch kommen und wirkt dann sofort.
    """
    assert lieferanten_hinweise(None, "de") == []
    assert lieferanten_hinweise({}, "de") == []


def test_der_freitext_allein_loest_nichts_aus():
    """Genau darum gibt es das Kennzeichen.

    Stuende die Aussage nur im Freitext, muesste man sie zurueckraten — und bei
    der ersten abweichenden Formulierung stuende auf einer Bestellung nach
    Ostasien keine Etikettenanweisung mehr, ohne dass es jemand merkt.
    """
    assert lieferanten_hinweise({"labels": "neutrale Etiketten, Frei Haus"}, "tr") == []


# ---------------------------------------------------------------------------
# Sprache und Belegbezug
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("stamm,erwartet", [
    ({"language": "tr"}, "tr"),
    ({"language": "TR"}, "tr"),
    ({"language": " en "}, "en"),
    ({"language": "fr"}, "de"),     # unbekannt -> Deutsch
    ({"language": ""}, "de"),
    ({}, "de"),
    (None, "de"),
])
def test_sprache_des_lieferanten(stamm, erwartet):
    assert sprache_des_lieferanten(stamm) == erwartet


@pytest.mark.parametrize("beleg,erwartet", [
    ({"sales_quote_id": "q1"}, "q1"),
    ({"quote_id": "q2"}, "q2"),
    ({"sales_quote_id": "q1", "quote_id": "q2"}, "q1"),   # Bestellfeld zuerst
    ({"sales_quote_id": None, "quote_id": "q2"}, "q2"),   # leer zaehlt nicht
    ({}, None),
    (None, None),
])
def test_angebots_id_findet_den_bezug(beleg, erwartet):
    assert angebots_id(beleg) == erwartet


# ---------------------------------------------------------------------------
# Die Regel selbst
# ---------------------------------------------------------------------------

def test_die_bestellung_speichert_die_hinweise_nicht():
    """Abgeleitet, nicht kopiert — sonst gaebe es doch einen Zeitpunkt.

    Wuerde irgendwo `neutral_labels` **in** die Bestellung geschrieben, haette
    man wieder eine Kopie, die veraltet, und der Laufzettel waere nicht mehr
    die Wahrheit. Der Sucher haelt das fest.
    """
    quelle = (BACKEND / "routes" / "purchase.py").read_text(encoding="utf-8")
    codezeilen = [z for z in quelle.splitlines() if not z.lstrip().startswith("#")]
    code = "\n".join(codezeilen)
    schreibend = re.findall(r'"neutral_labels"\s*:', code)
    assert not schreibend, "neutral_labels wird in purchase.py in einen Beleg geschrieben"


def test_die_migration_ueberschreibt_kein_gesetztes_kennzeichen():
    """Ein bewusst abgewaehltes Kennzeichen bleibt abgewaehlt."""
    quelle = (BACKEND / "scripts" /
              "migrate_running_sheet_neutral_labels.py").read_text(encoding="utf-8")
    assert 'if "neutral_labels" in sheet:' in quelle
    assert "continue" in quelle


# ---------------------------------------------------------------------------
# Die Etiketten-Angabe fuer Verbraucher ohne eigenes Kennzeichen
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("neutral,freitext,erwartet", [
    (True,  "Frei Haus", "neutrale Etiketten, Frei Haus"),
    (True,  None,        "neutrale Etiketten"),
    (True,  "",          "neutrale Etiketten"),
    (True,  "   ",       "neutrale Etiketten"),
    (False, "Frei Haus", "Frei Haus"),
    (False, None,        None),
    (False, "",          None),
])
def test_etiketten_text(neutral, freitext, erwartet):
    assert etiketten_text(neutral, freitext) == erwartet


def test_der_wareneingang_verliert_die_neutralen_etiketten_nicht():
    """Regression vom 2026-09-17.

    Der Wareneingang reicht `shipping_info.labels` als **Zeichenkette** weiter.
    Als das Kennzeichen eingefuehrt wurde, verschwand die Angabe aus dem
    Freitext — und damit lautlos aus dem Fracht-Badge, obwohl sie am Laufzettel
    angehakt war. Beide Zweige muessen deshalb ueber `etiketten_text` gehen.
    """
    quelle = (BACKEND / "routes" / "warehouse.py").read_text(encoding="utf-8")
    assert quelle.count("etiketten_text(") >= 2,         "nicht beide Zweige (Laufzettel und Kundenstamm) fuehren zusammen"
    assert '"neutral_labels": 1' in quelle,         "das Kennzeichen wird gar nicht erst aus der Datenbank gelesen"
    # Kein zweiter, handgeschriebener Literal-Zweig mehr
    assert 'label_parts.append("neutrale Etiketten")' not in quelle


def test_die_formulierung_steht_an_einer_stelle():
    """`NEUTRALE_ETIKETTEN` ist die Quelle - nicht ein Literal je Verbraucher."""
    assert NEUTRALE_ETIKETTEN == "neutrale Etiketten"
    assert HINWEISE["neutral_labels"]["de"].startswith("Etiketten neutral")
