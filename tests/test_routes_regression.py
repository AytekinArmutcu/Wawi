"""
Regression Test Suite for ERP Routes Refactoring
Tests all 10 route modules after the monolithic all_routes.py was split into modular files.

Modules tested:
- auth: Login, user management
- dashboard: Statistics
- customers: CRUD operations
- suppliers: CRUD operations
- articles: CRUD, variants, stock
- invoices: CRUD, credit notes, dunning, cost centers, commissions
- sales: Inquiries, quotes, folders, running sheets
- purchase: Inquiries, orders, folders, production plan
- logistics: Transport providers, shipments, packing lists, goods receipts
- settings: Company settings, product settings, note templates
"""
import pytest
import requests
import os
from datetime import datetime

# Get BASE_URL from environment
BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

# Test credentials
TEST_EMAIL = "admin@test.de"
TEST_PASSWORD = "admin123"


class TestAuthModule:
    """Test auth.py routes - Login and user management"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
    
    def test_login_success(self):
        """Test POST /api/auth/login with valid credentials"""
        response = self.session.post(f"{BASE_URL}/api/auth/login", json={
            "email": TEST_EMAIL,
            "password": TEST_PASSWORD
        })
        assert response.status_code == 200, f"Login failed: {response.text}"
        data = response.json()
        assert "access_token" in data
        assert "user" in data
        assert data["user"]["email"] == TEST_EMAIL
        assert data["user"]["role"] == "admin"
    
    def test_login_invalid_credentials(self):
        """Test POST /api/auth/login with invalid credentials"""
        response = self.session.post(f"{BASE_URL}/api/auth/login", json={
            "email": "wrong@test.de",
            "password": "wrongpassword"
        })
        assert response.status_code == 401


class TestDashboardModule:
    """Test dashboard.py routes - Dashboard statistics"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
        # Login to get token
        response = self.session.post(f"{BASE_URL}/api/auth/login", json={
            "email": TEST_EMAIL,
            "password": TEST_PASSWORD
        })
        if response.status_code == 200:
            token = response.json().get("access_token")
            self.session.headers.update({"Authorization": f"Bearer {token}"})
    
    def test_get_dashboard_stats(self):
        """Test GET /api/dashboard - Get dashboard statistics"""
        response = self.session.get(f"{BASE_URL}/api/dashboard")
        assert response.status_code == 200, f"Dashboard failed: {response.text}"
        data = response.json()
        # Verify expected fields exist
        assert "total_articles" in data
        assert "total_suppliers" in data
        assert "total_customers" in data
        assert "total_invoices" in data


class TestCustomersModule:
    """Test customers.py routes - Customer CRUD"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
        response = self.session.post(f"{BASE_URL}/api/auth/login", json={
            "email": TEST_EMAIL,
            "password": TEST_PASSWORD
        })
        if response.status_code == 200:
            token = response.json().get("access_token")
            self.session.headers.update({"Authorization": f"Bearer {token}"})
    
    def test_get_customers_list(self):
        """Test GET /api/customers - Get all customers"""
        response = self.session.get(f"{BASE_URL}/api/customers")
        assert response.status_code == 200, f"Get customers failed: {response.text}"
        data = response.json()
        assert isinstance(data, list)
    
    def test_get_customer_detail(self):
        """Test GET /api/customers/{id} - Get customer details"""
        # First get list to find a customer ID
        list_response = self.session.get(f"{BASE_URL}/api/customers")
        if list_response.status_code == 200 and list_response.json():
            customer_id = list_response.json()[0]["id"]
            response = self.session.get(f"{BASE_URL}/api/customers/{customer_id}")
            assert response.status_code == 200, f"Get customer detail failed: {response.text}"
            data = response.json()
            assert "id" in data


class TestSuppliersModule:
    """Test suppliers.py routes - Supplier CRUD"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
        response = self.session.post(f"{BASE_URL}/api/auth/login", json={
            "email": TEST_EMAIL,
            "password": TEST_PASSWORD
        })
        if response.status_code == 200:
            token = response.json().get("access_token")
            self.session.headers.update({"Authorization": f"Bearer {token}"})
    
    def test_get_suppliers_list(self):
        """Test GET /api/suppliers - Get all suppliers"""
        response = self.session.get(f"{BASE_URL}/api/suppliers")
        assert response.status_code == 200, f"Get suppliers failed: {response.text}"
        data = response.json()
        assert isinstance(data, list)


class TestArticlesModule:
    """Test articles.py routes - Articles, variants, stock"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
        response = self.session.post(f"{BASE_URL}/api/auth/login", json={
            "email": TEST_EMAIL,
            "password": TEST_PASSWORD
        })
        if response.status_code == 200:
            token = response.json().get("access_token")
            self.session.headers.update({"Authorization": f"Bearer {token}"})
    
    def test_get_articles_list(self):
        """Test GET /api/articles - Get all articles"""
        response = self.session.get(f"{BASE_URL}/api/articles")
        assert response.status_code == 200, f"Get articles failed: {response.text}"
        data = response.json()
        assert isinstance(data, list)
    
    def test_get_article_detail(self):
        """Test GET /api/articles/{id} - Get article details with variants"""
        list_response = self.session.get(f"{BASE_URL}/api/articles")
        if list_response.status_code == 200 and list_response.json():
            article_id = list_response.json()[0]["id"]
            response = self.session.get(f"{BASE_URL}/api/articles/{article_id}")
            assert response.status_code == 200, f"Get article detail failed: {response.text}"
            data = response.json()
            assert "id" in data
            assert "variants" in data
    
    def test_get_stock(self):
        """Test GET /api/stock - Get all stock items"""
        response = self.session.get(f"{BASE_URL}/api/stock")
        assert response.status_code == 200, f"Get stock failed: {response.text}"
        data = response.json()
        assert isinstance(data, list)


class TestInvoicesModule:
    """Test invoices.py routes - Invoices, credit notes, dunning, cost centers"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
        response = self.session.post(f"{BASE_URL}/api/auth/login", json={
            "email": TEST_EMAIL,
            "password": TEST_PASSWORD
        })
        if response.status_code == 200:
            token = response.json().get("access_token")
            self.session.headers.update({"Authorization": f"Bearer {token}"})
    
    def test_get_invoices_list(self):
        """Test GET /api/invoices - Get all invoices"""
        response = self.session.get(f"{BASE_URL}/api/invoices")
        assert response.status_code == 200, f"Get invoices failed: {response.text}"
        data = response.json()
        assert isinstance(data, list)
    
    def test_get_einvoice_formats(self):
        """Test GET /api/einvoice-formats - Get E-Invoice formats"""
        response = self.session.get(f"{BASE_URL}/api/einvoice-formats")
        assert response.status_code == 200, f"Get E-Invoice formats failed: {response.text}"
        data = response.json()
        assert "formats" in data
        assert len(data["formats"]) >= 2  # XRechnung and ZUGFeRD
    
    def test_get_credit_notes_list(self):
        """Test GET /api/credit-notes - Get all credit notes"""
        response = self.session.get(f"{BASE_URL}/api/credit-notes")
        assert response.status_code == 200, f"Get credit notes failed: {response.text}"
        data = response.json()
        assert isinstance(data, list)
    
    def test_get_dunning_processes(self):
        """Test GET /api/dunning-processes - Get all dunning processes"""
        response = self.session.get(f"{BASE_URL}/api/dunning-processes")
        assert response.status_code == 200, f"Get dunning processes failed: {response.text}"
        data = response.json()
        assert isinstance(data, list)
    
    def test_get_overdue_invoices(self):
        """Test GET /api/dunning-processes/overdue-invoices - Get overdue invoices"""
        response = self.session.get(f"{BASE_URL}/api/dunning-processes/overdue-invoices")
        assert response.status_code == 200, f"Get overdue invoices failed: {response.text}"
        data = response.json()
        assert isinstance(data, list)
    
    def test_get_cost_centers(self):
        """Test GET /api/cost-centers - Get all cost centers"""
        response = self.session.get(f"{BASE_URL}/api/cost-centers")
        assert response.status_code == 200, f"Get cost centers failed: {response.text}"
        data = response.json()
        assert isinstance(data, list)
    
    def test_get_commission_partners(self):
        """Test GET /api/commission-partners - Get all commission partners"""
        response = self.session.get(f"{BASE_URL}/api/commission-partners")
        assert response.status_code == 200, f"Get commission partners failed: {response.text}"
        data = response.json()
        assert isinstance(data, list)
    
    def test_get_commissions(self):
        """Test GET /api/commissions - Get all commissions"""
        response = self.session.get(f"{BASE_URL}/api/commissions")
        assert response.status_code == 200, f"Get commissions failed: {response.text}"
        data = response.json()
        assert isinstance(data, list)


class TestSalesModule:
    """Test sales.py routes - Sales inquiries, quotes, folders, running sheets"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
        response = self.session.post(f"{BASE_URL}/api/auth/login", json={
            "email": TEST_EMAIL,
            "password": TEST_PASSWORD
        })
        if response.status_code == 200:
            token = response.json().get("access_token")
            self.session.headers.update({"Authorization": f"Bearer {token}"})
    
    def test_get_sales_inquiries_list(self):
        """Test GET /api/sales-inquiries - Get all sales inquiries"""
        response = self.session.get(f"{BASE_URL}/api/sales-inquiries")
        assert response.status_code == 200, f"Get sales inquiries failed: {response.text}"
        data = response.json()
        assert isinstance(data, list)
    
    def test_get_sales_quotes_list(self):
        """Test GET /api/sales-quotes - Get all sales quotes"""
        response = self.session.get(f"{BASE_URL}/api/sales-quotes")
        assert response.status_code == 200, f"Get sales quotes failed: {response.text}"
        data = response.json()
        assert isinstance(data, list)
    
    def test_get_sales_folders(self):
        """Test GET /api/sales-folders - Get all sales folders"""
        response = self.session.get(f"{BASE_URL}/api/sales-folders")
        assert response.status_code == 200, f"Get sales folders failed: {response.text}"
        data = response.json()
        assert isinstance(data, list)
    
    def test_get_quote_folders(self):
        """Test GET /api/quote-folders - Get all quote folders"""
        response = self.session.get(f"{BASE_URL}/api/quote-folders")
        assert response.status_code == 200, f"Get quote folders failed: {response.text}"
        data = response.json()
        assert isinstance(data, list)
    
    def test_get_order_confirmations(self):
        """Test GET /api/order-confirmations - Get all order confirmations"""
        response = self.session.get(f"{BASE_URL}/api/order-confirmations")
        assert response.status_code == 200, f"Get order confirmations failed: {response.text}"
        data = response.json()
        assert isinstance(data, list)
    
    def test_get_sales_quote_pdf(self):
        """Test GET /api/sales-quotes/{id}/pdf - Generate PDF for sales quote"""
        list_response = self.session.get(f"{BASE_URL}/api/sales-quotes")
        if list_response.status_code == 200 and list_response.json():
            quote_id = list_response.json()[0]["id"]
            response = self.session.get(f"{BASE_URL}/api/sales-quotes/{quote_id}/pdf")
            assert response.status_code == 200, f"Get sales quote PDF failed: {response.text}"
            assert response.headers.get("content-type") == "application/pdf"


class TestPurchaseModule:
    """Test purchase.py routes - Purchase inquiries, orders, folders, production plan"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
        response = self.session.post(f"{BASE_URL}/api/auth/login", json={
            "email": TEST_EMAIL,
            "password": TEST_PASSWORD
        })
        if response.status_code == 200:
            token = response.json().get("access_token")
            self.session.headers.update({"Authorization": f"Bearer {token}"})
    
    def test_get_purchase_inquiries_list(self):
        """Test GET /api/purchase-inquiries - Get all purchase inquiries"""
        response = self.session.get(f"{BASE_URL}/api/purchase-inquiries")
        assert response.status_code == 200, f"Get purchase inquiries failed: {response.text}"
        data = response.json()
        assert isinstance(data, list)
    
    def test_get_purchase_orders_list(self):
        """Test GET /api/purchase-orders - Get all purchase orders"""
        response = self.session.get(f"{BASE_URL}/api/purchase-orders")
        assert response.status_code == 200, f"Get purchase orders failed: {response.text}"
        data = response.json()
        assert isinstance(data, list)
    
    def test_get_purchase_folders(self):
        """Test GET /api/purchase-folders - Get all purchase folders"""
        response = self.session.get(f"{BASE_URL}/api/purchase-folders")
        assert response.status_code == 200, f"Get purchase folders failed: {response.text}"
        data = response.json()
        assert isinstance(data, list)
    
    def test_get_order_folders(self):
        """Test GET /api/order-folders - Get all order folders"""
        response = self.session.get(f"{BASE_URL}/api/order-folders")
        assert response.status_code == 200, f"Get order folders failed: {response.text}"
        data = response.json()
        assert isinstance(data, list)
    
    def test_get_production_plan(self):
        """Test GET /api/production-plan - Get production plan entries"""
        response = self.session.get(f"{BASE_URL}/api/production-plan")
        assert response.status_code == 200, f"Get production plan failed: {response.text}"
        data = response.json()
        assert isinstance(data, list)


class TestLogisticsModule:
    """Test logistics.py routes - Transport providers, shipments, packing lists, goods receipts"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
        response = self.session.post(f"{BASE_URL}/api/auth/login", json={
            "email": TEST_EMAIL,
            "password": TEST_PASSWORD
        })
        if response.status_code == 200:
            token = response.json().get("access_token")
            self.session.headers.update({"Authorization": f"Bearer {token}"})
    
    def test_get_transport_providers(self):
        """Test GET /api/transport-providers - Get all transport providers"""
        response = self.session.get(f"{BASE_URL}/api/transport-providers")
        assert response.status_code == 200, f"Get transport providers failed: {response.text}"
        data = response.json()
        assert isinstance(data, list)
    
    def test_get_shipments(self):
        """Test GET /api/shipments - Get all shipments"""
        response = self.session.get(f"{BASE_URL}/api/shipments")
        assert response.status_code == 200, f"Get shipments failed: {response.text}"
        data = response.json()
        assert isinstance(data, list)
    
    def test_get_packing_lists(self):
        """Test GET /api/packing-lists - Get all packing lists"""
        response = self.session.get(f"{BASE_URL}/api/packing-lists")
        assert response.status_code == 200, f"Get packing lists failed: {response.text}"
        data = response.json()
        assert isinstance(data, list)
    
    def test_get_goods_receipts(self):
        """Test GET /api/goods-receipts - Get all goods receipts"""
        response = self.session.get(f"{BASE_URL}/api/goods-receipts")
        assert response.status_code == 200, f"Get goods receipts failed: {response.text}"
        data = response.json()
        assert isinstance(data, list)


class TestSettingsModule:
    """Test settings.py routes - Company settings, product settings, note templates"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
        response = self.session.post(f"{BASE_URL}/api/auth/login", json={
            "email": TEST_EMAIL,
            "password": TEST_PASSWORD
        })
        if response.status_code == 200:
            token = response.json().get("access_token")
            self.session.headers.update({"Authorization": f"Bearer {token}"})
    
    def test_get_company_settings(self):
        """Test GET /api/company-settings - Get company settings"""
        response = self.session.get(f"{BASE_URL}/api/company-settings")
        assert response.status_code == 200, f"Get company settings failed: {response.text}"
        data = response.json()
        assert "company_name" in data or "id" in data
    
    def test_get_product_settings(self):
        """Test GET /api/product-settings - Get product settings"""
        response = self.session.get(f"{BASE_URL}/api/product-settings")
        assert response.status_code == 200, f"Get product settings failed: {response.text}"
        data = response.json()
        assert "id" in data
    
    def test_get_note_templates(self):
        """Test GET /api/note-templates - Get all note templates"""
        response = self.session.get(f"{BASE_URL}/api/note-templates")
        assert response.status_code == 200, f"Get note templates failed: {response.text}"
        data = response.json()
        assert isinstance(data, list)
    
    def test_get_email_attachments(self):
        """Test GET /api/email-attachments - Get all email attachments"""
        response = self.session.get(f"{BASE_URL}/api/email-attachments")
        assert response.status_code == 200, f"Get email attachments failed: {response.text}"
        data = response.json()
        assert isinstance(data, list)
    
    def test_get_print_options(self):
        """Test GET /api/product-settings/print-options - Get print options"""
        response = self.session.get(f"{BASE_URL}/api/product-settings/print-options")
        assert response.status_code == 200, f"Get print options failed: {response.text}"
        data = response.json()
        assert "print_motifs" in data
    
    def test_get_processing_options(self):
        """Test GET /api/product-settings/processing-options - Get processing options"""
        response = self.session.get(f"{BASE_URL}/api/product-settings/processing-options")
        assert response.status_code == 200, f"Get processing options failed: {response.text}"
        data = response.json()
        assert "die_cut_types" in data
    
    def test_get_packaging_options(self):
        """Test GET /api/product-settings/packaging-options - Get packaging options"""
        response = self.session.get(f"{BASE_URL}/api/product-settings/packaging-options")
        assert response.status_code == 200, f"Get packaging options failed: {response.text}"
        data = response.json()
        assert "box_types" in data


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
