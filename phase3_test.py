#!/usr/bin/env python3
"""
Phase 3 Backend API Testing - Credit Notes, Dunning, and Commission Management
"""

import requests
import json
from datetime import datetime, timezone, timedelta

class Phase3Tester:
    def __init__(self, base_url="https://logistik-lagerware.preview.emergentagent.com"):
        self.base_url = base_url
        self.api_url = f"{base_url}/api"
        self.admin_token = None
        self.tests_run = 0
        self.tests_passed = 0
        self.created_resources = {
            'customers': [],
            'invoices': [],
            'credit_notes': [],
            'dunning_processes': [],
            'commission_partners': [],
            'commissions': []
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

    def make_request(self, method: str, endpoint: str, token: str = None, data: dict = None):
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

    def setup_auth(self):
        """Setup authentication"""
        print("🔐 SETTING UP AUTHENTICATION")
        
        # Register admin user
        admin_email = f"phase3_admin_{datetime.now().strftime('%H%M%S')}@test.de"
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

        # Login admin user
        login_data = {"email": admin_email, "password": "AdminPass123!"}
        success, response, status = self.make_request('POST', 'auth/login', data=login_data)
        if success and status == 200 and 'access_token' in response:
            self.admin_token = response['access_token']
            self.log_test("Admin Login", True, f"- Token received")
            return True
        else:
            self.log_test("Admin Login", False, f"- Status: {status}")
            return False

    def setup_test_data(self):
        """Create test customer and invoice for Phase 3 testing"""
        print("\n📋 SETTING UP TEST DATA")
        
        # Create test customer
        customer_data = {
            "first_name": "Phase3",
            "last_name": "TestKunde",
            "company_name": "Phase3 Test GmbH",
            "email": "phase3@test.de",
            "address": "Teststraße 123",
            "city": "Berlin",
            "postal_code": "12345",
            "country": "Deutschland",
            "is_active": True
        }
        
        success, response, status = self.make_request('POST', 'customers', token=self.admin_token, data=customer_data)
        if success and status == 200:
            customer_id = response['id']
            self.created_resources['customers'].append(customer_id)
            self.log_test("Create Test Customer", True, f"- ID: {customer_id}")
        else:
            self.log_test("Create Test Customer", False, f"- Status: {status}")
            return False

        # Create test invoice
        invoice_data = {
            "invoice_type": "outgoing",
            "customer_id": customer_id,
            "payment_terms": "net_30",
            "items": [
                {
                    "description": "Phase 3 Test Service",
                    "quantity": 2.0,
                    "unit_price": 250.0,
                    "tax_rate": 19.0
                },
                {
                    "description": "Additional Service",
                    "quantity": 1.0,
                    "unit_price": 150.0,
                    "tax_rate": 19.0
                }
            ],
            "notes": "Test invoice for Phase 3 functionality"
        }
        
        success, response, status = self.make_request('POST', 'invoices', token=self.admin_token, data=invoice_data)
        if success and status == 200:
            invoice_id = response['id']
            self.created_resources['invoices'].append(invoice_id)
            self.log_test("Create Test Invoice", True, f"- ID: {invoice_id}, Number: {response.get('invoice_number')}")
            return True
        else:
            self.log_test("Create Test Invoice", False, f"- Status: {status}")
            return False

    def test_credit_notes(self):
        """Test Credit Notes functionality"""
        print("\n💳 TESTING CREDIT NOTES API")
        
        if not self.created_resources['invoices']:
            self.log_test("Credit Notes - No Invoice", False, "- Need invoice for credit note")
            return False

        invoice_id = self.created_resources['invoices'][0]

        # Test 1: Create Credit Note
        credit_note_data = {
            "original_invoice_id": invoice_id,
            "reason": "cancellation",
            "items": [
                {
                    "description": "Stornierte Leistung",
                    "quantity": 1.0,
                    "unit_price": 100.0,
                    "tax_rate": 19.0
                }
            ],
            "reason_description": "Kunde hat Auftrag storniert",
            "notes": "Test Gutschrift"
        }
        
        success, response, status = self.make_request('POST', 'credit-notes', token=self.admin_token, data=credit_note_data)
        if success and status == 200 and 'id' in response:
            credit_note_id = response['id']
            self.created_resources['credit_notes'].append(credit_note_id)
            self.log_test("Create Credit Note", True, f"- ID: {credit_note_id}, Number: {response.get('credit_note_number')}")
        else:
            self.log_test("Create Credit Note", False, f"- Status: {status}, Response: {response}")
            return False

        # Test 2: Get Credit Notes
        success, response, status = self.make_request('GET', 'credit-notes', token=self.admin_token)
        if success and status == 200 and isinstance(response, list):
            self.log_test("List Credit Notes", True, f"- Count: {len(response)}")
        else:
            self.log_test("List Credit Notes", False, f"- Status: {status}")

        # Test 3: Get Single Credit Note
        success, response, status = self.make_request('GET', f'credit-notes/{credit_note_id}', token=self.admin_token)
        if success and status == 200:
            self.log_test("Get Single Credit Note", True, f"- Number: {response.get('credit_note_number')}")
        else:
            self.log_test("Get Single Credit Note", False, f"- Status: {status}")

        # Test 4: Generate PDF
        success, response, status = self.make_request('GET', f'credit-notes/{credit_note_id}/pdf', token=self.admin_token)
        if success and status == 200:
            self.log_test("Generate Credit Note PDF", True, "- PDF generated")
        else:
            self.log_test("Generate Credit Note PDF", False, f"- Status: {status}")

        return True

    def test_dunning_processes(self):
        """Test Dunning Processes functionality"""
        print("\n⚠️  TESTING DUNNING PROCESSES API")
        
        if not self.created_resources['customers']:
            self.log_test("Dunning - No Customer", False, "- Need customer for dunning")
            return False

        customer_id = self.created_resources['customers'][0]
        
        # Create overdue invoice
        past_date = datetime.now(timezone.utc) - timedelta(days=15)
        overdue_invoice_data = {
            "invoice_type": "outgoing",
            "customer_id": customer_id,
            "payment_terms": "net_7",
            "due_date": past_date.isoformat(),
            "items": [
                {
                    "description": "Überfällige Rechnung",
                    "quantity": 1.0,
                    "unit_price": 500.0,
                    "tax_rate": 19.0
                }
            ],
            "notes": "Test overdue invoice"
        }
        
        success, response, status = self.make_request('POST', 'invoices', token=self.admin_token, data=overdue_invoice_data)
        if success and status == 200:
            overdue_invoice_id = response['id']
            self.created_resources['invoices'].append(overdue_invoice_id)
            
            # Set invoice to sent status
            success, response, status = self.make_request('PUT', f'invoices/{overdue_invoice_id}/status?status=sent', token=self.admin_token)
            self.log_test("Create Overdue Invoice", True, f"- ID: {overdue_invoice_id}")
        else:
            self.log_test("Create Overdue Invoice", False, f"- Status: {status}")
            return False

        # Test 1: Get Overdue Invoices
        success, response, status = self.make_request('GET', 'dunning-processes/overdue-invoices', token=self.admin_token)
        if success and status == 200 and isinstance(response, list):
            self.log_test("Get Overdue Invoices", True, f"- Count: {len(response)}")
        else:
            self.log_test("Get Overdue Invoices", False, f"- Status: {status}, Response: {response}")
            return False

        # Test 2: Create Dunning Process
        dunning_data = {
            "invoice_id": overdue_invoice_id,
            "dunning_level": "first_reminder",
            "notes": "Erste Mahnung - Test"
        }
        
        success, response, status = self.make_request('POST', 'dunning-processes', token=self.admin_token, data=dunning_data)
        if success and status == 200 and 'id' in response:
            dunning_id = response['id']
            self.created_resources['dunning_processes'].append(dunning_id)
            self.log_test("Create Dunning Process", True, f"- ID: {dunning_id}, Fee: €{response.get('dunning_fee')}")
        else:
            self.log_test("Create Dunning Process", False, f"- Status: {status}, Response: {response}")
            return False

        # Test 3: Get Dunning Processes
        success, response, status = self.make_request('GET', 'dunning-processes', token=self.admin_token)
        if success and status == 200 and isinstance(response, list):
            self.log_test("List Dunning Processes", True, f"- Count: {len(response)}")
        else:
            self.log_test("List Dunning Processes", False, f"- Status: {status}")

        return True

    def test_commission_management(self):
        """Test Commission Management functionality"""
        print("\n💰 TESTING COMMISSION MANAGEMENT API")
        
        # Test 1: Create Commission Partner
        partner_data = {
            "name": "Test Vertriebspartner",
            "email": "partner@test.de",
            "phone": "+49 123 456789",
            "commission_type": "percentage",
            "commission_rate": 5.0,
            "is_active": True
        }
        
        success, response, status = self.make_request('POST', 'commission-partners', token=self.admin_token, data=partner_data)
        if success and status == 200 and 'id' in response:
            partner_id = response['id']
            self.created_resources['commission_partners'].append(partner_id)
            self.log_test("Create Commission Partner", True, f"- ID: {partner_id}, Rate: {response.get('commission_rate')}%")
        else:
            self.log_test("Create Commission Partner", False, f"- Status: {status}, Response: {response}")
            return False

        # Test 2: Get Commission Partners
        success, response, status = self.make_request('GET', 'commission-partners', token=self.admin_token)
        if success and status == 200 and isinstance(response, list):
            self.log_test("List Commission Partners", True, f"- Count: {len(response)}")
        else:
            self.log_test("List Commission Partners", False, f"- Status: {status}")

        # Test 3: Create Commission
        if not self.created_resources['invoices']:
            self.log_test("Commission - No Invoice", False, "- Need invoice for commission")
            return False

        invoice_id = self.created_resources['invoices'][0]
        commission_data = {
            "partner_id": partner_id,
            "invoice_id": invoice_id
        }
        
        success, response, status = self.make_request('POST', 'commissions', token=self.admin_token, data=commission_data)
        if success and status == 200 and 'id' in response:
            commission_id = response['id']
            self.created_resources['commissions'].append(commission_id)
            self.log_test("Create Commission", True, f"- ID: {commission_id}, Amount: €{response.get('commission_amount')}")
        else:
            self.log_test("Create Commission", False, f"- Status: {status}, Response: {response}")
            return False

        # Test 4: Get Commissions
        success, response, status = self.make_request('GET', 'commissions', token=self.admin_token)
        if success and status == 200 and isinstance(response, list):
            self.log_test("List Commissions", True, f"- Count: {len(response)}")
        else:
            self.log_test("List Commissions", False, f"- Status: {status}")

        return True

    def run_all_tests(self):
        """Run all Phase 3 tests"""
        print("🚀 STARTING PHASE 3 BACKEND API TESTING")
        print(f"📍 Testing API at: {self.api_url}")
        print("================================================================================")
        
        if not self.setup_auth():
            print("❌ Authentication setup failed")
            return False
            
        if not self.setup_test_data():
            print("❌ Test data setup failed")
            return False
            
        self.test_credit_notes()
        self.test_dunning_processes()
        self.test_commission_management()
        
        print("\n================================================================================")
        print(f"📊 PHASE 3 RESULTS: {self.tests_passed}/{self.tests_run} tests passed")
        print(f"✅ Success Rate: {(self.tests_passed/self.tests_run)*100:.1f}%")
        
        if self.tests_passed == self.tests_run:
            print("🎉 ALL PHASE 3 TESTS PASSED!")
            return True
        else:
            print(f"⚠️  {self.tests_run - self.tests_passed} tests failed")
            return False

if __name__ == "__main__":
    tester = Phase3Tester()
    tester.run_all_tests()