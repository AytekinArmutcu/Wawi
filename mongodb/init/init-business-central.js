// MongoDB Initialization Script für Business Central
// Wird automatisch beim ersten Start der MongoDB ausgeführt

// Datenbank erstellen und verwenden
db = db.getSiblingDB('business_central');

// Admin-Benutzer erstellen (falls noch nicht vorhanden)
db.createUser({
  user: 'business_central_user',
  pwd: 'bc_user_password_2024',
  roles: [
    {
      role: 'readWrite',
      db: 'business_central'
    }
  ]
});

// Collections erstellen mit Indexes für Performance
// Users Collection
db.createCollection('users');
db.users.createIndex({ email: 1 }, { unique: true });
db.users.createIndex({ created_at: -1 });

// Customers Collection
db.createCollection('customers');
db.customers.createIndex({ customer_number: 1 }, { unique: true });
db.customers.createIndex({ "company": "text", "first_name": "text", "last_name": "text" });
db.customers.createIndex({ created_at: -1 });

// Suppliers Collection
db.createCollection('suppliers');
db.suppliers.createIndex({ supplier_number: 1 }, { unique: true });
db.suppliers.createIndex({ "name": "text" });
db.suppliers.createIndex({ created_at: -1 });

// Articles Collection
db.createCollection('articles');
// Kein Unique-Index auf 'sku': das Feld existiert im Datenmodell nicht (mehr).
// Jedes Dokument haette damit sku=null, und ein Unique-Index erlaubt null nur
// EINMAL -- es koennte also nur ein einziger Artikel in der DB existieren.
db.articles.createIndex({ "name": "text", "description": "text" });
db.articles.createIndex({ category: 1 });

// Invoices Collection
db.createCollection('invoices');
db.invoices.createIndex({ invoice_number: 1 }, { unique: true });
db.invoices.createIndex({ customer_id: 1 });
db.invoices.createIndex({ invoice_date: -1 });
db.invoices.createIndex({ due_date: 1 });
db.invoices.createIndex({ status: 1 });

// Stock Collection
db.createCollection('stock');
// Das Feld heisst im Modell 'variant_id' (models/article.py::Stock), nicht 'variant_sku'.
// Mit dem falschen Namen war der Wert immer null und es konnte pro Artikel nur EIN
// Bestandssatz existieren.
db.stock.createIndex({ article_id: 1, variant_id: 1 }, { unique: true });
db.stock.createIndex({ quantity: 1 });

// Logistik Collections
db.createCollection('transport_providers');
db.transport_providers.createIndex({ name: 1 });
db.transport_providers.createIndex({ code: 1 }, { unique: true });

db.createCollection('shipments');
db.shipments.createIndex({ shipment_number: 1 }, { unique: true });
db.shipments.createIndex({ customer_id: 1 });
db.shipments.createIndex({ status: 1 });
db.shipments.createIndex({ created_at: -1 });

db.createCollection('packing_lists');
db.packing_lists.createIndex({ packing_list_number: 1 }, { unique: true });
db.packing_lists.createIndex({ customer_id: 1 });

db.createCollection('goods_receipts');
db.goods_receipts.createIndex({ receipt_number: 1 }, { unique: true });
db.goods_receipts.createIndex({ supplier_id: 1 });

// Accounting Collections
db.createCollection('cost_centers');
db.cost_centers.createIndex({ code: 1 }, { unique: true });

db.createCollection('credit_notes');
db.credit_notes.createIndex({ credit_note_number: 1 }, { unique: true });
db.credit_notes.createIndex({ customer_id: 1 });

db.createCollection('dunning_processes');
db.dunning_processes.createIndex({ customer_id: 1 });
db.dunning_processes.createIndex({ invoice_id: 1 });

db.createCollection('commissions');
db.commissions.createIndex({ invoice_id: 1 });
db.commissions.createIndex({ partner_id: 1 });

db.createCollection('commission_partners');
db.commission_partners.createIndex({ name: 1 });

// Customer History Collection
db.createCollection('customer_history');
db.customer_history.createIndex({ customer_id: 1 });
db.customer_history.createIndex({ interaction_date: -1 });

print('Business Central Database initialized successfully!');
print('Collections created with appropriate indexes for optimal performance.');
print('Database: business_central');
print('User: business_central_user created with readWrite permissions.');