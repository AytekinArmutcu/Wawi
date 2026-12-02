import React, { useRef } from 'react';
import { Save, Upload, Trash2 } from 'lucide-react';
import { Button } from '../../ui/button';
import { Input } from '../../ui/input';
import { Textarea } from '../../ui/textarea';
import { GRENZEN } from './useMailSignaturen';
import HtmlSignaturFeld, { PLATZHALTER_ABTEILUNG } from './HtmlSignaturFeld';

const LOGO_HERKUNFT = {
  eigen: 'Eigenes Logo',
  vorgabe: 'Mitgeliefertes Logo',
  firma: 'Firmenlogo aus den Firmendaten',
  kein: 'Kein Logo',
};

const BEZEICHNUNG_SPRACHEN = [
  { code: 'de', label: 'Deutsch' },
  { code: 'en', label: 'Englisch' },
  { code: 'tr', label: 'Türkisch' },
];

const GESTALTUNG = [
  { modus: 'felder', label: 'Felder' },
  { modus: 'html', label: 'Eigenes HTML' },
];

/** Felder, deren Werte im HTML-Modus über Platzhalter einfließen. */
const PLATZHALTER_FELDER = ['firma', 'telefon', 'website', 'anschrift'];

const HTML_HILFE = 'HTML aus einem Signatur-Generator einfügen. Erlaubt sind Tabellen, Text, Formatierung und Links (https, mailto, tel). Bilder nur über {{logo}} – externe Bilder werden entfernt.';

const FIRMENFELDER = [
  { feld: 'firma', label: 'Firma' },
  { feld: 'telefon', label: 'Telefon' },
  { feld: 'email', label: 'E-Mail' },
  { feld: 'website', label: 'Website' },
  { feld: 'anschrift', label: 'Anschrift' },
];

/** Welche Herkunft das Logo nach dem aktuellen Formularstand hat. */
export const logoHerkunft = (form, eintrag, logoGeaendert) => {
  if (form.logo_data) return LOGO_HERKUNFT.eigen;
  if (logoGeaendert && eintrag?.logo_quelle === 'eigen') return 'Eigenes Logo wird beim Speichern entfernt';
  return LOGO_HERKUNFT[eintrag?.logo_quelle] || LOGO_HERKUNFT.kein;
};

const Checkbox = ({ id, checked, onChange, disabled, label, hilfe, testid }) => (
  <div>
    <label htmlFor={id} className="flex items-center gap-2 text-sm font-medium text-gray-900">
      <input
        id={id}
        type="checkbox"
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
        disabled={disabled}
        className="h-4 w-4 accent-[#86154B]"
        data-testid={testid}
      />
      {label}
    </label>
    <p className="text-xs text-gray-500 mt-1 ml-6">{hilfe}</p>
  </div>
);

const SignaturFormular = ({
  form,
  eintrag,
  istAdmin,
  geaendert,
  speichern,
  logoGeaendert,
  setFeld,
  setBezeichnung,
  logoWaehlen,
  logoEntfernen,
  onSpeichern,
  entfernt = [],
}) => {
  const dateiRef = useRef(null);
  const nurLesen = !istAdmin;
  const gesperrt = nurLesen || !form.aktiv;
  const vorgaben = eintrag?.vorgaben || {};
  const htmlModus = form.modus === 'html';

  const bezeichnungBlock = (
    <div>
      <label className="form-label">Bezeichnung</label>
      <div className="grid grid-cols-1 2xl:grid-cols-3 gap-3">
        {BEZEICHNUNG_SPRACHEN.map(({ code, label }) => (
          <div key={code}>
            <label htmlFor={`signatur-bezeichnung-${code}`} className="block text-xs text-gray-500 mb-1">{label}</label>
            <Input
              id={`signatur-bezeichnung-${code}`}
              value={form.bezeichnung[code]}
              onChange={(e) => setBezeichnung(code, e.target.value)}
              maxLength={GRENZEN.bezeichnung}
              data-testid={`signatur-bezeichnung-${code}`}
            />
          </div>
        ))}
      </div>
      <p className="text-xs text-gray-500 mt-1">
        Abteilungszeile je Mailsprache, z. B. „Einkaufsabteilung“. Ohne Angabe gilt die deutsche, sonst rückt die Firma nach oben.
      </p>
    </div>
  );

  const firmenfelderBlock = (felder) => (
    <div className="space-y-3">
      <p className="text-xs text-gray-500">Leer = Wert aus den Firmendaten (grau angezeigt).</p>
      {felder.map(({ feld, label }) => (
        <div key={feld}>
          <label htmlFor={`signatur-${feld}`} className="form-label">{label}</label>
          <Input
            id={`signatur-${feld}`}
            value={form[feld]}
            onChange={(e) => setFeld(feld, e.target.value)}
            placeholder={vorgaben[feld] || ''}
            maxLength={GRENZEN[feld]}
            data-testid={`signatur-${feld}`}
          />
        </div>
      ))}
    </div>
  );

  const dateiGewaehlt = async (e) => {
    const datei = e.target.files?.[0];
    await logoWaehlen(datei);
    // Dieselbe Datei soll sich erneut wählen lassen.
    e.target.value = '';
  };

  return (
    <div className="card">
      <div className="card-header">
        <h3 className="card-title">{eintrag?.titel}</h3>
      </div>
      <div className="card-body space-y-5">
        <Checkbox
          id="signatur-aktiv"
          checked={form.aktiv}
          onChange={(wert) => setFeld('aktiv', wert)}
          disabled={nurLesen}
          label="Firmenblock verwenden"
          hilfe="Aus = nur die persönliche Signatur des Mitarbeiters, wie früher."
          testid="signatur-aktiv"
        />
        <div>
          <span className="form-label" id="signatur-gestaltung-label">Gestaltung</span>
          <div
            className="inline-flex rounded-md border border-gray-300 overflow-hidden"
            role="group"
            aria-labelledby="signatur-gestaltung-label"
          >
            {GESTALTUNG.map(({ modus, label }) => (
              <button
                key={modus}
                type="button"
                onClick={() => setFeld('modus', modus)}
                disabled={gesperrt}
                aria-pressed={form.modus === modus}
                data-testid={`signatur-modus-${modus}`}
                className={`px-3 py-1 text-xs font-medium disabled:opacity-50 ${
                  form.modus === modus ? 'bg-[#86154B] text-white' : 'bg-white text-gray-700 hover:bg-gray-50'
                }`}
              >
                {label}
              </button>
            ))}
          </div>
        </div>
        <Checkbox
          id="signatur-mit-person"
          checked={form.mit_person}
          onChange={(wert) => setFeld('mit_person', wert)}
          disabled={nurLesen}
          label="Persönlichen Teil des Mitarbeiters voranstellen"
          hilfe="Text aus dem Profil; ohne eigenen Text Name, Funktion und Durchwahl."
          testid="signatur-mit_person"
        />

        <fieldset disabled={gesperrt} className={`space-y-5 ${gesperrt && !nurLesen ? 'opacity-50' : ''}`}>
          {htmlModus ? (
            <>
              <HtmlSignaturFeld
                id="signatur-html"
                value={form.html}
                onChange={(wert) => setFeld('html', wert)}
                testid="signatur-html"
                hilfe={HTML_HILFE}
                platzhalter={PLATZHALTER_ABTEILUNG}
                entfernt={entfernt}
                entferntTestid="signatur-html-entfernt"
              />
              <details className="text-sm" data-testid="signatur-platzhalter-werte">
                <summary className="cursor-pointer text-gray-700 font-medium">Werte für die Platzhalter</summary>
                <div className="space-y-5 mt-3">
                  {bezeichnungBlock}
                  {firmenfelderBlock(FIRMENFELDER.filter(({ feld }) => PLATZHALTER_FELDER.includes(feld)))}
                </div>
              </details>
            </>
          ) : (
            <>
              {bezeichnungBlock}
              {firmenfelderBlock(FIRMENFELDER)}
              <div>
                <label htmlFor="signatur-zusatz" className="form-label">Zusatz</label>
                <Textarea
                  id="signatur-zusatz"
                  value={form.zusatz}
                  onChange={(e) => setFeld('zusatz', e.target.value)}
                  rows={4}
                  maxLength={GRENZEN.zusatz}
                  data-testid="signatur-zusatz"
                />
                <div className="flex justify-between text-xs text-gray-500 mt-1">
                  <span>Freier Text unter dem Block, z. B. Geschäftsführer oder Handelsregister.</span>
                  <span data-testid="signatur-zusatz-zaehler">{form.zusatz.length} / {GRENZEN.zusatz}</span>
                </div>
              </div>
            </>
          )}

          <div>
            <label className="form-label">Logo</label>
            <div className="flex flex-wrap items-center gap-3">
              {form.logo_data ? (
                <img
                  src={form.logo_data}
                  alt="Eigenes Logo"
                  className="h-auto border border-gray-200 rounded"
                  style={{ maxWidth: 78 }}
                  data-testid="signatur-logo-bild"
                />
              ) : null}
              <span className="text-sm text-gray-700" data-testid="signatur-logo-quelle">
                {logoHerkunft(form, eintrag, logoGeaendert)}
              </span>
            </div>
            <div className="flex flex-wrap gap-2 mt-2">
              <input
                ref={dateiRef}
                type="file"
                accept="image/png,image/jpeg,image/gif"
                className="hidden"
                onChange={dateiGewaehlt}
                data-testid="signatur-logo-input"
              />
              <Button type="button" variant="outline" size="sm" onClick={() => dateiRef.current?.click()}>
                <Upload className="h-4 w-4 mr-2" />
                Logo hochladen
              </Button>
              {form.logo_data ? (
                <Button type="button" variant="outline" size="sm" onClick={logoEntfernen} data-testid="signatur-logo-entfernen">
                  <Trash2 className="h-4 w-4 mr-2" />
                  Eigenes Logo entfernen
                </Button>
              ) : null}
            </div>
            <p className="text-xs text-gray-500 mt-1">
              PNG, JPEG oder GIF bis 500 KB. Andere Formate zeigen viele Mailprogramme nicht an.
            </p>
          </div>
        </fieldset>

        <div className="flex items-center gap-4 pt-2">
          <Button
            type="button"
            onClick={onSpeichern}
            disabled={nurLesen || !geaendert || speichern}
            data-testid="signatur-speichern"
          >
            <Save className="h-4 w-4 mr-2" />
            {speichern ? 'Speichern …' : 'Speichern'}
          </Button>
          {nurLesen ? (
            <span className="text-sm text-gray-500" data-testid="signatur-nur-admin">
              Nur Administratoren können Signaturen ändern.
            </span>
          ) : null}
        </div>
      </div>
    </div>
  );
};

export default SignaturFormular;
