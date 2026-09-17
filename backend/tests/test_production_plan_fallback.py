"""Regression test for production-plan fallback: ordered PO with no shipping_date and no delivery_week/year should show up in current-week production plan as remainder row."""
import os
from datetime import date
import requests
from dotenv import load_dotenv

load_dotenv('/app/frontend/.env')
load_dotenv('/app/backend/.env')

BASE_URL = os.environ['REACT_APP_BACKEND_URL'].rstrip('/')


def _login():
    r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"), "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")}, timeout=15)
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def _headers():
    return {"Authorization": f"Bearer {_login()}"}


def test_production_plan_shows_ordered_no_kw_order_in_current_week():
    """BEST-2026-00001 (status=ordered, no delivery_week/year, no shipping_date) must appear
    in current-week production plan as a remainder row via fallback."""
    today = date.today()
    iso_year, iso_week, _ = today.isocalendar()

    r = requests.get(
        f"{BASE_URL}/api/production-plan",
        params={"week": iso_week, "year": iso_year},
        headers=_headers(),
        timeout=30,
    )
    assert r.status_code == 200, r.text
    entries = r.json()
    matches = [e for e in entries if e.get("order_number") == "BEST-2026-00001"]
    assert matches, f"BEST-2026-00001 not found in production plan for KW {iso_week}/{iso_year}. Entries: {[e.get('order_number') for e in entries]}"

    e = matches[0]
    assert e.get("delivery_week") == iso_week, f"Expected delivery_week={iso_week}, got {e.get('delivery_week')}"
    assert e.get("delivery_year") == iso_year, f"Expected delivery_year={iso_year}, got {e.get('delivery_year')}"
    assert e.get("is_remainder") is True, f"Expected is_remainder=True, got {e.get('is_remainder')}"
    assert e.get("quantity") == 10000, f"Expected quantity=10000, got {e.get('quantity')}"
    assert (e.get("total_delivered") or 0) == 0, f"Expected total_delivered=0, got {e.get('total_delivered')}"


def test_production_plan_ordered_no_kw_not_in_other_week():
    """The same PO must NOT appear in an unrelated past week (fallback only for current week)."""
    today = date.today()
    iso_year, iso_week, _ = today.isocalendar()
    # Pick a week clearly different (previous week)
    other_week = iso_week - 2 if iso_week > 2 else iso_week + 2
    r = requests.get(
        f"{BASE_URL}/api/production-plan",
        params={"week": other_week, "year": iso_year},
        headers=_headers(),
        timeout=30,
    )
    assert r.status_code == 200
    entries = r.json()
    matches = [e for e in entries if e.get("order_number") == "BEST-2026-00001"]
    assert not matches, f"BEST-2026-00001 should NOT appear in KW {other_week}/{iso_year}, but got {len(matches)} entries"


def test_production_plan_without_week_filter_lists_order():
    """Without week/year filter (global search), the PO should also be listed."""
    r = requests.get(f"{BASE_URL}/api/production-plan", headers=_headers(), timeout=30)
    assert r.status_code == 200
    entries = r.json()
    matches = [e for e in entries if e.get("order_number") == "BEST-2026-00001"]
    assert matches, "BEST-2026-00001 not in global production plan"
