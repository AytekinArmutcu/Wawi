"""
Test Backend-Hardening: /purchase-orders/combine
- Erfolg: 2 Orders, gleicher Lieferant
- 400: Orders mit unterschiedlichen Lieferanten
- 400: Order ohne supplier_id
- 400: < 2 Orders
"""
import os
import sys
import uuid
import asyncio
import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

API = os.environ.get("REACT_APP_BACKEND_URL")
if not API:
    with open("/app/frontend/.env") as f:
        for line in f:
            if line.startswith("REACT_APP_BACKEND_URL="):
                API = line.split("=", 1)[1].strip()
                break
API = (API or "").rstrip("/")
BASE = f"{API}/api"


def hdr(tok):
    return {"Authorization": f"Bearer {tok}", "Content-Type": "application/json"}


async def insert_order(supplier_id=None, supplier_name=None):
    """Insert purchase_order directly into Mongo (since there is no POST API)."""
    from server import db
    oid = str(uuid.uuid4())
    doc = {
        "id": oid,
        "order_number": f"TST-{uuid.uuid4().hex[:8]}",
        "customer_id": "test-cust",
        "customer_name": "Test Kunde",
        "items": [{"position_number": 1, "article_name": "X", "quantity": 100, "total_price": 1.0}],
        "total_amount": 1.0,
        "status": "draft",
    }
    if supplier_id:
        doc["supplier_id"] = supplier_id
    if supplier_name:
        doc["supplier_name"] = supplier_name
    await db.purchase_orders.insert_one(doc)
    return oid


async def cleanup(ids):
    from server import db
    await db.purchase_orders.delete_many({"id": {"$in": ids}})


def main():
    tok = requests.post(
        f"{BASE}/auth/login",
        json={"email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"), "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")},
    ).json()["access_token"]

    supplier_a = "sup-a-" + uuid.uuid4().hex[:6]
    supplier_b = "sup-b-" + uuid.uuid4().hex[:6]

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    created = []
    try:
        # 2 orders same supplier -> success
        o1 = loop.run_until_complete(insert_order(supplier_a, "Lieferant A"))
        o2 = loop.run_until_complete(insert_order(supplier_a, "Lieferant A"))
        created.extend([o1, o2])
        r = requests.post(
            f"{BASE}/purchase-orders/combine",
            json={"order_ids": [o1, o2]},
            headers=hdr(tok),
        )
        assert r.ok, r.text
        combined_id = r.json()["id"]
        created.append(combined_id)
        print(f"✓ 2 Orders gleicher Lieferant → 200, combined={r.json().get('order_number')}")

        # different suppliers -> 400
        o3 = loop.run_until_complete(insert_order(supplier_a, "Lieferant A"))
        o4 = loop.run_until_complete(insert_order(supplier_b, "Lieferant B"))
        created.extend([o3, o4])
        r = requests.post(
            f"{BASE}/purchase-orders/combine",
            json={"order_ids": [o3, o4]},
            headers=hdr(tok),
        )
        assert r.status_code == 400, r.text
        assert "denselben Lieferanten" in r.json()["detail"], r.json()
        print(f"✓ Unterschiedliche Lieferanten → 400")

        # one without supplier -> 400 (new hardening)
        o5 = loop.run_until_complete(insert_order(supplier_a, "Lieferant A"))
        o6 = loop.run_until_complete(insert_order())  # no supplier
        created.extend([o5, o6])
        r = requests.post(
            f"{BASE}/purchase-orders/combine",
            json={"order_ids": [o5, o6]},
            headers=hdr(tok),
        )
        assert r.status_code == 400, r.text
        assert "keinen Lieferanten" in r.json()["detail"], r.json()
        print(f"✓ Order ohne Lieferant → 400 ({r.json()['detail']})")

        # only 1 order -> 400
        r = requests.post(
            f"{BASE}/purchase-orders/combine",
            json={"order_ids": [o5]},
            headers=hdr(tok),
        )
        assert r.status_code == 400, r.text
        print(f"✓ <2 Orders → 400")

        print("\n✅ Combine-Hardening funktioniert")
    finally:
        loop.run_until_complete(cleanup(created))
        loop.close()


if __name__ == "__main__":
    main()
