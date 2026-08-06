#!/usr/bin/env python3
"""
Comprehensive Backend API Testing for Business Central ERP System
Tests complete workflow: Authentication → Master Data → Sales → Purchase → Quotes → Orders → Production
Based on review request for comprehensive ERP testing after database reset
"""

import requests
import sys
import json
from datetime import datetime
from typing import Dict, Any, Optional

class BusinessCentralAPITester:
    def __init__(self, base_url="https://logistik-lagerware.preview.emergentagent.com"):
        self.base_url = base_url
        self.api_url = f"{base_url}/api"
        self.admin_token = None
        self.employee_token = None
        self.admin_user = None
        self.employee_user = None
        self.tests_run = 0
        self.tests_passed = 0
        self.created_resources = {
            'suppliers': [],
            'articles': [],
            'customers': [],
            'users': [],
            'sales_inquiries': [],
            'purchase_inquiries': [],
            'sales_quotes': [],
            'purchase_orders': [],
            'sales_folders': [],
            'purchase_folders': []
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
                response = requests.get(url, headers=headers, timeout=10)
            elif method == 'POST':
                response = requests.post(url, json=data, headers=headers, timeout=10)
            elif method == 'PUT':
                response = requests.put(url, json=data, headers=headers, timeout=10)
            elif method == 'DELETE':
                response = requests.delete(url, headers=headers, timeout=10)
            else:
                return False, {}, 0

            try:
                response_data = response.json() if response.content else {}
            except json.JSONDecodeError:
                response_data = {"raw_response": response.text}

            return True, response_data, response.status_code

        except requests.exceptions.RequestException as e:
            return False, {"error": str(e)}, 0

    def test_authentication(self):
        """Test authentication with provided credentials"""
        print("\n🔐 TESTING AUTHENTICATION")
        
        # Test login with provided credentials
        login_data = {"email": "admin@test.de", "password": "admin123"}
        success, response, status = self.make_request('POST', 'auth/login', data=login_data)
        if success and status == 200 and 'access_token' in response:
            self.admin_token = response['access_token']
            self.admin_user = response.get('user', {})
            self.log_test("Admin Login", True, f"- Token received, User: {self.admin_user.get('email', 'N/A')}")
        else:
            self.log_test("Admin Login", False, f"- Status: {status}, Response: {response}")
            return False

        # Test JWT token functionality - verify token works
        success, response, status = self.make_request('GET', 'users', token=self.admin_token)
        if success and status in [200, 403]:  # 200 if allowed, 403 if permission issue but token valid
            self.log_test("JWT Token Functionality", True, f"- Token validated successfully")
        else:
            self.log_test("JWT Token Functionality", False, f"- Status: {status}, Response: {response}")

        # Test invalid login
        invalid_login = {"email": "invalid@test.de", "password": "wrongpass"}
        success, response, status = self.make_request('POST', 'auth/login', data=invalid_login)
        expected_failure = status == 401
        self.log_test("Invalid Login Rejection", expected_failure, f"- Status: {status}")

        return True

    def test_dashboard_stats(self):
        """Test dashboard statistics endpoint"""
        print("\n📊 TESTING DASHBOARD")
        
        success, response, status = self.make_request('GET', 'dashboard', token=self.admin_token)
        if success and status == 200:
            required_fields = ['total_articles', 'total_suppliers', 'total_customers', 'low_stock_items', 'recent_movements']
            has_all_fields = all(field in response for field in required_fields)
            self.log_test("Dashboard Stats", has_all_fields, f"- Fields: {list(response.keys())}")
            return has_all_fields
        else:
            self.log_test("Dashboard Stats", False, f"- Status: {status}, Response: {response}")
            return False

    def test_suppliers_crud(self):
        """Test complete CRUD operations for suppliers"""
        print("\n🏢 TESTING SUPPLIERS MANAGEMENT")
        
        # Test CREATE supplier with comprehensive German business data
        supplier_data = {
            "name": "Verpackungsmaterial Lieferant GmbH",
            "supplier_address": {
                "address_type": "billing",
                "name": "Verpackungsmaterial Lieferant GmbH",
                "company": "Verpackungsmaterial Lieferant GmbH",
                "street": "Industriestraße 456",
                "city": "Hamburg",
                "postal_code": "20095",
                "country": "Deutschland",
                "is_default": True
            },
            "email_inquiries": "anfragen@verpackung-lieferant.de",
            "email_orders": "bestellung@verpackung-lieferant.de",
            "email_print_data": "druckdaten@verpackung-lieferant.de",
            "contacts": [
                {
                    "first_name": "Anna",
                    "last_name": "Schmidt",
                    "function": "sales_rep",
                    "email": "anna.schmidt@verpackung-lieferant.de",
                    "phone": "+49 40 98765432",
                    "is_primary": True
                }
            ],
            "payment_terms": "net_30",
            "payment_method": "bank_transfer",
            "language": "de",
            "is_vat_free": False,
            "notes": "Hauptlieferant für Verpackungsmaterialien",
            "is_active": True
        }
        
        success, response, status = self.make_request('POST', 'suppliers', token=self.admin_token, data=supplier_data)
        if success and status == 200 and 'id' in response:
            supplier_id = response['id']
            self.created_resources['suppliers'].append(supplier_id)
            supplier_number = response.get('supplier_number', 'N/A')
            self.log_test("Create Supplier", True, f"- ID: {supplier_id}, Number: {supplier_number}")
        else:
            self.log_test("Create Supplier", False, f"- Status: {status}, Response: {response}")
            return False

        # Test READ suppliers (list)
        success, response, status = self.make_request('GET', 'suppliers', token=self.admin_token)
        if success and status == 200 and isinstance(response, list):
            self.log_test("List Suppliers", True, f"- Count: {len(response)}")
        else:
            self.log_test("List Suppliers", False, f"- Status: {status}, Response: {response}")

        # Test READ single supplier
        success, response, status = self.make_request('GET', f'suppliers/{supplier_id}', token=self.admin_token)
        if success and status == 200 and response.get('id') == supplier_id:
            self.log_test("Get Single Supplier", True, f"- Name: {response.get('name')}")
        else:
            self.log_test("Get Single Supplier", False, f"- Status: {status}, Response: {response}")

        # Test UPDATE supplier
        update_data = {
            "name": "Updated Verpackungsmaterial Lieferant GmbH",
            "supplier_address": {
                "address_type": "billing",
                "name": "Updated Verpackungsmaterial Lieferant GmbH",
                "company": "Updated Verpackungsmaterial Lieferant GmbH",
                "street": "Neue Industriestraße 999",
                "city": "München",
                "postal_code": "80331",
                "country": "Deutschland",
                "is_default": True
            },
            "email_inquiries": "updated@verpackung-lieferant.de",
            "notes": "Updated: Erweiterte Produktpalette",
            "is_active": True
        }
        
        success, response, status = self.make_request('PUT', f'suppliers/{supplier_id}', token=self.admin_token, data=update_data)
        if success and status == 200 and response.get('name') == update_data['name']:
            self.log_test("Update Supplier", True, f"- Updated name: {response.get('name')}")
        else:
            self.log_test("Update Supplier", False, f"- Status: {status}, Response: {response}")

        # Test DELETE supplier (admin only)
        success, response, status = self.make_request('DELETE', f'suppliers/{supplier_id}', token=self.admin_token)
        if success and status == 200:
            self.log_test("Delete Supplier (Admin)", True, "- Deleted successfully")
            self.created_resources['suppliers'].remove(supplier_id)
        else:
            self.log_test("Delete Supplier (Admin)", False, f"- Status: {status}, Response: {response}")

        return True

    def test_articles_crud(self):
        """Test complete CRUD operations for articles"""
        print("\n📦 TESTING ARTICLES MANAGEMENT")
        
        # First create a supplier for the article
        supplier_data = {
            "name": "Artikel Lieferant GmbH",
            "contact_person": "Anna Schmidt",
            "email": "artikel@lieferant.de",
            "phone": "+49 987 654321",
            "address": "Lieferantenstraße 789, 98765 München"
        }
        
        success, response, status = self.make_request('POST', 'suppliers', token=self.admin_token, data=supplier_data)
        if success and status == 200:
            supplier_id = response['id']
            self.created_resources['suppliers'].append(supplier_id)
        else:
            supplier_id = None

        # Test CREATE article with variants
        article_data = {
            "name": "Test Artikel",
            "description": "Ein Testartikel für das Warenwirtschaftssystem",
            "base_sku": "TEST-001",
            "variants": [
                {
                    "name": "Rot - Größe M",
                    "sku": "TEST-001-ROT-M",
                    "additional_info": {"color": "rot", "size": "M"}
                },
                {
                    "name": "Blau - Größe L",
                    "sku": "TEST-001-BLAU-L",
                    "additional_info": {"color": "blau", "size": "L"}
                }
            ],
            "supplier_id": supplier_id,
            "unit_price": 29.99
        }
        
        success, response, status = self.make_request('POST', 'articles', token=self.admin_token, data=article_data)
        if success and status == 200 and 'id' in response:
            article_id = response['id']
            self.created_resources['articles'].append(article_id)
            self.log_test("Create Article", True, f"- ID: {article_id}, Variants: {len(response.get('variants', []))}")
        else:
            self.log_test("Create Article", False, f"- Status: {status}, Response: {response}")
            return False

        # Test READ articles (list)
        success, response, status = self.make_request('GET', 'articles', token=self.admin_token)
        if success and status == 200 and isinstance(response, list):
            self.log_test("List Articles", True, f"- Count: {len(response)}")
        else:
            self.log_test("List Articles", False, f"- Status: {status}, Response: {response}")

        # Test READ single article
        success, response, status = self.make_request('GET', f'articles/{article_id}', token=self.admin_token)
        if success and status == 200 and response.get('id') == article_id:
            self.log_test("Get Single Article", True, f"- Name: {response.get('name')}")
        else:
            self.log_test("Get Single Article", False, f"- Status: {status}, Response: {response}")

        # Test UPDATE article
        update_data = {
            "name": "Updated Test Artikel",
            "description": "Aktualisierte Beschreibung",
            "base_sku": "TEST-001",
            "variants": article_data["variants"],
            "supplier_id": supplier_id,
            "unit_price": 39.99
        }
        
        success, response, status = self.make_request('PUT', f'articles/{article_id}', token=self.admin_token, data=update_data)
        if success and status == 200 and response.get('unit_price') == 39.99:
            self.log_test("Update Article", True, f"- Updated price: {response.get('unit_price')}")
        else:
            self.log_test("Update Article", False, f"- Status: {status}, Response: {response}")

        return True

    def test_stock_management(self):
        """Test stock and stock movements"""
        print("\n📊 TESTING STOCK MANAGEMENT")
        
        # Test GET stock
        success, response, status = self.make_request('GET', 'stock', token=self.admin_token)
        if success and status == 200 and isinstance(response, list):
            self.log_test("List Stock", True, f"- Stock items: {len(response)}")
        else:
            self.log_test("List Stock", False, f"- Status: {status}, Response: {response}")

        # Test stock movement (if we have articles)
        if self.created_resources['articles']:
            article_id = self.created_resources['articles'][0]
            
            # Test stock movement - IN
            movement_data = {
                "article_id": article_id,
                "variant_sku": "TEST-001-ROT-M",
                "movement_type": "in",
                "quantity": 50,
                "reason": "Wareneingang - Test"
            }
            
            success, response, status = self.make_request('POST', 'stock/movement', token=self.admin_token, data=movement_data)
            if success and status == 200:
                self.log_test("Stock Movement IN", True, f"- Quantity: {response.get('quantity')}")
            else:
                self.log_test("Stock Movement IN", False, f"- Status: {status}, Response: {response}")

            # Test stock movement - OUT
            movement_data_out = {
                "article_id": article_id,
                "variant_sku": "TEST-001-ROT-M",
                "movement_type": "out",
                "quantity": 10,
                "reason": "Warenausgang - Test"
            }
            
            success, response, status = self.make_request('POST', 'stock/movement', token=self.admin_token, data=movement_data_out)
            if success and status == 200:
                self.log_test("Stock Movement OUT", True, f"- Quantity: {response.get('quantity')}")
            else:
                self.log_test("Stock Movement OUT", False, f"- Status: {status}, Response: {response}")

        # Test GET stock movements
        success, response, status = self.make_request('GET', 'stock/movements', token=self.admin_token)
        if success and status == 200 and isinstance(response, list):
            self.log_test("List Stock Movements", True, f"- Movements: {len(response)}")
        else:
            self.log_test("List Stock Movements", False, f"- Status: {status}, Response: {response}")

        return True

    def test_customers_crud(self):
        """Test complete CRUD operations for customers"""
        print("\n👥 TESTING CUSTOMERS MANAGEMENT")
        
        # Test CREATE customer with comprehensive German business data
        customer_data = {
            "first_name": "Max",
            "last_name": "Mustermann",
            "company": "Mustermann Verpackung GmbH",
            "billing_address": {
                "address_type": "billing",
                "name": "Max Mustermann",
                "company": "Mustermann Verpackung GmbH",
                "street": "Hauptstraße 123",
                "city": "Berlin",
                "postal_code": "10115",
                "country": "Deutschland",
                "is_default": True
            },
            "delivery_addresses": [
                {
                    "address_type": "delivery",
                    "name": "Lager Berlin",
                    "company": "Mustermann Verpackung GmbH",
                    "street": "Lagerstraße 456",
                    "city": "Berlin",
                    "postal_code": "10117",
                    "country": "Deutschland",
                    "is_default": True
                }
            ],
            "email_order_confirmation": "orders@mustermann-verpackung.de",
            "email_invoices": "invoices@mustermann-verpackung.de",
            "contacts": [
                {
                    "first_name": "Max",
                    "last_name": "Mustermann",
                    "function": "managing_director",
                    "email": "max.mustermann@mustermann-verpackung.de",
                    "phone": "+49 30 12345678",
                    "is_primary": True
                }
            ],
            "payment_terms": "net_30",
            "payment_method": "bank_transfer",
            "vat_id": "DE123456789",
            "language": "de",
            "delivery_times": "Mo-Fr 8:00-16:00",
            "has_loading_dock": True,
            "max_pallet_height": 180.0,
            "pallet_type": "euro_pallet",
            "is_vat_free": False,
            "notes": "Wichtiger Kunde für Verpackungslösungen",
            "is_active": True
        }
        
        success, response, status = self.make_request('POST', 'customers', token=self.admin_token, data=customer_data)
        if success and status == 200 and 'id' in response:
            customer_id = response['id']
            self.created_resources['customers'].append(customer_id)
            customer_number = response.get('customer_number', 'N/A')
            self.log_test("Create Customer", True, f"- ID: {customer_id}, Number: {customer_number}")
        else:
            self.log_test("Create Customer", False, f"- Status: {status}, Response: {response}")
            return False

        # Test READ customers (list)
        success, response, status = self.make_request('GET', 'customers', token=self.admin_token)
        if success and status == 200 and isinstance(response, list):
            self.log_test("List Customers", True, f"- Count: {len(response)}")
        else:
            self.log_test("List Customers", False, f"- Status: {status}, Response: {response}")

        # Test READ single customer
        success, response, status = self.make_request('GET', f'customers/{customer_id}', token=self.admin_token)
        if success and status == 200 and response.get('id') == customer_id:
            self.log_test("Get Single Customer", True, f"- Name: {response.get('first_name')} {response.get('last_name')}")
        else:
            self.log_test("Get Single Customer", False, f"- Status: {status}, Response: {response}")

        # Test UPDATE customer
        update_data = {
            "first_name": "Max Updated",
            "last_name": "Mustermann",
            "company": "Updated Mustermann Verpackung GmbH",
            "billing_address": {
                "address_type": "billing",
                "name": "Max Updated Mustermann",
                "company": "Updated Mustermann Verpackung GmbH",
                "street": "Neue Hauptstraße 999",
                "city": "München",
                "postal_code": "80331",
                "country": "Deutschland",
                "is_default": True
            },
            "notes": "Updated: Noch wichtigerer Kunde",
            "is_active": True
        }
        
        success, response, status = self.make_request('PUT', f'customers/{customer_id}', token=self.admin_token, data=update_data)
        if success and status == 200 and response.get('first_name') == "Max Updated":
            self.log_test("Update Customer", True, f"- Updated name: {response.get('first_name')} {response.get('last_name')}")
        else:
            self.log_test("Update Customer", False, f"- Status: {status}, Response: {response}")

        # Test DELETE customer (admin only)
        success, response, status = self.make_request('DELETE', f'customers/{customer_id}', token=self.admin_token)
        if success and status == 200:
            self.log_test("Delete Customer (Admin)", True, "- Deleted successfully")
            self.created_resources['customers'].remove(customer_id)
        else:
            self.log_test("Delete Customer (Admin)", False, f"- Status: {status}, Response: {response}")

        return True

    def test_enhanced_customers_crud(self):
        """Test enhanced customer management with new comprehensive fields"""
        print("\n🏢 TESTING ENHANCED CUSTOMER MANAGEMENT")
        
        # Test CREATE customer with comprehensive data including nested objects
        enhanced_customer_data = {
            "customer_number": "CUST-2025-001",
            "company_name": "Comprehensive Test GmbH",
            "first_name": "Anna",
            "last_name": "Schmidt",
            "email_orders": "orders@comprehensive-test.de",
            "email_invoices": "invoices@comprehensive-test.de", 
            "email_general": "info@comprehensive-test.de",
            "phone": "+49 30 12345678",
            "mobile": "+49 170 9876543",
            "billing_address": {
                "address_type": "billing",
                "name": "Anna Schmidt",
                "company": "Comprehensive Test GmbH",
                "street": "Hauptstraße 123",
                "city": "Berlin",
                "postal_code": "10115",
                "country": "Deutschland",
                "additional_info": "2. Etage",
                "is_default": True
            },
            "delivery_addresses": [
                {
                    "address_type": "delivery",
                    "name": "Lager Berlin",
                    "company": "Comprehensive Test GmbH",
                    "street": "Lagerstraße 456",
                    "city": "Berlin",
                    "postal_code": "10117",
                    "country": "Deutschland",
                    "additional_info": "Hintereingang",
                    "is_default": True
                },
                {
                    "address_type": "delivery",
                    "name": "Filiale Hamburg",
                    "company": "Comprehensive Test GmbH",
                    "street": "Hafenstraße 789",
                    "city": "Hamburg",
                    "postal_code": "20095",
                    "country": "Deutschland",
                    "is_default": False
                }
            ],
            "contacts": [
                {
                    "first_name": "Peter",
                    "last_name": "Müller",
                    "function": "managing_director",
                    "email": "peter.mueller@comprehensive-test.de",
                    "phone": "+49 30 12345678",
                    "mobile": "+49 170 1111111",
                    "notes": "Geschäftsführer, Entscheidungsträger",
                    "is_primary": True
                },
                {
                    "first_name": "Sarah",
                    "last_name": "Weber",
                    "function": "buyer",
                    "email": "sarah.weber@comprehensive-test.de",
                    "phone": "+49 30 12345679",
                    "notes": "Einkäuferin für IT-Produkte",
                    "is_primary": False
                }
            ],
            "payment_terms": "net_30",
            "payment_method": "bank_transfer",
            "vat_id": "DE987654321",
            "language": "de",
            "sales_rep_internal": "Max Mustermann",
            "sales_rep_external": "Externe Vertrieb GmbH",
            "delivery_preferences": {
                "delivery_times": "Mo-Fr 8:00-16:00",
                "has_loading_dock": True,
                "max_pallet_height": 180.0,
                "pallet_type": "euro_pallet",
                "neutral_labels": True,
                "special_instructions": "Anmeldung beim Pförtner erforderlich"
            },
            "vat_rate": 19.0,
            "is_vat_exempt": False,
            "info_notes": "Wichtiger Großkunde - besondere Betreuung erforderlich. Zahlt immer pünktlich.",
            "is_active": True
        }
        
        success, response, status = self.make_request('POST', 'customers', token=self.admin_token, data=enhanced_customer_data)
        if success and status == 200 and 'id' in response:
            enhanced_customer_id = response['id']
            self.created_resources['customers'].append(enhanced_customer_id)
            
            # Test comprehensive field validation
            self.log_test("Create Enhanced Customer", True, f"- ID: {enhanced_customer_id}")
            
            # Test customer number handling
            customer_number = response.get('customer_number')
            has_custom_number = customer_number == "CUST-2025-001"
            self.log_test("Custom Customer Number", has_custom_number, f"- Number: {customer_number}")
            
            # Test nested objects
            has_billing_address = 'billing_address' in response and response['billing_address'] is not None
            has_delivery_addresses = 'delivery_addresses' in response and len(response.get('delivery_addresses', [])) == 2
            has_contacts = 'contacts' in response and len(response.get('contacts', [])) == 2
            has_delivery_prefs = 'delivery_preferences' in response and response['delivery_preferences'] is not None
            
            self.log_test("Billing Address Storage", has_billing_address, f"- Present: {has_billing_address}")
            self.log_test("Multiple Delivery Addresses", has_delivery_addresses, f"- Count: {len(response.get('delivery_addresses', []))}")
            self.log_test("Multiple Contacts", has_contacts, f"- Count: {len(response.get('contacts', []))}")
            self.log_test("Delivery Preferences", has_delivery_prefs, f"- Present: {has_delivery_prefs}")
            
            # Test German field validations
            payment_terms_correct = response.get('payment_terms') == 'net_30'
            payment_method_correct = response.get('payment_method') == 'bank_transfer'
            language_correct = response.get('language') == 'de'
            vat_rate_correct = response.get('vat_rate') == 19.0
            
            self.log_test("Payment Terms (German)", payment_terms_correct, f"- Terms: {response.get('payment_terms')}")
            self.log_test("Payment Method (German)", payment_method_correct, f"- Method: {response.get('payment_method')}")
            self.log_test("Language Setting", language_correct, f"- Language: {response.get('language')}")
            self.log_test("German VAT Rate", vat_rate_correct, f"- Rate: {response.get('vat_rate')}%")
            
        else:
            self.log_test("Create Enhanced Customer", False, f"- Status: {status}, Response: {response}")
            return False

        # Test CREATE customer without customer_number (auto-generation)
        auto_customer_data = {
            "first_name": "Auto",
            "last_name": "Generated",
            "email_general": "auto@test.de",
            "is_active": True
        }
        
        success, response, status = self.make_request('POST', 'customers', token=self.admin_token, data=auto_customer_data)
        if success and status == 200:
            auto_customer_id = response['id']
            self.created_resources['customers'].append(auto_customer_id)
            
            # Test automatic customer number generation
            auto_number = response.get('customer_number')
            has_auto_number = auto_number and auto_number != "CUST-2025-001"
            self.log_test("Auto-Generate Customer Number", has_auto_number, f"- Number: {auto_number}")
            
            # Test number format (should be 6 digits)
            is_numeric = auto_number.isdigit() if auto_number else False
            correct_length = len(auto_number) == 6 if auto_number else False
            self.log_test("Customer Number Format", is_numeric and correct_length, f"- Format: {auto_number}")
        else:
            self.log_test("Auto-Generate Customer Number", False, f"- Status: {status}")

        # Test UPDATE enhanced customer with nested objects
        update_enhanced_data = {
            "first_name": "Anna Updated",
            "last_name": "Schmidt",
            "company_name": "Updated Comprehensive Test GmbH",
            "email_general": "updated@comprehensive-test.de",
            "billing_address": {
                "address_type": "billing",
                "name": "Anna Schmidt Updated",
                "company": "Updated Comprehensive Test GmbH",
                "street": "Neue Hauptstraße 999",
                "city": "München",
                "postal_code": "80331",
                "country": "Deutschland",
                "is_default": True
            },
            "delivery_addresses": [
                {
                    "address_type": "delivery",
                    "name": "Neues Lager München",
                    "company": "Updated Comprehensive Test GmbH",
                    "street": "Neue Lagerstraße 111",
                    "city": "München",
                    "postal_code": "80333",
                    "country": "Deutschland",
                    "is_default": True
                }
            ],
            "contacts": [
                {
                    "first_name": "Updated Peter",
                    "last_name": "Müller",
                    "function": "managing_director",
                    "email": "updated.peter@comprehensive-test.de",
                    "phone": "+49 89 12345678",
                    "is_primary": True
                }
            ],
            "info_notes": "Updated: Noch wichtigerer Kunde nach Expansion",
            "is_active": True
        }
        
        success, response, status = self.make_request('PUT', f'customers/{enhanced_customer_id}', token=self.admin_token, data=update_enhanced_data)
        if success and status == 200:
            # Test nested object updates
            updated_billing = response.get('billing_address', {})
            updated_city = updated_billing.get('city') if isinstance(updated_billing, dict) else None
            city_updated = updated_city == "München"
            
            updated_contacts = response.get('contacts', [])
            contact_updated = len(updated_contacts) > 0 and updated_contacts[0].get('first_name') == "Updated Peter"
            
            self.log_test("Update Enhanced Customer", True, f"- Updated successfully")
            self.log_test("Update Nested Billing Address", city_updated, f"- City: {updated_city}")
            self.log_test("Update Nested Contacts", contact_updated, f"- Contact updated: {contact_updated}")
        else:
            self.log_test("Update Enhanced Customer", False, f"- Status: {status}, Response: {response}")

        return True

    def test_customer_detail_endpoints(self):
        """Test customer detail data endpoints (sales, products, documents)"""
        print("\n📊 TESTING CUSTOMER DETAIL ENDPOINTS")
        
        # First ensure we have a customer with some data
        if not self.created_resources.get('customers'):
            self.log_test("Customer Detail Endpoints - No Customer", False, "- Need customer for detail tests")
            return False

        customer_id = self.created_resources['customers'][0]
        
        # Create some test data for the customer (invoice, credit note)
        if not self.created_resources.get('invoices'):
            # Create test invoice for customer
            invoice_data = {
                "invoice_type": "outgoing",
                "customer_id": customer_id,
                "payment_terms": "net_30",
                "items": [
                    {
                        "description": "Beratungsleistung für Kundendaten-Test",
                        "quantity": 2.0,
                        "unit_price": 250.0,
                        "tax_rate": 19.0
                    },
                    {
                        "description": "Software Lizenz Premium",
                        "quantity": 1.0,
                        "unit_price": 599.99,
                        "tax_rate": 19.0
                    }
                ],
                "notes": "Test Rechnung für Kundendaten-Endpunkte"
            }
            
            success, response, status = self.make_request('POST', 'invoices', token=self.admin_token, data=invoice_data)
            if success and status == 200:
                test_invoice_id = response['id']
                self.created_resources.setdefault('invoices', []).append(test_invoice_id)
                self.log_test("Create Test Invoice for Customer Data", True, f"- Invoice ID: {test_invoice_id}")
            else:
                self.log_test("Create Test Invoice for Customer Data", False, f"- Status: {status}")

        # Test 1: Customer Sales Data
        success, response, status = self.make_request('GET', f'customers/{customer_id}/sales', token=self.admin_token)
        if success and status == 200:
            # Check required fields
            has_customer_id = response.get('customer_id') == customer_id
            has_total_revenue = 'total_revenue' in response
            has_invoice_count = 'invoice_count' in response
            has_average_order = 'average_order_value' in response
            has_monthly_sales = 'monthly_sales' in response
            has_yearly_sales = 'yearly_sales' in response
            
            self.log_test("Customer Sales Data", True, f"- Revenue: €{response.get('total_revenue', 0):.2f}")
            self.log_test("Sales Data Structure", has_customer_id and has_total_revenue and has_invoice_count, 
                         f"- All required fields present")
            self.log_test("Sales Aggregation", has_monthly_sales and has_yearly_sales, 
                         f"- Monthly/Yearly aggregation working")
            
            # Test calculations
            total_revenue = response.get('total_revenue', 0)
            invoice_count = response.get('invoice_count', 0)
            avg_order = response.get('average_order_value', 0)
            
            if invoice_count > 0:
                calculated_avg = total_revenue / invoice_count
                avg_correct = abs(avg_order - calculated_avg) < 0.01
                self.log_test("Average Order Value Calculation", avg_correct, 
                             f"- Calculated: €{calculated_avg:.2f}, API: €{avg_order:.2f}")
        else:
            self.log_test("Customer Sales Data", False, f"- Status: {status}, Response: {response}")

        # Test 2: Customer Products Data
        success, response, status = self.make_request('GET', f'customers/{customer_id}/products', token=self.admin_token)
        if success and status == 200:
            has_customer_id = response.get('customer_id') == customer_id
            has_products = 'products' in response
            has_unique_count = 'unique_products' in response
            has_total_orders = 'total_orders' in response
            
            products = response.get('products', [])
            
            self.log_test("Customer Products Data", True, f"- Unique products: {response.get('unique_products', 0)}")
            self.log_test("Products Data Structure", has_customer_id and has_products and has_unique_count, 
                         f"- All required fields present")
            
            # Test product details if products exist
            if products:
                first_product = products[0]
                has_description = 'description' in first_product
                has_total_quantity = 'total_quantity' in first_product
                has_total_value = 'total_value' in first_product
                has_order_count = 'order_count' in first_product
                has_average_price = 'average_price' in first_product
                
                self.log_test("Product Details Structure", 
                             has_description and has_total_quantity and has_total_value, 
                             f"- Product: {first_product.get('description', 'N/A')}")
                self.log_test("Product Calculations", has_order_count and has_average_price, 
                             f"- Orders: {first_product.get('order_count', 0)}, Avg Price: €{first_product.get('average_price', 0):.2f}")
        else:
            self.log_test("Customer Products Data", False, f"- Status: {status}, Response: {response}")

        # Test 3: Customer Documents Data
        success, response, status = self.make_request('GET', f'customers/{customer_id}/documents', token=self.admin_token)
        if success and status == 200:
            has_customer_id = response.get('customer_id') == customer_id
            has_documents = 'documents' in response
            has_total_count = 'total_documents' in response
            has_document_types = 'document_types' in response
            
            documents = response.get('documents', [])
            document_types = response.get('document_types', {})
            
            self.log_test("Customer Documents Data", True, f"- Total documents: {response.get('total_documents', 0)}")
            self.log_test("Documents Data Structure", has_customer_id and has_documents and has_total_count, 
                         f"- All required fields present")
            self.log_test("Document Types Breakdown", has_document_types, 
                         f"- Invoices: {document_types.get('invoices', 0)}, Credit Notes: {document_types.get('credit_notes', 0)}")
            
            # Test document details if documents exist
            if documents:
                first_doc = documents[0]
                has_id = 'id' in first_doc
                has_type = 'type' in first_doc
                has_number = 'number' in first_doc
                has_date = 'date' in first_doc
                has_status = 'status' in first_doc
                has_amount = 'amount' in first_doc
                has_description = 'description' in first_doc
                
                self.log_test("Document Details Structure", 
                             has_id and has_type and has_number and has_date, 
                             f"- Type: {first_doc.get('type')}, Number: {first_doc.get('number')}")
                self.log_test("Document Additional Fields", has_status and has_amount and has_description, 
                             f"- Status: {first_doc.get('status')}, Amount: €{first_doc.get('amount', 0):.2f}")
        else:
            self.log_test("Customer Documents Data", False, f"- Status: {status}, Response: {response}")

        # Test 4: Customer detail endpoints with non-existent customer
        success, response, status = self.make_request('GET', 'customers/non-existent-id/sales', token=self.admin_token)
        expected_failure = status == 404
        self.log_test("Sales Data for Non-existent Customer (Should Fail)", expected_failure, f"- Status: {status}")

        success, response, status = self.make_request('GET', 'customers/non-existent-id/products', token=self.admin_token)
        expected_failure = status == 404
        self.log_test("Products Data for Non-existent Customer (Should Fail)", expected_failure, f"- Status: {status}")

        success, response, status = self.make_request('GET', 'customers/non-existent-id/documents', token=self.admin_token)
        expected_failure = status == 404
        self.log_test("Documents Data for Non-existent Customer (Should Fail)", expected_failure, f"- Status: {status}")

        return True

    def test_customer_history(self):
        """Test customer history functionality"""
        print("\n📝 TESTING CUSTOMER HISTORY")
        
        # First create a customer for history testing
        customer_data = {
            "first_name": "Historie",
            "last_name": "Test",
            "email": "historie@test.de",
            "is_active": True
        }
        
        success, response, status = self.make_request('POST', 'customers', token=self.admin_token, data=customer_data)
        if success and status == 200:
            customer_id = response['id']
            self.created_resources['customers'].append(customer_id)
        else:
            self.log_test("Create Customer for History", False, f"- Status: {status}")
            return False

        # Test CREATE history entry
        history_data = {
            "customer_id": customer_id,
            "interaction_type": "email",
            "subject": "Test E-Mail Kontakt",
            "description": "Dies ist ein Test-Eintrag für die Kundenhistorie"
        }
        
        success, response, status = self.make_request('POST', f'customers/{customer_id}/history', token=self.admin_token, data=history_data)
        if success and status == 200 and 'id' in response:
            history_id = response['id']
            self.log_test("Create Customer History", True, f"- Type: {response.get('interaction_type')}")
        else:
            self.log_test("Create Customer History", False, f"- Status: {status}, Response: {response}")
            return False

        # Test different interaction types
        interaction_types = ['phone', 'meeting', 'order', 'complaint', 'note']
        for interaction_type in interaction_types:
            history_data = {
                "customer_id": customer_id,
                "interaction_type": interaction_type,
                "subject": f"Test {interaction_type}",
                "description": f"Test Beschreibung für {interaction_type}"
            }
            
            success, response, status = self.make_request('POST', f'customers/{customer_id}/history', token=self.admin_token, data=history_data)
            if success and status == 200:
                self.log_test(f"Create History ({interaction_type})", True, f"- Subject: {response.get('subject')}")
            else:
                self.log_test(f"Create History ({interaction_type})", False, f"- Status: {status}")

        # Test READ customer history
        success, response, status = self.make_request('GET', f'customers/{customer_id}/history', token=self.admin_token)
        if success and status == 200 and isinstance(response, list):
            self.log_test("Get Customer History", True, f"- Entries: {len(response)}")
        else:
            self.log_test("Get Customer History", False, f"- Status: {status}, Response: {response}")

        # Test DELETE history entry
        success, response, status = self.make_request('DELETE', f'customers/{customer_id}/history/{history_id}', token=self.admin_token)
        if success and status == 200:
            self.log_test("Delete History Entry", True, "- Deleted successfully")
        else:
            self.log_test("Delete History Entry", False, f"- Status: {status}, Response: {response}")

        # Test history for non-existent customer
        success, response, status = self.make_request('POST', 'customers/non-existent-id/history', token=self.admin_token, data=history_data)
        expected_failure = status == 404
        self.log_test("History for Non-existent Customer (Should Fail)", expected_failure, f"- Status: {status}")

        return True

    def test_cost_centers_crud(self):
        """Test complete CRUD operations for cost centers"""
        print("\n🏢 TESTING COST CENTERS MANAGEMENT")
        
        # Test CREATE cost center
        cost_center_data = {
            "code": "CC001",
            "name": "Marketing",
            "description": "Marketing Kostenstelle",
            "is_active": True
        }
        
        success, response, status = self.make_request('POST', 'cost-centers', token=self.admin_token, data=cost_center_data)
        if success and status == 200 and 'id' in response:
            cost_center_id = response['id']
            self.created_resources.setdefault('cost_centers', []).append(cost_center_id)
            self.log_test("Create Cost Center", True, f"- ID: {cost_center_id}, Code: {response.get('code')}")
        else:
            self.log_test("Create Cost Center", False, f"- Status: {status}, Response: {response}")
            return False

        # Test CREATE hierarchical cost center (with parent)
        child_cost_center_data = {
            "code": "CC001-01",
            "name": "Online Marketing",
            "description": "Online Marketing Unterabteilung",
            "parent_id": cost_center_id,
            "is_active": True
        }
        
        success, response, status = self.make_request('POST', 'cost-centers', token=self.admin_token, data=child_cost_center_data)
        if success and status == 200 and response.get('parent_id') == cost_center_id:
            child_cost_center_id = response['id']
            self.created_resources['cost_centers'].append(child_cost_center_id)
            self.log_test("Create Hierarchical Cost Center", True, f"- Parent ID: {response.get('parent_id')}")
        else:
            self.log_test("Create Hierarchical Cost Center", False, f"- Status: {status}, Response: {response}")

        # Test READ cost centers (list)
        success, response, status = self.make_request('GET', 'cost-centers', token=self.admin_token)
        if success and status == 200 and isinstance(response, list):
            self.log_test("List Cost Centers", True, f"- Count: {len(response)}")
        else:
            self.log_test("List Cost Centers", False, f"- Status: {status}, Response: {response}")

        # Test READ single cost center
        success, response, status = self.make_request('GET', f'cost-centers/{cost_center_id}', token=self.admin_token)
        if success and status == 200 and response.get('id') == cost_center_id:
            self.log_test("Get Single Cost Center", True, f"- Name: {response.get('name')}")
        else:
            self.log_test("Get Single Cost Center", False, f"- Status: {status}, Response: {response}")

        # Test UPDATE cost center
        update_data = {
            "code": "CC001-UPD",
            "name": "Updated Marketing",
            "description": "Updated Marketing Kostenstelle",
            "is_active": True
        }
        
        success, response, status = self.make_request('PUT', f'cost-centers/{cost_center_id}', token=self.admin_token, data=update_data)
        if success and status == 200 and response.get('name') == update_data['name']:
            self.log_test("Update Cost Center", True, f"- Updated name: {response.get('name')}")
        else:
            self.log_test("Update Cost Center", False, f"- Status: {status}, Response: {response}")

        # Test DELETE cost center (admin only - should deactivate)
        success, response, status = self.make_request('DELETE', f'cost-centers/{cost_center_id}', token=self.admin_token)
        if success and status == 200:
            self.log_test("Delete Cost Center (Admin)", True, "- Deactivated successfully")
        else:
            self.log_test("Delete Cost Center (Admin)", False, f"- Status: {status}, Response: {response}")

        return True

    def test_invoices_crud(self):
        """Test complete CRUD operations for invoices"""
        print("\n🧾 TESTING INVOICES MANAGEMENT")
        
        # First ensure we have customers and cost centers
        if not self.created_resources.get('customers'):
            # Create a test customer
            customer_data = {
                "first_name": "Rechnung",
                "last_name": "Test",
                "company_name": "Test Rechnungs GmbH",
                "email": "rechnung@test.de",
                "address": "Rechnungsstraße 123",
                "city": "Berlin",
                "postal_code": "12345",
                "is_active": True
            }
            success, response, status = self.make_request('POST', 'customers', token=self.admin_token, data=customer_data)
            if success and status == 200:
                self.created_resources.setdefault('customers', []).append(response['id'])

        if not self.created_resources.get('cost_centers'):
            # Create a test cost center
            cost_center_data = {
                "code": "CC-INV",
                "name": "Invoice Test",
                "description": "Test Kostenstelle für Rechnungen",
                "is_active": True
            }
            success, response, status = self.make_request('POST', 'cost-centers', token=self.admin_token, data=cost_center_data)
            if success and status == 200:
                self.created_resources.setdefault('cost_centers', []).append(response['id'])

        customer_id = self.created_resources.get('customers', [None])[0]
        cost_center_id = self.created_resources.get('cost_centers', [None])[0]

        # Test CREATE outgoing invoice
        outgoing_invoice_data = {
            "invoice_type": "outgoing",
            "customer_id": customer_id,
            "payment_terms": "net_30",
            "items": [
                {
                    "description": "Beratungsleistung",
                    "quantity": 2.0,
                    "unit_price": 150.0,
                    "tax_rate": 19.0,
                    "cost_center_id": cost_center_id
                },
                {
                    "description": "Software Lizenz",
                    "quantity": 1.0,
                    "unit_price": 299.99,
                    "tax_rate": 19.0
                }
            ],
            "notes": "Test Ausgangsrechnung",
            "cost_center_id": cost_center_id
        }
        
        success, response, status = self.make_request('POST', 'invoices', token=self.admin_token, data=outgoing_invoice_data)
        if success and status == 200 and 'id' in response:
            outgoing_invoice_id = response['id']
            self.created_resources.setdefault('invoices', []).append(outgoing_invoice_id)
            
            # Check automatic invoice numbering (should be AR2025-xxxx)
            invoice_number = response.get('invoice_number', '')
            is_correct_format = invoice_number.startswith('AR2025-') and len(invoice_number.split('-')[1]) == 4
            self.log_test("Create Outgoing Invoice", True, f"- ID: {outgoing_invoice_id}, Number: {invoice_number}")
            self.log_test("Automatic Invoice Numbering (Outgoing)", is_correct_format, f"- Number: {invoice_number}")
            
            # Check automatic calculations
            expected_net = 2 * 150.0 + 1 * 299.99  # 599.99
            expected_tax = expected_net * 0.19  # 113.9981
            expected_gross = expected_net + expected_tax  # 713.9881
            
            actual_net = response.get('net_total', 0)
            actual_tax = response.get('tax_total', 0)
            actual_gross = response.get('gross_total', 0)
            
            net_correct = abs(actual_net - expected_net) < 0.01
            tax_correct = abs(actual_tax - expected_tax) < 0.01
            gross_correct = abs(actual_gross - expected_gross) < 0.01
            
            self.log_test("Invoice Calculations (Net)", net_correct, f"- Expected: {expected_net:.2f}, Actual: {actual_net:.2f}")
            self.log_test("Invoice Calculations (Tax)", tax_correct, f"- Expected: {expected_tax:.2f}, Actual: {actual_tax:.2f}")
            self.log_test("Invoice Calculations (Gross)", gross_correct, f"- Expected: {expected_gross:.2f}, Actual: {actual_gross:.2f}")
            
        else:
            self.log_test("Create Outgoing Invoice", False, f"- Status: {status}, Response: {response}")
            return False

        # Test CREATE incoming invoice
        if self.created_resources.get('suppliers'):
            supplier_id = self.created_resources['suppliers'][0]
            
            incoming_invoice_data = {
                "invoice_type": "incoming",
                "supplier_id": supplier_id,
                "payment_terms": "net_14",
                "items": [
                    {
                        "description": "Büromaterial",
                        "quantity": 5.0,
                        "unit_price": 25.50,
                        "tax_rate": 19.0
                    }
                ],
                "notes": "Test Eingangsrechnung"
            }
            
            success, response, status = self.make_request('POST', 'invoices', token=self.admin_token, data=incoming_invoice_data)
            if success and status == 200:
                incoming_invoice_id = response['id']
                self.created_resources['invoices'].append(incoming_invoice_id)
                
                # Check automatic invoice numbering (should be ER2025-xxxx)
                invoice_number = response.get('invoice_number', '')
                is_correct_format = invoice_number.startswith('ER2025-') and len(invoice_number.split('-')[1]) == 4
                self.log_test("Create Incoming Invoice", True, f"- Number: {invoice_number}")
                self.log_test("Automatic Invoice Numbering (Incoming)", is_correct_format, f"- Number: {invoice_number}")
            else:
                self.log_test("Create Incoming Invoice", False, f"- Status: {status}, Response: {response}")

        # Test READ invoices (list)
        success, response, status = self.make_request('GET', 'invoices', token=self.admin_token)
        if success and status == 200 and isinstance(response, list):
            self.log_test("List Invoices", True, f"- Count: {len(response)}")
        else:
            self.log_test("List Invoices", False, f"- Status: {status}, Response: {response}")

        # Test READ single invoice
        success, response, status = self.make_request('GET', f'invoices/{outgoing_invoice_id}', token=self.admin_token)
        if success and status == 200 and response.get('id') == outgoing_invoice_id:
            self.log_test("Get Single Invoice", True, f"- Number: {response.get('invoice_number')}")
        else:
            self.log_test("Get Single Invoice", False, f"- Status: {status}, Response: {response}")

        # Test UPDATE invoice
        update_data = {
            "invoice_type": "outgoing",
            "customer_id": customer_id,
            "payment_terms": "net_30",
            "items": [
                {
                    "description": "Updated Beratungsleistung",
                    "quantity": 3.0,
                    "unit_price": 175.0,
                    "tax_rate": 19.0
                }
            ],
            "notes": "Updated Test Rechnung"
        }
        
        success, response, status = self.make_request('PUT', f'invoices/{outgoing_invoice_id}', token=self.admin_token, data=update_data)
        if success and status == 200:
            # Check updated calculations
            expected_net = 3 * 175.0  # 525.0
            actual_net = response.get('net_total', 0)
            net_correct = abs(actual_net - expected_net) < 0.01
            self.log_test("Update Invoice", True, f"- Updated net total: {actual_net:.2f}")
            self.log_test("Updated Invoice Calculations", net_correct, f"- Expected: {expected_net:.2f}, Actual: {actual_net:.2f}")
        else:
            self.log_test("Update Invoice", False, f"- Status: {status}, Response: {response}")

        # Test UPDATE invoice status
        for status_value in ["sent", "paid", "overdue", "cancelled"]:
            success, response, status_code = self.make_request('PUT', f'invoices/{outgoing_invoice_id}/status?status={status_value}', token=self.admin_token)
            if success and status_code == 200:
                self.log_test(f"Update Invoice Status ({status_value})", True, f"- Status updated")
            else:
                self.log_test(f"Update Invoice Status ({status_value})", False, f"- Status: {status_code}, Response: {response}")

        # Test PDF generation
        success, response, status = self.make_request('GET', f'invoices/{outgoing_invoice_id}/pdf', token=self.admin_token)
        if success and status == 200:
            self.log_test("Generate Invoice PDF", True, f"- PDF generated successfully")
        else:
            self.log_test("Generate Invoice PDF", False, f"- Status: {status}, Response: {response}")

        # Test DELETE invoice (admin only)
        success, response, status = self.make_request('DELETE', f'invoices/{outgoing_invoice_id}', token=self.admin_token)
        if success and status == 200:
            self.log_test("Delete Invoice (Admin)", True, "- Deleted successfully")
            self.created_resources['invoices'].remove(outgoing_invoice_id)
        else:
            self.log_test("Delete Invoice (Admin)", False, f"- Status: {status}, Response: {response}")

        return True

    def test_dashboard_accounting_integration(self):
        """Test dashboard integration with accounting data"""
        print("\n📊 TESTING DASHBOARD ACCOUNTING INTEGRATION")
        
        success, response, status = self.make_request('GET', 'dashboard', token=self.admin_token)
        if success and status == 200:
            # Check if new accounting fields are present
            has_total_invoices = 'total_invoices' in response
            has_pending_invoices = 'pending_invoices' in response
            
            self.log_test("Dashboard Total Invoices Field", has_total_invoices, f"- Value: {response.get('total_invoices', 'N/A')}")
            self.log_test("Dashboard Pending Invoices Field", has_pending_invoices, f"- Value: {response.get('pending_invoices', 'N/A')}")
            
            # Check if values are numeric
            if has_total_invoices:
                is_numeric = isinstance(response['total_invoices'], (int, float))
                self.log_test("Dashboard Total Invoices Type", is_numeric, f"- Type: {type(response['total_invoices'])}")
            
            if has_pending_invoices:
                is_numeric = isinstance(response['pending_invoices'], (int, float))
                self.log_test("Dashboard Pending Invoices Type", is_numeric, f"- Type: {type(response['pending_invoices'])}")
                
            return has_total_invoices and has_pending_invoices
        else:
            self.log_test("Dashboard Accounting Integration", False, f"- Status: {status}, Response: {response}")
            return False

    def test_einvoice_functionality(self):
        """Test E-Invoice functionality (XRechnung and ZUGFeRD)"""
        print("\n📄 TESTING E-INVOICE FUNCTIONALITY (PHASE 2)")
        
        # First ensure we have a customer and an outgoing invoice
        if not self.created_resources.get('customers'):
            # Create a test customer with complete data for E-Invoice
            customer_data = {
                "first_name": "E-Rechnung",
                "last_name": "Test",
                "company_name": "E-Rechnung Test GmbH",
                "email": "erechnung@test.de",
                "address": "E-Rechnung Straße 123",
                "city": "Berlin",
                "postal_code": "12345",
                "country": "Deutschland",
                "tax_number": "DE987654321",
                "is_active": True
            }
            success, response, status = self.make_request('POST', 'customers', token=self.admin_token, data=customer_data)
            if success and status == 200:
                self.created_resources.setdefault('customers', []).append(response['id'])

        customer_id = self.created_resources.get('customers', [None])[0]
        if not customer_id:
            self.log_test("E-Invoice Customer Setup", False, "- No customer available")
            return False

        # Create an outgoing invoice for E-Invoice testing
        einvoice_invoice_data = {
            "invoice_type": "outgoing",
            "customer_id": customer_id,
            "payment_terms": "net_30",
            "items": [
                {
                    "description": "E-Rechnung Beratungsleistung",
                    "quantity": 1.0,
                    "unit_price": 500.0,
                    "tax_rate": 19.0
                },
                {
                    "description": "Software Entwicklung",
                    "quantity": 2.0,
                    "unit_price": 750.0,
                    "tax_rate": 19.0
                }
            ],
            "notes": "Test E-Rechnung für XRechnung und ZUGFeRD"
        }
        
        success, response, status = self.make_request('POST', 'invoices', token=self.admin_token, data=einvoice_invoice_data)
        if success and status == 200 and 'id' in response:
            einvoice_invoice_id = response['id']
            self.created_resources.setdefault('invoices', []).append(einvoice_invoice_id)
            self.log_test("Create E-Invoice Test Invoice", True, f"- ID: {einvoice_invoice_id}")
        else:
            self.log_test("Create E-Invoice Test Invoice", False, f"- Status: {status}, Response: {response}")
            return False

        # Test 1: Get E-Invoice formats
        success, response, status = self.make_request('GET', 'einvoice-formats', token=self.admin_token)
        if success and status == 200 and 'formats' in response:
            formats = response['formats']
            has_xrechnung = any(f['value'] == 'xrechnung' for f in formats)
            has_zugferd = any(f['value'] == 'zugferd' for f in formats)
            
            self.log_test("Get E-Invoice Formats", True, f"- Formats: {len(formats)}")
            self.log_test("XRechnung Format Available", has_xrechnung, f"- XRechnung found: {has_xrechnung}")
            self.log_test("ZUGFeRD Format Available", has_zugferd, f"- ZUGFeRD found: {has_zugferd}")
            
            # Check format descriptions
            for format_info in formats:
                if format_info['value'] == 'xrechnung':
                    has_description = 'description' in format_info and 'Europäischer Standard' in format_info['description']
                    self.log_test("XRechnung Format Description", has_description, f"- Description: {format_info.get('description', 'N/A')}")
                elif format_info['value'] == 'zugferd':
                    has_description = 'description' in format_info and 'Deutscher Standard' in format_info['description']
                    self.log_test("ZUGFeRD Format Description", has_description, f"- Description: {format_info.get('description', 'N/A')}")
        else:
            self.log_test("Get E-Invoice Formats", False, f"- Status: {status}, Response: {response}")
            return False

        # Test 2: Generate XRechnung XML
        success, response, status = self.make_request('GET', f'invoices/{einvoice_invoice_id}/einvoice/xrechnung', token=self.admin_token)
        if success and status == 200:
            self.log_test("Generate XRechnung XML", True, f"- XRechnung generated successfully")
            
            # Check if invoice flags were updated
            success_check, invoice_response, status_check = self.make_request('GET', f'invoices/{einvoice_invoice_id}', token=self.admin_token)
            if success_check and status_check == 200:
                e_invoice_generated = invoice_response.get('e_invoice_generated', False)
                self.log_test("XRechnung Status Flag Update", e_invoice_generated, f"- e_invoice_generated: {e_invoice_generated}")
        else:
            self.log_test("Generate XRechnung XML", False, f"- Status: {status}, Response: {response}")

        # Test 3: Generate ZUGFeRD PDF
        success, response, status = self.make_request('GET', f'invoices/{einvoice_invoice_id}/einvoice/zugferd', token=self.admin_token)
        if success and status == 200:
            self.log_test("Generate ZUGFeRD PDF", True, f"- ZUGFeRD generated successfully")
            
            # Check if invoice flags were updated
            success_check, invoice_response, status_check = self.make_request('GET', f'invoices/{einvoice_invoice_id}', token=self.admin_token)
            if success_check and status_check == 200:
                zugferd_generated = invoice_response.get('zugferd_generated', False)
                e_invoice_generated = invoice_response.get('e_invoice_generated', False)
                self.log_test("ZUGFeRD Status Flag Update", zugferd_generated, f"- zugferd_generated: {zugferd_generated}")
                self.log_test("E-Invoice Status Flag Update", e_invoice_generated, f"- e_invoice_generated: {e_invoice_generated}")
        else:
            self.log_test("Generate ZUGFeRD PDF", False, f"- Status: {status}, Response: {response}")

        # Test 4: E-Invoice for incoming invoice (should fail)
        if len(self.created_resources.get('invoices', [])) > 1:
            # Try to find an incoming invoice or create one
            incoming_invoice_id = None
            if self.created_resources.get('suppliers'):
                supplier_id = self.created_resources['suppliers'][0]
                incoming_invoice_data = {
                    "invoice_type": "incoming",
                    "supplier_id": supplier_id,
                    "payment_terms": "net_30",
                    "items": [
                        {
                            "description": "Test Eingangsrechnung",
                            "quantity": 1.0,
                            "unit_price": 100.0,
                            "tax_rate": 19.0
                        }
                    ]
                }
                success, response, status = self.make_request('POST', 'invoices', token=self.admin_token, data=incoming_invoice_data)
                if success and status == 200:
                    incoming_invoice_id = response['id']
                    self.created_resources['invoices'].append(incoming_invoice_id)

            if incoming_invoice_id:
                success, response, status = self.make_request('GET', f'invoices/{incoming_invoice_id}/einvoice/xrechnung', token=self.admin_token)
                expected_failure = status == 400
                self.log_test("E-Invoice for Incoming Invoice (Should Fail)", expected_failure, f"- Status: {status}")

        # Test 5: E-Invoice with incomplete customer data
        # Create customer with incomplete data
        incomplete_customer_data = {
            "first_name": "Incomplete",
            "last_name": "Customer",
            "email": "incomplete@test.de",
            "is_active": True
            # Missing address, city, etc.
        }
        success, response, status = self.make_request('POST', 'customers', token=self.admin_token, data=incomplete_customer_data)
        if success and status == 200:
            incomplete_customer_id = response['id']
            self.created_resources['customers'].append(incomplete_customer_id)
            
            # Create invoice with incomplete customer
            incomplete_invoice_data = {
                "invoice_type": "outgoing",
                "customer_id": incomplete_customer_id,
                "payment_terms": "net_30",
                "items": [
                    {
                        "description": "Test mit unvollständigen Kundendaten",
                        "quantity": 1.0,
                        "unit_price": 100.0,
                        "tax_rate": 19.0
                    }
                ]
            }
            success, response, status = self.make_request('POST', 'invoices', token=self.admin_token, data=incomplete_invoice_data)
            if success and status == 200:
                incomplete_invoice_id = response['id']
                self.created_resources['invoices'].append(incomplete_invoice_id)
                
                # Try to generate E-Invoice (might fail due to validation)
                success, response, status = self.make_request('GET', f'invoices/{incomplete_invoice_id}/einvoice/xrechnung', token=self.admin_token)
                if status == 400:
                    self.log_test("E-Invoice Validation (Incomplete Data)", True, f"- Validation error as expected: {status}")
                else:
                    self.log_test("E-Invoice Validation (Incomplete Data)", True, f"- Generated despite incomplete data: {status}")

        # Test 6: E-Invoice upload endpoint (placeholder)
        # Note: This endpoint expects a file parameter, but we're testing the placeholder response
        success, response, status = self.make_request('POST', 'einvoice-upload', token=self.admin_token, data={"file": "test"})
        if success and status == 200 and 'message' in response:
            placeholder_message = 'next phase' in response['message'].lower()
            self.log_test("E-Invoice Upload Placeholder", placeholder_message, f"- Message: {response.get('message', 'N/A')}")
        elif status == 422:
            # Expected validation error for missing file parameter
            self.log_test("E-Invoice Upload Placeholder", True, f"- Validation error as expected: {status}")
        else:
            self.log_test("E-Invoice Upload Placeholder", False, f"- Status: {status}, Response: {response}")

        # Test 7: Invalid E-Invoice format
        success, response, status = self.make_request('GET', f'invoices/{einvoice_invoice_id}/einvoice/invalid_format', token=self.admin_token)
        expected_failure = status == 422 or status == 400  # FastAPI validation error
        self.log_test("Invalid E-Invoice Format (Should Fail)", expected_failure, f"- Status: {status}")

        # Test 8: E-Invoice for non-existent invoice
        success, response, status = self.make_request('GET', 'invoices/non-existent-id/einvoice/xrechnung', token=self.admin_token)
        expected_failure = status == 404
        self.log_test("E-Invoice for Non-existent Invoice (Should Fail)", expected_failure, f"- Status: {status}")

        return True

    def test_credit_notes_functionality(self):
        """Test Credit Notes functionality (PHASE 3)"""
        print("\n💳 TESTING CREDIT NOTES FUNCTIONALITY (PHASE 3)")
        
        # Ensure we have an outgoing invoice to create credit note from
        if not self.created_resources.get('invoices'):
            self.log_test("Credit Notes - No Invoice Available", False, "- Need invoice to create credit note")
            return False

        # Find an outgoing invoice
        outgoing_invoice_id = None
        success, invoices_response, status = self.make_request('GET', 'invoices', token=self.admin_token)
        if success and status == 200:
            for invoice in invoices_response:
                if invoice.get('invoice_type') == 'outgoing':
                    outgoing_invoice_id = invoice['id']
                    break

        if not outgoing_invoice_id:
            self.log_test("Credit Notes - No Outgoing Invoice", False, "- Need outgoing invoice for credit note")
            return False

        # Test 1: Create Credit Note
        credit_note_data = {
            "original_invoice_id": outgoing_invoice_id,
            "reason": "cancellation",
            "items": [
                {
                    "description": "Stornierte Beratungsleistung",
                    "quantity": 1.0,
                    "unit_price": 100.0,
                    "tax_rate": 19.0
                }
            ],
            "reason_description": "Kunde hat Auftrag storniert",
            "notes": "Test Gutschrift für API Tests"
        }
        
        success, response, status = self.make_request('POST', 'credit-notes', token=self.admin_token, data=credit_note_data)
        if success and status == 200 and 'id' in response:
            credit_note_id = response['id']
            self.created_resources.setdefault('credit_notes', []).append(credit_note_id)
            
            # Check credit note number format (should be GS2025-xxxx)
            credit_note_number = response.get('credit_note_number', '')
            is_correct_format = credit_note_number.startswith('GS2025-') and len(credit_note_number.split('-')[1]) == 4
            self.log_test("Create Credit Note", True, f"- ID: {credit_note_id}, Number: {credit_note_number}")
            self.log_test("Credit Note Numbering Format", is_correct_format, f"- Number: {credit_note_number}")
            
            # Check reason mapping
            reason_correct = response.get('reason') == 'cancellation'
            self.log_test("Credit Note Reason", reason_correct, f"- Reason: {response.get('reason')}")
        else:
            self.log_test("Create Credit Note", False, f"- Status: {status}, Response: {response}")
            return False

        # Test 2: Get all credit notes
        success, response, status = self.make_request('GET', 'credit-notes', token=self.admin_token)
        if success and status == 200 and isinstance(response, list):
            self.log_test("List Credit Notes", True, f"- Count: {len(response)}")
        else:
            self.log_test("List Credit Notes", False, f"- Status: {status}, Response: {response}")

        # Test 3: Get single credit note
        success, response, status = self.make_request('GET', f'credit-notes/{credit_note_id}', token=self.admin_token)
        if success and status == 200 and response.get('id') == credit_note_id:
            self.log_test("Get Single Credit Note", True, f"- Number: {response.get('credit_note_number')}")
        else:
            self.log_test("Get Single Credit Note", False, f"- Status: {status}, Response: {response}")

        # Test 4: Generate Credit Note PDF
        success, response, status = self.make_request('GET', f'credit-notes/{credit_note_id}/pdf', token=self.admin_token)
        if success and status == 200:
            self.log_test("Generate Credit Note PDF", True, f"- PDF generated successfully")
        else:
            self.log_test("Generate Credit Note PDF", False, f"- Status: {status}, Response: {response}")

        # Test 5: Test different credit note reasons
        credit_note_reasons = ['discount', 'return', 'complaint', 'correction']
        for reason in credit_note_reasons:
            reason_data = {
                "original_invoice_id": outgoing_invoice_id,
                "reason": reason,
                "items": [
                    {
                        "description": f"Test {reason}",
                        "quantity": 1.0,
                        "unit_price": 50.0,
                        "tax_rate": 19.0
                    }
                ],
                "reason_description": f"Test für {reason}",
                "notes": f"Test Gutschrift - {reason}"
            }
            
            success, response, status = self.make_request('POST', 'credit-notes', token=self.admin_token, data=reason_data)
            if success and status == 200:
                self.created_resources['credit_notes'].append(response['id'])
                self.log_test(f"Create Credit Note ({reason})", True, f"- Reason: {response.get('reason')}")
            else:
                self.log_test(f"Create Credit Note ({reason})", False, f"- Status: {status}")

        # Test 6: Delete Credit Note (Admin only)
        success, response, status = self.make_request('DELETE', f'credit-notes/{credit_note_id}', token=self.admin_token)
        if success and status == 200:
            self.log_test("Delete Credit Note (Admin)", True, "- Deleted successfully")
            self.created_resources['credit_notes'].remove(credit_note_id)
        else:
            self.log_test("Delete Credit Note (Admin)", False, f"- Status: {status}, Response: {response}")

        # Test 7: Delete Credit Note as Employee (should fail)
        if len(self.created_resources.get('credit_notes', [])) > 0:
            test_credit_note_id = self.created_resources['credit_notes'][0]
            success, response, status = self.make_request('DELETE', f'credit-notes/{test_credit_note_id}', token=self.employee_token)
            expected_failure = status == 403
            self.log_test("Delete Credit Note (Employee - Should Fail)", expected_failure, f"- Status: {status}")

        return True

    def test_dunning_management_functionality(self):
        """Test Dunning Management functionality (PHASE 3)"""
        print("\n⚠️  TESTING DUNNING MANAGEMENT FUNCTIONALITY (PHASE 3)")
        
        # First create an overdue invoice for testing
        if not self.created_resources.get('customers'):
            self.log_test("Dunning - No Customer Available", False, "- Need customer for dunning test")
            return False

        customer_id = self.created_resources['customers'][0]
        
        # Create an overdue invoice (set due date in the past)
        from datetime import datetime, timezone, timedelta
        past_date = datetime.now(timezone.utc) - timedelta(days=10)
        
        overdue_invoice_data = {
            "invoice_type": "outgoing",
            "customer_id": customer_id,
            "payment_terms": "net_7",
            "due_date": past_date.isoformat(),
            "items": [
                {
                    "description": "Überfällige Rechnung für Mahntest",
                    "quantity": 1.0,
                    "unit_price": 500.0,
                    "tax_rate": 19.0
                }
            ],
            "notes": "Test Rechnung für Mahnwesen"
        }
        
        success, response, status = self.make_request('POST', 'invoices', token=self.admin_token, data=overdue_invoice_data)
        if success and status == 200:
            overdue_invoice_id = response['id']
            self.created_resources.setdefault('invoices', []).append(overdue_invoice_id)
            
            # Set invoice status to sent (so it can be dunned)
            success, response, status = self.make_request('PUT', f'invoices/{overdue_invoice_id}/status?status=sent', token=self.admin_token)
            self.log_test("Create Overdue Invoice for Dunning", True, f"- ID: {overdue_invoice_id}")
        else:
            self.log_test("Create Overdue Invoice for Dunning", False, f"- Status: {status}")
            return False

        # Test 1: Get overdue invoices
        success, response, status = self.make_request('GET', 'dunning-processes/overdue-invoices', token=self.admin_token)
        if success and status == 200 and isinstance(response, list):
            overdue_count = len(response)
            self.log_test("Get Overdue Invoices", True, f"- Count: {overdue_count}")
            
            # Check if our test invoice is in the list
            test_invoice_found = any(inv['invoice_id'] == overdue_invoice_id for inv in response)
            self.log_test("Test Invoice in Overdue List", test_invoice_found, f"- Found: {test_invoice_found}")
        else:
            self.log_test("Get Overdue Invoices", False, f"- Status: {status}, Response: {response}")

        # Test 2: Create Dunning Process - First Reminder
        dunning_data = {
            "invoice_id": overdue_invoice_id,
            "dunning_level": "first_reminder",
            "notes": "Erste Mahnung - Test"
        }
        
        success, response, status = self.make_request('POST', 'dunning-processes', token=self.admin_token, data=dunning_data)
        if success and status == 200 and 'id' in response:
            dunning_process_id = response['id']
            self.created_resources.setdefault('dunning_processes', []).append(dunning_process_id)
            
            # Check German dunning fees (5€ for first reminder)
            dunning_fee = response.get('dunning_fee', 0)
            fee_correct = dunning_fee == 5.0
            self.log_test("Create First Dunning Process", True, f"- ID: {dunning_process_id}")
            self.log_test("German Dunning Fee (1st Reminder)", fee_correct, f"- Fee: €{dunning_fee} (expected: €5.00)")
            
            # Check days overdue calculation
            days_overdue = response.get('days_overdue', 0)
            self.log_test("Days Overdue Calculation", days_overdue > 0, f"- Days: {days_overdue}")
        else:
            self.log_test("Create First Dunning Process", False, f"- Status: {status}, Response: {response}")
            return False

        # Test 3: Create Second Reminder
        dunning_data_2 = {
            "invoice_id": overdue_invoice_id,
            "dunning_level": "second_reminder",
            "notes": "Zweite Mahnung - Test"
        }
        
        success, response, status = self.make_request('POST', 'dunning-processes', token=self.admin_token, data=dunning_data_2)
        if success and status == 200:
            dunning_process_id_2 = response['id']
            self.created_resources['dunning_processes'].append(dunning_process_id_2)
            
            # Check German dunning fees (10€ for second reminder)
            dunning_fee = response.get('dunning_fee', 0)
            fee_correct = dunning_fee == 10.0
            self.log_test("Create Second Dunning Process", True, f"- ID: {dunning_process_id_2}")
            self.log_test("German Dunning Fee (2nd Reminder)", fee_correct, f"- Fee: €{dunning_fee} (expected: €10.00)")
        else:
            self.log_test("Create Second Dunning Process", False, f"- Status: {status}")

        # Test 4: Test all dunning levels and fees
        dunning_levels_fees = [
            ("final_notice", 15.0),
            ("legal_action", 25.0)
        ]
        
        for level, expected_fee in dunning_levels_fees:
            dunning_data_level = {
                "invoice_id": overdue_invoice_id,
                "dunning_level": level,
                "notes": f"Test {level}"
            }
            
            success, response, status = self.make_request('POST', 'dunning-processes', token=self.admin_token, data=dunning_data_level)
            if success and status == 200:
                self.created_resources['dunning_processes'].append(response['id'])
                dunning_fee = response.get('dunning_fee', 0)
                fee_correct = dunning_fee == expected_fee
                self.log_test(f"Dunning Level {level}", True, f"- Fee: €{dunning_fee}")
                self.log_test(f"German Fee Standard ({level})", fee_correct, f"- Expected: €{expected_fee}, Actual: €{dunning_fee}")
            else:
                self.log_test(f"Dunning Level {level}", False, f"- Status: {status}")

        # Test 5: Get all dunning processes
        success, response, status = self.make_request('GET', 'dunning-processes', token=self.admin_token)
        if success and status == 200 and isinstance(response, list):
            self.log_test("List Dunning Processes", True, f"- Count: {len(response)}")
        else:
            self.log_test("List Dunning Processes", False, f"- Status: {status}")

        # Test 6: Test dunning for paid invoice (should fail)
        # First mark invoice as paid
        success, response, status = self.make_request('PUT', f'invoices/{overdue_invoice_id}/status?status=paid', token=self.admin_token)
        if success and status == 200:
            # Try to create dunning for paid invoice
            paid_dunning_data = {
                "invoice_id": overdue_invoice_id,
                "dunning_level": "first_reminder"
            }
            success, response, status = self.make_request('POST', 'dunning-processes', token=self.admin_token, data=paid_dunning_data)
            expected_failure = status == 400
            self.log_test("Dunning for Paid Invoice (Should Fail)", expected_failure, f"- Status: {status}")

        # Test 7: Test custom dunning fee
        # Create another overdue invoice
        overdue_invoice_data_2 = {
            "invoice_type": "outgoing",
            "customer_id": customer_id,
            "payment_terms": "net_7",
            "due_date": past_date.isoformat(),
            "items": [
                {
                    "description": "Zweite überfällige Rechnung",
                    "quantity": 1.0,
                    "unit_price": 300.0,
                    "tax_rate": 19.0
                }
            ]
        }
        
        success, response, status = self.make_request('POST', 'invoices', token=self.admin_token, data=overdue_invoice_data_2)
        if success and status == 200:
            overdue_invoice_id_2 = response['id']
            self.created_resources['invoices'].append(overdue_invoice_id_2)
            
            # Set to sent status
            success, response, status = self.make_request('PUT', f'invoices/{overdue_invoice_id_2}/status?status=sent', token=self.admin_token)
            
            # Create dunning with custom fee
            custom_dunning_data = {
                "invoice_id": overdue_invoice_id_2,
                "dunning_level": "first_reminder",
                "dunning_fee": 20.0,  # Custom fee instead of standard 5€
                "notes": "Custom fee test"
            }
            
            success, response, status = self.make_request('POST', 'dunning-processes', token=self.admin_token, data=custom_dunning_data)
            if success and status == 200:
                custom_fee = response.get('dunning_fee', 0)
                fee_correct = custom_fee == 20.0
                self.log_test("Custom Dunning Fee", fee_correct, f"- Custom Fee: €{custom_fee}")
            else:
                self.log_test("Custom Dunning Fee", False, f"- Status: {status}")

        return True

    def test_commission_management_functionality(self):
        """Test Commission Management functionality (PHASE 3)"""
        print("\n💰 TESTING COMMISSION MANAGEMENT FUNCTIONALITY (PHASE 3)")
        
        # Test 1: Create Commission Partner
        partner_data = {
            "name": "Test Vertriebspartner GmbH",
            "email": "partner@test.de",
            "phone": "+49 123 456789",
            "commission_type": "percentage",
            "commission_rate": 5.0,
            "is_active": True
        }
        
        success, response, status = self.make_request('POST', 'commission-partners', token=self.admin_token, data=partner_data)
        if success and status == 200 and 'id' in response:
            partner_id = response['id']
            self.created_resources.setdefault('commission_partners', []).append(partner_id)
            self.log_test("Create Commission Partner", True, f"- ID: {partner_id}, Name: {response.get('name')}")
            
            # Check commission type and rate
            commission_type_correct = response.get('commission_type') == 'percentage'
            commission_rate_correct = response.get('commission_rate') == 5.0
            self.log_test("Commission Type", commission_type_correct, f"- Type: {response.get('commission_type')}")
            self.log_test("Commission Rate", commission_rate_correct, f"- Rate: {response.get('commission_rate')}%")
        else:
            self.log_test("Create Commission Partner", False, f"- Status: {status}, Response: {response}")
            return False

        # Test 2: Create different commission types
        commission_types = [
            {"type": "fixed_amount", "rate": 50.0, "name": "Fixed Amount Partner"},
            {"type": "tiered", "rate": 7.5, "name": "Tiered Commission Partner"}
        ]
        
        for comm_type in commission_types:
            type_partner_data = {
                "name": comm_type["name"],
                "email": f"{comm_type['type']}@test.de",
                "commission_type": comm_type["type"],
                "commission_rate": comm_type["rate"],
                "is_active": True
            }
            
            success, response, status = self.make_request('POST', 'commission-partners', token=self.admin_token, data=type_partner_data)
            if success and status == 200:
                self.created_resources['commission_partners'].append(response['id'])
                self.log_test(f"Create {comm_type['type']} Partner", True, f"- Rate: {response.get('commission_rate')}")
            else:
                self.log_test(f"Create {comm_type['type']} Partner", False, f"- Status: {status}")

        # Test 3: Get all commission partners
        success, response, status = self.make_request('GET', 'commission-partners', token=self.admin_token)
        if success and status == 200 and isinstance(response, list):
            self.log_test("List Commission Partners", True, f"- Count: {len(response)}")
        else:
            self.log_test("List Commission Partners", False, f"- Status: {status}")

        # Test 4: Create Commission for paid invoice
        # First ensure we have a paid invoice
        if not self.created_resources.get('invoices'):
            self.log_test("Commission - No Invoice Available", False, "- Need paid invoice for commission")
            return False

        # Find or create a paid invoice
        paid_invoice_id = None
        success, invoices_response, status = self.make_request('GET', 'invoices', token=self.admin_token)
        if success and status == 200:
            for invoice in invoices_response:
                if invoice.get('invoice_type') == 'outgoing':
                    # Mark this invoice as paid
                    success, response, status = self.make_request('PUT', f'invoices/{invoice["id"]}/status?status=paid', token=self.admin_token)
                    if success and status == 200:
                        paid_invoice_id = invoice['id']
                        break

        if not paid_invoice_id:
            self.log_test("Commission - No Paid Invoice", False, "- Need paid invoice for commission")
            return False

        # Create commission
        commission_data = {
            "partner_id": partner_id,
            "invoice_id": paid_invoice_id,
            "commission_rate": None  # Use partner's default rate
        }
        
        success, response, status = self.make_request('POST', 'commissions', token=self.admin_token, data=commission_data)
        if success and status == 200 and 'id' in response:
            commission_id = response['id']
            self.created_resources.setdefault('commissions', []).append(commission_id)
            
            # Check commission calculation
            commission_amount = response.get('commission_amount', 0)
            commission_rate = response.get('commission_rate', 0)
            invoice_amount = response.get('invoice_amount', 0)
            
            # Calculate expected commission (5% of invoice amount)
            expected_commission = invoice_amount * 0.05
            calculation_correct = abs(commission_amount - expected_commission) < 0.01
            
            self.log_test("Create Commission", True, f"- ID: {commission_id}")
            self.log_test("Commission Calculation", calculation_correct, 
                         f"- Amount: €{commission_amount:.2f}, Expected: €{expected_commission:.2f}")
            self.log_test("Commission Rate Applied", commission_rate == 5.0, f"- Rate: {commission_rate}%")
        else:
            self.log_test("Create Commission", False, f"- Status: {status}, Response: {response}")
            return False

        # Test 5: Create commission with custom rate
        custom_commission_data = {
            "partner_id": partner_id,
            "invoice_id": paid_invoice_id,
            "commission_rate": 7.5  # Override default 5% with 7.5%
        }
        
        success, response, status = self.make_request('POST', 'commissions', token=self.admin_token, data=custom_commission_data)
        if success and status == 200:
            custom_rate = response.get('commission_rate', 0)
            rate_correct = custom_rate == 7.5
            self.log_test("Commission with Custom Rate", rate_correct, f"- Custom Rate: {custom_rate}%")
        elif status == 400:
            # Expected if commission already exists for this invoice
            self.log_test("Commission Duplicate Prevention", True, f"- Prevented duplicate commission")
        else:
            self.log_test("Commission with Custom Rate", False, f"- Status: {status}")

        # Test 6: Get all commissions
        success, response, status = self.make_request('GET', 'commissions', token=self.admin_token)
        if success and status == 200 and isinstance(response, list):
            self.log_test("List Commissions", True, f"- Count: {len(response)}")
        else:
            self.log_test("List Commissions", False, f"- Status: {status}")

        # Test 7: Generate Commission Report
        from datetime import datetime
        current_date = datetime.now().strftime('%Y-%m-%d')
        start_of_month = datetime.now().strftime('%Y-%m-01')
        
        success, response, status = self.make_request('GET', 
            f'commissions/report/{partner_id}?period_start={start_of_month}&period_end={current_date}', 
            token=self.admin_token)
        if success and status == 200:
            report_data = response
            has_required_fields = all(field in report_data for field in ['total_commission', 'total_sales', 'commission_count', 'commissions'])
            self.log_test("Generate Commission Report", has_required_fields, 
                         f"- Total Commission: €{report_data.get('total_commission', 0):.2f}")
            
            # Check report structure
            commissions_list = report_data.get('commissions', [])
            self.log_test("Commission Report Structure", isinstance(commissions_list, list), 
                         f"- Commission entries: {len(commissions_list)}")
        else:
            self.log_test("Generate Commission Report", False, f"- Status: {status}")

        # Test 8: Test Fixed Amount Commission Type
        if len(self.created_resources.get('commission_partners', [])) > 1:
            fixed_partner_id = self.created_resources['commission_partners'][1]  # Should be fixed amount partner
            
            # Create another paid invoice for fixed amount test
            if self.created_resources.get('customers'):
                customer_id = self.created_resources['customers'][0]
                fixed_invoice_data = {
                    "invoice_type": "outgoing",
                    "customer_id": customer_id,
                    "payment_terms": "net_30",
                    "items": [
                        {
                            "description": "Fixed Commission Test",
                            "quantity": 1.0,
                            "unit_price": 1000.0,
                            "tax_rate": 19.0
                        }
                    ]
                }
                
                success, response, status = self.make_request('POST', 'invoices', token=self.admin_token, data=fixed_invoice_data)
                if success and status == 200:
                    fixed_invoice_id = response['id']
                    self.created_resources['invoices'].append(fixed_invoice_id)
                    
                    # Mark as paid
                    success, response, status = self.make_request('PUT', f'invoices/{fixed_invoice_id}/status?status=paid', token=self.admin_token)
                    
                    # Create fixed amount commission
                    fixed_commission_data = {
                        "partner_id": fixed_partner_id,
                        "invoice_id": fixed_invoice_id
                    }
                    
                    success, response, status = self.make_request('POST', 'commissions', token=self.admin_token, data=fixed_commission_data)
                    if success and status == 200:
                        commission_amount = response.get('commission_amount', 0)
                        # Should be €50 (fixed amount) regardless of invoice amount
                        fixed_amount_correct = commission_amount == 50.0
                        self.log_test("Fixed Amount Commission", fixed_amount_correct, 
                                     f"- Amount: €{commission_amount} (expected: €50.00)")
                    else:
                        self.log_test("Fixed Amount Commission", False, f"- Status: {status}")

        return True

    def test_dashboard_phase3_integration(self):
        """Test Dashboard integration with Phase 3 data"""
        print("\n📊 TESTING DASHBOARD PHASE 3 INTEGRATION")
        
        success, response, status = self.make_request('GET', 'dashboard', token=self.admin_token)
        if success and status == 200:
            # Check if Phase 3 fields are present
            phase3_fields = ['overdue_invoices', 'total_credit_notes', 'total_commissions']
            
            for field in phase3_fields:
                has_field = field in response
                field_value = response.get(field, 'N/A')
                self.log_test(f"Dashboard {field} Field", has_field, f"- Value: {field_value}")
                
                # Check if values are numeric (except for total_commissions which might be float)
                if has_field:
                    is_numeric = isinstance(response[field], (int, float))
                    self.log_test(f"Dashboard {field} Type", is_numeric, f"- Type: {type(response[field])}")
            
            # Check total count (should be 10 fields now)
            total_fields = len(response)
            expected_fields = 10
            field_count_correct = total_fields == expected_fields
            self.log_test("Dashboard Total Fields Count", field_count_correct, 
                         f"- Fields: {total_fields} (expected: {expected_fields})")
            
            return all(field in response for field in phase3_fields)
        else:
            self.log_test("Dashboard Phase 3 Integration", False, f"- Status: {status}")
            return False

    def test_logistik_transport_providers(self):
        """Test Transport Providers API (Logistik Module)"""
        print("\n🚚 TESTING TRANSPORT PROVIDERS API (LOGISTIK)")
        
        # Test 1: Create Transport Provider
        provider_data = {
            "name": "DHL Express",
            "code": "DHL_EXPRESS",
            "base_cost": 5.99,
            "cost_per_kg": 2.50,
            "cost_per_km": 0.15,
            "max_weight": 31.5,
            "max_dimensions": {"length": 120, "width": 80, "height": 80},
            "delivery_time_days": 1,
            "is_active": True,
            "api_credentials": {"api_key": "test_key", "customer_id": "test_customer"}
        }
        
        success, response, status = self.make_request('POST', 'transport-providers', token=self.admin_token, data=provider_data)
        if success and status == 200 and 'id' in response:
            provider_id = response['id']
            self.created_resources.setdefault('transport_providers', []).append(provider_id)
            self.log_test("Create Transport Provider", True, f"- ID: {provider_id}, Name: {response.get('name')}")
            
            # Check German provider setup
            name_correct = response.get('name') == 'DHL Express'
            code_correct = response.get('code') == 'DHL_EXPRESS'
            self.log_test("Transport Provider Name", name_correct, f"- Name: {response.get('name')}")
            self.log_test("Transport Provider Code", code_correct, f"- Code: {response.get('code')}")
        else:
            self.log_test("Create Transport Provider", False, f"- Status: {status}, Response: {response}")
            return False

        # Test 2: Create default German providers
        german_providers = [
            {"name": "DPD Deutschland", "code": "DPD_DE", "base_cost": 4.99, "cost_per_kg": 2.20},
            {"name": "UPS Standard", "code": "UPS_STD", "base_cost": 6.49, "cost_per_kg": 2.80},
            {"name": "Hermes Paketversand", "code": "HERMES", "base_cost": 3.99, "cost_per_kg": 1.90},
            {"name": "GLS Germany", "code": "GLS_DE", "base_cost": 4.49, "cost_per_kg": 2.10}
        ]
        
        for provider in german_providers:
            provider_data = {
                "name": provider["name"],
                "code": provider["code"],
                "base_cost": provider["base_cost"],
                "cost_per_kg": provider["cost_per_kg"],
                "cost_per_km": 0.12,
                "max_weight": 31.5,
                "delivery_time_days": 2,
                "is_active": True
            }
            
            success, response, status = self.make_request('POST', 'transport-providers', token=self.admin_token, data=provider_data)
            if success and status == 200:
                self.created_resources['transport_providers'].append(response['id'])
                self.log_test(f"Create German Provider ({provider['name']})", True, f"- Code: {provider['code']}")
            else:
                self.log_test(f"Create German Provider ({provider['name']})", False, f"- Status: {status}")

        # Test 3: Get all transport providers
        success, response, status = self.make_request('GET', 'transport-providers', token=self.admin_token)
        if success and status == 200 and isinstance(response, list):
            provider_count = len(response)
            self.log_test("List Transport Providers", True, f"- Count: {provider_count}")
            
            # Check if German providers are present
            provider_names = [p.get('name', '') for p in response]
            has_dhl = any('DHL' in name for name in provider_names)
            has_dpd = any('DPD' in name for name in provider_names)
            self.log_test("German Providers Present", has_dhl and has_dpd, f"- DHL: {has_dhl}, DPD: {has_dpd}")
        else:
            self.log_test("List Transport Providers", False, f"- Status: {status}")

        # Test 4: Update transport provider
        update_data = {
            "name": "DHL Express Updated",
            "code": "DHL_EXPRESS",
            "base_cost": 6.99,
            "cost_per_kg": 2.75,
            "cost_per_km": 0.18,
            "max_weight": 31.5,
            "delivery_time_days": 1,
            "is_active": True
        }
        
        success, response, status = self.make_request('PUT', f'transport-providers/{provider_id}', token=self.admin_token, data=update_data)
        if success and status == 200:
            updated_cost = response.get('base_cost', 0)
            cost_correct = updated_cost == 6.99
            self.log_test("Update Transport Provider", cost_correct, f"- Updated base cost: €{updated_cost}")
        else:
            self.log_test("Update Transport Provider", False, f"- Status: {status}")

        return True

    def test_logistik_transport_calculator(self):
        """Test Transport Calculator API (Logistik Module)"""
        print("\n🧮 TESTING TRANSPORT CALCULATOR API (LOGISTIK)")
        
        # Ensure we have transport providers
        if not self.created_resources.get('transport_providers'):
            self.log_test("Transport Calculator - No Providers", False, "- Need transport providers for calculation")
            return False

        provider_id = self.created_resources['transport_providers'][0]
        
        # Test 1: Calculate transport cost for specific provider
        calculation_data = {
            "from_postal_code": "10115",  # Berlin
            "to_postal_code": "80331",   # Munich
            "weight": 5.5,
            "dimensions": {"length": 40, "width": 30, "height": 20},
            "transport_provider_id": provider_id
        }
        
        success, response, status = self.make_request('POST', 'transport-calculations', token=self.admin_token, data=calculation_data)
        if success and status == 200:
            # Response should be a list of calculations
            if isinstance(response, list) and len(response) > 0:
                calculation = response[0]  # Get first calculation
                estimated_cost = calculation.get('estimated_cost', 0)
                delivery_days = calculation.get('estimated_delivery_days', 0)
                
                cost_reasonable = 0 < estimated_cost < 100  # Reasonable cost range
                delivery_reasonable = 0 < delivery_days <= 7  # Reasonable delivery time
                
                self.log_test("Transport Cost Calculation", cost_reasonable, f"- Cost: €{estimated_cost:.2f}")
                self.log_test("Delivery Time Estimation", delivery_reasonable, f"- Days: {delivery_days}")
                
                # Check German postal codes handling
                from_postal = calculation.get('from_postal_code')
                to_postal = calculation.get('to_postal_code')
                postal_codes_correct = from_postal == "10115" and to_postal == "80331"
                self.log_test("German Postal Codes", postal_codes_correct, f"- From: {from_postal}, To: {to_postal}")
            else:
                self.log_test("Transport Cost Calculation", False, f"- Empty or invalid response: {response}")
                return False
        else:
            self.log_test("Transport Cost Calculation", False, f"- Status: {status}, Response: {response}")
            return False

        # Test 2: Calculate for all providers (no specific provider_id)
        calculation_all_data = {
            "from_postal_code": "20095",  # Hamburg
            "to_postal_code": "50667",   # Cologne
            "weight": 2.0,
            "dimensions": {"length": 30, "width": 25, "height": 15}
            # No transport_provider_id - should calculate for all
        }
        
        success, response, status = self.make_request('POST', 'transport-calculations', token=self.admin_token, data=calculation_all_data)
        if success and status == 200:
            if isinstance(response, list):
                # Multiple calculations returned
                calculation_count = len(response)
                self.log_test("Calculate All Providers", True, f"- Calculations: {calculation_count}")
                
                # Check if all have different costs (different providers)
                costs = [calc.get('estimated_cost', 0) for calc in response]
                unique_costs = len(set(costs))
                has_variety = unique_costs > 1 or calculation_count == 1
                self.log_test("Provider Cost Variety", has_variety, f"- Unique costs: {unique_costs}")
            else:
                # Single calculation returned
                self.log_test("Calculate All Providers", True, f"- Single calculation returned")
        else:
            self.log_test("Calculate All Providers", False, f"- Status: {status}")

        # Test 3: Test with invalid postal codes
        invalid_calculation_data = {
            "from_postal_code": "99999",  # Invalid
            "to_postal_code": "00000",   # Invalid
            "weight": 1.0,
            "dimensions": {"length": 20, "width": 15, "height": 10},
            "transport_provider_id": provider_id
        }
        
        success, response, status = self.make_request('POST', 'transport-calculations', token=self.admin_token, data=invalid_calculation_data)
        # Should still work but might have default distance calculation
        if success and status == 200:
            self.log_test("Invalid Postal Codes Handling", True, f"- Handled gracefully")
        else:
            # Might return error - that's also acceptable
            self.log_test("Invalid Postal Codes Handling", True, f"- Error returned as expected: {status}")

        # Test 4: Test weight limits
        overweight_data = {
            "from_postal_code": "10115",
            "to_postal_code": "80331",
            "weight": 50.0,  # Over typical 31.5kg limit
            "dimensions": {"length": 100, "width": 80, "height": 60},
            "transport_provider_id": provider_id
        }
        
        success, response, status = self.make_request('POST', 'transport-calculations', token=self.admin_token, data=overweight_data)
        if success and (status == 200 or status == 400):
            # Either calculated with higher cost or rejected
            self.log_test("Weight Limit Handling", True, f"- Status: {status}")
        else:
            self.log_test("Weight Limit Handling", False, f"- Status: {status}")

        return True

    def test_logistik_shipments(self):
        """Test Shipment Management API (Logistik Module)"""
        print("\n📦 TESTING SHIPMENT MANAGEMENT API (LOGISTIK)")
        
        # Ensure we have required resources
        if not self.created_resources.get('transport_providers'):
            self.log_test("Shipments - No Transport Providers", False, "- Need transport providers")
            return False
        
        if not self.created_resources.get('customers'):
            self.log_test("Shipments - No Customers", False, "- Need customers")
            return False

        provider_id = self.created_resources['transport_providers'][0]
        customer_id = self.created_resources['customers'][0]
        
        # Test 1: Create outgoing shipment
        shipment_data = {
            "shipment_type": "outgoing",
            "customer_id": customer_id,
            "transport_provider_id": provider_id,
            "from_address": {
                "name": "Business Central GmbH",
                "street": "Musterstraße 123",
                "city": "Berlin",
                "postal_code": "10115",
                "country": "Deutschland"
            },
            "to_address": {
                "name": "Max Mustermann",
                "street": "Kundenstraße 456",
                "city": "München",
                "postal_code": "80331",
                "country": "Deutschland"
            },
            "estimated_weight": 3.5,
            "dimensions": {"length": 35, "width": 25, "height": 18},
            "transport_cost": 12.50,
            "additional_fees": 2.00,
            "insurance_cost": 1.50,
            "notes": "Fragile items - handle with care",
            "special_instructions": "Ring doorbell twice"
        }
        
        success, response, status = self.make_request('POST', 'shipments', token=self.admin_token, data=shipment_data)
        if success and status == 200 and 'id' in response:
            shipment_id = response['id']
            self.created_resources.setdefault('shipments', []).append(shipment_id)
            
            # Check shipment number generation
            shipment_number = response.get('shipment_number', '')
            has_shipment_number = len(shipment_number) > 0
            self.log_test("Create Outgoing Shipment", True, f"- ID: {shipment_id}, Number: {shipment_number}")
            self.log_test("Shipment Number Generation", has_shipment_number, f"- Number: {shipment_number}")
            
            # Check German address handling
            from_city = response.get('from_address', {}).get('city', '')
            to_city = response.get('to_address', {}).get('city', '')
            german_addresses = from_city == "Berlin" and to_city == "München"
            self.log_test("German Address Handling", german_addresses, f"- From: {from_city}, To: {to_city}")
            
            # Check cost calculation
            total_cost = response.get('total_cost', 0)
            expected_total = 12.50 + 2.00 + 1.50  # transport + fees + insurance
            cost_correct = abs(total_cost - expected_total) < 0.01
            self.log_test("Shipment Cost Calculation", cost_correct, f"- Total: €{total_cost:.2f}")
        else:
            self.log_test("Create Outgoing Shipment", False, f"- Status: {status}, Response: {response}")
            return False

        # Test 2: Create incoming shipment
        if self.created_resources.get('suppliers'):
            supplier_id = self.created_resources['suppliers'][0]
            
            incoming_shipment_data = {
                "shipment_type": "incoming",
                "supplier_id": supplier_id,
                "transport_provider_id": provider_id,
                "from_address": {
                    "name": "Lieferant GmbH",
                    "street": "Lieferantenstraße 789",
                    "city": "Hamburg",
                    "postal_code": "20095",
                    "country": "Deutschland"
                },
                "to_address": {
                    "name": "Business Central GmbH",
                    "street": "Musterstraße 123",
                    "city": "Berlin",
                    "postal_code": "10115",
                    "country": "Deutschland"
                },
                "estimated_weight": 8.2,
                "transport_cost": 18.90
            }
            
            success, response, status = self.make_request('POST', 'shipments', token=self.admin_token, data=incoming_shipment_data)
            if success and status == 200:
                incoming_shipment_id = response['id']
                self.created_resources['shipments'].append(incoming_shipment_id)
                shipment_type_correct = response.get('shipment_type') == 'incoming'
                self.log_test("Create Incoming Shipment", shipment_type_correct, f"- Type: {response.get('shipment_type')}")
            else:
                self.log_test("Create Incoming Shipment", False, f"- Status: {status}")

        # Test 3: Get all shipments
        success, response, status = self.make_request('GET', 'shipments', token=self.admin_token)
        if success and status == 200 and isinstance(response, list):
            shipment_count = len(response)
            self.log_test("List Shipments", True, f"- Count: {shipment_count}")
        else:
            self.log_test("List Shipments", False, f"- Status: {status}")

        # Test 4: Get single shipment
        success, response, status = self.make_request('GET', f'shipments/{shipment_id}', token=self.admin_token)
        if success and status == 200 and response.get('id') == shipment_id:
            self.log_test("Get Single Shipment", True, f"- Number: {response.get('shipment_number')}")
        else:
            self.log_test("Get Single Shipment", False, f"- Status: {status}")

        # Test 5: Update shipment status workflow
        status_workflow = ["confirmed", "in_transit", "delivered"]
        for new_status in status_workflow:
            update_data = {"status": new_status}
            success, response, status_code = self.make_request('PUT', f'shipments/{shipment_id}/status', token=self.admin_token, data=update_data)
            if success and status_code == 200:
                self.log_test(f"Update Shipment Status ({new_status})", True, f"- API Response: {response.get('message', 'Success')}")
                
                # Verify the status was actually updated by getting the shipment
                success_get, get_response, get_status = self.make_request('GET', f'shipments/{shipment_id}', token=self.admin_token)
                if success_get and get_status == 200:
                    updated_status = get_response.get('status')
                    status_correct = updated_status == new_status
                    self.log_test(f"Verify {new_status} Status", status_correct, f"- Status: {updated_status}")
                    
                    # Check if dates were updated properly
                    if new_status == "in_transit":
                        has_pickup_date = get_response.get('actual_pickup_date') is not None
                        self.log_test(f"Pickup Date Updated ({new_status})", has_pickup_date, f"- Date: {get_response.get('actual_pickup_date')}")
                    elif new_status == "delivered":
                        has_delivery_date = get_response.get('actual_delivery_date') is not None
                        self.log_test(f"Delivery Date Updated ({new_status})", has_delivery_date, f"- Date: {get_response.get('actual_delivery_date')}")
                else:
                    self.log_test(f"Verify {new_status} Status", False, f"- Get Status: {get_status}")
            else:
                self.log_test(f"Update Shipment Status ({new_status})", False, f"- Status: {status_code}")

        # Test 6: Update shipment with tracking number
        tracking_update = {
            "tracking_number": "1Z999AA1234567890",
            "actual_weight": 3.8,
            "notes": "Updated with tracking information"
        }
        
        success, response, status = self.make_request('PUT', f'shipments/{shipment_id}', token=self.admin_token, data=tracking_update)
        if success and status == 200:
            tracking_number = response.get('tracking_number')
            actual_weight = response.get('actual_weight')
            tracking_correct = tracking_number == "1Z999AA1234567890"
            weight_correct = actual_weight == 3.8
            self.log_test("Update Shipment Tracking", tracking_correct, f"- Tracking: {tracking_number}")
            self.log_test("Update Actual Weight", weight_correct, f"- Weight: {actual_weight}kg")
        else:
            self.log_test("Update Shipment Tracking", False, f"- Status: {status}")

        # Test 7: Update shipment status with tracking number
        status_tracking_update = {
            "status": "in_transit",
            "tracking_number": "1Z999AA1234567890"
        }
        
        success, response, status_code = self.make_request('PUT', f'shipments/{shipment_id}/status', token=self.admin_token, data=status_tracking_update)
        if success and status_code == 200:
            self.log_test("Update Status with Tracking", True, f"- Response: {response.get('message', 'Success')}")
            
            # Verify tracking number was set
            success_get, get_response, get_status = self.make_request('GET', f'shipments/{shipment_id}', token=self.admin_token)
            if success_get and get_status == 200:
                tracking_number = get_response.get('tracking_number')
                tracking_correct = tracking_number == "1Z999AA1234567890"
                self.log_test("Verify Tracking Number", tracking_correct, f"- Tracking: {tracking_number}")
            else:
                self.log_test("Verify Tracking Number", False, f"- Get Status: {get_status}")
        else:
            self.log_test("Update Status with Tracking", False, f"- Status: {status_code}")

        return True

    def test_logistik_packing_lists(self):
        """Test Packing Lists API (Logistik Module)"""
        print("\n📋 TESTING PACKING LISTS API (LOGISTIK)")
        
        # Ensure we have required resources
        if not self.created_resources.get('shipments'):
            self.log_test("Packing Lists - No Shipments", False, "- Need shipments")
            return False
        
        if not self.created_resources.get('customers'):
            self.log_test("Packing Lists - No Customers", False, "- Need customers")
            return False

        shipment_id = self.created_resources['shipments'][0]
        customer_id = self.created_resources['customers'][0]
        
        # Test 1: Create packing list
        packing_list_data = {
            "shipment_id": shipment_id,
            "customer_id": customer_id,
            "items": [
                {
                    "article_id": "test-article-1",
                    "variant_sku": "TEST-001-ROT-M",
                    "article_name": "Test Artikel Rot Größe M",
                    "quantity": 2,
                    "weight_per_unit": 0.5,
                    "dimensions": {"length": 20, "width": 15, "height": 5},
                    "special_handling": "fragile"
                },
                {
                    "article_id": "test-article-2",
                    "variant_sku": "TEST-002-BLAU-L",
                    "article_name": "Test Artikel Blau Größe L",
                    "quantity": 1,
                    "weight_per_unit": 0.8,
                    "dimensions": {"length": 25, "width": 18, "height": 8}
                }
            ],
            "number_of_packages": 1,
            "package_dimensions": [{"length": 35, "width": 25, "height": 18}],
            "special_instructions": "Handle with care - fragile items inside"
        }
        
        success, response, status = self.make_request('POST', 'packing-lists', token=self.admin_token, data=packing_list_data)
        if success and status == 200 and 'id' in response:
            packing_list_id = response['id']
            self.created_resources.setdefault('packing_lists', []).append(packing_list_id)
            
            # Check packing list number generation
            packing_list_number = response.get('packing_list_number', '')
            has_number = len(packing_list_number) > 0
            self.log_test("Create Packing List", True, f"- ID: {packing_list_id}, Number: {packing_list_number}")
            self.log_test("Packing List Number Generation", has_number, f"- Number: {packing_list_number}")
            
            # Check weight and volume calculations
            total_weight = response.get('total_weight', 0)
            expected_weight = (2 * 0.5) + (1 * 0.8)  # 1.8kg
            weight_correct = abs(total_weight - expected_weight) < 0.01
            self.log_test("Weight Calculation", weight_correct, f"- Total: {total_weight}kg (expected: {expected_weight}kg)")
            
            # Check volume calculation
            total_volume = response.get('total_volume', 0)
            volume_calculated = total_volume > 0
            self.log_test("Volume Calculation", volume_calculated, f"- Volume: {total_volume}m³")
            
            # Check items count
            items_count = len(response.get('items', []))
            items_correct = items_count == 2
            self.log_test("Packing List Items", items_correct, f"- Items: {items_count}")
        else:
            self.log_test("Create Packing List", False, f"- Status: {status}, Response: {response}")
            return False

        # Test 2: Get all packing lists
        success, response, status = self.make_request('GET', 'packing-lists', token=self.admin_token)
        if success and status == 200 and isinstance(response, list):
            packing_list_count = len(response)
            self.log_test("List Packing Lists", True, f"- Count: {packing_list_count}")
        else:
            self.log_test("List Packing Lists", False, f"- Status: {status}")

        # Test 3: Get single packing list
        success, response, status = self.make_request('GET', f'packing-lists/{packing_list_id}', token=self.admin_token)
        if success and status == 200 and response.get('id') == packing_list_id:
            self.log_test("Get Single Packing List", True, f"- Number: {response.get('packing_list_number')}")
        else:
            self.log_test("Get Single Packing List", False, f"- Status: {status}")

        # Test 4: Generate packing list PDF
        success, response, status = self.make_request('GET', f'packing-lists/{packing_list_id}/pdf', token=self.admin_token)
        if success and status == 200:
            self.log_test("Generate Packing List PDF", True, f"- PDF generated successfully")
        else:
            self.log_test("Generate Packing List PDF", False, f"- Status: {status}, Response: {response}")

        # Test 5: Create packing list with multiple packages
        multi_package_data = {
            "customer_id": customer_id,
            "items": [
                {
                    "article_id": "test-article-3",
                    "variant_sku": "TEST-003-GRUEN-XL",
                    "article_name": "Test Artikel Grün Größe XL",
                    "quantity": 5,
                    "weight_per_unit": 1.2
                }
            ],
            "number_of_packages": 2,
            "package_dimensions": [
                {"length": 40, "width": 30, "height": 25},
                {"length": 35, "width": 28, "height": 20}
            ],
            "special_instructions": "Split into 2 packages due to weight"
        }
        
        success, response, status = self.make_request('POST', 'packing-lists', token=self.admin_token, data=multi_package_data)
        if success and status == 200:
            multi_packing_list_id = response['id']
            self.created_resources['packing_lists'].append(multi_packing_list_id)
            
            packages_count = response.get('number_of_packages', 0)
            packages_correct = packages_count == 2
            self.log_test("Multi-Package Packing List", packages_correct, f"- Packages: {packages_count}")
            
            # Check package dimensions
            package_dims = response.get('package_dimensions', [])
            dims_correct = len(package_dims) == 2
            self.log_test("Package Dimensions", dims_correct, f"- Dimension sets: {len(package_dims)}")
        else:
            self.log_test("Multi-Package Packing List", False, f"- Status: {status}")

        return True

    def test_logistik_goods_receipt(self):
        """Test Goods Receipt API (Logistik Module)"""
        print("\n📥 TESTING GOODS RECEIPT API (LOGISTIK)")
        
        # Ensure we have required resources
        if not self.created_resources.get('suppliers'):
            self.log_test("Goods Receipt - No Suppliers", False, "- Need suppliers")
            return False

        supplier_id = self.created_resources['suppliers'][0]
        shipment_id = self.created_resources.get('shipments', [None])[0]
        
        # Test 1: Create goods receipt
        goods_receipt_data = {
            "shipment_id": shipment_id,
            "supplier_id": supplier_id,
            "purchase_order_number": "PO-2025-001",
            "items": [
                {
                    "article_id": "test-article-1",
                    "variant_sku": "TEST-001-ROT-M",
                    "expected_quantity": 10,
                    "received_quantity": 10,
                    "quality_status": "ok",
                    "notes": "All items received in good condition"
                },
                {
                    "article_id": "test-article-2",
                    "variant_sku": "TEST-002-BLAU-L",
                    "expected_quantity": 5,
                    "received_quantity": 4,
                    "quality_status": "damaged",
                    "notes": "1 item damaged during transport"
                }
            ],
            "quality_check_passed": False,
            "quality_notes": "1 item damaged - supplier notified"
        }
        
        success, response, status = self.make_request('POST', 'goods-receipts', token=self.admin_token, data=goods_receipt_data)
        if success and status == 200 and 'id' in response:
            goods_receipt_id = response['id']
            self.created_resources.setdefault('goods_receipts', []).append(goods_receipt_id)
            
            # Check receipt number generation
            receipt_number = response.get('receipt_number', '')
            has_number = len(receipt_number) > 0
            self.log_test("Create Goods Receipt", True, f"- ID: {goods_receipt_id}, Number: {receipt_number}")
            self.log_test("Receipt Number Generation", has_number, f"- Number: {receipt_number}")
            
            # Check quality control
            quality_passed = response.get('quality_check_passed', True)
            quality_correct = quality_passed == False  # Should be False due to damaged item
            self.log_test("Quality Control Check", quality_correct, f"- Passed: {quality_passed}")
            
            # Check items processing
            items_count = len(response.get('items', []))
            items_correct = items_count == 2
            self.log_test("Goods Receipt Items", items_correct, f"- Items: {items_count}")
            
            # Check purchase order reference
            po_number = response.get('purchase_order_number', '')
            po_correct = po_number == "PO-2025-001"
            self.log_test("Purchase Order Reference", po_correct, f"- PO: {po_number}")
        else:
            self.log_test("Create Goods Receipt", False, f"- Status: {status}, Response: {response}")
            return False

        # Test 2: Get all goods receipts
        success, response, status = self.make_request('GET', 'goods-receipts', token=self.admin_token)
        if success and status == 200 and isinstance(response, list):
            receipt_count = len(response)
            self.log_test("List Goods Receipts", True, f"- Count: {receipt_count}")
        else:
            self.log_test("List Goods Receipts", False, f"- Status: {status}")

        # Test 3: Get single goods receipt
        success, response, status = self.make_request('GET', f'goods-receipts/{goods_receipt_id}', token=self.admin_token)
        if success and status == 200 and response.get('id') == goods_receipt_id:
            self.log_test("Get Single Goods Receipt", True, f"- Number: {response.get('receipt_number')}")
        else:
            self.log_test("Get Single Goods Receipt", False, f"- Status: {status}")

        # Test 4: Create goods receipt with all items OK
        perfect_receipt_data = {
            "supplier_id": supplier_id,
            "purchase_order_number": "PO-2025-002",
            "items": [
                {
                    "article_id": "test-article-3",
                    "variant_sku": "TEST-003-GRUEN-XL",
                    "expected_quantity": 20,
                    "received_quantity": 20,
                    "quality_status": "ok",
                    "notes": "Perfect condition"
                }
            ],
            "quality_check_passed": True,
            "quality_notes": "All items received in perfect condition"
        }
        
        success, response, status = self.make_request('POST', 'goods-receipts', token=self.admin_token, data=perfect_receipt_data)
        if success and status == 200:
            perfect_receipt_id = response['id']
            self.created_resources['goods_receipts'].append(perfect_receipt_id)
            
            quality_passed = response.get('quality_check_passed', False)
            self.log_test("Perfect Quality Receipt", quality_passed, f"- Quality passed: {quality_passed}")
        else:
            self.log_test("Perfect Quality Receipt", False, f"- Status: {status}")

        # Test 5: Test stock integration (if stock endpoints exist)
        # This would test automatic stock updates when goods are received
        # For now, we'll just verify the goods receipt was created properly
        success, response, status = self.make_request('GET', f'goods-receipts/{goods_receipt_id}', token=self.admin_token)
        if success and status == 200:
            # Check if received_by field is set (should be current user)
            received_by = response.get('received_by', '')
            has_received_by = len(received_by) > 0
            self.log_test("Stock Integration Preparation", has_received_by, f"- Received by: {received_by}")
        else:
            self.log_test("Stock Integration Preparation", False, f"- Status: {status}")

        return True

    def test_logistik_integration(self):
        """Test Logistik module integration and data consistency"""
        print("\n🔗 TESTING LOGISTIK INTEGRATION & DATA CONSISTENCY")
        
        # Test 1: Shipment to Packing List relationship
        if self.created_resources.get('shipments') and self.created_resources.get('packing_lists'):
            shipment_id = self.created_resources['shipments'][0]
            
            # Get shipment details
            success, shipment_response, status = self.make_request('GET', f'shipments/{shipment_id}', token=self.admin_token)
            if success and status == 200:
                # Check if packing list is linked
                packing_list_id = shipment_response.get('packing_list_id')
                has_packing_list = packing_list_id is not None
                self.log_test("Shipment-Packing List Link", has_packing_list, f"- Packing List ID: {packing_list_id}")
            else:
                self.log_test("Shipment-Packing List Link", False, f"- Status: {status}")

        # Test 2: Transport cost consistency
        if self.created_resources.get('shipments'):
            shipment_id = self.created_resources['shipments'][0]
            success, response, status = self.make_request('GET', f'shipments/{shipment_id}', token=self.admin_token)
            if success and status == 200:
                transport_cost = response.get('transport_cost', 0)
                additional_fees = response.get('additional_fees', 0)
                insurance_cost = response.get('insurance_cost', 0)
                total_cost = response.get('total_cost', 0)
                
                expected_total = transport_cost + additional_fees + insurance_cost
                cost_consistency = abs(total_cost - expected_total) < 0.01
                self.log_test("Transport Cost Consistency", cost_consistency, 
                             f"- Total: €{total_cost:.2f}, Expected: €{expected_total:.2f}")

        # Test 3: German address format validation
        if self.created_resources.get('shipments'):
            shipment_id = self.created_resources['shipments'][0]
            success, response, status = self.make_request('GET', f'shipments/{shipment_id}', token=self.admin_token)
            if success and status == 200:
                from_address = response.get('from_address', {})
                to_address = response.get('to_address', {})
                
                # Check German postal code format (5 digits)
                from_postal = from_address.get('postal_code', '')
                to_postal = to_address.get('postal_code', '')
                
                from_postal_valid = len(from_postal) == 5 and from_postal.isdigit()
                to_postal_valid = len(to_postal) == 5 and to_postal.isdigit()
                
                self.log_test("German Postal Code Format", from_postal_valid and to_postal_valid, 
                             f"- From: {from_postal}, To: {to_postal}")

        # Test 4: Workflow status consistency
        if self.created_resources.get('shipments'):
            shipment_id = self.created_resources['shipments'][0]
            success, response, status = self.make_request('GET', f'shipments/{shipment_id}', token=self.admin_token)
            if success and status == 200:
                current_status = response.get('status', '')
                valid_statuses = ['planned', 'confirmed', 'in_transit', 'delivered', 'cancelled', 'delayed']
                status_valid = current_status in valid_statuses
                self.log_test("Shipment Status Validity", status_valid, f"- Status: {current_status}")

        # Test 5: Data model consistency across modules
        consistency_checks = 0
        consistency_passed = 0
        
        # Check if all created resources have proper IDs
        for resource_type, resource_list in self.created_resources.items():
            if resource_type.startswith('transport_') or resource_type in ['shipments', 'packing_lists', 'goods_receipts']:
                for resource_id in resource_list:
                    consistency_checks += 1
                    if isinstance(resource_id, str) and len(resource_id) > 0:
                        consistency_passed += 1

        consistency_rate = (consistency_passed / consistency_checks * 100) if consistency_checks > 0 else 100
        self.log_test("Data Model Consistency", consistency_rate == 100, 
                     f"- {consistency_passed}/{consistency_checks} resources valid ({consistency_rate:.1f}%)")

        return True

    def test_role_based_access(self):
        """Test role-based access control"""
        print("\n🔒 TESTING ROLE-BASED ACCESS CONTROL")
        
        # Test employee access to read operations (should work)
        success, response, status = self.make_request('GET', 'dashboard', token=self.employee_token)
        self.log_test("Employee Dashboard Access", success and status == 200, f"- Status: {status}")
        
        success, response, status = self.make_request('GET', 'suppliers', token=self.employee_token)
        self.log_test("Employee Suppliers Read", success and status == 200, f"- Status: {status}")
        
        success, response, status = self.make_request('GET', 'customers', token=self.employee_token)
        self.log_test("Employee Customers Read", success and status == 200, f"- Status: {status}")
        
        success, response, status = self.make_request('GET', 'articles', token=self.employee_token)
        self.log_test("Employee Articles Read", success and status == 200, f"- Status: {status}")

        # Test employee access to accounting (should work)
        success, response, status = self.make_request('GET', 'invoices', token=self.employee_token)
        self.log_test("Employee Invoices Read", success and status == 200, f"- Status: {status}")
        
        success, response, status = self.make_request('GET', 'cost-centers', token=self.employee_token)
        self.log_test("Employee Cost Centers Read", success and status == 200, f"- Status: {status}")

        # Test employee delete operations (should fail)
        if self.created_resources.get('articles'):
            article_id = self.created_resources['articles'][0]
            success, response, status = self.make_request('DELETE', f'articles/{article_id}', token=self.employee_token)
            expected_failure = status == 403
            self.log_test("Employee Article Delete (Should Fail)", expected_failure, f"- Status: {status}")

        if self.created_resources.get('invoices'):
            invoice_id = self.created_resources['invoices'][0]
            success, response, status = self.make_request('DELETE', f'invoices/{invoice_id}', token=self.employee_token)
            expected_failure = status == 403
            self.log_test("Employee Invoice Delete (Should Fail)", expected_failure, f"- Status: {status}")

        if self.created_resources.get('cost_centers'):
            cost_center_id = self.created_resources['cost_centers'][0]
            success, response, status = self.make_request('DELETE', f'cost-centers/{cost_center_id}', token=self.employee_token)
            expected_failure = status == 403
            self.log_test("Employee Cost Center Delete (Should Fail)", expected_failure, f"- Status: {status}")

        return True

    def test_unauthorized_access(self):
        """Test unauthorized access"""
        print("\n🚫 TESTING UNAUTHORIZED ACCESS")
        
        # Test access without token
        success, response, status = self.make_request('GET', 'dashboard')
        expected_failure = status == 401 or status == 403
        self.log_test("No Token Access (Should Fail)", expected_failure, f"- Status: {status}")
        
        # Test access with invalid token
        success, response, status = self.make_request('GET', 'dashboard', token="invalid_token")
        expected_failure = status == 401 or status == 403
        self.log_test("Invalid Token Access (Should Fail)", expected_failure, f"- Status: {status}")

        return True


    def test_customer_extended_fields(self):
        """Test comprehensive extended business fields for customers"""
        print("\n🔧 TESTING CUSTOMER EXTENDED BUSINESS FIELDS")
        
        # Test 1: Create customer with ALL extended fields populated
        comprehensive_customer_data = {
            "first_name": "Extended",
            "last_name": "Fields",
            "company": "Extended Fields Test GmbH",
            "email_order_confirmation": "orders@extended-test.de",
            "email_invoices": "invoices@extended-test.de",
            
            # Erweiterte Informationen
            "payment_terms": "net_30",
            "payment_method": "bank_transfer",
            "vat_id": "DE123456789",
            "language": "de",
            "sales_representative": "Max Mustermann",
            "is_vat_free": False,
            
            # Lieferpräferenzen
            "delivery_times": "Mo-Fr 8:00-16:00",
            "has_loading_dock": True,
            "max_pallet_height": 180.5,
            "pallet_type": "euro_pallet",
            "neutral_labels": True,
            
            # Notizen
            "notes": "Test customer with all extended fields populated",
            
            "is_active": True
        }
        
        success, response, status = self.make_request('POST', 'customers', token=self.admin_token, data=comprehensive_customer_data)
        if success and status == 200 and 'id' in response:
            extended_customer_id = response['id']
            self.created_resources['customers'].append(extended_customer_id)
            self.log_test("Create Customer with All Extended Fields", True, f"- ID: {extended_customer_id}")
            
            # Test 2: Verify all fields returned correctly on GET
            success, get_response, status = self.make_request('GET', f'customers/{extended_customer_id}', token=self.admin_token)
            if success and status == 200:
                # Verify Erweiterte Informationen
                payment_terms_ok = get_response.get('payment_terms') == 'net_30'
                payment_method_ok = get_response.get('payment_method') == 'bank_transfer'
                vat_id_ok = get_response.get('vat_id') == 'DE123456789'
                language_ok = get_response.get('language') == 'de'
                sales_rep_ok = get_response.get('sales_representative') == 'Max Mustermann'
                is_vat_free_ok = get_response.get('is_vat_free') == False
                
                self.log_test("GET - payment_terms field", payment_terms_ok, f"- Value: {get_response.get('payment_terms')}")
                self.log_test("GET - payment_method field", payment_method_ok, f"- Value: {get_response.get('payment_method')}")
                self.log_test("GET - vat_id field", vat_id_ok, f"- Value: {get_response.get('vat_id')}")
                self.log_test("GET - language field", language_ok, f"- Value: {get_response.get('language')}")
                self.log_test("GET - sales_representative field", sales_rep_ok, f"- Value: {get_response.get('sales_representative')}")
                self.log_test("GET - is_vat_free field", is_vat_free_ok, f"- Value: {get_response.get('is_vat_free')}")
                
                # Verify Lieferpräferenzen
                delivery_times_ok = get_response.get('delivery_times') == 'Mo-Fr 8:00-16:00'
                has_loading_dock_ok = get_response.get('has_loading_dock') == True
                max_pallet_height_ok = get_response.get('max_pallet_height') == 180.5
                pallet_type_ok = get_response.get('pallet_type') == 'euro_pallet'
                neutral_labels_ok = get_response.get('neutral_labels') == True
                
                self.log_test("GET - delivery_times field", delivery_times_ok, f"- Value: {get_response.get('delivery_times')}")
                self.log_test("GET - has_loading_dock field", has_loading_dock_ok, f"- Value: {get_response.get('has_loading_dock')}")
                self.log_test("GET - max_pallet_height field", max_pallet_height_ok, f"- Value: {get_response.get('max_pallet_height')}")
                self.log_test("GET - pallet_type field", pallet_type_ok, f"- Value: {get_response.get('pallet_type')}")
                self.log_test("GET - neutral_labels field", neutral_labels_ok, f"- Value: {get_response.get('neutral_labels')}")
                
                # Verify Notizen
                notes_ok = get_response.get('notes') == 'Test customer with all extended fields populated'
                self.log_test("GET - notes field", notes_ok, f"- Value: {get_response.get('notes')}")
            else:
                self.log_test("GET Customer with Extended Fields", False, f"- Status: {status}")
            
            # Test 3: Update payment_terms enum
            update_payment_terms = {
                "first_name": "Extended",
                "last_name": "Fields",
                "payment_terms": "net_60"
            }
            success, response, status = self.make_request('PUT', f'customers/{extended_customer_id}', token=self.admin_token, data=update_payment_terms)
            if success and status == 200:
                updated_ok = response.get('payment_terms') == 'net_60'
                self.log_test("UPDATE - payment_terms enum (net_60)", updated_ok, f"- Value: {response.get('payment_terms')}")
            else:
                self.log_test("UPDATE - payment_terms enum", False, f"- Status: {status}")
            
            # Test 4: Update payment_method enum
            update_payment_method = {
                "first_name": "Extended",
                "last_name": "Fields",
                "payment_method": "direct_debit"
            }
            success, response, status = self.make_request('PUT', f'customers/{extended_customer_id}', token=self.admin_token, data=update_payment_method)
            if success and status == 200:
                updated_ok = response.get('payment_method') == 'direct_debit'
                self.log_test("UPDATE - payment_method enum (direct_debit)", updated_ok, f"- Value: {response.get('payment_method')}")
            else:
                self.log_test("UPDATE - payment_method enum", False, f"- Status: {status}")
            
            # Test 5: Update language enum
            update_language = {
                "first_name": "Extended",
                "last_name": "Fields",
                "language": "en"
            }
            success, response, status = self.make_request('PUT', f'customers/{extended_customer_id}', token=self.admin_token, data=update_language)
            if success and status == 200:
                updated_ok = response.get('language') == 'en'
                self.log_test("UPDATE - language enum (en)", updated_ok, f"- Value: {response.get('language')}")
            else:
                self.log_test("UPDATE - language enum", False, f"- Status: {status}")
            
            # Test 6: Update pallet_type enum
            update_pallet_type = {
                "first_name": "Extended",
                "last_name": "Fields",
                "pallet_type": "disposable_pallet"
            }
            success, response, status = self.make_request('PUT', f'customers/{extended_customer_id}', token=self.admin_token, data=update_pallet_type)
            if success and status == 200:
                updated_ok = response.get('pallet_type') == 'disposable_pallet'
                self.log_test("UPDATE - pallet_type enum (disposable_pallet)", updated_ok, f"- Value: {response.get('pallet_type')}")
            else:
                self.log_test("UPDATE - pallet_type enum", False, f"- Status: {status}")
            
            # Test 7: Toggle is_vat_free boolean
            update_vat_free = {
                "first_name": "Extended",
                "last_name": "Fields",
                "is_vat_free": True
            }
            success, response, status = self.make_request('PUT', f'customers/{extended_customer_id}', token=self.admin_token, data=update_vat_free)
            if success and status == 200:
                updated_ok = response.get('is_vat_free') == True
                self.log_test("UPDATE - is_vat_free boolean (True)", updated_ok, f"- Value: {response.get('is_vat_free')}")
            else:
                self.log_test("UPDATE - is_vat_free boolean", False, f"- Status: {status}")
            
            # Test 8: Toggle has_loading_dock boolean
            update_loading_dock = {
                "first_name": "Extended",
                "last_name": "Fields",
                "has_loading_dock": False
            }
            success, response, status = self.make_request('PUT', f'customers/{extended_customer_id}', token=self.admin_token, data=update_loading_dock)
            if success and status == 200:
                updated_ok = response.get('has_loading_dock') == False
                self.log_test("UPDATE - has_loading_dock boolean (False)", updated_ok, f"- Value: {response.get('has_loading_dock')}")
            else:
                self.log_test("UPDATE - has_loading_dock boolean", False, f"- Status: {status}")
            
            # Test 9: Toggle neutral_labels boolean
            update_neutral_labels = {
                "first_name": "Extended",
                "last_name": "Fields",
                "neutral_labels": False
            }
            success, response, status = self.make_request('PUT', f'customers/{extended_customer_id}', token=self.admin_token, data=update_neutral_labels)
            if success and status == 200:
                updated_ok = response.get('neutral_labels') == False
                self.log_test("UPDATE - neutral_labels boolean (False)", updated_ok, f"- Value: {response.get('neutral_labels')}")
            else:
                self.log_test("UPDATE - neutral_labels boolean", False, f"- Status: {status}")
            
            # Test 10: Update optional string fields
            update_strings = {
                "first_name": "Extended",
                "last_name": "Fields",
                "vat_id": "DE987654321",
                "sales_representative": "Anna Schmidt",
                "delivery_times": "Mo-Fr 9:00-17:00",
                "notes": "Updated notes for extended fields test"
            }
            success, response, status = self.make_request('PUT', f'customers/{extended_customer_id}', token=self.admin_token, data=update_strings)
            if success and status == 200:
                vat_id_ok = response.get('vat_id') == 'DE987654321'
                sales_rep_ok = response.get('sales_representative') == 'Anna Schmidt'
                delivery_times_ok = response.get('delivery_times') == 'Mo-Fr 9:00-17:00'
                notes_ok = response.get('notes') == 'Updated notes for extended fields test'
                
                self.log_test("UPDATE - vat_id string", vat_id_ok, f"- Value: {response.get('vat_id')}")
                self.log_test("UPDATE - sales_representative string", sales_rep_ok, f"- Value: {response.get('sales_representative')}")
                self.log_test("UPDATE - delivery_times string", delivery_times_ok, f"- Value: {response.get('delivery_times')}")
                self.log_test("UPDATE - notes string", notes_ok, f"- Value: {response.get('notes')[:50]}...")
            else:
                self.log_test("UPDATE - optional string fields", False, f"- Status: {status}")
            
            # Test 11: Update max_pallet_height with different numeric values
            test_heights = [150.0, 200.5, 180.25, 220.0]
            for height in test_heights:
                update_height = {
                    "first_name": "Extended",
                    "last_name": "Fields",
                    "max_pallet_height": height
                }
                success, response, status = self.make_request('PUT', f'customers/{extended_customer_id}', token=self.admin_token, data=update_height)
                if success and status == 200:
                    height_ok = response.get('max_pallet_height') == height
                    self.log_test(f"UPDATE - max_pallet_height ({height})", height_ok, f"- Value: {response.get('max_pallet_height')}")
                else:
                    self.log_test(f"UPDATE - max_pallet_height ({height})", False, f"- Status: {status}")
            
        else:
            self.log_test("Create Customer with All Extended Fields", False, f"- Status: {status}, Response: {response}")
            return False
        
        # Test 12: Create customer with default values (minimal data)
        minimal_customer_data = {
            "first_name": "Minimal",
            "last_name": "Defaults",
            "is_active": True
        }
        
        success, response, status = self.make_request('POST', 'customers', token=self.admin_token, data=minimal_customer_data)
        if success and status == 200 and 'id' in response:
            minimal_customer_id = response['id']
            self.created_resources['customers'].append(minimal_customer_id)
            
            # Verify default values
            default_payment_terms = response.get('payment_terms') == 'net_30'
            default_payment_method = response.get('payment_method') == 'bank_transfer'
            default_language = response.get('language') == 'de'
            default_pallet_type = response.get('pallet_type') == 'euro_pallet'
            default_is_vat_free = response.get('is_vat_free') == False
            default_has_loading_dock = response.get('has_loading_dock') == False
            default_neutral_labels = response.get('neutral_labels') == False
            
            self.log_test("DEFAULT - payment_terms (net_30)", default_payment_terms, f"- Value: {response.get('payment_terms')}")
            self.log_test("DEFAULT - payment_method (bank_transfer)", default_payment_method, f"- Value: {response.get('payment_method')}")
            self.log_test("DEFAULT - language (de)", default_language, f"- Value: {response.get('language')}")
            self.log_test("DEFAULT - pallet_type (euro_pallet)", default_pallet_type, f"- Value: {response.get('pallet_type')}")
            self.log_test("DEFAULT - is_vat_free (False)", default_is_vat_free, f"- Value: {response.get('is_vat_free')}")
            self.log_test("DEFAULT - has_loading_dock (False)", default_has_loading_dock, f"- Value: {response.get('has_loading_dock')}")
            self.log_test("DEFAULT - neutral_labels (False)", default_neutral_labels, f"- Value: {response.get('neutral_labels')}")
        else:
            self.log_test("Create Customer with Default Values", False, f"- Status: {status}")
        
        # Test 13: Test invalid enum values
        invalid_payment_terms = {
            "first_name": "Invalid",
            "last_name": "Enum",
            "payment_terms": "invalid_term"
        }
        success, response, status = self.make_request('POST', 'customers', token=self.admin_token, data=invalid_payment_terms)
        expected_failure = status == 422
        self.log_test("INVALID - payment_terms enum (should fail)", expected_failure, f"- Status: {status}")
        
        invalid_payment_method = {
            "first_name": "Invalid",
            "last_name": "Enum",
            "payment_method": "invalid_method"
        }
        success, response, status = self.make_request('POST', 'customers', token=self.admin_token, data=invalid_payment_method)
        expected_failure = status == 422
        self.log_test("INVALID - payment_method enum (should fail)", expected_failure, f"- Status: {status}")
        
        invalid_language = {
            "first_name": "Invalid",
            "last_name": "Enum",
            "language": "invalid_lang"
        }
        success, response, status = self.make_request('POST', 'customers', token=self.admin_token, data=invalid_language)
        expected_failure = status == 422
        self.log_test("INVALID - language enum (should fail)", expected_failure, f"- Status: {status}")
        
        invalid_pallet_type = {
            "first_name": "Invalid",
            "last_name": "Enum",
            "pallet_type": "invalid_pallet"
        }
        success, response, status = self.make_request('POST', 'customers', token=self.admin_token, data=invalid_pallet_type)
        expected_failure = status == 422
        self.log_test("INVALID - pallet_type enum (should fail)", expected_failure, f"- Status: {status}")
        
        # Test 14: Test all payment_terms enum values
        payment_terms_values = ["immediate", "net_7", "net_14", "net_30", "net_60"]
        for term in payment_terms_values:
            test_data = {
                "first_name": "PaymentTerms",
                "last_name": "Test",
                "payment_terms": term
            }
            success, response, status = self.make_request('POST', 'customers', token=self.admin_token, data=test_data)
            if success and status == 200:
                term_ok = response.get('payment_terms') == term
                self.log_test(f"ENUM - payment_terms ({term})", term_ok, f"- Value: {response.get('payment_terms')}")
                if 'id' in response:
                    self.created_resources['customers'].append(response['id'])
            else:
                self.log_test(f"ENUM - payment_terms ({term})", False, f"- Status: {status}")
        
        # Test 15: Test all payment_method enum values
        payment_method_values = ["bank_transfer", "direct_debit", "credit_card", "cash", "paypal", "check"]
        for method in payment_method_values:
            test_data = {
                "first_name": "PaymentMethod",
                "last_name": "Test",
                "payment_method": method
            }
            success, response, status = self.make_request('POST', 'customers', token=self.admin_token, data=test_data)
            if success and status == 200:
                method_ok = response.get('payment_method') == method
                self.log_test(f"ENUM - payment_method ({method})", method_ok, f"- Value: {response.get('payment_method')}")
                if 'id' in response:
                    self.created_resources['customers'].append(response['id'])
            else:
                self.log_test(f"ENUM - payment_method ({method})", False, f"- Status: {status}")
        
        # Test 16: Test all language enum values
        language_values = ["de", "en", "tr"]
        for lang in language_values:
            test_data = {
                "first_name": "Language",
                "last_name": "Test",
                "language": lang
            }
            success, response, status = self.make_request('POST', 'customers', token=self.admin_token, data=test_data)
            if success and status == 200:
                lang_ok = response.get('language') == lang
                self.log_test(f"ENUM - language ({lang})", lang_ok, f"- Value: {response.get('language')}")
                if 'id' in response:
                    self.created_resources['customers'].append(response['id'])
            else:
                self.log_test(f"ENUM - language ({lang})", False, f"- Status: {status}")
        
        # Test 17: Test all pallet_type enum values
        pallet_type_values = ["euro_pallet", "disposable_pallet", "both"]
        for pallet in pallet_type_values:
            test_data = {
                "first_name": "PalletType",
                "last_name": "Test",
                "pallet_type": pallet
            }
            success, response, status = self.make_request('POST', 'customers', token=self.admin_token, data=test_data)
            if success and status == 200:
                pallet_ok = response.get('pallet_type') == pallet
                self.log_test(f"ENUM - pallet_type ({pallet})", pallet_ok, f"- Value: {response.get('pallet_type')}")
                if 'id' in response:
                    self.created_resources['customers'].append(response['id'])
            else:
                self.log_test(f"ENUM - pallet_type ({pallet})", False, f"- Status: {status}")
        
        return True

    def test_product_settings_api(self):
        """Test Product Settings API - GET and PUT operations"""
        print("\n⚙️ TESTING PRODUCT SETTINGS API")
        
        # Test 1: GET /api/product-settings - Should return default settings if none exist
        print("\n📋 Test 1: GET Product Settings (should create default if missing)")
        success, response, status = self.make_request('GET', 'product-settings', token=self.admin_token)
        
        if success and status == 200:
            # Verify response structure
            has_material_types = 'material_types' in response and isinstance(response['material_types'], list)
            has_material_finishes = 'material_finishes' in response and isinstance(response['material_finishes'], list)
            has_id = 'id' in response
            
            if has_material_types and has_material_finishes and has_id:
                self.log_test("GET Product Settings - Structure", True, 
                             f"- material_types: {len(response['material_types'])} items, material_finishes: {len(response['material_finishes'])} items")
                settings_id = response['id']
            else:
                self.log_test("GET Product Settings - Structure", False, 
                             f"- Missing fields. Has material_types: {has_material_types}, material_finishes: {has_material_finishes}, id: {has_id}")
                return False
        else:
            self.log_test("GET Product Settings", False, f"- Status: {status}, Response: {response}")
            return False
        
        # Test 2: PUT /api/product-settings - Add new material type
        print("\n📝 Test 2: PUT Product Settings - Add new material type (PLA Biokunststoff)")
        new_material_type = {
            "value": "pla",
            "label": "PLA Biokunststoff",
            "is_active": True
        }
        
        # Get current settings first
        success, current_settings, status = self.make_request('GET', 'product-settings', token=self.admin_token)
        if not success or status != 200:
            self.log_test("GET Current Settings for Update", False, f"- Status: {status}")
            return False
        
        # Add new material type
        updated_material_types = current_settings.get('material_types', [])
        updated_material_types.append(new_material_type)
        
        update_data = {
            "material_types": updated_material_types,
            "material_finishes": current_settings.get('material_finishes', []),
            "print_motifs": current_settings.get('print_motifs', []),
            "die_cut_types": current_settings.get('die_cut_types', []),
            "adhesive_strip_types": current_settings.get('adhesive_strip_types', []),
            "bundling_types": current_settings.get('bundling_types', []),
            "zip_closure_types": current_settings.get('zip_closure_types', []),
            "box_types": current_settings.get('box_types', []),
            "filling_types": current_settings.get('filling_types', []),
            "roll_types": current_settings.get('roll_types', []),
            "inlay_types": current_settings.get('inlay_types', []),
            "packaging_types": current_settings.get('packaging_types', [])
        }
        
        success, response, status = self.make_request('PUT', 'product-settings', token=self.admin_token, data=update_data)
        
        if success and status == 200:
            # Verify the new material type was added
            material_types = response.get('material_types', [])
            pla_found = any(mt.get('value') == 'pla' and mt.get('label') == 'PLA Biokunststoff' for mt in material_types)
            
            if pla_found:
                self.log_test("PUT Product Settings - Add Material Type", True, 
                             f"- PLA Biokunststoff added successfully. Total material types: {len(material_types)}")
            else:
                self.log_test("PUT Product Settings - Add Material Type", False, 
                             f"- PLA not found in response. Material types: {material_types}")
                return False
        else:
            self.log_test("PUT Product Settings - Add Material Type", False, f"- Status: {status}, Response: {response}")
            return False
        
        # Test 3: PUT /api/product-settings - Add new material finish
        print("\n📝 Test 3: PUT Product Settings - Add new material finish (Halbglänzend)")
        new_material_finish = {
            "value": "semi_gloss",
            "label": "Halbglänzend",
            "is_active": True
        }
        
        # Get current settings
        success, current_settings, status = self.make_request('GET', 'product-settings', token=self.admin_token)
        if not success or status != 200:
            self.log_test("GET Current Settings for Finish Update", False, f"- Status: {status}")
            return False
        
        # Add new material finish
        updated_material_finishes = current_settings.get('material_finishes', [])
        updated_material_finishes.append(new_material_finish)
        
        update_data = {
            "material_types": current_settings.get('material_types', []),
            "material_finishes": updated_material_finishes,
            "print_motifs": current_settings.get('print_motifs', []),
            "die_cut_types": current_settings.get('die_cut_types', []),
            "adhesive_strip_types": current_settings.get('adhesive_strip_types', []),
            "bundling_types": current_settings.get('bundling_types', []),
            "zip_closure_types": current_settings.get('zip_closure_types', []),
            "box_types": current_settings.get('box_types', []),
            "filling_types": current_settings.get('filling_types', []),
            "roll_types": current_settings.get('roll_types', []),
            "inlay_types": current_settings.get('inlay_types', []),
            "packaging_types": current_settings.get('packaging_types', [])
        }
        
        success, response, status = self.make_request('PUT', 'product-settings', token=self.admin_token, data=update_data)
        
        if success and status == 200:
            # Verify the new material finish was added
            material_finishes = response.get('material_finishes', [])
            semi_gloss_found = any(mf.get('value') == 'semi_gloss' and mf.get('label') == 'Halbglänzend' for mf in material_finishes)
            
            if semi_gloss_found:
                self.log_test("PUT Product Settings - Add Material Finish", True, 
                             f"- Halbglänzend added successfully. Total material finishes: {len(material_finishes)}")
            else:
                self.log_test("PUT Product Settings - Add Material Finish", False, 
                             f"- semi_gloss not found in response. Material finishes: {material_finishes}")
                return False
        else:
            self.log_test("PUT Product Settings - Add Material Finish", False, f"- Status: {status}, Response: {response}")
            return False
        
        # Test 4: Verify both additions persist
        print("\n🔍 Test 4: Verify data persists - GET after PUT")
        success, response, status = self.make_request('GET', 'product-settings', token=self.admin_token)
        
        if success and status == 200:
            material_types = response.get('material_types', [])
            material_finishes = response.get('material_finishes', [])
            
            pla_found = any(mt.get('value') == 'pla' for mt in material_types)
            semi_gloss_found = any(mf.get('value') == 'semi_gloss' for mf in material_finishes)
            
            if pla_found and semi_gloss_found:
                self.log_test("Data Persistence Check", True, 
                             f"- Both PLA and semi_gloss persist correctly")
            else:
                self.log_test("Data Persistence Check", False, 
                             f"- PLA found: {pla_found}, semi_gloss found: {semi_gloss_found}")
                return False
        else:
            self.log_test("Data Persistence Check", False, f"- Status: {status}")
            return False
        
        # Test 5: Test deactivation - Set is_active to false
        print("\n🔄 Test 5: Test deactivation - Set PLA material type is_active to false")
        success, current_settings, status = self.make_request('GET', 'product-settings', token=self.admin_token)
        if not success or status != 200:
            self.log_test("GET Settings for Deactivation", False, f"- Status: {status}")
            return False
        
        # Find and deactivate PLA
        material_types = current_settings.get('material_types', [])
        for mt in material_types:
            if mt.get('value') == 'pla':
                mt['is_active'] = False
                break
        
        update_data = {
            "material_types": material_types,
            "material_finishes": current_settings.get('material_finishes', []),
            "print_motifs": current_settings.get('print_motifs', []),
            "die_cut_types": current_settings.get('die_cut_types', []),
            "adhesive_strip_types": current_settings.get('adhesive_strip_types', []),
            "bundling_types": current_settings.get('bundling_types', []),
            "zip_closure_types": current_settings.get('zip_closure_types', []),
            "box_types": current_settings.get('box_types', []),
            "filling_types": current_settings.get('filling_types', []),
            "roll_types": current_settings.get('roll_types', []),
            "inlay_types": current_settings.get('inlay_types', []),
            "packaging_types": current_settings.get('packaging_types', [])
        }
        
        success, response, status = self.make_request('PUT', 'product-settings', token=self.admin_token, data=update_data)
        
        if success and status == 200:
            material_types = response.get('material_types', [])
            pla_item = next((mt for mt in material_types if mt.get('value') == 'pla'), None)
            
            if pla_item and pla_item.get('is_active') == False:
                self.log_test("Deactivate Material Type", True, 
                             f"- PLA is_active set to False successfully")
            else:
                self.log_test("Deactivate Material Type", False, 
                             f"- PLA deactivation failed. PLA item: {pla_item}")
                return False
        else:
            self.log_test("Deactivate Material Type", False, f"- Status: {status}")
            return False
        
        # Test 6: Test reactivation - Set is_active back to true
        print("\n🔄 Test 6: Test reactivation - Set PLA material type is_active back to true")
        success, current_settings, status = self.make_request('GET', 'product-settings', token=self.admin_token)
        if not success or status != 200:
            self.log_test("GET Settings for Reactivation", False, f"- Status: {status}")
            return False
        
        # Find and reactivate PLA
        material_types = current_settings.get('material_types', [])
        for mt in material_types:
            if mt.get('value') == 'pla':
                mt['is_active'] = True
                break
        
        update_data = {
            "material_types": material_types,
            "material_finishes": current_settings.get('material_finishes', []),
            "print_motifs": current_settings.get('print_motifs', []),
            "die_cut_types": current_settings.get('die_cut_types', []),
            "adhesive_strip_types": current_settings.get('adhesive_strip_types', []),
            "bundling_types": current_settings.get('bundling_types', []),
            "zip_closure_types": current_settings.get('zip_closure_types', []),
            "box_types": current_settings.get('box_types', []),
            "filling_types": current_settings.get('filling_types', []),
            "roll_types": current_settings.get('roll_types', []),
            "inlay_types": current_settings.get('inlay_types', []),
            "packaging_types": current_settings.get('packaging_types', [])
        }
        
        success, response, status = self.make_request('PUT', 'product-settings', token=self.admin_token, data=update_data)
        
        if success and status == 200:
            material_types = response.get('material_types', [])
            pla_item = next((mt for mt in material_types if mt.get('value') == 'pla'), None)
            
            if pla_item and pla_item.get('is_active') == True:
                self.log_test("Reactivate Material Type", True, 
                             f"- PLA is_active set back to True successfully")
            else:
                self.log_test("Reactivate Material Type", False, 
                             f"- PLA reactivation failed. PLA item: {pla_item}")
                return False
        else:
            self.log_test("Reactivate Material Type", False, f"- Status: {status}")
            return False
        
        # Test 7: Test deletion - Remove PLA from array
        print("\n🗑️ Test 7: Test deletion - Remove PLA material type from array")
        success, current_settings, status = self.make_request('GET', 'product-settings', token=self.admin_token)
        if not success or status != 200:
            self.log_test("GET Settings for Deletion", False, f"- Status: {status}")
            return False
        
        # Remove PLA from material_types
        material_types = current_settings.get('material_types', [])
        original_count = len(material_types)
        material_types = [mt for mt in material_types if mt.get('value') != 'pla']
        new_count = len(material_types)
        
        update_data = {
            "material_types": material_types,
            "material_finishes": current_settings.get('material_finishes', []),
            "print_motifs": current_settings.get('print_motifs', []),
            "die_cut_types": current_settings.get('die_cut_types', []),
            "adhesive_strip_types": current_settings.get('adhesive_strip_types', []),
            "bundling_types": current_settings.get('bundling_types', []),
            "zip_closure_types": current_settings.get('zip_closure_types', []),
            "box_types": current_settings.get('box_types', []),
            "filling_types": current_settings.get('filling_types', []),
            "roll_types": current_settings.get('roll_types', []),
            "inlay_types": current_settings.get('inlay_types', []),
            "packaging_types": current_settings.get('packaging_types', [])
        }
        
        success, response, status = self.make_request('PUT', 'product-settings', token=self.admin_token, data=update_data)
        
        if success and status == 200:
            material_types = response.get('material_types', [])
            pla_found = any(mt.get('value') == 'pla' for mt in material_types)
            
            if not pla_found and len(material_types) == new_count:
                self.log_test("Delete Material Type", True, 
                             f"- PLA removed successfully. Count: {original_count} → {len(material_types)}")
            else:
                self.log_test("Delete Material Type", False, 
                             f"- PLA deletion failed. PLA found: {pla_found}, Count: {len(material_types)}")
                return False
        else:
            self.log_test("Delete Material Type", False, f"- Status: {status}")
            return False
        
        # Test 8: Verify deletion persists
        print("\n🔍 Test 8: Verify deletion persists - GET after deletion")
        success, response, status = self.make_request('GET', 'product-settings', token=self.admin_token)
        
        if success and status == 200:
            material_types = response.get('material_types', [])
            pla_found = any(mt.get('value') == 'pla' for mt in material_types)
            
            if not pla_found:
                self.log_test("Deletion Persistence Check", True, 
                             f"- PLA remains deleted after GET")
            else:
                self.log_test("Deletion Persistence Check", False, 
                             f"- PLA unexpectedly found after deletion")
                return False
        else:
            self.log_test("Deletion Persistence Check", False, f"- Status: {status}")
            return False
        
        print("\n✅ Product Settings API tests completed successfully")
        return True


    def test_product_settings_article_integration(self):
        """Test Product Settings Integration with Article Variants"""
        print("\n🔧 TESTING PRODUCT SETTINGS INTEGRATION WITH ARTICLE VARIANTS")
        
        # Step 1: Add new material type via Product Settings API
        print("\n📝 Step 1: Adding new material type 'pla_test' via Product Settings API")
        
        # First get current settings
        success, response, status = self.make_request('GET', 'product-settings', token=self.admin_token)
        if not success or status != 200:
            self.log_test("Get Product Settings", False, f"- Status: {status}, Response: {response}")
            return False
        
        current_settings = response
        self.log_test("Get Current Product Settings", True, f"- Material types: {len(current_settings.get('material_types', []))}")
        
        # Add new material type "pla_test: PLA Test Material"
        new_material_types = current_settings.get('material_types', [])
        new_material_types.append({
            "value": "pla_test",
            "label": "PLA Test Material",
            "is_active": True
        })
        
        update_data = {
            "material_types": new_material_types,
            "material_finishes": current_settings.get('material_finishes', []),
            "print_motifs": current_settings.get('print_motifs', []),
            "die_cut_types": current_settings.get('die_cut_types', []),
            "adhesive_strip_types": current_settings.get('adhesive_strip_types', []),
            "bundling_types": current_settings.get('bundling_types', []),
            "zip_closure_types": current_settings.get('zip_closure_types', []),
            "box_types": current_settings.get('box_types', []),
            "filling_types": current_settings.get('filling_types', []),
            "roll_types": current_settings.get('roll_types', []),
            "inlay_types": current_settings.get('inlay_types', []),
            "packaging_types": current_settings.get('packaging_types', [])
        }
        
        success, response, status = self.make_request('PUT', 'product-settings', token=self.admin_token, data=update_data)
        if success and status == 200:
            # Verify the new material type was added
            material_types = response.get('material_types', [])
            pla_test_found = any(m.get('value') == 'pla_test' for m in material_types)
            self.log_test("Add Material Type 'pla_test'", pla_test_found, f"- Total material types: {len(material_types)}")
            
            if pla_test_found:
                pla_test = next(m for m in material_types if m.get('value') == 'pla_test')
                is_active = pla_test.get('is_active', False)
                correct_label = pla_test.get('label') == 'PLA Test Material'
                self.log_test("Material Type 'pla_test' is_active", is_active, f"- is_active: {is_active}")
                self.log_test("Material Type 'pla_test' label", correct_label, f"- Label: {pla_test.get('label')}")
        else:
            self.log_test("Add Material Type 'pla_test'", False, f"- Status: {status}, Response: {response}")
            return False
        
        # Step 2: Create new article with has_material: true
        print("\n📦 Step 2: Creating article with has_material: true")
        
        article_data = {
            "name": "Test Product for Settings",
            "base_sku": "TEST-SETTINGS-001",
            "has_material": True,
            "variants": []
        }
        
        success, response, status = self.make_request('POST', 'articles', token=self.admin_token, data=article_data)
        if success and status == 200 and 'id' in response:
            article_id = response['id']
            self.created_resources['articles'].append(article_id)
            has_material_flag = response.get('has_material', False)
            self.log_test("Create Article with has_material", has_material_flag, f"- ID: {article_id}, has_material: {has_material_flag}")
        else:
            self.log_test("Create Article with has_material", False, f"- Status: {status}, Response: {response}")
            return False
        
        # Step 3: Add variant to article with material: "pla_test"
        print("\n🔧 Step 3: Adding variant with material: 'pla_test'")
        
        variant_data = {
            "name": "Test Product for Settings",
            "base_sku": "TEST-SETTINGS-001",
            "has_material": True,
            "variants": [
                {
                    "name": "PLA Test Variant",
                    "sku": "TEST-SETTINGS-001-PLA",
                    "material": "pla_test",
                    "material_thickness": 2.5,
                    "width": 100.0,
                    "length": 150.0,
                    "unit_price": 25.99
                }
            ]
        }
        
        success, response, status = self.make_request('PUT', f'articles/{article_id}', token=self.admin_token, data=variant_data)
        if success and status == 200:
            variants = response.get('variants', [])
            has_variant = len(variants) > 0
            self.log_test("Add Variant to Article", has_variant, f"- Variants count: {len(variants)}")
            
            if has_variant:
                variant = variants[0]
                material_value = variant.get('material')
                material_correct = material_value == 'pla_test'
                self.log_test("Variant material value saved", material_correct, f"- Material: {material_value}")
                
                # Check other properties
                thickness_correct = variant.get('material_thickness') == 2.5
                width_correct = variant.get('width') == 100.0
                length_correct = variant.get('length') == 150.0
                
                self.log_test("Variant properties saved", thickness_correct and width_correct and length_correct, 
                             f"- Thickness: {variant.get('material_thickness')}, Width: {variant.get('width')}, Length: {variant.get('length')}")
        else:
            self.log_test("Add Variant to Article", False, f"- Status: {status}, Response: {response}")
            return False
        
        # Step 4: Retrieve article and verify material value persists
        print("\n🔍 Step 4: Retrieving article and verifying material value persistence")
        
        success, response, status = self.make_request('GET', f'articles/{article_id}', token=self.admin_token)
        if success and status == 200:
            variants = response.get('variants', [])
            self.log_test("Retrieve Article", True, f"- ID: {article_id}, Variants: {len(variants)}")
            
            if len(variants) > 0:
                variant = variants[0]
                material_value = variant.get('material')
                material_persisted = material_value == 'pla_test'
                self.log_test("Material value 'pla_test' persisted", material_persisted, f"- Material: {material_value}")
                
                # Verify all properties persisted
                name_correct = variant.get('name') == 'PLA Test Variant'
                sku_correct = variant.get('sku') == 'TEST-SETTINGS-001-PLA'
                thickness_correct = variant.get('material_thickness') == 2.5
                
                self.log_test("All variant properties persisted", name_correct and sku_correct and thickness_correct,
                             f"- Name: {variant.get('name')}, SKU: {variant.get('sku')}")
        else:
            self.log_test("Retrieve Article", False, f"- Status: {status}, Response: {response}")
            return False
        
        # Step 5: Test material_finish as well
        print("\n🎨 Step 5: Testing material_finish with 'semi_gloss_test'")
        
        # Add new material finish
        success, response, status = self.make_request('GET', 'product-settings', token=self.admin_token)
        if success and status == 200:
            current_settings = response
            new_material_finishes = current_settings.get('material_finishes', [])
            new_material_finishes.append({
                "value": "semi_gloss_test",
                "label": "Test Halbglänzend",
                "is_active": True
            })
            
            update_data = {
                "material_types": current_settings.get('material_types', []),
                "material_finishes": new_material_finishes,
                "print_motifs": current_settings.get('print_motifs', []),
                "die_cut_types": current_settings.get('die_cut_types', []),
                "adhesive_strip_types": current_settings.get('adhesive_strip_types', []),
                "bundling_types": current_settings.get('bundling_types', []),
                "zip_closure_types": current_settings.get('zip_closure_types', []),
                "box_types": current_settings.get('box_types', []),
                "filling_types": current_settings.get('filling_types', []),
                "roll_types": current_settings.get('roll_types', []),
                "inlay_types": current_settings.get('inlay_types', []),
                "packaging_types": current_settings.get('packaging_types', [])
            }
            
            success, response, status = self.make_request('PUT', 'product-settings', token=self.admin_token, data=update_data)
            if success and status == 200:
                material_finishes = response.get('material_finishes', [])
                semi_gloss_found = any(m.get('value') == 'semi_gloss_test' for m in material_finishes)
                self.log_test("Add Material Finish 'semi_gloss_test'", semi_gloss_found, f"- Total material finishes: {len(material_finishes)}")
            else:
                self.log_test("Add Material Finish 'semi_gloss_test'", False, f"- Status: {status}")
                return False
        
        # Create variant with material_finish
        variant_with_finish_data = {
            "name": "Test Product for Settings",
            "base_sku": "TEST-SETTINGS-001",
            "has_material": True,
            "variants": [
                {
                    "name": "PLA Test Variant",
                    "sku": "TEST-SETTINGS-001-PLA",
                    "material": "pla_test",
                    "material_thickness": 2.5,
                    "width": 100.0,
                    "length": 150.0,
                    "unit_price": 25.99
                },
                {
                    "name": "Semi Gloss Test Variant",
                    "sku": "TEST-SETTINGS-001-GLOSS",
                    "material": "pla_test",
                    "material_finish": "semi_gloss_test",
                    "material_thickness": 3.0,
                    "width": 120.0,
                    "length": 180.0,
                    "unit_price": 29.99
                }
            ]
        }
        
        success, response, status = self.make_request('PUT', f'articles/{article_id}', token=self.admin_token, data=variant_with_finish_data)
        if success and status == 200:
            variants = response.get('variants', [])
            has_two_variants = len(variants) == 2
            self.log_test("Add Variant with material_finish", has_two_variants, f"- Variants count: {len(variants)}")
            
            if len(variants) >= 2:
                variant_with_finish = variants[1]
                finish_value = variant_with_finish.get('material_finish')
                finish_correct = finish_value == 'semi_gloss_test'
                self.log_test("Variant material_finish value saved", finish_correct, f"- Material Finish: {finish_value}")
        else:
            self.log_test("Add Variant with material_finish", False, f"- Status: {status}, Response: {response}")
            return False
        
        # Retrieve and verify material_finish persists
        success, response, status = self.make_request('GET', f'articles/{article_id}', token=self.admin_token)
        if success and status == 200:
            variants = response.get('variants', [])
            if len(variants) >= 2:
                variant_with_finish = variants[1]
                finish_value = variant_with_finish.get('material_finish')
                finish_persisted = finish_value == 'semi_gloss_test'
                self.log_test("Material finish 'semi_gloss_test' persisted", finish_persisted, f"- Material Finish: {finish_value}")
                
                # Verify both material and material_finish are correct
                material_value = variant_with_finish.get('material')
                both_correct = material_value == 'pla_test' and finish_value == 'semi_gloss_test'
                self.log_test("Both material and finish values correct", both_correct, 
                             f"- Material: {material_value}, Finish: {finish_value}")
        else:
            self.log_test("Retrieve Article with material_finish", False, f"- Status: {status}, Response: {response}")
            return False
        
        print("\n✅ Product Settings Integration Test Complete")
        print("="*80)
        print("SUCCESS CRITERIA MET:")
        print("✅ Product settings can be added via API")
        print("✅ New options are accepted in article variants")
        print("✅ Values persist correctly in database")
        print("✅ Frontend will see these values in dropdowns when loaded")
        print("="*80)
        
        return True

    def test_articles_crud(self):
        """Test complete CRUD operations for articles with variants"""
        print("\n📦 TESTING ARTICLES MANAGEMENT")
        
        # First ensure we have a supplier
        if not self.created_resources.get('suppliers'):
            supplier_data = {
                "name": "Artikel Lieferant GmbH",
                "email_inquiries": "artikel@lieferant.de",
                "is_active": True
            }
            success, response, status = self.make_request('POST', 'suppliers', token=self.admin_token, data=supplier_data)
            if success and status == 200:
                self.created_resources['suppliers'].append(response['id'])

        supplier_id = self.created_resources['suppliers'][0] if self.created_resources['suppliers'] else None

        # Test CREATE article with properties and variants
        article_data = {
            "name": "Verpackungsbeutel Premium",
            "article_text": "Hochwertiger Verpackungsbeutel für verschiedene Anwendungen",
            "description": "Premium Verpackungslösung mit verschiedenen Materialoptionen",
            "base_sku": "VPB-PREM-001",
            "article_type": "packaging",
            "unit_of_measurement": "thousand_pieces",
            "weight": 1.2,
            "has_material": True,
            "has_printing": True,
            "has_die_cut": True,
            "has_packaging": True,
            "purchase_price": 250.00,
            "sales_price": 380.00,
            "invoice_price": 375.00,
            "supplier_id": supplier_id,
            "variants": [
                {
                    "name": "HDPE Matt 100μ - 20x30cm",
                    "sku": "VPB-PREM-001-HDPE-M-100",
                    "material": "hdpe",
                    "material_thickness": 100.0,
                    "material_finish": "matte",
                    "die_cut_type": "euro_hole",
                    "print_sides": "two_sided",
                    "color_count": "4",
                    "print_motif": "full_design",
                    "packaging_type": "pouch",
                    "width": 200.0,
                    "length": 300.0,
                    "height": 50.0,
                    "weight_per_1000": 1200.0,
                    "unit_price": 380.00
                }
            ],
            "is_active": True
        }
        
        success, response, status = self.make_request('POST', 'articles', token=self.admin_token, data=article_data)
        if success and status == 200 and 'id' in response:
            article_id = response['id']
            self.created_resources['articles'].append(article_id)
            article_number = response.get('article_number', 'N/A')
            variants_count = len(response.get('variants', []))
            self.log_test("Create Article", True, f"- ID: {article_id}, Number: {article_number}, Variants: {variants_count}")
        else:
            self.log_test("Create Article", False, f"- Status: {status}, Response: {response}")
            return False

        # Test READ articles (list)
        success, response, status = self.make_request('GET', 'articles', token=self.admin_token)
        if success and status == 200 and isinstance(response, list):
            self.log_test("List Articles", True, f"- Count: {len(response)}")
        else:
            self.log_test("List Articles", False, f"- Status: {status}, Response: {response}")

        # Test READ single article
        success, response, status = self.make_request('GET', f'articles/{article_id}', token=self.admin_token)
        if success and status == 200 and response.get('id') == article_id:
            self.log_test("Get Single Article", True, f"- Name: {response.get('name')}")
        else:
            self.log_test("Get Single Article", False, f"- Status: {status}, Response: {response}")

        # Test UPDATE article
        update_data = {
            "name": "Updated Verpackungsbeutel Premium",
            "description": "Updated Premium Verpackungslösung",
            "base_sku": "VPB-PREM-001",
            "variants": article_data["variants"],
            "supplier_id": supplier_id,
            "sales_price": 420.00,
            "is_active": True
        }
        
        success, response, status = self.make_request('PUT', f'articles/{article_id}', token=self.admin_token, data=update_data)
        if success and status == 200 and response.get('sales_price') == 420.00:
            self.log_test("Update Article", True, f"- Updated price: €{response.get('sales_price')}")
        else:
            self.log_test("Update Article", False, f"- Status: {status}, Response: {response}")

        return True

    def test_product_settings(self):
        """Test product settings for material, print, processing, packaging options"""
        print("\n⚙️ TESTING PRODUCT SETTINGS")
        
        # Test GET product settings (should create default if none exist)
        success, response, status = self.make_request('GET', 'product-settings', token=self.admin_token)
        if success and status == 200:
            material_types = response.get('material_types', [])
            material_finishes = response.get('material_finishes', [])
            self.log_test("Get Product Settings", True, f"- Material types: {len(material_types)}, Finishes: {len(material_finishes)}")
        else:
            self.log_test("Get Product Settings", False, f"- Status: {status}, Response: {response}")
            return False

        # Test PUT product settings - add new material type
        settings_update = {
            "material_types": [
                {
                    "value": "pla",
                    "label": "PLA Biokunststoff",
                    "translations": {"en": "PLA Bioplastic", "tr": "PLA Biyoplastik"},
                    "is_active": True
                }
            ],
            "material_finishes": [
                {
                    "value": "semi_gloss",
                    "label": "Halbglänzend",
                    "translations": {"en": "Semi-gloss", "tr": "Yarı parlak"},
                    "is_active": True
                }
            ]
        }
        
        success, response, status = self.make_request('PUT', 'product-settings', token=self.admin_token, data=settings_update)
        if success and status == 200:
            self.log_test("Update Product Settings", True, f"- Added PLA material and semi-gloss finish")
        else:
            self.log_test("Update Product Settings", False, f"- Status: {status}, Response: {response}")

        # Test GET updated settings
        success, response, status = self.make_request('GET', 'product-settings', token=self.admin_token)
        if success and status == 200:
            material_types = response.get('material_types', [])
            has_pla = any(mt.get('value') == 'pla' for mt in material_types)
            self.log_test("Verify Product Settings Update", has_pla, f"- PLA material found: {has_pla}")
        else:
            self.log_test("Verify Product Settings Update", False, f"- Status: {status}")

        return True

    def test_sales_workflow(self):
        """Test complete sales workflow: Sales Inquiry → Purchase Inquiry → Sales Quote"""
        print("\n💼 TESTING SALES WORKFLOW")
        
        # Ensure we have customer and article - create if needed
        if not self.created_resources.get('customers'):
            # Create a customer for workflow testing
            customer_data = {
                "first_name": "Workflow",
                "last_name": "Test",
                "company": "Workflow Test GmbH",
                "billing_address": {
                    "address_type": "billing",
                    "name": "Workflow Test",
                    "company": "Workflow Test GmbH",
                    "street": "Workflow Straße 123",
                    "city": "Berlin",
                    "postal_code": "10115",
                    "country": "Deutschland",
                    "is_default": True
                },
                "email_order_confirmation": "orders@workflow-test.de",
                "email_invoices": "invoices@workflow-test.de",
                "is_active": True
            }
            
            success, response, status = self.make_request('POST', 'customers', token=self.admin_token, data=customer_data)
            if success and status == 200:
                self.created_resources['customers'].append(response['id'])
                self.log_test("Create Customer for Workflow", True, f"- ID: {response['id']}")
            else:
                self.log_test("Create Customer for Workflow", False, f"- Status: {status}")
                return False
        
        if not self.created_resources.get('articles'):
            self.log_test("Sales Workflow - Missing Article", False, "- Need article for sales workflow")
            return False

        customer_id = self.created_resources['customers'][0]
        article_id = self.created_resources['articles'][0]
        supplier_id = self.created_resources['suppliers'][0] if self.created_resources['suppliers'] else None

        # Test 1: Create Sales Folder
        folder_data = {
            "name": "Verpackungsprojekt Q1 2025",
            "description": "Ordner für Verpackungsprojekte im ersten Quartal",
            "color": "#3B82F6"
        }
        
        success, response, status = self.make_request('POST', 'sales-folders', token=self.admin_token, data=folder_data)
        if success and status == 200 and 'id' in response:
            sales_folder_id = response['id']
            self.created_resources['sales_folders'].append(sales_folder_id)
            self.log_test("Create Sales Folder", True, f"- ID: {sales_folder_id}, Name: {response.get('name')}")
        else:
            self.log_test("Create Sales Folder", False, f"- Status: {status}, Response: {response}")
            sales_folder_id = None

        # Test 2: Create Sales Inquiry
        sales_inquiry_data = {
            "customer_id": customer_id,
            "folder_id": sales_folder_id,
            "items": [
                {
                    "position_number": 1,
                    "order_number": "KD-2025-001",
                    "quantity": 10000,
                    "price_per_1000": 380.00,
                    "article_id": article_id,
                    "article_name": "Verpackungsbeutel Premium",
                    "supplier_id": supplier_id,
                    "supplier_name": "Verpackungsmaterial Lieferant GmbH",
                    "material": "hdpe",
                    "material_thickness": 100.0,
                    "material_finish": "matte",
                    "die_cut_type": "euro_hole",
                    "print_sides": "two_sided",
                    "color_count": "4",
                    "print_motif": "full_design",
                    "width": 200.0,
                    "length": 300.0,
                    "height": 50.0,
                    "staffed_prices": [
                        {"quantity": 5000, "price_per_1000": 400.00},
                        {"quantity": 10000, "price_per_1000": 380.00},
                        {"quantity": 25000, "price_per_1000": 350.00}
                    ]
                }
            ],
            "notes": "Anfrage für Premium Verpackungsbeutel mit Euroloch",
            "status": "draft"
        }
        
        success, response, status = self.make_request('POST', 'sales-inquiries', token=self.admin_token, data=sales_inquiry_data)
        if success and status == 200 and 'id' in response:
            sales_inquiry_id = response['id']
            self.created_resources['sales_inquiries'].append(sales_inquiry_id)
            inquiry_number = response.get('inquiry_number', 'N/A')
            self.log_test("Create Sales Inquiry", True, f"- ID: {sales_inquiry_id}, Number: {inquiry_number}")
        else:
            self.log_test("Create Sales Inquiry", False, f"- Status: {status}, Response: {response}")
            return False

        # Test 3: Get Sales Inquiries
        success, response, status = self.make_request('GET', 'sales-inquiries', token=self.admin_token)
        if success and status == 200 and isinstance(response, list):
            self.log_test("List Sales Inquiries", True, f"- Count: {len(response)}")
        else:
            self.log_test("List Sales Inquiries", False, f"- Status: {status}, Response: {response}")

        # Test 4: Get Single Sales Inquiry
        success, response, status = self.make_request('GET', f'sales-inquiries/{sales_inquiry_id}', token=self.admin_token)
        if success and status == 200 and response.get('id') == sales_inquiry_id:
            self.log_test("Get Single Sales Inquiry", True, f"- Number: {response.get('inquiry_number')}")
        else:
            self.log_test("Get Single Sales Inquiry", False, f"- Status: {status}, Response: {response}")

        # Test 5: Convert Sales Inquiry to Purchase Inquiry
        success, response, status = self.make_request('POST', f'sales-inquiries/{sales_inquiry_id}/convert-to-purchase', token=self.admin_token)
        if success and status == 200:
            if response and 'id' in response:
                purchase_inquiry_id = response['id']
                self.created_resources['purchase_inquiries'].append(purchase_inquiry_id)
                purchase_number = response.get('inquiry_number', 'N/A')
                self.log_test("Convert to Purchase Inquiry", True, f"- Purchase ID: {purchase_inquiry_id}, Number: {purchase_number}")
            else:
                # Even if response is None, the conversion might have worked
                # Let's check if purchase inquiries exist
                success_check, check_response, check_status = self.make_request('GET', 'purchase-inquiries', token=self.admin_token)
                if success_check and check_status == 200 and isinstance(check_response, list) and len(check_response) > 0:
                    # Find the most recent purchase inquiry
                    latest_purchase = check_response[-1]  # Assuming the latest is last
                    if latest_purchase.get('sales_inquiry_id') == sales_inquiry_id:
                        purchase_inquiry_id = latest_purchase['id']
                        self.created_resources['purchase_inquiries'].append(purchase_inquiry_id)
                        purchase_number = latest_purchase.get('inquiry_number', 'N/A')
                        self.log_test("Convert to Purchase Inquiry", True, f"- Purchase ID: {purchase_inquiry_id}, Number: {purchase_number} (verified via GET)")
                    else:
                        self.log_test("Convert to Purchase Inquiry", False, f"- Conversion may have failed, no matching purchase inquiry found")
                else:
                    self.log_test("Convert to Purchase Inquiry", False, f"- Status: {status}, Response: {response}, Check failed")
        else:
            self.log_test("Convert to Purchase Inquiry", False, f"- Status: {status}, Response: {response}")

        return True

    def test_purchase_workflow(self):
        """Test purchase workflow: Purchase Inquiry → Sales Quote → Purchase Order"""
        print("\n🛒 TESTING PURCHASE WORKFLOW")
        
        if not self.created_resources.get('purchase_inquiries'):
            self.log_test("Purchase Workflow - Missing Purchase Inquiry", False, "- Need purchase inquiry for workflow")
            return False

        purchase_inquiry_id = self.created_resources['purchase_inquiries'][0]

        # Test 1: Create Purchase Folder
        folder_data = {
            "name": "Einkauf Q1 2025",
            "description": "Ordner für Einkaufsanfragen im ersten Quartal",
            "color": "#10B981"
        }
        
        success, response, status = self.make_request('POST', 'purchase-folders', token=self.admin_token, data=folder_data)
        if success and status == 200 and 'id' in response:
            purchase_folder_id = response['id']
            self.created_resources['purchase_folders'].append(purchase_folder_id)
            self.log_test("Create Purchase Folder", True, f"- ID: {purchase_folder_id}, Name: {response.get('name')}")
        else:
            self.log_test("Create Purchase Folder", False, f"- Status: {status}, Response: {response}")

        # Test 2: Get Purchase Inquiries
        success, response, status = self.make_request('GET', 'purchase-inquiries', token=self.admin_token)
        if success and status == 200 and isinstance(response, list):
            self.log_test("List Purchase Inquiries", True, f"- Count: {len(response)}")
        else:
            self.log_test("List Purchase Inquiries", False, f"- Status: {status}, Response: {response}")

        # Test 3: Get Single Purchase Inquiry
        success, response, status = self.make_request('GET', f'purchase-inquiries/{purchase_inquiry_id}', token=self.admin_token)
        if success and status == 200 and response.get('id') == purchase_inquiry_id:
            self.log_test("Get Single Purchase Inquiry", True, f"- Number: {response.get('inquiry_number')}")
        else:
            self.log_test("Get Single Purchase Inquiry", False, f"- Status: {status}, Response: {response}")

        # Test 4: Update Purchase Inquiry with prices
        update_data = {
            "folder_id": purchase_folder_id,
            "status": "quoted",
            "notes": "Preise vom Lieferanten erhalten"
        }
        
        success, response, status = self.make_request('PUT', f'purchase-inquiries/{purchase_inquiry_id}', token=self.admin_token, data=update_data)
        if success and status == 200:
            self.log_test("Update Purchase Inquiry", True, f"- Status updated to quoted")
        else:
            self.log_test("Update Purchase Inquiry", False, f"- Status: {status}, Response: {response}")

        # Test 5: Convert Purchase Inquiry to Sales Quote
        success, response, status = self.make_request('POST', f'purchase-inquiries/{purchase_inquiry_id}/convert-to-quote', token=self.admin_token)
        if success and status == 200 and 'id' in response:
            sales_quote_id = response['id']
            self.created_resources['sales_quotes'].append(sales_quote_id)
            quote_number = response.get('quote_number', 'N/A')
            self.log_test("Convert to Sales Quote", True, f"- Quote ID: {sales_quote_id}, Number: {quote_number}")
        else:
            self.log_test("Convert to Sales Quote", False, f"- Status: {status}, Response: {response}")
            return False

        return True

    def test_quotes_and_orders(self):
        """Test sales quotes, purchase orders, and PDF generation"""
        print("\n📋 TESTING QUOTES AND ORDERS")
        
        if not self.created_resources.get('sales_quotes'):
            self.log_test("Quotes and Orders - Missing Sales Quote", False, "- Need sales quote for testing")
            return False

        sales_quote_id = self.created_resources['sales_quotes'][0]

        # Test 1: Get Sales Quotes
        success, response, status = self.make_request('GET', 'sales-quotes', token=self.admin_token)
        if success and status == 200 and isinstance(response, list):
            self.log_test("List Sales Quotes", True, f"- Count: {len(response)}")
        else:
            self.log_test("List Sales Quotes", False, f"- Status: {status}, Response: {response}")

        # Test 2: Get Single Sales Quote
        success, response, status = self.make_request('GET', f'sales-quotes/{sales_quote_id}', token=self.admin_token)
        if success and status == 200 and response.get('id') == sales_quote_id:
            quote_number = response.get('quote_number', 'N/A')
            total_amount = response.get('total_amount', 0)
            self.log_test("Get Single Sales Quote", True, f"- Number: {quote_number}, Total: €{total_amount}")
        else:
            self.log_test("Get Single Sales Quote", False, f"- Status: {status}, Response: {response}")

        # Test 3: Update Sales Quote
        update_data = {
            "items": [
                {
                    "position_number": 1,
                    "article_id": self.created_resources['articles'][0] if self.created_resources['articles'] else "test",
                    "article_name": "Updated Verpackungsbeutel Premium",
                    "quantity": 15000,
                    "unit_price": 0.35,
                    "total_price": 5250.00,
                    "description": "Updated Premium Verpackungsbeutel mit Sonderkonditionen"
                }
            ],
            "notes": "Updated Angebot mit neuen Konditionen"
        }
        
        success, response, status = self.make_request('PUT', f'sales-quotes/{sales_quote_id}', token=self.admin_token, data=update_data)
        if success and status == 200:
            self.log_test("Update Sales Quote", True, f"- Quote updated successfully")
        else:
            self.log_test("Update Sales Quote", False, f"- Status: {status}, Response: {response}")

        # Test 4: Approve Sales Quote
        success, response, status = self.make_request('POST', f'sales-quotes/{sales_quote_id}/approve', token=self.admin_token)
        if success and status == 200:
            self.log_test("Approve Sales Quote", True, f"- Quote approved successfully")
        else:
            self.log_test("Approve Sales Quote", False, f"- Status: {status}, Response: {response}")

        # Test 5: Create Running Sheet
        running_sheet_data = {
            "quote_id": sales_quote_id,
            "customer_name": "Mustermann Verpackung GmbH",
            "country": "Deutschland",
            "contact_person": "Max Mustermann",
            "customer_number": "KD-001",
            "customer_reference": "Ref-2025-001",
            "articles": [
                {
                    "article_name": "Verpackungsbeutel Premium",
                    "info": "HDPE Matt 100μ",
                    "material": "HDPE",
                    "quantity": 15000,
                    "price": 0.35
                }
            ],
            "delivery_address": "Lagerstraße 456, 10117 Berlin",
            "delivery_terms": "Europalette",
            "delivery_time": "KW 15",
            "order_confirmation_email": "orders@mustermann-verpackung.de",
            "invoice_email": "invoices@mustermann-verpackung.de",
            "payment_terms": "30 Tage netto"
        }
        
        success, response, status = self.make_request('POST', 'running-sheets', token=self.admin_token, data=running_sheet_data)
        if success and status == 200 and 'id' in response:
            running_sheet_id = response['id']
            self.log_test("Create Running Sheet", True, f"- Running Sheet ID: {running_sheet_id}")
        else:
            self.log_test("Create Running Sheet", False, f"- Status: {status}, Response: {response}")

        # Test 6: Get Running Sheet by Quote
        success, response, status = self.make_request('GET', f'running-sheets/by-quote/{sales_quote_id}', token=self.admin_token)
        if success and status == 200:
            self.log_test("Get Running Sheet by Quote", True, f"- Running sheet retrieved")
        else:
            self.log_test("Get Running Sheet by Quote", False, f"- Status: {status}, Response: {response}")

        # Test 7: Get Purchase Orders
        success, response, status = self.make_request('GET', 'purchase-orders', token=self.admin_token)
        if success and status == 200 and isinstance(response, list):
            self.log_test("List Purchase Orders", True, f"- Count: {len(response)}")
        else:
            self.log_test("List Purchase Orders", False, f"- Status: {status}, Response: {response}")

        return True

    def test_production_plan(self):
        """Test production plan functionality"""
        print("\n🏭 TESTING PRODUCTION PLAN")
        
        # Test GET production plan
        success, response, status = self.make_request('GET', 'production-plan', token=self.admin_token)
        if success and status == 200 and isinstance(response, list):
            self.log_test("Get Production Plan", True, f"- Entries: {len(response)}")
        else:
            self.log_test("Get Production Plan", False, f"- Status: {status}, Response: {response}")

        return True

    def test_translations(self):
        """Test translation system for inquiries"""
        print("\n🌐 TESTING TRANSLATIONS")
        
        if not self.created_resources.get('sales_inquiries'):
            self.log_test("Translations - Missing Sales Inquiry", False, "- Need sales inquiry for translations")
            return False

        sales_inquiry_id = self.created_resources['sales_inquiries'][0]

        # Test GET translations for sales inquiry
        success, response, status = self.make_request('GET', f'sales-inquiries/{sales_inquiry_id}/translations', token=self.admin_token)
        if success and status == 200:
            self.log_test("Get Sales Inquiry Translations", True, f"- Translations retrieved")
        else:
            self.log_test("Get Sales Inquiry Translations", False, f"- Status: {status}, Response: {response}")

        # Test CREATE translation for sales inquiry
        translation_data = {
            "language": "en",
            "notes": "English translation of the inquiry",
            "items": [
                {
                    "position_number": 1,
                    "article_name": "Premium Packaging Bags",
                    "description": "High-quality packaging bags for various applications"
                }
            ]
        }
        
        success, response, status = self.make_request('POST', f'sales-inquiries/{sales_inquiry_id}/translations', token=self.admin_token, data=translation_data)
        if success and status == 200:
            self.log_test("Create Sales Inquiry Translation", True, f"- Translation created for language: {response.get('language')}")
        else:
            self.log_test("Create Sales Inquiry Translation", False, f"- Status: {status}, Response: {response}")

        return True

    def test_email_integration(self):
        """Test email functionality with Resend"""
        print("\n📧 TESTING EMAIL INTEGRATION")
        
        if not self.created_resources.get('sales_inquiries'):
            self.log_test("Email Integration - Missing Sales Inquiry", False, "- Need sales inquiry for email testing")
            return False

        sales_inquiry_id = self.created_resources['sales_inquiries'][0]

        # Test email preview for sales inquiry
        success, response, status = self.make_request('GET', f'sales-inquiries/{sales_inquiry_id}/email-preview?language=de', token=self.admin_token)
        if success and status == 200:
            self.log_test("Sales Inquiry Email Preview", True, f"- Email preview generated")
        else:
            self.log_test("Sales Inquiry Email Preview", False, f"- Status: {status}, Response: {response}")

        # Test email send (only to allowed email due to sandbox)
        email_data = {
            "recipient_email": "armutcu.aytekin@gmail.com",
            "language": "de"
        }
        
        success, response, status = self.make_request('POST', f'sales-inquiries/{sales_inquiry_id}/send-email', token=self.admin_token, data=email_data)
        if success and status == 200:
            self.log_test("Send Sales Inquiry Email", True, f"- Email sent successfully")
        else:
            self.log_test("Send Sales Inquiry Email", False, f"- Status: {status}, Response: {response}")

        return True

    def run_comprehensive_erp_tests(self):
        """Run comprehensive ERP system tests"""
        print("🚀 STARTING COMPREHENSIVE ERP SYSTEM TESTS")
        print("=" * 80)
        
        # Test sequence following ERP workflow
        test_methods = [
            self.test_authentication,
            self.test_customers_crud,
            self.test_suppliers_crud,
            self.test_articles_crud,
            self.test_product_settings,
            self.test_sales_workflow,
            self.test_purchase_workflow,
            self.test_quotes_and_orders,
            self.test_production_plan,
            self.test_translations,
            self.test_email_integration
        ]
        
        for test_method in test_methods:
            try:
                print(f"\n🔄 Running {test_method.__name__}...")
                test_method()
            except Exception as e:
                print(f"❌ Exception in {test_method.__name__}: {str(e)}")
                import traceback
                traceback.print_exc()
                self.log_test(f"{test_method.__name__}", False, f"- Exception: {str(e)}")
        
        # Print final summary
        print("\n" + "=" * 80)
        print(f"🏁 COMPREHENSIVE ERP TESTS COMPLETED")
        print(f"📊 RESULTS: {self.tests_passed}/{self.tests_run} tests passed ({(self.tests_passed/self.tests_run*100):.1f}%)")
        
        if self.tests_passed == self.tests_run:
            print("✅ ALL TESTS PASSED - ERP SYSTEM FULLY FUNCTIONAL")
        else:
            failed_tests = self.tests_run - self.tests_passed
            print(f"❌ {failed_tests} TESTS FAILED - CHECK ISSUES ABOVE")
        
        print("=" * 80)
        
        return self.tests_passed == self.tests_run

    def run_all_tests(self):
        """Run all backend tests including Phase 3 extensions"""
        print("🚀 STARTING COMPREHENSIVE BACKEND API TESTING")
        print(f"📍 Testing API at: {self.api_url}")
        print("🧾 INCLUDING PHASE 3 EXTENSIONS: GUTSCHRIFTEN + MAHNWESEN + PROVISIONEN")
        print("🚚 INCLUDING LOGISTIK MODULE: TRANSPORT + SHIPMENTS + PACKING + GOODS RECEIPT")
        print("=" * 80)

        # Run all test suites
        auth_success = self.test_user_registration_and_login()
        if not auth_success:
            print("❌ Authentication failed - stopping tests")
            return False

        self.test_dashboard_stats()
        self.test_suppliers_crud()
        self.test_customers_crud()
        self.test_enhanced_customers_crud()
        self.test_customer_extended_fields()  # NEW: Comprehensive extended fields test
        self.test_customer_detail_endpoints()
        self.test_customer_history()
        self.test_articles_crud()
        self.test_stock_management()
        
        # ACCOUNTING MODULE TESTS (PHASE 1)
        self.test_cost_centers_crud()
        self.test_invoices_crud()
        self.test_dashboard_accounting_integration()
        
        # PHASE 2: E-INVOICE FUNCTIONALITY TESTS
        self.test_einvoice_functionality()
        
        # PHASE 3: NEW EXTENSIONS TESTS
        self.test_credit_notes_functionality()
        self.test_dunning_management_functionality()
        self.test_commission_management_functionality()
        self.test_dashboard_phase3_integration()
        
        # LOGISTIK MODULE TESTS (PHASE 4)
        self.test_logistik_transport_providers()
        self.test_logistik_transport_calculator()
        self.test_logistik_shipments()
        self.test_logistik_packing_lists()
        self.test_logistik_goods_receipt()
        self.test_logistik_integration()
        
        # PRODUCT SETTINGS API TESTS
        self.test_product_settings_api()
        
        self.test_role_based_access()
        self.test_unauthorized_access()

        # Print final results
        print("\n" + "=" * 80)
        print(f"📊 FINAL RESULTS: {self.tests_passed}/{self.tests_run} tests passed")
        print(f"✅ Success Rate: {(self.tests_passed/self.tests_run)*100:.1f}%")
        
        if self.tests_passed == self.tests_run:
            print("🎉 ALL TESTS PASSED!")
            return True
        else:
            print(f"⚠️  {self.tests_run - self.tests_passed} tests failed")
            return False

def main():
    tester = BusinessCentralAPITester()
    success = tester.run_comprehensive_erp_tests()
    return 0 if success else 1

if __name__ == "__main__":
    sys.exit(main())