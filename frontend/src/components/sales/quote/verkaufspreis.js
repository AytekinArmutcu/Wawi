/**
 * Fehlt einer Angebotsposition der Verkaufspreis? (seit 2026-11-26)
 *
 * Gespiegelt aus `backend/utils/pricing.ohne_verkaufspreis` – der Server
 * entscheidet (Freigabe, Versand und AB antworten mit 409), die Oberfläche
 * zeigt es nur vorher an. `backend/tests/test_angebot_ohne_vk_gesperrt.py`
 * vergleicht beide Seiten über Node.
 *
 * - Nach der Freigabe (`selected_quantity`) bei Varianten: die gewählte
 *   Variante braucht einen VK, auch wenn eine andere Staffel einen hat.
 * - Sonst: kein VK der Basis-Variante, kein `sales_price_per_1000`, kein
 *   `price_per_1000` (und kein aus `total_price` rückrechenbarer) und keine
 *   Variante mit VK.
 * - Abgewählte Positionen zählen nicht. Lagerware zählt wie jede Position
 *   (seit 2026-11-26): ihr Festpreis steht in `price_per_1000`.
 *
 * Welche Zeile gilt, entscheidet `utils/preiszeilen.gewaehlteZeile` (seit
 * 2026-11-27); der Spiegeltest lädt die Datei samt diesem einen Import
 * (`tests/_node.js_aufrufen` bündelt relative Importe ohne eigene Pakete).
 */

import { gewaehlteZeile } from '../../../utils/preiszeilen';

// Wie Pythons `float(wert or 0)` mit Rückfall 0.
const zahl = (wert) => {
  const n = Number(wert || 0);
  return Number.isFinite(n) ? n : 0;
};

const vk = (variante) => zahl(variante?.selected_vk_per_1000);

/** Wie `utils/pricing.selected_variant` (= `utils/preiszeilen.gewaehlte_zeile`). */
export function gewaehlteVariante(item) {
  return gewaehlteZeile(item);
}

// Wie `utils/pricing.effective_quantity`.
const freigegebeneMenge = (item) => {
  const sel = item.selected_quantity;
  if (sel !== null && sel !== undefined && sel !== '' && Number.isFinite(Number(sel))) {
    return Math.trunc(Number(sel));
  }
  return Math.trunc(zahl(item.quantity));
};

/** Wie `utils/pricing.approved_price_per_1000`. */
export function verkaufspreisJe1000(item) {
  const variante = gewaehlteVariante(item);
  if (variante && vk(variante)) return vk(variante);
  for (const feld of ['sales_price_per_1000', 'price_per_1000']) {
    if (zahl(item[feld])) return zahl(item[feld]);
  }
  const basis = freigegebeneMenge(item);
  const gespeichert = zahl(item.total_price);
  if (basis && gespeichert) return Math.round((gespeichert / basis) * 1000 * 10000) / 10000;
  return 0;
}

export function ohneVerkaufspreis(item) {
  if (!item || typeof item !== 'object' || item.approved === false) return false;
  const varianten = (item.variants || []).filter((v) => v && typeof v === 'object');
  const sel = item.selected_quantity;
  if (varianten.length && sel !== null && sel !== undefined && sel !== '') {
    return !(vk(gewaehlteVariante(item)) > 0);
  }
  if (verkaufspreisJe1000(item) > 0) return false;
  return !varianten.some((v) => vk(v) > 0);
}
