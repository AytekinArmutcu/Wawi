/**
 * Ansprechpartner: Anzeigename und Funktions-Bezeichnung.
 *
 * Ein `ContactPerson` (`backend/models/common.py`) hat **kein** Feld `name` und
 * keine `role` — er hat `first_name`, `last_name` und `function` (Enum
 * `ContactFunction`). Wer `c.name` liest, bekommt für jeden Kontakt nichts;
 * genau das war bis 2026-08-17 in `SupplierInfoCard` der Fall.
 *
 * Die deutschen Bezeichnungen lagen dreifach im Projekt (als Konstante in
 * `CustomerContactsSection`, hartcodiert als `<option>`-Liste in
 * `SupplierDetailPage`, und gar nicht in der Anzeige — dort erschien der rohe
 * englische Enum-Wert). Sie stehen jetzt nur noch hier.
 */

export const CONTACT_FUNCTIONS = [
  { value: 'buyer', label: 'Einkäufer' },
  { value: 'managing_director', label: 'Geschäftsführer' },
  { value: 'department_head', label: 'Abteilungsleiter' },
  { value: 'assistant', label: 'Assistent' },
  { value: 'sales_rep', label: 'Vertriebsmitarbeiter' },
  { value: 'technical', label: 'Techniker' },
  { value: 'accounting', label: 'Buchhaltung' },
  { value: 'other', label: 'Sonstiges' },
];

/** „Vorname Nachname"; leer, wenn beides fehlt (dann besser nichts zeigen). */
export const contactName = (contact) =>
  `${contact?.first_name || ''} ${contact?.last_name || ''}`.trim();

/**
 * Deutsche Bezeichnung einer Kontakt-Funktion.
 *
 * Unbekannte Werte werden **nicht** verschluckt, sondern lesbar gemacht
 * (`sales_rep` → `sales rep`): ein neuer Enum-Wert soll auffallen, nicht
 * unsichtbar werden.
 */
export const contactFunctionLabel = (value) => {
  if (!value) return '';
  const known = CONTACT_FUNCTIONS.find((f) => f.value === value);
  return known ? known.label : String(value).replace(/_/g, ' ');
};
