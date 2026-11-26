import React from 'react';
import { Button } from '../../ui/button';
import { Input } from '../../ui/input';
import { Truck, Save } from 'lucide-react';
import { CA } from './transportConstants';
import useTransportCalculator from './useTransportCalculator';
import StandalonePositionsForm from './StandalonePositionsForm';
import CombinationsTable from './CombinationsTable';
import TransportResultCard from './TransportResultCard';
import { auftragFreiHaus } from './transportKombinationen';

// `bestaetigt`: der Beleg ist eine Auftragsbestätigung – für Frei Haus zählt
// deren Menge (CLAUDE.md §5.6b).
const TransportCalculatorModal = ({ show, onClose, quote, quoteId, apiClient, toast, editing, editForm, onDataRefresh, standalone, prefillData, saveEndpoint: saveProp, onSelectTransport, hideValue, bestaetigt = false }) => {
  const saveEndpoint = saveProp || `/sales-quotes/${quoteId}`;

  const tc = useTransportCalculator({
    show, quote, quoteId, apiClient, toast, editing, editForm,
    onDataRefresh, standalone, prefillData, saveEndpoint, onSelectTransport
  });

  if (!show) return null;

  const activeCountry = standalone ? tc.standaloneCountry : tc.customerCountry;
  const MK = CA[activeCountry] || [activeCountry];
  const ft = tc.parcelRules?.free_shipping_threshold || 900;
  const minThreshold = tc.parcelRules?.transport_min_threshold || 0;
  const isDe = activeCountry === 'de';
  const mxPW = tc.parcelRules?.max_total_weight || 100;
  // Geht der ganze Auftrag frei Haus (Warenwert aller Positionen ab der
  // Grenze, dieselbe Regel wie Liefertext des Angebots-PDFs und berechnete
  // Fracht), zeigt der Rechner jede Kombination als „Frei Haus“ – sonst
  // widerspräche er dem Beleg. Kombinationslogik und Webhook bleiben gleich.
  const auftragFrei = !standalone && Boolean(quote) && auftragFreiHaus(
    editing ? editForm?.items : quote?.items,
    { combinations: tc.transportCombinations }, ft, { bestaetigt });

  return (
    <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50" onClick={onClose}>
      <div className="bg-white rounded-lg shadow-xl" style={{ width: '95vw', maxWidth: '1200px', maxHeight: '90vh', display: 'flex', flexDirection: 'column' }} onClick={(e) => e.stopPropagation()}>
        {/* Header */}
        <div className="px-6 py-4 border-b flex justify-between items-center flex-shrink-0">
          <h3 className="text-lg font-bold flex items-center gap-2"><Truck className="h-5 w-5" /> Transportrechner</h3>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-600 text-xl">&times;</button>
        </div>

        {/* Body */}
        <div className="p-6 overflow-y-auto flex-1 space-y-4">
          {standalone && (
            <StandalonePositionsForm
              positions={tc.standalonePositions} setPositions={tc.setStandalonePositions}
              country={tc.standaloneCountry} setCountry={tc.setStandaloneCountry}
              prefillData={prefillData} hideValue={hideValue}
              setCustomerCountry={(c) => tc.setStandaloneCountry(c)}
              buildCombinations={tc.buildStandaloneCombinations}
            />
          )}

          {/* Saved data indicator */}
          {!standalone && quote?.transport_calculation_data?.calculated_at && tc.transportResults && (
            <div className="flex items-center justify-between px-3 py-2 bg-blue-50 border border-blue-200 rounded-lg text-xs text-blue-700">
              <span>Gespeicherte Berechnung vom {new Date(quote.transport_calculation_data.calculated_at).toLocaleString('de-DE')}</span>
              <Button size="sm" variant="outline" className="h-6 text-xs"
                onClick={() => { tc.setTransportResults(null); tc.setTransportSelectedAddons({}); }}
                data-testid="transport-recalc-btn">Neu berechnen</Button>
            </div>
          )}

          {/* PLZ + Calculate */}
          <div className="flex gap-4 items-end">
            <div className="w-24 flex-shrink-0">
              <label className="text-xs text-gray-500 block mb-1">PLZ</label>
              <Input value={tc.transportForm.plz}
                onChange={(e) => tc.setTransportForm({ ...tc.transportForm, plz: e.target.value.replace(/\D/g, '').slice(0, 2) })}
                placeholder="50" maxLength={2} />
            </div>
            <div className="flex-1">
              {/* Ohne PLZ ist der Button deaktiviert und damit wortlos tot
                  (disabled:pointer-events-none) – der Grund gehört sichtbar daneben.
                  Die PLZ wird sonst aus dem Kunden vorbefüllt. */}
              {!tc.transportForm.plz && (
                <p className="text-xs text-amber-700" data-testid="transport-plz-hint">
                  Bitte die zweistellige PLZ des Empfängers eingeben, um zu berechnen.
                </p>
              )}
            </div>
            <Button onClick={tc.calculateTransport} disabled={tc.transportLoading || !tc.transportForm.plz}
              className="flex-shrink-0" data-testid="transport-calculate-btn">
              {tc.transportLoading ? 'Berechne...' : 'Berechnen'}
            </Button>
          </div>

          {/* Combinations overview */}
          <CombinationsTable
            combinations={tc.transportCombinations}
            selectedForQuote={tc.selectedForQuote} setSelectedForQuote={tc.setSelectedForQuote}
            transportResults={tc.transportResults} transportSelectedAddons={tc.transportSelectedAddons}
            standalone={standalone} ft={ft} hideValue={hideValue} alleFrei={auftragFrei}
          />

          {/* Frei Haus global */}
          {!hideValue && auftragFrei && (
            <div className="p-3 bg-green-100 border border-green-400 rounded-lg text-sm text-green-800 font-medium text-center"
              data-testid="transport-auftrag-frei-haus">
              Warenwert des Auftrags ab {ft}&euro; &ndash; Frei Haus, es wird keine Fracht berechnet
            </div>
          )}
          {!hideValue && !auftragFrei && tc.transportCombinations.length > 0 && tc.transportCombinations.every(c => c.wert_eur >= ft) && (
            <div className="p-3 bg-green-100 border border-green-400 rounded-lg text-sm text-green-800 font-medium text-center">
              Alle Positionen &uuml;ber {ft}&euro; &ndash; Frei Haus
            </div>
          )}

          {/* Results */}
          {tc.transportResults && Array.isArray(tc.transportResults) && tc.transportResults.length > 0 && (
            <div className="space-y-2">
              {tc.transportResults.map((kombi, ki) => (
                <TransportResultCard key={ki}
                  kombi={kombi} ki={ki}
                  combinations={tc.transportCombinations} parcelRules={tc.parcelRules}
                  customerCountry={tc.customerCountry}
                  standalone={standalone} standaloneCountry={tc.standaloneCountry}
                  transportSelectedAddons={tc.transportSelectedAddons}
                  transportExpandedCombos={tc.transportExpandedCombos}
                  setTransportExpandedCombos={tc.setTransportExpandedCombos}
                  updateComboAddon={tc.updateComboAddon}
                  saveTransportCosts={tc.saveTransportCosts}
                  MK={MK} ft={ft} minThreshold={minThreshold} isDe={isDe} mxPW={mxPW} alleFrei={auftragFrei}
                />
              ))}
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="px-6 py-3 border-t flex-shrink-0 flex justify-between items-center">
          <Button variant="ghost" onClick={onClose}>Schlie&szlig;en</Button>
          {!standalone && !tc.isConfirmation && tc.transportResults && tc.transportCombinations.length > 0 && (
            <Button onClick={tc.saveSelectionToQuote} data-testid="transport-save-selection-btn">
              <Save className="h-4 w-4 mr-1.5" />Auswahl ins Angebot &uuml;bernehmen ({tc.selectedForQuote.size}/{tc.transportCombinations.length})
            </Button>
          )}
        </div>
      </div>
    </div>
  );
};

export default TransportCalculatorModal;
