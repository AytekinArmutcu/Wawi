"""
One-off migration: remove legacy hardcoded product-property fields.

Context:
    All 11 legacy product-option lists have been removed from ProductSettings
    (material_finishes, print_motifs, die_cut_types, adhesive_strip_types,
    bundling_types, zip_closure_types, box_types, filling_types, roll_types,
    inlay_types, packaging_types). All related properties are now modelled
    dynamically via Product-Templates (template_values).

This migration:
    1) Unsets the 11 obsolete list fields on the global `product_settings` doc.
    2) Unsets the corresponding per-position/variant flat fields on every
       document collection that historically referenced them.

Running:
    python -m backend.scripts.migrate_remove_legacy_product_fields
"""
import asyncio
import os
import sys
from pathlib import Path

from motor.motor_asyncio import AsyncIOMotorClient
from dotenv import load_dotenv

# Allow running as a standalone script
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

MONGO_URL = os.environ["MONGO_URL"]
DB_NAME = os.environ["DB_NAME"]

# Legacy ProductSettings list-fields to remove from the global settings doc
LEGACY_SETTINGS_KEYS = [
    "material_finishes", "print_motifs",
    "die_cut_types", "adhesive_strip_types", "bundling_types", "zip_closure_types",
    "box_types", "filling_types", "roll_types", "inlay_types", "packaging_types",
]

# Legacy per-item flat fields that were driven by the settings lists above.
# These exist across article variants, purchase inquiries, sales quotes,
# orders, invoices, etc.
LEGACY_ITEM_FIELDS = [
    "material_finish",
    "print_motif", "print_motif_custom",
    "die_cut_type", "adhesive_strip_type", "bundling_type", "zip_closure_type",
    "box_type", "box_quantity", "filling_type", "roll_type", "inlay_type",
    "packaging_type",
    # Article-level toggles controlling visibility of the above fields
    "has_die_cut", "has_adhesive_strip", "has_bundling", "has_zip_closure",
    "has_box", "has_filling", "has_roll", "has_inlay", "has_packaging",
]


def _collection_item_paths():
    """Return {collection_name: [array_field_path_on_doc, ...]}.

    Paths use dot notation; arrays are addressed with the bare name so that
    ``$unset`` on ``"items.$[].foo"`` hits every element.
    """
    return {
        # Articles: top-level toggle fields + nested `variants[]` flat props
        "articles": ["", "variants"],
        # Purchase inquiries / sales inquiries & quotes / orders / invoices /
        # confirmations / credit notes – all carry line items arrays
        "purchase_inquiries": ["items"],
        "sales_inquiries": ["items", "positions", "salesItems"],
        "sales_quotes": ["items", "positions"],
        "purchase_orders": ["items"],
        "order_confirmations": ["items"],
        "invoices": ["items"],
        "credit_notes": ["items"],
        "packing_lists": ["items"],
        "running_sheets": ["items"],
    }


async def unset_settings_fields(db):
    unset_doc = {k: "" for k in LEGACY_SETTINGS_KEYS}
    res = await db.product_settings.update_many({}, {"$unset": unset_doc})
    print(f"  product_settings: matched={res.matched_count}, modified={res.modified_count}")


async def unset_collection_fields(db):
    for coll, array_paths in _collection_item_paths().items():
        total_matched = 0
        total_modified = 0

        for arr in array_paths:
            unset_doc = {}
            for f in LEGACY_ITEM_FIELDS:
                key = f if arr == "" else f"{arr}.$[].{f}"
                unset_doc[key] = ""

            try:
                # Only target docs where the array actually exists (avoids
                # "path must exist" errors on polymorphic collections).
                filter_query = {} if arr == "" else {arr: {"$exists": True, "$type": "array"}}
                res = await db[coll].update_many(filter_query, {"$unset": unset_doc})
                total_matched += res.matched_count
                total_modified += res.modified_count
            except Exception as e:
                print(f"  {coll}.{arr or '<root>'}: ERROR {e}")

        print(f"  {coll}: matched={total_matched}, modified={total_modified}")


async def main():
    client = AsyncIOMotorClient(MONGO_URL)
    db = client[DB_NAME]
    print(f"Connected to {DB_NAME} @ {MONGO_URL}")
    print("\n[1/2] Removing legacy fields from product_settings …")
    await unset_settings_fields(db)
    print("\n[2/2] Removing legacy item-level fields from documents …")
    await unset_collection_fields(db)
    print("\n✅ Migration complete.")
    client.close()


if __name__ == "__main__":
    asyncio.run(main())
