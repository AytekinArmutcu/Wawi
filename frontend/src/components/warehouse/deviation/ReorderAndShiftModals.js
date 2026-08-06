import React, { useState } from 'react';
import { Plus, ArrowRightLeft } from 'lucide-react';
import { Input } from '../../ui/input';
import { Button } from '../../ui/button';
import { useToast } from '../../../hooks/use-toast';

const getISOWeek = (d) => {
  const date = new Date(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()));
  const day = date.getUTCDay() || 7;
  date.setUTCDate(date.getUTCDate() + 4 - day);
  const yearStart = new Date(Date.UTC(date.getUTCFullYear(), 0, 1));
  return Math.ceil((((date - yearStart) / 86400000) + 1) / 7);
};

export const ReorderModal = ({ item, apiClient, onClose, onSuccess }) => {
  const { toast } = useToast();
  const missing = Math.max((item.expected_quantity || 0) - (item.delivered_quantity || 0), 0);
  const now = new Date();
  const [qty, setQty] = useState(String(missing || ''));
  const [week, setWeek] = useState(String(getISOWeek(now) + 2));
  const [year, setYear] = useState(String(now.getFullYear()));
  const [busy, setBusy] = useState(false);

  const submit = async () => {
    setBusy(true);
    try {
      await apiClient.post('/warehouse/incoming/reorder', {
        order_id: item.order_id,
        item_index: item.item_index,
        reorder_quantity: parseInt(qty, 10),
        target_week: parseInt(week, 10),
        target_year: parseInt(year, 10),
      });
      toast({ title: 'Nachproduktion erstellt', description: `${qty} Stk für KW ${week}/${year}` });
      onSuccess?.(item);
      onClose();
    } catch (err) {
      toast({ title: 'Fehler', description: err?.response?.data?.detail || 'Konnte nicht erstellt werden', variant: 'destructive' });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-black/40 z-50 flex items-center justify-center p-4">
      <div className="bg-white rounded-lg shadow-xl max-w-sm w-full" data-testid="reorder-modal">
        <div className="px-5 py-4 border-b">
          <h3 className="font-semibold">Nachproduktion anlegen</h3>
          <p className="text-xs text-gray-500 mt-1">{item.order_number} – {item.article_name}</p>
        </div>
        <div className="px-5 py-4 space-y-3">
          <div>
            <label className="text-xs font-medium text-gray-500 block mb-1">Nachproduktionsmenge (Stk)</label>
            <Input type="number" value={qty} onChange={(e) => setQty(e.target.value)} data-testid="reorder-qty-input" />
          </div>
          <div className="flex gap-3">
            <div className="flex-1">
              <label className="text-xs font-medium text-gray-500 block mb-1">Ziel-KW</label>
              <Input type="number" value={week} onChange={(e) => setWeek(e.target.value)} data-testid="reorder-week-input" />
            </div>
            <div className="flex-1">
              <label className="text-xs font-medium text-gray-500 block mb-1">Jahr</label>
              <Input type="number" value={year} onChange={(e) => setYear(e.target.value)} />
            </div>
          </div>
        </div>
        <div className="px-5 py-3 border-t flex justify-end gap-2">
          <Button variant="ghost" onClick={onClose}>Abbrechen</Button>
          <Button onClick={submit} disabled={!qty || !week || !year || busy} data-testid="reorder-confirm-btn">
            <Plus className="h-4 w-4 mr-1.5" />Nachproduktion anlegen
          </Button>
        </div>
      </div>
    </div>
  );
};

export const ShiftWeekModal = ({ item, apiClient, onClose, onSuccess }) => {
  const { toast } = useToast();
  const [week, setWeek] = useState('');
  const [year, setYear] = useState(String(new Date().getFullYear()));
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);

  const submit = async () => {
    setBusy(true);
    try {
      await apiClient.put('/warehouse/incoming/shift-item', {
        order_id: item.order_id,
        new_week: parseInt(week, 10),
        new_year: parseInt(year, 10),
        reason,
      });
      toast({ title: 'Verschoben', description: `Nach KW ${week}/${year}` });
      onSuccess?.(item);
      onClose();
    } catch (err) {
      toast({ title: 'Fehler', description: err?.response?.data?.detail || 'Konnte nicht verschoben werden', variant: 'destructive' });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-black/40 z-50 flex items-center justify-center p-4">
      <div className="bg-white rounded-lg shadow-xl max-w-sm w-full" data-testid="shift-modal">
        <div className="px-5 py-4 border-b">
          <h3 className="font-semibold">KW verschieben</h3>
          <p className="text-xs text-gray-500 mt-1">{item.order_number} – {item.article_name}</p>
        </div>
        <div className="px-5 py-4 space-y-3">
          <div className="flex gap-3">
            <div className="flex-1">
              <label className="text-xs font-medium text-gray-500 block mb-1">Neue KW</label>
              <Input type="number" value={week} onChange={(e) => setWeek(e.target.value)} placeholder="z. B. 15" data-testid="shift-week-input" />
            </div>
            <div className="flex-1">
              <label className="text-xs font-medium text-gray-500 block mb-1">Jahr</label>
              <Input type="number" value={year} onChange={(e) => setYear(e.target.value)} placeholder="2026" data-testid="shift-year-input" />
            </div>
          </div>
          <div>
            <label className="text-xs font-medium text-gray-500 block mb-1">Grund (optional)</label>
            <Input value={reason} onChange={(e) => setReason(e.target.value)} placeholder="z. B. Lieferung verzögert" />
          </div>
        </div>
        <div className="px-5 py-3 border-t flex justify-end gap-2">
          <Button variant="ghost" onClick={onClose}>Abbrechen</Button>
          <Button onClick={submit} disabled={!week || !year || busy} data-testid="shift-confirm-btn">
            <ArrowRightLeft className="h-4 w-4 mr-1.5" />Verschieben
          </Button>
        </div>
      </div>
    </div>
  );
};
