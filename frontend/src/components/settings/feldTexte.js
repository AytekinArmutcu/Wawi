// Übersetzter Feldname, Einheit und „Bezeichnung in der Mail zeigen“ eines
// Template-Felds (seit 2026-12-04).
//
// `translations` ist der Feldname je Sprache (EN/TR), wie bei den Optionen;
// `unit` die Einheit eines Zahlenfelds („Stück“), `unit_translations` ihre
// Übersetzung. Gelesen wird beides im Backend (`template_renderer.field_label`,
// `field_unit`) für Mail und PDF, die Einheit auch in der App
// (`shared/templateValueFormat`).
//
// `show_label_in_mail`: steht der Feldname in der Mail der Einkaufsanfrage vor
// dem Wert („Karton: 500 Stück“) oder nur der Wert? Vorgabe an. Ein
// Ja/Nein-Feld zeigt ihn immer – „Ja“ allein sagt dem Lieferanten nichts
// (`template_renderer.name_in_der_mail`). Auf den PDFs steht der Name immer.
//
// Eine Stelle für den Formular-Entwurf und jeden Payload: Feld anlegen,
// ändern, duplizieren, aus der Bibliothek übernehmen. Fehlte hier ein Weg,
// verlöre das Feld dort still seine Übersetzung.

export const SPRACHEN = [
  { code: 'en', kurz: 'EN', name: 'Englisch' },
  { code: 'tr', kurz: 'TR', name: 'Türkisch' },
];

const texte = (wert) => {
  const aus = {};
  Object.entries(wert && typeof wert === 'object' ? wert : {}).forEach(([sprache, text]) => {
    if (typeof text === 'string' && text.trim()) aus[sprache] = text.trim();
  });
  return aus;
};

/** Zeigt das Feld seinen Namen in der Mail? Ein Ja/Nein-Feld immer. */
export const nameInDerMail = (feld) => feld?.type === 'toggle' || feld?.show_label_in_mail !== false;

/** Die Angaben eines Felds für den Formular-Entwurf (Einheit nie `null`). */
export const feldTexte = (feld) => ({
  translations: { ...(feld?.translations || {}) },
  unit: feld?.unit || '',
  unit_translations: { ...(feld?.unit_translations || {}) },
  // Altbestand ohne das Feld (oder mit null): der Name steht da.
  show_label_in_mail: feld?.show_label_in_mail !== false,
});

/**
 * Die drei Angaben für den API-Payload: außen bereinigt, leere Übersetzungen
 * fallen weg. Eine Einheit hat nur ein Zahlenfeld – bei jedem anderen Typ geht
 * sie leer hinaus (der Server prüft dasselbe).
 */
export const feldTextePayload = (feld) => {
  const zahl = feld?.type === 'number';
  const einheit = zahl && typeof feld?.unit === 'string' ? feld.unit.trim() : '';
  return {
    translations: texte(feld?.translations),
    unit: einheit || null,
    unit_translations: einheit ? texte(feld?.unit_translations) : {},
    show_label_in_mail: nameInDerMail(feld),
  };
};
