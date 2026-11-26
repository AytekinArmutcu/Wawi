"""Testdaten, die ein Integrationstest selbst mitbringt und wieder abraeumt.

Die alten Suiten aus der Emergent-Zeit setzten Daten voraus: feste IDs der
Sandbox, "mindestens einen Lieferanten", `ANG-2026-00007`. Auf einer leeren
Datenbank (CI) waren sie deshalb rot; bis 2026-09-28 standen 205 davon in einer
Abwahlliste. Neue Tests legen ihre Daten hierueber an:

    @pytest.fixture(scope="module")
    def daten():
        d = Testdaten(sitzung(), "TEST_Angebot")
        yield d
        d.aufraeumen()

    def test_x(daten):
        kunde = daten.kunde()
        ...
        daten.merken(f"/api/sales-quotes/{angebot['id']}")

Abgeraeumt wird in umgekehrter Reihenfolge, Belege also vor dem Kunden, und
ueber die API. Was die API absichtlich nicht loescht, bleibt stehen: ein
bestelltes Angebot (409, `NICHT_MEHR_LOESCHBAR`) und damit sein Kunde, der
dann nur gesperrt wird (CLAUDE.md §5.12a). Auf der Wegwerf-Datenbank der CI
egal; lokal traegt alles die Marke im Namen. Ausnahmen: eine
Bestellung, die die API ablehnt (bestellt, zusammengefuehrt, mit Folgebelegen),
geht direkt ueber die Datenbank (`bestellungen_direkt_entfernen`); ebenso seit
2026-11-12 eine AB mit Folgebelegen und ein Produkt mit Verweisen
(`direkt_entfernen`).
"""
import os
import secrets
import uuid

import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
TIMEOUT = 30


#: Laufende Zahl fuer `artikelnummer`, je Prozess an zufaelliger Stelle.
_NUMMERN = [secrets.randbelow(900_000)]


def artikelnummer(erste: str = "9") -> str:
    """Eine 7-stellige Artikelnummer fuer Testdaten.

    Der Server nimmt keine Nummer zweimal (`helpers/artikelnummer`); seit
    2026-10-12 ist das Format frei, 7 Ziffern wie die automatisch vergebenen
    bleiben fuer Testdaten trotzdem die unauffaelligste Wahl. Innerhalb eines
    Laufs wiederholt sich keine Nummer.
    """
    _NUMMERN[0] = (_NUMMERN[0] + 1) % 1_000_000
    return f"{erste}{_NUMMERN[0]:06d}"


def sitzung() -> requests.Session:
    """Angemeldete Sitzung mit dem Testzugang aus der Umgebung (CLAUDE.md §5.8)."""
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", timeout=TIMEOUT, json={
        "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
        "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
    })
    assert r.status_code == 200, f"Login fehlgeschlagen: {r.text}"
    s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    return s


class Testdaten:
    """Legt Stammdaten an und merkt sich alles zum Abraeumen."""

    def __init__(self, session: requests.Session, marke: str):
        self.s = session
        self.marke = marke
        self._pfade: list[str] = []

    def _anlegen(self, pfad: str, daten: dict, huelle: str | None = None) -> dict:
        r = self.s.post(f"{BASE_URL}{pfad}", json=daten, timeout=TIMEOUT)
        assert r.status_code in (200, 201), f"{pfad}: {r.status_code} {r.text[:300]}"
        obj = r.json()[huelle] if huelle else r.json()
        self.merken(f"{pfad}/{obj['id']}")
        return obj

    def merken(self, pfad: str) -> None:
        """Einen Datensatz, den der Test selbst angelegt hat, mit abraeumen."""
        self._pfade.append(pfad)

    def kunde(self, **felder) -> dict:
        zusatz = uuid.uuid4().hex[:6]
        daten = {
            "company": f"{self.marke} Kunde {zusatz}",
            "first_name": "Test", "last_name": f"Kunde {zusatz}",
            "email": f"einkauf-{zusatz}@kunde-test.example.com",
            "billing_address": {"address_type": "billing", "street": "Teststr. 1",
                                "postal_code": "10115", "city": "Berlin", "country": "DE"},
        }
        daten.update(felder)
        return self._anlegen("/api/customers", daten)

    def interessent(self) -> dict:
        """Ein Interessent (INT-Nummer) - ueber den Weg der Oberflaeche,
        `POST /customers/quick-create`."""
        r = self.s.post(f"{BASE_URL}/api/customers/quick-create", timeout=TIMEOUT,
                        json={"company": f"{self.marke} Interessent {uuid.uuid4().hex[:6]}"})
        assert r.status_code in (200, 201), r.text
        obj = r.json()
        self.merken(f"/api/customers/{obj['id']}")
        return obj

    def lieferant(self, **felder) -> dict:
        zusatz = uuid.uuid4().hex[:6]
        daten = {
            "name": f"{self.marke} Lieferant {zusatz}",
            "email_inquiries": f"anfrage-{zusatz}@lieferant-test.example.com",
            "email_orders": f"bestellung-{zusatz}@lieferant-test.example.com",
        }
        daten.update(felder)
        return self._anlegen("/api/suppliers", daten)

    def artikel(self, **felder) -> dict:
        """Ein Produkt (im Code `articles`, CLAUDE.md §11)."""
        daten = {"name": f"{self.marke} Produkt {uuid.uuid4().hex[:6]}"}
        daten.update(felder)
        # Die Antwort traegt das Produkt unter "article" (dazu die Meldung
        # ueber zusammengefuehrte Duplikate).
        return self._anlegen("/api/articles", daten, huelle="article")

    def position(self, artikel: dict, **felder) -> dict:
        """Eine vollstaendige Angebotsposition (wie `POST /sales-quotes` sie annimmt)."""
        item = {
            "position_number": 1,
            "article_id": artikel["id"], "article_name": artikel["name"],
            "material": "pe", "material_thickness": 50,
            "print_sides": "one_sided", "color_count": "2",
            "width": 100, "length": 200,
            "quantity": 5000, "price_per_1000": 120.0,
        }
        item.update(felder)
        return item

    def angebot(self, kunde: dict | None = None, positionen: list | None = None,
                **felder) -> dict:
        """Ein Angebot im Entwurf, direkt angelegt (CLAUDE.md §5.1b). Ohne
        Angaben mit eigenem Kunden, eigenem Produkt und einer Position."""
        kunde = kunde or self.kunde()
        if positionen is None:
            positionen = [self.position(self.artikel())]
        daten = {"customer_id": kunde["id"], "items": positionen}
        daten.update(felder)
        return self._anlegen("/api/sales-quotes", daten)

    def verkaufsanfrage(self, kunde: dict | None = None, positionen: list | None = None,
                        **felder) -> dict:
        kunde = kunde or self.kunde()
        if positionen is None:
            positionen = [self.position(self.artikel())]
        daten = {"customer_id": kunde["id"], "items": positionen}
        daten.update(felder)
        return self._anlegen("/api/sales-inquiries", daten)

    def einkaufsanfrage(self, kunde: dict | None = None, positionen: list | None = None,
                        **felder) -> dict:
        kunde = kunde or self.kunde()
        if positionen is None:
            positionen = [self.position(self.artikel())]
        daten = {"customer_id": kunde["id"], "items": positionen}
        daten.update(felder)
        return self._anlegen("/api/purchase-inquiries", daten)

    @staticmethod
    def varianten(lieferant: dict, mengen=(10000, 25000, 50000), ek=(90.0, 80.0, 70.0)) -> list:
        """Varianten, wie `convert-to-quote` sie aus der Einkaufsanfrage
        verlangt: je EK, Lieferant und Lieferzeit (routes/purchase.py) - und
        je ein VK (EK x 1,3, wie die Kalkulation). Ohne VK liesse sich seit
        2026-11-26 keine Staffel freigeben (`sales.assert_verkaufspreise`)."""
        return [{
            "label": f"Staffel {menge}", "quantity": menge, "is_base": i == 0,
            "material": "pe", "material_thickness": 50,
            "supplier_id": lieferant["id"], "supplier_name": lieferant["name"],
            "purchase_price_per_1000": preis, "delivery_time_min": 3, "delivery_time_max": 4,
            "selected_vk_per_1000": round(preis * 1.3, 2),
            "price_calculation": {"result": {"preise": [{"k": "VK", "v": round(preis * 1.3, 2)}]}},
        } for i, (menge, preis) in enumerate(zip(mengen, ek))]

    def lesen(self, pfad: str) -> dict:
        r = self.s.get(f"{BASE_URL}{pfad}", timeout=TIMEOUT)
        assert r.status_code == 200, f"{pfad}: {r.status_code} {r.text[:300]}"
        return r.json()

    def freigeben(self, angebot_id: str) -> dict:
        """Positionen freigeben und das Angebot ueber den eigenen Endpunkt
        freigeben - den Status per PUT zu setzen, lehnt der Server ab."""
        angebot = self.lesen(f"/api/sales-quotes/{angebot_id}")
        for item in angebot["items"]:
            item["approved"] = True
        r = self.s.put(f"{BASE_URL}/api/sales-quotes/{angebot_id}", json=angebot, timeout=TIMEOUT)
        assert r.status_code == 200, r.text
        r = self.s.post(f"{BASE_URL}/api/sales-quotes/{angebot_id}/approve", timeout=TIMEOUT)
        assert r.status_code == 200, r.text
        return self.lesen(f"/api/sales-quotes/{angebot_id}")

    def bestellen(self, angebot_id: str) -> dict:
        """Freigegebenes Angebot -> Bestellung (eine je Lieferant; hier die erste)."""
        r = self.s.post(f"{BASE_URL}/api/sales-quotes/{angebot_id}/convert-to-purchase-order",
                        timeout=TIMEOUT)
        assert r.status_code == 200, r.text
        order_id = r.json()["order_id"]
        self.merken(f"/api/purchase-orders/{order_id}")
        return self.lesen(f"/api/purchase-orders/{order_id}")

    def auftragsbestaetigung(self, angebot_id: str) -> dict:
        """AB direkt aus dem Angebot (`convert-to-confirmation`, CLAUDE.md
        §5.5e): ohne Bestellung, Status `draft`. Der kuerzeste Weg zu einer AB;
        das Angebot bleibt Entwurf und laesst sich wieder loeschen."""
        r = self.s.post(f"{BASE_URL}/api/sales-quotes/{angebot_id}/convert-to-confirmation",
                        timeout=TIMEOUT)
        assert r.status_code == 200, r.text
        ab_id = r.json()["confirmation_id"]
        self.merken(f"/api/order-confirmations/{ab_id}")
        return self.lesen(f"/api/order-confirmations/{ab_id}")

    def bestellt(self, kunde: dict | None = None, positionen: list | None = None,
                 laufzettel: dict | None = None, angebot: dict | None = None) -> dict:
        """Angebot -> Freigabe -> Bestellung -> "bestellt", der Anfang von
        `lieferkette`. "Bestellt" legt die AB an (CLAUDE.md §5.5d); sie wird
        mit abgeraeumt. Angebot und Bestellung kommen frisch gelesen zurueck,
        im Stand nach dem Bestellen.

        Ohne Positionen eine mit eigenem Lieferanten. `angebot` nimmt ein schon
        angelegtes Angebot im Entwurf (etwa mit Transportdaten), `laufzettel`
        (Felder) legt vor dem Bestellen einen Laufzettel an.
        """
        if angebot is None:
            kunde = kunde or self.kunde()
            if positionen is None:
                lieferant = self.lieferant()
                positionen = [self.position(self.artikel(), purchase_price_per_1000=80.0,
                                            supplier_id=lieferant["id"],
                                            supplier_name=lieferant["name"])]
            angebot = self.angebot(kunde=kunde, positionen=positionen)
        else:
            kunde = kunde or self.lesen(f"/api/customers/{angebot['customer_id']}")
        self.freigeben(angebot["id"])
        if laufzettel is not None:
            felder = {"quote_id": angebot["id"],
                      "customer_name": kunde.get("company") or kunde.get("last_name")}
            felder.update(laufzettel)
            self._anlegen("/api/running-sheets", felder)
        bestellung = self.bestellen(angebot["id"])
        oid = bestellung["id"]
        r = self.s.put(f"{BASE_URL}/api/purchase-orders/{oid}", json={"status": "ordered"},
                       timeout=TIMEOUT)
        assert r.status_code == 200, r.text
        r = self.s.get(f"{BASE_URL}/api/order-confirmations", params={"purchase_order_id": oid},
                       timeout=TIMEOUT)
        assert r.status_code == 200, r.text
        ab = next(a for a in r.json() if a.get("purchase_order_id") == oid)
        self.merken(f"/api/order-confirmations/{ab['id']}")
        return {"kunde": kunde, "angebot": self.lesen(f"/api/sales-quotes/{angebot['id']}"),
                "bestellung": self.lesen(f"/api/purchase-orders/{oid}"), "ab": ab}

    def lieferkette(self, kunde: dict | None = None, positionen: list | None = None,
                    laufzettel: dict | None = None, angebot: dict | None = None) -> dict:
        """Die ganze Kette bis zum Lieferschein, wie im Betrieb:

        Angebot -> Freigabe -> Bestellung -> "bestellt" (legt die AB an) ->
        Wareneingang je Position -> an die Logistik -> Fracht (legt den
        Lieferschein an). Nach dem Muster von test_fracht_nur_einmal.py, aber
        ueber ein Angebot - sonst fehlt der Bezug Lieferschein -> AB -> Angebot,
        an dem die Rechnungs-Vorbelegung haengt (CLAUDE.md §5.6b).

        Die Positionen brauchen supplier_id (derselbe Lieferant fuer alle).
        `laufzettel` (Felder) legt einen Laufzettel zum Angebot an, bevor
        bestellt wird - wie im ueblichen Ablauf. `angebot` nimmt ein schon
        angelegtes Angebot im Entwurf (wie bei `bestellt`).
        """
        vorgang = self.bestellt(kunde=kunde, positionen=positionen, laufzettel=laufzettel,
                                angebot=angebot)
        kunde, angebot, ab = vorgang["kunde"], vorgang["angebot"], vorgang["ab"]
        bestellung = vorgang["bestellung"]
        oid = bestellung["id"]

        for i, item in enumerate(bestellung["items"]):
            menge = item["quantity"]
            for r in (
                self.s.put(f"{BASE_URL}/api/production-plan/{oid}/items/{i}/delivered-quantity",
                           json={"delivered_quantity": menge}, timeout=TIMEOUT),
                self.s.put(f"{BASE_URL}/api/warehouse/incoming/receive", timeout=TIMEOUT,
                           json={"items": [{"order_id": oid, "item_index": i,
                                            "delivered_quantity": menge}]}),
                self.s.post(f"{BASE_URL}/api/warehouse/incoming/send-to-logistics", timeout=TIMEOUT,
                            json={"items": [{"order_id": oid, "item_index": i}]}),
            ):
                assert r.status_code == 200, r.text

        r = self.s.get(f"{BASE_URL}/api/packing-items", params={"limit": 500}, timeout=TIMEOUT)
        assert r.status_code == 200, r.text
        verpackung = [p for p in r.json() if p.get("purchase_order_id") == oid]
        assert len(verpackung) == len(bestellung["items"]), verpackung
        r = self.s.post(f"{BASE_URL}/api/registered-freight", timeout=TIMEOUT, json={
            "carrier": "Test-Spedition", "customer_id": kunde["id"],
            "customer_name": kunde.get("company") or kunde.get("last_name"),
            "packing_item_ids": [p["id"] for p in verpackung]})
        assert r.status_code == 200, r.text
        fracht = r.json()
        self.merken(f"/api/registered-freight/{fracht['id']}")
        assert fracht.get("delivery_note_id"), fracht
        return {"kunde": kunde, "angebot": angebot, "bestellung": bestellung, "ab": ab,
                "verpackung": verpackung, "fracht": fracht,
                "lieferschein_id": fracht["delivery_note_id"]}

    def aufraeumen(self) -> None:
        abgelehnt = []
        for pfad in reversed(self._pfade):
            try:
                r = self.s.delete(f"{BASE_URL}{pfad}", timeout=TIMEOUT)
            except requests.RequestException:
                continue  # Aufraeumen darf einen Testlauf nicht abbrechen
            if r.status_code != 409:
                continue
            if pfad.startswith("/api/purchase-orders/"):
                abgelehnt.append(pfad.rsplit("/", 1)[-1])
            # AB und Produkt loescht die API seit 2026-11-12 nur noch ohne
            # Folgebelege bzw. Verweise (CLAUDE.md 5.5e, 5.1a). Sie gehen hier
            # sofort ueber die Datenbank - so wie vorher ueber die API -, damit
            # die Pfade danach (Angebot, Kunde) wie bisher abgeraeumt werden.
            elif pfad.startswith("/api/order-confirmations/"):
                direkt_entfernen("order_confirmations", [pfad.rsplit("/", 1)[-1]])
            elif pfad.startswith("/api/articles/"):
                direkt_entfernen("articles", [pfad.rsplit("/", 1)[-1]])
        bestellungen_direkt_entfernen(abgelehnt)
        self._pfade.clear()


def api_oder_direkt(antwort, sammlung: str, dok_id) -> None:
    """Fuer eigene Teardowns: lehnte die API das Loeschen mit 409 ab (AB mit
    Folgebelegen, Produkt mit Verweisen, seit 2026-11-12), geht das Dokument
    ueber die Datenbank - wie vorher ueber die API."""
    if getattr(antwort, "status_code", None) == 409:
        direkt_entfernen(sammlung, [dok_id])


#: Pfade, deren 409 beim Aufraeumen ueber die Datenbank geht (seit 2026-11-12).
_DIREKT_NACH_409 = {"order-confirmations": "order_confirmations", "articles": "articles"}


def nach_409_direkt(antwort, pfad: str) -> None:
    """Wie `api_oder_direkt`, fuer Aufraeum-Schleifen ueber beliebige Pfade
    (``/api/<art>/<id>``): nur AB und Produkt gehen bei 409 ueber die
    Datenbank, alles andere bleibt, wie die API es entschieden hat."""
    teile = [t for t in str(pfad).split("?")[0].split("/") if t]
    if len(teile) == 3 and teile[0] == "api" and teile[1] in _DIREKT_NACH_409:
        api_oder_direkt(antwort, _DIREKT_NACH_409[teile[1]], teile[2])


def direkt_entfernen(sammlung: str, ids=None, filter_: dict | None = None) -> None:
    """Dokumente eines Tests aus der Datenbank, die die API nicht mehr loescht -
    eine AB mit Folgebelegen, ein Produkt mit Verweisen (seit 2026-11-12).

    Ueber ihre ``ids`` oder einen ``filter_`` (etwa die Lagerpositionen der
    eigenen Testprodukte). Nur genau das, nichts, was daran haengt; das
    entspricht dem frueheren Loeschen ueber die API. Ohne erreichbare
    Datenbank (`MONGO_URL`, `DB_NAME` wie beim Backend) bleibt alles stehen.
    """
    ids = [i for i in (ids or []) if isinstance(i, str) and i]
    url = os.environ.get("MONGO_URL")
    if not url or not (ids or filter_):
        return
    try:
        from pymongo import MongoClient

        client = MongoClient(url, serverSelectionTimeoutMS=3000)
        try:
            db = client[os.environ.get("DB_NAME", "business_central")]
            db[sammlung].delete_many(filter_ if filter_ else {"id": {"$in": ids}})
        finally:
            client.close()
    except Exception:  # noqa: BLE001 - Aufraeumen darf einen Testlauf nie kippen
        pass


def bestellungen_direkt_entfernen(order_ids) -> None:
    """Bestellungen eines Tests, die die API nicht mehr loescht, aus der Datenbank.

    Seit 2026-10-12 loescht `DELETE /purchase-orders/{id}` nur noch einen
    Entwurf ohne Folgebelege (CLAUDE.md §5.5d). Wer bestellt, laesst die
    Bestellung also stehen. Hier geht sie samt dem, was an ihr haengt: AB,
    Verpackungspositionen und Lieferscheine mit ihrer `purchase_order_id`.

    Nur die uebergebenen IDs, die es noch gibt - also nur, was der Test selbst
    angelegt hat. Erst nach dem Loeschen ueber die API aufrufen; einen Entwurf
    hat die API dann schon entfernt. Ohne erreichbare Datenbank (`MONGO_URL`,
    `DB_NAME` wie beim Backend) bleibt alles stehen, wie ein bestelltes Angebot.
    """
    ids = [i for i in (order_ids or []) if isinstance(i, str) and i]
    url = os.environ.get("MONGO_URL")
    if not ids or not url:
        return
    try:
        from pymongo import MongoClient

        client = MongoClient(url, serverSelectionTimeoutMS=3000)
        try:
            db = client[os.environ.get("DB_NAME", "business_central")]
            ids = [d["id"] for d in db.purchase_orders.find({"id": {"$in": ids}}, {"id": 1})]
            if ids:
                for sammlung in ("order_confirmations", "packing_items", "delivery_notes"):
                    db[sammlung].delete_many({"purchase_order_id": {"$in": ids}})
                # Seit 2026-11-26 haengen weitere Bestellungen in der Liste der
                # AB (eine AB je Angebot, CLAUDE.md 5.5e).
                db.order_confirmations.delete_many({"purchase_order_ids": {"$in": ids}})
                db.purchase_orders.delete_many({"id": {"$in": ids}})
        finally:
            client.close()
    except Exception:  # noqa: BLE001 - Aufraeumen darf einen Testlauf nie kippen
        pass


# ---------------------------------------------------------------------------
# Wegwerf-MongoDB in den Container-Tests
# ---------------------------------------------------------------------------

#: Wie lange ein Test auf seine Wegwerf-MongoDB wartet, nach Uhr. 60 Schleifen
#: zu je einem `docker exec` reichten auf dem CI-Runner nicht immer (2026-10-21,
#: CI zu PR #41: 3573 gruen, 4 Fehler nur in dieser Fixture).
MONGO_WARTEZEIT = 120


def mongo_nicht_bereit(docker: str, name: str) -> str:
    """Fehlertext samt der letzten Zeilen des Container-Logs - ohne sie ist
    "wird nicht bereit" in der CI nicht zu deuten."""
    import subprocess
    logs = subprocess.run([docker, "logs", "--tail", "25", name],
                          capture_output=True, text=True, timeout=30)
    return (f"Wegwerf-Mongo wird nicht bereit ({MONGO_WARTEZEIT} s):\n"
            + (logs.stdout + logs.stderr)[-2000:])
