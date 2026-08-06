import React, { useState } from 'react';
import { Mail, MailCheck, Plus, ArrowRightLeft, AlertTriangle, Check } from 'lucide-react';
import { Button } from '../../ui/button';
import DeviationEmailModal from './DeviationEmailModal';
import { ReorderModal, ShiftWeekModal } from './ReorderAndShiftModals';

/**
 * Berechnet Toleranz-Status vergleichbar zum Backend `check_tolerance`.
 * Rückgabe: null | {status: 'ok'|'under'|'over', deviation_pct: number}
 */
export const computeTolerance = (expected, delivered, toleranceThreshold = 5) => {
  if (!delivered || delivered <= 0) return null;
  if (!expected || expected <= 0) return null;
  const diff = delivered - expected;
  const pct = Math.round((diff / expected) * 1000) / 10;
  if (Math.abs(pct) <= toleranceThreshold) return { status: 'ok', deviation_pct: pct };
  return { status: diff < 0 ? 'under' : 'over', deviation_pct: pct };
};

const TOL_COLORS = {
  ok: 'bg-green-50 border-green-200 text-green-700',
  under: 'bg-red-50 border-red-200 text-red-700',
  over: 'bg-amber-50 border-amber-200 text-amber-700',
};

/**
 * Wiederverwendbare Aktions-Leiste für Positionen mit möglicher Mengen-Abweichung.
 * Zeigt Ist-Menge + Toleranz-Badge + drei Aktions-Buttons (Mail, Nachproduktion, KW verschieben).
 *
 * Props:
 *   item: normalized item {order_id, item_index, order_number, article_name, article_id,
 *          dimensions, expected_quantity, delivered_quantity, customer_email, customer_name,
 *          tolerance?, deviation_email_sent?}
 *   apiClient
 *   onSuccess?()  – wird nach erfolgreichem Modal-Submit aufgerufen
 *   showKwShift?: boolean (default true)
 */
const DeviationActionsBar = ({ item, apiClient, onSuccess, showKwShift = false }) => {
  const [emailOpen, setEmailOpen] = useState(false);
  const [reorderOpen, setReorderOpen] = useState(false);
  const [shiftOpen, setShiftOpen] = useState(false);
  const [emailSent, setEmailSent] = useState(!!item.deviation_email_sent);

  const tol = item.tolerance || computeTolerance(item.expected_quantity, item.delivered_quantity);
  const isDeviation = tol && tol.status !== 'ok';
  const canReorder = tol?.status === 'under';
  const hasIst = (item.delivered_quantity || 0) > 0;

  return (
    <>
      <div className="mt-2 p-3 bg-white border rounded-md flex items-center flex-wrap gap-3" data-testid={`deviation-actions-${item.order_id}-${item.item_index}`}>
        {tol && (
          <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium border ${TOL_COLORS[tol.status]}`} data-testid="deviation-tolerance-badge">
            {tol.status === 'ok' ? <Check className="h-3 w-3" /> : <AlertTriangle className="h-3 w-3" />}
            {tol.deviation_pct > 0 ? '+' : ''}{tol.deviation_pct}%
          </span>
        )}
        {!tol && (
          <span className="text-xs text-gray-400">Keine Lieferungen erfasst – Toleranz noch nicht berechenbar</span>
        )}
        <div className="ml-auto flex items-center gap-1">
          {emailSent && (
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-green-50 border border-green-200 text-green-700" title="Abweichungs-Mail gesendet" data-testid="deviation-email-sent-badge">
              <MailCheck className="h-3 w-3" /> Mail versendet
            </span>
          )}
          {isDeviation && (
            <Button size="sm" variant="outline" className="h-7 text-xs px-2" onClick={() => setEmailOpen(true)} data-testid="deviation-email-btn">
              <Mail className="h-3 w-3 mr-1" />
              E-Mail an Kunde
            </Button>
          )}
          {canReorder && (
            <Button size="sm" variant="outline" className="h-7 text-xs px-2 border-red-300 text-red-700 hover:bg-red-50" onClick={() => setReorderOpen(true)} data-testid="deviation-reorder-btn">
              <Plus className="h-3 w-3 mr-1" />
              Nachproduktion
            </Button>
          )}
          {showKwShift && (
            <Button size="sm" variant="outline" className="h-7 text-xs px-2" onClick={() => setShiftOpen(true)} data-testid="deviation-shift-btn">
              <ArrowRightLeft className="h-3 w-3 mr-1" />
              KW verschieben
            </Button>
          )}
        </div>
      </div>

      {emailOpen && (
        <DeviationEmailModal
          item={{ ...item, tolerance: tol }}
          apiClient={apiClient}
          onClose={() => setEmailOpen(false)}
          onSuccess={() => { setEmailSent(true); onSuccess?.(); }}
        />
      )}
      {reorderOpen && (
        <ReorderModal
          item={item}
          apiClient={apiClient}
          onClose={() => setReorderOpen(false)}
          onSuccess={() => onSuccess?.()}
        />
      )}
      {shiftOpen && (
        <ShiftWeekModal
          item={item}
          apiClient={apiClient}
          onClose={() => setShiftOpen(false)}
          onSuccess={() => onSuccess?.()}
        />
      )}
    </>
  );
};

export default DeviationActionsBar;
