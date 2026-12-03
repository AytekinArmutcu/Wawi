import React, { useRef } from 'react';
import { Textarea } from '../../ui/textarea';

/**
 * Eingabe für eigenes Signatur-HTML (CLAUDE.md §5.9c, „Eigenes HTML“) –
 * gemeinsam für die Abteilungssignaturen und das Profil.
 *
 * Das HTML wird hier **nie** gerendert: bereinigt und angezeigt wird es nur
 * vom Server bzw. in der Vorschau im `<iframe sandbox>` (CLAUDE.md §7).
 */

export const MAX_HTML = 20000;

/** „20000“ → „20.000“, unabhängig von der Locale der Umgebung. */
const tausender = (n) => String(n).replace(/\B(?=(\d{3})+(?!\d))/g, '.');

/** Platzhalter der Abteilungssignaturen; `einfuegen` = eingefügter Text. */
export const PLATZHALTER_ABTEILUNG = [
  { codes: ['name'], text: 'Vor- und Nachname des Absenders' },
  { codes: ['vorname'], text: 'Vorname des Absenders' },
  { codes: ['nachname'], text: 'Nachname des Absenders' },
  { codes: ['funktion'], text: 'Funktion aus dem Profil' },
  { codes: ['durchwahl'], text: 'Durchwahl aus dem Profil' },
  { codes: ['email'], text: 'Absenderadresse' },
  { codes: ['bezeichnung'], text: 'Abteilungszeile in der Mailsprache' },
  { codes: ['firma', 'telefon', 'website', 'anschrift'], text: 'aus den Feldern dieser Signatur, sonst Firmendaten' },
  { codes: ['logo'], text: 'das Logo, als <img src="{{logo}}">' },
];

/** Platzhalter im Profil – ohne die Firmenfelder. */
export const PLATZHALTER_PROFIL = [
  ...PLATZHALTER_ABTEILUNG.filter((z) => !z.codes.includes('firma') && !z.codes.includes('logo')),
  { codes: ['logo'], text: 'das Logo der jeweiligen Abteilungssignatur' },
];

/** Was ein Klick einfügt: das Logo gleich als Bild, sonst den Platzhalter. */
export const einfuegeText = (code) => (code === 'logo' ? '<img src="{{logo}}">' : `{{${code}}}`);

/** `einfuegen` an der Cursorposition von `feld` in `wert`; liefert Text und neue Position. */
export const anCursor = (wert, feld, einfuegen) => {
  const laenge = wert.length;
  const start = feld && typeof feld.selectionStart === 'number' ? Math.min(feld.selectionStart, laenge) : laenge;
  const ende = feld && typeof feld.selectionEnd === 'number' ? Math.min(feld.selectionEnd, laenge) : start;
  return {
    text: wert.slice(0, start) + einfuegen + wert.slice(Math.max(start, ende)),
    position: start + einfuegen.length,
  };
};

export const EntferntHinweis = ({ entfernt, testid }) => (
  entfernt && entfernt.length ? (
    <div
      className="rounded-md border border-yellow-300 bg-yellow-50 px-3 py-2 text-sm text-yellow-900"
      data-testid={testid}
    >
      Beim Bereinigen entfernt: {entfernt.join(', ')}
    </div>
  ) : null
);

const HtmlSignaturFeld = ({
  id,
  value,
  onChange,
  disabled = false,
  testid,
  hilfe,
  platzhalter,
  entfernt,
  entferntTestid,
}) => {
  const feldRef = useRef(null);

  const einfuegen = (code) => {
    if (disabled) return;
    const feld = feldRef.current;
    const { text, position } = anCursor(value, feld, einfuegeText(code));
    onChange(text);
    // Cursor hinter den eingefügten Platzhalter setzen, sobald der neue Wert steht.
    setTimeout(() => {
      if (!feld) return;
      feld.focus();
      feld.setSelectionRange(position, position);
    }, 0);
  };

  return (
    <div className="space-y-2">
      <label htmlFor={id} className="form-label">HTML</label>
      <Textarea
        id={id}
        ref={feldRef}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        rows={14}
        maxLength={MAX_HTML}
        spellCheck={false}
        disabled={disabled}
        className="font-mono text-xs"
        data-testid={testid}
      />
      <div className="flex justify-between gap-4 text-xs text-gray-500">
        <span>{hilfe}</span>
        <span className="whitespace-nowrap" data-testid={`${testid}-zaehler`}>
          {tausender(value.length)} / {tausender(MAX_HTML)}
        </span>
      </div>
      <EntferntHinweis entfernt={entfernt} testid={entferntTestid} />
      <details className="text-sm">
        <summary className="cursor-pointer text-gray-700 font-medium">Platzhalter</summary>
        <ul className="mt-2 space-y-1">
          {platzhalter.map(({ codes, text }) => (
            <li key={codes.join('-')} className="text-xs text-gray-600">
              {codes.map((code, i) => (
                <React.Fragment key={code}>
                  {i > 0 ? '/' : null}
                  <button
                    type="button"
                    onClick={() => einfuegen(code)}
                    disabled={disabled}
                    className="font-mono text-[#86154B] hover:underline disabled:text-gray-400 disabled:no-underline"
                    data-testid={`platzhalter-${code}`}
                  >
                    {`{{${code}}}`}
                  </button>
                </React.Fragment>
              ))}
              {' – '}{text}
            </li>
          ))}
        </ul>
        <p className="text-xs text-gray-500 mt-2">Klick fügt den Platzhalter an der Cursorposition ein.</p>
      </details>
    </div>
  );
};

export default HtmlSignaturFeld;
