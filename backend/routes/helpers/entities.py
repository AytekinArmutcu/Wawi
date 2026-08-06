"""
Data shaping helpers for customer / supplier persistence.

Ensures nested address / contact records receive stable UUIDs before they
hit MongoDB and strips ``_id`` on the way out.
"""
import uuid


def prepare_customer_for_mongo(customer_data: dict) -> dict:
    """Prepare customer data for MongoDB storage"""
    if customer_data.get('billing_address') and isinstance(customer_data['billing_address'], dict):
        if not customer_data['billing_address'].get('id'):
            customer_data['billing_address']['id'] = str(uuid.uuid4())

    if customer_data.get('delivery_addresses'):
        for addr in customer_data['delivery_addresses']:
            if isinstance(addr, dict) and not addr.get('id'):
                addr['id'] = str(uuid.uuid4())

    if customer_data.get('contacts'):
        for contact in customer_data['contacts']:
            if isinstance(contact, dict) and not contact.get('id'):
                contact['id'] = str(uuid.uuid4())

    return customer_data


def prepare_supplier_for_mongo(supplier_data: dict) -> dict:
    """Prepare supplier data for MongoDB storage"""
    if supplier_data.get('supplier_address') and isinstance(supplier_data['supplier_address'], dict):
        if not supplier_data['supplier_address'].get('id'):
            supplier_data['supplier_address']['id'] = str(uuid.uuid4())

    if supplier_data.get('contacts'):
        for contact in supplier_data['contacts']:
            if isinstance(contact, dict) and not contact.get('id'):
                contact['id'] = str(uuid.uuid4())

    return supplier_data


def parse_customer_from_mongo(customer_data: dict) -> dict:
    """Parse customer data from MongoDB"""
    if '_id' in customer_data:
        del customer_data['_id']
    return customer_data


def parse_supplier_from_mongo(supplier_data: dict) -> dict:
    """Parse supplier data from MongoDB"""
    if '_id' in supplier_data:
        del supplier_data['_id']
    return supplier_data
