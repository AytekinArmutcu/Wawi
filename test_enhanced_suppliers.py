#!/usr/bin/env python3
"""
Enhanced Supplier CRUD API Testing
Tests the comprehensive German business fields implementation for suppliers
"""

import requests
import json
from datetime import datetime

class EnhancedSupplierTester:
    def __init__(self, base_url="https://logistik-lagerware.preview.emergentagent.com"):
        self.base_url = base_url
        self.api_url = f"{base_url}/api"
        self.admin_token = None
        self.tests_run = 0
        self.tests_passed = 0
        self.created_suppliers = []

    def log_test(self, name: str, success: bool, details: str = ""):
        """Log test results"""
        self.tests_run += 1
        if success:
            self.tests_passed += 1
            print(f"✅ {name} - PASSED {details}")
        else:
            print(f"❌ {name} - FAILED {details}")
        return success

    def make_request(self, method: str, endpoint: str, token: str = None, data: dict = None):
        """Make HTTP request"""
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
        print("\n🔐 SETTING UP AUTHENTICATION")
        
        # Register admin user
        admin_email = f"supplier_admin_{datetime.now().strftime('%H%M%S')}@test.de"
        admin_data = {
            "email": admin_email,
            "password": "AdminPass123!",
            "role": "admin"
        }
        
        success, response, status = self.make_request('POST', 'auth/register', data=admin_data)
        if success and status == 200:
            self.log_test("Admin Registration", True, f"- Email: {admin_email}")
        else:
            self.log_test("Admin Registration", False, f"- Status: {status}")
            return False

        # Login admin
        login_data = {"email": admin_email, "password": "AdminPass123!"}
        success, response, status = self.make_request('POST', 'auth/login', data=login_data)
        if success and status == 200 and 'access_token' in response:
            self.admin_token = response['access_token']
            self.log_test("Admin Login", True, "- Token received")
            return True
        else:
            self.log_test("Admin Login", False, f"- Status: {status}")
            return False

    def test_create_supplier_minimal(self):
        """Test creating supplier with minimal data (only name)"""
        print("\n📝 TEST 1: CREATE SUPPLIER WITH MINIMAL DATA")
        
        supplier_data = {
            "name": "Minimal Test Lieferant GmbH"
        }
        
        success, response, status = self.make_request('POST', 'suppliers', token=self.admin_token, data=supplier_data)
        if success and status == 200 and 'id' in response:
            supplier_id = response['id']
            self.created_suppliers.append(supplier_id)
            
            # Verify auto-generated supplier_number
            supplier_number = response.get('supplier_number')
            has_supplier_number = supplier_number is not None and supplier_number != ""
            starts_with_l = supplier_number.startswith('L') if supplier_number else False
            
            self.log_test("Create Supplier (Minimal)", True, f"- ID: {supplier_id}")
            self.log_test("Auto-generate Supplier Number", has_supplier_number, f"- Number: {supplier_number}")
            self.log_test("Supplier Number Format (L-prefix)", starts_with_l, f"- Number: {supplier_number}")
            
            # Verify default values
            self.log_test("Default Payment Terms", response.get('payment_terms') == 'net_30', f"- Terms: {response.get('payment_terms')}")
            self.log_test("Default Payment Method", response.get('payment_method') == 'bank_transfer', f"- Method: {response.get('payment_method')}")
            self.log_test("Default Language", response.get('language') == 'de', f"- Language: {response.get('language')}")
            self.log_test("Default VAT Free", response.get('is_vat_free') == False, f"- VAT Free: {response.get('is_vat_free')}")
            
            return True
        else:
            self.log_test("Create Supplier (Minimal)", False, f"- Status: {status}, Response: {response}")
            return False

    def test_create_supplier_comprehensive(self):
        """Test creating supplier with all comprehensive fields"""
        print("\n📝 TEST 2: CREATE SUPPLIER WITH COMPREHENSIVE DATA")
        
        supplier_data = {
            "name": "Comprehensive Test Lieferant GmbH",
            "supplier_address": {
                "address_type": "billing",
                "company": "Comprehensive Test Lieferant GmbH",
                "street": "Lieferantenstraße 123",
                "city": "München",
                "postal_code": "80331",
                "country": "Deutschland",
                "additional_info": "Gebäude A, 3. Stock",
                "is_default": True
            },
            "email_inquiries": "anfragen@comprehensive-lieferant.de",
            "email_orders": "bestellung@comprehensive-lieferant.de",
            "email_print_data": "druckdaten@comprehensive-lieferant.de",
            "contacts": [
                {
                    "first_name": "Thomas",
                    "last_name": "Müller",
                    "function": "managing_director",
                    "email": "thomas.mueller@comprehensive-lieferant.de",
                    "phone": "+49 89 12345678",
                    "mobile": "+49 170 1234567",
                    "notes": "Geschäftsführer - Hauptansprechpartner",
                    "is_primary": True
                },
                {
                    "first_name": "Sarah",
                    "last_name": "Schmidt",
                    "function": "sales_rep",
                    "email": "sarah.schmidt@comprehensive-lieferant.de",
                    "phone": "+49 89 12345679",
                    "notes": "Vertrieb - Ansprechpartnerin für Bestellungen",
                    "is_primary": False
                },
                {
                    "first_name": "Michael",
                    "last_name": "Weber",
                    "function": "technical",
                    "email": "michael.weber@comprehensive-lieferant.de",
                    "phone": "+49 89 12345680",
                    "notes": "Technischer Support",
                    "is_primary": False
                }
            ],
            "payment_terms": "net_14",
            "payment_method": "direct_debit",
            "language": "de",
            "is_vat_free": False,
            "notes": "Wichtiger Lieferant für Druckprodukte. Lieferzeit: 3-5 Werktage. Mindestbestellwert: 500 EUR."
        }
        
        success, response, status = self.make_request('POST', 'suppliers', token=self.admin_token, data=supplier_data)
        if success and status == 200 and 'id' in response:
            supplier_id = response['id']
            self.created_suppliers.append(supplier_id)
            
            self.log_test("Create Supplier (Comprehensive)", True, f"- ID: {supplier_id}")
            
            # Verify nested supplier_address
            supplier_address = response.get('supplier_address')
            has_address = supplier_address is not None
            if has_address and isinstance(supplier_address, dict):
                address_city = supplier_address.get('city')
                address_street = supplier_address.get('street')
                self.log_test("Supplier Address Storage", True, f"- City: {address_city}, Street: {address_street}")
            else:
                self.log_test("Supplier Address Storage", False, f"- Address: {supplier_address}")
            
            # Verify separate email fields
            has_email_inquiries = response.get('email_inquiries') == "anfragen@comprehensive-lieferant.de"
            has_email_orders = response.get('email_orders') == "bestellung@comprehensive-lieferant.de"
            has_email_print_data = response.get('email_print_data') == "druckdaten@comprehensive-lieferant.de"
            
            self.log_test("Email Inquiries Field", has_email_inquiries, f"- Email: {response.get('email_inquiries')}")
            self.log_test("Email Orders Field", has_email_orders, f"- Email: {response.get('email_orders')}")
            self.log_test("Email Print Data Field", has_email_print_data, f"- Email: {response.get('email_print_data')}")
            
            # Verify multiple contacts
            contacts = response.get('contacts', [])
            has_contacts = len(contacts) == 3
            self.log_test("Multiple Contacts Storage", has_contacts, f"- Count: {len(contacts)}")
            
            if contacts:
                # Check contact functions
                functions = [c.get('function') for c in contacts]
                has_managing_director = 'managing_director' in functions
                has_sales_rep = 'sales_rep' in functions
                has_technical = 'technical' in functions
                
                self.log_test("Contact Function: Managing Director", has_managing_director, f"- Functions: {functions}")
                self.log_test("Contact Function: Sales Rep", has_sales_rep, f"- Functions: {functions}")
                self.log_test("Contact Function: Technical", has_technical, f"- Functions: {functions}")
            
            # Verify German business fields
            self.log_test("Payment Terms (net_14)", response.get('payment_terms') == 'net_14', f"- Terms: {response.get('payment_terms')}")
            self.log_test("Payment Method (direct_debit)", response.get('payment_method') == 'direct_debit', f"- Method: {response.get('payment_method')}")
            self.log_test("Language (de)", response.get('language') == 'de', f"- Language: {response.get('language')}")
            self.log_test("VAT Free Flag", response.get('is_vat_free') == False, f"- VAT Free: {response.get('is_vat_free')}")
            self.log_test("Notes Field", response.get('notes') is not None, f"- Notes length: {len(response.get('notes', ''))}")
            
            return supplier_id
        else:
            self.log_test("Create Supplier (Comprehensive)", False, f"- Status: {status}, Response: {response}")
            return None

    def test_list_suppliers(self):
        """Test listing all suppliers"""
        print("\n📝 TEST 3: LIST ALL SUPPLIERS")
        
        success, response, status = self.make_request('GET', 'suppliers', token=self.admin_token)
        if success and status == 200 and isinstance(response, list):
            supplier_count = len(response)
            self.log_test("List Suppliers", True, f"- Count: {supplier_count}")
            
            # Verify all fields are returned correctly
            if response:
                first_supplier = response[0]
                has_id = 'id' in first_supplier
                has_name = 'name' in first_supplier
                has_supplier_number = 'supplier_number' in first_supplier
                has_created_at = 'created_at' in first_supplier
                
                self.log_test("Supplier List Fields", has_id and has_name and has_supplier_number, 
                             f"- Fields present: id={has_id}, name={has_name}, number={has_supplier_number}")
            
            return True
        else:
            self.log_test("List Suppliers", False, f"- Status: {status}, Response: {response}")
            return False

    def test_get_single_supplier(self, supplier_id):
        """Test getting single supplier details"""
        print("\n📝 TEST 4: GET SINGLE SUPPLIER")
        
        success, response, status = self.make_request('GET', f'suppliers/{supplier_id}', token=self.admin_token)
        if success and status == 200 and response.get('id') == supplier_id:
            self.log_test("Get Single Supplier", True, f"- Name: {response.get('name')}")
            
            # Verify all comprehensive fields are returned
            has_supplier_address = 'supplier_address' in response
            has_email_inquiries = 'email_inquiries' in response
            has_email_orders = 'email_orders' in response
            has_email_print_data = 'email_print_data' in response
            has_contacts = 'contacts' in response
            has_payment_terms = 'payment_terms' in response
            has_payment_method = 'payment_method' in response
            has_language = 'language' in response
            has_is_vat_free = 'is_vat_free' in response
            has_notes = 'notes' in response
            
            all_fields_present = all([
                has_supplier_address, has_email_inquiries, has_email_orders, has_email_print_data,
                has_contacts, has_payment_terms, has_payment_method, has_language, 
                has_is_vat_free, has_notes
            ])
            
            self.log_test("All Comprehensive Fields Present", all_fields_present, 
                         f"- Address: {has_supplier_address}, Emails: {has_email_inquiries}, Contacts: {has_contacts}")
            
            return True
        else:
            self.log_test("Get Single Supplier", False, f"- Status: {status}, Response: {response}")
            return False

    def test_update_supplier(self, supplier_id):
        """Test updating supplier with comprehensive fields"""
        print("\n📝 TEST 5: UPDATE SUPPLIER")
        
        update_data = {
            "name": "Updated Comprehensive Test Lieferant GmbH",
            "supplier_address": {
                "address_type": "billing",
                "company": "Updated Comprehensive Test Lieferant GmbH",
                "street": "Neue Lieferantenstraße 999",
                "city": "Berlin",
                "postal_code": "10115",
                "country": "Deutschland",
                "is_default": True
            },
            "email_inquiries": "updated-anfragen@comprehensive-lieferant.de",
            "email_orders": "updated-bestellung@comprehensive-lieferant.de",
            "contacts": [
                {
                    "first_name": "Updated Thomas",
                    "last_name": "Müller",
                    "function": "managing_director",
                    "email": "updated.thomas@comprehensive-lieferant.de",
                    "phone": "+49 30 99999999",
                    "is_primary": True
                },
                {
                    "first_name": "New Contact",
                    "last_name": "Person",
                    "function": "accounting",
                    "email": "accounting@comprehensive-lieferant.de",
                    "phone": "+49 30 88888888",
                    "is_primary": False
                }
            ],
            "payment_terms": "net_60",
            "payment_method": "bank_transfer",
            "language": "en",
            "is_vat_free": True,
            "notes": "Updated notes: Lieferant hat neue Konditionen. Zahlungsziel verlängert."
        }
        
        success, response, status = self.make_request('PUT', f'suppliers/{supplier_id}', token=self.admin_token, data=update_data)
        if success and status == 200:
            self.log_test("Update Supplier", True, f"- Updated successfully")
            
            # Verify updates
            name_updated = response.get('name') == "Updated Comprehensive Test Lieferant GmbH"
            self.log_test("Name Updated", name_updated, f"- Name: {response.get('name')}")
            
            # Verify nested address update
            supplier_address = response.get('supplier_address', {})
            if isinstance(supplier_address, dict):
                city_updated = supplier_address.get('city') == "Berlin"
                street_updated = supplier_address.get('street') == "Neue Lieferantenstraße 999"
                self.log_test("Address Updated", city_updated and street_updated, 
                             f"- City: {supplier_address.get('city')}, Street: {supplier_address.get('street')}")
            else:
                self.log_test("Address Updated", False, f"- Address type: {type(supplier_address)}")
            
            # Verify email updates
            email_inquiries_updated = response.get('email_inquiries') == "updated-anfragen@comprehensive-lieferant.de"
            email_orders_updated = response.get('email_orders') == "updated-bestellung@comprehensive-lieferant.de"
            self.log_test("Emails Updated", email_inquiries_updated and email_orders_updated, 
                         f"- Inquiries: {email_inquiries_updated}, Orders: {email_orders_updated}")
            
            # Verify contacts update
            contacts = response.get('contacts', [])
            contacts_updated = len(contacts) == 2
            self.log_test("Contacts Updated", contacts_updated, f"- Count: {len(contacts)}")
            
            if contacts:
                has_accounting = any(c.get('function') == 'accounting' for c in contacts)
                self.log_test("New Contact Added (Accounting)", has_accounting, f"- Functions: {[c.get('function') for c in contacts]}")
            
            # Verify German business fields updates
            payment_terms_updated = response.get('payment_terms') == 'net_60'
            payment_method_updated = response.get('payment_method') == 'bank_transfer'
            language_updated = response.get('language') == 'en'
            vat_free_updated = response.get('is_vat_free') == True
            
            self.log_test("Payment Terms Updated", payment_terms_updated, f"- Terms: {response.get('payment_terms')}")
            self.log_test("Payment Method Updated", payment_method_updated, f"- Method: {response.get('payment_method')}")
            self.log_test("Language Updated", language_updated, f"- Language: {response.get('language')}")
            self.log_test("VAT Free Updated", vat_free_updated, f"- VAT Free: {response.get('is_vat_free')}")
            
            # Verify supplier number is preserved
            supplier_number = response.get('supplier_number')
            has_supplier_number = supplier_number is not None and supplier_number != ""
            self.log_test("Supplier Number Preserved", has_supplier_number, f"- Number: {supplier_number}")
            
            return True
        else:
            self.log_test("Update Supplier", False, f"- Status: {status}, Response: {response}")
            return False

    def test_delete_supplier(self):
        """Test deleting supplier (admin only)"""
        print("\n📝 TEST 6: DELETE SUPPLIER")
        
        # Create a supplier to delete
        supplier_data = {"name": "To Be Deleted Lieferant"}
        success, response, status = self.make_request('POST', 'suppliers', token=self.admin_token, data=supplier_data)
        
        if success and status == 200:
            supplier_id = response['id']
            
            # Delete supplier
            success, response, status = self.make_request('DELETE', f'suppliers/{supplier_id}', token=self.admin_token)
            if success and status == 200:
                self.log_test("Delete Supplier (Admin)", True, "- Deleted successfully")
                
                # Verify supplier is deleted
                success, response, status = self.make_request('GET', f'suppliers/{supplier_id}', token=self.admin_token)
                is_deleted = status == 404
                self.log_test("Verify Supplier Deleted", is_deleted, f"- Status: {status}")
                
                return True
            else:
                self.log_test("Delete Supplier (Admin)", False, f"- Status: {status}, Response: {response}")
                return False
        else:
            self.log_test("Create Supplier for Deletion", False, f"- Status: {status}")
            return False

    def test_error_cases(self):
        """Test error handling"""
        print("\n📝 TEST 7: ERROR CASES")
        
        # Test non-existent supplier
        success, response, status = self.make_request('GET', 'suppliers/non-existent-id', token=self.admin_token)
        expected_failure = status == 404
        self.log_test("Non-existent Supplier (404)", expected_failure, f"- Status: {status}")
        
        # Test invalid enum values
        invalid_supplier_data = {
            "name": "Invalid Enum Test",
            "payment_terms": "invalid_term",
            "payment_method": "invalid_method",
            "language": "invalid_lang"
        }
        
        success, response, status = self.make_request('POST', 'suppliers', token=self.admin_token, data=invalid_supplier_data)
        expected_failure = status in [400, 422]
        self.log_test("Invalid Enum Values (400/422)", expected_failure, f"- Status: {status}")
        
        # Test missing required field (name)
        missing_name_data = {
            "email_inquiries": "test@test.de"
        }
        
        success, response, status = self.make_request('POST', 'suppliers', token=self.admin_token, data=missing_name_data)
        expected_failure = status in [400, 422]
        self.log_test("Missing Required Field (400/422)", expected_failure, f"- Status: {status}")

    def cleanup(self):
        """Clean up created test suppliers"""
        print("\n🧹 CLEANING UP TEST DATA")
        
        for supplier_id in self.created_suppliers:
            success, response, status = self.make_request('DELETE', f'suppliers/{supplier_id}', token=self.admin_token)
            if success and status == 200:
                print(f"  ✓ Deleted supplier: {supplier_id}")
            else:
                print(f"  ✗ Failed to delete supplier: {supplier_id}")

    def run_all_tests(self):
        """Run all supplier tests"""
        print("=" * 80)
        print("ENHANCED SUPPLIER CRUD API TESTING")
        print("=" * 80)
        
        # Setup
        if not self.setup_authentication():
            print("\n❌ Authentication setup failed. Cannot proceed with tests.")
            return
        
        # Run tests
        self.test_create_supplier_minimal()
        comprehensive_supplier_id = self.test_create_supplier_comprehensive()
        self.test_list_suppliers()
        
        if comprehensive_supplier_id:
            self.test_get_single_supplier(comprehensive_supplier_id)
            self.test_update_supplier(comprehensive_supplier_id)
        
        self.test_delete_supplier()
        self.test_error_cases()
        
        # Cleanup
        self.cleanup()
        
        # Summary
        print("\n" + "=" * 80)
        print(f"TESTING COMPLETE: {self.tests_passed}/{self.tests_run} tests passed")
        print(f"Success Rate: {(self.tests_passed/self.tests_run*100):.1f}%")
        print("=" * 80)
        
        return self.tests_passed == self.tests_run

if __name__ == "__main__":
    tester = EnhancedSupplierTester()
    success = tester.run_all_tests()
    exit(0 if success else 1)
