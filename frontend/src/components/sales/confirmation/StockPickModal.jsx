import React, { useEffect, useState } from 'react';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '../../ui/dialog';
import { Button } from '../../ui/button';
import { Input } from '../../ui/input';
import { Loader2, Warehouse } from 'lucide-react';

const formatNum = (n) => (n || 0).toLocaleString('de-DE');

/**
 * Lagerware einer Auftragsbestätigung aus dem Bestand entnehmen.
 *
 * Je Position wird die noch offene Menge vorgeschlagen und der freie Bestand
 * daneben gezeigt. Übersteigt die Menge den Bestand, warnt der Dialog — er
 * blockiert aber nicht: der Server entnimmt dann, was da ist, und meldet den
 * Rest. Dieselbe Regel wie im Angebot.
 *
 * Props:
 *  - open, onClose, submitting
 *  - onConfirm({ picks: [{ item_id, quantity }], transport_provider })
 *  - apiClient, confirmationId
 */
const StockPickModal = ({ open, onClose, onConfirm, apiClient, confirmationId, submitting = false }) => {
  const [loading, setLoading] = useState(false);
  const [items, setItems] = useState([]);
  const [quantities, setQuantities] = useState({});
  const [transportProvider, setTransportProvider] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    if (!open) return;
    setError('');
    setTransportProvider('');
    setLoading(true);
    (async () => {
      try {
        const res = await apiClient.get(`/order-confirmations/${confirmationId}/stock-items`);
        const loaded = res.data?.items || [];
        setItems(loaded);
        // Vorschlag ist das, was tatsaechlich entnommen werden **kann** — der
        // offene Rest, begrenzt auf den freien Bestand. Vorher stand hier immer
        // die volle offene Menge: bei knappem Lager fuehrte das Bestaetigen
        // dann zwangslaeufig in eine Fehlermeldung.
        const initial = {};
        loaded.forEach((it) => {
          // Ohne Vorab-Lieferung gibt es nur ganz oder gar nicht.
          const moeglich = it.advance_delivery
            ? Math.min(it.open_quantity, it.available)
            : (it.available >= it.open_quantity ? it.open_quantity : 0);
          initial[it.item_id] = moeglich > 0 ? String(moeglich) : '';
        });
        setQuantities(initial);
      } catch (err) {
        setItems([]);
        setError(err.response?.data?.detail || 'Lagerware konnte nicht geladen werden');
      }
      setLoading(false);
    })();
  }, [open, confirmationId, apiClient]);

  const openItems = items.filter((it) => it.open_quantity > 0);
  /** Was aus dieser Position überhaupt rausgehen darf. */
  const entnehmbarVon = (it) => (it.advance_delivery
    ? Math.min(it.open_quantity, it.available)
    // Ohne Vorab-Lieferung wartet die Position, bis sie vollständig lieferbar
    // ist — eine Teilmenge hat der Kunde so nicht bestellt.
    : (it.available >= it.open_quantity ? it.open_quantity : 0));

  // Kann nichts entnommen werden, darf der Dialog gar nicht erst bestaetigen
  // lassen — der Aufruf wuerde sicher scheitern.
  const entnehmbar = openItems.reduce((n, it) => n + entnehmbarVon(it), 0);
  const nichtsAufLager = openItems.length > 0 && entnehmbar === 0;
  const wartetAufVollstaendigkeit = openItems.some(
    (it) => !it.advance_delivery && it.available < it.open_quantity && it.available > 0);

  /**
   * Mehr als bestellt lässt sich gar nicht erst eintippen.
   *
   * Der Server lehnt Übermengen ohnehin ab („Nur noch N Stk. offen"), aber eine
   * Eingabe anzubieten, die sicher scheitert, ist keine Bedienung — begrenzt
   * wird deshalb schon im Feld. Die **Bestandsgrenze** wird bewusst *nicht*
   * begrenzt: dort gilt „warnen, nicht blockieren", der Server entnimmt was da
   * ist und meldet den Rest.
   */
  const setQty = (it, raw) => {
    const n = parseInt(raw, 10);
    const wert = Number.isFinite(n) ? String(Math.min(Math.max(n, 0), it.open_quantity)) : '';
    setQuantities((prev) => ({ ...prev, [it.item_id]: wert }));
  };

  const handleConfirm = async () => {
    const picks = openItems
      .map((it) => ({ item_id: it.item_id, quantity: parseInt(quantities[it.item_id], 10) || 0 }))
      .filter((p) => p.quantity > 0);
    if (picks.length === 0) {
      setError('Bitte mindestens eine Menge größer als 0 eintragen.');
      return;
    }
    setError('');
    await onConfirm({ picks, transport_provider: transportProvider.trim() || null });
  };

  return (
    <Dialog open={open} onOpenChange={(o) => { if (!o) onClose(); }}>
      <DialogContent className="sm:max-w-2xl" data-testid="stock-pick-modal">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Warehouse className="h-5 w-5 text-[#86154B]" /> Lagerware auslagern
          </DialogTitle>
          <DialogDescription>
            Die Menge wird sofort aus dem Lager entnommen und steht danach in der
            Pickliste beim Kunden. Teilmengen sind möglich — der Rest bleibt offen.
          </DialogDescription>
        </DialogHeader>

        {loading ? (
          <div className="flex items-center justify-center py-8 text-gray-500">
            <Loader2 className="h-5 w-5 animate-spin mr-2" /> Lade Lagerware...
          </div>
        ) : (
          <div className="space-y-3 max-h-[50vh] overflow-y-auto pr-1">
            {openItems.length === 0 && (
              <p className="text-sm text-gray-400 italic py-4 text-center" data-testid="stock-pick-empty">
                {items.length === 0
                  ? 'Diese Auftragsbestätigung enthält keine Lagerware.'
                  : 'Alle Lagerware-Positionen sind bereits vollständig ausgelagert.'}
              </p>
            )}

            {/* Der haeufigste Fall nach einer Teil-Auslagerung: es ist noch
                etwas offen, aber das Lager ist leer. Frueher liess sich das
                bestaetigen und endete in einer roten Fehlermeldung. */}
            {nichtsAufLager && (
              <div className="rounded border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900"
                   data-testid="stock-pick-no-stock">
                <strong>Kein Bestand im Lager.</strong> Die offene Menge lässt sich
                derzeit nicht auslagern. Unter Logistik → Lagerbestand erst einen
                Zugang buchen oder die Ware nachbestellen — danach hier erneut
                auslagern.
              </div>
            )}

            {/* Ohne „Vorab-Lieferung" wartet die Position auf Vollständigkeit —
                der Bestand reicht, aber nicht für die ganze Menge. */}
            {wartetAufVollstaendigkeit && (
              <div className="rounded border border-blue-200 bg-blue-50 px-3 py-2 text-xs text-blue-900"
                   data-testid="stock-pick-waits-complete">
                <strong>Wartet auf vollständige Lieferbarkeit.</strong> Für diese
                Position ist keine Vorab-Lieferung vereinbart, deshalb geht sie erst
                raus, wenn die ganze Menge im Lager liegt. Die Fehlmenge ist mit der
                Bestellung unterwegs.
              </div>
            )}
            {openItems.map((it) => {
              const qty = parseInt(quantities[it.item_id], 10) || 0;
              const shortfall = qty > it.available ? qty - it.available : 0;
              return (
                <div key={it.item_id} className="border rounded p-3 space-y-2" data-testid={`stock-pick-item-${it.item_id}`}>
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <p className="text-sm font-medium text-gray-900 truncate">
                        Pos. {it.position_number} · {it.article_name}
                      </p>
                      <p className="text-xs text-gray-500">
                        {it.variant_number || 'ohne Artikel'} · bestellt {formatNum(it.quantity)} Stk.
                        {it.picked_quantity > 0 && ` · bereits ausgelagert ${formatNum(it.picked_quantity)} Stk.`}
                      </p>
                    </div>
                    <span className={`text-xs font-semibold tabular-nums flex-shrink-0 ${it.available > 0 ? 'text-emerald-700' : 'text-red-600'}`}>
                      frei: {formatNum(it.available)} Stk.
                    </span>
                  </div>
                  <div className="flex items-center gap-2">
                    <label className="text-xs text-gray-600">Auslagern</label>
                    <Input
                      type="number" min="0" max={it.open_quantity}
                      className="w-32 h-8 text-sm"
                      value={quantities[it.item_id] ?? ''}
                      onChange={(e) => setQty(it, e.target.value)}
                      data-testid={`stock-pick-qty-${it.item_id}`}
                    />
                    <span className="text-xs text-gray-500">von {formatNum(it.open_quantity)} Stk. offen</span>
                  </div>
                  {shortfall > 0 && it.available > 0 && (
                    <p className="text-xs text-amber-800 bg-amber-50 border border-amber-200 rounded px-2 py-1"
                       data-testid={`stock-pick-warning-${it.item_id}`}>
                      {formatNum(shortfall)} Stk. mehr als frei verfügbar — es wird entnommen,
                      was da ist, der Rest bleibt offen und muss nachbestellt werden.
                    </p>
                  )}
                  {it.available <= 0 && (
                    <p className="text-xs text-red-700 bg-red-50 border border-red-200 rounded px-2 py-1"
                       data-testid={`stock-pick-empty-${it.item_id}`}>
                      Für diesen Artikel liegt nichts im Lager — hier ist derzeit
                      nichts zu entnehmen.
                    </p>
                  )}
                </div>
              );
            })}

            {openItems.length > 0 && (
              <div>
                <label className="text-xs font-medium text-gray-600">Spediteur (optional)</label>
                <Input
                  value={transportProvider}
                  onChange={(e) => setTransportProvider(e.target.value)}
                  placeholder="z. B. Raben"
                  data-testid="stock-pick-provider"
                />
              </div>
            )}

            {error && <p className="text-xs text-red-600" data-testid="stock-pick-error">{error}</p>}
          </div>
        )}

        <DialogFooter>
          <Button variant="outline" onClick={onClose} disabled={submitting} data-testid="stock-pick-cancel">
            Abbrechen
          </Button>
          <Button
            onClick={handleConfirm}
            disabled={submitting || loading || openItems.length === 0 || entnehmbar === 0}
            className="bg-[#86154B] hover:bg-[#6e1140]"
            data-testid="stock-pick-confirm"
          >
            {submitting ? <Loader2 className="h-4 w-4 mr-1 animate-spin" /> : <Warehouse className="h-4 w-4 mr-1" />}
            Auslagern
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
};

export default StockPickModal;
