import React from 'react';
import { Loader2 } from 'lucide-react';

const SPRACHWAHL = [
  { code: 'de', label: 'DE' },
  { code: 'en', label: 'EN' },
  { code: 'tr', label: 'TR' },
];

/**
 * Vorschau der Signatur in der Mail. Das HTML kommt fertig vom Server und
 * steht in einem `<iframe sandbox>` (CLAUDE.md §7): kein Skript, kein
 * Zugriff auf die App, und das CSS der Mail bleibt unter sich.
 *
 * Zweispaltig (ab `xl`) bleibt die Vorschau beim Scrollen durch das lange
 * Formular stehen: `sticky` gegenüber `<main>`, dem Scroll-Container der
 * App; `top-6` entspricht dessen Innenabstand `p-6`. Einspaltig steht sie
 * unter dem Formular und scrollt normal mit.
 */
const SignaturVorschau = ({ html, fehler, laedt, sprache, onSprache }) => (
  <div className="card xl:sticky xl:top-6" data-testid="signatur-vorschau-karte">
    <div className="card-header">
      <div className="flex items-center justify-between">
        <h3 className="card-title flex items-center">
          Vorschau in der Mail
          {laedt ? <Loader2 className="h-4 w-4 ml-2 animate-spin text-gray-400" /> : null}
        </h3>
        <div className="inline-flex rounded-md border border-gray-300 overflow-hidden" role="group" aria-label="Sprache der Vorschau">
          {SPRACHWAHL.map(({ code, label }) => (
            <button
              key={code}
              type="button"
              onClick={() => onSprache(code)}
              aria-pressed={sprache === code}
              data-testid={`signatur-sprache-${code}`}
              className={`px-3 py-1 text-xs font-medium ${
                sprache === code ? 'bg-[#86154B] text-white' : 'bg-white text-gray-700 hover:bg-gray-50'
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>
    </div>
    <div className="card-body space-y-2">
      <iframe
        sandbox=""
        srcDoc={html || ''}
        title="Vorschau der Signatur"
        data-testid="signatur-vorschau"
        className="w-full rounded-md border border-gray-300 bg-white"
        style={{ height: 320 }}
      />
      <p className="text-xs text-gray-500">
        Oben der persönliche Teil mit Ihren eigenen Angaben, unten der Firmenblock.
      </p>
      {fehler ? (
        <p className="text-xs text-red-600" data-testid="signatur-vorschau-fehler">{fehler}</p>
      ) : null}
    </div>
  </div>
);

export default SignaturVorschau;
