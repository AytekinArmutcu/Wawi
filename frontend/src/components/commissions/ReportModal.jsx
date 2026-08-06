import React from 'react';
import { Calculator } from 'lucide-react';

export const ReportModal = ({ show, onClose, reportData, partner, reportPeriod, setReportPeriod, onRefresh }) => {
  if (!show || !reportData) return null;

  return (
    <div className="modal-overlay" onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div className="modal" style={{ maxWidth: '800px' }} onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <h3 className="modal-title">Provisionsbericht - {partner?.name}</h3>
        </div>
        <div className="modal-body">
          <div className="mb-6 p-4 bg-gray-50 rounded-lg">
            <h4 className="font-semibold mb-3">Berichtszeitraum</h4>
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="form-label">Von</label>
                <input type="date" className="form-input" value={reportPeriod.start} onChange={(e) => setReportPeriod({ ...reportPeriod, start: e.target.value })} />
              </div>
              <div>
                <label className="form-label">Bis</label>
                <input type="date" className="form-input" value={reportPeriod.end} onChange={(e) => setReportPeriod({ ...reportPeriod, end: e.target.value })} />
              </div>
            </div>
            <button onClick={onRefresh} className="btn btn-primary btn-sm mt-3">Bericht aktualisieren</button>
          </div>
          <div className="grid grid-cols-3 gap-4 mb-6">
            <div className="card"><div className="card-body text-center">
              <div className="text-2xl font-bold text-green-600">{(reportData.total_commission || 0).toFixed(2)} &euro;</div>
              <div className="text-sm text-gray-600">Gesamtprovision</div>
            </div></div>
            <div className="card"><div className="card-body text-center">
              <div className="text-2xl font-bold text-[#86154B]">{(reportData.total_sales || 0).toFixed(2)} &euro;</div>
              <div className="text-sm text-gray-600">Verkaufssumme</div>
            </div></div>
            <div className="card"><div className="card-body text-center">
              <div className="text-2xl font-bold text-purple-600">{reportData.commission_count}</div>
              <div className="text-sm text-gray-600">Provisionen</div>
            </div></div>
          </div>
          <div className="space-y-3 max-h-96 overflow-y-auto">
            <h5 className="font-semibold">Detaillierte Provisionsliste</h5>
            {reportData.commissions.map((commission) => (
              <div key={commission.id} className="border border-gray-200 rounded-lg p-3">
                <div className="flex justify-between items-start">
                  <div>
                    <div className="font-semibold">{commission.invoice_number}</div>
                    <div className="text-sm text-gray-600">{commission.customer_name}</div>
                    <div className="text-xs text-gray-500">{new Date(commission.commission_date).toLocaleDateString('de-DE')}</div>
                  </div>
                  <div className="text-right">
                    <div className="font-semibold text-green-600">{(commission.commission_amount || 0).toFixed(2)} &euro;</div>
                    <div className="text-sm text-gray-600">{commission.commission_rate}%</div>
                    <div className="text-xs text-gray-500">von {commission.invoice_amount.toFixed(2)} &euro;</div>
                  </div>
                </div>
              </div>
            ))}
            {reportData.commissions.length === 0 && (
              <div className="text-center py-8 text-gray-500">
                <Calculator className="h-12 w-12 mx-auto mb-4 text-gray-300" />
                <p>Keine Provisionen im gewählten Zeitraum</p>
              </div>
            )}
          </div>
        </div>
        <div className="modal-footer">
          <button onClick={onClose} className="btn btn-secondary">Schließen</button>
        </div>
      </div>
    </div>
  );
};
