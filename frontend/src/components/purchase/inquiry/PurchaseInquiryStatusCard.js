import React from 'react';
import { StatusBadge, VorgangBadge } from '../../shared/StatusBadge';
import { useVorgaenge } from '../../shared/useVorgaenge';

const PurchaseInquiryStatusCard = ({ purchaseInquiry, editing, editForm, setEditForm, displayItemsCount }) => {
  const vorgaenge = useVorgaenge([purchaseInquiry.project_number], purchaseInquiry.status);
  return (
  <div className="card">
    <div className="card-body">
      <div className="grid grid-cols-4 gap-4">
        <div>
          <p className="text-sm text-gray-600">Status</p>
          {editing ? (
            <select
              className="form-input mt-1"
              value={editForm.status}
              onChange={(e) => setEditForm({ ...editForm, status: e.target.value })}
              data-testid="status-select"
            >
              <option value="pending">Offen</option>
              <option value="ordered">Bestellt</option>
              <option value="completed">Abgeschlossen</option>
              <option value="cancelled">Storniert</option>
            </select>
          ) : (
            <>
              <StatusBadge status={purchaseInquiry.status} form="detail" />
              <div className="mt-1"><VorgangBadge stufe={vorgaenge[purchaseInquiry.project_number]} /></div>
            </>
          )}
        </div>
        <div>
          <p className="text-sm text-gray-600">Erstellt am</p>
          <p className="font-medium">{new Date(purchaseInquiry.created_at).toLocaleDateString('de-DE')}</p>
        </div>
        <div>
          <p className="text-sm text-gray-600">Anzahl Positionen</p>
          <p className="font-medium">{displayItemsCount}</p>
        </div>
        <div>
          <p className="text-sm text-gray-600">Letzte &Auml;nderung</p>
          <p className="font-medium">
            {purchaseInquiry.updated_at ? new Date(purchaseInquiry.updated_at).toLocaleDateString('de-DE') : '-'}
          </p>
        </div>
      </div>
    </div>
  </div>
  );
};

export default PurchaseInquiryStatusCard;
