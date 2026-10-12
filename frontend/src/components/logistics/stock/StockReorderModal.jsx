import React, { useState } from 'react';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '../../ui/dialog';
import { Button } from '../../ui/button';
import { Input } from '../../ui/input';
import { Loader2, ShoppingCart } from 'lucide-react';
import { getCurrentIsoWeek } from '../../../utils/isoWeek';
import { formatNum, formatPrice } from './stockFormat';
import { nachbestellVorschlag, zulaufHinweis, zulaufZusammenfassung } from './zulauf';

/**
 * Lagerware nachbestellen — direkt als Bestellung.
 *
 * Eine Einkaufsanfrage beantwortet die Frage „was kostet das?". Bei einer
 * Nachbestellung ist die Frage aber schon beantwortet: Lieferant und EK stehen
 * am Lagerartikel. Deshalb entsteht hier direkt eine **Bestellung** — und zwar
 * als **Entwurf**, damit Menge und Termin vor dem Absenden geprüft werden
 * können. (Der Status `ordered` würde serverseitig zusätzlich eine
 * Auftragsbestätigung anlegen — für das eigene Lager sinnlos.)
 *
 * Ohne hinterlegten Lieferanten öffnet der Lagerbestand-Tab stattdessen die
 * Einkaufsanfrage: dann gibt es niemanden, bei dem man bestellen könnte.
 *
 * Props:
 *  - open, onClose, submitting
 *  - onConfirm({ quantity, week, year })
 *  - group: Bestandszeile inkl. `stock_article`
 */
const StockReorderModal = ({ open, onClose, onConfirm, group, submitting = false }) => {
  const [quantity, setQuantity] = useState('');
  const [week, setWeek] = useState('');
  const [year, setYear] = useState('');
  const [error, setError] = useState('');
  const [lastOpen, setLastOpen] = useState(open);

  const master = group?.stock_article || {};
  const frei = group?.offen || 0;
  const minStock = master.min_stock || 0;
  // Vorschlag ist die Fehlmenge zum Mindestbestand, abzüglich dessen, was
  // schon nachbestellt und unterwegs ist (Zulauf). Liegt der Bestand samt
  // Zulauf darüber, bleibt das Feld leer — dann drängt nichts, und eine
  // geratene Zahl wäre schlechter als keine.
  const fehlmenge = nachbestellVorschlag(group);
  const zulaufMenge = zulaufZusammenfassung(group).menge;

  if (open && !lastOpen) {
    const jetzt = getCurrentIsoWeek();
    setQuantity(fehlmenge > 0 ? String(fehlmenge) : '');
    setWeek(String(jetzt.week + 2));
    setYear(String(jetzt.year));
    setError('');
    setLastOpen(true);
  } else if (!open && lastOpen) {
    setLastOpen(false);
  }

  const handleConfirm = async () => {
    const qty = parseInt(quantity, 10);
    if (!Number.isFinite(qty) || qty <= 0) {
      setError('Bitte eine Menge größer als 0 eingeben.');
      return;
    }
    const kw = parseInt(week, 10);
    const jahr = parseInt(year, 10);
    if (!Number.isFinite(kw) || kw < 1 || kw > 53) {
      setError('Bitte eine Kalenderwoche zwischen 1 und 53 angeben.');
      return;
    }
    if (!Number.isFinite(jahr) || jahr < 2000) {
      setError('Bitte ein gültiges Jahr angeben.');
      return;
    }
    setError('');
    await onConfirm({ quantity: qty, week: kw, year: jahr });
  };

  return (
    <Dialog open={open} onOpenChange={(o) => { if (!o) onClose(); }}>
      <DialogContent className="sm:max-w-md" data-testid="stock-reorder-modal">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <ShoppingCart className="h-5 w-5 text-[#86154B]" /> Lagerware nachbestellen
          </DialogTitle>
          <DialogDescription>
            Es entsteht eine <strong>Bestellung als Entwurf</strong> auf das eigene
            Lager. Nach dem Wareneingang landet die Ware wieder im Lagerbestand.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-3">
          <dl className="text-xs grid grid-cols-[110px_1fr] gap-y-1 gap-x-3 bg-gray-50 border rounded px-3 py-2">
            <dt className="text-gray-500">Produkt</dt>
            <dd className="text-gray-900 font-medium">{group?.article_name}</dd>
            <dt className="text-gray-500">Artikel</dt>
            <dd className="text-gray-800">{group?.variant_number || '—'}</dd>
            <dt className="text-gray-500">Lieferant</dt>
            <dd className="text-gray-800">{master.supplier_name || '—'}</dd>
            <dt className="text-gray-500">EK / 1.000</dt>
            <dd className="text-gray-800">{formatPrice(master.purchase_price_per_1000)}</dd>
            <dt className="text-gray-500">Bestand</dt>
            <dd className="text-gray-800">
              {formatNum(frei)} Stk.
              {minStock > 0 && <span className="text-gray-500"> · Mindestbestand {formatNum(minStock)}</span>}
            </dd>
          </dl>

          {zulaufMenge > 0 && (
            <p
              className="text-xs px-3 py-2 rounded bg-sky-50 text-sky-700 border border-sky-200"
              data-testid="stock-reorder-zulauf"
            >
              Bereits im Zulauf: {zulaufHinweis(group)}
            </p>
          )}

          <div>
            <label className="text-xs font-medium text-gray-600">Bestellmenge (Stk.) *</label>
            <Input
              type="number" min="1"
              value={quantity}
              onChange={(e) => setQuantity(e.target.value)}
              data-testid="stock-reorder-qty"
            />
            <p className="text-[11px] text-gray-500 mt-1">
              {fehlmenge > 0
                ? `Vorgeschlagen ist die Fehlmenge zum Mindestbestand${zulaufMenge > 0 ? ' abzüglich Zulauf' : ''} (${formatNum(fehlmenge)} Stk.).`
                : zulaufMenge > 0
                  ? 'Bestand und Zulauf decken den Mindestbestand — Menge bitte selbst festlegen.'
                  : 'Der Bestand liegt über dem Mindestbestand — Menge bitte selbst festlegen.'}
            </p>
          </div>

          <div>
            <label className="text-xs font-medium text-gray-600">Liefertermin (KW / Jahr) *</label>
            <div className="flex items-center gap-2">
              <Input
                type="number" min="1" max="53" className="w-20"
                value={week}
                onChange={(e) => setWeek(e.target.value)}
                data-testid="stock-reorder-week"
              />
              <span className="text-gray-400 text-xs">/</span>
              <Input
                type="number" min="2000" className="w-24"
                value={year}
                onChange={(e) => setYear(e.target.value)}
                data-testid="stock-reorder-year"
              />
            </div>
          </div>

          {!master.purchase_price_per_1000 && (
            <p className="text-xs text-amber-800 bg-amber-50 border border-amber-200 rounded px-2 py-1">
              Am Lagerartikel ist kein EK hinterlegt — die Bestellung entsteht mit
              Preis 0 und muss vor dem Absenden ergänzt werden.
            </p>
          )}

          {error && <p className="text-xs text-red-600" data-testid="stock-reorder-error">{error}</p>}
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={onClose} disabled={submitting} data-testid="stock-reorder-cancel">
            Abbrechen
          </Button>
          <Button
            onClick={handleConfirm}
            disabled={submitting}
            className="bg-[#86154B] hover:bg-[#6e1140]"
            data-testid="stock-reorder-confirm"
          >
            {submitting ? <Loader2 className="h-4 w-4 mr-1 animate-spin" /> : <ShoppingCart className="h-4 w-4 mr-1" />}
            Bestellung anlegen
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
};

export default StockReorderModal;
