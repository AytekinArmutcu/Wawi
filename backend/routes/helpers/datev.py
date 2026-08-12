"""DATEV-Konfiguration und Kontenvergabe (mit DB-Zugriff).

``services/datev_service.py`` bleibt eine reine Erzeugungsbibliothek; alles, was
aus der Datenbank kommt oder dorthin zurückgeschrieben wird, liegt hier.
"""
from ._state import get_db

#: Vorbelegung SKR03 — der im Handel verbreitetste Kontenrahmen. Alle Werte sind
#: über Einstellungen → Geschäftsregeln → DATEV änderbar; welche Konten gelten,
#: sagt der Steuerberater.
SKR03_DEFAULTS = {
    "revenue_accounts": {
        "domestic_19": "8400",      # Erlöse 19 % USt
        "domestic_7": "8300",       # Erlöse 7 % USt
        "intra_community": "8125",  # steuerfreie innergemeinschaftliche Lieferung
        "export": "8120",           # steuerfreie Umsätze § 4 Nr. 1a (Ausfuhr)
        "exempt": "8200",           # Erlöse (steuerfrei, sonstige)
    },
    "expense_accounts": {
        "domestic_19": "3400",      # Wareneingang 19 % Vorsteuer
        "domestic_7": "3300",       # Wareneingang 7 % Vorsteuer
        "intra_community": "3425",  # innergemeinschaftlicher Erwerb 19 %
        "export": "3550",           # Wareneingang ohne Vorsteuer
        "exempt": "3200",           # Wareneingang
    },
}

SKR04_DEFAULTS = {
    "revenue_accounts": {
        "domestic_19": "4400",
        "domestic_7": "4300",
        "intra_community": "4125",
        "export": "4120",
        "exempt": "4200",
    },
    "expense_accounts": {
        "domestic_19": "5400",
        "domestic_7": "5300",
        "intra_community": "5425",
        "export": "5550",
        "exempt": "5200",
    },
}

DEFAULT_DATEV_CONFIG = {
    "consultant_number": "",        # Beraternummer (vom Steuerberater)
    "client_number": "",            # Mandantennummer
    "fiscal_year_start": "0101",    # TTMM des Wirtschaftsjahresbeginns
    "account_length": 4,            # Sachkontenlänge
    "chart_of_accounts": "SKR03",
    "debitor_start": 10000,
    "creditor_start": 70000,
    "fixate": False,                # Festschreibung beim Import
    "label": "Business Central",    # Bezeichnung des Stapels
    **SKR03_DEFAULTS,
}


async def load_datev_config(db=None) -> dict:
    """Konfiguration aus ``business_rules.datev``, ergänzt um die Vorbelegung."""
    # Kein `db or get_db()`: Motor-Database-Objekte werfen bei Wahrheitstests.
    database = get_db() if db is None else db
    rules = await database.business_rules.find_one({}, {"_id": 0, "datev": 1}) or {}
    stored = rules.get("datev") or {}

    base = dict(DEFAULT_DATEV_CONFIG)
    if str(stored.get("chart_of_accounts") or "").upper() == "SKR04":
        base.update(SKR04_DEFAULTS)

    config = {**base, **{k: v for k, v in stored.items() if k not in ("revenue_accounts", "expense_accounts")}}
    # Konten einzeln mischen, damit eine teilweise gepflegte Liste die übrigen
    # Vorbelegungen nicht wegwirft.
    for key in ("revenue_accounts", "expense_accounts"):
        config[key] = {**base[key], **(stored.get(key) or {})}
    return config


def _next_account(existing: set, start: int) -> int:
    """Nächste freie Kontonummer ab ``start``."""
    used = {int(a) for a in existing if str(a).isdigit()}
    candidate = max([*used, start - 1]) + 1
    while candidate in used:
        candidate += 1
    return candidate


async def ensure_accounts(db, collection: str, field: str, start: int, ids: list) -> dict:
    """Fehlende DATEV-Konten vergeben und **fest speichern**.

    Stabile Nummern sind der Sinn der Übung: der Steuerberater führt die offenen
    Posten je Konto, eine Neuvergabe bei jedem Export wäre wertlos. Deshalb wird
    hier geschrieben, nicht bloß gerechnet.

    Rückgabe: ``{id: kontonummer}`` für alle angefragten IDs, die es gibt.
    """
    if not ids:
        return {}

    docs = await db[collection].find({}, {"_id": 0, "id": 1, field: 1}).to_list(10000)
    accounts = {d["id"]: str(d.get(field) or "") for d in docs}
    taken = {v for v in accounts.values() if v}

    result = {}
    for entity_id in ids:
        if entity_id not in accounts:
            continue
        current = accounts[entity_id]
        if not current:
            current = str(_next_account(taken, start))
            taken.add(current)
            await db[collection].update_one({"id": entity_id}, {"$set": {field: current}})
        result[entity_id] = current
    return result
