/**
 * Welche Kunden in einer Auswahl stehen (AUDIT.md #95).
 *
 * Ein **inaktiver** Kunde ist gesperrt: keine neuen Belege, keine Mails – das
 * prüft der Server und antwortet mit 409. Die Auswahlfelder blenden ihn
 * deshalb aus, statt ihn anzubieten und dann abzulehnen.
 *
 * Die Kundenauswahl (`GET /customers/lookup`, seit 2026-11-24) bleibt
 * vollständig und führt inaktive Kunden mit `is_active: false` mit; erst hier
 * fallen sie heraus.
 *
 * Ein bereits **gewählter** Kunde bleibt sichtbar, auch wenn er inzwischen
 * inaktiv ist – sonst verlöre ein bestehender Beleg beim Bearbeiten stumm
 * seinen Kunden.
 */
export const waehlbareKunden = (kunden, gewaehlt = null) =>
  (kunden || []).filter((k) => k.is_active !== false || (gewaehlt && k.id === gewaehlt));

/**
 * Der Anzeigename eines Kunden – die eine Stelle dafür (CLAUDE.md §5.1a).
 *
 * Die Kundenauswahl liefert ihn fertig als `name` (Server:
 * `utils/format.kunden_anzeige`). Ein voller Kundensatz hat kein Feld `name`
 * und kein `company_name`: dort gilt Firma, sonst Vor- und Nachname.
 */
export const kundenName = (k) => {
  if (!k) return '';
  return k.name
    || k.company
    || [k.first_name, k.last_name].filter(Boolean).join(' ').trim();
};

/**
 * Ob ein Kunde zum Suchbegriff passt: Name, Firma, Person, Kundennummer,
 * Ort und PLZ (seit 2026-11-24 in der Auswahl vorhanden). Ein leerer Begriff
 * passt immer.
 */
export const kundeTrifft = (k, begriff) => {
  const nadel = String(begriff || '').trim().toLowerCase();
  if (!nadel) return true;
  return [kundenName(k), k?.company, k?.first_name, k?.last_name,
    k?.customer_number, k?.city, k?.postal_code]
    .some((wert) => String(wert || '').toLowerCase().includes(nadel));
};

/**
 * Den vollen Kundensatz für **einen** Kunden laden (`GET /customers/{id}`).
 *
 * Die Auswahl trägt bewusst keine Adressen und Ansprechpartner; wer sie nach
 * der Wahl braucht (Mailadressen, USt-ID, Lieferadresse), lädt nur diesen
 * einen Kunden. Ohne ID gibt es `null`; ein Fehler geht an den Aufrufer, der
 * ihn meldet (`utils/ladefehler`).
 */
export const ladeKunde = async (apiClient, id) => {
  if (!id) return null;
  const { data } = await apiClient.get(`/customers/${id}`);
  return data || null;
};
