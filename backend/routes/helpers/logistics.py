"""
Tiny logistics math helpers used by the shipment / freight modules.
"""
from typing import Dict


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
