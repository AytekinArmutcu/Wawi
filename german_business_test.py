#!/usr/bin/env python3
"""
Comprehensive German Business Requirements Testing for Customer and Supplier CRUD
Tests the specific German business structure and requirements as requested
"""

import requests
import sys
import json
from datetime import datetime
from typing import Dict, Any, Optional

class GermanBusinessTester:
    def __init__(self, base_url="https://logistik-lagerware.preview.emergentagent.com"):
        self.base_url = base_url
        self.api_url = f"{base_url}/api"
        self.admin_token = None
        self.tests_run = 0
        self.tests_passed = 0
        self.created_resources = {
            'customers': [],
            'suppliers': []
        }

    def log_test(self, name: str, success: bool, details: str = ""):
        """Log test results"""
        self.tests_run += 1
        if success:
            self.tests_passed += 1
            print(f"✅ {name} - PASSED {details}")
        else:
            print(f"❌ {name} - FAILED {details}")
        return success

    def make_request(self, method: str, endpoint: str, token: str = None, data: Dict = None) -> tuple[bool, Dict, int]:
        """Make HTTP request with proper error handling"""
        url = f"{self.api_url}/{endpoint}"
        headers = {'Content-Type': 'application/json'}
        
        if token:
            headers['Authorization'] = f'Bearer {token}'

        try:
            if method == 'GET':
                response = requests.get(url, headers=headers, timeout=30)
            elif method == 'POST':
                response = requests.post(url, json=data, headers=headers, timeout=30)
            elif method == 'PUT':
                response = requests.put(url, json=data, headers=headers, timeout=30)
            elif method == 'DELETE':
                response = requests.delete(url, headers=headers, timeout=30)
            else:
                return False, {}, 0

            try:
                response_data = response.json() if response.content else {}
            except json.JSONDecodeError:
                response_data = {"raw_response": response.text}

            return True, response_data, response.status_code

        except requests.exceptions.RequestException as e:
            return False, {"error": str(e)}, 0

    def setup_authentication(self):
        """Setup admin authentication"""
        print("🔐 SETTING UP AUTHENTICATION")
        
        # Register admin user
        admin_email = f"german_test_admin_{datetime.now().strftime('%H%M%S')}@test.de"
        admin_data = {
            "email": admin_email,
            "password": "GermanTest123!",
            "role": "admin"
        }
        
        success, response, status = self.make_request('POST', 'auth/register', data=admin_data)
        if success and status == 200:
            self.log_test("Admin Registration", True, f"- Email: {admin_email}")
        else:
            self.log_test("Admin Registration", False, f"- Status: {status}")
            return False

        # Login admin user
        login_data = {"email": admin_email, "password": "GermanTest123!"}
        success, response, status = self.make_request('POST', 'auth/login', data=login_data)
        if success and status == 200 and 'access_token' in response:
            self.admin_token = response['access_token']
            self.log_test("Admin Login", True, "- Token received")
            return True
        else:
            self.log_test("Admin Login", False, f"- Status: {status}")
            return False

    def test_comprehensive_customer_crud(self):
        """Test comprehensive Customer CRUD with German business requirements"""
        print("\n🏢 TESTING COMPREHENSIVE CUSTOMER CRUD (GERMAN BUSINESS REQUIREMENTS)")
        
        # Test CREATE Customer with complete German business structure
        comprehensive_customer_data = {
            "customer_number": "CUST-DE-2025-001",
            
            # Unternehmen (company) and personal data
            "company": "Mustermann Handel GmbH",
            "first_name": "Hans",
            "last_name": "Müller",
            
            # Kundenadresse (billing address)
            "billing_address": {
                "address_type": "billing",
                "name": "Hans Müller",
                "company": "Mustermann Handel GmbH",
                "street": "Hauptstraße 123",
                "city": "Berlin",
                "postal_code": "10115",
                "country": "Deutschland",
                "additional_info": "2. Etage, Büro 201",
                "is_default": True
            },
            
            # Multiple Lieferadressen (delivery addresses)
            "delivery_addresses": [
                {
                    "address_type": "delivery",
                    "name": "Lager Berlin",
                    "company": "Mustermann Handel GmbH",
                    "street": "Lagerstraße 456",
                    "city": "Berlin",
                    "postal_code": "10117",
                    "country": "Deutschland",
                    "additional_info": "Hintereingang, Rampe 3",
                    "is_default": True
                },
                {
                    "address_type": "delivery",
                    "name": "Filiale Hamburg",
                    "company": "Mustermann Handel GmbH",
                    "street": "Hafenstraße 789",
                    "city": "Hamburg",
                    "postal_code": "20095",
                    "country": "Deutschland",
                    "additional_info": "Anlieferung nur werktags 8-16 Uhr",
                    "is_default": False
                },
                {
                    "address_type": "delivery",
                    "name": "Außenlager München",
                    "company": "Mustermann Handel GmbH",
                    "street": "Industriestraße 321",
                    "city": "München",
                    "postal_code": "80331",
                    "country": "Deutschland",
                    "additional_info": "Tor 5, Anmeldung erforderlich",
                    "is_default": False
                }
            ],
            
            # Separate emails (Auftragsbestätigung, Rechnungen)
            "email_order_confirmation": "auftraege@mustermann-handel.de",
            "email_invoices": "rechnungen@mustermann-handel.de",
            
            # Multiple Ansprechpartner with functions
            "contacts": [
                {
                    "first_name": "Hans",
                    "last_name": "Müller",
                    "function": "managing_director",
                    "email": "h.mueller@mustermann-handel.de",
                    "phone": "+49 30 12345678",
                    "mobile": "+49 170 1234567",
                    "notes": "Geschäftsführer, Hauptansprechpartner für strategische Entscheidungen",
                    "is_primary": True
                },
                {
                    "first_name": "Anna",
                    "last_name": "Schmidt",
                    "function": "buyer",
                    "email": "a.schmidt@mustermann-handel.de",
                    "phone": "+49 30 12345679",
                    "mobile": "+49 170 2345678",
                    "notes": "Einkäuferin für IT-Hardware und Software",
                    "is_primary": False
                },
                {
                    "first_name": "Thomas",
                    "last_name": "Weber",
                    "function": "department_head",
                    "email": "t.weber@mustermann-handel.de",
                    "phone": "+49 30 12345680",
                    "notes": "Leiter Logistik und Wareneingang",
                    "is_primary": False
                },
                {
                    "first_name": "Maria",
                    "last_name": "Fischer",
                    "function": "accounting",
                    "email": "m.fischer@mustermann-handel.de",
                    "phone": "+49 30 12345681",
                    "notes": "Buchhaltung, Rechnungsprüfung",
                    "is_primary": False
                }
            ],
            
            # Extended info: Zahlungsbedingungen, Zahlungsart, UmsatzSt.-ID
            "payment_terms": "net_30",
            "payment_method": "bank_transfer",
            "vat_id": "DE123456789",
            
            # Language support (Deutsch/Englisch/Türkisch)
            "language": "de",
            
            # Delivery preferences: Anlieferzeiten, Hebebühne, Palettenhöhe, etc.
            "delivery_times": "Montag-Freitag 8:00-16:00 Uhr",
            "has_loading_dock": True,
            "max_pallet_height": 180.0,
            "pallet_type": "euro_pallet",
            "neutral_labels": True,
            
            # MwSt. Frei flag
            "is_vat_free": False,
            
            # Additional German business fields
            "sales_representative": "Max Mustermann (Außendienst Nord)",
            "notes": "Wichtiger Großkunde - besondere Betreuung erforderlich. Zahlt immer pünktlich. Bevorzugt Lieferung auf Europaletten.",
            "is_active": True
        }
        
        # CREATE Customer
        success, response, status = self.make_request('POST', 'customers', token=self.admin_token, data=comprehensive_customer_data)
        if success and status == 200 and 'id' in response:
            customer_id = response['id']
            self.created_resources['customers'].append(customer_id)
            self.log_test("CREATE Customer with German Business Structure", True, f"- ID: {customer_id}")
            
            # Test automatic customer number generation
            customer_number = response.get('customer_number')
            has_custom_number = customer_number == "CUST-DE-2025-001"
            self.log_test("Custom Customer Number Preservation", has_custom_number, f"- Number: {customer_number}")
            
            # Test nested objects parsing
            billing_address = response.get('billing_address')
            has_billing = billing_address and billing_address.get('city') == 'Berlin'
            self.log_test("Billing Address (Kundenadresse) Parsing", has_billing, f"- City: {billing_address.get('city') if billing_address else 'None'}")
            
            delivery_addresses = response.get('delivery_addresses', [])
            has_multiple_delivery = len(delivery_addresses) == 3
            self.log_test("Multiple Delivery Addresses (Lieferadressen)", has_multiple_delivery, f"- Count: {len(delivery_addresses)}")
            
            # Test delivery address details
            if delivery_addresses:
                berlin_address = next((addr for addr in delivery_addresses if addr.get('city') == 'Berlin'), None)
                hamburg_address = next((addr for addr in delivery_addresses if addr.get('city') == 'Hamburg'), None)
                munich_address = next((addr for addr in delivery_addresses if addr.get('city') == 'München'), None)
                
                self.log_test("Berlin Delivery Address", berlin_address is not None, f"- Found: {berlin_address is not None}")
                self.log_test("Hamburg Delivery Address", hamburg_address is not None, f"- Found: {hamburg_address is not None}")
                self.log_test("Munich Delivery Address", munich_address is not None, f"- Found: {munich_address is not None}")
            
            # Test separate emails
            order_email = response.get('email_order_confirmation')
            invoice_email = response.get('email_invoices')
            has_separate_emails = order_email == "auftraege@mustermann-handel.de" and invoice_email == "rechnungen@mustermann-handel.de"
            self.log_test("Separate Emails (Auftragsbestätigung/Rechnungen)", has_separate_emails, 
                         f"- Order: {order_email}, Invoice: {invoice_email}")
            
            # Test multiple contacts with functions
            contacts = response.get('contacts', [])
            has_multiple_contacts = len(contacts) == 4
            self.log_test("Multiple Ansprechpartner", has_multiple_contacts, f"- Count: {len(contacts)}")
            
            if contacts:
                # Test contact functions
                functions = [contact.get('function') for contact in contacts]
                has_managing_director = 'managing_director' in functions
                has_buyer = 'buyer' in functions
                has_department_head = 'department_head' in functions
                has_accounting = 'accounting' in functions
                
                self.log_test("Contact Functions - Geschäftsführer", has_managing_director, f"- Present: {has_managing_director}")
                self.log_test("Contact Functions - Einkäufer", has_buyer, f"- Present: {has_buyer}")
                self.log_test("Contact Functions - Abteilungsleiter", has_department_head, f"- Present: {has_department_head}")
                self.log_test("Contact Functions - Buchhaltung", has_accounting, f"- Present: {has_accounting}")
                
                # Test primary contact
                primary_contact = next((contact for contact in contacts if contact.get('is_primary')), None)
                is_primary_correct = primary_contact and primary_contact.get('function') == 'managing_director'
                self.log_test("Primary Contact (Geschäftsführer)", is_primary_correct, 
                             f"- Function: {primary_contact.get('function') if primary_contact else 'None'}")
            
            # Test German field validations
            payment_terms = response.get('payment_terms')
            payment_method = response.get('payment_method')
            language = response.get('language')
            vat_id = response.get('vat_id')
            
            self.log_test("German Payment Terms", payment_terms == 'net_30', f"- Terms: {payment_terms}")
            self.log_test("German Payment Method", payment_method == 'bank_transfer', f"- Method: {payment_method}")
            self.log_test("German Language Setting", language == 'de', f"- Language: {language}")
            self.log_test("German VAT ID (UmsatzSt.-ID)", vat_id == 'DE123456789', f"- VAT ID: {vat_id}")
            
            # Test delivery preferences
            delivery_times = response.get('delivery_times')
            has_loading_dock = response.get('has_loading_dock')
            max_pallet_height = response.get('max_pallet_height')
            pallet_type = response.get('pallet_type')
            neutral_labels = response.get('neutral_labels')
            
            self.log_test("Delivery Times (Anlieferzeiten)", delivery_times is not None, f"- Times: {delivery_times}")
            self.log_test("Loading Dock (Hebebühne)", has_loading_dock == True, f"- Has dock: {has_loading_dock}")
            self.log_test("Max Pallet Height (Palettenhöhe)", max_pallet_height == 180.0, f"- Height: {max_pallet_height}cm")
            self.log_test("Pallet Type (Euro Paletten)", pallet_type == 'euro_pallet', f"- Type: {pallet_type}")
            self.log_test("Neutral Labels", neutral_labels == True, f"- Neutral: {neutral_labels}")
            
            # Test VAT handling
            is_vat_free = response.get('is_vat_free')
            self.log_test("VAT Free Flag (MwSt. Frei)", is_vat_free == False, f"- VAT Free: {is_vat_free}")
            
        else:
            self.log_test("CREATE Customer with German Business Structure", False, f"- Status: {status}, Response: {response}")
            return False

        # Test automatic customer number generation (without providing number)
        auto_customer_data = {
            "company": "Auto-Nummer GmbH",
            "first_name": "Auto",
            "last_name": "Generated",
            "email_order_confirmation": "auto@test.de",
            "is_active": True
        }
        
        success, response, status = self.make_request('POST', 'customers', token=self.admin_token, data=auto_customer_data)
        if success and status == 200:
            auto_customer_id = response['id']
            self.created_resources['customers'].append(auto_customer_id)
            
            auto_number = response.get('customer_number')
            has_auto_number = auto_number and auto_number != "CUST-DE-2025-001"
            self.log_test("Automatic Customer Number Generation", has_auto_number, f"- Number: {auto_number}")
            
            # Test number format (should be numeric)
            is_numeric_format = auto_number and (auto_number.isdigit() or len(auto_number) >= 6)
            self.log_test("Customer Number Format", is_numeric_format, f"- Format: {auto_number}")
        else:
            self.log_test("Automatic Customer Number Generation", False, f"- Status: {status}")

        # Test READ Customer operations
        success, response, status = self.make_request('GET', 'customers', token=self.admin_token)
        if success and status == 200 and isinstance(response, list):
            customer_count = len(response)
            self.log_test("READ All Customers", True, f"- Count: {customer_count}")
            
            # Find our comprehensive customer in the list
            our_customer = next((c for c in response if c.get('id') == customer_id), None)
            if our_customer:
                # Test nested object parsing in list view
                has_nested_billing = 'billing_address' in our_customer
                has_nested_delivery = 'delivery_addresses' in our_customer and len(our_customer.get('delivery_addresses', [])) > 0
                has_nested_contacts = 'contacts' in our_customer and len(our_customer.get('contacts', [])) > 0
                
                self.log_test("List View - Nested Billing Address", has_nested_billing, f"- Present: {has_nested_billing}")
                self.log_test("List View - Nested Delivery Addresses", has_nested_delivery, f"- Present: {has_nested_delivery}")
                self.log_test("List View - Nested Contacts", has_nested_contacts, f"- Present: {has_nested_contacts}")
        else:
            self.log_test("READ All Customers", False, f"- Status: {status}")

        # Test READ individual customer by ID
        success, response, status = self.make_request('GET', f'customers/{customer_id}', token=self.admin_token)
        if success and status == 200 and response.get('id') == customer_id:
            self.log_test("READ Individual Customer", True, f"- Company: {response.get('company')}")
            
            # Verify all nested objects are properly parsed
            billing_address = response.get('billing_address')
            delivery_addresses = response.get('delivery_addresses', [])
            contacts = response.get('contacts', [])
            
            self.log_test("Individual View - Complete Billing Address", 
                         billing_address and 'street' in billing_address and 'city' in billing_address,
                         f"- Address: {billing_address.get('street') if billing_address else 'None'}")
            self.log_test("Individual View - Complete Delivery Addresses", 
                         len(delivery_addresses) == 3 and all('street' in addr for addr in delivery_addresses),
                         f"- Addresses: {len(delivery_addresses)}")
            self.log_test("Individual View - Complete Contacts", 
                         len(contacts) == 4 and all('function' in contact for contact in contacts),
                         f"- Contacts: {len(contacts)}")
        else:
            self.log_test("READ Individual Customer", False, f"- Status: {status}")

        # Test UPDATE Customer operations
        update_data = {
            "company": "Updated Mustermann Handel GmbH",
            "first_name": "Hans Updated",
            "last_name": "Müller",
            "billing_address": {
                "address_type": "billing",
                "name": "Hans Updated Müller",
                "company": "Updated Mustermann Handel GmbH",
                "street": "Neue Hauptstraße 999",
                "city": "Frankfurt",
                "postal_code": "60311",
                "country": "Deutschland",
                "additional_info": "3. Etage, neues Büro",
                "is_default": True
            },
            "delivery_addresses": [
                {
                    "address_type": "delivery",
                    "name": "Neues Lager Frankfurt",
                    "company": "Updated Mustermann Handel GmbH",
                    "street": "Neue Lagerstraße 111",
                    "city": "Frankfurt",
                    "postal_code": "60313",
                    "country": "Deutschland",
                    "additional_info": "Tor 1, neue Rampe",
                    "is_default": True
                }
            ],
            "contacts": [
                {
                    "first_name": "Hans Updated",
                    "last_name": "Müller",
                    "function": "managing_director",
                    "email": "h.mueller.updated@mustermann-handel.de",
                    "phone": "+49 69 12345678",
                    "mobile": "+49 170 9999999",
                    "notes": "Updated Geschäftsführer",
                    "is_primary": True
                }
            ],
            "payment_terms": "net_14",
            "payment_method": "direct_debit",
            "language": "en",
            "notes": "Updated: Noch wichtigerer Kunde nach Expansion nach Frankfurt",
            "is_active": True
        }
        
        success, response, status = self.make_request('PUT', f'customers/{customer_id}', token=self.admin_token, data=update_data)
        if success and status == 200:
            self.log_test("UPDATE Customer", True, f"- Company: {response.get('company')}")
            
            # Test nested object updates
            updated_billing = response.get('billing_address', {})
            updated_city = updated_billing.get('city') if isinstance(updated_billing, dict) else None
            city_updated = updated_city == "Frankfurt"
            
            updated_delivery = response.get('delivery_addresses', [])
            delivery_updated = len(updated_delivery) == 1 and updated_delivery[0].get('city') == "Frankfurt"
            
            updated_contacts = response.get('contacts', [])
            contact_updated = len(updated_contacts) == 1 and updated_contacts[0].get('first_name') == "Hans Updated"
            
            payment_terms_updated = response.get('payment_terms') == 'net_14'
            payment_method_updated = response.get('payment_method') == 'direct_debit'
            language_updated = response.get('language') == 'en'
            
            self.log_test("UPDATE - Nested Billing Address", city_updated, f"- City: {updated_city}")
            self.log_test("UPDATE - Nested Delivery Addresses", delivery_updated, f"- Updated: {delivery_updated}")
            self.log_test("UPDATE - Nested Contacts", contact_updated, f"- Updated: {contact_updated}")
            self.log_test("UPDATE - Payment Terms", payment_terms_updated, f"- Terms: {response.get('payment_terms')}")
            self.log_test("UPDATE - Payment Method", payment_method_updated, f"- Method: {response.get('payment_method')}")
            self.log_test("UPDATE - Language", language_updated, f"- Language: {response.get('language')}")
        else:
            self.log_test("UPDATE Customer", False, f"- Status: {status}")

        # Test DELETE Customer (admin only)
        success, response, status = self.make_request('DELETE', f'customers/{customer_id}', token=self.admin_token)
        if success and status == 200:
            self.log_test("DELETE Customer (Admin)", True, "- Deleted successfully")
            self.created_resources['customers'].remove(customer_id)
        else:
            self.log_test("DELETE Customer (Admin)", False, f"- Status: {status}")

        return True

    def test_comprehensive_supplier_crud(self):
        """Test comprehensive Supplier CRUD with German business requirements"""
        print("\n🏭 TESTING COMPREHENSIVE SUPPLIER CRUD (GERMAN BUSINESS REQUIREMENTS)")
        
        # Test CREATE Supplier with complete German business structure
        comprehensive_supplier_data = {
            "supplier_number": "L-DE-2025-001",  # L-prefix for Lieferant
            
            # Grunddaten
            "name": "Deutscher Großlieferant GmbH",
            
            # Lieferantenadresse
            "supplier_address": {
                "address_type": "supplier",
                "name": "Deutscher Großlieferant GmbH",
                "company": "Deutscher Großlieferant GmbH",
                "street": "Industriestraße 456",
                "city": "Stuttgart",
                "postal_code": "70173",
                "country": "Deutschland",
                "additional_info": "Gebäude A, Eingang Süd",
                "is_default": True
            },
            
            # Multiple emails (Anfragen, Bestellung, Druckdatenbearbeitung)
            "email_inquiries": "anfragen@deutscher-grosslieferant.de",
            "email_orders": "bestellungen@deutscher-grosslieferant.de",
            "email_print_data": "druckdaten@deutscher-grosslieferant.de",
            
            # Multiple Ansprechpartner with functions
            "contacts": [
                {
                    "first_name": "Klaus",
                    "last_name": "Schneider",
                    "function": "managing_director",
                    "email": "k.schneider@deutscher-grosslieferant.de",
                    "phone": "+49 711 12345678",
                    "mobile": "+49 170 1111111",
                    "notes": "Geschäftsführer, Hauptansprechpartner für Vertragsverhandlungen",
                    "is_primary": True
                },
                {
                    "first_name": "Petra",
                    "last_name": "Wagner",
                    "function": "sales_rep",
                    "email": "p.wagner@deutscher-grosslieferant.de",
                    "phone": "+49 711 12345679",
                    "mobile": "+49 170 2222222",
                    "notes": "Vertriebsleiterin, Ansprechpartnerin für Bestellungen",
                    "is_primary": False
                },
                {
                    "first_name": "Michael",
                    "last_name": "Bauer",
                    "function": "technical",
                    "email": "m.bauer@deutscher-grosslieferant.de",
                    "phone": "+49 711 12345680",
                    "notes": "Technischer Leiter, Support und Produktberatung",
                    "is_primary": False
                },
                {
                    "first_name": "Sandra",
                    "last_name": "Koch",
                    "function": "accounting",
                    "email": "s.koch@deutscher-grosslieferant.de",
                    "phone": "+49 711 12345681",
                    "notes": "Buchhaltung, Rechnungsstellung und Zahlungsabwicklung",
                    "is_primary": False
                }
            ],
            
            # Extended info: Zahlungsbedingungen, Zahlungsart, Sprache
            "payment_terms": "net_14",
            "payment_method": "bank_transfer",
            "language": "de",
            
            # MwSt. frei flag
            "is_vat_free": False,
            
            # Notizen
            "notes": "Zuverlässiger Hauptlieferant für IT-Hardware. Sehr gute Qualität und pünktliche Lieferung. Gewährt 3% Skonto bei Zahlung innerhalb 10 Tagen.",
            
            "is_active": True
        }
        
        # CREATE Supplier
        success, response, status = self.make_request('POST', 'suppliers', token=self.admin_token, data=comprehensive_supplier_data)
        if success and status == 200 and 'id' in response:
            supplier_id = response['id']
            self.created_resources['suppliers'].append(supplier_id)
            self.log_test("CREATE Supplier with German Business Structure", True, f"- ID: {supplier_id}")
            
            # Test automatic supplier number generation with L-prefix
            supplier_number = response.get('supplier_number')
            has_custom_number = supplier_number == "L-DE-2025-001"
            self.log_test("Custom Supplier Number (L-prefix)", has_custom_number, f"- Number: {supplier_number}")
            
            # Test supplier address parsing
            supplier_address = response.get('supplier_address')
            has_address = supplier_address and supplier_address.get('city') == 'Stuttgart'
            self.log_test("Supplier Address (Lieferantenadresse)", has_address, f"- City: {supplier_address.get('city') if supplier_address else 'None'}")
            
            # Test multiple emails
            email_inquiries = response.get('email_inquiries')
            email_orders = response.get('email_orders')
            email_print_data = response.get('email_print_data')
            
            has_inquiry_email = email_inquiries == "anfragen@deutscher-grosslieferant.de"
            has_order_email = email_orders == "bestellungen@deutscher-grosslieferant.de"
            has_print_email = email_print_data == "druckdaten@deutscher-grosslieferant.de"
            
            self.log_test("Multiple Emails - Anfragen", has_inquiry_email, f"- Email: {email_inquiries}")
            self.log_test("Multiple Emails - Bestellungen", has_order_email, f"- Email: {email_orders}")
            self.log_test("Multiple Emails - Druckdaten", has_print_email, f"- Email: {email_print_data}")
            
            # Test multiple contacts with functions
            contacts = response.get('contacts', [])
            has_multiple_contacts = len(contacts) == 4
            self.log_test("Multiple Supplier Contacts", has_multiple_contacts, f"- Count: {len(contacts)}")
            
            if contacts:
                # Test contact functions
                functions = [contact.get('function') for contact in contacts]
                has_managing_director = 'managing_director' in functions
                has_sales_rep = 'sales_rep' in functions
                has_technical = 'technical' in functions
                has_accounting = 'accounting' in functions
                
                self.log_test("Supplier Contact - Geschäftsführer", has_managing_director, f"- Present: {has_managing_director}")
                self.log_test("Supplier Contact - Vertrieb", has_sales_rep, f"- Present: {has_sales_rep}")
                self.log_test("Supplier Contact - Technik", has_technical, f"- Present: {has_technical}")
                self.log_test("Supplier Contact - Buchhaltung", has_accounting, f"- Present: {has_accounting}")
                
                # Test primary contact
                primary_contact = next((contact for contact in contacts if contact.get('is_primary')), None)
                is_primary_correct = primary_contact and primary_contact.get('function') == 'managing_director'
                self.log_test("Primary Supplier Contact", is_primary_correct, 
                             f"- Function: {primary_contact.get('function') if primary_contact else 'None'}")
            
            # Test German field validations
            payment_terms = response.get('payment_terms')
            payment_method = response.get('payment_method')
            language = response.get('language')
            is_vat_free = response.get('is_vat_free')
            
            self.log_test("Supplier Payment Terms", payment_terms == 'net_14', f"- Terms: {payment_terms}")
            self.log_test("Supplier Payment Method", payment_method == 'bank_transfer', f"- Method: {payment_method}")
            self.log_test("Supplier Language", language == 'de', f"- Language: {language}")
            self.log_test("Supplier VAT Free Flag", is_vat_free == False, f"- VAT Free: {is_vat_free}")
            
        else:
            self.log_test("CREATE Supplier with German Business Structure", False, f"- Status: {status}, Response: {response}")
            return False

        # Test automatic supplier number generation (without providing number)
        auto_supplier_data = {
            "name": "Auto-Nummer Lieferant GmbH",
            "email_inquiries": "auto@lieferant.de",
            "is_active": True
        }
        
        success, response, status = self.make_request('POST', 'suppliers', token=self.admin_token, data=auto_supplier_data)
        if success and status == 200:
            auto_supplier_id = response['id']
            self.created_resources['suppliers'].append(auto_supplier_id)
            
            auto_number = response.get('supplier_number')
            has_auto_number = auto_number and auto_number != "L-DE-2025-001"
            has_l_prefix = auto_number and auto_number.startswith('L-')
            
            self.log_test("Automatic Supplier Number Generation", has_auto_number, f"- Number: {auto_number}")
            self.log_test("Automatic L-prefix for Supplier", has_l_prefix, f"- Number: {auto_number}")
        else:
            self.log_test("Automatic Supplier Number Generation", False, f"- Status: {status}")

        # Test READ Supplier operations
        success, response, status = self.make_request('GET', 'suppliers', token=self.admin_token)
        if success and status == 200 and isinstance(response, list):
            supplier_count = len(response)
            self.log_test("READ All Suppliers", True, f"- Count: {supplier_count}")
            
            # Find our comprehensive supplier in the list
            our_supplier = next((s for s in response if s.get('id') == supplier_id), None)
            if our_supplier:
                # Test nested object parsing in list view
                has_nested_address = 'supplier_address' in our_supplier
                has_nested_contacts = 'contacts' in our_supplier and len(our_supplier.get('contacts', [])) > 0
                
                self.log_test("List View - Nested Supplier Address", has_nested_address, f"- Present: {has_nested_address}")
                self.log_test("List View - Nested Supplier Contacts", has_nested_contacts, f"- Present: {has_nested_contacts}")
        else:
            self.log_test("READ All Suppliers", False, f"- Status: {status}")

        # Test READ individual supplier by ID
        success, response, status = self.make_request('GET', f'suppliers/{supplier_id}', token=self.admin_token)
        if success and status == 200 and response.get('id') == supplier_id:
            self.log_test("READ Individual Supplier", True, f"- Name: {response.get('name')}")
            
            # Verify all nested objects are properly parsed
            supplier_address = response.get('supplier_address')
            contacts = response.get('contacts', [])
            
            self.log_test("Individual View - Complete Supplier Address", 
                         supplier_address and 'street' in supplier_address and 'city' in supplier_address,
                         f"- Address: {supplier_address.get('street') if supplier_address else 'None'}")
            self.log_test("Individual View - Complete Supplier Contacts", 
                         len(contacts) == 4 and all('function' in contact for contact in contacts),
                         f"- Contacts: {len(contacts)}")
        else:
            self.log_test("READ Individual Supplier", False, f"- Status: {status}")

        # Test UPDATE Supplier operations
        update_data = {
            "name": "Updated Deutscher Großlieferant GmbH",
            "supplier_address": {
                "address_type": "supplier",
                "name": "Updated Deutscher Großlieferant GmbH",
                "company": "Updated Deutscher Großlieferant GmbH",
                "street": "Neue Industriestraße 999",
                "city": "München",
                "postal_code": "80331",
                "country": "Deutschland",
                "additional_info": "Neues Gebäude B, Haupteingang",
                "is_default": True
            },
            "email_inquiries": "updated.anfragen@deutscher-grosslieferant.de",
            "email_orders": "updated.bestellungen@deutscher-grosslieferant.de",
            "contacts": [
                {
                    "first_name": "Klaus Updated",
                    "last_name": "Schneider",
                    "function": "managing_director",
                    "email": "k.schneider.updated@deutscher-grosslieferant.de",
                    "phone": "+49 89 12345678",
                    "mobile": "+49 170 9999999",
                    "notes": "Updated Geschäftsführer nach Umzug",
                    "is_primary": True
                }
            ],
            "payment_terms": "net_30",
            "payment_method": "direct_debit",
            "language": "en",
            "notes": "Updated: Lieferant nach Umzug nach München. Neue Kontaktdaten.",
            "is_active": True
        }
        
        success, response, status = self.make_request('PUT', f'suppliers/{supplier_id}', token=self.admin_token, data=update_data)
        if success and status == 200:
            self.log_test("UPDATE Supplier", True, f"- Name: {response.get('name')}")
            
            # Test nested object updates
            updated_address = response.get('supplier_address', {})
            updated_city = updated_address.get('city') if isinstance(updated_address, dict) else None
            city_updated = updated_city == "München"
            
            updated_contacts = response.get('contacts', [])
            contact_updated = len(updated_contacts) >= 1 and any(c.get('first_name') == "Klaus Updated" for c in updated_contacts)
            
            email_updated = response.get('email_inquiries') == 'updated.anfragen@deutscher-grosslieferant.de'
            payment_terms_updated = response.get('payment_terms') == 'net_30'
            language_updated = response.get('language') == 'en'
            
            self.log_test("UPDATE - Supplier Address", city_updated, f"- City: {updated_city}")
            self.log_test("UPDATE - Supplier Contacts", contact_updated, f"- Updated: {contact_updated}")
            self.log_test("UPDATE - Supplier Email", email_updated, f"- Email: {response.get('email_inquiries')}")
            self.log_test("UPDATE - Supplier Payment Terms", payment_terms_updated, f"- Terms: {response.get('payment_terms')}")
            self.log_test("UPDATE - Supplier Language", language_updated, f"- Language: {response.get('language')}")
        else:
            self.log_test("UPDATE Supplier", False, f"- Status: {status}")

        # Test DELETE Supplier (admin only)
        success, response, status = self.make_request('DELETE', f'suppliers/{supplier_id}', token=self.admin_token)
        if success and status == 200:
            self.log_test("DELETE Supplier (Admin)", True, "- Deleted successfully")
            self.created_resources['suppliers'].remove(supplier_id)
        else:
            self.log_test("DELETE Supplier (Admin)", False, f"- Status: {status}")

        return True

    def test_german_enum_validations(self):
        """Test German business enum validations"""
        print("\n🇩🇪 TESTING GERMAN BUSINESS ENUM VALIDATIONS")
        
        # Test PaymentTerms enum
        payment_terms_tests = [
            ("immediate", "Sofort"),
            ("net_7", "7 Tage netto"),
            ("net_14", "14 Tage netto"),
            ("net_30", "30 Tage netto"),
            ("net_60", "60 Tage netto")
        ]
        
        for term, description in payment_terms_tests:
            customer_data = {
                "first_name": "Test",
                "last_name": f"PaymentTerms_{term}",
                "email_order_confirmation": f"test_{term}@test.de",
                "payment_terms": term,
                "is_active": True
            }
            
            success, response, status = self.make_request('POST', 'customers', token=self.admin_token, data=customer_data)
            if success and status == 200:
                customer_id = response['id']
                self.created_resources['customers'].append(customer_id)
                payment_terms_correct = response.get('payment_terms') == term
                self.log_test(f"PaymentTerms Enum - {description}", payment_terms_correct, f"- Value: {term}")
            else:
                self.log_test(f"PaymentTerms Enum - {description}", False, f"- Status: {status}")

        # Test PaymentMethod enum
        payment_methods_tests = [
            ("bank_transfer", "Überweisung"),
            ("direct_debit", "Lastschrift"),
            ("credit_card", "Kreditkarte"),
            ("cash", "Bar"),
            ("paypal", "PayPal"),
            ("check", "Scheck")
        ]
        
        for method, description in payment_methods_tests:
            customer_data = {
                "first_name": "Test",
                "last_name": f"PaymentMethod_{method}",
                "email_order_confirmation": f"test_{method}@test.de",
                "payment_method": method,
                "is_active": True
            }
            
            success, response, status = self.make_request('POST', 'customers', token=self.admin_token, data=customer_data)
            if success and status == 200:
                customer_id = response['id']
                self.created_resources['customers'].append(customer_id)
                payment_method_correct = response.get('payment_method') == method
                self.log_test(f"PaymentMethod Enum - {description}", payment_method_correct, f"- Value: {method}")
            else:
                self.log_test(f"PaymentMethod Enum - {description}", False, f"- Status: {status}")

        # Test BusinessLanguage enum
        language_tests = [
            ("de", "Deutsch"),
            ("en", "Englisch"),
            ("tr", "Türkisch")
        ]
        
        for lang, description in language_tests:
            customer_data = {
                "first_name": "Test",
                "last_name": f"Language_{lang}",
                "email_order_confirmation": f"test_{lang}@test.de",
                "language": lang,
                "is_active": True
            }
            
            success, response, status = self.make_request('POST', 'customers', token=self.admin_token, data=customer_data)
            if success and status == 200:
                customer_id = response['id']
                self.created_resources['customers'].append(customer_id)
                language_correct = response.get('language') == lang
                self.log_test(f"BusinessLanguage Enum - {description}", language_correct, f"- Value: {lang}")
            else:
                self.log_test(f"BusinessLanguage Enum - {description}", False, f"- Status: {status}")

        # Test ContactFunction enum
        contact_functions_tests = [
            ("buyer", "Einkäufer"),
            ("managing_director", "Geschäftsführer"),
            ("department_head", "Abteilungsleiter"),
            ("assistant", "Assistent"),
            ("sales_rep", "Vertriebsmitarbeiter"),
            ("technical", "Techniker"),
            ("accounting", "Buchhaltung"),
            ("other", "Sonstiges")
        ]
        
        for function, description in contact_functions_tests:
            customer_data = {
                "first_name": "Test",
                "last_name": f"Function_{function}",
                "email_order_confirmation": f"test_{function}@test.de",
                "contacts": [
                    {
                        "first_name": "Test",
                        "last_name": "Contact",
                        "function": function,
                        "email": f"contact_{function}@test.de",
                        "is_primary": True
                    }
                ],
                "is_active": True
            }
            
            success, response, status = self.make_request('POST', 'customers', token=self.admin_token, data=customer_data)
            if success and status == 200:
                customer_id = response['id']
                self.created_resources['customers'].append(customer_id)
                contacts = response.get('contacts', [])
                function_correct = len(contacts) > 0 and contacts[0].get('function') == function
                self.log_test(f"ContactFunction Enum - {description}", function_correct, f"- Value: {function}")
            else:
                self.log_test(f"ContactFunction Enum - {description}", False, f"- Status: {status}")

        # Test PalletType enum
        pallet_types_tests = [
            ("euro_pallet", "Europalette"),
            ("disposable_pallet", "Einwegpalette"),
            ("both", "Beide")
        ]
        
        for pallet_type, description in pallet_types_tests:
            customer_data = {
                "first_name": "Test",
                "last_name": f"Pallet_{pallet_type}",
                "email_order_confirmation": f"test_{pallet_type}@test.de",
                "pallet_type": pallet_type,
                "is_active": True
            }
            
            success, response, status = self.make_request('POST', 'customers', token=self.admin_token, data=customer_data)
            if success and status == 200:
                customer_id = response['id']
                self.created_resources['customers'].append(customer_id)
                pallet_type_correct = response.get('pallet_type') == pallet_type
                self.log_test(f"PalletType Enum - {description}", pallet_type_correct, f"- Value: {pallet_type}")
            else:
                self.log_test(f"PalletType Enum - {description}", False, f"- Status: {status}")

        return True

    def run_all_tests(self):
        """Run all German business requirement tests"""
        print("🚀 STARTING GERMAN BUSINESS REQUIREMENTS TESTING")
        print("📍 Testing comprehensive Customer and Supplier CRUD operations")
        print("🇩🇪 Focus: German business structure and field validations")
        print("=" * 80)
        
        # Setup authentication
        if not self.setup_authentication():
            print("❌ Authentication setup failed - stopping tests")
            return False
        
        # Run comprehensive tests
        self.test_comprehensive_customer_crud()
        self.test_comprehensive_supplier_crud()
        self.test_german_enum_validations()
        
        # Print final results
        print("\n" + "=" * 80)
        print(f"📊 FINAL RESULTS: {self.tests_passed}/{self.tests_run} tests passed")
        success_rate = (self.tests_passed / self.tests_run * 100) if self.tests_run > 0 else 0
        print(f"✅ Success Rate: {success_rate:.1f}%")
        
        if self.tests_passed == self.tests_run:
            print("🎉 ALL GERMAN BUSINESS REQUIREMENTS TESTS PASSED!")
        else:
            failed_tests = self.tests_run - self.tests_passed
            print(f"⚠️  {failed_tests} tests failed")
        
        return self.tests_passed == self.tests_run

if __name__ == "__main__":
    tester = GermanBusinessTester()
    success = tester.run_all_tests()
    sys.exit(0 if success else 1)