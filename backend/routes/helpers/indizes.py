"""
Index auf `id` (seit 2026-11-24, CLAUDE.md 7).

Jeder Datensatz traegt ein eigenes `id`-Feld (UUID-Text, CLAUDE.md 6), und
gelesen wird fast ueberall darueber: `find_one({"id": …})`, `{"id": {"$in":
…}}`. Einen Index darauf gab es in keiner Sammlung, jeder solche Zugriff las
die ganze Sammlung. Gemessen bei 2.500 Kunden: 3,0 ms ohne, 2,4 ms mit Index
je Zugriff - einzeln nicht zu spueren. Der Aufwand waechst aber mit jedem
Datensatz, und Listen loesen viele IDs auf einmal auf.

- **Nicht eindeutig.** Ein eindeutiger Index scheiterte an Altbestand mit
  Dubletten, und damit fehlte er ausgerechnet dort, wo die Daten am
  groessten sind. Die IDs vergibt der Server (`uuid4`), eine Dublette
  entsteht im Betrieb nicht.
- **Ein Fehler ist eine Warnung**, kein Startabbruch - ein fehlender Index
  bremst, er verfaelscht nichts. Das Anlegen ist idempotent. Der
  Server-Stack meldet sich als `wawi_app` mit `readWrite` an, das erlaubt
  `createIndex` (CLAUDE.md 8).
- Die Liste haelt `tests/test_id_index.py` gegen den Code: jede Sammlung, die
  ueber `id` gelesen wird, steht hier oder dort begruendet in
  `OHNE_ID_INDEX` (ein Dokument, eine Handvoll Einstellungen).
"""

#: Sammlungen, die ueber `id` gelesen werden und mit dem Bestand wachsen -
#: Stammdaten, Belege, Logistik. Name des Index: ``<sammlung>_id``.
ID_INDEX_SAMMLUNGEN = (
    # Stammdaten
    "customers", "suppliers", "articles", "users", "commission_partners",
    "stock_articles", "sample_articles", "decorated_articles", "customer_files",
    # Belege
    "sales_inquiries", "sales_quotes", "order_confirmations", "purchase_inquiries",
    "purchase_orders", "invoices", "incoming_invoices", "credit_notes",
    "dunning_processes", "dunning_runs", "running_sheets",
    # Logistik
    "packing_items", "registered_freight", "delivery_notes",
)


#: Weitere Indizes (seit 2026-11-24, CLAUDE.md §5.10): ``(sammlung, feld,
#: name)``. Die Artikel stecken eingebettet im Produkt; gesucht werden sie
#: ueber ihre ID (`GET /articles/variants/{id}`, Verweise) und ihre Nummer
#: (Zufallsnummer in `numbering`, `artikelnummer.vergeben_an`,
#: `GET /articles/variant-search`). **Nicht eindeutig**: die Nummer steckt
#: in einem Array, Altbestand traegt `null` (`helpers/artikelnummer`).
FELD_INDIZES = (
    ("articles", "variants.id", "articles_variants_id"),
    ("articles", "variants.article_number_7", "articles_variants_article_number_7"),
)


async def feld_indizes_anlegen(db, protokoll) -> int:
    """Die Indizes aus `FELD_INDIZES` anlegen - wie `id_indizes_anlegen`:
    idempotent, ein Fehler ist eine Warnung."""
    angelegt = 0
    for sammlung, feld, name in FELD_INDIZES:
        try:
            await db[sammlung].create_index(feld, name=name)
            angelegt += 1
        except Exception as exc:  # ein fehlender Index bremst, er verfaelscht nichts
            protokoll.warning("Index %s nicht angelegt: %s", name, exc)
    return angelegt


async def id_indizes_anlegen(db, protokoll) -> int:
    """Je Sammlung aus `ID_INDEX_SAMMLUNGEN` einen Index auf `id` anlegen.

    Gibt die Zahl der angelegten (bzw. schon vorhandenen) Indizes zurueck;
    jeder Fehler steht als Warnung in ``protokoll`` und haelt die uebrigen
    nicht auf.
    """
    angelegt = 0
    for sammlung in ID_INDEX_SAMMLUNGEN:
        try:
            await db[sammlung].create_index("id", name=f"{sammlung}_id")
            angelegt += 1
        except Exception as exc:  # ein fehlender Index bremst, er verfaelscht nichts
            protokoll.warning("Index %s_id nicht angelegt: %s", sammlung, exc)
    return angelegt
