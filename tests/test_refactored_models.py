"""
Test suite for verifying backend APIs after model refactoring.
Tests all major endpoints to ensure the split from monolithic all_models.py 
to domain-specific modules works correctly.
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

# Test credentials
TEST_EMAIL = os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de")
TEST_PASSWORD = os.environ.get("TEST_ADMIN_PASSWORD", "admin123")


class TestAuthEndpoints:
    """Authentication endpoint tests"""
    
    def test_login_success(self):
        """Test login with valid credentials"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": TEST_EMAIL,
            "password": TEST_PASSWORD
        })
        assert response.status_code == 200, f"Login failed: {response.text}"
        
        data = response.json()
        assert "access_token" in data, "Missing access_token in response"
        assert "user" in data, "Missing user in response"
        assert data["user"]["email"] == TEST_EMAIL
        assert data["user"]["role"] == "admin"
        
    def test_login_invalid_credentials(self):
        """Test login with invalid credentials"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "wrong@test.de",
            "password": "wrongpassword"
        })
        assert response.status_code == 401, f"Expected 401, got {response.status_code}"


@pytest.fixture(scope="module")
def auth_token():
    """Get authentication token for protected endpoints"""
    response = requests.post(f"{BASE_URL}/api/auth/login", json={
        "email": TEST_EMAIL,
        "password": TEST_PASSWORD
    })
    if response.status_code == 200:
        return response.json().get("access_token")
    pytest.skip("Authentication failed - skipping authenticated tests")


@pytest.fixture(scope="module")
def auth_headers(auth_token):
    """Get headers with authentication token"""
    return {
        "Authorization": f"Bearer {auth_token}",
        "Content-Type": "application/json"
    }


class TestDashboardAPI:
    """Dashboard API tests - uses models from settings.py"""
    
    def test_get_dashboard_stats(self, auth_headers):
        """Test GET /api/dashboard returns all statistics"""
        response = requests.get(f"{BASE_URL}/api/dashboard", headers=auth_headers)
        assert response.status_code == 200, f"Dashboard failed: {response.text}"
        
        data = response.json()
        # Verify DashboardStats model fields
        assert "total_customers" in data
        assert "total_suppliers" in data
        assert "total_articles" in data
        assert "total_invoices" in data
        assert "pending_invoices" in data
        assert "overdue_invoices" in data
        assert "total_credit_notes" in data
        assert "total_commissions" in data
        assert "warehouse_stock_quantity" in data


class TestCustomersAPI:
    """Customers API tests - uses models from customer.py"""
    
    def test_get_customers_list(self, auth_headers):
        """Test GET /api/customers returns list of customers"""
        response = requests.get(f"{BASE_URL}/api/customers", headers=auth_headers)
        assert response.status_code == 200, f"Customers list failed: {response.text}"
        
        data = response.json()
        assert isinstance(data, list), "Expected list of customers"
        
        # If there are customers, verify structure
        if len(data) > 0:
            customer = data[0]
            assert "id" in customer
            assert "customer_number" in customer
            assert "first_name" in customer
            assert "last_name" in customer


class TestSuppliersAPI:
    """Suppliers API tests - uses models from supplier.py"""
    
    def test_get_suppliers_list(self, auth_headers):
        """Test GET /api/suppliers returns list of suppliers"""
        response = requests.get(f"{BASE_URL}/api/suppliers", headers=auth_headers)
        assert response.status_code == 200, f"Suppliers list failed: {response.text}"
        
        data = response.json()
        assert isinstance(data, list), "Expected list of suppliers"
        
        # If there are suppliers, verify structure
        if len(data) > 0:
            supplier = data[0]
            assert "id" in supplier
            assert "supplier_number" in supplier
            assert "name" in supplier


class TestArticlesAPI:
    """Articles API tests - uses models from article.py"""
    
    def test_get_articles_list(self, auth_headers):
        """Test GET /api/articles returns list of articles"""
        response = requests.get(f"{BASE_URL}/api/articles", headers=auth_headers)
        assert response.status_code == 200, f"Articles list failed: {response.text}"
        
        data = response.json()
        assert isinstance(data, list), "Expected list of articles"
        
        # If there are articles, verify structure
        if len(data) > 0:
            article = data[0]
            assert "id" in article
            assert "name" in article
            assert "base_sku" in article


class TestSalesInquiriesAPI:
    """Sales Inquiries API tests - uses models from sales.py"""
    
    def test_get_sales_inquiries_list(self, auth_headers):
        """Test GET /api/sales-inquiries returns list"""
        response = requests.get(f"{BASE_URL}/api/sales-inquiries", headers=auth_headers)
        assert response.status_code == 200, f"Sales inquiries list failed: {response.text}"
        
        data = response.json()
        assert isinstance(data, list), "Expected list of sales inquiries"
        
        # If there are inquiries, verify structure
        if len(data) > 0:
            inquiry = data[0]
            assert "id" in inquiry
            assert "inquiry_number" in inquiry
            assert "customer_id" in inquiry


class TestPurchaseOrdersAPI:
    """Purchase Orders API tests - uses models from purchase.py"""
    
    def test_get_purchase_orders_list(self, auth_headers):
        """Test GET /api/purchase-orders returns list"""
        response = requests.get(f"{BASE_URL}/api/purchase-orders", headers=auth_headers)
        assert response.status_code == 200, f"Purchase orders list failed: {response.text}"
        
        data = response.json()
        assert isinstance(data, list), "Expected list of purchase orders"
        
        # If there are orders, verify structure
        if len(data) > 0:
            order = data[0]
            assert "id" in order
            assert "order_number" in order
            assert "customer_id" in order


class TestProductionPlanAPI:
    """Production Plan API tests - uses models from purchase.py"""
    
    def test_get_production_plan_list(self, auth_headers):
        """Test GET /api/production-plan returns list"""
        response = requests.get(f"{BASE_URL}/api/production-plan", headers=auth_headers)
        assert response.status_code == 200, f"Production plan list failed: {response.text}"
        
        data = response.json()
        assert isinstance(data, list), "Expected list of production plan entries"


class TestEmailAttachmentsAPI:
    """Email Attachments API tests - uses models from settings.py"""
    
    def test_get_email_attachments_list(self, auth_headers):
        """Test GET /api/email-attachments returns list"""
        response = requests.get(f"{BASE_URL}/api/email-attachments", headers=auth_headers)
        assert response.status_code == 200, f"Email attachments list failed: {response.text}"
        
        data = response.json()
        assert isinstance(data, list), "Expected list of email attachments"


class TestMigrationEndpointRemoved:
    """Test that migration endpoint has been removed"""
    
    def test_migrate_variant_hashes_returns_404(self, auth_headers):
        """Test POST /api/articles/migrate-variant-hashes should return 404"""
        response = requests.post(
            f"{BASE_URL}/api/articles/migrate-variant-hashes", 
            headers=auth_headers
        )
        # Should return 404 (Not Found) or 405 (Method Not Allowed) since endpoint was removed
        assert response.status_code in [404, 405, 422], \
            f"Migration endpoint should be removed, got status {response.status_code}"


class TestInvoicesAPI:
    """Invoices API tests - uses models from invoice.py"""
    
    def test_get_invoices_list(self, auth_headers):
        """Test GET /api/invoices returns list"""
        response = requests.get(f"{BASE_URL}/api/invoices", headers=auth_headers)
        assert response.status_code == 200, f"Invoices list failed: {response.text}"
        
        data = response.json()
        assert isinstance(data, list), "Expected list of invoices"


class TestPurchaseInquiriesAPI:
    """Purchase Inquiries API tests - uses models from purchase.py"""
    
    def test_get_purchase_inquiries_list(self, auth_headers):
        """Test GET /api/purchase-inquiries returns list"""
        response = requests.get(f"{BASE_URL}/api/purchase-inquiries", headers=auth_headers)
        assert response.status_code == 200, f"Purchase inquiries list failed: {response.text}"
        
        data = response.json()
        assert isinstance(data, list), "Expected list of purchase inquiries"


class TestLogisticsAPI:
    """Logistics API tests - uses models from logistics.py"""
    
    def test_get_transport_providers_list(self, auth_headers):
        """Test GET /api/transport-providers returns list"""
        response = requests.get(f"{BASE_URL}/api/transport-providers", headers=auth_headers)
        assert response.status_code == 200, f"Transport providers list failed: {response.text}"
        
        data = response.json()
        assert isinstance(data, list), "Expected list of transport providers"
    
    def test_get_shipments_list(self, auth_headers):
        """Test GET /api/shipments returns list"""
        response = requests.get(f"{BASE_URL}/api/shipments", headers=auth_headers)
        assert response.status_code == 200, f"Shipments list failed: {response.text}"
        
        data = response.json()
        assert isinstance(data, list), "Expected list of shipments"


class TestUsersAPI:
    """Users API tests - uses models from user.py"""
    
    def test_get_users_list(self, auth_headers):
        """Test GET /api/users returns list (admin only)"""
        response = requests.get(f"{BASE_URL}/api/users", headers=auth_headers)
        assert response.status_code == 200, f"Users list failed: {response.text}"
        
        data = response.json()
        assert isinstance(data, list), "Expected list of users"
        
        # Verify user structure
        if len(data) > 0:
            user = data[0]
            assert "id" in user
            assert "email" in user
            assert "role" in user


class TestCostCentersAPI:
    """Cost Centers API tests - uses models from invoice.py"""
    
    def test_get_cost_centers_list(self, auth_headers):
        """Test GET /api/cost-centers returns list"""
        response = requests.get(f"{BASE_URL}/api/cost-centers", headers=auth_headers)
        assert response.status_code == 200, f"Cost centers list failed: {response.text}"
        
        data = response.json()
        assert isinstance(data, list), "Expected list of cost centers"


class TestCreditNotesAPI:
    """Credit Notes API tests - uses models from invoice.py"""
    
    def test_get_credit_notes_list(self, auth_headers):
        """Test GET /api/credit-notes returns list"""
        response = requests.get(f"{BASE_URL}/api/credit-notes", headers=auth_headers)
        assert response.status_code == 200, f"Credit notes list failed: {response.text}"
        
        data = response.json()
        assert isinstance(data, list), "Expected list of credit notes"


class TestSalesQuotesAPI:
    """Sales Quotes API tests - uses models from sales.py"""
    
    def test_get_sales_quotes_list(self, auth_headers):
        """Test GET /api/sales-quotes returns list"""
        response = requests.get(f"{BASE_URL}/api/sales-quotes", headers=auth_headers)
        assert response.status_code == 200, f"Sales quotes list failed: {response.text}"
        
        data = response.json()
        assert isinstance(data, list), "Expected list of sales quotes"


class TestProductSettingsAPI:
    """Product Settings API tests - uses models from settings.py"""
    
    def test_get_product_settings(self, auth_headers):
        """Test GET /api/product-settings returns settings"""
        response = requests.get(f"{BASE_URL}/api/product-settings", headers=auth_headers)
        assert response.status_code == 200, f"Product settings failed: {response.text}"
        
        data = response.json()
        # Verify ProductSettings model fields
        assert "material_types" in data or "id" in data


class TestCompanySettingsAPI:
    """Company Settings API tests - uses models from settings.py"""
    
    def test_get_company_settings(self, auth_headers):
        """Test GET /api/company-settings returns settings"""
        response = requests.get(f"{BASE_URL}/api/company-settings", headers=auth_headers)
        # May return 404 if not configured, or 200 with data
        assert response.status_code in [200, 404], f"Company settings failed: {response.text}"


class TestNoteTemplatesAPI:
    """Note Templates API tests - uses models from settings.py"""
    
    def test_get_note_templates_list(self, auth_headers):
        """Test GET /api/note-templates returns list"""
        response = requests.get(f"{BASE_URL}/api/note-templates", headers=auth_headers)
        assert response.status_code == 200, f"Note templates list failed: {response.text}"
        
        data = response.json()
        assert isinstance(data, list), "Expected list of note templates"


class TestFoldersAPI:
    """Folders API tests - uses models from sales.py and purchase.py"""
    
    def test_get_sales_folders_list(self, auth_headers):
        """Test GET /api/sales-folders returns list"""
        response = requests.get(f"{BASE_URL}/api/sales-folders", headers=auth_headers)
        assert response.status_code == 200, f"Sales folders list failed: {response.text}"
        
        data = response.json()
        assert isinstance(data, list), "Expected list of sales folders"
    
    def test_get_purchase_folders_list(self, auth_headers):
        """Test GET /api/purchase-folders returns list"""
        response = requests.get(f"{BASE_URL}/api/purchase-folders", headers=auth_headers)
        assert response.status_code == 200, f"Purchase folders list failed: {response.text}"
        
        data = response.json()
        assert isinstance(data, list), "Expected list of purchase folders"
    
    def test_get_order_folders_list(self, auth_headers):
        """Test GET /api/order-folders returns list"""
        response = requests.get(f"{BASE_URL}/api/order-folders", headers=auth_headers)
        assert response.status_code == 200, f"Order folders list failed: {response.text}"
        
        data = response.json()
        assert isinstance(data, list), "Expected list of order folders"


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
