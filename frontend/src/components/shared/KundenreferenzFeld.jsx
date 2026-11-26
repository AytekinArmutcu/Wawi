import React from 'react';
import { Input } from '../ui/input';

/**
 * Kundenreferenz (Bestell- oder Vorgangsnummer des Kunden), seit 2026-11-26.
 * Steht im Angebots-PDF bei „Ihre Anfrage“ (CLAUDE.md §5.13). Eingabe in
 * Verkaufsanfrage, „Neues Angebot“ und auf beiden Detailseiten; der Server
 * kürzt und begrenzt auf 200 Zeichen (`models/sales.kundenreferenz`).
 */
export const KUNDENREFERENZ_MAX = 200;

export default function KundenreferenzFeld({ value, onChange, testId, disabled = false }) {
  return (
    <div>
      <label className="form-label">Kundenreferenz</label>
      <Input className="form-input w-full" value={value || ''} maxLength={KUNDENREFERENZ_MAX}
        onChange={(e) => onChange(e.target.value)} disabled={disabled}
        placeholder="z. B. Bestellnummer des Kunden" data-testid={testId} />
      <p className="text-xs text-gray-500 mt-1">Erscheint im Angebot bei „Ihre Anfrage“</p>
    </div>
  );
}
