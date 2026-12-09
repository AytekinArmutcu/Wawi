"""
Musterlager: was die Oberfläche liest, wird beim Lesen abgeleitet (2026-12-09).

Reine Unit-Tests ohne laufende API:

* Maße nach derselben Regel wie Einkaufsmail und Beleg-PDFs
  (``160 x 250 + 50 mm``), samt Falten und Klappe, die vorher fehlten;
* Kunden und Lieferanten aller Buchungen, die der ersten zuerst, Namen aus dem
  Stamm statt als Kopie am Muster;
* nichts Abgeleitetes landet in der Datenbank.

Die Wege über die API stehen in ``test_samples.py``.
"""
import asyncio
import inspect

from models import SampleArticle, SampleArticleRead, SampleMovement, SampleMovementRead
from services import sample_service
from services.sample_service import build_dimensions, fuer_anzeige


class _Sammlung:
    """So viel von einer Motor-Sammlung, wie `fuer_anzeige` braucht."""

    def __init__(self, dokumente):
        self.dokumente = dokumente
        self.abfragen = []

    def find(self, filter_, _projektion=None):
        self.abfragen.append(filter_)
        ids = set(filter_["id"]["$in"])
        treffer = [dict(d) for d in self.dokumente if d["id"] in ids]

        async def lauf():
            for d in treffer:
                yield d
        return lauf()


class _Db:
    def __init__(self, kunden=(), lieferanten=()):
        self.customers = _Sammlung(list(kunden))
        self.suppliers = _Sammlung(list(lieferanten))


def _anzeige(muster, db=None):
    return asyncio.run(fuer_anzeige(db or _Db(), muster))


# ---------------------------------------------------------------------------
# Maße
# ---------------------------------------------------------------------------

def test_masse_ohne_nachkommanull_und_ohne_kuerzel():
    assert build_dimensions({"width": 100.0, "length": 150.0}) == "100 x 150 mm"
    # Vorher „200.0 x 300.0 mm + BF 40.0“.
    assert build_dimensions({"width": 200.0, "length": 300.0, "bottom_fold": 40.0}) == "200 x 300 + 40 mm"
    assert build_dimensions({"width": 12.5, "length": 30}) == "12,5 x 30 mm"
    assert build_dimensions({}) == ""


def test_falten_und_klappe_stehen_in_den_massen():
    """Beide fehlten im Musterlager ganz."""
    zeile = build_dimensions({"width": 160, "length": 250, "folds": 35, "flap": 50})
    assert zeile.startswith("160 x 250 + ") and zeile.endswith(" mm")
    assert "35" in zeile and "50" in zeile
    assert zeile.count("mm") == 1


def test_altes_muster_bekommt_die_neue_zeile_beim_lesen():
    """Der gespeicherte Text bleibt in der Datenbank, angezeigt wird der neue."""
    muster = _anzeige({"width": 200.0, "length": 300.0, "bottom_fold": 30.0,
                       "dimensions": "200.0 x 300.0 mm + BF 30.0"})
    assert muster["dimensions"] == "200 x 300 + 30 mm"
    assert muster["dimensions_legend"] is None  # ein weiteres Maß spricht für sich


def test_legende_ab_zwei_weiteren_massen():
    muster = _anzeige({"width": 160, "length": 250, "folds": 35, "flap": 50})
    legende = muster["dimensions_legend"]
    assert legende.startswith("Breite x Länge + ")
    assert "Klappe" in legende and len(legende.split(" + ")) == 3


def test_ohne_masse_bleibt_der_gespeicherte_text():
    muster = _anzeige({"dimensions": "nach Zeichnung"})
    assert muster["dimensions"] == "nach Zeichnung"


# ---------------------------------------------------------------------------
# Kunden und Lieferanten
# ---------------------------------------------------------------------------

def test_altes_muster_zeigt_den_kunden_der_ersten_buchung_ohne_abfrage():
    db = _Db()
    muster = _anzeige({"customer_id": "k-1", "customer_name": "Alpha GmbH",
                       "supplier_id": "l-1", "supplier_name": "Folien AG"}, db)
    assert muster["customers"] == [{"id": "k-1", "name": "Alpha GmbH"}]
    assert muster["suppliers"] == [{"id": "l-1", "name": "Folien AG"}]
    # Der Name steht am Muster - nachgeschlagen wird nichts.
    assert db.customers.abfragen == [] and db.suppliers.abfragen == []


def test_weitere_kunden_kommen_aus_dem_stamm_der_erste_zuerst():
    db = _Db(
        kunden=[{"id": "k-2", "company": "Beta KG"},
                {"id": "k-3", "first_name": "Carla", "last_name": "Klein"}],
        lieferanten=[{"id": "l-2", "name": "Zweitlieferant"}],
    )
    muster = _anzeige({
        "customer_id": "k-1", "customer_name": "Alpha GmbH",
        # Die Reihenfolge der Liste ist die des Zubuchens; der erste Kunde
        # steht trotzdem vorn und nicht doppelt.
        "customer_ids": ["k-2", "k-1", "k-3"],
        "supplier_id": "l-1", "supplier_name": "Folien AG",
        "supplier_ids": ["l-1", "l-2"],
    }, db)
    assert muster["customers"] == [
        {"id": "k-1", "name": "Alpha GmbH"},
        {"id": "k-2", "name": "Beta KG"},
        {"id": "k-3", "name": "Carla Klein"},
    ]
    assert muster["suppliers"] == [
        {"id": "l-1", "name": "Folien AG"}, {"id": "l-2", "name": "Zweitlieferant"}]


def test_ein_zugriff_je_stamm_fuer_die_ganze_liste():
    db = _Db(kunden=[{"id": "k-2", "company": "Beta KG"}, {"id": "k-4", "company": "Delta"}])
    liste = _anzeige([
        {"customer_id": "k-1", "customer_name": "Alpha", "customer_ids": ["k-1", "k-2"]},
        {"customer_id": "k-3", "customer_name": "Gamma", "customer_ids": ["k-3", "k-4"]},
        {"customer_id": "k-1", "customer_name": "Alpha"},
    ], db)
    assert len(db.customers.abfragen) == 1
    assert sorted(db.customers.abfragen[0]["id"]["$in"]) == ["k-2", "k-4"]
    assert [len(m["customers"]) for m in liste] == [2, 2, 1]


def test_fehlender_name_der_ersten_buchung_wird_nachgeschlagen():
    db = _Db(kunden=[{"id": "k-1", "company": "Alpha GmbH"}])
    muster = _anzeige({"customer_id": "k-1", "customer_name": None}, db)
    assert muster["customers"] == [{"id": "k-1", "name": "Alpha GmbH"}]


def test_muster_ohne_herkunft():
    muster = _anzeige({"width": 100, "length": 200})
    assert muster["customers"] == [] and muster["suppliers"] == []


def test_name_ohne_id_bleibt_sichtbar():
    muster = _anzeige({"customer_name": "Altkunde ohne ID"})
    assert muster["customers"] == [{"id": None, "name": "Altkunde ohne ID"}]


def test_hilfsfelder_bleiben_nicht_am_dokument():
    muster = _anzeige({"customer_id": "k-1", "customer_name": "Alpha"})
    assert not [k for k in muster if k.startswith("_")]


# ---------------------------------------------------------------------------
# Gespeichert wird nur, was sich nicht ableiten lässt
# ---------------------------------------------------------------------------

def test_abgeleitetes_steht_nur_im_lesemodell():
    """`SampleArticle.dict()` und `SampleMovement.dict()` gehen in die
    Datenbank - der Name eines Kunden oder Mitarbeiters gehört dort nicht hin
    (CLAUDE.md §5.11)."""
    gespeichert = set(SampleArticle(property_hash="x").dict())
    assert not gespeichert & {"customers", "suppliers", "dimensions_legend"}
    assert {"customer_ids", "supplier_ids", "print_motif", "material_look"} <= gespeichert
    assert {"customers", "suppliers", "dimensions_legend"} <= set(SampleArticleRead.model_fields)

    assert "created_by_name" not in SampleMovement(
        sample_id="s", movement_type="in", quantity=1).dict()
    assert "created_by_name" in SampleMovementRead.model_fields


def test_zubuchen_merkt_sich_nur_ids():
    """`book_sample_in` hängt Kunde und Lieferant per `$addToSet` an - die ID,
    nie den Namen."""
    quelle = inspect.getsource(sample_service.book_sample_in)
    assert '"customer_ids": customer_id' in quelle
    assert '"supplier_ids": supplier_id' in quelle
    assert "$addToSet" in quelle
    assert "customer_names" not in quelle and "supplier_names" not in quelle
