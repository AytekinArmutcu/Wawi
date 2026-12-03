import React, { useMemo } from 'react';
import { Calculator } from 'lucide-react';

const StatusBadge = ({ status }) => {
  const cls = status === 'paid' ? 'badge-success' : status === 'calculated' ? 'badge-info' : 'badge-error';
  const label = status === 'paid' ? 'Ausgezahlt' : status === 'calculated' ? 'Berechnet' : 'Storniert';
  return <span className={`badge ${cls}`}>{label}</span>;
};

export const CommissionsListTab = ({
  commissions, commissionPartners,
  filterMonth, setFilterMonth, filterMonthTo, setFilterMonthTo, filterPartner, setFilterPartner,
  getCustomerName, getInvoiceNumber,
}) => {
  const filtered = useMemo(() => commissions.filter((c) => {
    if (filterPartner && c.partner_id !== filterPartner) return false;
    if (filterMonth || filterMonthTo) {
      const d = new Date(c.commission_date);
      const m = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`;
      if (filterMonth && m < filterMonth) return false;
      if (filterMonthTo && m > filterMonthTo) return false;
    }
    return true;
  }), [commissions, filterMonth, filterMonthTo, filterPartner]);

  const totalProvision = filtered.reduce((s, c) => s + (c.commission_amount || 0), 0);
  const totalUmsatz = filtered.reduce((s, c) => s + (c.invoice_amount || 0), 0);
  const showSummary = (filterMonth || filterMonthTo || filterPartner) && filtered.length > 0;

  return (
    <div className="space-y-4">
      {/* Filter Row */}
      <div className="card">
        <div className="card-body">
          <div className="flex items-center gap-4">
            <div className="flex-1">
              <label className="text-xs font-medium text-gray-500 mb-1 block">Zeitraum von</label>
              <input type="month" className="form-input" value={filterMonth} onChange={(e) => setFilterMonth(e.target.value)} data-testid="filter-month-from" />
            </div>
            <div className="flex-1">
              <label className="text-xs font-medium text-gray-500 mb-1 block">Zeitraum bis</label>
              <input type="month" className="form-input" value={filterMonthTo} onChange={(e) => setFilterMonthTo(e.target.value)} data-testid="filter-month-to" />
            </div>
            <div className="flex-1">
              <label className="text-xs font-medium text-gray-500 mb-1 block">Vertriebspartner</label>
              <select className="form-input" value={filterPartner} onChange={(e) => setFilterPartner(e.target.value)} data-testid="filter-partner">
                <option value="">Alle Partner</option>
                {commissionPartners.map((p) => (
                  <option key={p.id} value={p.id}>{p.name}{p.company ? ` (${p.company})` : ''}</option>
                ))}
              </select>
            </div>
            {(filterMonth || filterMonthTo || filterPartner) && (
              <div className="pt-5">
                <button className="btn btn-secondary btn-sm" onClick={() => { setFilterMonth(''); setFilterMonthTo(''); setFilterPartner(''); }} data-testid="clear-filters">
                  Filter zurücksetzen
                </button>
              </div>
            )}
          </div>
        </div>
      </div>

      {showSummary && (
        <div className="grid grid-cols-3 gap-4">
          <div className="card"><div className="card-body text-center py-3">
            <div className="text-xl font-bold text-green-600">{totalProvision.toFixed(2)} &euro;</div>
            <div className="text-xs text-gray-500">Gesamtprovision</div>
          </div></div>
          <div className="card"><div className="card-body text-center py-3">
            <div className="text-xl font-bold text-[#86154B]">{totalUmsatz.toFixed(2)} &euro;</div>
            <div className="text-xs text-gray-500">Umsatz</div>
          </div></div>
          <div className="card"><div className="card-body text-center py-3">
            <div className="text-xl font-bold text-purple-600">{filtered.length}</div>
            <div className="text-xs text-gray-500">Provisionen</div>
          </div></div>
        </div>
      )}

      <div className="card">
        <div className="card-body p-0 overflow-x-auto">
          <table className="table">
            <thead>
              <tr>
                <th>Partner</th><th>Rechnung</th><th>Kunde</th><th>Rechnungsbetrag</th>
                <th>Provisionssatz</th><th>Provision</th><th>Datum</th><th>Status</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((commission) => {
                const partner = commissionPartners.find((p) => p.id === commission.partner_id);
                return (
                  <tr key={commission.id}>
                    <td>{partner ? partner.name : 'Unbekannt'}{partner?.geloescht_am && <span className="text-xs text-gray-500"> (gelöscht)</span>}</td>
                    <td className="font-mono text-sm">{getInvoiceNumber(commission.invoice_id)}</td>
                    <td>{getCustomerName(commission)}</td>
                    <td className="font-semibold">{(commission.invoice_amount || 0).toFixed(2)} &euro;</td>
                    <td>{commission.commission_rate}%</td>
                    <td className="font-semibold text-green-600">{commission.commission_amount.toFixed(2)} &euro;</td>
                    <td>{new Date(commission.commission_date).toLocaleDateString('de-DE')}</td>
                    <td><StatusBadge status={commission.status} /></td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          {filtered.length === 0 && (
            <div className="text-center py-8 text-gray-500">
              <Calculator className="h-12 w-12 mx-auto mb-4 text-gray-300" />
              <p>{(filterMonth || filterMonthTo || filterPartner) ? 'Keine Provisionen für den gewählten Filter' : 'Noch keine Provisionen erstellt'}</p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
