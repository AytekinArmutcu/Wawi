/**
 * Welche Kunden in einer Auswahl stehen (AUDIT.md #95).
 *
 * Ein **inaktiver** Kunde ist gesperrt: keine neuen Belege, keine Mails – das
 * prüft der Server und antwortet mit 409. Die Auswahlfelder blenden ihn
 * deshalb aus, statt ihn anzubieten und dann abzulehnen.
 *
 * Die Kundenliste selbst (`GET /customers`) bleibt vollständig: mehrere Seiten
 * lösen darüber die Namen alter Belege auf, und dort stünde sonst „Unbekannt“.
 *
 * Ein bereits **gewählter** Kunde bleibt sichtbar, auch wenn er inzwischen
 * inaktiv ist – sonst verlöre ein bestehender Beleg beim Bearbeiten stumm
 * seinen Kunden.
 */
export const waehlbareKunden = (kunden, gewaehlt = null) =>
  (kunden || []).filter((k) => k.is_active !== false || (gewaehlt && k.id === gewaehlt));
