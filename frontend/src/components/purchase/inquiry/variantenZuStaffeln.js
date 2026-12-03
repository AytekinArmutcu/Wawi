import { gleicheZeilen, preiszeilenDerPosition, staffelMengen } from '../../shared/preiszeilenErzeugen';

/**
 * Gleicht die Preiszeilen (`item.variants`) einer Einkaufsposition an ihre
 * Spezifikation an – beim Speichern (Detailseite und Neuanlage).
 *
 * Bis 2026-10-13 blieben nach einer Änderung der Staffeln die alten Zeilen
 * stehen; bis 2026-11-27 folgten sie nur den Mengen: eine neue Material- oder
 * Druck-Alternative bekam keine Zeile, eine entfernte behielt ihre, Zeilen
 * ohne Menge wurden gelöscht. Seitdem gilt der volle Abgleich aus
 * `shared/preiszeilenErzeugen.preiszeilenDerPosition` (Material × Druck ×
 * Menge, Regeln dort):
 * - gestrichene Mengen und entfernte Alternativen nehmen ihre Zeilen mit;
 * - neue Mengen und Alternativen bekommen Zeilen **ohne** Preis – neue Mengen
 *   einer Kombination mit Lieferant, Lieferzeit und „Anbieten“ der
 *   vorhandenen Zeilen;
 * - eine Position ohne Menge behält je Kombination eine Zeile ohne Menge;
 * - behaltene Zeilen bleiben samt Preisen, Kalkulation und `id` und tragen
 *   danach ihre volle Identität (`key_version` 2).
 *
 * Ohne Zeilen entstehen hier keine (die Anzeige erzeugt sie bei Bedarf
 * selbst, gespeichert werden sie mit der ersten Eingabe in der Maske). Passt
 * alles, kommt die Position unverändert zurück (dasselbe Objekt).
 */

export { staffelMengen };

export function variantenZuStaffeln(position, resolveProperty = (v) => v) {
  const vorhanden = position?.variants || [];
  if (vorhanden.length === 0) return position;
  const variants = preiszeilenDerPosition(position, vorhanden, resolveProperty);
  if (gleicheZeilen(variants, vorhanden)) return position;
  return { ...position, variants };
}

export default variantenZuStaffeln;
