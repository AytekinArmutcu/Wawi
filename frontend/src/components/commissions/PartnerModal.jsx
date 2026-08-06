import React from 'react';

export const PartnerModal = ({ show, onClose, onSubmit, partnerData, setPartnerData, editing }) => {
  if (!show) return null;

  const set = (patch) => setPartnerData({ ...partnerData, ...patch });

  const handleSubmit = (e) => {
    e.preventDefault();
    onSubmit();
  };

  return (
    <div className="modal-overlay" onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div className="modal" style={{ maxWidth: '600px' }} onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <h3 className="modal-title">{editing ? 'Vertriebler bearbeiten' : 'Neuer Vertriebler'}</h3>
        </div>
        <form onSubmit={handleSubmit}>
          <div className="modal-body space-y-4">
            <div className="form-group">
              <label className="form-label">Name *</label>
              <input type="text" className="form-input" value={partnerData.name} onChange={(e) => set({ name: e.target.value })} required data-testid="partner-name" />
            </div>
            <div className="grid grid-cols-3 gap-4">
              <div className="form-group col-span-2">
                <label className="form-label">Straße</label>
                <input type="text" className="form-input" value={partnerData.street} onChange={(e) => set({ street: e.target.value })} data-testid="partner-street" />
              </div>
              <div className="form-group">
                <label className="form-label">Hausnr.</label>
                <input type="text" className="form-input" value={partnerData.house_number} onChange={(e) => set({ house_number: e.target.value })} data-testid="partner-house-number" />
              </div>
            </div>
            <div className="grid grid-cols-3 gap-4">
              <div className="form-group">
                <label className="form-label">PLZ</label>
                <input type="text" className="form-input" value={partnerData.postal_code} onChange={(e) => set({ postal_code: e.target.value })} data-testid="partner-plz" />
              </div>
              <div className="form-group col-span-2">
                <label className="form-label">Stadt</label>
                <input type="text" className="form-input" value={partnerData.city} onChange={(e) => set({ city: e.target.value })} data-testid="partner-city" />
              </div>
            </div>
            <div className="form-group">
              <label className="form-label">USt-ID-Nr.</label>
              <input type="text" className="form-input" value={partnerData.vat_id} onChange={(e) => set({ vat_id: e.target.value })} placeholder="z.B. DE123456789" data-testid="partner-vat-id" />
            </div>
            <div className="grid grid-cols-2 gap-4">
              <div className="form-group">
                <label className="form-label">E-Mail</label>
                <input type="email" className="form-input" value={partnerData.email} onChange={(e) => set({ email: e.target.value })} data-testid="partner-email" />
              </div>
              <div className="form-group">
                <label className="form-label">Telefon</label>
                <input type="tel" className="form-input" value={partnerData.phone} onChange={(e) => set({ phone: e.target.value })} data-testid="partner-phone" />
              </div>
            </div>
            <div className="p-3 bg-green-50 border border-green-200 rounded-lg">
              <p className="text-sm font-medium text-green-800 mb-3">Provisionssätze (fest: prozentual)</p>
              <div className="grid grid-cols-2 gap-4">
                <div className="form-group">
                  <label className="form-label text-green-700">Neukunden (%)</label>
                  <input type="number" className="form-input" step="0.1" value={partnerData.commission_rate_new} onChange={(e) => set({ commission_rate_new: parseFloat(e.target.value) || 0 })} data-testid="partner-rate-new" />
                </div>
                <div className="form-group">
                  <label className="form-label text-blue-700">Bestandskunden (%)</label>
                  <input type="number" className="form-input" step="0.1" value={partnerData.commission_rate_existing} onChange={(e) => set({ commission_rate_existing: parseFloat(e.target.value) || 0 })} data-testid="partner-rate-existing" />
                </div>
              </div>
            </div>
            <div className="form-group">
              <label className="form-label">Status</label>
              <select className="form-input" value={partnerData.is_active} onChange={(e) => set({ is_active: e.target.value === 'true' })} data-testid="partner-status">
                <option value="true">Aktiv</option>
                <option value="false">Inaktiv</option>
              </select>
            </div>
          </div>
          <div className="modal-footer">
            <button type="button" onClick={onClose} className="btn btn-secondary">Abbrechen</button>
            <button type="submit" className="btn btn-primary" data-testid="partner-submit">{editing ? 'Aktualisieren' : 'Erstellen'}</button>
          </div>
        </form>
      </div>
    </div>
  );
};
