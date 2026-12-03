import React, { useMemo, useState } from 'react';
import { Button } from '../ui/button';
import { RefreshCw } from 'lucide-react';

/**
 * Reiter „Umsätze" eines Kunden.
 *
 * Die Zahlen rechnet der Server (`services/customer_analytics`): netto aus
 * denselben Beträgen wie Rechnungsliste und DATEV, ohne Entwürfe und
 * Stornos, abzüglich Gutschriften, nach Rechnungsdatum. Hier wird nur
 * dargestellt — nichts nachgerechnet.
 *
 * Bis 2026-10-07 las der Server `gross_total` und `unit_price`, die an keiner
 * Rechnung stehen; der Reiter zeigte nur Nullen.
 */

const euro = (betrag) => new Intl.NumberFormat('de-DE', { style: 'currency', currency: 'EUR' }).format(betrag || 0);
const menge = (zahl) => (zahl || 0).toLocaleString('de-DE', { maximumFractionDigits: 2 });
const datum = (iso) => (iso ? new Date(iso).toLocaleDateString('de-DE') : '–');
const MONATE = ['Jan', 'Feb', 'Mär', 'Apr', 'Mai', 'Jun', 'Jul', 'Aug', 'Sep', 'Okt', 'Nov', 'Dez'];

// Ausgeschrieben, nicht `bg-${farbe}-50`: Tailwind erzeugt nur Klassen, die
// es wörtlich im Quelltext findet.
const FARBEN = {
  blue: ['bg-blue-50', 'text-blue-700', 'text-blue-900'],
  green: ['bg-green-50', 'text-green-700', 'text-green-900'],
  purple: ['bg-purple-50', 'text-purple-700', 'text-purple-900'],
  orange: ['bg-orange-50', 'text-orange-700', 'text-orange-900'],
  red: ['bg-red-50', 'text-red-700', 'text-red-900'],
  gray: ['bg-gray-50', 'text-gray-700', 'text-gray-900'],
};

const Kachel = ({ titel, wert, unten, farbe = 'gray', testid }) => {
  const [hinten, kopf, zahl] = FARBEN[farbe] || FARBEN.gray;
  return (
    <div className={`rounded-lg p-4 ${hinten}`} data-testid={testid}>
      <h4 className={`text-sm font-medium ${kopf}`}>{titel}</h4>
      <p className={`text-2xl font-bold ${zahl} tabular-nums`}>{wert}</p>
      {unten && <p className="text-xs text-gray-600 mt-1">{unten}</p>}
    </div>
  );
};

/** Monatsbalken eines Jahres; Gutschriften können einen Monat negativ machen. */
const Monatsbalken = ({ monate, jahr }) => {
  const werte = MONATE.map((_, i) => monate[`${jahr}-${String(i + 1).padStart(2, '0')}`] || 0);
  const max = Math.max(...werte.map((w) => Math.abs(w)), 1);
  return (
    <div className="flex items-end gap-2 h-44 border-b border-gray-200 pt-2" data-testid="umsatz-monate">
      {werte.map((wert, i) => (
        <div key={MONATE[i]} className="flex-1 flex flex-col items-center justify-end h-full" title={`${MONATE[i]} ${jahr}: ${euro(wert)}`}>
          <div
            className={`w-full rounded-t ${wert < 0 ? 'bg-red-300' : 'bg-[#86154B]/70'}`}
            style={{ height: `${Math.round((Math.abs(wert) / max) * 100)}%`, minHeight: wert ? 2 : 0 }}
          />
          <span className="text-[10px] text-gray-500 mt-1">{MONATE[i]}</span>
        </div>
      ))}
    </div>
  );
};

const CustomerSalesTab = ({ salesData, productsData, fehler, onReload }) => {
  const jahre = useMemo(
    () => Object.keys(salesData?.yearly_sales || {}).sort((a, b) => b.localeCompare(a)),
    [salesData],
  );
  const [gewaehlt, setGewaehlt] = useState(null);
  const jahr = gewaehlt || jahre[0] || String(new Date().getFullYear());

  if (fehler) {
    return (
      <div className="bg-white shadow rounded-lg p-6" data-testid="umsatz-fehler">
        <p className="text-gray-700">
          {fehler === 403
            ? 'Umsätze sind Buchhaltungszahlen – dafür fehlt die Berechtigung „Buchhaltung ansehen".'
            : 'Die Umsätze konnten nicht geladen werden.'}
        </p>
        {fehler !== 403 && onReload && (
          <Button variant="outline" size="sm" className="mt-3" onClick={onReload}>
            <RefreshCw className="h-4 w-4 mr-2" />Erneut laden
          </Button>
        )}
      </div>
    );
  }
  if (!salesData) {
    return <div className="bg-white shadow rounded-lg p-6 text-center">Laden…</div>;
  }

  const s = salesData;
  const produkte = productsData?.products || [];

  return (
    <div className="bg-white shadow rounded-lg p-6 space-y-8" data-testid="umsatz-tab">
      <div>
        <h3 className="text-lg font-medium">Umsatzübersicht</h3>
        <p className="text-xs text-gray-500">
          Netto, nach Rechnungsdatum. Gezählt werden gestellte Rechnungen ohne Entwürfe und Stornos, Gutschriften sind abgezogen.
        </p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <Kachel testid="umsatz-netto" farbe="blue" titel="Umsatz netto" wert={euro(s.umsatz_netto)}
          unten={`brutto ${euro(s.umsatz_brutto)}`} />
        <Kachel testid="umsatz-rechnungen" farbe="green" titel="Rechnungen" wert={s.invoice_count}
          unten={s.entwuerfe ? `${s.entwuerfe} Entwurf/Entwürfe nicht gezählt` : null} />
        <Kachel farbe="purple" titel="Ø Rechnungswert (netto)" wert={euro(s.average_order_value)} />
        <Kachel farbe="orange" titel="Letzte Rechnung" wert={datum(s.last_order_date)} />
        <Kachel testid="umsatz-offen" farbe={s.ueberfaellig_anzahl ? 'red' : 'gray'} titel="Offen (brutto)"
          wert={euro(s.offen_brutto)}
          unten={s.ueberfaellig_anzahl ? `davon ${s.ueberfaellig_anzahl} überfällig` : null} />
        <Kachel farbe="gray" titel="Gutschriften (netto)" wert={euro(s.gutschriften_netto)}
          unten={s.gutschriften_anzahl ? `${s.gutschriften_anzahl} Gutschrift(en)` : null} />
      </div>

      {jahre.length > 0 && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div>
            <h4 className="text-md font-medium mb-3">Je Jahr</h4>
            <div className="overflow-x-auto">
              <table className="min-w-full text-sm" data-testid="umsatz-jahre">
                <tbody>
                  {jahre.map((j, i) => {
                    const wert = s.yearly_sales[j];
                    const vorjahr = s.yearly_sales[jahre[i + 1]];
                    const delta = vorjahr ? ((wert - vorjahr) / Math.abs(vorjahr)) * 100 : null;
                    return (
                      <tr key={j} onClick={() => setGewaehlt(j)}
                        className={`cursor-pointer border-b ${j === jahr ? 'bg-gray-100 font-semibold' : 'hover:bg-gray-50'}`}>
                        <td className="py-2 px-2">{j}</td>
                        <td className="py-2 px-2 text-right tabular-nums">{euro(wert)}</td>
                        <td className={`py-2 px-2 text-right text-xs tabular-nums ${delta == null ? 'text-gray-400' : delta >= 0 ? 'text-green-700' : 'text-red-700'}`}>
                          {delta == null ? '–' : `${delta >= 0 ? '+' : ''}${delta.toLocaleString('de-DE', { maximumFractionDigits: 1 })} %`}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
          <div className="lg:col-span-2">
            <h4 className="text-md font-medium mb-3">Monate {jahr}</h4>
            <Monatsbalken monate={s.monthly_sales || {}} jahr={jahr} />
          </div>
        </div>
      )}

      <div>
        <h4 className="text-md font-medium mb-3">Gekaufte Artikel</h4>
        {!productsData ? (
          <div className="text-center py-4">Laden…</div>
        ) : produkte.length === 0 ? (
          <p className="text-gray-500">Noch keine gestellten Rechnungen.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full table-auto text-sm" data-testid="umsatz-produkte">
              <thead>
                <tr className="bg-gray-50 text-xs uppercase text-gray-500">
                  <th className="px-4 py-3 text-left">Produkt</th>
                  <th className="px-4 py-3 text-left">Artikelnr.</th>
                  <th className="px-4 py-3 text-right">Menge</th>
                  <th className="px-4 py-3 text-right">Umsatz netto</th>
                  <th className="px-4 py-3 text-right">Ø Preis/1.000</th>
                  <th className="px-4 py-3 text-right">Rechnungen</th>
                  <th className="px-4 py-3 text-left">Zuletzt</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-200">
                {produkte.map((p) => (
                  <tr key={`${p.article_id || p.article_name}-${p.variant_number || ''}`}>
                    <td className="px-4 py-3">{p.article_name}</td>
                    <td className="px-4 py-3 tabular-nums">{p.variant_number || '–'}</td>
                    <td className="px-4 py-3 text-right tabular-nums">{menge(p.total_quantity)}</td>
                    <td className="px-4 py-3 text-right tabular-nums">{euro(p.total_value)}</td>
                    <td className="px-4 py-3 text-right tabular-nums">{euro(p.average_price_per_1000)}</td>
                    <td className="px-4 py-3 text-right tabular-nums">{p.order_count}</td>
                    <td className="px-4 py-3">{datum(p.last_ordered)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};

export default CustomerSalesTab;
