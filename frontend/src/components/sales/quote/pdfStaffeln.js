/**
 * Stückzahlen, die im Angebots-PDF ohne Preis erscheinen würden – dort steht
 * dann ein Strich (CLAUDE.md §5.5i). Nur für den Hinweis an der Position auf
 * der Angebots-Detailseite; das PDF selbst rechnet im Server
 * (`pdf_service._angebot_materialien`, `_staffelpreis`, `_variantenpreis`),
 * die Regel steht dort.
 *
 * **Preis je Kombination** (seit 2026-11-27): Trägt eine Preiszeile ihre volle
 * Identität (`key_version` 2), baut `angebotsTabelle` – Spiegel von
 * `backend/utils/angebotstabelle.py`, Spiegeltest
 * `tests/test_angebot_pdf_druckbloecke.py` – die Tabelle aus den
 * **angebotenen** Zeilen: bei mehreren Drucken ein Block je Druck, darin je
 * Material eine Preiszeile; die Einträge tragen dann `druck`. Ohne solche
 * Zeilen (Altbestand) gilt die Regel unten unverändert.
 *
 * - Spalten sind Menge, Staffeln und die Mengen der Varianten.
 * - Trägt eine Variante einen VK, hat ihr Material (Material + Stärke +
 *   Verbund) eine eigene Preiszeile mit den VK der Varianten je Menge; das
 *   Hauptmaterial steht dann immer mit Zeile, ohne eigenen VK aus Staffeln
 *   und Basispreis.
 * - Sonst eine Zeile aus den Staffelpreisen, für die Basismenge der Preis
 *   der Position (Verkaufspreis vor `price_per_1000`).
 *
 * Liefert `[{ menge, material, druck }]`; `material` nur bei einer
 * Materialzeile, `druck` nur bei mehreren Drucken.
 */

import {
  angeboteneZeilen, druckSchluessel, kombiDerZeile, kombinationen, materialSchluessel,
  optikSchluessel, volleIdentitaet, zeilen as zeilenDer,
} from '../../../utils/preiszeilen';
import { druckText } from '../../shared/preiszeilenErzeugen';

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

// Material + Stärke + Verbund: eine Regel für PDF, Hinweis und die Auswahl
// der freigegebenen Zeile (`utils/preiszeilen`, seit 2026-11-27).
export { materialSchluessel };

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

// VK einer Zeile wie `float()` im Server, ohne Wahrheitswerte; nicht über 0: 0.
const vkDer = (zeile) => {
  const n = typeof zeile?.selected_vk_per_1000 === 'boolean' ? null : zahl(zeile?.selected_vk_per_1000);
  return n !== null && n > 0 ? n : 0;
};

const MATERIALFELDER = ['material', 'material_thickness', 'material_look', 'compound_materials'];
const DRUCKFELDER = ['print_sides', 'color_count', 'print_motif'];
const felder = (quelle, liste) => Object.fromEntries(liste.map((f) => [f, quelle[f] ?? null]));

/**
 * Die Preistabelle der Position im Angebots-PDF – Spiegel von
 * `utils/angebotstabelle.angebotstabelle` (Regel dort). `null` für
 * Altbestand (keine Zeile mit `key_version` 2).
 *
 * @returns {{ mengen: number[], materialien: object[], mit_optik: boolean,
 *   drucke: object[], zellen: Array<[number, number, number[]]> } | null}
 */
export const angebotsTabelle = (item = {}) => {
  if (!item || typeof item !== 'object') return null;
  if (!zeilenDer(item).some(volleIdentitaet)) return null;
  const kombis = kombinationen(item);
  const angeboten = angeboteneZeilen(item);
  const jeKombi = kombis.map(() => []);
  angeboten.forEach((zeile) => {
    const k = kombiDerZeile(zeile, kombis);
    if (k >= 0) jeKombi[k].push(zeile);
  });

  const materialien = [];
  const materialStelle = new Map();
  const drucke = [];
  const druckStelle = new Map();
  const paare = [];
  kombis.forEach((kombi, k) => {
    if (!jeKombi[k].length) return;
    const ms = JSON.stringify([materialSchluessel(kombi), optikSchluessel(kombi)]);
    if (!materialStelle.has(ms)) {
      materialStelle.set(ms, materialien.length);
      materialien.push({ ...felder(kombi, MATERIALFELDER), haupt: !!kombi.ist_hauptmaterial, mit_vk: false });
    }
    const ds = druckSchluessel(kombi);
    if (!druckStelle.has(ds)) {
      druckStelle.set(ds, drucke.length);
      drucke.push({ ...felder(kombi, DRUCKFELDER), haupt: !!kombi.ist_hauptdruck });
    }
    paare.push([druckStelle.get(ds), materialStelle.get(ms), k]);
    if (jeKombi[k].some((z) => vkDer(z) > 0)) materialien[materialStelle.get(ms)].mit_vk = true;
  });

  const mengen = angebotsMengen({ ...item, variants: angeboten });
  const zellen = paare
    .sort((a, b) => a[0] - b[0] || a[1] - b[1])
    .map(([d, m, k]) => [m, d, mengen.map((menge) => {
      const treffer = jeKombi[k].find((z) => ganzzahl(z.quantity) === menge && vkDer(z) > 0);
      return treffer ? vkDer(treffer) : 0;
    })]);
  const namen = materialien.map(materialSchluessel);
  return { mengen, materialien, mit_optik: new Set(namen).size < namen.length, drucke, zellen };
};

/** Die fehlenden Preise nach `angebotsTabelle` (Aufbau wie `pdf_service._angebotsblock_tabelle`). */
const ohnePreisNachTabelle = (item, tabelle, resolveMaterial, resolveProperty) => {
  const { mengen, materialien, drucke, zellen, mit_optik: mitOptik } = tabelle;
  const name = (mat) => {
    const basis = materialText(mat, resolveMaterial);
    const optik = mitOptik && mat.material_look ? resolveProperty(mat.material_look, 'material_look') : '';
    return [basis, optik].filter(Boolean).join(', ') || null;
  };
  const fehlend = [];
  if (drucke.length > 1) {
    zellen.forEach(([m, d, preise]) => preise.forEach((preis, i) => {
      if (!(preis > 0)) {
        fehlend.push({ menge: mengen[i], material: name(materialien[m]),
          druck: druckText(drucke[d], resolveProperty) });
      }
    }));
    return fehlend;
  }
  if (!materialien.some((mat) => mat.mit_vk)) {
    return mengen.filter((m) => !(staffelPreis(item, m) > 0)).map((menge) => ({ menge, material: null }));
  }
  materialien.forEach((mat, m) => {
    if (!mat.haupt && !mat.mit_vk) return;
    const eintrag = zellen.find(([mm]) => mm === m);
    mengen.forEach((menge, i) => {
      const preis = mat.mit_vk ? (eintrag ? eintrag[2][i] : 0) : staffelPreis(item, menge);
      if (!(preis > 0)) fehlend.push({ menge, material: name(mat) });
    });
  });
  return fehlend;
};

export const staffelnOhnePreis = (item = {}, resolveMaterial = (v) => v, resolveProperty = (v) => v) => {
  const tabelle = angebotsTabelle(item);
  if (tabelle && tabelle.materialien.length) {
    return ohnePreisNachTabelle(item, tabelle, resolveMaterial, resolveProperty);
  }
  // Nur angebotene Zeilen, wie das PDF (Altbestand: alle).
  const varianten = angeboteneZeilen(item);
  const mengen = angebotsMengen({ ...item, variants: varianten });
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
