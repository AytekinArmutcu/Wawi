"""
Business-rule helpers: payment terms, skonto and commission math.
"""
from datetime import datetime, timedelta

from models import PaymentTerms, CommissionType


def calculate_due_date(payment_terms: PaymentTerms, invoice_date: datetime) -> datetime:
    if payment_terms == PaymentTerms.IMMEDIATE:
        return invoice_date
    if payment_terms == PaymentTerms.NET_7:
        return invoice_date + timedelta(days=7)
    if payment_terms == PaymentTerms.NET_14:
        return invoice_date + timedelta(days=14)
    if payment_terms == PaymentTerms.NET_30:
        return invoice_date + timedelta(days=30)
    if payment_terms == PaymentTerms.NET_60:
        return invoice_date + timedelta(days=60)
    return invoice_date + timedelta(days=30)


def get_skonto_config(payment_terms: PaymentTerms) -> dict:
    """Skonto-Konfiguration basierend auf Zahlungsbedingungen.
    Standard: 14 Tage 2% Skonto bei net_30 und net_60.
    """
    skonto_map = {
        PaymentTerms.NET_30: {"skonto_days": 14, "skonto_percentage": 2.0},
        PaymentTerms.NET_60: {"skonto_days": 14, "skonto_percentage": 2.0},
    }
    return skonto_map.get(payment_terms, {"skonto_days": None, "skonto_percentage": None})


def calculate_commission(invoice_amount: float, commission_rate: float, commission_type: CommissionType) -> float:
    if commission_type == CommissionType.PERCENTAGE:
        return invoice_amount * (commission_rate / 100)
    if commission_type == CommissionType.FIXED_AMOUNT:
        return commission_rate
    return 0.0
