import React, { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { ladefehler } from '../../utils/ladefehler';
import { createPropertyResolver } from '../../utils/propertyResolver';
import { StatusBadge } from '../shared/StatusBadge';
import ArtikelAuswahl from './ArtikelAuswahl';
import useArtikelSchemata from './useArtikelSchemata';

/**
 * Reiter „Historie" am Produkt: Belegverlauf und Kennzahlen.
 *
 * Alles kommt fertig vom Server (`GET /articles/{id}/history`,
 * `services/article_history`): Preise, Zählregel und Kennzahlen werden hier
 * nicht nachgerechnet. Artikel und Jahr filtert der Server (die Kennzahlen
 * folgen dem Filter), die Belegart nur die Anzeige.
 *
 * Jede Belegart kommt nur mit ihrem Leserecht; was fehlt, sagt der Hinweis
 * über der Tabelle. Bis 2026-10-07 stand hier „In Entwicklung".
 *
 * Den Artikel wählt man seit 2026-10-12 über ein durchsuchbares Feld
 * (`ArtikelAuswahl`, dieselbe Suche wie im Reiter „Artikel“). Welche Artikel es
 * gibt, sagt der Server (`daten.artikel`); Maße, Material und Merkmale kommen
 * aus den Artikeln des Produkts, die die Detailseite schon geladen hat.
 */

const BELEGART = {
  quote: { label: 'Angebot', pfad: (id) => `/sales/quotes/${id}` },
  confirmation: { label: 'Auftragsbestätigung', pfad: (id) => `/sales/order-confirmations/${id}` },
  purchase_order: { label: 'Bestellung', pfad: (id) => `/purchase/orders/${id}` },
  // Rechnungen haben keine Detailseite.
  invoice: { label: 'Rechnung', pfad: null },
};
const RECHT = {
  quote: 'Verkauf', confirmation: 'Verkauf', purchase_order: 'Einkauf', invoice: 'Buchhaltung',
};

const euro = (betrag) => new Intl.NumberFormat('de-DE', { style: 'currency', currency: 'EUR' }).format(betrag || 0);
const menge = (zahl) => (zahl || 0).toLocaleString('de-DE', { maximumFractionDigits: 2 });
const datum = (iso) => (iso ? new Date(iso).toLocaleDateString('de-DE') : '–');

const KENNZAHLEN = [
  { feld: 'menge_verkauft', titel: 'Verkaufte Menge', wert: (v) => `${menge(v)} Stk.` },
  { feld: 'umsatz_netto', titel: 'Umsatz netto', wert: euro },
  { feld: 'vk_je_1000', titel: 'Ø VK je 1.000', wert: euro },
  { feld: 'ek_je_1000', titel: 'Ø EK je 1.000', wert: euro },
  { feld: 'kunden', titel: 'Kunden', wert: (v) => v },
  { feld: 'letzter_auftrag', titel: 'Letzter Auftrag', wert: datum },
];

const auswahl = 'border rounded-md px-3 py-2 text-sm bg-white';

const ArticleHistoryTab = ({ articleId, apiClient, toast, variants, productSettings = null }) => {
  const [daten, setDaten] = useState(null);
  const [fehler, setFehler] = useState(false);
  const [variantId, setVariantId] = useState('');
  const [jahr, setJahr] = useState('');
  const [typ, setTyp] = useState('');

  useEffect(() => {
    let abgebrochen = false;
    setFehler(false);
    const params = new URLSearchParams();
    if (variantId) params.set('variant_id', variantId);
    if (jahr) params.set('jahr', jahr);
    apiClient.get(`/articles/${articleId}/history?${params.toString()}`)
      .then((res) => { if (!abgebrochen) setDaten(res.data); })
      .catch((err) => {
        if (abgebrochen) return;
        setFehler(true);
        ladefehler(toast, 'Die Historie')(err);
      });
    return () => { abgebrochen = true; };
  }, [articleId, apiClient, toast, variantId, jahr]);

  const zeilen = useMemo(
    () => (daten?.eintraege || []).filter((z) => !typ || z.typ === typ),
    [daten, typ],
  );
  const resolveProperty = useMemo(() => createPropertyResolver(productSettings), [productSettings]);
  const schemaFuer = useArtikelSchemata(variants, apiClient);
  const artikel = useMemo(() => {
    const nachId = Object.fromEntries((variants || []).map((v) => [v.id, v]));
    return (daten?.artikel || []).map((a) => ({ article_number_7: a.nummer, ...(nachId[a.id] || {}), id: a.id }));
  }, [daten, variants]);

  if (fehler && !daten) {
    return <div className="card"><div className="card-body text-gray-600">Die Historie konnte nicht geladen werden.</div></div>;
  }
  if (!daten) {
    return <div className="card"><div className="card-body text-center">Laden…</div></div>;
  }

  const sichtbareArten = Object.keys(BELEGART).filter((t) => daten.sichtbar?.[t]);
  const fehlend = Object.keys(BELEGART).filter((t) => !daten.sichtbar?.[t]);
  const kacheln = KENNZAHLEN.filter((k) => daten.kennzahlen?.[k.feld] !== null && daten.kennzahlen?.[k.feld] !== undefined);

  return (
    <div className="card" data-testid="produkt-historie">
      <div className="card-body space-y-6">
        <div className="flex flex-wrap gap-3 items-end">
          <div className="text-sm text-gray-600 flex flex-col gap-1">
            Artikel
            <ArtikelAuswahl variants={artikel} value={variantId} onChange={setVariantId}
              schemaFuer={schemaFuer} resolveProperty={resolveProperty} testId="historie-artikel" />
          </div>
          <label className="text-sm text-gray-600 flex flex-col gap-1">
            Belegart
            <select className={auswahl} value={typ} onChange={(e) => setTyp(e.target.value)} data-testid="historie-belegart">
              <option value="">Alle Belegarten</option>
              {sichtbareArten.map((t) => <option key={t} value={t}>{BELEGART[t].label}</option>)}
            </select>
          </label>
          <label className="text-sm text-gray-600 flex flex-col gap-1">
            Jahr
            <select className={auswahl} value={jahr} onChange={(e) => setJahr(e.target.value)} data-testid="historie-jahr">
              <option value="">Alle Jahre</option>
              {(daten.jahre || []).map((j) => <option key={j} value={j}>{j}</option>)}
            </select>
          </label>
        </div>

        {kacheln.length > 0 && (
          <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3" data-testid="historie-kennzahlen">
            {kacheln.map((k) => (
              <div key={k.feld} className="rounded-lg bg-gray-50 p-3">
                <div className="text-xs text-gray-600">{k.titel}</div>
                <div className="text-lg font-semibold text-gray-900 tabular-nums">{k.wert(daten.kennzahlen[k.feld])}</div>
              </div>
            ))}
          </div>
        )}
        <p className="text-xs text-gray-500">
          Kennzahlen aus gestellten Rechnungen und Bestellungen, ohne Entwürfe und Stornos; ausgegraute Zeilen zählen nicht.
        </p>

        {fehlend.length > 0 && (
          <p className="text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded p-2" data-testid="historie-rechte">
            Nicht angezeigt (keine Berechtigung):{' '}
            {fehlend.map((t) => `${BELEGART[t].label} (${RECHT[t]})`).join(', ')}.
          </p>
        )}

        {zeilen.length === 0 ? (
          <p className="text-gray-500">Keine Belege zu diesem Produkt.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full text-sm" data-testid="historie-tabelle">
              <thead>
                <tr className="bg-gray-50 text-xs uppercase text-gray-500">
                  <th className="px-3 py-2 text-left">Datum</th>
                  <th className="px-3 py-2 text-left">Beleg</th>
                  <th className="px-3 py-2 text-left">Nummer</th>
                  <th className="px-3 py-2 text-left">Kunde / Lieferant</th>
                  <th className="px-3 py-2 text-left">Artikelnr.</th>
                  <th className="px-3 py-2 text-right">Menge</th>
                  <th className="px-3 py-2 text-right">Preis/1.000</th>
                  <th className="px-3 py-2 text-right">Netto</th>
                  <th className="px-3 py-2 text-left">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-200">
                {zeilen.map((z, i) => {
                  const art = BELEGART[z.typ] || { label: z.typ, pfad: null };
                  return (
                    <tr key={`${z.typ}-${z.beleg_id}-${z.artikelnummer || ''}-${i}`} className={z.zaehlt ? '' : 'text-gray-400'}>
                      <td className="px-3 py-2 whitespace-nowrap">{datum(z.datum)}</td>
                      <td className="px-3 py-2 whitespace-nowrap">{art.label}</td>
                      <td className="px-3 py-2 whitespace-nowrap">
                        {art.pfad && z.beleg_id
                          ? <Link to={art.pfad(z.beleg_id)} className="text-[#86154B] hover:underline">{z.nummer || '–'}</Link>
                          : (z.nummer || '–')}
                      </td>
                      <td className="px-3 py-2">{z.partner || '–'}</td>
                      <td className="px-3 py-2 tabular-nums">{z.artikelnummer || '–'}</td>
                      <td className="px-3 py-2 text-right tabular-nums">{menge(z.menge)}</td>
                      <td className="px-3 py-2 text-right tabular-nums">{euro(z.preis_je_1000)}</td>
                      <td className="px-3 py-2 text-right tabular-nums">{euro(z.netto)}</td>
                      <td className="px-3 py-2 whitespace-nowrap">{z.status ? <StatusBadge status={z.status} /> : '–'}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};

export default ArticleHistoryTab;
