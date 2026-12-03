"""
Dashboards je Bereich (seit 2026-12-02): ``GET /dashboard/bereiche`` und
``GET /dashboard/bereich/{name}`` (`services/dashboard_bereiche.py`).

Drei Teile:

* **ohne Datenbank** - Zeitgrenzen nach deutscher Zeit, die Regeln als reine
  Funktionen (Abschlussquote, OP-Alter, Lagerware, Rohertrag), die Tabelle
  gegen den Vertrag mit der Oberfläche und die Robustheit (eine Zahl wirft,
  der Rest kommt);
* **Rechte** gegen die laufende API, mit Mitarbeitern je Recht;
* **Zahlen** gegen die laufende API über **Differenzen**: vorher lesen,
  Belege anlegen, nachher lesen. So stören Daten anderer Tests nicht. Wo ein
  Datum in der Vergangenheit liegen muss, setzt der Test es direkt in der
  Datenbank (``MONGO_URL``/``DB_NAME`` wie das Backend).
"""
import asyncio
import logging
import os
import re
import sys
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("JWT_SECRET", "test-secret")

from _testdaten import Testdaten, direkt_entfernen, sitzung  # noqa: E402

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
braucht_api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")
braucht_db = pytest.mark.skipif(not (BASE_URL and os.environ.get("MONGO_URL")),
                                reason="REACT_APP_BACKEND_URL oder MONGO_URL fehlt")
PASSWORT = "Bereich-Test-" + uuid.uuid4().hex[:10]
TIMEOUT = 120

#: Der Vertrag mit der Oberfläche: Schlüssel je Bereich und Block.
VERTRAG = {
    "ueberblick": (set(), {"umsatz_monat", "umsatz_jahr", "auftragseingang_monat",
                           "auftragsbestand", "angebots_pipeline", "abschlussquote_90",
                           "rohertrag_monat", "marge_monat", "offene_posten",
                           "forderungen_ueberfaellig", "zahlungsdauer_90",
                           "bestellvolumen_monat"}),
    "verkauf": ({"offene_anfragen", "angebote_entwurf", "angebote_nachfassen",
                 "freigegeben_ohne_ab", "lagerware_nicht_ausgelagert"},
                {"auftragseingang_monat", "rohertrag_monat", "offene_angebote",
                 "abschlussquote_90", "angebote_monat", "auftragswert_90",
                 "anfrage_bis_angebot_90", "neue_anfragen_monat"}),
    "einkauf": ({"anfragen_warten_auf_preis", "freigegeben_nicht_bestellt", "bestellentwuerfe",
                 "lieferungen_ueberfaellig", "lagerware_unter_mindestbestand"},
                {"lieferungen_diese_kw", "lieferungen_naechste_kw", "ware_unterwegs",
                 "bestellvolumen_monat", "offene_einkaufsanfragen", "toleranzabweichungen_90",
                 "liefertreue_90", "lieferzeit_90"}),
    "buchhaltung": ({"versendet_nicht_berechnet", "rechnungsentwuerfe", "ueberfaellige_rechnungen",
                     "eingangsrechnungen_faellig", "nicht_an_datev"},
                    {"umsatz_monat", "umsatz_jahr", "zahlungseingaenge_monat", "offene_posten",
                     "zahlungsdauer_90", "verbindlichkeiten", "vorschau_30",
                     "offene_gutschriften", "laufende_mahnungen",
                     "provisionen_offen", "provisionen_monat"}),
    "lager": ({"wareneingaenge_diese_woche", "erfasst_nicht_an_logistik", "in_kommissionierung",
               "bereit_zur_abholung", "offene_musterauftraege", "offene_pickliste"},
              {"lagerbestand", "lagerwert", "lagerware_kritisch", "zulauf",
               "geplante_auslagerungen_7_tage", "wareneingaenge_monat",
               "warenausgaenge_monat", "durchlaufzeit_90", "musterbestand"}),
}
#: Weitere Felder der Antwort je Bereich (Verläufe und Ranglisten).
ZUSATZ = {
    "ueberblick": {"umsatz_12_monate", "top_kunden"},
    "verkauf": {"auftragseingang_12_monate", "top_kunden_auftrag"},
    "einkauf": {"bestellvolumen_12_monate", "top_lieferanten"},
    "buchhaltung": {"op_alter"},
    "lager": set(),
}
LAGER_BLOCK = {"wareneingaenge_diese_woche", "erfasst_nicht_an_logistik", "in_kommissionierung",
               "bereit_zur_abholung", "offene_musterauftraege", "wareneingaenge_monat",
               "warenausgaenge_monat", "durchlaufzeit_90"}
LOGISTIK_BLOCK = {"offene_pickliste", "lagerbestand", "lagerwert", "lagerware_kritisch", "zulauf",
                  "geplante_auslagerungen_7_tage", "durchlaufzeit_90"}
PROVISIONEN = {"provisionen_offen", "provisionen_monat"}
#: Was eine Kennzahl-Zeile trägt - Vertrag mit ``dashboard/Kennzahlen.jsx``.
KENNZAHL_FELDER = {"schluessel", "titel", "wert", "einheit", "vorjahr", "hinweis", "zusatz"}


# ===========================================================================
# Ohne Datenbank
# ===========================================================================

def _modul():
    from services import dashboard_bereiche
    return dashboard_bereiche


def test_monatsgrenze_nach_deutscher_zeit_im_sommer():
    """30. April 22:30 UTC ist in Deutschland schon der 1. Mai (Sommerzeit).
    Mit „UTC + 1 Stunde“ wie bei `belegjahr` läge es noch im April."""
    z = _modul().zeitrahmen(datetime(2026, 4, 30, 22, 30, tzinfo=timezone.utc))
    assert z.heute == date(2026, 5, 1)
    assert (z.monat.von, z.monat.bis) == (date(2026, 5, 1), date(2026, 5, 1))
    assert (z.monat_vorjahr.von, z.monat_vorjahr.bis) == (date(2025, 5, 1), date(2025, 5, 1))


def test_jahresgrenze_im_winter_und_kw():
    z = _modul().zeitrahmen(datetime(2026, 12, 31, 23, 30, tzinfo=timezone.utc))
    assert z.heute == date(2027, 1, 1)
    assert (z.jahr.von, z.jahr.bis) == (date(2027, 1, 1), date(2027, 1, 1))
    assert (z.jahr_vorjahr.von, z.jahr_vorjahr.bis) == (date(2026, 1, 1), date(2026, 1, 1))
    # Der 1. Januar 2027 liegt in KW 53/2026 (ISO), die Woche danach in KW 1/2027.
    assert z.kw == (2026, 53)
    assert z.naechste_kw == (2027, 1)
    # Ein Zeitpunkt ohne Zeitzone gilt als UTC (so liefert MongoDB ihn).
    assert _modul().zeitrahmen(datetime(2026, 12, 31, 23, 30)).heute == date(2027, 1, 1)


def test_vorjahr_vom_29_februar():
    z = _modul().zeitrahmen(datetime(2028, 2, 29, 12, 0, tzinfo=timezone.utc))
    assert z.monat_vorjahr.bis == date(2027, 2, 28)
    assert z.jahr_vorjahr == _modul().Zeitraum(date(2027, 1, 1), date(2027, 2, 28))


def test_deutsches_datum():
    m = _modul()
    assert m.deutsches_datum("2026-05-31") == date(2026, 5, 31), "ein Datum bleibt ein Datum"
    assert m.deutsches_datum("2026-05-31T22:30:00Z") == date(2026, 6, 1)
    assert m.deutsches_datum("2026-01-31T23:30:00+00:00") == date(2026, 2, 1)
    assert m.deutsches_datum(datetime(2026, 1, 31, 22, 59)) == date(2026, 1, 31)
    assert m.deutsches_datum(None) is None
    assert m.deutsches_datum("kaputt") is None
    assert m.letzte_monate(date(2026, 2, 10), 3) == [(2025, 12), (2026, 1), (2026, 2)]


def test_abschlussquote_zaehlt_nur_entschiedene():
    m = _modul()
    heute = date(2026, 6, 30)
    vor = lambda tage: datetime.combine(heute - timedelta(days=tage), datetime.min.time())  # noqa: E731
    angebote = [
        {"status": "approved", "approved_at": vor(5)},
        {"status": "ordered", "approved_at": vor(10)},
        {"status": "rejected", "updated_at": vor(20)},
        {"status": "rejected", "updated_at": vor(120)},           # zu alt
        {"status": "approved", "approved_at": vor(200), "updated_at": vor(1)},  # Freigabe zählt
        {"status": "sent", "updated_at": vor(1)},                  # keine Entscheidung
        {"status": "draft"},
        {"status": "approved", "approved_at": vor(3), "merged_into": "ANG-1"},  # Quelle
        {"status": "rejected", "created_at": vor(30)},             # Altbestand ohne updated_at
    ]
    assert m.abschlussquote(angebote, heute) == (2, 4)
    kz = m.quote_kennzahl(2, 4)
    assert kz["wert"] == 50.0
    assert kz["hinweis"] == "2 von 4 entschieden · Angebote ohne Entscheidung zählen nicht mit"
    leer = m.quote_kennzahl(0, 0)
    assert leer["wert"] is None
    assert leer["hinweis"] == "0 von 0 entschieden · Angebote ohne Entscheidung zählen nicht mit"


def test_op_alter_in_vier_klassen():
    m = _modul()
    heute = date(2026, 6, 30)
    posten = [(heute, 10.0), (heute - timedelta(days=30), 5.0), (heute - timedelta(days=31), 7.0),
              (heute - timedelta(days=90), 1.0), (heute - timedelta(days=91), 2.5), (None, 4.0)]
    assert m.op_alter(posten, heute) == [
        {"bereich": "0-30", "betrag": 19.0, "anzahl": 3},
        {"bereich": "31-60", "betrag": 7.0, "anzahl": 1},
        {"bereich": "61-90", "betrag": 1.0, "anzahl": 1},
        {"bereich": "ueber-90", "betrag": 2.5, "anzahl": 1},
    ]
    assert [k["anzahl"] for k in m.op_alter([], heute)] == [0, 0, 0, 0]


def test_lagerware_und_wareneingang():
    m = _modul()
    assert m.nur_lagerware({"items": [{"is_stock_item": True}, {"is_stock_item": True}]})
    assert not m.nur_lagerware({"items": [{"is_stock_item": True}, {"article_id": "a"}]})
    assert m.nur_lagerware({"items": [{"is_stock_item": True}, {"approved": False}]}), \
        "eine abgewählte Position zählt nicht"
    assert not m.nur_lagerware({"items": []})
    assert m.offen_auszulagern({"is_stock_item": True, "quantity": 5000, "picked_quantity": 2000})
    assert not m.offen_auszulagern({"is_stock_item": True, "quantity": 5000, "picked_quantity": 5000})
    assert m.offen_auszulagern({"is_stock_item": True, "quantity": 5000,
                                "selected_quantity": 8000, "picked_quantity": 5000}), \
        "die freigegebene Menge zählt"
    assert not m.offen_auszulagern({"quantity": 5000})
    assert m.nicht_im_wareneingang({"quantity": 10})
    assert not m.nicht_im_wareneingang({"received_quantity": 10})
    assert not m.nicht_im_wareneingang({"sent_to_logistics": True})


def test_rohertrag_nur_mit_ek():
    m = _modul()
    positionen = [
        {"quantity": 10000, "price_per_1000": 100.0, "purchase_price_per_1000": 70.0},  # 300
        {"quantity": 5000, "price_per_1000": 50.0},                                      # ohne EK
        {"quantity": 1000, "price_per_1000": 10.0, "purchase_price_per_1000": 9.0,
         "approved": False},                                                             # abgewählt
    ]
    assert m.rohertrag_der_positionen(positionen) == (300.0, 1)
    assert m.rohertrag_der_positionen(None) == (0.0, 0)
    # Die Marge rechnet gegen den VK derselben Positionen (1.000), nicht gegen
    # alle 1.260 - sonst drückte die Position ohne EK sie.
    assert m.rohertrag_teile(positionen) == (300.0, 1, 1000.0)
    assert m._marge(300.0, 1000.0) == 30.0
    assert m._marge(0.0, 0.0) is None


def test_zahlungsdauer_ueber_die_letzte_zahlung():
    m = _modul()
    heute = date(2026, 12, 3)
    rechnungen = [
        # 20 Tage: Rechnung 01.11., letzte Zahlung 21.11.
        {"status": "paid", "invoice_date": "2026-11-01",
         "payments": [{"date": "2026-11-10", "amount": 50}, {"date": "2026-11-21", "amount": 50}]},
        # Vorkasse: Zahlung vor der Rechnung = 0 Tage.
        {"status": "paid", "invoice_date": "2026-11-20", "payments": [{"date": "2026-11-15"}]},
        # Zu alt: letzte Zahlung vor mehr als 90 Tagen.
        {"status": "paid", "invoice_date": "2026-05-01", "payments": [{"date": "2026-06-01"}]},
        # Nicht bezahlt, Storno-Beleg, ohne Zahlungsdatum: zählen nicht.
        {"status": "sent", "invoice_date": "2026-11-01", "payments": [{"date": "2026-11-05"}]},
        {"status": "paid", "is_storno": True, "invoice_date": "2026-11-01",
         "payments": [{"date": "2026-11-05"}]},
        {"status": "paid", "invoice_date": "2026-11-01", "payments": []},
    ]
    assert m.zahlungsdauer(rechnungen, heute) == (10.0, 2)
    assert m.zahlungsdauer([], heute) == (None, 0)


def test_puenktlich_in_der_zugesagten_woche():
    m = _modul()
    assert m.puenktlich(date(2026, 12, 3), (2026, 49)) is True      # KW 49
    assert m.puenktlich(date(2026, 12, 3), (2026, 50)) is True      # früher als zugesagt
    assert m.puenktlich(date(2026, 12, 3), (2026, 48)) is False
    assert m.puenktlich(date(2027, 1, 4), (2026, 53)) is False      # ISO-Jahr zählt mit
    assert m.puenktlich(date(2026, 12, 3), None) is None


def test_auftragsbestand_je_vorgang():
    m = _modul()
    auftraege = [("a", 1000.0), ("a", 500.0), ("b", 300.0), ("c", 200.0)]
    berechnet = [("a", 600.0), ("b", 400.0), ("x", 99.0)]
    # a: 1.500 - 600 = 900; b: überliefert, nicht negativ; c: ganz offen.
    assert m.auftragsbestand(auftraege, berechnet) == (1100.0, 2)
    assert m.auftragsbestand([], []) == (0.0, 0)


def test_wareneingaenge_nur_mit_datum():
    m = _modul()
    tag = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)
    bestellungen = [
        {"status": "ordered", "items": [
            {"received_quantity": 100, "received_at": tag},
            {"received_quantity": 100},                       # Altbestand ohne Datum
            {"received_quantity": 0, "received_at": tag},     # Menge zurückgenommen
        ]},
        {"status": "draft", "items": [{"received_quantity": 5, "received_at": tag}]},
        {"status": "ordered", "merged_into": "x",
         "items": [{"received_quantity": 5, "received_at": tag}]},
    ]
    treffer = m.wareneingaenge(bestellungen)
    assert [(p["received_quantity"], t) for _b, p, t in treffer] == [(100, date(2026, 12, 1))]


def test_monatsreihe_zwoelf_monate():
    m = _modul()
    heute = date(2026, 3, 15)
    reihe = m.monatsreihe(heute, [(date(2026, 3, 1), 10.0), (date(2026, 3, 20), 99.0),
                                  (date(2025, 4, 30), 5.0), (date(2025, 3, 31), 7.0),
                                  (None, 3.0)])
    assert len(reihe) == 12
    assert reihe[0] == {"monat": "2025-04", "netto": 5.0}
    assert reihe[-1] == {"monat": "2026-03", "netto": 10.0}, "nichts nach heute"


def test_vertrag_der_schluessel():
    m = _modul()
    assert tuple(m.BEREICHE) == m.REIHENFOLGE == (
        "ueberblick", "verkauf", "einkauf", "buchhaltung", "lager")
    for name, (zu_erledigen, kennzahlen) in VERTRAG.items():
        b = m.BEREICHE[name]
        assert {e.schluessel for e in b.zu_erledigen} == zu_erledigen, name
        assert {e.schluessel for e in b.kennzahlen} == kennzahlen, name
        assert all(e.einheit is None for e in b.zu_erledigen), name
        assert all(e.einheit in m.EINHEITEN for e in b.kennzahlen), name
        assert set(b.zusatz) == ZUSATZ[name], name
    assert m.EINHEITEN == ("eur", "stueck", "prozent", "anzahl", "tage")


def test_einheiten_kennt_die_oberflaeche():
    """Jede Einheit der Tabelle hat ein Format in ``dashboard/format.js`` -
    eine unbekannte fiele dort still auf „Anzahl“ zurück."""
    quelle = (Path(__file__).resolve().parents[2] / "frontend" / "src" / "components"
              / "dashboard" / "format.js").read_text(encoding="utf-8")
    block = re.search(r"const FORMATE = \{(.*?)\};", quelle, re.S).group(1)
    assert set(re.findall(r"^\s*(\w+):", block, re.M)) == set(_modul().EINHEITEN)


def test_jedes_recht_gibt_es():
    from models.user import UserPermissions

    m = _modul()
    for name, b in m.BEREICHE.items():
        rechte = list(b.rechte or ())
        for e in b.zu_erledigen + b.kennzahlen:
            assert e.rechte, f"{name}/{e.schluessel} ohne Recht"
            rechte += list(e.rechte)
        for recht in rechte:
            assert recht in UserPermissions.model_fields, f"{name}: {recht} gibt es nicht"
            assert recht.startswith("can_view_"), f"{name}: nur Leserechte"


def test_eine_zahl_die_scheitert_reisst_den_rest_nicht_mit(monkeypatch, caplog):
    m = _modul()

    async def gut(_k):
        return {"anzahl": 3, "hinweis": "geht"}

    async def kaputt(_k):
        raise RuntimeError("Datenbank kurz weg")

    async def zahl(_k):
        return {"wert": 1.234, "vorjahr": None}

    async def zusatz_kaputt(_k):
        raise KeyError("x")

    monkeypatch.setitem(m.BEREICHE, "verkauf", m.Bereich(
        rechte=("can_view_sales",),
        zu_erledigen=(m.Eintrag("gut", "Gut", ("can_view_sales",), gut),
                      m.Eintrag("kaputt", "Kaputt", ("can_view_sales",), kaputt)),
        kennzahlen=(m.Eintrag("zahl", "Zahl", ("can_view_sales",), zahl, "eur"),
                    m.Eintrag("versteckt", "Versteckt", ("can_view_accounting",), zahl, "eur")),
        zusatz={"extra": (("can_view_sales",), zusatz_kaputt)},
    ))
    with caplog.at_level(logging.WARNING):
        antwort = asyncio.run(m.bereich(None, "verkauf", nutzer_id="u1",
                                        darf=lambda r: r == "can_view_sales", nur_meine=True))
    assert [z["schluessel"] for z in antwort["zu_erledigen"]] == ["gut"]
    assert antwort["zu_erledigen"][0] == {"schluessel": "gut", "titel": "Gut", "anzahl": 3,
                                          "betrag": None, "hinweis": "geht"}
    assert antwort["kennzahlen"] == [{"schluessel": "zahl", "titel": "Zahl", "wert": 1.23,
                                      "einheit": "eur", "vorjahr": None, "hinweis": None,
                                      "zusatz": None}]
    assert "extra" not in antwort
    assert antwort["nur_meine"] is True and antwort["bereich"] == "verkauf"
    assert "kaputt" in caplog.text and "RuntimeError" in caplog.text
    assert "extra" in caplog.text


def test_route_prueft_vor_dem_rechnen():
    import inspect

    from routes import dashboard

    quelle = inspect.getsource(dashboard.get_dashboard_bereich)
    unbekannt = quelle.index("404")
    pruefung = quelle.index("bereich_erlaubt")
    rechnung = quelle.index("dashboard_bereiche.bereich(")
    assert unbekannt < pruefung < rechnung


def test_bereich_rechte():
    m = _modul()
    nur = lambda *rechte: (lambda r: r in rechte)  # noqa: E731
    assert m.erlaubte_bereiche(True, nur()) == list(m.REIHENFOLGE)
    assert m.erlaubte_bereiche(False, nur()) == []
    assert m.erlaubte_bereiche(False, nur("can_view_stock")) == ["lager"]
    assert m.erlaubte_bereiche(False, nur("can_view_logistics")) == ["lager"]
    assert m.erlaubte_bereiche(False, nur("can_view_sales", "can_view_accounting")) == [
        "verkauf", "buchhaltung"]
    alle = ("can_view_sales", "can_view_purchase", "can_view_accounting", "can_view_stock",
            "can_view_logistics", "can_view_commissions", "can_view_master_data",
            "can_view_settings")
    assert "ueberblick" not in m.erlaubte_bereiche(False, nur(*alle)), "Überblick nur Admin"


# ===========================================================================
# Gegen die API: Rechte
# ===========================================================================

@pytest.fixture(scope="module")
def admin():
    s = sitzung()
    angelegt = []
    yield s, angelegt
    for nutzer_id in angelegt:
        s.delete(f"{BASE_URL}/api/users/{nutzer_id}", timeout=30)


def _mitarbeiter(admin, rechte: dict) -> tuple:
    s, angelegt = admin
    email = f"bereich-{uuid.uuid4().hex[:8]}@example.com"
    r = s.post(f"{BASE_URL}/api/auth/register", json={
        "email": email, "password": PASSWORT, "role": "employee",
        "first_name": "Bereich", "last_name": "Test", "permissions": rechte,
    }, timeout=30)
    assert r.status_code in (200, 201), r.text
    angelegt.append(r.json()["id"])
    m = requests.Session()
    r = m.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": PASSWORT},
               timeout=30)
    assert r.status_code == 200, r.text
    m.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    return m, angelegt[-1]


def _bereiche(s) -> list:
    r = s.get(f"{BASE_URL}/api/dashboard/bereiche", timeout=30)
    assert r.status_code == 200, r.text
    return r.json()["bereiche"]


def _bereich(s, name, **params) -> dict:
    r = s.get(f"{BASE_URL}/api/dashboard/bereich/{name}", params=params, timeout=TIMEOUT)
    assert r.status_code == 200, f"{name}: {r.status_code} {r.text[:300]}"
    return r.json()


def _schluessel(antwort) -> set:
    return {z["schluessel"] for z in antwort["zu_erledigen"] + antwort["kennzahlen"]}


def _zeile(antwort, schluessel) -> dict:
    for z in antwort["zu_erledigen"] + antwort["kennzahlen"]:
        if z["schluessel"] == schluessel:
            return z
    raise AssertionError(f"{schluessel} fehlt: {_schluessel(antwort)}")


@braucht_api
def test_ohne_recht_kein_bereich(admin):
    m, _ = _mitarbeiter(admin, {})
    assert _bereiche(m) == []
    for name in ("ueberblick", "verkauf", "einkauf", "buchhaltung", "lager"):
        r = m.get(f"{BASE_URL}/api/dashboard/bereich/{name}", timeout=30)
        assert r.status_code == 403, f"{name}: {r.status_code}"
    r = m.get(f"{BASE_URL}/api/dashboard/bereich/gibtsnicht", timeout=30)
    assert r.status_code == 404


@braucht_api
def test_verkauf_sieht_nur_den_verkauf(admin):
    m, _ = _mitarbeiter(admin, {"can_view_sales": True, "can_view_accounting": False})
    assert _bereiche(m) == ["verkauf"]
    for name in ("ueberblick", "einkauf", "buchhaltung", "lager"):
        assert m.get(f"{BASE_URL}/api/dashboard/bereich/{name}", timeout=30).status_code == 403
    antwort = _bereich(m, "verkauf")
    assert _schluessel(antwort) == set.union(*VERTRAG["verkauf"])
    assert "umsatz_12_monate" not in antwort and "op_alter" not in antwort


@braucht_api
def test_lager_und_logistik_getrennt(admin):
    lager, _ = _mitarbeiter(admin, {"can_view_stock": True})
    assert _bereiche(lager) == ["lager"]
    assert _schluessel(_bereich(lager, "lager")) == LAGER_BLOCK

    logistik, _ = _mitarbeiter(admin, {"can_view_logistics": True})
    assert _bereiche(logistik) == ["lager"]
    assert _schluessel(_bereich(logistik, "lager")) == LOGISTIK_BLOCK


@braucht_api
def test_provisionen_nur_mit_recht(admin):
    ohne, _ = _mitarbeiter(admin, {"can_view_accounting": True})
    assert _bereiche(ohne) == ["buchhaltung"]
    antwort = _bereich(ohne, "buchhaltung")
    assert _schluessel(antwort) == set.union(*VERTRAG["buchhaltung"]) - PROVISIONEN
    assert [k["bereich"] for k in antwort["op_alter"]] == ["0-30", "31-60", "61-90", "ueber-90"]

    mit, _ = _mitarbeiter(admin, {"can_view_accounting": True, "can_view_commissions": True})
    assert _schluessel(_bereich(mit, "buchhaltung")) == set.union(*VERTRAG["buchhaltung"])


@braucht_api
def test_einkauf_mit_lagerware(admin):
    m, _ = _mitarbeiter(admin, {"can_view_purchase": True})
    assert _bereiche(m) == ["einkauf"]
    assert _schluessel(_bereich(m, "einkauf")) == set.union(*VERTRAG["einkauf"])


@braucht_api
def test_der_admin_sieht_alles(admin):
    s, _ = admin
    assert _bereiche(s) == ["ueberblick", "verkauf", "einkauf", "buchhaltung", "lager"]
    for name, (zu_erledigen, kennzahlen) in VERTRAG.items():
        antwort = _bereich(s, name, nur_meine="true")
        assert antwort["bereich"] == name
        assert antwort["nur_meine"] is (name == "verkauf"), "nur_meine wirkt nur im Verkauf"
        assert datetime.fromisoformat(antwort["stand"])
        assert {z["schluessel"] for z in antwort["zu_erledigen"]} == zu_erledigen, name
        assert {z["schluessel"] for z in antwort["kennzahlen"]} == kennzahlen, name
        for z in antwort["zu_erledigen"]:
            assert set(z) == {"schluessel", "titel", "anzahl", "betrag", "hinweis"}
            assert isinstance(z["anzahl"], int)
        for z in antwort["kennzahlen"]:
            assert set(z) == KENNZAHL_FELDER
        for feld in ZUSATZ[name]:
            assert isinstance(antwort[feld], list), f"{name}.{feld}"

    ueberblick = _bereich(s, "ueberblick")
    monate = ueberblick["umsatz_12_monate"]
    assert len(monate) == 12
    assert [m["monat"] for m in monate] == sorted(m["monat"] for m in monate)
    assert monate[-1]["monat"] == datetime.now(timezone.utc).strftime("%Y-%m") or \
        monate[-1]["monat"] > datetime.now(timezone.utc).strftime("%Y-%m")
    assert len(ueberblick["top_kunden"]) <= 5
    assert [a["bereich"] for a in ueberblick["aufgaben_je_bereich"]] == [
        "verkauf", "einkauf", "buchhaltung", "lager"]
    for bereich in ("verkauf", "einkauf", "buchhaltung", "lager"):
        summe = sum(z["anzahl"] for z in _bereich(s, bereich)["zu_erledigen"])
        aufgaben = next(a for a in ueberblick["aufgaben_je_bereich"] if a["bereich"] == bereich)
        assert aufgaben["anzahl"] == summe, bereich
    for feld in ("op_alter", "umsatz_12_monate", "top_kunden", "aufgaben_je_bereich"):
        assert feld not in _bereich(s, "verkauf"), feld
    verkauf = _bereich(s, "verkauf")
    assert len(verkauf["auftragseingang_12_monate"]) == 12
    assert len(verkauf["top_kunden_auftrag"]) <= 5
    einkauf = _bereich(s, "einkauf")
    assert len(einkauf["top_lieferanten"]) <= 5
    assert len(einkauf["bestellvolumen_12_monate"]) == 12
    # Die Monatskacheln nennen den Jahreswert in ihrer Zusatzzeile.
    for bereich, schluessel in (("verkauf", "auftragseingang_monat"),
                                ("verkauf", "rohertrag_monat"),
                                ("einkauf", "bestellvolumen_monat"),
                                ("buchhaltung", "zahlungseingaenge_monat"),
                                ("buchhaltung", "provisionen_monat")):
        zusatz = _zeile(_bereich(s, bereich), schluessel)["zusatz"]
        assert re.fullmatch(r"Jahr: -?[\d.]+ €", zusatz), (schluessel, zusatz)


# ===========================================================================
# Gegen die API: Zahlen über Differenzen
# ===========================================================================

def _mongo():
    from pymongo import MongoClient
    client = MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=5000)
    return client, client[os.environ.get("DB_NAME", "business_central")]


def _setzen(sammlung: str, dok_id: str, felder: dict) -> None:
    client, db = _mongo()
    try:
        db[sammlung].update_one({"id": dok_id}, {"$set": felder})
    finally:
        client.close()


@pytest.fixture
def daten():
    d = Testdaten(sitzung(), "TEST_Dashboard")
    d.direkt = []  # (sammlung, id) - was die API nicht mehr loescht
    yield d
    for sammlung, dok_id in reversed(d.direkt):
        direkt_entfernen(sammlung, [dok_id])
    d.aufraeumen()


def _position(d, lieferant=None, **felder):
    lieferant = lieferant or d.lieferant()
    return d.position(d.artikel(), purchase_price_per_1000=80.0, supplier_id=lieferant["id"],
                      supplier_name=lieferant["name"], **felder)


@braucht_db
def test_nachfassen_erst_nach_14_tagen(daten):
    s = daten.s
    vorher = _bereich(s, "verkauf")
    jetzt = datetime.now(timezone.utc)
    alt = daten.angebot(positionen=[_position(daten, quantity=10000, price_per_1000=100.0)])
    neu = daten.angebot(positionen=[_position(daten, quantity=10000, price_per_1000=50.0)])
    _setzen("sales_quotes", alt["id"], {"status": "sent", "sent_at": jetzt - timedelta(days=15)})
    _setzen("sales_quotes", neu["id"], {"status": "sent", "sent_at": jetzt - timedelta(days=13)})
    nachher = _bereich(s, "verkauf")

    v, n = _zeile(vorher, "angebote_nachfassen"), _zeile(nachher, "angebote_nachfassen")
    assert n["anzahl"] - v["anzahl"] == 1, "nur das über 14 Tage alte"
    assert round(n["betrag"] - v["betrag"], 2) == 1000.0
    assert n["hinweis"] == "versendet, über 14 Tage ohne Antwort"
    v, n = _zeile(vorher, "offene_angebote"), _zeile(nachher, "offene_angebote")
    assert round(n["wert"] - v["wert"], 2) == 1500.0, "beide liegen beim Kunden"
    assert n["einheit"] == "eur" and n["hinweis"].endswith("Angebote")
    for sammlung_id in (alt["id"], neu["id"]):
        _setzen("sales_quotes", sammlung_id, {"status": "draft"})  # wieder loeschbar


def _quote(antwort) -> tuple:
    treffer = re.match(r"(\d+) von (\d+) entschieden", _zeile(antwort, "abschlussquote_90")["hinweis"])
    assert treffer, antwort
    return int(treffer.group(1)), int(treffer.group(2))


@braucht_api
def test_abschlussquote_und_freigegeben_ohne_ab(daten):
    s = daten.s
    vorher_v, vorher_e = _bereich(s, "verkauf"), _bereich(s, "einkauf")
    angenommen = daten.angebot(positionen=[_position(daten)])
    abgelehnt = daten.angebot(positionen=[_position(daten)])
    offen = daten.angebot(positionen=[_position(daten)])
    daten.freigeben(angenommen["id"])
    r = s.put(f"{BASE_URL}/api/sales-quotes/{abgelehnt['id']}", json={"status": "rejected"},
              timeout=30)
    assert r.status_code == 200, r.text
    assert daten.lesen(f"/api/sales-quotes/{offen['id']}")["status"] == "draft"

    nach_v, nach_e = _bereich(s, "verkauf"), _bereich(s, "einkauf")
    a0, e0 = _quote(vorher_v)
    a1, e1 = _quote(nach_v)
    assert (a1 - a0, e1 - e0) == (1, 2), "ein Entwurf zählt nicht mit"
    quote = _zeile(nach_v, "abschlussquote_90")
    assert quote["einheit"] == "prozent" and quote["wert"] == round(a1 / e1 * 100, 1)

    def delta(vorher, nachher, schluessel):
        return _zeile(nachher, schluessel)["anzahl"] - _zeile(vorher, schluessel)["anzahl"]

    assert delta(vorher_v, nach_v, "freigegeben_ohne_ab") == 1
    assert delta(vorher_e, nach_e, "freigegeben_nicht_bestellt") == 1

    # AB aus dem Angebot: im Verkauf erledigt, im Einkauf noch nicht bestellt.
    daten.auftragsbestaetigung(angenommen["id"])
    mit_ab_v, mit_ab_e = _bereich(s, "verkauf"), _bereich(s, "einkauf")
    assert delta(vorher_v, mit_ab_v, "freigegeben_ohne_ab") == 0
    assert delta(vorher_e, mit_ab_e, "freigegeben_nicht_bestellt") == 1

    # Bestellentwurf: nicht mehr „nicht bestellt“, dafür ein Entwurf.
    bestellung = daten.bestellen(angenommen["id"])
    bestellt_e = _bereich(s, "einkauf")
    assert delta(vorher_e, bestellt_e, "freigegeben_nicht_bestellt") == 0
    assert delta(vorher_e, bestellt_e, "bestellentwuerfe") == 1
    assert round(_zeile(bestellt_e, "bestellentwuerfe")["betrag"]
                 - _zeile(vorher_e, "bestellentwuerfe")["betrag"], 2) == bestellung["total_amount"]


@braucht_api
def test_nur_meine_im_verkauf(admin, daten):
    s, _ = admin
    verkaeufer, verkaeufer_id = _mitarbeiter(admin, {"can_view_sales": True,
                                                     "can_create_sales": True})
    kunde = daten.kunde()
    vorher_admin = _bereich(s, "verkauf", nur_meine="true")
    vorher_alle = _bereich(s, "verkauf")

    r = verkaeufer.post(f"{BASE_URL}/api/sales-quotes", timeout=30, json={
        "customer_id": kunde["id"], "items": [_position(daten)]})
    assert r.status_code in (200, 201), r.text
    daten.merken(f"/api/sales-quotes/{r.json()['id']}")
    assert daten.lesen(f"/api/sales-quotes/{r.json()['id']}")["created_by"] == verkaeufer_id

    meine = _bereich(verkaeufer, "verkauf", nur_meine="true")
    assert meine["nur_meine"] is True
    assert _zeile(meine, "angebote_entwurf")["anzahl"] == 1, "der neue Verkäufer hat genau eins"
    assert _zeile(_bereich(s, "verkauf", nur_meine="true"), "angebote_entwurf")["anzahl"] == \
        _zeile(vorher_admin, "angebote_entwurf")["anzahl"], "fremdes Angebot zählt nicht"
    assert _zeile(_bereich(s, "verkauf"), "angebote_entwurf")["anzahl"] == \
        _zeile(vorher_alle, "angebote_entwurf")["anzahl"] + 1


#: Wie `test_verkaeufer_am_angebot.RECHTE`: Verkauf, Einkauf und Stammdaten.
VERKAUF_UND_EINKAUF = {f"can_{a}_{m}": True for a in ("view", "create", "edit", "delete")
                       for m in ("sales", "purchase", "master_data")}


def _ok(r):
    assert r.status_code in (200, 201), f"{r.request.method} {r.url}: {r.status_code} {r.text[:300]}"
    return r.json()


def _meine(s, schluessel):
    zeile = _zeile(_bereich(s, "verkauf", nur_meine="true"), schluessel)
    return zeile["anzahl"] if "anzahl" in zeile else zeile["wert"]


@braucht_api
def test_nur_meine_ist_der_wirksame_verkaeufer(admin, daten):
    """„Nur meine“ zählt nach dem wirksamen Verkäufer (Spalte „Vertreter“),
    nicht nach dem Anleger: V legt die Verkaufsanfrage an, E wandelt die
    Einkaufsanfrage in das Angebot - das Angebot gehört V. Ein gesetztes
    ``seller_id`` gilt, die AB erbt den Verkäufer ihres Angebots."""
    v, v_id = _mitarbeiter(admin, VERKAUF_UND_EINKAUF)
    e, e_id = _mitarbeiter(admin, VERKAUF_UND_EINKAUF)
    kunde = daten.kunde()
    lieferant = daten.lieferant()
    position = daten.position(daten.artikel(), quantity=10000, supplier_id=lieferant["id"],
                              supplier_name=lieferant["name"])

    va = _ok(v.post(f"{BASE_URL}/api/sales-inquiries", timeout=30,
                    json={"customer_id": kunde["id"], "items": [position]}))
    daten.merken(f"/api/sales-inquiries/{va['id']}")
    assert _meine(v, "offene_anfragen") == 1, "die Verkaufsanfrage gehört ihrem Anleger"
    assert _meine(e, "offene_anfragen") == 0

    ea_id = _ok(v.post(f"{BASE_URL}/api/sales-inquiries/{va['id']}/convert-to-purchase",
                       timeout=30))["purchase_inquiry_id"]
    daten.merken(f"/api/purchase-inquiries/{ea_id}")
    ea = _ok(e.get(f"{BASE_URL}/api/purchase-inquiries/{ea_id}", timeout=30))
    ea["items"][0].update(purchase_price_per_1000=70.0, sales_price_per_1000=100.0,
                          delivery_time_min=3, delivery_time_max=4)
    _ok(e.put(f"{BASE_URL}/api/purchase-inquiries/{ea_id}", json={"items": ea["items"]},
              timeout=30))
    qid = _ok(e.post(f"{BASE_URL}/api/purchase-inquiries/{ea_id}/convert-to-quote",
                     timeout=30))["quote_id"]
    daten.merken(f"/api/sales-quotes/{qid}")
    angebot = daten.lesen(f"/api/sales-quotes/{qid}")
    assert (angebot["created_by"], angebot["seller_id"]) == (e_id, v_id), "Voraussetzung"

    assert _meine(v, "angebote_entwurf") == 1, "das umgewandelte Angebot zählt beim Verkäufer"
    assert _meine(e, "angebote_entwurf") == 0, "nicht beim Einkäufer, der umgewandelt hat"
    assert _meine(v, "offene_anfragen") == 0, "auf die Anfrage folgte ein Angebot"

    # Direkt angelegt: mit `seller_id` zählt es beim Genannten, ohne beim Anleger.
    fuer_v = _ok(e.post(f"{BASE_URL}/api/sales-quotes", timeout=30, json={
        "customer_id": kunde["id"], "seller_id": v_id, "items": [daten.position(daten.artikel())]}))
    daten.merken(f"/api/sales-quotes/{fuer_v['id']}")
    eigenes = _ok(e.post(f"{BASE_URL}/api/sales-quotes", timeout=30, json={
        "customer_id": kunde["id"], "items": [daten.position(daten.artikel())]}))
    daten.merken(f"/api/sales-quotes/{eigenes['id']}")
    assert _meine(v, "angebote_entwurf") == 2
    assert _meine(e, "angebote_entwurf") == 1

    # Die AB erbt den Verkäufer ihres Angebots, auch wenn der Admin sie anlegt.
    ab = daten.auftragsbestaetigung(qid)
    assert _meine(v, "auftragseingang_monat") == round(ab["subtotal"], 2)
    assert _meine(e, "auftragseingang_monat") == 0


def _rechnung(daten, kunde, menge, preis) -> dict:
    r = daten.s.post(f"{BASE_URL}/api/invoices", timeout=30, json={
        "invoice_type": "outgoing", "customer_id": kunde["id"],
        "customer_name": kunde["company"],
        "items": [{"article_name": "TEST_Dashboard Position", "quantity": menge,
                   "price_per_1000": preis}]})
    assert r.status_code == 200, r.text
    daten.direkt.append(("invoices", r.json()["id"]))
    return r.json()


def _status(daten, rechnung, status="sent"):
    r = daten.s.put(f"{BASE_URL}/api/invoices/{rechnung['id']}/status", json={"status": status},
                    timeout=30)
    assert r.status_code == 200, r.text


@braucht_db
def test_umsatz_mit_storno_gutschrift_und_op_alter(daten):
    s = daten.s
    kunde = daten.kunde()
    vorher = _bereich(s, "buchhaltung")

    def delta(nachher, schluessel, feld):
        return round(_zeile(nachher, schluessel)[feld] - _zeile(vorher, schluessel)[feld], 2)

    erste = _rechnung(daten, kunde, 10000, 50.0)           # 500,00 netto
    entwurf = _bereich(s, "buchhaltung")
    assert delta(entwurf, "rechnungsentwuerfe", "anzahl") == 1
    assert delta(entwurf, "rechnungsentwuerfe", "betrag") == 500.0
    assert delta(entwurf, "umsatz_monat", "wert") == 0, "ein Entwurf ist kein Umsatz"

    _status(daten, erste)
    gestellt = _bereich(s, "buchhaltung")
    assert delta(gestellt, "rechnungsentwuerfe", "anzahl") == 0
    assert delta(gestellt, "umsatz_monat", "wert") == 500.0
    assert delta(gestellt, "umsatz_jahr", "wert") == 500.0
    assert delta(gestellt, "nicht_an_datev", "anzahl") == 1

    r = s.post(f"{BASE_URL}/api/invoices/{erste['id']}/storno", timeout=30)
    assert r.status_code == 200, r.text
    daten.direkt.append(("invoices", r.json()["id"]))
    storniert = _bereich(s, "buchhaltung")
    assert delta(storniert, "umsatz_monat", "wert") == 0, "der Storno-Beleg mindert"

    zweite = _rechnung(daten, kunde, 10000, 30.0)          # 300,00 netto
    _status(daten, zweite)
    r = s.post(f"{BASE_URL}/api/credit-notes", timeout=30, json={
        "original_invoice_id": zweite["id"], "reason": "correction",
        "items": [{"article_name": "TEST_Dashboard Gutschrift", "quantity": 1000,
                   "price_per_1000": 100.0}]})           # 100,00 netto
    assert r.status_code == 200, r.text
    daten.direkt.append(("credit_notes", r.json()["id"]))
    gutgeschrieben = _bereich(s, "buchhaltung")
    assert delta(gutgeschrieben, "umsatz_monat", "wert") == 200.0
    assert delta(gutgeschrieben, "offene_gutschriften", "wert") == 119.0, \
        "Guthaben des Kunden, brutto"

    # Offener Posten, 45 Tage alt und seit 10 Tagen fällig.
    dritte = _rechnung(daten, kunde, 1000, 100.0)          # 100,00 netto, 119,00 brutto
    _status(daten, dritte)
    jetzt = datetime.now(timezone.utc)
    _setzen("invoices", dritte["id"], {"invoice_date": jetzt - timedelta(days=45),
                                       "due_date": jetzt - timedelta(days=10)})
    alt = _bereich(s, "buchhaltung")
    klasse = lambda antwort: next(k for k in antwort["op_alter"] if k["bereich"] == "31-60")  # noqa: E731
    assert klasse(alt)["anzahl"] - klasse(vorher)["anzahl"] == 1
    assert round(klasse(alt)["betrag"] - klasse(vorher)["betrag"], 2) == 119.0
    assert delta(alt, "ueberfaellige_rechnungen", "anzahl") == 1
    assert delta(alt, "ueberfaellige_rechnungen", "betrag") == 119.0


@braucht_db
def test_auftragseingang_und_lagerware(daten):
    s = daten.s
    vorher = _bereich(s, "verkauf")
    angebot = daten.angebot(positionen=[_position(daten, quantity=10000, price_per_1000=120.0)])
    ab = daten.auftragsbestaetigung(angebot["id"])
    # Eine Lagerware-Position, noch nicht ausgelagert.
    items = ab["items"] + [{**ab["items"][0], "id": str(uuid.uuid4()), "is_stock_item": True,
                            "quantity": 3000, "picked_quantity": 1000, "position_number": 2}]
    _setzen("order_confirmations", ab["id"], {"items": items})
    nachher = _bereich(s, "verkauf")
    eingang = _zeile(nachher, "auftragseingang_monat")
    assert round(eingang["wert"] - _zeile(vorher, "auftragseingang_monat")["wert"], 2) == \
        round(ab["subtotal"], 2)
    assert eingang["vorjahr"] is not None
    assert (_zeile(nachher, "lagerware_nicht_ausgelagert")["anzahl"]
            - _zeile(vorher, "lagerware_nicht_ausgelagert")["anzahl"]) == 1


# ===========================================================================
# Die erweiterten Kennzahlen (seit 2026-12-03)
# ===========================================================================

def _lesen(sammlung: str, dok_id: str) -> dict:
    client, db = _mongo()
    try:
        return db[sammlung].find_one({"id": dok_id}, {"_id": 0})
    finally:
        client.close()


def _einfuegen(daten, sammlung: str, dok: dict) -> dict:
    """Direkt in die Datenbank, wo die API eine Datei verlangt; wird über
    ``daten.direkt`` wieder entfernt."""
    dok = {"id": str(uuid.uuid4()), **dok}
    client, db = _mongo()
    try:
        db[sammlung].insert_one(dict(dok))
    finally:
        client.close()
    daten.direkt.append((sammlung, dok["id"]))
    return dok


def _wert(antwort, schluessel) -> float:
    """Der Wert einer Kennzahl; ``None`` (noch keine Daten) zählt als 0."""
    return _zeile(antwort, schluessel)["wert"] or 0


@braucht_db
def test_wareneingang_schreibt_das_datum_einmal(daten):
    """``received_at`` entsteht bei der ersten Erfassung und bleibt bei einer
    Korrektur stehen; daran hängen Wareneingänge, Lieferzeit und Toleranz."""
    s = daten.s
    lager_vorher, einkauf_vorher = _bereich(s, "lager"), _bereich(s, "einkauf")
    vorgang = daten.bestellt()
    oid = vorgang["bestellung"]["id"]
    menge = vorgang["bestellung"]["items"][0]["quantity"]
    assert "received_at" not in _lesen("purchase_orders", oid)["items"][0]

    def erfassen(ist):
        r = s.put(f"{BASE_URL}/api/warehouse/incoming/receive", timeout=TIMEOUT,
                  json={"items": [{"order_id": oid, "item_index": 0, "delivered_quantity": ist}]})
        assert r.status_code == 200, r.text
        return _lesen("purchase_orders", oid)["items"][0]

    erfasst = erfassen(menge)
    erster = erfasst["received_at"]
    assert isinstance(erster, datetime), "als Datum, nicht als Text (CLAUDE.md 5.10)"

    lager, einkauf = _bereich(s, "lager"), _bereich(s, "einkauf")
    assert _wert(lager, "wareneingaenge_monat") - _wert(lager_vorher, "wareneingaenge_monat") == 1
    assert _zeile(einkauf, "lieferzeit_90")["wert"] is not None
    toleranz = _zeile(einkauf, "toleranzabweichungen_90")
    assert toleranz["wert"] == _wert(einkauf_vorher, "toleranzabweichungen_90"), \
        "die volle Menge liegt in der Toleranz"
    assert toleranz["hinweis"].startswith("von ")

    # Korrektur auf ein Zehntel: das Datum bleibt, die Toleranz ist gerissen.
    korrigiert = erfassen(max(1, menge // 10))
    assert korrigiert["received_at"] == erster
    einkauf = _bereich(s, "einkauf")
    assert (_wert(einkauf, "toleranzabweichungen_90")
            - _wert(einkauf_vorher, "toleranzabweichungen_90")) == 1


@braucht_db
def test_auftragsbestand_sinkt_mit_der_rechnung(daten):
    s = daten.s

    def bestand() -> float:
        return _zeile(_bereich(s, "ueberblick"), "auftragsbestand")["wert"]

    vorher = bestand()
    angebot = daten.angebot(positionen=[_position(daten, quantity=10000, price_per_1000=120.0)])
    ab = daten.auftragsbestaetigung(angebot["id"])
    assert round(bestand() - vorher, 2) == round(ab["subtotal"], 2)

    # Teilrechnung über die halbe Menge: 600,00 netto.
    r = s.post(f"{BASE_URL}/api/invoices", timeout=30, json={
        "invoice_type": "outgoing", "customer_id": ab["customer_id"],
        "customer_name": ab.get("customer_name") or "TEST_Dashboard",
        "order_confirmation_id": ab["id"],
        "items": [{"article_name": "TEST_Dashboard Teilrechnung", "quantity": 5000,
                   "price_per_1000": 120.0}]})
    assert r.status_code == 200, r.text
    daten.direkt.append(("invoices", r.json()["id"]))
    assert round(bestand() - vorher, 2) == round(ab["subtotal"] - 600.0, 2)


@braucht_db
def test_angebote_im_monat_mit_wert(daten):
    s = daten.s
    vorher = _bereich(s, "verkauf")
    daten.angebot(positionen=[_position(daten, quantity=10000, price_per_1000=120.0)])
    nachher = _bereich(s, "verkauf")
    zeile = _zeile(nachher, "angebote_monat")
    assert zeile["wert"] - _wert(vorher, "angebote_monat") == 1
    assert re.fullmatch(r"Wert [\d.]+ € netto", zeile["hinweis"]), zeile["hinweis"]
    assert zeile["vorjahr"] is not None


@braucht_db
def test_verbindlichkeiten_und_vorschau(daten):
    s = daten.s
    vorher = _bereich(s, "buchhaltung")
    faellig = (datetime.now(timezone.utc) + timedelta(days=10)).date().isoformat()
    _einfuegen(daten, "incoming_invoices", {
        "supplier_name": "TEST_Dashboard Lieferant", "invoice_number": "TEST_Dashboard-ER",
        "is_paid": False, "gross_amount": 238.0, "net_amount": 200.0, "due_date": faellig})
    nachher = _bereich(s, "buchhaltung")

    def delta(schluessel):
        return round(_wert(nachher, schluessel) - _wert(vorher, schluessel), 2)
    assert delta("verbindlichkeiten") == 238.0
    assert delta("vorschau_30") == -238.0, "in 30 Tagen fällig mindert die Vorschau"
    assert (_zeile(nachher, "eingangsrechnungen_faellig")["anzahl"]
            == _zeile(vorher, "eingangsrechnungen_faellig")["anzahl"]), "erst in 10 Tagen fällig"
