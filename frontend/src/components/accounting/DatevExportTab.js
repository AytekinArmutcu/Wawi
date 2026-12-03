import React, { useState, useCallback } from 'react';
import { Download, AlertTriangle, RefreshCw, Info, Users } from 'lucide-react';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import apiClient from '../../utils/apiClient';
import downloadViaServerUrl from '../../utils/downloadFile';
import { useTableSort, SortableTh } from '../shared/useTableSort';

const DOC_TYPES = [
  { key: 'invoices', label: 'Ausgangsrechnungen & Storno' },
  { key: 'credit_notes', label: 'Gutschriften' },
  { key: 'incoming_invoices', label: 'Eingangsrechnungen' },
];

const TYPE_LABEL = {
  invoice: 'Rechnung',
  credit_note: 'Gutschrift',
  incoming_invoice: 'Eingangsrechnung',
};

/** Vormonat als Vorbelegung — der Zeitraum, den man üblicherweise abgibt. */
const defaultRange = () => {
  const now = new Date();
  const first = new Date(now.getFullYear(), now.getMonth() - 1, 1);
  const last = new Date(now.getFullYear(), now.getMonth(), 0);
  const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  return { from: iso(first), to: iso(last) };
};

const fmtEur = (v) =>
  `${(Number(v) || 0).toLocaleString('de-DE', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} EUR`;

const DatevExportTab = ({ toast }) => {
  const initial = defaultRange();
  const [dateFrom, setDateFrom] = useState(initial.from);
  const [dateTo, setDateTo] = useState(initial.to);
  const [types, setTypes] = useState(DOC_TYPES.map(t => t.key));
  const [onlyNew, setOnlyNew] = useState(true);
  const [preview, setPreview] = useState(null);
  const [loading, setLoading] = useState(false);

  const query = useCallback(
    () => `date_from=${dateFrom}&date_to=${dateTo}&types=${types.join(',')}&only_new=${onlyNew}`,
    [dateFrom, dateTo, types, onlyNew],
  );

  const loadPreview = async () => {
    setLoading(true);
    try {
      const res = await apiClient.get(`/datev/preview?${query()}`);
      setPreview(res.data);
    } catch (e) {
      setPreview(null);
      toast({
        title: 'Vorschau fehlgeschlagen',
        description: e?.response?.data?.detail || 'Zeitraum prüfen.',
        variant: 'destructive',
      });
    }
    setLoading(false);
  };

  const download = async (path, label) => {
    if (await downloadViaServerUrl(path)) {
      toast({ title: 'Download gestartet', description: `${label} wird heruntergeladen.` });
      // Die Belege werden dabei als exportiert markiert – Vorschau nachziehen.
      setTimeout(loadPreview, 2500);
    } else {
      toast({ title: 'Download fehlgeschlagen', description: 'Bitte neu anmelden.', variant: 'destructive' });
    }
  };

  const toggleType = (key) =>
    setTypes(prev => (prev.includes(key) ? prev.filter(t => t !== key) : [...prev, key]));

  // Die Vorschau ist die Stelle, an der man die Buchungen prüft — nach Konto
  // oder Betrag sortiert findet man Ausreißer und fehlende Konten sofort.
  // `preview` ist vor dem ersten Abruf `null`; der Hook läuft trotzdem
  // unbedingt, sonst bräche die Hook-Reihenfolge.
  const sort = useTableSort(preview?.bookings || [], {
    document_type: (b) => TYPE_LABEL[b.document_type] || b.document_type,
    document_number: (b) => b.document_number,
    date: (b) => b.date,
    booking_text: (b) => b.booking_text,
    debit_credit: (b) => b.debit_credit,
    // Fehlende Konten sind der häufigste Befund — sie sollen beim Sortieren
    // nicht als „leer ans Ende" verschwinden, deshalb der Platzhalter.
    account: (b) => b.account || 'fehlt',
    contra_account: (b) => b.contra_account || 'fehlt',
    tax_rate: (b) => Number(b.tax_rate) || 0,
    amount: (b) => Number(b.amount) || 0,
  }, 'date', 'asc');

  return (
    <div className="space-y-4" data-testid="datev-export-tab">
      <div className="card">
        <div className="card-body space-y-4">
          <div className="flex flex-wrap items-end gap-4">
            <div>
              <label className="text-xs text-gray-500 font-medium">Von</label>
              <Input type="date" className="h-9 text-sm mt-1" value={dateFrom}
                onChange={e => setDateFrom(e.target.value)} data-testid="datev-date-from" />
            </div>
            <div>
              <label className="text-xs text-gray-500 font-medium">Bis</label>
              <Input type="date" className="h-9 text-sm mt-1" value={dateTo}
                onChange={e => setDateTo(e.target.value)} data-testid="datev-date-to" />
            </div>
            <div className="flex flex-col gap-1">
              <span className="text-xs text-gray-500 font-medium">Belegarten</span>
              <div className="flex flex-wrap gap-3">
                {DOC_TYPES.map(t => (
                  <label key={t.key} className="flex items-center gap-1.5 text-sm cursor-pointer">
                    <input type="checkbox" checked={types.includes(t.key)} onChange={() => toggleType(t.key)}
                      data-testid={`datev-type-${t.key}`} />
                    {t.label}
                  </label>
                ))}
              </div>
            </div>
            <label className="flex items-center gap-1.5 text-sm cursor-pointer">
              <input type="checkbox" checked={onlyNew} onChange={e => setOnlyNew(e.target.checked)}
                data-testid="datev-only-new" />
              Nur noch nicht exportierte
            </label>
            <Button size="sm" className="h-9 bg-[#86154B] hover:bg-[#6e1140]" onClick={loadPreview}
              disabled={loading} data-testid="datev-preview-btn">
              <RefreshCw className={`h-3.5 w-3.5 mr-1 ${loading ? 'animate-spin' : ''}`} /> Vorschau
            </Button>
          </div>

          <p className="text-xs text-gray-400">
            Der Zeitraum muss in einem Kalenderjahr liegen — das DATEV-Belegdatum trägt kein Jahr.
          </p>
        </div>
      </div>

      {preview && (
        <>
          <div className="flex flex-wrap items-center gap-3">
            <span className="rounded-lg px-4 py-2.5 text-sm bg-blue-50 text-blue-700">
              <strong>{preview.count}</strong> Buchungen
            </span>
            <span className="rounded-lg px-4 py-2.5 text-sm bg-green-50 text-green-700">
              Summe <strong>{fmtEur(preview.total_amount)}</strong>
            </span>
            <div className="flex-1" />
            <Button size="sm" variant="outline" className="h-9 text-xs"
              onClick={() => download('/datev/debitoren', 'Debitorenliste')} data-testid="datev-debitors-btn">
              <Users className="h-3.5 w-3.5 mr-1" /> Debitorenliste
            </Button>
            <Button size="sm" className="h-9 text-xs bg-[#86154B] hover:bg-[#6e1140]"
              onClick={() => download(`/datev/buchungsstapel?${query()}`, 'Buchungsstapel')}
              disabled={!preview.count} data-testid="datev-download-btn">
              <Download className="h-3.5 w-3.5 mr-1" /> Buchungsstapel herunterladen
            </Button>
          </div>

          {!preview.config_complete && (
            <div className="border border-amber-300 bg-amber-50 rounded-lg p-3 text-sm text-amber-800 flex gap-2">
              <Info className="h-4 w-4 shrink-0 mt-0.5" />
              <span>
                Berater- und Mandantennummer fehlen (Einstellungen → Geschäftsregeln → DATEV).
                Ohne sie kann dein Steuerberater die Datei nicht zuordnen.
              </span>
            </div>
          )}

          {preview.warnings?.length > 0 && (
            <div className="border border-red-300 bg-red-50 rounded-lg p-3" data-testid="datev-warnings">
              <p className="text-sm font-semibold text-red-800 flex items-center gap-1.5 mb-1">
                <AlertTriangle className="h-4 w-4" /> {preview.warnings.length} Warnung(en)
              </p>
              <ul className="text-xs text-red-700 list-disc pl-5 space-y-0.5">
                {preview.warnings.map((w, i) => <li key={i}>{w}</li>)}
              </ul>
            </div>
          )}

          {preview.skipped?.length > 0 && (
            <div className="border border-gray-200 bg-gray-50 rounded-lg p-3" data-testid="datev-skipped">
              <p className="text-sm font-semibold text-gray-700 mb-1">
                {preview.skipped.length} Beleg(e) nicht enthalten
              </p>
              <ul className="text-xs text-gray-600 list-disc pl-5 space-y-0.5">
                {preview.skipped.map((w, i) => <li key={i}>{w}</li>)}
              </ul>
            </div>
          )}

          <div className="border rounded-lg overflow-x-auto bg-white">
            <table className="w-full text-xs" data-testid="datev-bookings-table">
              <thead>
                <tr className="bg-gray-50 border-b">
                  <SortableTh sort={sort} columnKey="document_type" className="text-left px-2 py-1.5 font-medium text-gray-600">Belegart</SortableTh>
                  <SortableTh sort={sort} columnKey="document_number" className="text-left px-2 py-1.5 font-medium text-gray-600">Beleg</SortableTh>
                  <SortableTh sort={sort} columnKey="date" className="text-left px-2 py-1.5 font-medium text-gray-600">Datum</SortableTh>
                  <SortableTh sort={sort} columnKey="booking_text" className="text-left px-2 py-1.5 font-medium text-gray-600">Buchungstext</SortableTh>
                  <SortableTh sort={sort} columnKey="debit_credit" className="text-center px-2 py-1.5 font-medium text-gray-600">S/H</SortableTh>
                  <SortableTh sort={sort} columnKey="account" className="text-right px-2 py-1.5 font-medium text-gray-600">Konto</SortableTh>
                  <SortableTh sort={sort} columnKey="contra_account" className="text-right px-2 py-1.5 font-medium text-gray-600">Gegenkonto</SortableTh>
                  <SortableTh sort={sort} columnKey="tax_rate" className="text-right px-2 py-1.5 font-medium text-gray-600">USt %</SortableTh>
                  <SortableTh sort={sort} columnKey="amount" className="text-right px-2 py-1.5 font-medium text-gray-600">Betrag</SortableTh>
                </tr>
              </thead>
              <tbody>
                {preview.bookings.length === 0 ? (
                  <tr><td colSpan={9} className="text-center py-6 text-gray-400">Keine Buchungen im Zeitraum</td></tr>
                ) : sort.sorted.map((b, i) => (
                  <tr key={`${b.document_number}-${i}`} className="border-b last:border-0">
                    <td className="px-2 py-1 text-gray-500">{TYPE_LABEL[b.document_type] || b.document_type}</td>
                    <td className="px-2 py-1 font-mono">{b.document_number}</td>
                    <td className="px-2 py-1">{new Date(b.date).toLocaleDateString('de-DE')}</td>
                    <td className="px-2 py-1">{b.booking_text}</td>
                    <td className="px-2 py-1 text-center font-mono">{b.debit_credit}</td>
                    <td className={`px-2 py-1 text-right font-mono ${b.account ? '' : 'text-red-600'}`}>{b.account || 'fehlt'}</td>
                    <td className={`px-2 py-1 text-right font-mono ${b.contra_account ? '' : 'text-red-600'}`}>{b.contra_account || 'fehlt'}</td>
                    <td className="px-2 py-1 text-right font-mono">{b.tax_rate}</td>
                    <td className="px-2 py-1 text-right font-mono font-medium">{fmtEur(b.amount)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
};

export default DatevExportTab;
