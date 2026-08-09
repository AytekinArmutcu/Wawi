"""
Tiny logistics math helpers used by the shipment / freight modules.
"""
import os
from typing import Dict


# Make.com-Webhook der Transportkalkulation. Bis dahin stand die URL hartcodiert
# an zwei Stellen (routes/logistics.py, routes/purchase.py); der Default bleibt
# der bisherige Wert, damit ohne gesetzte Umgebungsvariable nichts kippt.
DEFAULT_TRANSPORT_WEBHOOK_URL = "https://hook.eu2.make.com/kqfc3qe21lzblh545h8rvr5wq2s9ev4b"


def get_transport_webhook_url() -> str:
    """URL des Make.com-Webhooks für die Transportkalkulation.

    Überschreibbar über ``MAKE_TRANSPORT_WEBHOOK_URL``.
    """
    return os.environ.get("MAKE_TRANSPORT_WEBHOOK_URL") or DEFAULT_TRANSPORT_WEBHOOK_URL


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
