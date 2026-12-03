import { masseText } from '../../shared/masse';
import React, { useState } from 'react';
import {
  Truck, History, Layers, PackagePlus, FileText, ShoppingCart, Pencil,
  ChevronDown, ChevronRight,
} from 'lucide-react';
import { Link } from 'react-router-dom';
import { Button } from '../../ui/button';
import { formatNum, formatPrice, formatDateTime } from './stockFormat';
import { kwText, sortiereZulauf, zulaufZusammenfassung } from './zulauf';
import { gruppiereBewegungen, losText } from './bewegungenGruppiert';

/**
 * Aufklappbarer Abschnitt für Bewegungen und Historie.
 *
 * Beide sind **standardmäßig zu**: sie wachsen mit jeder Buchung und schoben
 * sonst die Funktionen und Produkt-Infos aus dem Blick. Die Zahl im Kopf sagt,
 * ob sich das Aufklappen lohnt.
 */
const CollapsibleBlock = ({ icon: Icon, title, count, testId, children }) => {
  const [open, setOpen] = useState(false);
  return (
    <div>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="flex items-center gap-1 mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-gray-500 hover:text-[#86154B]"
        data-testid={testId}
        aria-expanded={open}
      >
        {open ? <ChevronDown className="h-3 w-3" /> : <ChevronRight className="h-3 w-3" />}
        <Icon className="h-3 w-3" /> {title} ({count})
      </button>
      {open && children}
    </div>
  );
};

// Farbe sagt die Richtung, das Vorzeichen die Menge. Korrekturen bleiben
// bewusst neutral — sie sind kein Waren-, sondern ein Zählvorgang.
const MOVEMENT_STYLES = {
  in: { cls: 'bg-emerald-50 text-emerald-700 border-emerald-200' },
  out: { cls: 'bg-red-50 text-red-600 border-red-200' },
  correction: { cls: 'bg-gray-100 text-gray-600 border-gray-200' },
};

/**
 * Detail-Ansicht im aufgeklappten Bereich: Funktionen, Produkt-Informationen und Audit-Historie
 * eines aggregierten Artikel+Varianten-Bestands.
 *
 * Produkt-Infos und Historie kommen fertig aufbereitet aus
 * `GET /api/internal-warehouse-stock` (Referenz-Item + zusammengeführte
 * warehouse_notes, neueste zuerst). Der Lagerartikel-Stammsatz (Festpreis,
 * Mindestbestand) hängt als `group.stock_article` an derselben Antwort.
 */
const StockGroupDetails = ({
  group, onOpenPick, onCorrect, onDelete,
  onBookIn, onEditMaster, onDeleteMaster, onCreateMaster, onCreateQuote, onReorder,
}) => {
  const ref = group.reference || {};
  // Mit Höhe drei Zahlen, sonst Breite × Länge - ohne Länge „Breite 400 mm“.
  const dimStr = (ref.height
    ? [ref.width, ref.length, ref.height].filter(Boolean).join(' × ') + ' mm'
    : masseText(ref.width, ref.length, { trenner: ' × ' })) || '—';
  const master = group.stock_article;

  const auditEntries = group.history || [];
  // Zugänge und Abgänge, neueste zuerst (`logistics_service._build_stock_movements`).
  const movements = group.movements || [];
  // Eine Zeile je Entnahme, auch wenn sie aus mehreren Losen kam
  // (`bewegungenGruppiert.js`); gebucht bleibt je Los.
  const bewegungsGruppen = gruppiereBewegungen(movements);
  // Der Server liefert höchstens STOCK_HISTORY_LIMIT Bewegungen; ist die Liste
  // gekappt, bleibt nur die rohe Gesamtzahl.
  const bewegungsZahl = (group.movement_count || 0) > movements.length
    ? group.movement_count
    : bewegungsGruppen.length;
  const [offeneLose, setOffeneLose] = useState({});
  const zulauf = sortiereZulauf(group.zulauf || []);
  const zulaufSumme = zulaufZusammenfassung(group);

  return (
    <div className="border-t bg-gray-50/60 px-4 py-3 space-y-3" data-testid={`stock-details-${group.key}`}>
      <div className="grid grid-cols-2 gap-4">
        <div className="space-y-4">
        {/* Funktionen */}
        <div className="space-y-2">
          <h4 className="text-[11px] font-semibold uppercase tracking-wider text-gray-500">Funktionen</h4>
          <div className="flex flex-wrap gap-2">
            <Button
              size="sm"
              className="text-xs h-8 bg-[#86154B] hover:bg-[#6e1140]"
              onClick={() => onOpenPick(group)}
              disabled={group.offen <= 0}
              data-testid={`stock-action-pick-${group.key}`}
            >
              <Truck className="h-3 w-3 mr-1" /> An Kunde versenden
            </Button>
            {master ? (
              <>
                <Button
                  size="sm" variant="outline" className="text-xs h-8"
                  onClick={() => onBookIn(group)}
                  data-testid={`stock-action-book-${group.key}`}
                >
                  <PackagePlus className="h-3 w-3 mr-1" /> Zugang buchen
                </Button>
                <Button
                  size="sm" variant="outline" className="text-xs h-8"
                  onClick={() => onCreateQuote(group)}
                  data-testid={`stock-action-quote-${group.key}`}
                >
                  <FileText className="h-3 w-3 mr-1" /> Angebot erstellen
                </Button>
                {/* Mit hinterlegtem Lieferanten entsteht direkt eine Bestellung,
                    ohne führt der Weg über die Einkaufsanfrage. Die Beschriftung
                    sagt, was passiert — ein Knopf soll nicht überraschen. */}
                <Button
                  size="sm" variant="outline" className="text-xs h-8"
                  onClick={() => onReorder(group)}
                  title={master.supplier_id
                    ? `Bestellung an ${master.supplier_name || 'den Lieferanten'} anlegen`
                    : 'Kein Lieferant hinterlegt – Preise per Einkaufsanfrage einholen'}
                  data-testid={`stock-action-reorder-${group.key}`}
                >
                  <ShoppingCart className="h-3 w-3 mr-1" />
                  {master.supplier_id ? 'Nachbestellen' : 'Preise anfragen'}
                </Button>
                <Button
                  size="sm" variant="outline" className="text-xs h-8"
                  onClick={() => onEditMaster(group)}
                  data-testid={`stock-action-edit-master-${group.key}`}
                >
                  <Pencil className="h-3 w-3 mr-1" /> Lagerware bearbeiten
                </Button>
                <Button
                  size="sm" variant="outline"
                  className="text-xs h-8 border-red-200 text-red-600 hover:bg-red-50"
                  onClick={() => onDeleteMaster(group)}
                  data-testid={`stock-action-delete-master-${group.key}`}
                >
                  Nicht mehr führen
                </Button>
              </>
            ) : (
              // Restposten ohne Stammsatz: erst als Lagerware führen, dann gibt
              // es Festpreis, Mindestbestand und den Weg ins Angebot.
              <Button
                size="sm" variant="outline" className="text-xs h-8"
                onClick={() => onCreateMaster(group)}
                data-testid={`stock-action-create-master-${group.key}`}
              >
                <PackagePlus className="h-3 w-3 mr-1" /> Als Lagerware führen
              </Button>
            )}
          </div>
          {!master && (
            <p className="text-[11px] text-gray-500">
              Diese Ware liegt im Lager, ist aber keine gepflegte Lagerware:
              ohne Stammsatz gibt es keinen Festpreis, keine Warnung und keinen
              Weg ins Angebot.
            </p>
          )}
        </div>

        {/* Zulauf – nachbestellt, noch nicht eingelagert. Bewusst nicht
            einklappbar: kurz und entscheidend für die nächste Nachbestellung. */}
        {zulauf.length > 0 && (
          <div className="space-y-2">
            <h4 className="text-[11px] font-semibold uppercase tracking-wider text-gray-500">
              Zulauf <span className="font-normal normal-case tracking-normal text-gray-400">{formatNum(zulaufSumme.menge)} Stk.</span>
            </h4>
            <div className="overflow-x-auto">
              <table className="w-full text-xs bg-white border rounded" data-testid="stock-zulauf-tabelle">
                <thead>
                  <tr className="text-gray-500 text-left border-b">
                    <th className="px-2 py-1 font-medium">Bestellung</th>
                    <th className="px-2 py-1 font-medium">Lieferant</th>
                    <th className="px-2 py-1 font-medium text-right">Menge</th>
                    <th className="px-2 py-1 font-medium">KW</th>
                    <th className="px-2 py-1 font-medium">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {zulauf.map((z) => (
                    <tr key={`${z.order_id}-${z.position_number}`}>
                      <td className="px-2 py-1">
                        {z.order_id ? (
                          <Link
                            to={`/purchase/orders/${z.order_id}`}
                            onClick={(e) => e.stopPropagation()}
                            className="text-[#86154B] hover:underline"
                          >
                            {z.order_number || 'Bestellung'}
                          </Link>
                        ) : (z.order_number || '—')}
                      </td>
                      <td className="px-2 py-1 text-gray-700">{z.supplier_name || '—'}</td>
                      <td className="px-2 py-1 text-right tabular-nums">{formatNum(z.quantity)}</td>
                      <td className="px-2 py-1 text-gray-700">{kwText(z.delivery_week, z.delivery_year)}</td>
                      <td className="px-2 py-1 text-gray-700">{z.im_wareneingang ? 'im Wareneingang' : 'bestellt'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
        </div>

        {/* Produkt-Infos */}
        <div className="space-y-2">
          <h4 className="text-[11px] font-semibold uppercase tracking-wider text-gray-500">Produkt-Informationen</h4>
          <dl className="text-xs grid grid-cols-[110px_1fr] gap-y-1 gap-x-3" data-testid={`stock-info-${group.key}`}>
            <dt className="text-gray-500">Maße</dt>
            <dd className="text-gray-800 font-medium">{dimStr}</dd>
            <dt className="text-gray-500">Material-Optik</dt>
            <dd className="text-gray-800">{ref.material_look || '—'}</dd>
            <dt className="text-gray-500">Druckmotiv</dt>
            <dd className="text-gray-800">{ref.print_motif || '—'}</dd>
            <dt className="text-gray-500">Gewicht / 1.000</dt>
            <dd className="text-gray-800">{ref.weight_per_1000 ? `${ref.weight_per_1000} kg` : '—'}</dd>
            <dt className="text-gray-500">Verp.-Typ</dt>
            <dd className="text-gray-800">{ref.pack_type || '—'}</dd>
            {master && (
              <>
                <dt className="text-gray-500">Festpreis VK</dt>
                <dd className="text-gray-800 font-medium">{formatPrice(master.price_per_1000)} / 1.000</dd>
                <dt className="text-gray-500">EK</dt>
                <dd className="text-gray-800">{formatPrice(master.purchase_price_per_1000)} / 1.000</dd>
                <dt className="text-gray-500">Mindestbestand</dt>
                <dd className="text-gray-800">{master.min_stock ? `${formatNum(master.min_stock)} Stk.` : '—'}</dd>
                <dt className="text-gray-500">Lieferant</dt>
                <dd className="text-gray-800">{master.supplier_name || '—'}</dd>
              </>
            )}
          </dl>
        </div>
      </div>

      {/* Bewegungen – was kam dazu, was ging raus. Die Zugangszeile ist zugleich
          die eingelagerte Position: nur an ihr hängen Korrektur und Löschen,
          und nur solange sie noch im Lager liegt. */}
      {movements.length > 0 && (
        <CollapsibleBlock
          icon={Layers}
          title="Bewegungen"
          count={bewegungsZahl}
          testId={`stock-movements-toggle-${group.key}`}
        >
          <ul className="text-xs divide-y bg-white border rounded" data-testid={`stock-positions-${group.key}`}>
            {bewegungsGruppen.map((m, i) => {
              const style = MOVEMENT_STYLES[m.type] || MOVEMENT_STYLES.out;
              const bearbeitbar = m.type === 'in' && m.position_status === 'offen';
              const position = { id: m.item_id, quantity_production: m.position_quantity };
              const mehrereLose = m.anteile.length > 1;
              const loseOffen = !!offeneLose[i];
              return (
                <li
                  key={`${m.entnahme_id || m.item_id}-${m.created_at}-${i}`}
                  className="px-2 py-1.5"
                >
                  <div className="flex items-center justify-between gap-3">
                  <span className="flex items-center gap-2 min-w-0">
                    <span
                      className={`tabular-nums font-semibold px-1.5 py-0.5 rounded border flex-shrink-0 ${style.cls}`}
                      data-testid={`stock-move-qty-${m.item_id}-${i}`}
                    >
                      {m.quantity >= 0 ? '+' : '−'} {formatNum(Math.abs(m.quantity))} Stk.
                    </span>
                    <span className="text-gray-600 truncate">
                      {m.text}
                      <span className="text-gray-400 ml-1.5">{formatDateTime(m.created_at)}</span>
                    </span>
                    {mehrereLose && (
                      <button
                        type="button"
                        className="flex items-center gap-0.5 text-gray-400 hover:text-[#86154B] flex-shrink-0"
                        onClick={() => setOffeneLose((v) => ({ ...v, [i]: !v[i] }))}
                        aria-expanded={loseOffen}
                        data-testid={`stock-movement-lose-${i}`}
                      >
                        aus {m.anteile.length} Losen
                        {loseOffen ? <ChevronDown className="h-3 w-3" /> : <ChevronRight className="h-3 w-3" />}
                      </button>
                    )}
                  </span>
                  {bearbeitbar && (
                    <span className="flex gap-1 flex-shrink-0">
                      <button
                        type="button"
                        className="h-6 px-2 rounded text-[11px] bg-gray-100 text-gray-600 hover:bg-gray-200"
                        onClick={() => onCorrect(group, position)}
                        data-testid={`stock-correct-${m.item_id}`}
                      >
                        Menge korrigieren
                      </button>
                      <button
                        type="button"
                        className="h-6 px-2 rounded text-[11px] bg-red-50 text-red-600 hover:bg-red-100"
                        onClick={() => onDelete(group, position)}
                        data-testid={`stock-delete-${m.item_id}`}
                      >
                        Löschen
                      </button>
                    </span>
                  )}
                  </div>
                  {mehrereLose && loseOffen && (
                    <ul className="mt-1 ml-6 space-y-0.5 text-gray-500" data-testid={`stock-movement-anteile-${i}`}>
                      {m.anteile.map((a) => (
                        <li key={`${a.item_id}-${a.created_at}`} className="tabular-nums">
                          {a.quantity >= 0 ? '+' : '−'} {formatNum(Math.abs(a.quantity))} {losText(a)}
                        </li>
                      ))}
                    </ul>
                  )}
                </li>
              );
            })}
          </ul>
        </CollapsibleBlock>
      )}

      {/* Audit-Historie */}
      <CollapsibleBlock
        icon={History}
        title="Historie"
        count={group.history_count || 0}
        testId={`stock-history-toggle-${group.key}`}
      >
        {auditEntries.length === 0 ? (
          <p className="text-xs text-gray-400 italic">Noch keine Bewegungs-Notizen vorhanden.</p>
        ) : (
          <ul className="text-xs space-y-1 max-h-32 overflow-y-auto bg-white border rounded p-2" data-testid={`stock-history-${group.key}`}>
            {auditEntries.slice(0, 20).map((e, i) => (
              <li key={`${e.item_id}-${i}`} className="text-gray-700">
                <span className="text-gray-400 mr-1.5">{formatDateTime(e.created_at)}</span>
                {e.text}
              </li>
            ))}
          </ul>
        )}
      </CollapsibleBlock>
    </div>
  );
};

export default StockGroupDetails;
