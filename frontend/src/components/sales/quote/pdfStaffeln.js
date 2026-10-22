/**
 * Stückzahlen, die im Angebots-PDF ohne Preis erscheinen würden – dort steht
 * dann ein Strich (CLAUDE.md §5.5i). Nur für den Hinweis an der Position auf
 * der Angebots-Detailseite; das PDF selbst rechnet im Server
 * (`pdf_service._angebot_materialien`, `_staffelpreis`, `_variantenpreis`),
 * die Regel steht dort.
 *
 * - Spalten sind Menge, Staffeln und die Mengen der Varianten.
 * - Trägt eine Variante einen VK, hat ihr Material (Material + Stärke +
 *   Verbund) eine eigene Preiszeile mit den VK der Varianten je Menge; das
 *   Hauptmaterial steht dann immer mit Zeile, ohne eigenen VK aus Staffeln
 *   und Basispreis.
 * - Sonst eine Zeile aus den Staffelpreisen, für die Basismenge der Preis
 *   der Position (Verkaufspreis vor `price_per_1000`).
 *
 * Liefert `[{ menge, material }]`; `material` nur bei einer Materialzeile.
 */

// Wie `float()` im Server: Zahl oder Ziffern als Text, sonst keine Zahl.
const zahl = (wert) => {
  let n = NaN;
  if (typeof wert === 'number') n = wert;
  else if (typeof wert === 'string' && wert.trim() !== '') n = Number(wert.trim());
  return Number.isFinite(n) ? n : null;
};

const ganzzahl = (wert) => {
  const n = zahl(wert);
  return n == null ? 0 : Math.trunc(n);
};

const dicke = (wert) => {
  const n = zahl(wert);
  if (n != null) return n || null;
  return wert == null ? null : (String(wert).trim() || null);
};

export const materialSchluessel = (quelle = {}) => JSON.stringify([
  String(quelle.material || '').trim().toLowerCase(),
  dicke(quelle.material_thickness),
  (quelle.compound_materials || [])
    .filter((v) => v && v.material && v.thickness)
    .map((v) => [String(v.material).trim().toLowerCase(), dicke(v.thickness)]),
]);

export const angebotsMengen = (item = {}) => {
  const werte = [item.quantity,
    ...(item.staffed_prices || []).map((s) => s?.quantity),
    ...(item.variants || []).map((v) => v?.quantity)];
  return [...new Set(werte.map(ganzzahl).filter((m) => m > 0))].sort((a, b) => a - b);
};

const basisPreis = (item) => {
  for (const feld of ['sales_price_per_1000', 'price_per_1000']) {
    const p = zahl(item[feld]);
    if (p) return p;
  }
  const menge = zahl(item.selected_quantity) || zahl(item.quantity);
  const gesamt = zahl(item.total_price);
  return menge && gesamt ? (gesamt / menge) * 1000 : 0;
};

const staffelPreis = (item, menge) => {
  const staffel = (item.staffed_prices || [])
    .find((s) => s && ganzzahl(s.quantity) === menge && (zahl(s.price_per_1000) || 0) > 0);
  if (staffel) return zahl(staffel.price_per_1000);
  return menge && menge === ganzzahl(item.quantity) ? basisPreis(item) : 0;
};

const materialText = (quelle, resolve) => {
  const name = (wert) => (wert ? (resolve(wert) || String(wert).toUpperCase()) : '');
  let text = quelle.material ? name(quelle.material) : '';
  if (text && quelle.material_thickness) text += ` ${quelle.material_thickness} µ`;
  (quelle.compound_materials || []).forEach((v) => {
    if (v && v.material && v.thickness) text += ` + ${name(v.material)} ${v.thickness} µ`;
  });
  return text.trim();
};

export const staffelnOhnePreis = (item = {}, resolveMaterial = (v) => v) => {
  const mengen = angebotsMengen(item);
  const varianten = (item.variants || []).filter(Boolean);
  const mitVk = new Set(varianten
    .filter((v) => (zahl(v.selected_vk_per_1000) || 0) > 0)
    .map(materialSchluessel));

  if (mitVk.size === 0) {
    return mengen.filter((m) => !(staffelPreis(item, m) > 0)).map((menge) => ({ menge, material: null }));
  }

  // Die Zeilen in der Reihenfolge des PDFs: Hauptmaterial, Alternativen mit
  // VK, Materialien nur aus den Varianten.
  const zeilen = [];
  const gezeigt = new Set();
  const zeile = (quelle) => {
    const k = materialSchluessel(quelle);
    if (gezeigt.has(k)) return;
    gezeigt.add(k);
    zeilen.push({ k, text: materialText(quelle, resolveMaterial), mitVk: mitVk.has(k) });
  };
  zeile(item);
  [...(item.material_alternatives || []), ...varianten]
    .filter((q) => q && mitVk.has(materialSchluessel(q)))
    .forEach(zeile);

  const fehlend = [];
  zeilen.forEach(({ k, text, mitVk: eigenerVk }) => {
    mengen.forEach((m) => {
      const preis = eigenerVk
        ? (varianten.find((v) => materialSchluessel(v) === k && ganzzahl(v.quantity) === m
            && (zahl(v.selected_vk_per_1000) || 0) > 0) ? 1 : 0)
        : staffelPreis(item, m);
      if (!(preis > 0)) fehlend.push({ menge: m, material: text || null });
    });
  });
  return fehlend;
};
