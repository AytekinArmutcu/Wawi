import React, { useState, useEffect } from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import './App.css';
import apiClient from './utils/apiClient';

// Toast notification component
import { Toaster } from './components/ui/toaster';
import { toast } from './hooks/use-toast';
import { ConfirmProvider } from './hooks/useConfirm';

// Import components
import LoginForm from './components/LoginForm';
import Dashboard from './components/Dashboard';
import ArticlesPage from './components/ArticlesPage';
import ArticleDetailPage from './components/ArticleDetailPage';
import SamplesPage from './components/SamplesPage';
import SuppliersPage from './components/SuppliersPage';
import SupplierDetailPage from './components/SupplierDetailPage';
import CustomersPage from './components/CustomersPage';
import CustomerDetailPage from './components/CustomerDetailPage';
import AccountingPage from './components/AccountingPage';
import CommissionsPage from './components/CommissionsPage';
import LogistikPage from './components/LogistikPage';
import StockPage from './components/StockPage';
import CompanySettingsPage from './components/CompanySettingsPage';
import EmployeesPage from './components/settings/EmployeesPage';
import ProfilePage from './components/settings/ProfilePage';
import ProductSettingsPage from './components/settings/ProductSettingsPage';
import ProductTemplatesPage from './components/settings/ProductTemplatesPage';
import EmailAttachmentsPage from './components/settings/EmailAttachmentsPage';
import MailSignaturenPage from './components/settings/MailSignaturenPage';
import BusinessRulesPage from './components/settings/BusinessRulesPage';
import DatabaseSettingsPage from './components/settings/DatabaseSettingsPage';

// Sales components
import SalesInquiriesPage from './components/sales/SalesInquiriesPage';
import SalesInquiryDetailPage from './components/sales/SalesInquiryDetailPage';
import SalesQuotesPage from './components/sales/SalesQuotesPage';
import SalesQuoteDetailPage from './components/sales/SalesQuoteDetailPage';
import OrderConfirmationsPage from './components/sales/OrderConfirmationsPage';
import OrderConfirmationDetailPage from './components/sales/OrderConfirmationDetailPage';

// Purchase components
import PurchaseInquiriesPage from './components/purchase/PurchaseInquiriesPage';
import PurchaseInquiryDetailPage from './components/purchase/PurchaseInquiryDetailPage';
import PurchaseOrdersPage from './components/purchase/PurchaseOrdersPage';
import PurchaseOrderDetailPage from './components/purchase/PurchaseOrderDetailPage';
import ProductionPlanPage from './components/purchase/ProductionPlanPage';

import Sidebar from './components/Sidebar';
import Header from './components/Header';

// Public pages
import LandingPage from './components/LandingPage';
import ImpressumPage from './components/ImpressumPage';
import DatenschutzPage from './components/DatenschutzPage';
import { schlankerNutzer } from './utils/sessionUser';

// Es gibt genau **eine** axios-Instanz (AUDIT.md #36). Hier stand bis
// 2026-09-09 eine zweite mit demselben Request-Interceptor, aber anderer Regel
// fuer die Basisadresse — und ohne den Response-Interceptor, der bei einem
// abgelaufenen Token abmeldet.

// AppLayout component for authenticated pages
const AppLayout = ({ children, user, onLogout }) => (
  <div className="min-h-screen bg-gray-50 flex">
    <Sidebar user={user} onLogout={onLogout} />
    <div className="flex-1 flex flex-col overflow-hidden">
      <Header user={user} />
      {/* relative: Radix legt zu Checkbox, Switch und Select ein unsichtbares
          Hilfsfeld mit position:absolute an. Ohne positionierten Vorfahren
          haengt es an der ganzen Seite, verlaengert sie, und es entstehen
          zwei Scrollbalken (Seite und <main>). */}
      <main className="relative flex-1 overflow-x-hidden overflow-y-auto bg-gray-50 p-6">
        {children}
      </main>
    </div>
  </div>
);

function App() {
  const [isAuthenticated, setIsAuthenticated] = useState(false);
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  // Eine gekappte Liste meldet der apiClient als Ereignis (AUDIT.md #20).
  // Hier wird daraus ein sichtbarer Hinweis — ohne den fehlten die
  // ältesten Kunden und Produkte lautlos in jedem Auswahlfeld.
  useEffect(() => {
    const zeigen = (e) => {
      const { pfad, geladen, gesamt } = e.detail || {};
      toast({
        title: 'Liste unvollständig',
        description: gesamt
          ? `Von ${gesamt} Einträgen unter ${pfad} sind ${geladen} geladen. Bitte die Suche benutzen.`
          : `Die Liste unter ${pfad} ist gekürzt. Bitte die Suche benutzen.`,
        variant: 'destructive',
      });
    };
    window.addEventListener('liste-gekappt', zeigen);
    return () => window.removeEventListener('liste-gekappt', zeigen);
  }, []);

  useEffect(() => {
    const token = localStorage.getItem('token');
    const userData = localStorage.getItem('user');

    if (token && userData) {
      // Auch der **bereits gespeicherte** Wert wird reduziert (AUDIT.md #35).
      // Sonst behielte jede laufende Sitzung bis zur nächsten Anmeldung die
      // alte, vollständige Kopie inklusive E-Mail-Adresse.
      let gespeichert = null;
      try {
        gespeichert = schlankerNutzer(JSON.parse(userData));
      } catch {
        gespeichert = null;
      }
      if (gespeichert) {
        localStorage.setItem('user', JSON.stringify(gespeichert));
        setIsAuthenticated(true);
        setUser(gespeichert);
      }
    }
    setLoading(false);
  }, []);

  const handleLogin = (token, userData) => {
    const schlank = schlankerNutzer(userData);
    localStorage.setItem('token', token);
    localStorage.setItem('user', JSON.stringify(schlank));
    setIsAuthenticated(true);
    setUser(schlank);
  };

  const handleLogout = () => {
    localStorage.removeItem('token');
    localStorage.removeItem('user');
    setIsAuthenticated(false);
    setUser(null);
  };

  // Permission check helper
  const hasPermission = (permission) => {
    if (!user) return false;
    if (user.role === 'admin') return true;
    
    // If no permissions object, allow view-only access (legacy users)
    if (!user.permissions) {
      return permission.startsWith('can_view_');
    }
    
    return user.permissions?.[permission] === true;
  };

  const canViewModule = (module) => {
    if (!user) return false;
    if (user.role === 'admin') return true;
    
    // If no permissions object, allow viewing all modules (legacy users)
    if (!user.permissions) {
      return true;
    }
    
    switch(module) {
      case 'sales':
        return hasPermission('can_view_sales');
      case 'purchase':
        return hasPermission('can_view_purchase');
      case 'master_data':
        return hasPermission('can_view_master_data');
      case 'articles':
        return hasPermission('can_view_master_data');
      case 'suppliers':
        return hasPermission('can_view_master_data');
      case 'customers':
        return hasPermission('can_view_master_data');
      case 'stock':
        return hasPermission('can_view_stock');
      case 'logistics':
        return hasPermission('can_view_logistics');
      case 'accounting':
        return hasPermission('can_view_accounting');
      case 'commissions':
        return hasPermission('can_view_commissions');
      case 'settings':
        return hasPermission('can_view_settings') || user.role === 'admin';
      default:
        return false;
    }
  };

  // Protected Route Component
  const ProtectedRoute = ({ children, requiredPermission, requiredModule, adminOnly }) => {
    if (adminOnly && user?.role !== 'admin') {
      return <Navigate to="/dashboard" replace />;
    }
    if (requiredModule && !canViewModule(requiredModule)) {
      return <Navigate to="/dashboard" replace />;
    }
    if (requiredPermission && !hasPermission(requiredPermission)) {
      return <Navigate to="/dashboard" replace />;
    }
    return children;
  };

  if (loading) {
    return (
      <div className="min-h-screen bg-gray-50 flex items-center justify-center">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-[#86154B]"></div>
      </div>
    );
  }

  return (
    <div className="App">
      <BrowserRouter>
        <ConfirmProvider>
          <Routes>
          {/* Public Routes - accessible without authentication */}
          <Route path="/" element={
            isAuthenticated ? <Navigate to="/dashboard" replace /> : <LandingPage />
          } />
          <Route path="/login" element={
            isAuthenticated ? <Navigate to="/dashboard" replace /> : <LoginForm onLogin={handleLogin} apiClient={apiClient} />
          } />
          <Route path="/impressum" element={<ImpressumPage />} />
          <Route path="/datenschutz" element={<DatenschutzPage />} />

          {/* Protected Routes - require authentication */}
          {isAuthenticated ? (
            <>
              <Route path="/dashboard" element={
                <AppLayout user={user} onLogout={handleLogout}>
                  <Dashboard apiClient={apiClient} />
                </AppLayout>
              } />
              
              {/* Sales Routes */}
              <Route path="/sales/inquiries" element={
                <AppLayout user={user} onLogout={handleLogout}>
                  <ProtectedRoute requiredModule="sales" user={user} hasPermission={hasPermission} canViewModule={canViewModule}>
                    <SalesInquiriesPage apiClient={apiClient} />
                  </ProtectedRoute>
                </AppLayout>
              } />
              <Route path="/sales/inquiries/:inquiryId" element={
                <AppLayout user={user} onLogout={handleLogout}>
                  <ProtectedRoute requiredModule="sales" user={user} hasPermission={hasPermission} canViewModule={canViewModule}>
                    <SalesInquiryDetailPage apiClient={apiClient} />
                  </ProtectedRoute>
                </AppLayout>
              } />
              <Route path="/sales/quotes" element={
                <AppLayout user={user} onLogout={handleLogout}>
                  <ProtectedRoute requiredModule="sales" user={user} hasPermission={hasPermission} canViewModule={canViewModule}>
                    <SalesQuotesPage apiClient={apiClient} />
                  </ProtectedRoute>
                </AppLayout>
              } />
              <Route path="/sales/quotes/:quoteId" element={
                <AppLayout user={user} onLogout={handleLogout}>
                  <ProtectedRoute requiredModule="sales" user={user} hasPermission={hasPermission} canViewModule={canViewModule}>
                    <SalesQuoteDetailPage apiClient={apiClient} />
                  </ProtectedRoute>
                </AppLayout>
              } />
              <Route path="/sales/order-confirmations" element={
                <AppLayout user={user} onLogout={handleLogout}>
                  <ProtectedRoute requiredModule="sales" user={user} hasPermission={hasPermission} canViewModule={canViewModule}>
                    <OrderConfirmationsPage apiClient={apiClient} />
                  </ProtectedRoute>
                </AppLayout>
              } />
              <Route path="/sales/order-confirmations/:confirmationId" element={
                <AppLayout user={user} onLogout={handleLogout}>
                  <ProtectedRoute requiredModule="sales" user={user} hasPermission={hasPermission} canViewModule={canViewModule}>
                    <OrderConfirmationDetailPage apiClient={apiClient} />
                  </ProtectedRoute>
                </AppLayout>
              } />

              {/* Purchase Routes */}
              <Route path="/purchase/inquiries" element={
                <AppLayout user={user} onLogout={handleLogout}>
                  <ProtectedRoute requiredModule="purchase" user={user} hasPermission={hasPermission} canViewModule={canViewModule}>
                    <PurchaseInquiriesPage apiClient={apiClient} />
                  </ProtectedRoute>
                </AppLayout>
              } />
              <Route path="/purchase/inquiries/:inquiryId" element={
                <AppLayout user={user} onLogout={handleLogout}>
                  <ProtectedRoute requiredModule="purchase" user={user} hasPermission={hasPermission} canViewModule={canViewModule}>
                    <PurchaseInquiryDetailPage apiClient={apiClient} />
                  </ProtectedRoute>
                </AppLayout>
              } />
              <Route path="/purchase/orders" element={
                <AppLayout user={user} onLogout={handleLogout}>
                  <ProtectedRoute requiredModule="purchase" user={user} hasPermission={hasPermission} canViewModule={canViewModule}>
                    <PurchaseOrdersPage apiClient={apiClient} />
                  </ProtectedRoute>
                </AppLayout>
              } />
              <Route path="/purchase/orders/:orderId" element={
                <AppLayout user={user} onLogout={handleLogout}>
                  <ProtectedRoute requiredModule="purchase" user={user} hasPermission={hasPermission} canViewModule={canViewModule}>
                    <PurchaseOrderDetailPage apiClient={apiClient} />
                  </ProtectedRoute>
                </AppLayout>
              } />
              <Route path="/purchase/production-plan" element={
                <AppLayout user={user} onLogout={handleLogout}>
                  <ProductionPlanPage apiClient={apiClient} />
                </AppLayout>
              } />

              {/* Master Data Routes */}
              <Route path="/articles" element={
                <AppLayout user={user} onLogout={handleLogout}>
                  <ProtectedRoute requiredModule="articles" user={user} hasPermission={hasPermission} canViewModule={canViewModule}>
                    <ArticlesPage apiClient={apiClient} />
                  </ProtectedRoute>
                </AppLayout>
              } />
              <Route path="/articles/:articleId" element={
                <AppLayout user={user} onLogout={handleLogout}>
                  <ProtectedRoute requiredModule="articles" user={user} hasPermission={hasPermission} canViewModule={canViewModule}>
                    <ArticleDetailPage apiClient={apiClient} />
                  </ProtectedRoute>
                </AppLayout>
              } />
              <Route path="/suppliers" element={
                <AppLayout user={user} onLogout={handleLogout}>
                  <ProtectedRoute requiredModule="suppliers" user={user} hasPermission={hasPermission} canViewModule={canViewModule}>
                    <SuppliersPage apiClient={apiClient} />
                  </ProtectedRoute>
                </AppLayout>
              } />
              <Route path="/suppliers/:supplierId" element={
                <AppLayout user={user} onLogout={handleLogout}>
                  <ProtectedRoute requiredModule="suppliers" user={user} hasPermission={hasPermission} canViewModule={canViewModule}>
                    <SupplierDetailPage apiClient={apiClient} />
                  </ProtectedRoute>
                </AppLayout>
              } />
              <Route path="/customers" element={
                <AppLayout user={user} onLogout={handleLogout}>
                  <ProtectedRoute requiredModule="customers" user={user} hasPermission={hasPermission} canViewModule={canViewModule}>
                    <CustomersPage apiClient={apiClient} />
                  </ProtectedRoute>
                </AppLayout>
              } />
              <Route path="/customers/:customerId" element={
                <AppLayout user={user} onLogout={handleLogout}>
                  <ProtectedRoute requiredModule="customers" user={user} hasPermission={hasPermission} canViewModule={canViewModule}>
                    <CustomerDetailPage apiClient={apiClient} />
                  </ProtectedRoute>
                </AppLayout>
              } />
              <Route path="/samples" element={
                <AppLayout user={user} onLogout={handleLogout}>
                  <ProtectedRoute requiredModule="master_data" user={user} hasPermission={hasPermission} canViewModule={canViewModule}>
                    <SamplesPage apiClient={apiClient} />
                  </ProtectedRoute>
                </AppLayout>
              } />

              {/* Operations Routes */}
              <Route path="/stock" element={
                <AppLayout user={user} onLogout={handleLogout}>
                  <ProtectedRoute requiredModule="stock" user={user} hasPermission={hasPermission} canViewModule={canViewModule}>
                    <StockPage apiClient={apiClient} />
                  </ProtectedRoute>
                </AppLayout>
              } />
              <Route path="/logistik" element={
                <AppLayout user={user} onLogout={handleLogout}>
                  <ProtectedRoute requiredModule="logistics" user={user} hasPermission={hasPermission} canViewModule={canViewModule}>
                    <LogistikPage apiClient={apiClient} />
                  </ProtectedRoute>
                </AppLayout>
              } />
              <Route path="/accounting" element={
                <AppLayout user={user} onLogout={handleLogout}>
                  <ProtectedRoute requiredModule="accounting" user={user} hasPermission={hasPermission} canViewModule={canViewModule}>
                    <AccountingPage apiClient={apiClient} />
                  </ProtectedRoute>
                </AppLayout>
              } />
              <Route path="/commissions" element={
                <AppLayout user={user} onLogout={handleLogout}>
                  <ProtectedRoute requiredModule="commissions" user={user} hasPermission={hasPermission} canViewModule={canViewModule}>
                    <CommissionsPage apiClient={apiClient} />
                  </ProtectedRoute>
                </AppLayout>
              } />

              {/* Settings */}
              <Route path="/settings/profile" element={
                <AppLayout user={user} onLogout={handleLogout}>
                  <ProfilePage apiClient={apiClient} user={user} onUserUpdate={(updated) => { const merged = schlankerNutzer({...user, ...updated}); setUser(merged); localStorage.setItem('user', JSON.stringify(merged)); }} />
                </AppLayout>
              } />
              <Route path="/settings/company" element={
                <AppLayout user={user} onLogout={handleLogout}>
                  <ProtectedRoute requiredModule="settings" user={user} hasPermission={hasPermission} canViewModule={canViewModule}>
                    <CompanySettingsPage apiClient={apiClient} />
                  </ProtectedRoute>
                </AppLayout>
              } />
              <Route path="/settings/product" element={
                <AppLayout user={user} onLogout={handleLogout}>
                  <ProtectedRoute requiredModule="settings" user={user} hasPermission={hasPermission} canViewModule={canViewModule}>
                    <ProductSettingsPage apiClient={apiClient} />
                  </ProtectedRoute>
                </AppLayout>
              } />
              <Route path="/settings/employees" element={
                <AppLayout user={user} onLogout={handleLogout}>
                  <ProtectedRoute adminOnly={true} user={user} hasPermission={hasPermission} canViewModule={canViewModule}>
                    <EmployeesPage apiClient={apiClient} />
                  </ProtectedRoute>
                </AppLayout>
              } />
              <Route path="/settings/email-attachments" element={
                <AppLayout user={user} onLogout={handleLogout}>
                  <ProtectedRoute requiredModule="settings" user={user} hasPermission={hasPermission} canViewModule={canViewModule}>
                    <EmailAttachmentsPage apiClient={apiClient} />
                  </ProtectedRoute>
                </AppLayout>
              } />
              <Route path="/settings/mail-signatures" element={
                <AppLayout user={user} onLogout={handleLogout}>
                  <ProtectedRoute requiredModule="settings" user={user} hasPermission={hasPermission} canViewModule={canViewModule}>
                    <MailSignaturenPage apiClient={apiClient} user={user} />
                  </ProtectedRoute>
                </AppLayout>
              } />
              {/* Admin-only, passend zum Backend (AUDIT.md #11): Geschaeftsregeln und
                  Datenbank-Reset sind dort Admins vorbehalten. Ohne diese Zeile
                  saehe ein Mitarbeiter mit `can_view_settings` die Seite und
                  bekaeme beim Speichern ein 403. */}
              <Route path="/settings/business-rules" element={
                <AppLayout user={user} onLogout={handleLogout}>
                  <ProtectedRoute adminOnly={true} user={user} hasPermission={hasPermission} canViewModule={canViewModule}>
                    <BusinessRulesPage apiClient={apiClient} />
                  </ProtectedRoute>
                </AppLayout>
              } />
              {/* Admin-only, passend zum Backend (AUDIT.md #11): Geschaeftsregeln und
                  Datenbank-Reset sind dort Admins vorbehalten. Ohne diese Zeile
                  saehe ein Mitarbeiter mit `can_view_settings` die Seite und
                  bekaeme beim Speichern ein 403. */}
              <Route path="/settings/database" element={
                <AppLayout user={user} onLogout={handleLogout}>
                  <ProtectedRoute adminOnly={true} user={user} hasPermission={hasPermission} canViewModule={canViewModule}>
                    <DatabaseSettingsPage apiClient={apiClient} />
                  </ProtectedRoute>
                </AppLayout>
              } />
              <Route path="/settings/product-templates" element={
                <AppLayout user={user} onLogout={handleLogout}>
                  <ProtectedRoute adminOnly={true} user={user} hasPermission={hasPermission} canViewModule={canViewModule}>
                    <ProductTemplatesPage apiClient={apiClient} />
                  </ProtectedRoute>
                </AppLayout>
              } />
            </>
          ) : null}

          {/* Catch all - redirect to home or dashboard */}
          <Route path="*" element={<Navigate to={isAuthenticated ? "/dashboard" : "/"} replace />} />
        </Routes>
        <Toaster />
        </ConfirmProvider>
      </BrowserRouter>
    </div>
  );
}

export default App;