/**
 * Gewichtskombinationen für die Transportkalkulation eines Angebots / einer AB.
 *
 * Eine Regel, zwei Aufrufer: der Transport-Dialog (`useTransportCalculator`)
 * und die automatische Kalkulation nach „Einkaufsanfrage → Angebot“
 * (`backend/services/transport_kombinationen.py`, gespiegelt). Bis 2026-10-07
 * rechnete das Backend eigene Kombinationen: Gewicht in Gramm statt kg (also
 * 1.000-fach zu klein), nur eine Menge je Position, andere Beschriftungen –
 * der Dialog fand die automatisch berechneten Ergebnisse über `titel === label`
 * nie wieder. `tests/test_transport_kombinationen.py` ruft beide Seiten mit
 * denselben Fällen auf.
 *
 * Ohne Importe: der Spiegeltest lädt genau diese Datei in Node.
 */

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

/** Je Position und angebotener Menge eine „virtuelle Position“ mit Gewicht und Warenwert. */
export function virtuellePositionen(items) {
  const virtual = [];
  (items || []).forEach((item, i) => {
    const posNum = item.position_number || i + 1;
    const name = item.article_name || `Pos. ${posNum}`;
    const wPer1000 = zahl(item.weight_per_1000);

    if (item.variants && item.variants.length > 0) {
      const quantityMap = new Map();
      item.variants.forEach((v) => {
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
