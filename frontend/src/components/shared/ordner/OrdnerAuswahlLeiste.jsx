import React, { useEffect, useState } from 'react';
import { Button } from '../../ui/button';

/**
 * Leiste über der Tabelle, sobald Belege angehakt sind (seit 2026-12-02):
 * „N ausgewählt · In Ordner: [Auswahl] [Verschieben] · Aus Ordner nehmen ·
 * Auswahl aufheben". Verschieben und Herausnehmen laufen über
 * `PUT /<pfad>/zuordnung` (`useOrdner.zuordnen`), danach ist die Auswahl leer.
 *
 * `ordner` aus `useOrdner`, `auswahl` aus `useBelegAuswahl`.
 */
export function OrdnerAuswahlLeiste({ ordner, auswahl }) {
  const [ziel, setZiel] = useState('');
  const [laeuft, setLaeuft] = useState(false);

  // Ein inzwischen gelöschter Zielordner ist keine Auswahl mehr.
  useEffect(() => {
    if (ziel && !ordner.ordner.some((o) => o.id === ziel)) setZiel('');
  }, [ordner.ordner, ziel]);

  if (!auswahl.anzahl) return null;

  const ausfuehren = async (folderId) => {
    setLaeuft(true);
    try {
      const ok = await ordner.zuordnen(auswahl.ids, folderId);
      if (ok) { auswahl.leeren(); setZiel(''); }
    } finally {
      setLaeuft(false);
    }
  };

  return (
    <div
      className="flex flex-wrap items-center gap-3 rounded-lg border border-[#86154B]/30 bg-[#86154B]/10 px-4 py-2 text-sm text-gray-800"
      data-testid="ordner-auswahl-leiste"
    >
      <strong data-testid="ordner-auswahl-anzahl">{auswahl.anzahl} ausgewählt</strong>
      <span className="text-gray-400">·</span>
      <label className="flex items-center gap-2">
        <span>In Ordner:</span>
        <select
          className="text-sm border rounded px-2 py-1 bg-white"
          value={ziel}
          onChange={(e) => setZiel(e.target.value)}
          data-testid="ordner-auswahl-ziel"
        >
          <option value="">Ordner wählen …</option>
          {ordner.ordner.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
        </select>
      </label>
      <Button
        type="button"
        size="sm"
        disabled={!ziel || laeuft}
        onClick={() => ausfuehren(ziel)}
        data-testid="ordner-auswahl-verschieben"
      >
        Verschieben
      </Button>
      <span className="text-gray-400">·</span>
      <button
        type="button"
        disabled={laeuft}
        onClick={() => ausfuehren(null)}
        className="text-[#86154B] hover:underline underline-offset-2 disabled:opacity-50"
        data-testid="ordner-auswahl-herausnehmen"
      >
        Aus Ordner nehmen
      </button>
      <span className="text-gray-400">·</span>
      <button
        type="button"
        onClick={auswahl.leeren}
        className="text-gray-600 hover:underline underline-offset-2"
        data-testid="ordner-auswahl-aufheben"
      >
        Auswahl aufheben
      </button>
    </div>
  );
}

export default OrdnerAuswahlLeiste;
