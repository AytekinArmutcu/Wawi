import React, { useEffect, useMemo, useState } from 'react';
import { ChevronDown, ChevronRight } from 'lucide-react';
import { Input } from '../ui/input';
import {
  aufTabellenzeile, fehlendHinweis, hatPreis, preiszeilenGruppen, spaltenSchluessel,
} from './preiszeilenGruppen';
import { druckText, materialText, mengenText } from './preiszeilenErzeugen';

/**
 * Die Preiszeilen einer Position als Maske (Preis je Kombination, CLAUDE.md
 * §5.1a/§5.4): ein einklappbarer Block je Druck, darin eine Zeile je Material
 * (und Lieferant/Lieferzeit), die Mengen als Spalten.
 *
 * Gemeinsame Komponente – in der Einkaufsanfrage mit dem EK
 * (`preisFeld="purchase_price_per_1000"`), im Angebot künftig mit dem VK.
 * Aufbau und Zähler kommen aus `preiszeilenGruppen`; die Komponente schreibt
 * nie selbst, sondern meldet den geänderten Zeilensatz über `onChange`.
 *
 * - Lieferant, Lieferzeit und „Anbieten“ gelten für alle Mengen ihrer
 *   Tabellenzeile; der Preis je Zelle.
 * - Nicht angeboten: grau, „–“, keine Pflicht; die Werte bleiben gespeichert.
 * - Fehlt einer angebotenen Zeile etwas, ist die Zelle markiert und der
 *   Block nennt es darunter, je Tabellenzeile verdichtet (`fehlendHinweis`).
 * - Nicht zugeordnete Zeilen (passen zu keiner Kombination) stehen in einem
 *   eigenen Block darunter, nur lesbar, im Bearbeiten entfernbar.
 * - Alle Blöcke einer Position teilen sich feste Spaltenbreiten
 *   (`table-layout: fixed`, eine `<colgroup>`), damit die Mengen fluchten.
 *
 * @param {object}   position         Position (Spezifikation, Alternativen, Mengen)
 * @param {Array}    zeilen           der abgeglichene Zeilensatz
 * @param {boolean}  editing          Bearbeiten (Felder) oder Anzeige
 * @param {Array}    suppliers        Lieferanten für die Auswahl
 * @param {Function} resolveProperty  beschriftet Material, Optik, Druck
 * @param {Function} onChange         neuer Zeilensatz
 * @param {string|number} testIdPrefix  Stelle der Position (für `data-testid`)
 * @param {string}   preisFeld        Feld des Preises je Zelle
 * @param {string}   preisBeschriftung  Kurzname des Preises („EK“)
 * @param {boolean}  vorschau         nur der Aufbau (Verkaufsanfrage): ohne
 *   Preise, Lieferant, Lieferzeit und „Anbieten“; der Kopf zählt die Artikel
 *
 * Erweiterungen fürs Angebot (Schritt C, alle optional – ohne sie bleibt die
 * Maske der Einkaufsanfrage, wie sie ist):
 * @param {Function} zelleZusatz      `({ index, zeile, bearbeiten, setzeFelder }) => node` –
 *   unter dem Preis einer angebotenen Zelle (im Angebot: EK, Kalkulation,
 *   Markierung „freigegeben“); `setzeFelder(felder)` schreibt in genau diese
 *   Preiszeile
 * @param {Function} zelleKlasse      `(index) => string` – zusätzliche Klassen der Zelle
 * @param {Function} preisTestId      `(index, standard) => string` – `data-testid` des Preises
 * @param {Function} zeileNachher     `(tabellenzeile) => node|null` – eine Zeile über
 *   die ganze Breite unter der Tabellenzeile (im Angebot: die aufgeklappte Kalkulation)
 * @param {Function} wochenZusatz     `(tabellenzeile) => node|null` – unter der Lieferzeit
 *   (im Angebot: Transportzeit des Lieferanten und Gesamt-Lieferzeit)
 * @param {Function} lieferantFelder  `(lieferant) => object` – was mit der Wahl eines
 *   Lieferanten zusätzlich in die Preiszeilen geht (im Angebot seine Transportzeiten)
 * @param {object}   hinweisOptionen  an `fehlendHinweis` (`preisName`, `mitLieferant`)
 *
 * Freigabe (Schritt D, optional):
 * @param {object}   auswahl          `{ gewaehlt, onWaehlen, waehlbar, gesperrt }` –
 *   Auswahl-Modus des Freigabe-Dialogs: nur Material und Mengen (ohne
 *   Lieferant, Lieferzeit, „Anbieten“ und Hinweis), jede Zelle mit
 *   `waehlbar(index)` ist eine Schaltfläche (eine je Position, wie ein
 *   Radio) mit dem Preis und darunter klein dem Positionsbetrag (Menge ×
 *   Preis ÷ 1.000); die übrigen sind grau. Die gewählte Zelle (`gewaehlt`,
 *   Stelle in `zeilen`) ist grün hervorgehoben. `gesperrt`: nur anzeigen.
 */

const preisText = (wert) => (hatPreis(wert)
  ? `${Number(wert).toLocaleString('de-DE', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} €`
  : '–');

const wochenText = (min, max) => {
  if (min && max) return `${min}–${max}`;
  if (min) return `ab ${min}`;
  if (max) return `bis ${max}`;
  return '–';
};

/** Zahl aus der Eingabe, Komma und Punkt; leer: `null`. */
export const preisEingabe = (text) => {
  const t = String(text ?? '').trim().replace(/\s/g, '');
  if (!t) return null;
  const normal = /^\d{1,3}(\.\d{3})+(,\d+)?$/.test(t) ? t.replace(/\./g, '').replace(',', '.') : t.replace(',', '.');
  const n = Number(normal);
  return Number.isFinite(n) ? n : null;
};

const formatiert = (wert) => (wert === null || wert === undefined || wert === ''
  ? '' : String(wert).replace('.', ','));

/** Preisfeld mit eigenem Text, damit „12,“ beim Tippen stehen bleibt. */
export const PreisFeld = ({ wert, onWert, fehlt, testId, className = '', placeholder = '–' }) => {
  const [text, setText] = useState(formatiert(wert));
  const [fokus, setFokus] = useState(false);
  useEffect(() => { if (!fokus) setText(formatiert(wert)); }, [wert, fokus]);
  return (
    <Input
      type="text" inputMode="decimal" placeholder={placeholder}
      value={text}
      onFocus={() => setFokus(true)}
      onBlur={() => setFokus(false)}
      onChange={(e) => { setText(e.target.value); onWert(preisEingabe(e.target.value)); }}
      className={`w-full max-w-[6rem] h-8 px-2 text-sm ${fehlt ? 'border-amber-400 bg-amber-50' : ''} ${className}`}
      data-testid={testId}
      data-fehlt={fehlt ? 'true' : undefined}
    />
  );
};

const ganzzahl = (text) => {
  const ziffern = String(text ?? '').replace(/\D/g, '');
  return ziffern === '' ? null : (parseInt(ziffern, 10) || null);
};

/** Positionsbetrag einer Zelle: Menge × Preis je 1.000 ÷ 1.000. */
const betragText = (zeile, preisFeld) => {
  const m = Number(zeile?.quantity) || 0;
  const p = Number(zeile?.[preisFeld]) || 0;
  return `${(m * p / 1000).toLocaleString('de-DE', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} €`;
};

/** Gemeinsame Spaltenbreiten aller Druck-Blöcke einer Position: Material 26 %,
 *  die Mengen teilen sich den Rest, Lieferant 20 %, Wochen 13 %, Anbieten 8 %.
 *  `vorschau` (auch der Auswahl-Modus): nur Material und Mengen. */
const Spalten = ({ mengen, vorschau }) => {
  const je = (vorschau ? 74 : 33) / Math.max(mengen.length, 1);
  return (
    <colgroup>
      <col style={{ width: '26%' }} />
      {mengen.map((m) => <col key={spaltenSchluessel(m)} style={{ width: `${je}%` }} />)}
      {!vorschau && <col style={{ width: '20%' }} />}
      {!vorschau && <col style={{ width: '13%' }} />}
      {!vorschau && <col style={{ width: '8%' }} />}
    </colgroup>
  );
};

/** Bezeichnung einer nicht zugeordneten Zeile: ihr `label`, sonst Material und Menge. */
const ohneZuordnungText = (zeile, resolveProperty) => zeile.label
  || [materialText(zeile, resolveProperty) || 'ohne Material', mengenText(Number(zeile.quantity) || null)].join(', ');

const PreiszeilenTabelle = ({
  position,
  zeilen,
  editing = false,
  suppliers = [],
  resolveProperty = (v) => v,
  onChange = () => {},
  testIdPrefix = 0,
  preisFeld = 'purchase_price_per_1000',
  preisBeschriftung = 'EK',
  vorschau = false,
  zelleZusatz = null,
  zelleKlasse = () => '',
  preisTestId = (index, standard) => standard,
  zeileNachher = null,
  wochenZusatz = null,
  lieferantFelder = () => ({}),
  hinweisOptionen = {},
  auswahl = null,
}) => {
  const liste = useMemo(() => (Array.isArray(zeilen) ? zeilen : []), [zeilen]);
  const { mengen, bloecke } = useMemo(
    () => preiszeilenGruppen(position, liste, { preisFeld }), [position, liste, preisFeld]);
  const [zu, setZu] = useState(() => new Set());

  if (!liste.length || !bloecke.length) return null;

  const druckBloecke = bloecke.filter((bl) => !bl.ohneZuordnung);
  const ohneBlock = bloecke.find((bl) => bl.ohneZuordnung) || null;
  const bearbeiten = editing && !vorschau && !auswahl;
  // Nur Material und Mengen: Vorschau der Verkaufsanfrage und Auswahl der Freigabe.
  const nurMengen = vorschau || Boolean(auswahl);
  const mehrereDrucke = druckBloecke.length > 1;
  const p = testIdPrefix;
  const alleZu = druckBloecke.every((bl) => zu.has(bl.schluessel));
  const entfernen = (indizes) => onChange(liste.filter((_, i) => !indizes.includes(i)));

  const umschalten = (schluessel) => setZu((alt) => {
    const neu = new Set(alt);
    if (neu.has(schluessel)) neu.delete(schluessel); else neu.add(schluessel);
    return neu;
  });

  const setzeFelder = (index, felder) => onChange(liste.map((z, i) => (
    i === index ? { ...z, ...felder } : z)));
  const setzePreis = (index, wert) => setzeFelder(index, { [preisFeld]: wert });

  // „Lieferant und Lieferzeit auf alle übernehmen“: die erste angebotene
  // Tabellenzeile mit Lieferant gibt vor.
  const vorgabe = druckBloecke.flatMap((bl) => bl.zeilen).find((t) => t.angeboten && t.supplier_id) || null;
  const aufAlleUebernehmen = () => {
    if (!vorgabe) return;
    const zusatz = lieferantFelder(suppliers.find((x) => x.id === vorgabe.supplier_id) || null);
    onChange(liste.map((z, i) => (ohneBlock?.zeilen.some((o) => o.index === i) ? z : {
      ...z,
      supplier_id: vorgabe.supplier_id,
      supplier_name: vorgabe.supplier_name,
      delivery_time_min: vorgabe.delivery_time_min,
      delivery_time_max: vorgabe.delivery_time_max,
      ...zusatz,
    })));
  };

  // Laufende Nummer der Tabellenzeile über alle Blöcke (für `data-testid`),
  // unabhängig davon, welche Blöcke eingeklappt sind.
  const versatz = druckBloecke.map((_, b) => druckBloecke.slice(0, b).reduce((n, bl) => n + bl.zeilen.length, 0));

  return (
    <div className="border-t pt-4" data-testid="variants-section">
      {/* Die Angabe „je 1.000 Stück“ steht einmal hier statt unter jeder
          Mengenspalte (seit 2026-11-27) - die Spaltenköpfe sind einzeilig. */}
      <h4 className="font-semibold text-gray-900 mb-3 text-sm" data-testid="preiszeilen-ueberschrift">
        Preise
        {!vorschau && <span className="font-normal text-gray-500"> · {preisBeschriftung} je 1.000 Stück</span>}
      </h4>
      <div className="space-y-3">
        {druckBloecke.map((block, b) => {
          const offen = !zu.has(block.schluessel);
          const hinweis = nurMengen ? null
            : fehlendHinweis(block, liste, resolveProperty, { preisFeld, ...hinweisOptionen });
          return (
            <div key={block.schluessel} className="border rounded-lg overflow-hidden" data-testid={`preiszeilen-block-${p}-${b}`}>
              <button
                type="button"
                onClick={() => umschalten(block.schluessel)}
                className="w-full flex items-center justify-between gap-3 px-3 py-2 bg-gray-50 hover:bg-gray-100 text-left"
                aria-expanded={offen}
                data-testid={`preiszeilen-block-kopf-${p}-${b}`}
              >
                <span className="flex items-center gap-1.5 text-sm font-semibold text-gray-800">
                  {offen ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
                  {mehrereDrucke ? `Druck: ${druckText(block.druck, resolveProperty)}` : 'Material und Mengen'}
                </span>
                <span className="text-xs text-gray-600 bg-white border rounded-full px-2 py-0.5 whitespace-nowrap" data-testid={`preiszeilen-zaehler-${p}-${b}`}>
                  {vorschau
                    ? `${block.zeilen.reduce((n, t) => n + t.indizes.length, 0)} Artikel`
                    : `${block.angeboten} von ${block.gesamt} angeboten · ${block.preise} ${block.preise === 1 ? 'Preis' : 'Preise'}`}
                </span>
              </button>
              {offen && (
                <div className="overflow-x-auto">
                  <table className={`w-full ${auswahl ? '' : 'min-w-[640px]'} table-fixed text-sm border-collapse`}>
                    <Spalten mengen={mengen} vorschau={nurMengen} />
                    <thead>
                      <tr className="bg-white text-left">
                        <th className="px-3 py-2 text-xs font-semibold text-gray-600 border-b">Material</th>
                        {mengen.map((m) => (
                          <th key={spaltenSchluessel(m)} className="px-3 py-2 text-xs font-semibold text-gray-600 border-b">
                            {mengenText(m)}
                          </th>
                        ))}
                        {!nurMengen && <th className="px-3 py-2 text-xs font-semibold text-gray-600 border-b">Lieferant</th>}
                        {!nurMengen && <th className="px-3 py-2 text-xs font-semibold text-gray-600 border-b">Wochen</th>}
                        {!nurMengen && <th className="px-3 py-2 text-xs font-semibold text-gray-600 border-b text-center">Anbieten</th>}
                      </tr>
                    </thead>
                    <tbody>
                      {block.zeilen.map((tz, zi) => {
                        const r = versatz[b] + zi;
                        const aus = !tz.angeboten;
                        const nachher = zeileNachher ? zeileNachher(tz) : null;
                        return (
                          <React.Fragment key={`${block.schluessel}-${tz.indizes[0]}`}>
                          <tr
                            className={`border-b ${aus ? 'bg-gray-50 text-gray-400' : 'hover:bg-gray-50'}`}
                            data-testid={`preiszeile-${p}-${r}`}
                            data-angeboten={aus ? 'false' : 'true'}
                          >
                            <td className="px-3 py-2 break-words">
                              <span className={aus ? '' : 'font-medium text-gray-900'} data-testid={`preiszeile-material-${p}-${r}`}>
                                {materialText(tz.material, resolveProperty) || '–'}
                              </span>
                              {tz.istBasis && <span className="ml-1.5 inline-block whitespace-nowrap align-middle text-[10px] bg-blue-100 text-blue-700 px-1.5 py-0.5 rounded font-medium">Basis</span>}
                            </td>
                            {mengen.map((m) => {
                              const spalte = spaltenSchluessel(m);
                              const index = tz.zellen[spalte];
                              const tid = `preiszeile-ek-${p}-${r}-${spalte}`;
                              if (index === undefined || aus || vorschau) {
                                return <td key={spalte} className="px-3 py-2 text-gray-400" data-testid={tid}>–</td>;
                              }
                              if (auswahl) {
                                const zeile = liste[index];
                                const gewaehlt = auswahl.gewaehlt === index;
                                const atid = `approval-zelle-${p}-${index}`;
                                if (!auswahl.waehlbar(index)) {
                                  return (
                                    <td key={spalte} className="px-3 py-2 text-gray-400" data-testid={atid} data-waehlbar="false">
                                      {preisText(zeile?.[preisFeld])}
                                    </td>
                                  );
                                }
                                return (
                                  <td key={spalte} className={`px-1.5 py-1.5 ${gewaehlt ? 'bg-green-50 ring-1 ring-inset ring-green-400' : ''}`}>
                                    <button
                                      type="button"
                                      role="radio"
                                      aria-checked={gewaehlt}
                                      disabled={auswahl.gesperrt}
                                      onClick={() => !auswahl.gesperrt && auswahl.onWaehlen(index)}
                                      className={`w-full text-left rounded px-1.5 py-1 ${gewaehlt ? 'font-semibold text-green-800' : 'text-gray-900'} ${auswahl.gesperrt ? 'cursor-default' : 'hover:bg-green-50 cursor-pointer'}`}
                                      data-testid={atid}
                                      data-waehlbar="true"
                                      data-gewaehlt={gewaehlt ? 'true' : 'false'}
                                    >
                                      <span className="block">{preisText(zeile?.[preisFeld])}</span>
                                      <span className="block text-[11px] font-normal text-gray-500" data-testid={`approval-betrag-${p}-${index}`}>
                                        {betragText(zeile, preisFeld)}
                                      </span>
                                    </button>
                                  </td>
                                );
                              }
                              const wert = liste[index]?.[preisFeld];
                              const fehlt = !hatPreis(wert);
                              const preisTid = preisTestId(index, tid);
                              return (
                                <td key={spalte} className={`px-3 py-2 ${zelleKlasse(index)}`}>
                                  {bearbeiten ? (
                                    <PreisFeld wert={wert} fehlt={fehlt} testId={preisTid} onWert={(w) => setzePreis(index, w)} />
                                  ) : (
                                    <span className={fehlt ? 'text-amber-700' : ''} data-testid={preisTid}>{preisText(wert)}</span>
                                  )}
                                  {zelleZusatz && zelleZusatz({
                                    index, zeile: liste[index], bearbeiten,
                                    setzeFelder: (felder) => setzeFelder(index, felder),
                                  })}
                                </td>
                              );
                            })}
                            {!nurMengen && (<>
                            <td className="px-3 py-2">
                              {aus ? (
                                <span className="italic" data-testid={`preiszeile-lieferant-${p}-${r}`}>nicht angeboten</span>
                              ) : bearbeiten ? (
                                <select
                                  className={`form-input text-sm w-full min-w-[200px] ${tz.supplier_id ? '' : 'border-amber-400'}`}
                                  value={tz.supplier_id || ''}
                                  onChange={(e) => {
                                    const s = suppliers.find((x) => x.id === e.target.value);
                                    onChange(aufTabellenzeile(liste, tz, {
                                      supplier_id: e.target.value || null, supplier_name: s?.name || null,
                                      ...lieferantFelder(s || null),
                                    }));
                                  }}
                                  data-testid={`preiszeile-lieferant-${p}-${r}`}
                                >
                                  <option value="">--</option>
                                  {suppliers.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                                </select>
                              ) : (
                                <span data-testid={`preiszeile-lieferant-${p}-${r}`}>{tz.supplier_name || '–'}</span>
                              )}
                            </td>
                            <td className="px-3 py-2">
                              {aus ? '–' : bearbeiten ? (
                                <div className="flex items-center gap-1">
                                  <Input type="text" inputMode="numeric" placeholder="von" aria-label="Lieferzeit von (Wochen)"
                                    className="min-w-[2.75rem] flex-1 h-8 px-1.5 text-center text-sm"
                                    value={tz.delivery_time_min ?? ''}
                                    onChange={(e) => onChange(aufTabellenzeile(liste, tz, { delivery_time_min: ganzzahl(e.target.value) }))}
                                    data-testid={`preiszeile-dt-min-${p}-${r}`}
                                  />
                                  <span className="text-gray-400 text-xs">&ndash;</span>
                                  <Input type="text" inputMode="numeric" placeholder="bis" aria-label="Lieferzeit bis (Wochen)"
                                    className="min-w-[2.75rem] flex-1 h-8 px-1.5 text-center text-sm"
                                    value={tz.delivery_time_max ?? ''}
                                    onChange={(e) => onChange(aufTabellenzeile(liste, tz, { delivery_time_max: ganzzahl(e.target.value) }))}
                                    data-testid={`preiszeile-dt-max-${p}-${r}`}
                                  />
                                </div>
                              ) : (
                                <span data-testid={`preiszeile-wochen-${p}-${r}`}>{wochenText(tz.delivery_time_min, tz.delivery_time_max)}</span>
                              )}
                              {!aus && wochenZusatz && wochenZusatz(tz)}
                            </td>
                            <td className="px-3 py-2 text-center">
                              {bearbeiten ? (
                                <input
                                  type="checkbox"
                                  checked={tz.angeboten}
                                  onChange={(e) => onChange(aufTabellenzeile(liste, tz, { is_offered: e.target.checked }))}
                                  data-testid={`preiszeile-anbieten-${p}-${r}`}
                                />
                              ) : (
                                <span data-testid={`preiszeile-anbieten-${p}-${r}`}>{tz.angeboten ? 'Ja' : 'Nein'}</span>
                              )}
                            </td>
                            </>)}
                          </tr>
                          {nachher && (
                            <tr className="border-b">
                              <td colSpan={mengen.length + (nurMengen ? 1 : 4)} className="px-3 py-2">{nachher}</td>
                            </tr>
                          )}
                          </React.Fragment>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
              {offen && hinweis && (
                <p className="px-3 py-2 text-xs text-amber-800 bg-amber-50 border-t border-amber-200" data-testid={`preiszeilen-fehlt-${p}-${b}`}>
                  {hinweis.text}
                </p>
              )}
            </div>
          );
        })}
        {/* Im Auswahl-Modus nicht: nicht zugeordnete Zeilen sind nie wählbar,
            und Lieferant/Lieferzeit zeigt der Freigabe-Dialog nicht. */}
        {ohneBlock && !auswahl && (
          <div className="border border-dashed border-gray-300 rounded-lg overflow-hidden" data-testid={`preiszeilen-ohne-zuordnung-${p}`}>
            <div className="flex items-center justify-between gap-3 px-3 py-2 bg-gray-50">
              <div>
                <p className="text-sm font-semibold text-gray-700">Nicht zugeordnete Preiszeilen</p>
                <p className="text-xs text-gray-500">passen zu keinem Material und Druck der Position und werden nicht angeboten</p>
              </div>
              {bearbeiten && (
                <button type="button" onClick={() => entfernen(ohneBlock.zeilen.map((o) => o.index))}
                  className="text-xs px-2.5 py-1 rounded border border-gray-300 bg-white hover:bg-gray-100 text-gray-700 whitespace-nowrap"
                  data-testid={`preiszeilen-alle-entfernen-${p}`}>
                  Alle entfernen
                </button>
              )}
            </div>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[640px] table-fixed text-sm border-collapse text-gray-500">
                <colgroup>
                  <col style={{ width: '46%' }} /><col style={{ width: '13%' }} />
                  <col style={{ width: '20%' }} /><col style={{ width: '13%' }} /><col style={{ width: '8%' }} />
                </colgroup>
                <thead>
                  <tr className="bg-white text-left">
                    <th className="px-3 py-2 text-xs font-semibold text-gray-600 border-b">Preiszeile</th>
                    <th className="px-3 py-2 text-xs font-semibold text-gray-600 border-b">{preisBeschriftung}</th>
                    <th className="px-3 py-2 text-xs font-semibold text-gray-600 border-b">Lieferant</th>
                    <th className="px-3 py-2 text-xs font-semibold text-gray-600 border-b">Wochen</th>
                    <th className="px-3 py-2 border-b" />
                  </tr>
                </thead>
                <tbody>
                  {ohneBlock.zeilen.map(({ index, zeile }, k) => (
                    <tr key={`ohne-${index}`} className="border-b" data-testid={`preiszeile-ohne-${p}-${k}`}>
                      <td className="px-3 py-2 break-words">{ohneZuordnungText(zeile, resolveProperty)}</td>
                      <td className="px-3 py-2">{preisText(zeile[preisFeld])}</td>
                      <td className="px-3 py-2 break-words">{zeile.supplier_name || '–'}</td>
                      <td className="px-3 py-2">{wochenText(zeile.delivery_time_min, zeile.delivery_time_max)}</td>
                      <td className="px-3 py-2 text-right">
                        {bearbeiten && (
                          <button type="button" onClick={() => entfernen([index])}
                            className="text-xs text-red-600 hover:underline" data-testid={`preiszeile-entfernen-${p}-${k}`}>
                            Entfernen
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
      {bearbeiten && (
        <div className="flex flex-wrap gap-2 mt-3">
          <button
            type="button"
            className="text-xs px-3 py-1.5 rounded border border-gray-300 bg-white hover:bg-gray-50 text-gray-700 disabled:opacity-50"
            onClick={aufAlleUebernehmen}
            disabled={!vorgabe}
            data-testid={`preiszeilen-uebernehmen-${p}`}
          >
            Lieferant und Lieferzeit auf alle übernehmen
          </button>
          {druckBloecke.length > 1 && (
            <button
              type="button"
              className="text-xs px-3 py-1.5 rounded border border-gray-300 bg-white hover:bg-gray-50 text-gray-700"
              onClick={() => setZu(alleZu ? new Set() : new Set(druckBloecke.map((bl) => bl.schluessel)))}
              data-testid={`preiszeilen-einklappen-${p}`}
            >
              {alleZu ? 'Alle Blöcke ausklappen' : 'Alle Blöcke einklappen'}
            </button>
          )}
        </div>
      )}
    </div>
  );
};

export default PreiszeilenTabelle;
