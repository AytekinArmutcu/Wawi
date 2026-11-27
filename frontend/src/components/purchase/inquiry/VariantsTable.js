/**
 * Preiszeilen („Artikel“) einer Position aus Material × Druck × Menge.
 *
 * Seit 2026-11-27 (Preis je Kombination, Schritt B) entstehen sie an genau
 * einer Stelle: `shared/preiszeilenErzeugen.preiszeilenDerPosition`. Die
 * frühere Tabelle dieser Datei ist durch die gemeinsame Maske
 * `shared/PreiszeilenTabelle` ersetzt; hier bleiben nur die Namen, unter
 * denen Angebotsformular (`useQuoteForm`), Verkaufsanfrage-Vorschau und
 * Tests die Erzeugung aufrufen.
 */
import { preiszeilenDerPosition, variantenLabel } from '../../shared/preiszeilenErzeugen';

export { variantenLabel };

/**
 * Die Preiszeilen einer Position, mit `existingVariants` als Bestand: dort
 * vorhandene Zeilen werden wiedererkannt und behalten EK, Lieferant,
 * Lieferzeit, VK, Kalkulation, `is_offered` und `id`. Eine einzelne
 * Kombination mit höchstens einer Menge hat keine Zeilen (`[]`). Zeilen ohne
 * passende Kombination fallen hier weg: der Bestand des Angebotsformulars ist
 * ein Cache aller je gesehenen Zeilen, keine gespeicherte Liste.
 */
export const generateVariants = (item, resolveProperty, existingVariants = []) => (
  preiszeilenDerPosition(item, existingVariants, resolveProperty, { nurMitAuswahl: true, nichtZugeordnete: false })
);

export default generateVariants;
