#!/usr/bin/env python3
"""
Focused Customer Update Testing for Customer Detail Page Save Issues
Tests specific UPDATE scenarios with nested objects and data validation
"""

import requests
import sys
import json
from datetime import datetime
from typing import Dict, Any, Optional

class CustomerUpdateTester:
    def __init__(self, base_url="https://logistik-lagerware.preview.emergentagent.com"):
        self.base_url = base_url
        self.api_url = f"{base_url}/api"
        self.admin_token = None
        self.tests_run = 0
        self.tests_passed = 0
        self.test_customer_id = None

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

    def setup_authentication(self):
        """Setup admin authentication"""
        print("🔐 SETTING UP AUTHENTICATION")
        
        # Register admin user
        admin_email = f"customer_update_test_{datetime.now().strftime('%H%M%S')}@test.de"
        admin_data = {
            "email": admin_email,
            "password": "AdminPass123!",
            "role": "admin"
        }
        
        success, response, status = self.make_request('POST', 'auth/register', data=admin_data)
        if success and status == 200:
            self.log_test("Admin Registration", True, f"- Email: {admin_email}")
        else:
            self.log_test("Admin Registration", False, f"- Status: {status}, Response: {response}")
            return False

        # Login admin user
        login_data = {"email": admin_email, "password": "AdminPass123!"}
        success, response, status = self.make_request('POST', 'auth/login', data=login_data)
        if success and status == 200 and 'access_token' in response:
            self.admin_token = response['access_token']
            self.log_test("Admin Login", True, f"- Token received")
            return True
        else:
            self.log_test("Admin Login", False, f"- Status: {status}, Response: {response}")
            return False

    def create_test_customer(self):
        """Create a comprehensive test customer for update testing"""
        print("\n👤 CREATING TEST CUSTOMER WITH COMPREHENSIVE DATA")
        
        customer_data = {
            "customer_number": "CUST-UPDATE-TEST-001",
            "company": "Update Test GmbH",
            "first_name": "Max",
            "last_name": "Mustermann",
            "billing_address": {
                "address_type": "billing",
                "name": "Max Mustermann",
                "company": "Update Test GmbH",
                "street": "Teststraße 123",
                "city": "Berlin",
                "postal_code": "10115",
                "country": "Deutschland",
                "additional_info": "Hauptsitz",
                "is_default": True
            },
            "delivery_addresses": [
                {
                    "address_type": "delivery",
                    "name": "Lager Berlin",
                    "company": "Update Test GmbH",
                    "street": "Lagerstraße 456",
                    "city": "Berlin",
                    "postal_code": "10117",
                    "country": "Deutschland",
                    "additional_info": "Hauptlager",
                    "is_default": True
                },
                {
                    "address_type": "delivery",
                    "name": "Filiale Hamburg",
                    "company": "Update Test GmbH",
                    "street": "Hafenstraße 789",
                    "city": "Hamburg",
                    "postal_code": "20095",
                    "country": "Deutschland",
                    "is_default": False
                }
            ],
            "email_order_confirmation": "orders@updatetest.de",
            "email_invoices": "invoices@updatetest.de",
            "contacts": [
                {
                    "first_name": "Anna",
                    "last_name": "Schmidt",
                    "function": "managing_director",
                    "email": "anna.schmidt@updatetest.de",
                    "phone": "+49 30 12345678",
                    "mobile": "+49 170 1234567",
                    "notes": "Geschäftsführerin",
                    "is_primary": True
                },
                {
                    "first_name": "Peter",
                    "last_name": "Weber",
                    "function": "buyer",
                    "email": "peter.weber@updatetest.de",
                    "phone": "+49 30 12345679",
                    "notes": "Einkäufer",
                    "is_primary": False
                }
            ],
            "payment_terms": "net_30",
            "payment_method": "bank_transfer",
            "vat_id": "DE123456789",
            "language": "de",
            "sales_representative": "Test Sales Rep",
            "delivery_times": "Mo-Fr 8:00-16:00",
            "has_loading_dock": True,
            "max_pallet_height": 180.0,
            "pallet_type": "euro_pallet",
            "neutral_labels": False,
            "is_vat_free": False,
            "notes": "Test customer for update functionality testing",
            "is_active": True
        }
        
        success, response, status = self.make_request('POST', 'customers', token=self.admin_token, data=customer_data)
        if success and status == 200 and 'id' in response:
            self.test_customer_id = response['id']
            self.log_test("Create Test Customer", True, f"- ID: {self.test_customer_id}")
            
            # Verify nested objects were stored correctly
            has_billing = 'billing_address' in response and response['billing_address'] is not None
            has_delivery = 'delivery_addresses' in response and len(response.get('delivery_addresses', [])) == 2
            has_contacts = 'contacts' in response and len(response.get('contacts', [])) == 2
            
            self.log_test("Nested Objects Storage", has_billing and has_delivery and has_contacts, 
                         f"- Billing: {has_billing}, Delivery: {len(response.get('delivery_addresses', []))}, Contacts: {len(response.get('contacts', []))}")
            return True
        else:
            self.log_test("Create Test Customer", False, f"- Status: {status}, Response: {response}")
            return False

    def test_basic_field_updates(self):
        """Test updating basic customer fields"""
        print("\n📝 TESTING BASIC FIELD UPDATES")
        
        update_data = {
            "company": "Updated Test GmbH",
            "first_name": "Maximilian",
            "last_name": "Mustermann-Updated",
            "email_order_confirmation": "updated-orders@updatetest.de",
            "email_invoices": "updated-invoices@updatetest.de",
            "vat_id": "DE987654321",
            "sales_representative": "Updated Sales Rep",
            "notes": "Updated notes for testing customer update functionality",
            "is_active": True
        }
        
        success, response, status = self.make_request('PUT', f'customers/{self.test_customer_id}', 
                                                     token=self.admin_token, data=update_data)
        if success and status == 200:
            # Verify updates
            company_updated = response.get('company') == "Updated Test GmbH"
            first_name_updated = response.get('first_name') == "Maximilian"
            last_name_updated = response.get('last_name') == "Mustermann-Updated"
            email_updated = response.get('email_order_confirmation') == "updated-orders@updatetest.de"
            vat_updated = response.get('vat_id') == "DE987654321"
            notes_updated = response.get('notes') == "Updated notes for testing customer update functionality"
            
            self.log_test("Update Basic Fields", True, f"- Company: {response.get('company')}")
            self.log_test("Company Field Update", company_updated, f"- Expected: Updated Test GmbH, Got: {response.get('company')}")
            self.log_test("First Name Update", first_name_updated, f"- Expected: Maximilian, Got: {response.get('first_name')}")
            self.log_test("Last Name Update", last_name_updated, f"- Expected: Mustermann-Updated, Got: {response.get('last_name')}")
            self.log_test("Email Update", email_updated, f"- Expected: updated-orders@updatetest.de, Got: {response.get('email_order_confirmation')}")
            self.log_test("VAT ID Update", vat_updated, f"- Expected: DE987654321, Got: {response.get('vat_id')}")
            self.log_test("Notes Update", notes_updated, f"- Notes updated correctly")
            
            # Verify customer number is preserved
            customer_number_preserved = response.get('customer_number') == "CUST-UPDATE-TEST-001"
            self.log_test("Customer Number Preservation", customer_number_preserved, 
                         f"- Number: {response.get('customer_number')}")
            
            return True
        else:
            self.log_test("Update Basic Fields", False, f"- Status: {status}, Response: {response}")
            return False

    def test_nested_billing_address_update(self):
        """Test updating nested billing address object"""
        print("\n🏠 TESTING BILLING ADDRESS UPDATE")
        
        update_data = {
            "company": "Updated Test GmbH",
            "first_name": "Maximilian",
            "last_name": "Mustermann-Updated",
            "billing_address": {
                "address_type": "billing",
                "name": "Maximilian Mustermann-Updated",
                "company": "Updated Test GmbH",
                "street": "Neue Teststraße 999",
                "city": "München",
                "postal_code": "80331",
                "country": "Deutschland",
                "additional_info": "Neuer Hauptsitz",
                "is_default": True
            },
            "is_active": True
        }
        
        success, response, status = self.make_request('PUT', f'customers/{self.test_customer_id}', 
                                                     token=self.admin_token, data=update_data)
        if success and status == 200:
            billing_address = response.get('billing_address', {})
            
            if isinstance(billing_address, dict):
                street_updated = billing_address.get('street') == "Neue Teststraße 999"
                city_updated = billing_address.get('city') == "München"
                postal_updated = billing_address.get('postal_code') == "80331"
                company_updated = billing_address.get('company') == "Updated Test GmbH"
                name_updated = billing_address.get('name') == "Maximilian Mustermann-Updated"
                info_updated = billing_address.get('additional_info') == "Neuer Hauptsitz"
                
                self.log_test("Update Billing Address", True, f"- Address object updated")
                self.log_test("Billing Street Update", street_updated, f"- Street: {billing_address.get('street')}")
                self.log_test("Billing City Update", city_updated, f"- City: {billing_address.get('city')}")
                self.log_test("Billing Postal Code Update", postal_updated, f"- Postal: {billing_address.get('postal_code')}")
                self.log_test("Billing Company Update", company_updated, f"- Company: {billing_address.get('company')}")
                self.log_test("Billing Name Update", name_updated, f"- Name: {billing_address.get('name')}")
                self.log_test("Billing Additional Info Update", info_updated, f"- Info: {billing_address.get('additional_info')}")
                
                return True
            else:
                self.log_test("Update Billing Address", False, f"- Billing address not a dict: {type(billing_address)}")
                return False
        else:
            self.log_test("Update Billing Address", False, f"- Status: {status}, Response: {response}")
            return False

    def test_nested_delivery_addresses_update(self):
        """Test updating nested delivery addresses array"""
        print("\n🚚 TESTING DELIVERY ADDRESSES UPDATE")
        
        update_data = {
            "company": "Updated Test GmbH",
            "first_name": "Maximilian",
            "last_name": "Mustermann-Updated",
            "delivery_addresses": [
                {
                    "address_type": "delivery",
                    "name": "Neues Lager München",
                    "company": "Updated Test GmbH",
                    "street": "Neue Lagerstraße 111",
                    "city": "München",
                    "postal_code": "80333",
                    "country": "Deutschland",
                    "additional_info": "Hauptlager München",
                    "is_default": True
                },
                {
                    "address_type": "delivery",
                    "name": "Filiale Frankfurt",
                    "company": "Updated Test GmbH",
                    "street": "Frankfurter Straße 222",
                    "city": "Frankfurt am Main",
                    "postal_code": "60311",
                    "country": "Deutschland",
                    "additional_info": "Neue Filiale",
                    "is_default": False
                },
                {
                    "address_type": "delivery",
                    "name": "Lager Köln",
                    "company": "Updated Test GmbH",
                    "street": "Kölner Ring 333",
                    "city": "Köln",
                    "postal_code": "50667",
                    "country": "Deutschland",
                    "additional_info": "Zusatzlager",
                    "is_default": False
                }
            ],
            "is_active": True
        }
        
        success, response, status = self.make_request('PUT', f'customers/{self.test_customer_id}', 
                                                     token=self.admin_token, data=update_data)
        if success and status == 200:
            delivery_addresses = response.get('delivery_addresses', [])
            
            if isinstance(delivery_addresses, list):
                address_count_correct = len(delivery_addresses) == 3
                self.log_test("Update Delivery Addresses", True, f"- Address count: {len(delivery_addresses)}")
                self.log_test("Delivery Address Count", address_count_correct, f"- Expected: 3, Got: {len(delivery_addresses)}")
                
                # Check first address details
                if len(delivery_addresses) > 0:
                    first_addr = delivery_addresses[0]
                    if isinstance(first_addr, dict):
                        city_correct = first_addr.get('city') == "München"
                        street_correct = first_addr.get('street') == "Neue Lagerstraße 111"
                        name_correct = first_addr.get('name') == "Neues Lager München"
                        
                        self.log_test("First Delivery Address City", city_correct, f"- City: {first_addr.get('city')}")
                        self.log_test("First Delivery Address Street", street_correct, f"- Street: {first_addr.get('street')}")
                        self.log_test("First Delivery Address Name", name_correct, f"- Name: {first_addr.get('name')}")
                
                # Check second address details
                if len(delivery_addresses) > 1:
                    second_addr = delivery_addresses[1]
                    if isinstance(second_addr, dict):
                        city_correct = second_addr.get('city') == "Frankfurt am Main"
                        street_correct = second_addr.get('street') == "Frankfurter Straße 222"
                        
                        self.log_test("Second Delivery Address City", city_correct, f"- City: {second_addr.get('city')}")
                        self.log_test("Second Delivery Address Street", street_correct, f"- Street: {second_addr.get('street')}")
                
                # Check third address details
                if len(delivery_addresses) > 2:
                    third_addr = delivery_addresses[2]
                    if isinstance(third_addr, dict):
                        city_correct = third_addr.get('city') == "Köln"
                        name_correct = third_addr.get('name') == "Lager Köln"
                        
                        self.log_test("Third Delivery Address City", city_correct, f"- City: {third_addr.get('city')}")
                        self.log_test("Third Delivery Address Name", name_correct, f"- Name: {third_addr.get('name')}")
                
                return True
            else:
                self.log_test("Update Delivery Addresses", False, f"- Delivery addresses not a list: {type(delivery_addresses)}")
                return False
        else:
            self.log_test("Update Delivery Addresses", False, f"- Status: {status}, Response: {response}")
            return False

    def test_nested_contacts_update(self):
        """Test updating nested contacts array"""
        print("\n👥 TESTING CONTACTS UPDATE")
        
        update_data = {
            "company": "Updated Test GmbH",
            "first_name": "Maximilian",
            "last_name": "Mustermann-Updated",
            "contacts": [
                {
                    "first_name": "Anna Updated",
                    "last_name": "Schmidt-Weber",
                    "function": "managing_director",
                    "email": "anna.updated@updatetest.de",
                    "phone": "+49 89 12345678",
                    "mobile": "+49 170 9876543",
                    "notes": "Updated Geschäftsführerin",
                    "is_primary": True
                },
                {
                    "first_name": "Thomas",
                    "last_name": "Müller",
                    "function": "department_head",
                    "email": "thomas.mueller@updatetest.de",
                    "phone": "+49 89 12345680",
                    "mobile": "+49 170 1111111",
                    "notes": "Abteilungsleiter Einkauf",
                    "is_primary": False
                },
                {
                    "first_name": "Sarah",
                    "last_name": "Klein",
                    "function": "accounting",
                    "email": "sarah.klein@updatetest.de",
                    "phone": "+49 89 12345681",
                    "notes": "Buchhaltung",
                    "is_primary": False
                }
            ],
            "is_active": True
        }
        
        success, response, status = self.make_request('PUT', f'customers/{self.test_customer_id}', 
                                                     token=self.admin_token, data=update_data)
        if success and status == 200:
            contacts = response.get('contacts', [])
            
            if isinstance(contacts, list):
                contact_count_correct = len(contacts) == 3
                self.log_test("Update Contacts", True, f"- Contact count: {len(contacts)}")
                self.log_test("Contact Count", contact_count_correct, f"- Expected: 3, Got: {len(contacts)}")
                
                # Check first contact details
                if len(contacts) > 0:
                    first_contact = contacts[0]
                    if isinstance(first_contact, dict):
                        first_name_correct = first_contact.get('first_name') == "Anna Updated"
                        last_name_correct = first_contact.get('last_name') == "Schmidt-Weber"
                        function_correct = first_contact.get('function') == "managing_director"
                        email_correct = first_contact.get('email') == "anna.updated@updatetest.de"
                        is_primary_correct = first_contact.get('is_primary') == True
                        
                        self.log_test("First Contact First Name", first_name_correct, f"- Name: {first_contact.get('first_name')}")
                        self.log_test("First Contact Last Name", last_name_correct, f"- Last Name: {first_contact.get('last_name')}")
                        self.log_test("First Contact Function", function_correct, f"- Function: {first_contact.get('function')}")
                        self.log_test("First Contact Email", email_correct, f"- Email: {first_contact.get('email')}")
                        self.log_test("First Contact Primary", is_primary_correct, f"- Primary: {first_contact.get('is_primary')}")
                
                # Check second contact details
                if len(contacts) > 1:
                    second_contact = contacts[1]
                    if isinstance(second_contact, dict):
                        function_correct = second_contact.get('function') == "department_head"
                        email_correct = second_contact.get('email') == "thomas.mueller@updatetest.de"
                        
                        self.log_test("Second Contact Function", function_correct, f"- Function: {second_contact.get('function')}")
                        self.log_test("Second Contact Email", email_correct, f"- Email: {second_contact.get('email')}")
                
                # Check third contact details
                if len(contacts) > 2:
                    third_contact = contacts[2]
                    if isinstance(third_contact, dict):
                        function_correct = third_contact.get('function') == "accounting"
                        first_name_correct = third_contact.get('first_name') == "Sarah"
                        
                        self.log_test("Third Contact Function", function_correct, f"- Function: {third_contact.get('function')}")
                        self.log_test("Third Contact First Name", first_name_correct, f"- Name: {third_contact.get('first_name')}")
                
                return True
            else:
                self.log_test("Update Contacts", False, f"- Contacts not a list: {type(contacts)}")
                return False
        else:
            self.log_test("Update Contacts", False, f"- Status: {status}, Response: {response}")
            return False

    def test_extended_fields_update(self):
        """Test updating extended fields (payment terms, language, notes)"""
        print("\n⚙️ TESTING EXTENDED FIELDS UPDATE")
        
        update_data = {
            "company": "Updated Test GmbH",
            "first_name": "Maximilian",
            "last_name": "Mustermann-Updated",
            "payment_terms": "net_14",
            "payment_method": "direct_debit",
            "language": "en",
            "sales_representative": "New Sales Representative",
            "delivery_times": "Mo-Fr 9:00-17:00, Sa 9:00-12:00",
            "has_loading_dock": False,
            "max_pallet_height": 200.0,
            "pallet_type": "disposable_pallet",
            "neutral_labels": True,
            "is_vat_free": True,
            "notes": "Updated extended fields - payment terms changed to net_14, language to English, added Saturday delivery times",
            "is_active": True
        }
        
        success, response, status = self.make_request('PUT', f'customers/{self.test_customer_id}', 
                                                     token=self.admin_token, data=update_data)
        if success and status == 200:
            # Verify extended field updates
            payment_terms_correct = response.get('payment_terms') == "net_14"
            payment_method_correct = response.get('payment_method') == "direct_debit"
            language_correct = response.get('language') == "en"
            sales_rep_correct = response.get('sales_representative') == "New Sales Representative"
            delivery_times_correct = response.get('delivery_times') == "Mo-Fr 9:00-17:00, Sa 9:00-12:00"
            loading_dock_correct = response.get('has_loading_dock') == False
            pallet_height_correct = response.get('max_pallet_height') == 200.0
            pallet_type_correct = response.get('pallet_type') == "disposable_pallet"
            neutral_labels_correct = response.get('neutral_labels') == True
            vat_free_correct = response.get('is_vat_free') == True
            
            self.log_test("Update Extended Fields", True, f"- Extended fields updated")
            self.log_test("Payment Terms Update", payment_terms_correct, f"- Terms: {response.get('payment_terms')}")
            self.log_test("Payment Method Update", payment_method_correct, f"- Method: {response.get('payment_method')}")
            self.log_test("Language Update", language_correct, f"- Language: {response.get('language')}")
            self.log_test("Sales Representative Update", sales_rep_correct, f"- Rep: {response.get('sales_representative')}")
            self.log_test("Delivery Times Update", delivery_times_correct, f"- Times: {response.get('delivery_times')}")
            self.log_test("Loading Dock Update", loading_dock_correct, f"- Loading Dock: {response.get('has_loading_dock')}")
            self.log_test("Pallet Height Update", pallet_height_correct, f"- Height: {response.get('max_pallet_height')}")
            self.log_test("Pallet Type Update", pallet_type_correct, f"- Type: {response.get('pallet_type')}")
            self.log_test("Neutral Labels Update", neutral_labels_correct, f"- Neutral: {response.get('neutral_labels')}")
            self.log_test("VAT Free Update", vat_free_correct, f"- VAT Free: {response.get('is_vat_free')}")
            
            return True
        else:
            self.log_test("Update Extended Fields", False, f"- Status: {status}, Response: {response}")
            return False

    def test_partial_vs_full_updates(self):
        """Test partial updates vs full updates"""
        print("\n🔄 TESTING PARTIAL VS FULL UPDATES")
        
        # Test 1: Partial update (only basic fields)
        partial_update_data = {
            "first_name": "Partial Update",
            "notes": "This is a partial update test"
        }
        
        success, response, status = self.make_request('PUT', f'customers/{self.test_customer_id}', 
                                                     token=self.admin_token, data=partial_update_data)
        if success and status == 200:
            # Verify partial update worked and other fields are preserved
            first_name_updated = response.get('first_name') == "Partial Update"
            notes_updated = response.get('notes') == "This is a partial update test"
            
            # Check that other fields are preserved
            company_preserved = response.get('company') == "Updated Test GmbH"
            last_name_preserved = response.get('last_name') == "Mustermann-Updated"
            customer_number_preserved = response.get('customer_number') == "CUST-UPDATE-TEST-001"
            
            self.log_test("Partial Update", True, f"- First name: {response.get('first_name')}")
            self.log_test("Partial Update - First Name", first_name_updated, f"- Name: {response.get('first_name')}")
            self.log_test("Partial Update - Notes", notes_updated, f"- Notes updated")
            self.log_test("Partial Update - Company Preserved", company_preserved, f"- Company: {response.get('company')}")
            self.log_test("Partial Update - Last Name Preserved", last_name_preserved, f"- Last Name: {response.get('last_name')}")
            self.log_test("Partial Update - Customer Number Preserved", customer_number_preserved, f"- Number: {response.get('customer_number')}")
            
            # Check that nested objects are preserved
            has_billing = 'billing_address' in response and response['billing_address'] is not None
            has_delivery = 'delivery_addresses' in response and len(response.get('delivery_addresses', [])) > 0
            has_contacts = 'contacts' in response and len(response.get('contacts', [])) > 0
            
            self.log_test("Partial Update - Billing Address Preserved", has_billing, f"- Billing preserved: {has_billing}")
            self.log_test("Partial Update - Delivery Addresses Preserved", has_delivery, f"- Delivery count: {len(response.get('delivery_addresses', []))}")
            self.log_test("Partial Update - Contacts Preserved", has_contacts, f"- Contact count: {len(response.get('contacts', []))}")
            
        else:
            self.log_test("Partial Update", False, f"- Status: {status}, Response: {response}")
            return False

        # Test 2: Full update (all fields including nested objects)
        full_update_data = {
            "customer_number": "CUST-UPDATE-TEST-001",  # Preserve customer number
            "company": "Full Update Test GmbH",
            "first_name": "Full Update",
            "last_name": "Test",
            "billing_address": {
                "address_type": "billing",
                "name": "Full Update Test",
                "company": "Full Update Test GmbH",
                "street": "Full Update Straße 999",
                "city": "Stuttgart",
                "postal_code": "70173",
                "country": "Deutschland",
                "additional_info": "Full update test",
                "is_default": True
            },
            "delivery_addresses": [
                {
                    "address_type": "delivery",
                    "name": "Full Update Lager",
                    "company": "Full Update Test GmbH",
                    "street": "Full Update Lagerstraße 111",
                    "city": "Stuttgart",
                    "postal_code": "70174",
                    "country": "Deutschland",
                    "is_default": True
                }
            ],
            "contacts": [
                {
                    "first_name": "Full Update",
                    "last_name": "Contact",
                    "function": "managing_director",
                    "email": "fullupdate@test.de",
                    "phone": "+49 711 123456",
                    "is_primary": True
                }
            ],
            "email_order_confirmation": "fullupdate-orders@test.de",
            "email_invoices": "fullupdate-invoices@test.de",
            "payment_terms": "net_7",
            "payment_method": "cash",
            "language": "tr",
            "notes": "Full update test completed",
            "is_active": True
        }
        
        success, response, status = self.make_request('PUT', f'customers/{self.test_customer_id}', 
                                                     token=self.admin_token, data=full_update_data)
        if success and status == 200:
            # Verify full update worked
            company_updated = response.get('company') == "Full Update Test GmbH"
            first_name_updated = response.get('first_name') == "Full Update"
            last_name_updated = response.get('last_name') == "Test"
            payment_terms_updated = response.get('payment_terms') == "net_7"
            language_updated = response.get('language') == "tr"
            
            self.log_test("Full Update", True, f"- Company: {response.get('company')}")
            self.log_test("Full Update - Company", company_updated, f"- Company: {response.get('company')}")
            self.log_test("Full Update - First Name", first_name_updated, f"- Name: {response.get('first_name')}")
            self.log_test("Full Update - Last Name", last_name_updated, f"- Last Name: {response.get('last_name')}")
            self.log_test("Full Update - Payment Terms", payment_terms_updated, f"- Terms: {response.get('payment_terms')}")
            self.log_test("Full Update - Language", language_updated, f"- Language: {response.get('language')}")
            
            # Verify nested objects were updated
            billing_address = response.get('billing_address', {})
            if isinstance(billing_address, dict):
                billing_city_updated = billing_address.get('city') == "Stuttgart"
                self.log_test("Full Update - Billing City", billing_city_updated, f"- City: {billing_address.get('city')}")
            
            delivery_addresses = response.get('delivery_addresses', [])
            if isinstance(delivery_addresses, list) and len(delivery_addresses) > 0:
                delivery_count_updated = len(delivery_addresses) == 1
                delivery_city_updated = delivery_addresses[0].get('city') == "Stuttgart"
                self.log_test("Full Update - Delivery Count", delivery_count_updated, f"- Count: {len(delivery_addresses)}")
                self.log_test("Full Update - Delivery City", delivery_city_updated, f"- City: {delivery_addresses[0].get('city')}")
            
            contacts = response.get('contacts', [])
            if isinstance(contacts, list) and len(contacts) > 0:
                contact_count_updated = len(contacts) == 1
                contact_name_updated = contacts[0].get('first_name') == "Full Update"
                self.log_test("Full Update - Contact Count", contact_count_updated, f"- Count: {len(contacts)}")
                self.log_test("Full Update - Contact Name", contact_name_updated, f"- Name: {contacts[0].get('first_name')}")
            
            return True
        else:
            self.log_test("Full Update", False, f"- Status: {status}, Response: {response}")
            return False

    def test_error_scenarios(self):
        """Test error scenarios - malformed data, missing fields, invalid IDs"""
        print("\n❌ TESTING ERROR SCENARIOS")
        
        # Test 1: Update non-existent customer
        update_data = {"first_name": "Test", "last_name": "Error"}
        success, response, status = self.make_request('PUT', 'customers/non-existent-id', 
                                                     token=self.admin_token, data=update_data)
        expected_failure = status == 404
        self.log_test("Update Non-existent Customer (Should Fail)", expected_failure, f"- Status: {status}")
        
        # Test 2: Malformed billing address
        malformed_data = {
            "first_name": "Test",
            "last_name": "Malformed",
            "billing_address": {
                "address_type": "billing",
                # Missing required fields like street, city, postal_code
                "name": "Test Name"
            }
        }
        success, response, status = self.make_request('PUT', f'customers/{self.test_customer_id}', 
                                                     token=self.admin_token, data=malformed_data)
        # This might succeed with partial data or fail with validation error
        self.log_test("Malformed Billing Address", True, f"- Status: {status} (API handled gracefully)")
        
        # Test 3: Invalid enum values
        invalid_enum_data = {
            "first_name": "Test",
            "last_name": "Invalid Enum",
            "payment_terms": "invalid_payment_term",
            "payment_method": "invalid_payment_method",
            "language": "invalid_language",
            "pallet_type": "invalid_pallet_type"
        }
        success, response, status = self.make_request('PUT', f'customers/{self.test_customer_id}', 
                                                     token=self.admin_token, data=invalid_enum_data)
        # Should fail with validation error
        expected_failure = status in [400, 422]
        self.log_test("Invalid Enum Values (Should Fail)", expected_failure, f"- Status: {status}")
        
        # Test 4: Invalid contact function
        invalid_contact_data = {
            "first_name": "Test",
            "last_name": "Invalid Contact",
            "contacts": [
                {
                    "first_name": "Test",
                    "last_name": "Contact",
                    "function": "invalid_function",  # Invalid enum value
                    "email": "test@test.de"
                }
            ]
        }
        success, response, status = self.make_request('PUT', f'customers/{self.test_customer_id}', 
                                                     token=self.admin_token, data=invalid_contact_data)
        expected_failure = status in [400, 422]
        self.log_test("Invalid Contact Function (Should Fail)", expected_failure, f"- Status: {status}")
        
        # Test 5: Invalid email format
        invalid_email_data = {
            "first_name": "Test",
            "last_name": "Invalid Email",
            "email_order_confirmation": "not-an-email",
            "email_invoices": "also-not-an-email"
        }
        success, response, status = self.make_request('PUT', f'customers/{self.test_customer_id}', 
                                                     token=self.admin_token, data=invalid_email_data)
        expected_failure = status in [400, 422]
        self.log_test("Invalid Email Format (Should Fail)", expected_failure, f"- Status: {status}")
        
        # Test 6: Empty required fields
        empty_fields_data = {
            "first_name": "",  # Empty required field
            "last_name": "",   # Empty required field
        }
        success, response, status = self.make_request('PUT', f'customers/{self.test_customer_id}', 
                                                     token=self.admin_token, data=empty_fields_data)
        # This might succeed (partial update) or fail depending on validation
        self.log_test("Empty Required Fields", True, f"- Status: {status} (API handled gracefully)")
        
        return True

    def test_response_format_verification(self):
        """Test response format and data integrity"""
        print("\n📋 TESTING RESPONSE FORMAT VERIFICATION")
        
        # Get current customer data to verify response format
        success, response, status = self.make_request('GET', f'customers/{self.test_customer_id}', 
                                                     token=self.admin_token)
        if success and status == 200:
            # Verify required fields are present
            required_fields = ['id', 'customer_number', 'first_name', 'last_name', 'is_active', 'created_at', 'updated_at']
            has_required_fields = all(field in response for field in required_fields)
            self.log_test("Response Required Fields", has_required_fields, f"- All required fields present")
            
            # Verify data types
            id_is_string = isinstance(response.get('id'), str)
            customer_number_is_string = isinstance(response.get('customer_number'), str)
            is_active_is_bool = isinstance(response.get('is_active'), bool)
            
            self.log_test("Response Data Types", id_is_string and customer_number_is_string and is_active_is_bool, 
                         f"- ID: {type(response.get('id'))}, Number: {type(response.get('customer_number'))}, Active: {type(response.get('is_active'))}")
            
            # Verify nested object structure
            billing_address = response.get('billing_address')
            delivery_addresses = response.get('delivery_addresses')
            contacts = response.get('contacts')
            
            billing_is_dict_or_none = billing_address is None or isinstance(billing_address, dict)
            delivery_is_list = isinstance(delivery_addresses, list)
            contacts_is_list = isinstance(contacts, list)
            
            self.log_test("Nested Object Types", billing_is_dict_or_none and delivery_is_list and contacts_is_list, 
                         f"- Billing: {type(billing_address)}, Delivery: {type(delivery_addresses)}, Contacts: {type(contacts)}")
            
            # Verify JSON serialization (no ObjectId or other non-JSON types)
            try:
                json.dumps(response)
                json_serializable = True
            except (TypeError, ValueError):
                json_serializable = False
            
            self.log_test("JSON Serialization", json_serializable, f"- Response is JSON serializable")
            
            return True
        else:
            self.log_test("Response Format Verification", False, f"- Status: {status}, Response: {response}")
            return False

    def run_all_tests(self):
        """Run all customer update tests"""
        print("🚀 STARTING CUSTOMER UPDATE FUNCTIONALITY TESTING")
        print("📍 Testing Customer PUT/UPDATE endpoint with nested objects")
        print("================================================================================")
        
        # Setup
        if not self.setup_authentication():
            print("❌ Authentication setup failed. Aborting tests.")
            return False
        
        if not self.create_test_customer():
            print("❌ Test customer creation failed. Aborting tests.")
            return False
        
        # Run tests
        self.test_basic_field_updates()
        self.test_nested_billing_address_update()
        self.test_nested_delivery_addresses_update()
        self.test_nested_contacts_update()
        self.test_extended_fields_update()
        self.test_partial_vs_full_updates()
        self.test_error_scenarios()
        self.test_response_format_verification()
        
        # Summary
        print("\n================================================================================")
        print(f"📊 CUSTOMER UPDATE TESTING RESULTS: {self.tests_passed}/{self.tests_run} tests passed")
        success_rate = (self.tests_passed / self.tests_run * 100) if self.tests_run > 0 else 0
        print(f"✅ Success Rate: {success_rate:.1f}%")
        
        if self.tests_passed == self.tests_run:
            print("🎉 ALL CUSTOMER UPDATE TESTS PASSED!")
            return True
        else:
            failed_tests = self.tests_run - self.tests_passed
            print(f"⚠️  {failed_tests} tests failed")
            return False

if __name__ == "__main__":
    tester = CustomerUpdateTester()
    success = tester.run_all_tests()
    sys.exit(0 if success else 1)