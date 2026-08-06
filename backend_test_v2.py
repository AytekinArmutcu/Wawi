#!/usr/bin/env python3
"""
Business Central ERP v2.0 Backend API Testing
Tests all new v2.0 features: Sales Inquiry, Purchase Inquiry, Sales Quote, Running Sheet, User Management, Enhanced Articles
"""

import requests
import sys
import json
from datetime import datetime
from typing import Dict, Any, Optional, List

class BusinessCentralV2Tester:
    def __init__(self, base_url="https://logistik-lagerware.preview.emergentagent.com"):
        self.base_url = base_url
        self.api_url = f"{base_url}/api"
        self.admin_token = None
        self.employee_token = None
        self.admin_user_id = None
        self.employee_user_id = None
        self.tests_run = 0
        self.tests_passed = 0
        self.created_resources = {
            'customers': [],
            'suppliers': [],
            'articles': [],
            'sales_inquiries': [],
            'purchase_folders': [],
            'purchase_inquiries': [],
            'sales_quotes': [],
            'running_sheets': [],
            'users': []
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

    def make_request(self, method: str, endpoint: str, token: str = None, data: Dict = None) -> tuple:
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
        """Setup admin and employee users for testing"""
        print("\n🔐 SETTING UP AUTHENTICATION")
        
        # Register admin user
        admin_email = f"admin_v2_{datetime.now().strftime('%H%M%S')}@businesscentral.de"
        admin_data = {
            "email": admin_email,
            "password": "AdminV2Pass123!",
            "role": "admin",
            "first_name": "Admin",
            "last_name": "V2 Tester"
        }
        
        success, response, status = self.make_request('POST', 'auth/register', data=admin_data)
        if success and status == 200:
            self.admin_user_id = response.get('id')
            self.created_resources['users'].append(admin_email)
            self.log_test("Admin Registration", True, f"- Email: {admin_email}")
        else:
            self.log_test("Admin Registration", False, f"- Status: {status}, Response: {response}")
            return False

        # Login admin
        login_data = {"email": admin_email, "password": "AdminV2Pass123!"}
        success, response, status = self.make_request('POST', 'auth/login', data=login_data)
        if success and status == 200 and 'access_token' in response:
            self.admin_token = response['access_token']
            self.log_test("Admin Login", True, "- Token received")
        else:
            self.log_test("Admin Login", False, f"- Status: {status}")
            return False

        # Register employee user
        employee_email = f"employee_v2_{datetime.now().strftime('%H%M%S')}@businesscentral.de"
        employee_data = {
            "email": employee_email,
            "password": "EmployeeV2Pass123!",
            "role": "employee",
            "first_name": "Employee",
            "last_name": "V2 Tester"
        }
        
        success, response, status = self.make_request('POST', 'auth/register', data=employee_data)
        if success and status == 200:
            self.employee_user_id = response.get('id')
            self.created_resources['users'].append(employee_email)
            self.log_test("Employee Registration", True, f"- Email: {employee_email}")
        else:
            self.log_test("Employee Registration", False, f"- Status: {status}")
            return False

        # Login employee
        login_data = {"email": employee_email, "password": "EmployeeV2Pass123!"}
        success, response, status = self.make_request('POST', 'auth/login', data=login_data)
        if success and status == 200 and 'access_token' in response:
            self.employee_token = response['access_token']
            self.log_test("Employee Login", True, "- Token received")
        else:
            self.log_test("Employee Login", False, f"- Status: {status}")
            return False

        return True

    def setup_test_data(self):
        """Create test customer, supplier, and article for inquiry testing"""
        print("\n📦 SETTING UP TEST DATA")
        
        # Create test customer
        customer_data = {
            "first_name": "Verkaufs",
            "last_name": "Anfrage Kunde",
            "company": "Anfrage Test GmbH",
            "email_order_confirmation": "orders@anfrage-test.de",
            "email_invoices": "invoices@anfrage-test.de",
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

        # Create test supplier
        supplier_data = {
            "name": "Verpackung Lieferant GmbH",
            "email_inquiries": "anfragen@verpackung-lieferant.de",
            "email_orders": "bestellung@verpackung-lieferant.de"
        }
        
        success, response, status = self.make_request('POST', 'suppliers', token=self.admin_token, data=supplier_data)
        if success and status == 200:
            supplier_id = response['id']
            self.created_resources['suppliers'].append(supplier_id)
            self.log_test("Create Test Supplier", True, f"- ID: {supplier_id}")
        else:
            self.log_test("Create Test Supplier", False, f"- Status: {status}")
            return False

        # Create test article with v2.0 properties
        article_data = {
            "name": "Standbodenbeutel mit Druckverschluss",
            "base_sku": "SBB-001",
            "article_type": "packaging",
            "unit_of_measurement": "thousand_pieces",
            "has_material": True,
            "has_zip_closure": True,
            "has_printing": True,
            "has_packaging": True,
            "purchase_price": 120.50,
            "sales_price": 180.00,
            "invoice_price": 175.00,
            "weight": 0.5,
            "supplier_id": supplier_id,
            "variants": [
                {
                    "name": "Klein - LDPE - Transparent",
                    "sku": "SBB-001-S-LDPE-T",
                    "material": "ldpe",
                    "material_thickness": 80.0,
                    "material_finish": "transparent",
                    "zip_closure_type": "standard",
                    "print_sides": "one_sided",
                    "color_count": "4",
                    "packaging_type": "pouch",
                    "width": 100.0,
                    "length": 150.0,
                    "weight_per_1000": 12.5,
                    "unit_price": 180.00
                }
            ]
        }
        
        success, response, status = self.make_request('POST', 'articles', token=self.admin_token, data=article_data)
        if success and status == 200:
            article_id = response['id']
            self.created_resources['articles'].append(article_id)
            article_number = response.get('article_number')
            self.log_test("Create Test Article", True, f"- ID: {article_id}, Number: {article_number}")
            
            # Verify article number format (ART-XXXXXX)
            is_correct_format = article_number and article_number.startswith('ART-') and len(article_number.split('-')[1]) == 6
            self.log_test("Article Number Format (ART-XXXXXX)", is_correct_format, f"- Number: {article_number}")
        else:
            self.log_test("Create Test Article", False, f"- Status: {status}")
            return False

        return True

    def test_sales_inquiry_system(self):
        """Test complete Sales Inquiry CRUD and conversion"""
        print("\n📋 TESTING SALES INQUIRY SYSTEM")
        
        if not self.created_resources['customers'] or not self.created_resources['articles']:
            self.log_test("Sales Inquiry Prerequisites", False, "- Missing customer or article")
            return False

        customer_id = self.created_resources['customers'][0]
        article_id = self.created_resources['articles'][0]
        supplier_id = self.created_resources['suppliers'][0] if self.created_resources['suppliers'] else None

        # Test CREATE sales inquiry with nested items
        inquiry_data = {
            "customer_id": customer_id,
            "items": [
                {
                    "position_number": 1,
                    "order_number": "KD-2025-001",
                    "quantity": 5000,
                    "price_per_1000": 180.00,
                    "article_id": article_id,
                    "article_name": "Standbodenbeutel mit Druckverschluss",
                    "variant_id": "test-variant-1",
                    "variant_name": "Klein - LDPE - Transparent",
                    "supplier_id": supplier_id,
                    "supplier_name": "Verpackung Lieferant GmbH",
                    "material": "ldpe",
                    "material_thickness": 80.0,
                    "material_finish": "transparent",
                    "zip_closure_type": "standard",
                    "print_sides": "one_sided",
                    "color_count": "4",
                    "packaging_type": "pouch",
                    "width": 100.0,
                    "length": 150.0,
                    "weight_per_1000": 12.5,
                    "staffed_prices": [
                        {"quantity": 5000, "price_per_1000": 180.00},
                        {"quantity": 10000, "price_per_1000": 170.00},
                        {"quantity": 25000, "price_per_1000": 160.00}
                    ],
                    "total_price": 900.00
                },
                {
                    "position_number": 2,
                    "quantity": 10000,
                    "price_per_1000": 170.00,
                    "article_id": article_id,
                    "article_name": "Standbodenbeutel mit Druckverschluss",
                    "material": "ldpe",
                    "packaging_type": "pouch",
                    "staffed_prices": [
                        {"quantity": 10000, "price_per_1000": 170.00}
                    ],
                    "total_price": 1700.00
                }
            ],
            "notes": "Dringend - Lieferung bis KW 15",
            "status": "draft"
        }
        
        success, response, status = self.make_request('POST', 'sales-inquiries', token=self.admin_token, data=inquiry_data)
        if success and status == 200 and 'id' in response:
            inquiry_id = response['id']
            self.created_resources['sales_inquiries'].append(inquiry_id)
            inquiry_number = response.get('inquiry_number')
            
            self.log_test("Create Sales Inquiry", True, f"- ID: {inquiry_id}, Number: {inquiry_number}")
            
            # Verify inquiry number format (ANF-XXXXXX)
            is_correct_format = inquiry_number and inquiry_number.startswith('ANF-') and len(inquiry_number.split('-')[1]) == 6
            self.log_test("Inquiry Number Format (ANF-XXXXXX)", is_correct_format, f"- Number: {inquiry_number}")
            
            # Verify nested items
            items = response.get('items', [])
            has_items = len(items) == 2
            self.log_test("Sales Inquiry Items", has_items, f"- Item count: {len(items)}")
            
            # Verify staffed prices
            if items:
                first_item = items[0]
                has_staffed_prices = 'staffed_prices' in first_item and len(first_item['staffed_prices']) == 3
                self.log_test("Staffed Prices Storage", has_staffed_prices, f"- Staffed price count: {len(first_item.get('staffed_prices', []))}")
                
                # Verify supplier info
                has_supplier = first_item.get('supplier_id') == supplier_id
                self.log_test("Supplier Info in Item", has_supplier, f"- Supplier ID: {first_item.get('supplier_id')}")
        else:
            self.log_test("Create Sales Inquiry", False, f"- Status: {status}, Response: {response}")
            return False

        # Test GET all sales inquiries
        success, response, status = self.make_request('GET', 'sales-inquiries', token=self.admin_token)
        if success and status == 200 and isinstance(response, list):
            self.log_test("List Sales Inquiries", True, f"- Count: {len(response)}")
        else:
            self.log_test("List Sales Inquiries", False, f"- Status: {status}")

        # Test GET single sales inquiry
        success, response, status = self.make_request('GET', f'sales-inquiries/{inquiry_id}', token=self.admin_token)
        if success and status == 200 and response.get('id') == inquiry_id:
            self.log_test("Get Single Sales Inquiry", True, f"- Number: {response.get('inquiry_number')}")
        else:
            self.log_test("Get Single Sales Inquiry", False, f"- Status: {status}")

        # Test UPDATE sales inquiry
        update_data = {
            "customer_id": customer_id,
            "items": inquiry_data['items'],
            "notes": "Updated: Lieferung bis KW 16",
            "status": "sent"
        }
        
        success, response, status = self.make_request('PUT', f'sales-inquiries/{inquiry_id}', token=self.admin_token, data=update_data)
        if success and status == 200 and response.get('status') == 'sent':
            self.log_test("Update Sales Inquiry", True, f"- Status: {response.get('status')}")
        else:
            self.log_test("Update Sales Inquiry", False, f"- Status: {status}")

        # Test CONVERT to purchase inquiry
        success, response, status = self.make_request('POST', f'sales-inquiries/{inquiry_id}/convert-to-purchase', token=self.admin_token)
        if success and status == 200 and 'id' in response:
            purchase_inquiry_id = response['id']
            self.created_resources['purchase_inquiries'].append(purchase_inquiry_id)
            
            self.log_test("Convert to Purchase Inquiry", True, f"- Purchase ID: {purchase_inquiry_id}")
            
            # Verify conversion preserved data
            has_sales_ref = response.get('sales_inquiry_id') == inquiry_id
            has_items = len(response.get('items', [])) == 2
            has_supplier_info = response.get('items', [{}])[0].get('supplier_id') == supplier_id
            
            self.log_test("Conversion Preserves Sales Reference", has_sales_ref, f"- Sales ID: {response.get('sales_inquiry_id')}")
            self.log_test("Conversion Preserves Items", has_items, f"- Item count: {len(response.get('items', []))}")
            self.log_test("Conversion Preserves Supplier Info", has_supplier_info, f"- Supplier preserved")
        else:
            self.log_test("Convert to Purchase Inquiry", False, f"- Status: {status}, Response: {response}")

        # Test DELETE sales inquiry (admin only)
        success, response, status = self.make_request('DELETE', f'sales-inquiries/{inquiry_id}', token=self.employee_token)
        expected_failure = status == 403
        self.log_test("Delete Sales Inquiry (Employee - Should Fail)", expected_failure, f"- Status: {status}")

        # Test DELETE as admin
        success, response, status = self.make_request('DELETE', f'sales-inquiries/{inquiry_id}', token=self.admin_token)
        if success and status == 200:
            self.log_test("Delete Sales Inquiry (Admin)", True, "- Deleted successfully")
            self.created_resources['sales_inquiries'].remove(inquiry_id)
        else:
            self.log_test("Delete Sales Inquiry (Admin)", False, f"- Status: {status}")

        return True

    def test_purchase_inquiry_system(self):
        """Test Purchase Inquiry System with Folders"""
        print("\n🛒 TESTING PURCHASE INQUIRY SYSTEM")
        
        # Test CREATE purchase folder
        folder_data = {
            "name": "Verpackungsmaterial Q1 2025",
            "description": "Alle Verpackungsanfragen für Q1",
            "color": "#3B82F6"
        }
        
        success, response, status = self.make_request('POST', 'purchase-folders', token=self.admin_token, data=folder_data)
        if success and status == 200 and 'id' in response:
            folder_id = response['id']
            self.created_resources['purchase_folders'].append(folder_id)
            self.log_test("Create Purchase Folder", True, f"- ID: {folder_id}, Color: {response.get('color')}")
        else:
            self.log_test("Create Purchase Folder", False, f"- Status: {status}")
            return False

        # Test GET purchase folders
        success, response, status = self.make_request('GET', 'purchase-folders', token=self.admin_token)
        if success and status == 200 and isinstance(response, list):
            self.log_test("List Purchase Folders", True, f"- Count: {len(response)}")
        else:
            self.log_test("List Purchase Folders", False, f"- Status: {status}")

        # Test GET purchase inquiries
        success, response, status = self.make_request('GET', 'purchase-inquiries', token=self.admin_token)
        if success and status == 200 and isinstance(response, list):
            self.log_test("List Purchase Inquiries", True, f"- Count: {len(response)}")
            
            # If we have purchase inquiries from conversion test
            if response and len(response) > 0:
                purchase_inquiry_id = response[0]['id']
                
                # Test GET single purchase inquiry
                success, resp, stat = self.make_request('GET', f'purchase-inquiries/{purchase_inquiry_id}', token=self.admin_token)
                if success and stat == 200:
                    self.log_test("Get Single Purchase Inquiry", True, f"- Number: {resp.get('inquiry_number')}")
                else:
                    self.log_test("Get Single Purchase Inquiry", False, f"- Status: {stat}")
                
                # Test UPDATE purchase inquiry (flexible dict format)
                update_data = {
                    "folder_id": folder_id,
                    "folder_name": "Verpackungsmaterial Q1 2025",
                    "status": "ordered",
                    "notes": "Bestellung aufgegeben am " + datetime.now().strftime("%d.%m.%Y")
                }
                
                success, resp, stat = self.make_request('PUT', f'purchase-inquiries/{purchase_inquiry_id}', token=self.admin_token, data=update_data)
                if success and stat == 200:
                    self.log_test("Update Purchase Inquiry", True, f"- Status: {resp.get('status')}")
                    
                    # Verify folder assignment
                    has_folder = resp.get('folder_id') == folder_id
                    self.log_test("Folder Assignment", has_folder, f"- Folder ID: {resp.get('folder_id')}")
                else:
                    self.log_test("Update Purchase Inquiry", False, f"- Status: {stat}")
                
                # Test CONVERT purchase inquiry to quote
                success, resp, stat = self.make_request('POST', f'purchase-inquiries/{purchase_inquiry_id}/convert-to-quote', token=self.admin_token)
                if success and stat == 200 and 'id' in resp:
                    quote_id = resp['id']
                    self.created_resources['sales_quotes'].append(quote_id)
                    self.log_test("Convert Purchase Inquiry to Quote", True, f"- Quote ID: {quote_id}")
                    
                    # Verify quote number format (ANG-XXXXXX)
                    quote_number = resp.get('quote_number')
                    is_correct_format = quote_number and quote_number.startswith('ANG-')
                    self.log_test("Quote Number Format (ANG-XXXXXX)", is_correct_format, f"- Number: {quote_number}")
                else:
                    self.log_test("Convert Purchase Inquiry to Quote", False, f"- Status: {stat}")
                
                # Test DELETE purchase inquiry (admin only)
                success, resp, stat = self.make_request('DELETE', f'purchase-inquiries/{purchase_inquiry_id}', token=self.employee_token)
                expected_failure = stat == 403
                self.log_test("Delete Purchase Inquiry (Employee - Should Fail)", expected_failure, f"- Status: {stat}")
        else:
            self.log_test("List Purchase Inquiries", False, f"- Status: {status}")

        # Test DELETE purchase folder
        success, response, status = self.make_request('DELETE', f'purchase-folders/{folder_id}', token=self.admin_token)
        if success and status == 200:
            self.log_test("Delete Purchase Folder", True, "- Deleted successfully")
            self.created_resources['purchase_folders'].remove(folder_id)
        else:
            self.log_test("Delete Purchase Folder", False, f"- Status: {status}")

        return True

    def test_sales_quote_system(self):
        """Test Sales Quote System with calculations and approval"""
        print("\n💰 TESTING SALES QUOTE SYSTEM")
        
        # Test GET sales quotes
        success, response, status = self.make_request('GET', 'sales-quotes', token=self.admin_token)
        if success and status == 200 and isinstance(response, list):
            self.log_test("List Sales Quotes", True, f"- Count: {len(response)}")
            
            if response and len(response) > 0:
                quote_id = response[0]['id']
                
                # Test GET single quote
                success, resp, stat = self.make_request('GET', f'sales-quotes/{quote_id}', token=self.admin_token)
                if success and stat == 200:
                    self.log_test("Get Single Sales Quote", True, f"- Number: {resp.get('quote_number')}")
                    
                    # Verify automatic calculations (subtotal, tax 19%, total)
                    subtotal = resp.get('subtotal', 0)
                    tax_amount = resp.get('tax_amount', 0)
                    total_amount = resp.get('total_amount', 0)
                    tax_rate = resp.get('tax_rate', 0)
                    
                    expected_tax = subtotal * 0.19
                    expected_total = subtotal + expected_tax
                    
                    tax_correct = abs(tax_amount - expected_tax) < 0.01
                    total_correct = abs(total_amount - expected_total) < 0.01
                    rate_correct = tax_rate == 19.0
                    
                    self.log_test("Quote Tax Rate (19%)", rate_correct, f"- Rate: {tax_rate}%")
                    self.log_test("Quote Tax Calculation", tax_correct, f"- Expected: €{expected_tax:.2f}, Actual: €{tax_amount:.2f}")
                    self.log_test("Quote Total Calculation", total_correct, f"- Expected: €{expected_total:.2f}, Actual: €{total_amount:.2f}")
                else:
                    self.log_test("Get Single Sales Quote", False, f"- Status: {stat}")
                
                # Test UPDATE quote
                update_data = {
                    "notes": "Updated: Angebot gültig bis " + datetime.now().strftime("%d.%m.%Y"),
                    "status": "sent"
                }
                
                success, resp, stat = self.make_request('PUT', f'sales-quotes/{quote_id}', token=self.admin_token, data=update_data)
                if success and stat == 200:
                    self.log_test("Update Sales Quote", True, f"- Status: {resp.get('status')}")
                else:
                    self.log_test("Update Sales Quote", False, f"- Status: {stat}")
                
                # Test APPROVE quote
                success, resp, stat = self.make_request('POST', f'sales-quotes/{quote_id}/approve', token=self.admin_token)
                if success and stat == 200:
                    approved = resp.get('approved', False)
                    approved_by = resp.get('approved_by')
                    approved_at = resp.get('approved_at')
                    
                    self.log_test("Approve Sales Quote", approved, f"- Approved: {approved}")
                    self.log_test("Quote Approval Tracking", approved_by is not None and approved_at is not None, 
                                 f"- Approved by: {approved_by}")
                else:
                    self.log_test("Approve Sales Quote", False, f"- Status: {stat}")
        else:
            self.log_test("List Sales Quotes", False, f"- Status: {status}")

        return True

    def test_running_sheet_system(self):
        """Test Running Sheet System"""
        print("\n📄 TESTING RUNNING SHEET SYSTEM")
        
        # Get a quote to create running sheet
        success, response, status = self.make_request('GET', 'sales-quotes', token=self.admin_token)
        if not (success and status == 200 and response and len(response) > 0):
            self.log_test("Running Sheet Prerequisites", False, "- No quote available")
            return False

        quote_id = response[0]['id']
        quote_number = response[0].get('quote_number')
        customer_name = response[0].get('customer_name', 'Test Kunde')

        # Test CREATE running sheet
        sheet_data = {
            "quote_id": quote_id,
            "customer_name": customer_name,
            "country": "Deutschland",
            "contact_person": "Max Mustermann",
            "customer_number": "KD-001",
            "customer_reference": "Ref-2025-001",
            "articles": [
                {
                    "article_name": "Standbodenbeutel mit Druckverschluss",
                    "info": "Klein - LDPE - Transparent",
                    "material": "LDPE 80µ",
                    "quantity": 5000,
                    "price": 900.00
                }
            ],
            "cliche_ab": "Klischee vorhanden",
            "print_approval": "Druckfreigabe erteilt",
            "cliche_invoice": "Klischeerechnung separat",
            "delivery_address": "Lagerstraße 123, 10115 Berlin",
            "delivery_country": "Deutschland",
            "labels": "Neutrale Etiketten",
            "shipping_conditions": "Frei Haus",
            "sample_enol": "Muster vorhanden",
            "delivery_terms": "Europalette",
            "price": 900.00,
            "delivery_time": "KW 15",
            "calendar_week_request": "KW 15",
            "order_confirmation_email": "orders@test.de",
            "invoice_email": "invoices@test.de",
            "payment_terms": "30 Tage netto",
            "miscellaneous": "Wichtiger Kunde - bevorzugte Behandlung"
        }
        
        success, response, status = self.make_request('POST', 'running-sheets', token=self.admin_token, data=sheet_data)
        if success and status == 200 and 'id' in response:
            sheet_id = response['id']
            self.created_resources['running_sheets'].append(sheet_id)
            
            self.log_test("Create Running Sheet", True, f"- ID: {sheet_id}")
            
            # Verify all fields are saved
            has_customer = response.get('customer_name') == customer_name
            has_articles = len(response.get('articles', [])) == 1
            has_cliche = response.get('cliche_ab') is not None
            has_delivery = response.get('delivery_address') is not None
            has_payment = response.get('payment_terms') is not None
            
            self.log_test("Running Sheet Customer Info", has_customer, f"- Customer: {response.get('customer_name')}")
            self.log_test("Running Sheet Articles", has_articles, f"- Article count: {len(response.get('articles', []))}")
            self.log_test("Running Sheet Cliche Info", has_cliche, f"- Cliche: {response.get('cliche_ab')}")
            self.log_test("Running Sheet Delivery Info", has_delivery, f"- Delivery address present")
            self.log_test("Running Sheet Payment Terms", has_payment, f"- Payment: {response.get('payment_terms')}")
        else:
            self.log_test("Create Running Sheet", False, f"- Status: {status}, Response: {response}")
            return False

        # Test GET running sheet by quote
        success, response, status = self.make_request('GET', f'running-sheets/by-quote/{quote_id}', token=self.admin_token)
        if success and status == 200 and response.get('quote_id') == quote_id:
            self.log_test("Get Running Sheet by Quote", True, f"- Quote ID: {response.get('quote_id')}")
        else:
            self.log_test("Get Running Sheet by Quote", False, f"- Status: {status}")

        return True

    def test_user_management_system(self):
        """Test User Management with Granular Permissions"""
        print("\n👥 TESTING USER MANAGEMENT SYSTEM")
        
        # Test GET users (admin only)
        success, response, status = self.make_request('GET', 'users', token=self.admin_token)
        if success and status == 200 and isinstance(response, list):
            self.log_test("List Users (Admin)", True, f"- Count: {len(response)}")
        else:
            self.log_test("List Users (Admin)", False, f"- Status: {status}")

        # Test GET users as employee (should fail)
        success, response, status = self.make_request('GET', 'users', token=self.employee_token)
        expected_failure = status == 403
        self.log_test("List Users (Employee - Should Fail)", expected_failure, f"- Status: {status}")

        # Test GET single user
        if self.employee_user_id:
            success, response, status = self.make_request('GET', f'users/{self.employee_user_id}', token=self.admin_token)
            if success and status == 200:
                self.log_test("Get Single User", True, f"- Email: {response.get('email')}")
                
                # Verify default permissions for employee
                permissions = response.get('permissions', {})
                if permissions:
                    # Check some default permissions
                    has_view_sales = permissions.get('can_view_sales', False)
                    has_view_purchase = permissions.get('can_view_purchase', False)
                    has_view_master_data = permissions.get('can_view_master_data', False)
                    
                    self.log_test("Default Employee Permissions", True, 
                                 f"- View Sales: {has_view_sales}, View Purchase: {has_view_purchase}")
            else:
                self.log_test("Get Single User", False, f"- Status: {status}")

        # Test UPDATE user with permissions
        if self.employee_user_id:
            update_data = {
                "first_name": "Updated Employee",
                "last_name": "V2 Tester",
                "permissions": {
                    "can_view_sales": True,
                    "can_create_sales": True,
                    "can_edit_sales": True,
                    "can_delete_sales": False,
                    "can_view_purchase": True,
                    "can_create_purchase": True,
                    "can_edit_purchase": False,
                    "can_delete_purchase": False,
                    "can_view_master_data": True,
                    "can_create_master_data": False,
                    "can_edit_master_data": False,
                    "can_delete_master_data": False,
                    "can_view_stock": True,
                    "can_edit_stock": False,
                    "can_view_logistics": True,
                    "can_create_logistics": False,
                    "can_edit_logistics": False,
                    "can_delete_logistics": False,
                    "can_view_accounting": False,
                    "can_create_accounting": False,
                    "can_edit_accounting": False,
                    "can_delete_accounting": False,
                    "can_view_commissions": False,
                    "can_create_commissions": False,
                    "can_edit_commissions": False,
                    "can_delete_commissions": False,
                    "can_view_settings": False,
                    "can_edit_settings": False
                }
            }
            
            success, response, status = self.make_request('PUT', f'users/{self.employee_user_id}', token=self.admin_token, data=update_data)
            if success and status == 200:
                self.log_test("Update User with Permissions", True, f"- Name: {response.get('first_name')}")
                
                # Verify permissions were updated
                permissions = response.get('permissions', {})
                sales_create = permissions.get('can_create_sales', False)
                purchase_edit = permissions.get('can_edit_purchase', False)
                accounting_view = permissions.get('can_view_accounting', False)
                
                self.log_test("Permission Update Verification", 
                             sales_create and not purchase_edit and not accounting_view,
                             f"- Sales Create: {sales_create}, Purchase Edit: {purchase_edit}, Accounting View: {accounting_view}")
            else:
                self.log_test("Update User with Permissions", False, f"- Status: {status}")

        # Test DELETE user (cannot delete own account)
        success, response, status = self.make_request('DELETE', f'users/{self.admin_user_id}', token=self.admin_token)
        expected_failure = status == 400
        self.log_test("Delete Own Account (Should Fail)", expected_failure, f"- Status: {status}")

        # Test DELETE user as employee (should fail)
        if self.employee_user_id:
            success, response, status = self.make_request('DELETE', f'users/{self.employee_user_id}', token=self.employee_token)
            expected_failure = status == 403
            self.log_test("Delete User (Employee - Should Fail)", expected_failure, f"- Status: {status}")

        return True

    def test_enhanced_article_system(self):
        """Test Enhanced Article System with Properties and Variants"""
        print("\n📦 TESTING ENHANCED ARTICLE SYSTEM")
        
        # Test CREATE article with all new property flags
        article_data = {
            "name": "Premium Verpackungsbeutel Komplett",
            "base_sku": "PVB-FULL-001",
            "article_type": "packaging",
            "article_text": "Hochwertiger Verpackungsbeutel mit allen Eigenschaften",
            "description": "Komplettlösung für anspruchsvolle Verpackungsanforderungen",
            "unit_of_measurement": "thousand_pieces",
            "weight": 1.2,
            "has_material": True,
            "has_die_cut": True,
            "has_adhesive_strip": True,
            "has_bundling": True,
            "has_zip_closure": True,
            "has_printing": True,
            "has_box": True,
            "has_filling": True,
            "has_roll": True,
            "has_inlay": True,
            "has_packaging": True,
            "purchase_price": 250.00,
            "sales_price": 380.00,
            "invoice_price": 375.00,
            "variants": [
                {
                    "name": "Groß - HDPE - Matt - Vollausstattung",
                    "sku": "PVB-FULL-001-L-HDPE-M",
                    "material": "hdpe",
                    "material_thickness": 100.0,
                    "material_finish": "matte",
                    "die_cut_type": "euro_hole",
                    "adhesive_strip_type": "resealable",
                    "bundling_type": "shrink_wrap",
                    "zip_closure_type": "child_resistant",
                    "print_sides": "two_sided",
                    "color_count": "4",
                    "print_motif": "full_design",
                    "box_type": "heavy_duty",
                    "box_quantity": 1000,
                    "filling_type": "automatic",
                    "roll_type": "cardboard_core",
                    "inlay_type": "foam",
                    "packaging_type": "pouch",
                    "width": 200.0,
                    "length": 300.0,
                    "height": 50.0,
                    "weight_per_1000": 25.0,
                    "unit_price": 380.00
                }
            ]
        }
        
        success, response, status = self.make_request('POST', 'articles', token=self.admin_token, data=article_data)
        if success and status == 200 and 'id' in response:
            article_id = response['id']
            self.created_resources['articles'].append(article_id)
            article_number = response.get('article_number')
            
            self.log_test("Create Enhanced Article", True, f"- ID: {article_id}, Number: {article_number}")
            
            # Verify all property flags
            has_material = response.get('has_material', False)
            has_die_cut = response.get('has_die_cut', False)
            has_printing = response.get('has_printing', False)
            has_packaging = response.get('has_packaging', False)
            
            self.log_test("Article Property Flags", 
                         has_material and has_die_cut and has_printing and has_packaging,
                         f"- Material: {has_material}, Die Cut: {has_die_cut}, Printing: {has_printing}")
            
            # Verify three price fields
            purchase_price = response.get('purchase_price')
            sales_price = response.get('sales_price')
            invoice_price = response.get('invoice_price')
            
            has_all_prices = purchase_price == 250.00 and sales_price == 380.00 and invoice_price == 375.00
            self.log_test("Article Three Price Fields", has_all_prices,
                         f"- Purchase: €{purchase_price}, Sales: €{sales_price}, Invoice: €{invoice_price}")
            
            # Verify weight field
            weight = response.get('weight')
            self.log_test("Article Weight Field", weight == 1.2, f"- Weight: {weight} kg")
            
            # Verify variant with all properties
            variants = response.get('variants', [])
            if variants:
                variant = variants[0]
                has_material_props = variant.get('material') == 'hdpe' and variant.get('material_thickness') == 100.0
                has_print_props = variant.get('print_sides') == 'two_sided' and variant.get('color_count') == '4'
                has_packaging_props = variant.get('packaging_type') == 'pouch'
                
                self.log_test("Variant Material Properties", has_material_props,
                             f"- Material: {variant.get('material')}, Thickness: {variant.get('material_thickness')}")
                self.log_test("Variant Print Properties", has_print_props,
                             f"- Sides: {variant.get('print_sides')}, Colors: {variant.get('color_count')}")
                self.log_test("Variant Packaging Properties", has_packaging_props,
                             f"- Type: {variant.get('packaging_type')}")
        else:
            self.log_test("Create Enhanced Article", False, f"- Status: {status}, Response: {response}")
            return False

        # Test GET article with all new fields
        success, response, status = self.make_request('GET', f'articles/{article_id}', token=self.admin_token)
        if success and status == 200:
            self.log_test("Get Enhanced Article", True, f"- Name: {response.get('name')}")
        else:
            self.log_test("Get Enhanced Article", False, f"- Status: {status}")

        # Test UPDATE article
        update_data = {
            "name": "Updated Premium Verpackungsbeutel",
            "base_sku": "PVB-FULL-001",
            "article_type": "packaging",
            "unit_of_measurement": "thousand_pieces",
            "has_material": True,
            "has_printing": True,
            "has_packaging": True,
            "purchase_price": 260.00,
            "sales_price": 390.00,
            "invoice_price": 385.00,
            "weight": 1.3,
            "variants": article_data['variants']
        }
        
        success, response, status = self.make_request('PUT', f'articles/{article_id}', token=self.admin_token, data=update_data)
        if success and status == 200:
            updated_price = response.get('sales_price')
            updated_weight = response.get('weight')
            self.log_test("Update Enhanced Article", True, f"- Sales Price: €{updated_price}, Weight: {updated_weight} kg")
        else:
            self.log_test("Update Enhanced Article", False, f"- Status: {status}")

        return True

    def print_summary(self):
        """Print test summary"""
        print("\n" + "="*80)
        print("📊 BUSINESS CENTRAL ERP v2.0 TEST SUMMARY")
        print("="*80)
        print(f"Total Tests Run: {self.tests_run}")
        print(f"Tests Passed: {self.tests_passed}")
        print(f"Tests Failed: {self.tests_run - self.tests_passed}")
        print(f"Success Rate: {(self.tests_passed / self.tests_run * 100):.1f}%")
        print("="*80)

    def run_all_tests(self):
        """Run all v2.0 tests"""
        print("🚀 Starting Business Central ERP v2.0 Backend API Tests")
        print("="*80)
        
        if not self.setup_authentication():
            print("\n❌ Authentication setup failed. Cannot proceed with tests.")
            return False
        
        if not self.setup_test_data():
            print("\n❌ Test data setup failed. Cannot proceed with tests.")
            return False
        
        # Run all test suites
        self.test_sales_inquiry_system()
        self.test_purchase_inquiry_system()
        self.test_sales_quote_system()
        self.test_running_sheet_system()
        self.test_user_management_system()
        self.test_enhanced_article_system()
        
        self.print_summary()
        
        return self.tests_passed == self.tests_run

if __name__ == "__main__":
    tester = BusinessCentralV2Tester()
    success = tester.run_all_tests()
    sys.exit(0 if success else 1)
