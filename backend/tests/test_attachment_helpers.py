"""Unit tests für die zentrale Kundendatei-Ablage — reine dict-in/dict-out-Logik.

Kein laufender Server nötig (Muster: ``test_customer_analytics.py``).
Die DB-behafteten Funktionen werden gegen einen minimalen Fake-Motor getestet,
der die Zahl der Roundtrips mitzählt — das schützt den E-Mail-Pfad gegen N+1.
"""
import asyncio
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from models import Attachment  # noqa: E402
from routes.helpers.attachments import (  # noqa: E402
    adopt_inline_attachments,
    attachment_label,
    collect_usages_from_documents,
    content_hash,
    default_display_name,
    is_allowed_filename,
    label_with_suffix,
    matches_query,
    resolve_attachment_contents,
)


# ---------------------------------------------------------------------------
# Fake-Motor: nur so viel wie die getesteten Helfer brauchen
# ---------------------------------------------------------------------------

class _FakeCursor:
    def __init__(self, docs):
        self._docs = docs

    def limit(self, n):
        return _FakeCursor(self._docs[:n])

    async def to_list(self, _length):
        return self._docs


class _FakeCollection:
    def __init__(self, docs=None):
        self.docs = list(docs or [])
        self.find_calls = 0
        self.find_one_calls = 0
        self.inserted = []

    def find(self, query, _projection=None):
        self.find_calls += 1
        ids = query.get("id")
        if isinstance(ids, dict) and "$in" in ids:
            return _FakeCursor([d for d in self.docs if d["id"] in ids["$in"]])
        # Gleichheitsabfrage (Relink über customer_id/filename/file_size)
        return _FakeCursor([
            d for d in self.docs if all(d.get(k) == v for k, v in query.items())
        ])

    async def find_one(self, query, _projection=None):
        self.find_one_calls += 1
        for doc in self.docs:
            if all(doc.get(k) == v for k, v in query.items()):
                return doc
        return None

    async def insert_one(self, doc):
        self.inserted.append(doc)
        self.docs.append(doc)


class _FakeDb:
    def __init__(self, customer_files=None):
        self.customer_files = _FakeCollection(customer_files)


# ---------------------------------------------------------------------------
# attachment_label / default_display_name / label_with_suffix
# ---------------------------------------------------------------------------

def test_attachment_label_prefers_display_name():
    assert attachment_label({"display_name": "Logo 2026", "filename": "scan_0034.pdf"}) == "Logo 2026"


def test_attachment_label_falls_back_to_filename():
    assert attachment_label({"filename": "scan_0034.pdf"}) == "scan_0034.pdf"
    assert attachment_label({}) == ""
    assert attachment_label(None) == ""


def test_default_display_name_strips_extension():
    assert default_display_name("Zeichnung Größe.pdf") == "Zeichnung Größe"
    assert default_display_name("ohne_endung") == "ohne_endung"
    assert default_display_name("") == "Datei"


def test_label_with_suffix_appends_original_extension():
    assert label_with_suffix("Logo 2026", "scan.pdf") == "Logo 2026.pdf"
    # bereits passende Endung wird nicht verdoppelt
    assert label_with_suffix("Logo.pdf", "scan.pdf") == "Logo.pdf"


def test_is_allowed_filename():
    assert is_allowed_filename("druckdaten.ai")
    assert is_allowed_filename("Angebot.PDF")
    assert not is_allowed_filename("virus.exe")
    assert not is_allowed_filename("ohne_endung")


def test_content_hash_is_stable_and_distinguishing():
    assert content_hash("AAA=") == content_hash("AAA=")
    assert content_hash("AAA=") != content_hash("BBB=")


# ---------------------------------------------------------------------------
# Pydantic: Referenz-Attachment UND Legacy-Attachment müssen validieren
# ---------------------------------------------------------------------------

def test_attachment_accepts_reference_without_file_data():
    """Ohne diese Lockerung wirft PUT /purchase-orders einen 422er."""
    att = Attachment(filename="logo.pdf", file_id="f1", display_name="Logo 2026")
    assert att.file_data is None
    assert att.file_id == "f1"


def test_attachment_accepts_legacy_inline_payload():
    att = Attachment(filename="logo.pdf", file_type="application/pdf", file_size=3, file_data="AAA=")
    assert att.file_id is None
    assert att.file_data == "AAA="


def test_purchase_order_update_validates_reference_attachments():
    """`PurchaseOrderUpdate.items` ist pydantic-validiert (List[QuoteItem]).

    Wäre `file_data` weiterhin Pflicht, würde jedes PUT /purchase-orders mit
    Referenz-Anhängen mit 422 abgewiesen.
    """
    from models import PurchaseOrderUpdate  # lokal: hält den Modul-Import schlank

    update = PurchaseOrderUpdate(items=[{
        "position_number": 1,
        "article_id": "a1",
        "article_name": "Beutel",
        "quantity": 1000,
        "unit_price": 0.12,
        "total_price": 120.0,
        "attachments": [{"id": "u1", "file_id": "f1", "display_name": "Logo", "filename": "logo.pdf"}],
    }])
    att = update.items[0].attachments[0]
    assert att.file_id == "f1"
    assert att.file_data is None


# ---------------------------------------------------------------------------
# collect_usages_from_documents
# ---------------------------------------------------------------------------

def _inquiry(doc_id, number, items):
    return {"id": doc_id, "inquiry_number": number, "created_at": "2026-08-10T10:00:00+00:00", "items": items}


def test_usages_map_file_to_document_and_position():
    docs = [_inquiry("d1", "VA-2026-00012", [
        {"position_number": 2, "article_name": "Beutel", "attachments": [{"file_id": "f1"}]},
    ])]
    usages = collect_usages_from_documents(docs, "sales_inquiry", "inquiry_number", "Verkaufsanfrage", "K1")
    assert list(usages) == ["f1"]
    entry = usages["f1"][0]
    assert entry["document_number"] == "VA-2026-00012"
    assert entry["position_number"] == 2
    assert entry["article_name"] == "Beutel"
    assert entry["document_label"] == "Verkaufsanfrage"


def test_usages_skip_positions_of_other_customers():
    """Sammelbestellung: die Position gehört ihrem Herkunftskunden."""
    docs = [_inquiry("d1", "BEST-2026-00019", [
        {"position_number": 1, "attachments": [{"file_id": "mine"}]},
        {"position_number": 2, "source_customer_id": "K2", "attachments": [{"file_id": "foreign"}]},
        {"position_number": 3, "source_customer_id": "K1", "attachments": [{"file_id": "mine-explicit"}]},
    ])]
    usages = collect_usages_from_documents(docs, "purchase_order", "inquiry_number", "Bestellung", "K1")
    assert set(usages) == {"mine", "mine-explicit"}


def test_same_file_in_three_documents_yields_three_usages():
    """VA -> Angebot -> Bestellung: eine Datei, drei Fundstellen."""
    item = [{"position_number": 2, "attachments": [{"file_id": "f1"}]}]
    usages = {}
    for doc_id, number, dtype, label in [
        ("d1", "VA-2026-00012", "sales_inquiry", "Verkaufsanfrage"),
        ("d2", "ANG-2026-00031", "sales_quote", "Angebot"),
        ("d3", "BEST-2026-00019", "purchase_order", "Bestellung"),
    ]:
        for file_id, entries in collect_usages_from_documents(
            [_inquiry(doc_id, number, item)], dtype, "inquiry_number", label, "K1"
        ).items():
            usages.setdefault(file_id, []).extend(entries)

    assert list(usages) == ["f1"]
    assert len(usages["f1"]) == 3
    assert [u["document_number"] for u in usages["f1"]] == [
        "VA-2026-00012", "ANG-2026-00031", "BEST-2026-00019",
    ]


def test_attachments_without_file_id_are_not_indexed():
    """Legacy-Inline-Anhänge tauchen erst nach der Adoption im Tab auf."""
    docs = [_inquiry("d1", "VA-1", [{"position_number": 1, "attachments": [{"file_data": "AAA=", "filename": "a.pdf"}]}])]
    assert collect_usages_from_documents(docs, "sales_inquiry", "inquiry_number", "VA", "K1") == {}


# ---------------------------------------------------------------------------
# matches_query
# ---------------------------------------------------------------------------

def _meta(**kw):
    return {"display_name": "Logo 2026", "filename": "scan_0034.pdf", **kw}


def test_search_matches_display_name_filename_and_document_number():
    usages = [{"document_number": "ANG-2026-00031", "article_name": "Standbodenbeutel"}]
    assert matches_query(_meta(), usages, "logo")
    assert matches_query(_meta(), usages, "scan_00")
    assert matches_query(_meta(), usages, "ANG-2026-00031")
    assert matches_query(_meta(), usages, "standboden")
    assert not matches_query(_meta(), usages, "BEST-")


def test_empty_search_matches_everything():
    assert matches_query(_meta(), [], "")
    assert matches_query(_meta(), [], None)
    assert matches_query(_meta(), [], "   ")


# ---------------------------------------------------------------------------
# resolve_attachment_contents
# ---------------------------------------------------------------------------

def test_resolve_prefers_inline_legacy_data():
    db = _FakeDb()
    result = asyncio.run(resolve_attachment_contents(
        db, [{"filename": "alt.pdf", "file_data": "SU5MSU5F"}]
    ))
    assert result == [{"filename": "alt.pdf", "content": "SU5MSU5F"}]
    assert db.customer_files.find_calls == 0


def test_resolve_looks_up_reference_and_uses_display_name():
    db = _FakeDb([{"id": "f1", "filename": "scan_0034.pdf", "display_name": "Logo 2026", "file_data": "REFUQQ=="}])
    result = asyncio.run(resolve_attachment_contents(
        db, [{"file_id": "f1", "filename": "scan_0034.pdf", "display_name": "Logo 2026"}]
    ))
    # Anzeigename mit Original-Endung — im Postfach soll nicht "scan_0034.pdf" stehen
    assert result == [{"filename": "Logo 2026.pdf", "content": "REFUQQ=="}]


def test_resolve_mixed_list_uses_exactly_one_roundtrip():
    """Schutz gegen N+1 beim E-Mail-Versand."""
    db = _FakeDb([
        {"id": "f1", "filename": "a.pdf", "display_name": "A", "file_data": "QQ=="},
        {"id": "f2", "filename": "b.pdf", "display_name": "B", "file_data": "Qg=="},
        {"id": "f3", "filename": "c.pdf", "display_name": "C", "file_data": "Qw=="},
    ])
    attachments = [
        {"file_id": "f1", "filename": "a.pdf", "display_name": "A"},
        {"file_id": "f2", "filename": "b.pdf", "display_name": "B"},
        {"filename": "legacy.pdf", "file_data": "TEVHQUNZ"},
        {"file_id": "f3", "filename": "c.pdf", "display_name": "C"},
    ]
    result = asyncio.run(resolve_attachment_contents(db, attachments))
    assert len(result) == 4
    assert db.customer_files.find_calls == 1


def test_resolve_skips_dangling_reference():
    db = _FakeDb()
    result = asyncio.run(resolve_attachment_contents(db, [{"file_id": "weg", "filename": "x.pdf"}]))
    assert result == []


def test_resolve_handles_empty_input():
    db = _FakeDb()
    assert asyncio.run(resolve_attachment_contents(db, None)) == []
    assert asyncio.run(resolve_attachment_contents(db, [])) == []


# ---------------------------------------------------------------------------
# adopt_inline_attachments
# ---------------------------------------------------------------------------

def test_adopt_replaces_inline_payload_with_reference():
    db = _FakeDb()
    items = [{"attachments": [
        {"id": "a1", "filename": "Logo.pdf", "file_type": "application/pdf", "file_size": 4, "file_data": "QUJDRA=="},
    ]}]
    adopted = asyncio.run(adopt_inline_attachments(db, items, "K1"))

    assert adopted == 1
    att = items[0]["attachments"][0]
    assert "file_data" not in att
    assert att["file_id"] == db.customer_files.inserted[0]["id"]
    assert att["display_name"] == "Logo"          # Dateiname ohne Endung
    assert att["id"] == "a1"                       # Fundstellen-ID bleibt erhalten
    assert db.customer_files.inserted[0]["customer_id"] == "K1"


def test_adopt_is_idempotent_for_existing_references():
    db = _FakeDb()
    items = [{"attachments": [{"id": "a1", "file_id": "f1", "filename": "Logo.pdf"}]}]
    assert asyncio.run(adopt_inline_attachments(db, items, "K1")) == 0
    assert db.customer_files.inserted == []


def test_adopt_deduplicates_identical_content_per_customer():
    """Dieselbe Datei in zwei Positionen -> ein customer_files-Dokument, zwei Fundstellen."""
    db = _FakeDb()
    items = [
        {"attachments": [{"id": "a1", "filename": "Logo.pdf", "file_data": "QUJDRA=="}]},
        {"attachments": [{"id": "a2", "filename": "Logo.pdf", "file_data": "QUJDRA=="}]},
    ]
    assert asyncio.run(adopt_inline_attachments(db, items, "K1")) == 2
    assert len(db.customer_files.inserted) == 1
    assert items[0]["attachments"][0]["file_id"] == items[1]["attachments"][0]["file_id"]
    assert items[0]["attachments"][0]["id"] != items[1]["attachments"][0]["id"]


def test_adopt_uses_per_item_customer_for_collective_orders():
    db = _FakeDb()
    items = [
        {"source_customer_id": "K2", "attachments": [{"id": "a1", "filename": "x.pdf", "file_data": "QQ=="}]},
        {"attachments": [{"id": "a2", "filename": "y.pdf", "file_data": "Qg=="}]},
    ]
    asyncio.run(adopt_inline_attachments(
        db, items, "K1", item_customer_id=lambda it: it.get("source_customer_id")
    ))
    assert [d["customer_id"] for d in db.customer_files.inserted] == ["K2", "K1"]


def test_adopt_skips_items_without_resolvable_customer():
    db = _FakeDb()
    items = [{"attachments": [{"id": "a1", "filename": "x.pdf", "file_data": "QQ=="}]}]
    assert asyncio.run(adopt_inline_attachments(db, items, None)) == 0
    assert items[0]["attachments"][0].get("file_data") == "QQ=="  # bleibt lesbar


def test_adopt_leaves_undecodable_payload_inline():
    """Kaputte Base64 darf das Speichern des Belegs nicht mit einem 500er abbrechen."""
    db = _FakeDb()
    items = [{"attachments": [{"id": "a1", "filename": "x.pdf", "file_data": "!!!nicht-base64!!!"}]}]
    assert asyncio.run(adopt_inline_attachments(db, items, "K1")) == 0
    assert items[0]["attachments"][0]["file_data"] == "!!!nicht-base64!!!"


def test_adopt_migrates_legacy_data_field():
    """Ganz alte Anhänge trugen die Bytes in `data` statt `file_data`."""
    db = _FakeDb()
    items = [{"attachments": [{"id": "a1", "filename": "x.pdf", "data": "QQ=="}]}]
    assert asyncio.run(adopt_inline_attachments(db, items, "K1")) == 1
    assert "data" not in items[0]["attachments"][0]
    assert items[0]["attachments"][0]["file_id"]


# ---------------------------------------------------------------------------
# Tote Referenzen heilen (Whitelist hat `file_id` verschluckt)
# ---------------------------------------------------------------------------

def _orphan(filename="Logo.pdf", size=1234):
    """Attachment ohne file_id UND ohne file_data — nicht ladbar, ohne Fundstelle."""
    return {"id": "a1", "filename": filename, "file_type": "application/pdf", "file_size": size}


def test_orphan_is_relinked_on_unique_match():
    db = _FakeDb([{"id": "f1", "customer_id": "K1", "filename": "Logo.pdf",
                   "file_size": 1234, "display_name": "Logo 2026"}])
    items = [{"attachments": [_orphan()]}]

    assert asyncio.run(adopt_inline_attachments(db, items, "K1")) == 1
    att = items[0]["attachments"][0]
    assert att["file_id"] == "f1"
    assert att["display_name"] == "Logo 2026"
    assert att["id"] == "a1"          # Fundstellen-ID bleibt


def test_orphan_is_left_alone_when_ambiguous():
    """Zwei Kandidaten: lieber sichtbar kaputt als falsch verknuepft."""
    db = _FakeDb([
        {"id": "f1", "customer_id": "K1", "filename": "Logo.pdf", "file_size": 1234},
        {"id": "f2", "customer_id": "K1", "filename": "Logo.pdf", "file_size": 1234},
    ])
    items = [{"attachments": [_orphan()]}]

    assert asyncio.run(adopt_inline_attachments(db, items, "K1")) == 0
    assert items[0]["attachments"][0].get("file_id") is None


def test_orphan_of_other_customer_is_not_relinked():
    db = _FakeDb([{"id": "f1", "customer_id": "K2", "filename": "Logo.pdf", "file_size": 1234}])
    items = [{"attachments": [_orphan()]}]

    assert asyncio.run(adopt_inline_attachments(db, items, "K1")) == 0
    assert items[0]["attachments"][0].get("file_id") is None


def test_orphan_with_different_size_is_not_relinked():
    db = _FakeDb([{"id": "f1", "customer_id": "K1", "filename": "Logo.pdf", "file_size": 9999}])
    items = [{"attachments": [_orphan(size=1234)]}]

    assert asyncio.run(adopt_inline_attachments(db, items, "K1")) == 0


def test_intact_reference_is_not_touched_by_relink():
    db = _FakeDb([{"id": "f1", "customer_id": "K1", "filename": "Logo.pdf", "file_size": 1234}])
    items = [{"attachments": [{"id": "a1", "file_id": "bereits-da", "filename": "Logo.pdf"}]}]

    assert asyncio.run(adopt_inline_attachments(db, items, "K1")) == 0
    assert items[0]["attachments"][0]["file_id"] == "bereits-da"


def test_adopt_handles_empty_items():
    db = _FakeDb()
    assert asyncio.run(adopt_inline_attachments(db, None, "K1")) == 0
    assert asyncio.run(adopt_inline_attachments(db, [], "K1")) == 0


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))
