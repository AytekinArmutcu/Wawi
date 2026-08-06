import React from 'react';

const PurchaseInquiryStatusCard = ({ purchaseInquiry, editing, editForm, setEditForm, displayItemsCount }) => (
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
              <option value="pending">Ausstehend</option>
              <option value="ordered">Bestellt</option>
              <option value="completed">Abgeschlossen</option>
              <option value="cancelled">Storniert</option>
            </select>
          ) : (
            <span className={`inline-block px-3 py-1 mt-1 rounded-full text-sm font-medium ${
              purchaseInquiry.status === 'pending' ? 'bg-yellow-100 text-yellow-800' :
              purchaseInquiry.status === 'ordered' ? 'bg-blue-100 text-blue-800' :
              purchaseInquiry.status === 'completed' ? 'bg-green-100 text-green-800' :
              purchaseInquiry.status === 'quoted' ? 'bg-indigo-100 text-indigo-800' :
              'bg-red-100 text-red-800'
            }`}>
              {purchaseInquiry.status === 'pending' ? 'Ausstehend' :
               purchaseInquiry.status === 'ordered' ? 'Bestellt' :
               purchaseInquiry.status === 'completed' ? 'Abgeschlossen' :
               purchaseInquiry.status === 'quoted' ? 'Angeboten' :
               purchaseInquiry.status === 'cancelled' ? 'Storniert' : purchaseInquiry.status}
            </span>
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

export default PurchaseInquiryStatusCard;
