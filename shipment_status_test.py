#!/usr/bin/env python3
"""
Focused test for Shipment Status Update functionality
Testing the specific issue reported in test_result.md
"""

import requests
import json
from datetime import datetime

class ShipmentStatusTester:
    def __init__(self, base_url="https://logistik-lagerware.preview.emergentagent.com"):
        self.base_url = base_url
        self.api_url = f"{base_url}/api"
        self.admin_token = None
        self.test_shipment_id = None

    def log_test(self, name: str, success: bool, details: str = ""):
        """Log test results"""
        if success:
            print(f"✅ {name} - PASSED {details}")
        else:
            print(f"❌ {name} - FAILED {details}")
        return success

    def make_request(self, method: str, endpoint: str, token: str = None, data: dict = None) -> tuple[bool, dict, int]:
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
        admin_email = f"shipment_test_{datetime.now().strftime('%H%M%S')}@test.de"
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

    def create_test_shipment(self):
        """Create a test shipment for status updates"""
        print("\n📦 CREATING TEST SHIPMENT")
        
        # First get transport providers
        success, response, status = self.make_request('GET', 'transport-providers', token=self.admin_token)
        if not success or status != 200 or not response:
            self.log_test("Get Transport Providers", False, f"- Status: {status}")
            return False
        
        transport_provider_id = response[0]['id']
        
        # Get customers
        success, response, status = self.make_request('GET', 'customers', token=self.admin_token)
        if not success or status != 200 or not response:
            self.log_test("Get Customers", False, f"- Status: {status}")
            return False
        
        customer_id = response[0]['id']
        
        # Create test shipment
        shipment_data = {
            "shipment_type": "outgoing",
            "customer_id": customer_id,
            "transport_provider_id": transport_provider_id,
            "from_address": {
                "name": "Test Sender",
                "street": "Senderstraße 123",
                "city": "Berlin",
                "postal_code": "10115",
                "country": "Deutschland"
            },
            "to_address": {
                "name": "Test Empfänger",
                "street": "Empfängerstraße 456",
                "city": "München",
                "postal_code": "80331",
                "country": "Deutschland"
            },
            "estimated_weight": 2.5,
            "dimensions": {"length": 30, "width": 20, "height": 15},
            "transport_cost": 15.50,
            "notes": "Test shipment for status update testing"
        }
        
        success, response, status = self.make_request('POST', 'shipments', token=self.admin_token, data=shipment_data)
        if success and status == 200 and 'id' in response:
            self.test_shipment_id = response['id']
            self.log_test("Create Test Shipment", True, f"- ID: {self.test_shipment_id}")
            return True
        else:
            self.log_test("Create Test Shipment", False, f"- Status: {status}, Response: {response}")
            return False

    def test_shipment_status_updates(self):
        """Test the shipment status update workflow"""
        print("\n🔄 TESTING SHIPMENT STATUS UPDATES")
        
        if not self.test_shipment_id:
            self.log_test("No Test Shipment", False, "- Need shipment ID")
            return False
        
        # Test status workflow: planned -> confirmed -> in_transit -> delivered
        status_workflow = [
            ("confirmed", "Confirmed status update"),
            ("in_transit", "In transit status update"),
            ("delivered", "Delivered status update")
        ]
        
        for new_status, description in status_workflow:
            print(f"\n  Testing {new_status} status update...")
            
            # Test with new JSON body format
            status_data = {"status": new_status}
            
            success, response, status_code = self.make_request(
                'PUT', 
                f'shipments/{self.test_shipment_id}/status', 
                token=self.admin_token, 
                data=status_data
            )
            
            if success and status_code == 200:
                self.log_test(f"Update Status to {new_status}", True, f"- Response: {response}")
                
                # Verify the status was actually updated by getting the shipment
                success_get, get_response, get_status = self.make_request(
                    'GET', 
                    f'shipments/{self.test_shipment_id}', 
                    token=self.admin_token
                )
                
                if success_get and get_status == 200:
                    actual_status = get_response.get('status')
                    status_correct = actual_status == new_status
                    self.log_test(f"Verify {new_status} Status", status_correct, f"- Actual: {actual_status}")
                    
                    # Check if dates were updated properly
                    if new_status == "in_transit":
                        has_pickup_date = get_response.get('actual_pickup_date') is not None
                        self.log_test("Pickup Date Updated", has_pickup_date, f"- Date: {get_response.get('actual_pickup_date')}")
                    elif new_status == "delivered":
                        has_delivery_date = get_response.get('actual_delivery_date') is not None
                        self.log_test("Delivery Date Updated", has_delivery_date, f"- Date: {get_response.get('actual_delivery_date')}")
                else:
                    self.log_test(f"Verify {new_status} Status", False, f"- Get Status: {get_status}")
            else:
                self.log_test(f"Update Status to {new_status}", False, f"- Status: {status_code}, Response: {response}")
                
                # Print detailed error information
                if response:
                    print(f"    Error details: {response}")

    def test_status_with_tracking_number(self):
        """Test status update with tracking number"""
        print("\n📋 TESTING STATUS UPDATE WITH TRACKING NUMBER")
        
        if not self.test_shipment_id:
            self.log_test("No Test Shipment", False, "- Need shipment ID")
            return False
        
        # Test updating status with tracking number
        status_data = {
            "status": "in_transit",
            "tracking_number": "1Z999AA1234567890"
        }
        
        success, response, status_code = self.make_request(
            'PUT', 
            f'shipments/{self.test_shipment_id}/status', 
            token=self.admin_token, 
            data=status_data
        )
        
        if success and status_code == 200:
            self.log_test("Update Status with Tracking", True, f"- Response: {response}")
            
            # Verify tracking number was set
            success_get, get_response, get_status = self.make_request(
                'GET', 
                f'shipments/{self.test_shipment_id}', 
                token=self.admin_token
            )
            
            if success_get and get_status == 200:
                tracking_number = get_response.get('tracking_number')
                tracking_correct = tracking_number == "1Z999AA1234567890"
                self.log_test("Verify Tracking Number", tracking_correct, f"- Tracking: {tracking_number}")
            else:
                self.log_test("Verify Tracking Number", False, f"- Get Status: {get_status}")
        else:
            self.log_test("Update Status with Tracking", False, f"- Status: {status_code}, Response: {response}")

    def run_tests(self):
        """Run all shipment status tests"""
        print("🚀 STARTING SHIPMENT STATUS UPDATE TESTING")
        print("📍 Testing API at:", self.api_url)
        print("=" * 80)
        
        # Setup authentication
        if not self.setup_authentication():
            print("❌ Authentication setup failed, aborting tests")
            return False
        
        # Create test shipment
        if not self.create_test_shipment():
            print("❌ Test shipment creation failed, aborting tests")
            return False
        
        # Test status updates
        self.test_shipment_status_updates()
        
        # Test status with tracking number
        self.test_status_with_tracking_number()
        
        print("\n" + "=" * 80)
        print("✅ SHIPMENT STATUS UPDATE TESTING COMPLETED")

if __name__ == "__main__":
    tester = ShipmentStatusTester()
    tester.run_tests()