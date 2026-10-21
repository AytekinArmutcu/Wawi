import React, { useState } from 'react';
import { Plus, Trash2, Check, X, Pencil, PackageCheck, CalendarDays, Hourglass, Mail, MailCheck, AlertTriangle } from 'lucide-react';
import { Input } from '../../ui/input';
import { Button } from '../../ui/button';
import { useToast } from '../../../hooks/use-toast';
import { useConfirm } from '../../../hooks/useConfirm';
import DeviationEmailModal from '../../warehouse/deviation/DeviationEmailModal';
import { ReorderModal } from '../../warehouse/deviation/ReorderAndShiftModals';
import { computeTolerance } from '../../warehouse/deviation/DeviationActionsBar';
import {
  MAX_BOX_ZEILEN, boxZeileGueltig, boxenNutzlast, boxenRechnung, boxenSumme, boxenText,
} from '../../../utils/boxen';

const fmt = (n) => new Intl.NumberFormat('de-DE').format(n || 0);

// Eine Box-Zeile im Formular: Anzahl × Stück je Box, als Text aus den
// Eingabefeldern. `_uid` ist nur der React-Key (keine Index-Keys, §7).
const neueBoxZeile = (zeile = {}) => ({
  _uid: crypto.randomUUID(),
  count: zeile.count != null ? String(zeile.count) : '',
  per_box: zeile.per_box != null ? String(zeile.per_box) : '',
});

// ISO week (Mo-Basis) aus Datum
const isoWeek = (isoDate) => {
  if (!isoDate) return null;
  const d = new Date(isoDate);
  if (Number.isNaN(d.getTime())) return null;
  const target = new Date(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()));
  const dayNum = target.getUTCDay() || 7;
  target.setUTCDate(target.getUTCDate() + 4 - dayNum);
  const yearStart = new Date(Date.UTC(target.getUTCFullYear(), 0, 1));
  const week = Math.ceil((((target - yearStart) / 86400000) + 1) / 7);
  return { week, year: target.getUTCFullYear() };
};

// Rückwärts: Montag der KW/Jahr als ISO-Datum
const mondayOfIsoWeek = (week, year) => {
  const jan4 = new Date(Date.UTC(year, 0, 4));
  const jan4Day = jan4.getUTCDay() || 7;
  const iso1 = new Date(jan4);
  iso1.setUTCDate(jan4.getUTCDate() - jan4Day + 1);
  const monday = new Date(iso1);
  monday.setUTCDate(iso1.getUTCDate() + (week - 1) * 7);
  return monday.toISOString().slice(0, 10);
};

const todayIsoWeek = () => {
  const t = new Date();
  return isoWeek(t.toISOString().slice(0, 10)) || { week: 1, year: t.getFullYear() };
};

const DeliveriesSection = ({ entryId, itemIndex, initialDeliveries, targetQuantity, apiClient, onChange, defaultWeek, defaultYear, deviationContext }) => {
  const { toast } = useToast();
  const confirm = useConfirm();
  const [deliveries, setDeliveries] = useState(initialDeliveries || []);
  const [adding, setAdding] = useState(false);
  const [editingId, setEditingId] = useState(null);
  const [showRestModal, setShowRestModal] = useState(false);
  const [showEmailModal, setShowEmailModal] = useState(false);
  const [showReorderModal, setShowReorderModal] = useState(false);
  const [emailSent, setEmailSent] = useState(!!deviationContext?.deviation_email_sent);
  // KW/Jahr: bevorzugt von der aktiven KW-Zeile (Kontext); Fallback = heutige KW
  const contextKw = () => {
    if (defaultWeek && defaultYear) return { week: Number(defaultWeek), year: Number(defaultYear) };
    return todayIsoWeek();
  };
  const [draft, setDraft] = useState({ quantity: '', notes: '', boxes: [] });
  const [busy, setBusy] = useState(false);

  const total = deliveries.reduce((sum, d) => sum + (Number(d.quantity) || 0), 0);
  const remaining = (targetQuantity || 0) - total;

  const beginAdd = () => {
    setEditingId(null);
    setDraft({ quantity: '', notes: '', boxes: [] });
    setAdding(true);
  };
  const beginEdit = (d) => {
    setAdding(false);
    setEditingId(d.id);
    setDraft({
      quantity: String(d.quantity ?? ''),
      notes: d.notes || '',
      boxes: (d.boxes || []).map(neueBoxZeile),
    });
  };
  const cancel = () => { setAdding(false); setEditingId(null); };

  const submitDraft = async () => {
    // Mit Box-Zeilen ist die Menge ihre Summe (CLAUDE.md §5.5) – das
    // Mengenfeld ist dann schreibgeschützt; der Server rechnet dieselbe Summe.
    const mitBoxen = draft.boxes.length > 0;
    if (mitBoxen && !draft.boxes.every(boxZeileGueltig)) {
      toast({
        title: 'Ungültige Box-Zeile',
        description: 'Anzahl und Stück je Box müssen ganze Zahlen ab 1 sein – oder die Zeile entfernen.',
        variant: 'destructive',
      });
      return false;
    }
    const qty = mitBoxen ? boxenSumme(draft.boxes) : parseInt(draft.quantity, 10);
    if (!qty || qty <= 0) {
      toast({ title: 'Ungültige Menge', description: 'Bitte eine Menge > 0 eingeben.', variant: 'destructive' });
      return false;
    }
    // Immer mitgeschickt: beim Bearbeiten ersetzt die Liste die bisherigen
    // Box-Zeilen, `[]` löscht sie.
    const boxes = boxenNutzlast(draft.boxes);
    setBusy(true);
    try {
      let res;
      if (editingId) {
        // Bei Edit: Datum der Lieferung unverändert lassen (Body ohne delivered_date)
        res = await apiClient.put(
          `/production-plan/${entryId}/items/${itemIndex}/deliveries/${editingId}`,
          { quantity: qty, notes: draft.notes || null, boxes },
        );
      } else {
        // Bei Add: automatisch das Datum der aktuellen KW-Zeile verwenden
        const { week, year } = contextKw();
        const delivered_date = mondayOfIsoWeek(week, year);
        res = await apiClient.post(
          `/production-plan/${entryId}/items/${itemIndex}/deliveries`,
          { quantity: qty, delivered_date, notes: draft.notes || null, boxes },
        );
      }
      const newList = res.data?.deliveries || [];
      setDeliveries(newList);
      onChange?.(newList);
      cancel();
      toast({ title: editingId ? 'Lieferung aktualisiert' : 'Lieferung hinzugefügt' });
      return true;
    } catch (err) {
      toast({ title: 'Fehler', description: err?.response?.data?.detail || 'Konnte nicht speichern', variant: 'destructive' });
      return false;
    } finally {
      setBusy(false);
    }
  };

  const remove = async (deliveryId) => {
    const ok = await confirm({
      title: 'Lieferung löschen?',
      description: 'Dieser Eintrag wird endgültig entfernt. Die Gesamt-Liefermenge wird automatisch neu berechnet.',
      confirmText: 'Löschen',
      variant: 'destructive',
    });
    if (!ok) return;
    setBusy(true);
    try {
      const res = await apiClient.delete(`/production-plan/${entryId}/items/${itemIndex}/deliveries/${deliveryId}`);
      const newList = res.data?.deliveries || [];
      setDeliveries(newList);
      onChange?.(newList);
      toast({ title: 'Lieferung gelöscht' });
    } catch (err) {
      toast({ title: 'Fehler', description: err?.response?.data?.detail || 'Konnte nicht löschen', variant: 'destructive' });
    } finally {
      setBusy(false);
    }
  };

  // Rest-in-KW-Modal: schnelles Anlegen einer Lieferung mit der offenen Rest-Menge
  const [restKw, setRestKw] = useState(todayIsoWeek());
  const openRestModal = () => {
    const k = todayIsoWeek();
    setRestKw({ week: k.week, year: k.year });
    setShowRestModal(true);
  };
  const submitRest = async () => {
    if (remaining <= 0) return;
    const wk = parseInt(restKw.week, 10);
    const yr = parseInt(restKw.year, 10);
    if (!wk || !yr) {
      toast({ title: 'KW ungültig', variant: 'destructive' });
      return;
    }
    setBusy(true);
    try {
      const res = await apiClient.post(
        `/production-plan/${entryId}/items/${itemIndex}/deliveries`,
        { quantity: remaining, delivered_date: mondayOfIsoWeek(wk, yr), notes: 'Rest in KW eintragen' },
      );
      const newList = res.data?.deliveries || [];
      setDeliveries(newList);
      onChange?.(newList);
      setShowRestModal(false);
      toast({ title: 'Rest eingeplant', description: `${fmt(remaining)} Stk in KW ${wk}/${yr}` });
    } catch (err) {
      toast({ title: 'Fehler', description: err?.response?.data?.detail || 'Konnte nicht anlegen', variant: 'destructive' });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mb-3 p-3 bg-white border rounded-md" data-testid={`deliveries-section-${itemIndex}`}>
      <div className="flex items-center justify-between mb-2 flex-wrap gap-2">
        <div className="flex items-center gap-2">
          <PackageCheck className="h-4 w-4 text-[#86154B]" />
          <h5 className="font-semibold text-gray-800 text-sm">Lieferungen</h5>
          <span className="text-xs text-gray-500">
            {deliveries.length > 0
              ? `${deliveries.length} Lieferung${deliveries.length > 1 ? 'en' : ''} · Summe ${fmt(total)} / ${fmt(targetQuantity)} Stk`
              : 'Noch keine Lieferungen erfasst'}
          </span>
        </div>
        <div className="flex items-center gap-2">
          {!adding && !editingId && remaining > 0 && (
            <Button size="sm" variant="outline" className="h-7 px-2 text-xs border-amber-300 text-amber-700 hover:bg-amber-50" onClick={openRestModal} data-testid={`add-rest-btn-${itemIndex}`}>
              <Hourglass className="h-3 w-3 mr-1" />
              Rest in KW eintragen ({fmt(remaining)})
            </Button>
          )}
          {!adding && !editingId && (
            <Button size="sm" variant="outline" className="h-7 px-2 text-xs" onClick={beginAdd} data-testid={`add-delivery-btn-${itemIndex}`}>
              <Plus className="h-3 w-3 mr-1" />
              Lieferung hinzufügen
            </Button>
          )}
        </div>
      </div>

      {deliveries.length > 0 && (
        <ul className="divide-y divide-gray-100 border border-gray-200 rounded-md mb-2">
          {deliveries.map((d, i) => {
            const wk = isoWeek(d.delivered_date);
            const isEditingThis = editingId === d.id;
            return (
              <li key={d.id} className="px-2 py-1.5 text-sm" data-testid={`delivery-row-${itemIndex}-${i}`}>
                {isEditingThis ? (
                  <DeliveryForm draft={draft} setDraft={setDraft} onSave={() => submitDraft()} onCancel={cancel} busy={busy} itemIndex={itemIndex} testPrefix="delivery-edit" />
                ) : (
                  <div className="flex items-center gap-3 flex-wrap">
                    <span className="font-medium text-gray-700 min-w-[90px]">Lieferung {i + 1}</span>
                    <span className="font-mono font-semibold text-[#86154B]">{fmt(d.quantity)} Stk</span>
                    <span className="text-gray-500 flex items-center gap-1">
                      <CalendarDays className="h-3 w-3" />
                      {wk ? `KW ${wk.week}/${wk.year}` : '–'}
                    </span>
                    {d.boxes?.length > 0 && (
                      <span className="text-gray-600 font-mono text-xs" data-testid={`delivery-boxes-${itemIndex}-${i}`}>
                        {boxenText(d.boxes)}
                      </span>
                    )}
                    {d.notes && <span className="text-gray-500 italic truncate max-w-[240px]">&bdquo;{d.notes}&ldquo;</span>}
                    <div className="ml-auto flex gap-1">
                      <Button size="sm" variant="ghost" className="h-6 w-6 p-0" onClick={() => beginEdit(d)} data-testid={`edit-delivery-${itemIndex}-${i}`}>
                        <Pencil className="h-3 w-3" />
                      </Button>
                      <Button size="sm" variant="ghost" className="h-6 w-6 p-0 text-red-600 hover:bg-red-50" onClick={() => remove(d.id)} disabled={busy} data-testid={`delete-delivery-${itemIndex}-${i}`}>
                        <Trash2 className="h-3 w-3" />
                      </Button>
                    </div>
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      )}

      {adding && (
        <div className="mt-2 border border-dashed border-gray-300 rounded-md p-2 bg-gray-50">
          <DeliveryForm draft={draft} setDraft={setDraft} onSave={() => submitDraft()} onCancel={cancel} busy={busy} itemIndex={itemIndex} testPrefix="delivery-new" />
        </div>
      )}

      {/* Info-Zeile: Rest · % erreicht · Toleranz · [Aktions-Buttons rechts] */}
      {(deliveries.length > 0 || !!deviationContext) && (() => {
        const tol = computeTolerance(targetQuantity, total);
        const isDeviation = tol && tol.status !== 'ok';
        const canReorder = tol?.status === 'under';
        const TOL_COLORS = {
          ok: 'bg-green-50 border-green-200 text-green-700',
          under: 'bg-red-50 border-red-200 text-red-700',
          over: 'bg-amber-50 border-amber-200 text-amber-700',
        };
        return (
          <div className="mt-1 flex items-center flex-wrap gap-3 text-xs">
            {deliveries.length > 0 && (
              <>
                <span className={remaining === 0 ? 'text-emerald-700' : remaining < 0 ? 'text-amber-700' : 'text-gray-500'}>
                  {remaining > 0 && `Rest: ${fmt(remaining)} Stk offen`}
                  {remaining === 0 && '✓ Vollständig geliefert'}
                  {remaining < 0 && `⚠ Übermenge: ${fmt(Math.abs(remaining))} Stk`}
                </span>
                <span className="text-gray-400">·</span>
                <span className="text-gray-500">{Math.round((total / (targetQuantity || 1)) * 100)}% erreicht</span>
              </>
            )}
            {tol && (
              <>
                {deliveries.length > 0 && <span className="text-gray-400">·</span>}
                <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium border ${TOL_COLORS[tol.status]}`} data-testid={`deviation-tolerance-badge-${itemIndex}`}>
                  {tol.status === 'ok' ? <Check className="h-3 w-3" /> : <AlertTriangle className="h-3 w-3" />}
                  {tol.deviation_pct > 0 ? '+' : ''}{tol.deviation_pct}%
                </span>
              </>
            )}
            {/* Aktions-Buttons ganz rechts */}
            <div className="ml-auto flex items-center gap-1">
              {emailSent && (
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-green-50 border border-green-200 text-green-700" title="Abweichungs-Mail gesendet" data-testid={`deviation-email-sent-${itemIndex}`}>
                  <MailCheck className="h-3 w-3" /> Mail versendet
                </span>
              )}
              {isDeviation && deviationContext && (
                <Button size="sm" variant="outline" className="h-7 text-xs px-2" onClick={() => setShowEmailModal(true)} data-testid={`deviation-email-btn-${itemIndex}`}>
                  <Mail className="h-3 w-3 mr-1" />
                  E-Mail an Kunde
                </Button>
              )}
              {canReorder && deviationContext && (
                <Button size="sm" variant="outline" className="h-7 text-xs px-2 border-red-300 text-red-700 hover:bg-red-50" onClick={() => setShowReorderModal(true)} data-testid={`deviation-reorder-btn-${itemIndex}`}>
                  <Plus className="h-3 w-3 mr-1" />
                  Nachproduktion
                </Button>
              )}
            </div>
          </div>
        );
      })()}

      {/* Mini-Modal: Rest in KW eintragen */}
      {showRestModal && (
        <div className="fixed inset-0 bg-black/40 z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-lg shadow-xl max-w-sm w-full" data-testid={`rest-modal-${itemIndex}`}>
            <div className="px-5 py-4 border-b">
              <h3 className="font-semibold">Rest in KW eintragen</h3>
              <p className="text-xs text-gray-500 mt-1">Es wird eine Lieferung mit {fmt(remaining)} Stk angelegt.</p>
            </div>
            <div className="px-5 py-4 space-y-3">
              <div className="flex gap-3">
                <div className="flex-1">
                  <label className="text-xs font-medium text-gray-500 block mb-1">KW</label>
                  <Input type="number" min="1" max="53" value={restKw.week} onChange={(e) => setRestKw({ ...restKw, week: e.target.value })} data-testid={`rest-modal-week-${itemIndex}`} />
                </div>
                <div className="flex-1">
                  <label className="text-xs font-medium text-gray-500 block mb-1">Jahr</label>
                  <Input type="number" value={restKw.year} onChange={(e) => setRestKw({ ...restKw, year: e.target.value })} data-testid={`rest-modal-year-${itemIndex}`} />
                </div>
              </div>
            </div>
            <div className="px-5 py-3 border-t flex justify-end gap-2">
              <Button variant="ghost" onClick={() => setShowRestModal(false)} disabled={busy}>Abbrechen</Button>
              <Button onClick={submitRest} disabled={busy || !restKw.week || !restKw.year} data-testid={`rest-modal-confirm-${itemIndex}`}>
                <Hourglass className="h-4 w-4 mr-1.5" />Rest einplanen
              </Button>
            </div>
          </div>
        </div>
      )}

      {/* Deviation-Modals (Mail + Nachproduktion) */}
      {showEmailModal && deviationContext && (
        <DeviationEmailModal
          item={{
            ...deviationContext,
            expected_quantity: targetQuantity || 0,
            delivered_quantity: total,
            tolerance: computeTolerance(targetQuantity, total),
          }}
          apiClient={apiClient}
          onClose={() => setShowEmailModal(false)}
          onSuccess={() => setEmailSent(true)}
        />
      )}
      {showReorderModal && deviationContext && (
        <ReorderModal
          item={{
            ...deviationContext,
            expected_quantity: targetQuantity || 0,
            delivered_quantity: total,
          }}
          apiClient={apiClient}
          onClose={() => setShowReorderModal(false)}
        />
      )}
    </div>
  );
};

/**
 * Box-Zeilen einer Lieferung: je Zeile „Anzahl × Stück je Box“, entfernbar,
 * darunter die Rechnung („10 × 1.000 + 1 × 300 = 10.300“).
 */
const BoxenBlock = ({ draft, setDraft, busy, itemIndex, testPrefix }) => {
  const zeilen = draft.boxes || [];
  const setZeilen = (neu) => setDraft({ ...draft, boxes: neu });
  const aendern = (uid, feld, wert) =>
    setZeilen(zeilen.map((z) => (z._uid === uid ? { ...z, [feld]: wert } : z)));
  return (
    <div data-testid={`${testPrefix}-boxes-${itemIndex}`}>
      <div className="flex items-center gap-2">
        <span className="text-xs text-gray-500">Boxen</span>
        <Button
          size="sm"
          variant="outline"
          className="h-6 px-2 text-xs"
          onClick={() => setZeilen([...zeilen, neueBoxZeile()])}
          disabled={busy || zeilen.length >= MAX_BOX_ZEILEN}
          data-testid={`${testPrefix}-add-box-${itemIndex}`}
        >
          <Plus className="h-3 w-3 mr-1" />
          Box-Zeile
        </Button>
      </div>
      {zeilen.map((z, r) => (
        <div key={z._uid} className="flex items-center gap-1 mt-1" data-testid={`${testPrefix}-box-row-${itemIndex}-${r}`}>
          <Input
            type="number"
            min="1"
            className="w-20 h-7 text-right text-sm font-mono"
            placeholder="Anzahl"
            aria-label="Anzahl Boxen"
            value={z.count}
            onChange={(e) => aendern(z._uid, 'count', e.target.value)}
            data-testid={`${testPrefix}-box-count-${itemIndex}-${r}`}
          />
          <span className="text-gray-500 text-sm">×</span>
          <Input
            type="number"
            min="1"
            className="w-24 h-7 text-right text-sm font-mono"
            placeholder="Stück"
            aria-label="Stück je Box"
            value={z.per_box}
            onChange={(e) => aendern(z._uid, 'per_box', e.target.value)}
            data-testid={`${testPrefix}-box-per-${itemIndex}-${r}`}
          />
          <span className="text-xs text-gray-500">Stk je Box</span>
          <Button
            size="sm"
            variant="ghost"
            className="h-6 w-6 p-0 text-red-600 hover:bg-red-50"
            onClick={() => setZeilen(zeilen.filter((x) => x._uid !== z._uid))}
            disabled={busy}
            title="Box-Zeile entfernen"
            data-testid={`${testPrefix}-box-remove-${itemIndex}-${r}`}
          >
            <X className="h-3 w-3" />
          </Button>
        </div>
      ))}
      {zeilen.length > 0 && (
        <div className="text-xs text-gray-600 mt-1 font-mono" data-testid={`${testPrefix}-box-sum-${itemIndex}`}>
          {boxenRechnung(zeilen) || 'Anzahl und Stück je Box eintragen'}
        </div>
      )}
    </div>
  );
};

const DeliveryForm = ({ draft, setDraft, onSave, onCancel, busy, itemIndex, testPrefix }) => {
  // Sind Box-Zeilen da, ist die Menge ihre Summe und nicht von Hand änderbar.
  const mitBoxen = (draft.boxes || []).length > 0;
  return (
    <div className="space-y-2">
      <div className="flex items-end gap-2 flex-wrap">
        <div>
          <label className="text-xs text-gray-500 block mb-0.5">Menge (Stk)</label>
          <Input
            type="number"
            min="1"
            className={`w-28 text-right h-8 text-sm font-mono ${mitBoxen ? 'bg-gray-100' : ''}`}
            value={mitBoxen ? String(boxenSumme(draft.boxes) || '') : draft.quantity}
            readOnly={mitBoxen}
            title={mitBoxen ? 'Summe der Box-Zeilen' : undefined}
            onChange={(e) => { if (!mitBoxen) setDraft({ ...draft, quantity: e.target.value }); }}
            data-testid={`${testPrefix}-qty-${itemIndex}`}
          />
        </div>
        <div className="flex-1 min-w-[200px]">
          <label className="text-xs text-gray-500 block mb-0.5">Notiz (optional)</label>
          <Input
            type="text"
            className="h-8 text-sm"
            value={draft.notes}
            onChange={(e) => setDraft({ ...draft, notes: e.target.value })}
            placeholder="z. B. Container B, Reststückzahl folgt ..."
            data-testid={`${testPrefix}-notes-${itemIndex}`}
          />
        </div>
        <Button size="sm" onClick={onSave} disabled={busy} data-testid={`${testPrefix}-save-${itemIndex}`}>
          <Check className="h-3 w-3 mr-1" />
          {busy ? '...' : 'Speichern'}
        </Button>
        <Button size="sm" variant="outline" onClick={onCancel} disabled={busy} data-testid={`${testPrefix}-cancel-${itemIndex}`}>
          <X className="h-3 w-3 mr-1" />
          Abbrechen
        </Button>
      </div>
      <BoxenBlock draft={draft} setDraft={setDraft} busy={busy} itemIndex={itemIndex} testPrefix={testPrefix} />
    </div>
  );
};

export default DeliveriesSection;
