import React, { useMemo, useState } from 'react';
import { Pencil, Check, X, AlertTriangle } from 'lucide-react';
import { Button } from '../../ui/button';
import { Select, SelectTrigger, SelectValue, SelectContent, SelectItem } from '../../ui/select';
import { contactName, contactFunctionLabel } from '../../shared/contactLabels';

const ALLOWED_STATUSES = ['draft', 'pending', 'confirmed'];

const SupplierInfoCard = ({ order, suppliers, onSupplierChange, saving = false }) => {
  const canEdit = !!onSupplierChange && ALLOWED_STATUSES.includes(order?.status);

  // Verteilung der Lieferanten über alle Positionen: {supplier_id: {name, count}}
  const supplierBreakdown = useMemo(() => {
    const items = order?.items || [];
    const map = new Map();
    for (const it of items) {
      const sid = it.supplier_id || order?.supplier_id || null;
      const sname = it.supplier_name || order?.supplier_name || 'Unbekannt';
      const key = sid || 'none';
      const entry = map.get(key) || { supplier_id: sid, supplier_name: sname, count: 0 };
      entry.count += 1;
      map.set(key, entry);
    }
    return Array.from(map.values());
  }, [order]);

  const isMixed = supplierBreakdown.length > 1;
  const headerSupplierId = order?.supplier_id || order?.items?.[0]?.supplier_id || '';
  const headerSupplier = suppliers.find((s) => s.id === headerSupplierId);

  const [editing, setEditing] = useState(false);
  const [draftSupplierId, setDraftSupplierId] = useState(headerSupplierId);

  const startEdit = () => {
    setDraftSupplierId(headerSupplierId);
    setEditing(true);
  };

  const cancelEdit = () => {
    setDraftSupplierId(headerSupplierId);
    setEditing(false);
  };

  const commitEdit = async () => {
    if (!draftSupplierId) {
      setEditing(false);
      return;
    }
    const target = suppliers.find((s) => s.id === draftSupplierId);
    if (!target) return;
    // Bei gleichem Header-Supplier und gemischten Positionen trotzdem senden,
    // damit die Positionen einheitlich gemacht werden.
    if (draftSupplierId === headerSupplierId && !isMixed) {
      setEditing(false);
      return;
    }
    const ok = await onSupplierChange(target);
    if (ok) setEditing(false);
  };

  if (!headerSupplier && !editing && !canEdit && !isMixed) return null;

  return (
    <div className="card" data-testid="po-supplier-info-card">
      <div className="card-header flex items-center justify-between">
        <h3 className="card-title">Lieferant</h3>
        {canEdit && !editing && (
          <Button
            size="sm"
            variant="ghost"
            onClick={startEdit}
            data-testid="po-supplier-edit-btn"
            className="h-7 px-2 text-xs"
          >
            <Pencil className="h-3 w-3 mr-1" />
            Ändern
          </Button>
        )}
      </div>
      <div className="card-body space-y-3">
        {editing ? (
          <div className="space-y-2">
            <label className="text-xs font-medium text-gray-500">Lieferant wechseln</label>
            <Select value={draftSupplierId} onValueChange={setDraftSupplierId}>
              <SelectTrigger data-testid="po-supplier-select">
                <SelectValue placeholder="Lieferant wählen…" />
              </SelectTrigger>
              <SelectContent>
                {suppliers.map((s) => (
                  <SelectItem key={s.id} value={s.id}>
                    {s.name}{s.supplier_number ? ` (#${s.supplier_number})` : ''}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <p className="text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded px-2 py-1">
              Der neue Lieferant wird automatisch auch auf allen Positionen gesetzt.
            </p>
            <div className="flex gap-2">
              <Button
                size="sm"
                onClick={commitEdit}
                disabled={saving || !draftSupplierId}
                data-testid="po-supplier-save-btn"
              >
                <Check className="h-3 w-3 mr-1" />
                Übernehmen
              </Button>
              <Button
                size="sm"
                variant="outline"
                onClick={cancelEdit}
                disabled={saving}
                data-testid="po-supplier-cancel-btn"
              >
                <X className="h-3 w-3 mr-1" />
                Abbrechen
              </Button>
            </div>
          </div>
        ) : isMixed ? (
          <div className="space-y-3" data-testid="po-supplier-mixed">
            <div className="flex items-start gap-2 rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-amber-800">
              <AlertTriangle className="h-4 w-4 mt-0.5 flex-shrink-0" />
              <div className="text-sm">
                <p className="font-semibold">Mehrere Lieferanten</p>
                <p className="text-xs">
                  Diese Bestellung enthält Positionen mit unterschiedlichen Lieferanten. Für PDF-Versand und Bestellabwicklung empfiehlt sich ein einheitlicher Lieferant.
                </p>
              </div>
            </div>
            <div>
              <label className="text-xs font-medium text-gray-500">Übersicht Positions-Lieferanten</label>
              <ul className="mt-1 divide-y divide-gray-100 border border-gray-200 rounded-md">
                {supplierBreakdown.map((b) => (
                  <li
                    key={b.supplier_id || 'none'}
                    className="flex justify-between items-center px-2 py-1.5 text-sm"
                    data-testid={`po-supplier-mixed-row-${b.supplier_id || 'none'}`}
                  >
                    <span className="font-medium text-gray-800">{b.supplier_name || 'Ohne Lieferant'}</span>
                    <span className="text-xs text-gray-500">{b.count} Position{b.count > 1 ? 'en' : ''}</span>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        ) : (
          <>
            <p className="font-semibold text-lg" data-testid="po-supplier-name">{headerSupplier?.name || order?.supplier_name || '–'}</p>
            {headerSupplier?.supplier_address && (
              <div>
                <label className="text-xs font-medium text-gray-500">Adresse</label>
                <p className="text-sm">
                  {headerSupplier.supplier_address.street}<br />
                  {headerSupplier.supplier_address.postal_code} {headerSupplier.supplier_address.city}<br />
                  {headerSupplier.supplier_address.country}
                </p>
              </div>
            )}
            {headerSupplier?.email_orders && (
              <div>
                <label className="text-xs font-medium text-gray-500">E-Mail (Bestellungen)</label>
                <p className="text-sm">{headerSupplier.email_orders}</p>
              </div>
            )}
            {headerSupplier?.email_inquiries && headerSupplier.email_inquiries !== headerSupplier.email_orders && (
              <div>
                <label className="text-xs font-medium text-gray-500">E-Mail (Anfragen)</label>
                <p className="text-sm">{headerSupplier.email_inquiries}</p>
              </div>
            )}
            {(headerSupplier?.delivery_time_min || headerSupplier?.delivery_time_max) && (
              <div>
                <label className="text-xs font-medium text-gray-500">Lieferzeit</label>
                <p className="text-sm">{headerSupplier.delivery_time_min && headerSupplier.delivery_time_max ? `${headerSupplier.delivery_time_min} - ${headerSupplier.delivery_time_max} Wochen` : headerSupplier.delivery_time_min ? `ab ${headerSupplier.delivery_time_min} Wochen` : `bis ${headerSupplier.delivery_time_max} Wochen`}</p>
              </div>
            )}
            {headerSupplier?.supplier_number && (
              <div>
                <label className="text-xs font-medium text-gray-500">Lieferantennummer</label>
                <p className="text-sm">#{headerSupplier.supplier_number}</p>
              </div>
            )}
            {headerSupplier?.contacts?.length > 0 && (
              <div>
                <label className="text-xs font-medium text-gray-500">Ansprechpartner</label>
                {/* `ContactPerson` hat weder `name` noch `role`, sondern
                    `first_name`/`last_name`/`function` — bis 2026-08-17 blieben
                    Name und Funktion hier deshalb unsichtbar. */}
                {headerSupplier.contacts.map((c, i) => (
                  <p key={c.id || i} className="text-sm">
                    {contactName(c) || '—'}
                    {c.function ? ` (${contactFunctionLabel(c.function)})` : ''}
                    {c.phone ? ` · ${c.phone}` : ''}
                  </p>
                ))}
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
};

export default SupplierInfoCard;
