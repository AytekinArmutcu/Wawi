import React from 'react';

const DeliveryNoteSelectionModal = ({ deliveryNotes, customers, onSelect, onClose }) => {
  return (
    <div className="modal-overlay" onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div className="modal" style={{ maxWidth: '650px' }} onClick={(e) => e.stopPropagation()}>
        <div className="modal-header"><h3 className="modal-title">Rechnung aus Lieferschein erstellen</h3></div>
        <div className="modal-body">
          {deliveryNotes.length === 0 ? (
            <p className="text-gray-500 text-center py-8">Keine Lieferscheine vorhanden.</p>
          ) : (
            <div className="space-y-2" style={{ maxHeight: '400px', overflowY: 'auto' }}>
              {deliveryNotes.map(dn => {
                const cust = customers.find(c => c.id === dn.customer_id);
                const custName = cust ? (cust.company_name || cust.company || `${cust.first_name || ''} ${cust.last_name || ''}`.trim()) : dn.recipient_name || '-';
                return (
                  <div key={dn.id} className="flex items-center justify-between p-3 border rounded-md hover:bg-gray-50 cursor-pointer"
                    style={{ borderLeft: '3px solid #86154B' }} onClick={() => onSelect(dn.id)} data-testid={`delivery-note-${dn.delivery_note_number}`}>
                    <div>
                      <div className="font-semibold text-sm">{dn.delivery_note_number || 'LS-???'}</div>
                      <div className="text-xs text-gray-500">{custName} | Empf.: {dn.recipient_name || '-'}</div>
                    </div>
                    <div className="text-xs text-gray-400">{dn.created_at ? new Date(dn.created_at).toLocaleDateString('de-DE') : ''}</div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
        <div className="modal-footer"><button onClick={onClose} className="btn btn-secondary">Abbrechen</button></div>
      </div>
    </div>
  );
};

const OrderConfirmationSelectionModal = ({ orderConfirmations, customers, onSelect, onClose }) => {
  return (
    <div className="modal-overlay" onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div className="modal" style={{ maxWidth: '700px' }} onClick={(e) => e.stopPropagation()}>
        <div className="modal-header"><h3 className="modal-title">Rechnung aus Auftragsbestätigung erstellen</h3></div>
        <div className="modal-body">
          {(!orderConfirmations || orderConfirmations.length === 0) ? (
            <p className="text-gray-500 text-center py-8">Keine Auftragsbestätigungen vorhanden.</p>
          ) : (
            <div className="space-y-2" style={{ maxHeight: '400px', overflowY: 'auto' }}>
              {orderConfirmations.map(oc => {
                const custName = oc.customer_name || customers.find(c => c.id === oc.customer_id)?.company_name || '-';
                const itemCount = (oc.items || []).length;
                const total = oc.total_amount || oc.subtotal || 0;
                return (
                  <div key={oc.id} className="flex items-center justify-between p-3 border rounded-md hover:bg-gray-50 cursor-pointer"
                    style={{ borderLeft: '3px solid #2563eb' }} onClick={() => onSelect(oc.id)} data-testid={`oc-select-${oc.confirmation_number}`}>
                    <div>
                      <div className="font-semibold text-sm">{oc.confirmation_number || 'AB-???'}</div>
                      <div className="text-xs text-gray-500">{custName} | {itemCount} Position(en) | {parseFloat(total).toFixed(2)} EUR</div>
                      {oc.project_number && <div className="text-xs text-gray-400">Projekt: {oc.project_number}</div>}
                    </div>
                    <div className="text-right">
                      <div className="text-xs text-gray-400">{oc.created_at ? new Date(oc.created_at).toLocaleDateString('de-DE') : ''}</div>
                      <span className={`text-xs px-2 py-0.5 rounded ${oc.status === 'confirmed' ? 'bg-green-100 text-green-700' : 'bg-gray-100 text-gray-600'}`}>{oc.status === 'confirmed' ? 'Bestätigt' : oc.status === 'draft' ? 'Entwurf' : oc.status}</span>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
        <div className="modal-footer"><button onClick={onClose} className="btn btn-secondary">Abbrechen</button></div>
      </div>
    </div>
  );
};

export { DeliveryNoteSelectionModal, OrderConfirmationSelectionModal };
