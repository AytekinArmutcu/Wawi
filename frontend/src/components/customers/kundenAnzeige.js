/**
 * Anzeige einer Zeile der Kundenliste (seit 2026-11-24).
 *
 * Ein Kunde hat kein Feld `name`, `city`, `email` oder `phone` (CLAUDE.md
 * §5.1a). Die Karten der alten Liste lasen genau diese Felder und zeigten
 * deshalb nie Ort, Telefon oder Mail. Firma bzw. Vor-/Nachname stehen am
 * Kunden, PLZ und Ort in `billing_address`.
 */
import { zahl } from '../shared/useSeitenListe';

/** Kunden je Seite. */
export const SEITENGROESSE = 50;

const text = (wert) => (typeof wert === 'string' ? wert.trim() : '');

/** `{ haupt, neben }`: Firma fett, die Person darunter - ohne Firma die Person. */
export const nameZeilen = (kunde) => {
  const firma = text(kunde?.company);
  const person = [text(kunde?.first_name), text(kunde?.last_name)].filter(Boolean).join(' ');
  if (firma) return { haupt: firma, neben: person || null };
  return { haupt: person, neben: null };
};

/** „PLZ Ort“ aus der Rechnungsanschrift, sonst „–“. */
export const kundenOrt = (kunde) => {
  const anschrift = kunde?.billing_address || {};
  return [text(anschrift.postal_code), text(anschrift.city)].filter(Boolean).join(' ') || '–';
};

/** Ganze Zahl mit Tausenderpunkt: 2214 → „2.214“ (gemeinsam mit der Produktliste). */
export { zahl };

/** „2.214 Kunden“ ohne Suche, „37 Treffer“ mit. */
export const trefferText = (gesamt, mitSuche) => {
  if (mitSuche) return `${zahl(gesamt)} Treffer`;
  return `${zahl(gesamt)} ${gesamt === 1 ? 'Kunde' : 'Kunden'}`;
};
