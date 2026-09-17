import React, { useCallback, useEffect, useState } from 'react';
import { ChevronDown, ChevronUp, ClipboardList, Tag } from 'lucide-react';

/**
 * Der Laufzettel des Angebots, auf einem Folgebeleg (CLAUDE.md §5.13).
 *
 * Was beim Angebot mit dem Kunden vereinbart wurde, braucht man später wieder:
 * beim Bestellen, beim Bestätigen, beim Abrechnen. Bisher stand es nur auf der
 * Angebotsseite. Die Karte holt es **live** vom Beleg — nichts wird kopiert,
 * also gibt es auch nichts, was veralten könnte.
 *
 * **Nur lesen.** Je Angebot gibt es genau einen Laufzettel; ihn von vier Seiten
 * aus bearbeiten zu können lädt zu Konflikten ein. Bearbeitet wird er dort, wo
 * er entsteht — auf dem Angebot.
 *
 * Kein PDF-Knopf: der Laufzettel-Druck hängt an `sales`, und wer nur Einkauf
 * oder Buchhaltung darf, bekäme dort ein 403 (CLAUDE.md §5.8).
 *
 * Props:
 *  - apiClient: axios-Instanz
 *  - pfad:      Basispfad des Belegs, z. B. '/purchase-orders'
 *  - id:        Beleg-ID
 */

const Feld = ({ label, value }) => (
  <div className="flex text-xs">
    <span className="w-32 shrink-0 text-gray-500">{label}:</span>
    <span className="text-gray-900">{value || '—'}</span>
  </div>
);

const LaufzettelKarte = ({ apiClient, pfad, id }) => {
  const [offen, setOffen] = useState(false);
  const [sheet, setSheet] = useState(null);
  const [geladen, setGeladen] = useState(false);

  const laden = useCallback(async () => {
    if (!apiClient || !pfad || !id) return;
    try {
      const res = await apiClient.get(`${pfad}/${id}/running-sheet`);
      setSheet(res.data || null);
    } catch {
      // Ein fehlender Laufzettel darf die Detailseite nicht aufhalten; wer das
      // Modul nicht sehen darf, bekommt hier ein 403 und schlicht keine Karte.
      setSheet(null);
    } finally {
      setGeladen(true);
    }
  }, [apiClient, pfad, id]);

  useEffect(() => { laden(); }, [laden]);

  // Ohne Laufzettel keine Karte — ein leerer Kasten auf jeder Detailseite wäre
  // nur Rauschen. Dass es ihn (noch) nicht gibt, ist kein Fehler.
  if (!geladen || !sheet) return null;

  return (
    <div className="bg-white border border-gray-200 rounded-lg" data-testid="laufzettel-karte">
      <button
        type="button"
        onClick={() => setOffen((x) => !x)}
        className="w-full px-4 py-3 flex items-center justify-between hover:bg-gray-50 rounded-t-lg"
        data-testid="laufzettel-karte-toggle"
      >
        <div className="flex items-center gap-2">
          <ClipboardList className="h-4 w-4 text-gray-500" />
          <span className="font-semibold text-sm">Laufzettel</span>
          {sheet.quote_number && (
            <span className="text-xs text-gray-400">{sheet.quote_number}</span>
          )}
          {/* Das Kennzeichen steht auch zugeklappt da: es ist der Grund,
              warum die Karte hier überhaupt hängt. */}
          {sheet.neutral_labels && (
            <span className="flex items-center gap-1 text-xs px-1.5 py-0.5 rounded bg-amber-100 text-amber-800">
              <Tag className="h-3 w-3" />
              neutrale Etiketten
            </span>
          )}
        </div>
        {offen ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
      </button>
      {offen && (
        <div className="border-t px-4 py-3 grid grid-cols-1 md:grid-cols-2 gap-x-8 gap-y-1.5">
          <Feld label="Kunde" value={sheet.customer_name} />
          <Feld label="Kundenreferenz" value={sheet.customer_reference} />
          <Feld label="Ansprechpartner" value={sheet.contact_person} />
          <Feld label="Druckfreigabe" value={sheet.print_approval} />
          <Feld label="Lieferadresse" value={sheet.delivery_address} />
          <Feld label="Land" value={sheet.delivery_country} />
          <Feld label="Etiketten" value={sheet.neutral_labels ? 'neutral' : null} />
          <Feld label="Sonstiges" value={sheet.labels} />
          <Feld label="Versand" value={sheet.shipping_conditions} />
          <Feld label="Lieferbedingungen" value={sheet.delivery_terms} />
          <Feld label="Anlieferzeiten" value={sheet.delivery_time} />
          <Feld label="KW-Wunsch" value={sheet.calendar_week_request} />
          <Feld label="Zahlungsziel" value={sheet.payment_terms} />
          <Feld
            label="Max. Palettenhöhe"
            value={sheet.max_pallet_height ? `${sheet.max_pallet_height} cm` : null}
          />
          <Feld label="Muster ENOL" value={sheet.sample_enol} />
          <Feld label="Sonstige Hinweise" value={sheet.miscellaneous} />
          <div className="md:col-span-2 text-[11px] text-gray-400 pt-1">
            Gepflegt wird der Laufzettel am Angebot. Hier steht er nur zum Nachsehen.
          </div>
        </div>
      )}
    </div>
  );
};

export default LaufzettelKarte;
