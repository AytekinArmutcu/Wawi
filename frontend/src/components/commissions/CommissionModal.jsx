import React from 'react';

export const CommissionModal = ({ show, onClose, onSubmit, commissionData, setCommissionData, commissionPartners, invoices, getCustomerName }) => {
  if (!show) return null;

  const handleSubmit = (e) => {
    e.preventDefault();
    onSubmit();
  };

  return (
    <div className="modal-overlay" onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <h3 className="modal-title">Neue Provision erstellen</h3>
        </div>
        <form onSubmit={handleSubmit}>
          <div className="modal-body space-y-4">
            <div className="form-group">
              <label className="form-label">Vertriebspartner *</label>
              <select
                className="form-input"
                value={commissionData.partner_id}
                onChange={(e) => {
                  const partnerId = e.target.value;
                  const partner = commissionPartners.find((p) => p.id === partnerId);
                  const rate = partner ? (partner.commission_rate_new ?? partner.commission_rate ?? 3) : '';
                  setCommissionData({ ...commissionData, partner_id: partnerId, commission_rate: rate });
                }}
                required
              >
                <option value="">Partner auswählen</option>
                {commissionPartners.filter((p) => p.is_active && !p.geloescht_am).map((partner) => (
                  <option key={partner.id} value={partner.id}>
                    {partner.name} (Neu: {partner.commission_rate_new ?? partner.commission_rate ?? 3}% / Bestand: {partner.commission_rate_existing ?? 1}%)
                  </option>
                ))}
              </select>
            </div>
            <div className="form-group">
              <label className="form-label">Rechnung *</label>
              <select className="form-input" value={commissionData.invoice_id} onChange={(e) => setCommissionData({ ...commissionData, invoice_id: e.target.value })} required>
                <option value="">Rechnung auswählen</option>
                {invoices.map((invoice) => {
                  const total = (invoice.items || []).reduce((sum, item) => {
                    const net = item.total_price || ((parseFloat(item.quantity) || 0) / 1000 * (parseFloat(item.price_per_1000) || 0));
                    const tax = net * ((item.tax_rate || 19) / 100);
                    return sum + net + tax;
                  }, 0);
                  return (
                    <option key={invoice.id} value={invoice.id}>
                      {invoice.invoice_number} - {(total || 0).toFixed(2)} &euro; ({getCustomerName(invoice.customer_id)})
                    </option>
                  );
                })}
              </select>
            </div>
            <div className="form-group">
              <label className="form-label">Abweichender Provisionssatz (%)</label>
              <input
                type="number"
                className="form-input"
                step="0.01"
                value={commissionData.commission_rate}
                onChange={(e) => setCommissionData({ ...commissionData, commission_rate: e.target.value })}
                placeholder="Leer = Standard (Neukunde 3% / Bestand 1%)"
              />
            </div>
          </div>
          <div className="modal-footer">
            <button type="button" onClick={onClose} className="btn btn-secondary">Abbrechen</button>
            <button type="submit" className="btn btn-primary">Provision erstellen</button>
          </div>
        </form>
      </div>
    </div>
  );
};
