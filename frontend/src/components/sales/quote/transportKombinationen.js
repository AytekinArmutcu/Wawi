/**
 * Gewichtskombinationen für die Transportkalkulation eines Angebots / einer AB.
 *
 * Eine Regel, zwei Aufrufer: der Transport-Dialog (`useTransportCalculator`)
 * und die automatische Kalkulation nach „Einkaufsanfrage → Angebot“
 * (`backend/utils/transport_kombinationen.py`, gespiegelt). Bis 2026-10-07
 * rechnete das Backend eigene Kombinationen: Gewicht in Gramm statt kg (also
 * 1.000-fach zu klein), nur eine Menge je Position, andere Beschriftungen –
 * der Dialog fand die automatisch berechneten Ergebnisse über `titel === label`
 * nie wieder. `tests/test_transport_kombinationen.py` ruft beide Seiten mit
 * denselben Fällen auf.
 *
 * Einziger Import ist `utils/preiszeilen` (selbst ohne Importe); der
 * Spiegeltest lädt beide Dateien in Node (`tests/_node.js_aufrufen`).
 */
import { hauptzeileJeMenge } from '../../../utils/preiszeilen';

// Wie JavaScripts Math.round, auf Cent.
const cent = (x) => Math.round(x * 100) / 100;
const zahl = (v) => parseFloat(v) || 0;

/** Gewicht je 1.000 Stk (kg) aus dem Produktstamm, wenn die Position keines trägt:
 *  zuerst die eigene Variante, dann die erste Variante mit Gewicht, dann das Produkt. */
export function gewichtAusArtikel(item, article) {
  if (item.weight_per_1000 || !article) return item.weight_per_1000;
  const variants = article.variants || [];
  if (item.variant_id) {
    const eigene = variants.find((v) => v.id === item.variant_id);
    if (eigene?.weight_per_1000) return eigene.weight_per_1000;
  }
  const mitGewicht = variants.find((v) => v.weight_per_1000);
  if (mitGewicht) return mitGewicht.weight_per_1000;
  if (article.weight_per_1000) return article.weight_per_1000;
  return item.weight_per_1000;
}

/**
 * Je Position und angebotener Menge eine „virtuelle Position“ mit Gewicht und
 * Warenwert. Mit Preiszeilen gilt je Menge die Zeile der **Hauptauswahl**
 * (`utils/preiszeilen.hauptzeileJeMenge`: nur angebotene, die zur
 * angebotenen Spezifikation passende, sonst die erste angebotene der Menge;
 * seit 2026-11-27, vorher die erste Zeile der Menge).
 */
export function virtuellePositionen(items) {
  const virtual = [];
  (items || []).forEach((item, i) => {
    const posNum = item.position_number || i + 1;
    const name = item.article_name || `Pos. ${posNum}`;
    const wPer1000 = zahl(item.weight_per_1000);

    if (item.variants && item.variants.length > 0) {
      const quantityMap = new Map();
      hauptzeileJeMenge(item).forEach(([, v]) => {
        const qty = zahl(v.quantity);
        if (qty > 0 && !quantityMap.has(qty)) {
          const vk = zahl(v.selected_vk_per_1000);
          quantityMap.set(qty, {
            weight: cent((qty / 1000) * wPer1000),
            value: vk > 0 ? cent(qty * vk / 1000) : 0,
          });
        }
      });
      for (const [qty, data] of quantityMap) {
        virtual.push({ posIndex: i, position: posNum, name, qtyLabel: qty.toLocaleString('de-DE'), weight: data.weight, value: data.value });
      }
      return;
    }
    // Ohne Varianten kommen die Mengen aus den **Staffelmengen**: auch eine
    // variantenlose Position wird in mehreren Mengen angeboten, und der
    // Transport unterscheidet sich je Menge erheblich.
    const vk = zahl(item.price_per_1000);
    const mengen = [];
    [item.quantity, ...(item.staffed_prices || []).map((sp) => sp.quantity)].forEach((raw) => {
      const qty = zahl(raw);
      if (qty > 0 && !mengen.includes(qty)) mengen.push(qty);
    });
    if (mengen.length === 0) {
      virtual.push({ posIndex: i, position: posNum, name, qtyLabel: null, weight: 0, value: cent(zahl(item.total_price)) });
      return;
    }
    mengen.forEach((qty) => {
      // Wert je Menge aus dem VK/1.000; nur bei einer einzigen Menge auf den
      // gespeicherten Positionswert zurückfallen (dort kann ein von Hand
      // gesetzter Betrag stehen).
      const value = vk > 0 ? cent(qty * vk / 1000) : (mengen.length === 1 ? cent(zahl(item.total_price)) : 0);
      virtual.push({ posIndex: i, position: posNum, name, qtyLabel: qty.toLocaleString('de-DE'), weight: cent((qty / 1000) * wPer1000), value });
    });
  });
  return virtual;
}

// Kartesisches Produkt, die erste Liste außen.
const kreuz = (listen) => listen.reduce((acc, curr) => {
  const out = [];
  acc.forEach((a) => curr.forEach((b) => out.push([...a, b])));
  return out;
}, [[]]);

/**
 * Alle Kombinationen: jede Menge jeder Position einzeln, dazu jede Auswahl aus
 * mindestens zwei Positionen mit jeder Mengenkombination. Reihenfolge: „Alle“
 * zuerst, Einzelpositionen zuletzt.
 */
export function kombinationen(items) {
  const valid = virtuellePositionen(items).filter((p) => p.weight > 0 || p.value > 0);
  const gruppen = new Map();
  valid.forEach((vp) => {
    if (!gruppen.has(vp.posIndex)) gruppen.set(vp.posIndex, []);
    gruppen.get(vp.posIndex).push(vp);
  });
  const groups = [...gruppen.values()];
  const combos = [];

  valid.forEach((vp) => {
    const label = vp.qtyLabel ? `Pos. ${vp.position} – ${vp.name} (${vp.qtyLabel} Stk)` : `Pos. ${vp.position} – ${vp.name}`;
    combos.push({ label, positionen: [vp.position], gewicht_kg: vp.weight, wert_eur: vp.value, isAll: false, isSingle: true });
  });

  if (groups.length > 1) {
    for (let mask = 3; mask < (1 << groups.length); mask++) {
      const auswahl = [];
      for (let j = 0; j < groups.length; j++) if (mask & (1 << j)) auswahl.push(j);
      if (auswahl.length < 2) continue;
      const isAll = auswahl.length === groups.length;
      for (const combo of kreuz(auswahl.map((gi) => groups[gi]))) {
        const totalW = combo.reduce((s, vp) => s + vp.weight, 0);
        const totalV = combo.reduce((s, vp) => s + vp.value, 0);
        const parts = combo.map((vp) => (vp.qtyLabel ? `Pos. ${vp.position} (${vp.qtyLabel})` : `Pos. ${vp.position}`));
        const label = isAll ? `Alle: ${parts.join(' + ')}` : parts.join(' + ');
        combos.push({ label, positionen: combo.map((vp) => vp.position), gewicht_kg: cent(totalW), wert_eur: cent(totalV), isAll });
      }
    }
  }

  combos.sort((a, b) => {
    if (a.isAll && !b.isAll) return -1;
    if (!a.isAll && b.isAll) return 1;
    if (a.isSingle && !b.isSingle) return 1;
    if (!a.isSingle && b.isSingle) return -1;
    return a.positionen.length - b.positionen.length || a.gewicht_kg - b.gewicht_kg;
  });
  return combos;
}

// ---------------------------------------------------------------------------
// Frei Haus nach dem Warenwert des Auftrags (seit 2026-11-26)
// ---------------------------------------------------------------------------
// Spiegel von `backend/utils/pricing.py` (`rechnerbetrag`, `stueckzahl`,
// `angebotsmengen`, `frei_haus`, `auftrag_warenwert`, `auftrag_frei_haus`).
// Eine Regel für Liefertext und Zellen des Angebots-PDFs und die berechnete
// Fracht von Angebot, AB und Rechnung (CLAUDE.md §5.6b). Der Spiegeltest
// `backend/tests/test_fracht_nach_summe.py` schickt dieselben Fälle durch
// beide Seiten. Änderungen immer beidseitig.

/** Vorgabe der Frei-Haus-Grenze (`utils/pricing.FREI_HAUS_SCHWELLE`). */
export const FREI_HAUS_VORGABE = 900;

const DEZIMALZAHL = /^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/;

/** Ein Betrag aus dem Transportrechner wie `pp`: alles außer Ziffern, Punkt
 *  und Komma weg, das erste Komma als Dezimalpunkt, dann die führende Zahl.
 *  Nur Zahl und Text werden gelesen, alles andere ist 0. */
export function rechnerBetrag(wert) {
  if (typeof wert === 'number') return Number.isFinite(wert) ? wert : 0;
  if (typeof wert !== 'string' || wert === '') return 0;
  const text = wert.replace(/[^0-9.,]/g, '').replace(',', '.');
  const treffer = text.match(/^[0-9]*\.?[0-9]+/);
  return treffer ? parseFloat(treffer[0]) : 0;
}

/** Eine Stückzahl als ganze Zahl (abgeschnitten); unlesbar 0. */
export function stueckzahl(wert) {
  let zahl;
  if (typeof wert === 'number') zahl = wert;
  else if (typeof wert === 'string' && DEZIMALZAHL.test(wert.trim())) zahl = Number(wert.trim());
  else return 0;
  return Number.isFinite(zahl) ? Math.trunc(zahl) || 0 : 0;
}

const istObjekt = (v) => v !== null && typeof v === 'object' && !Array.isArray(v);

/** Menge, Staffeln und Mengen der Varianten, aufsteigend, ohne Doppelte. */
export function angebotsmengen(pos) {
  const werte = [pos.quantity,
    ...(Array.isArray(pos.staffed_prices) ? pos.staffed_prices : []).filter(istObjekt).map((s) => s.quantity),
    ...(Array.isArray(pos.variants) ? pos.variants : []).filter(istObjekt).map((v) => v.quantity)];
  return [...new Set(werte.map(stueckzahl).filter((m) => m > 0))].sort((a, b) => a - b);
}

/** Die Beschriftung der Einzelkombination einer Position und Menge. */
export function einzelLabelDerMenge(item, index, menge) {
  const pos = item.position_number || index + 1;
  const name = item.article_name || `Pos. ${pos}`;
  const qty = zahl(menge);
  return qty > 0 ? `Pos. ${pos} – ${name} (${qty.toLocaleString('de-DE')} Stk)` : `Pos. ${pos} – ${name}`;
}

const grenzwert = (schwelle) => {
  if (typeof schwelle === 'number') return Number.isFinite(schwelle) ? schwelle : FREI_HAUS_VORGABE;
  if (typeof schwelle === 'string' && DEZIMALZAHL.test(schwelle.trim())) {
    const zahlwert = Number(schwelle.trim());
    return Number.isFinite(zahlwert) ? zahlwert : FREI_HAUS_VORGABE;
  }
  return FREI_HAUS_VORGABE;
};

/** Erreicht ein Warenwert die Frei-Haus-Grenze? */
export function freiHaus(wert, schwelle = FREI_HAUS_VORGABE) {
  return rechnerBetrag(wert) >= grenzwert(schwelle);
}

/**
 * Warenwert des Auftrags für die Frei-Haus-Regel, `null`, wenn er sich nicht
 * bestimmen lässt. Summe über alle nicht abgewählten Positionen; je Position
 * eine Menge – `bestaetigt` (AB): `selected_quantity`, sonst `quantity` (wie
 * `effective_quantity`); im Angebot `selected_quantity` und vor der Freigabe
 * die kleinste angebotene. Wert aus der Einzelkombination des
 * Rechners, sonst VK × Menge (`virtuellePositionen`).
 */
export function auftragWarenwert(items, tcd, { bestaetigt = false } = {}) {
  const kombis = new Map();
  const liste = istObjekt(tcd) && Array.isArray(tcd.combinations) ? tcd.combinations : [];
  liste.filter(istObjekt).forEach((k) => kombis.set(k.label, k));
  const positionen = (Array.isArray(items) ? items : []).map((p) => (istObjekt(p) ? p : {}));
  const bereinigt = positionen.map((p) => ({
    ...p,
    variants: (Array.isArray(p.variants) ? p.variants : []).filter(istObjekt),
    staffed_prices: (Array.isArray(p.staffed_prices) ? p.staffed_prices : []).filter(istObjekt),
  }));
  const berechnet = new Map();
  virtuellePositionen(bereinigt).forEach((vp) => berechnet.set(`${vp.posIndex}|${vp.qtyLabel}`, vp.value));
  let summe = 0;
  let gezaehlt = 0;
  for (let index = 0; index < bereinigt.length; index += 1) {
    const pos = bereinigt[index];
    if (Object.keys(positionen[index]).length === 0 || pos.approved === false) continue;
    let menge;
    if (bestaetigt) {
      menge = stueckzahl(pos.selected_quantity) || stueckzahl(pos.quantity);
    } else {
      menge = stueckzahl(pos.selected_quantity);
      if (menge <= 0) {
        const mengen = angebotsmengen(pos);
        menge = mengen.length ? mengen[0] : 0;
      }
    }
    if (menge <= 0) return null;
    const label = einzelLabelDerMenge(pos, index, menge);
    const wert = kombis.has(label)
      ? rechnerBetrag(kombis.get(label).wert_eur)
      : rechnerBetrag(berechnet.get(`${index}|${menge.toLocaleString('de-DE')}`));
    if (wert <= 0) return null;
    summe += wert;
    gezaehlt += 1;
  }
  return gezaehlt ? summe : null;
}

/** Erreicht der Warenwert des Auftrags die Frei-Haus-Grenze? */
export function auftragFreiHaus(items, tcd, schwelle = FREI_HAUS_VORGABE, { bestaetigt = false } = {}) {
  const wert = auftragWarenwert(items, tcd, { bestaetigt });
  return wert !== null && freiHaus(wert, schwelle);
}
