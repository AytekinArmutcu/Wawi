"""
Tiny logistics math helpers used by the shipment / freight modules.
"""
import os
from typing import Dict


# Die Make.com-Webhook-URLs sind **Zugangsdaten**: wer sie kennt, kann die
# Szenarien auslösen und das Kontingent aufbrauchen. Bis 2026-09-09 stand die
# Transport-URL als Vorgabe hier im Code (und die der Preiskalkulation sogar im
# Frontend-Bundle, also in jedem Browser). Beide kommen jetzt ausschließlich
# aus der Umgebung — ohne sie meldet der Endpunkt sauber 503, statt still auf
# einen im Repo stehenden Wert zurückzufallen (AUDIT.md #2).


def _pflicht_webhook(variable: str, zweck: str) -> str:
    url = (os.environ.get(variable) or "").strip()
    if not url:
        from fastapi import HTTPException
        raise HTTPException(
            status_code=503,
            detail=f"{zweck} ist nicht konfiguriert ({variable} fehlt).",
        )
    return url


def get_transport_webhook_url() -> str:
    """URL des Make.com-Webhooks für die Transportkalkulation."""
    return _pflicht_webhook("MAKE_TRANSPORT_WEBHOOK_URL", "Der Transportrechner")


def get_price_calc_webhook_url() -> str:
    """URL des Make.com-Webhooks für die Preiskalkulation.

    Bis 2026-09-09 stand diese URL in `frontend/src/.../calcUtils.js` und ging
    damit an jeden Browser. Der Aufruf läuft jetzt über das Backend.
    """
    return _pflicht_webhook("MAKE_PRICECALC_WEBHOOK_URL", "Die Preiskalkulation")


def maskiere_webhook(url: str) -> str:
    """URL für Logzeilen unkenntlich machen - sie ist selbst das Geheimnis."""
    if not url:
        return "(nicht gesetzt)"
    ohne_schema = url.split("://", 1)[-1]
    host = ohne_schema.split("/", 1)[0]
    return f"{host}/…"


def calculate_transport_cost(weight: float, distance_km: float, provider: dict) -> float:
    """Calculate transport cost based on weight and distance"""
    base_cost = provider.get('base_cost', 0.0)
    cost_per_kg = provider.get('cost_per_kg', 0.0)
    cost_per_km = provider.get('cost_per_km', 0.0)
    return base_cost + (weight * cost_per_kg) + (distance_km * cost_per_km)


def estimate_distance_from_postal_codes(from_postal: str, to_postal: str) -> float:
    """Estimate distance between two German postal codes"""
    try:
        from_region = int(from_postal[:2])
        to_region = int(to_postal[:2])
        region_diff = abs(from_region - to_region)
        return max(region_diff * 50, 10.0)
    except (ValueError, IndexError):
        return 100.0


def calculate_volume(dimensions: Dict[str, float]) -> float:
    """Calculate volume in cubic meters from dimensions in cm"""
    length = dimensions.get('length', 0) / 100
    width = dimensions.get('width', 0) / 100
    height = dimensions.get('height', 0) / 100
    return length * width * height
