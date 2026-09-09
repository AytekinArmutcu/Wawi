// MongoDB Initialization Script für Business Central
// Wird automatisch beim ersten Start der MongoDB ausgeführt

// Datenbank erstellen und verwenden
db = db.getSiblingDB('business_central');

// Hier wurde bis 2026-09-09 ein zweiter DB-Benutzer 'business_central_user'
// mit einem fest im Repo stehenden Passwort angelegt. Benutzt hat ihn nie
// jemand - die Anwendung verbindet sich als 'admin' (MONGO_URL in den
// Compose-Dateien). Es war also nur ein zweiter gueltiger Zugang, dessen
// Passwort jeder lesen konnte, der das Repo geklont hat.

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

// Hinweis: Die Collections 'stock' und 'stock_movements' gibt es nicht mehr.
// Der Lagerbestand wird ueber die packing_items des Lager-Kunden gefuehrt
// (is_internal_warehouse), siehe services/logistics_service.py.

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