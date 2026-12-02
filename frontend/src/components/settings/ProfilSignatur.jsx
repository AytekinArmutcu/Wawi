import React, { useCallback, useEffect, useState } from 'react';
import { Save } from 'lucide-react';
import { Button } from '../ui/button';
import { Textarea } from '../ui/textarea';
import { useToast } from '../../hooks/use-toast';
import HtmlSignaturFeld, { EntferntHinweis, PLATZHALTER_PROFIL } from './mail-signaturen/HtmlSignaturFeld';

/**
 * Persönliche E-Mail-Signatur im Profil (CLAUDE.md §5.9c): Text oder – wenn
 * der Admin es freigegeben hat (`signatur_html_erlaubt`) – eigenes HTML.
 * Steht in der Karte „Eigener Mailversand“ und speichert eigenständig über
 * „Signatur speichern“ (`PATCH /users/me` nur mit den Signaturfeldern aus
 * `rumpf()`, Antwort an `ausAntwort()`). „Profil speichern“ schickt sie nicht
 * mit – sonst überschriebe es eine inzwischen gespeicherte Signatur mit dem
 * beim Laden gelesenen Stand.
 */

const HTML_HILFE = 'HTML aus einem Signatur-Generator einfügen. Erlaubt sind Tabellen, Text, Formatierung und Links (https, mailto, tel). Bilder nur über {{logo}} – externe Bilder werden entfernt.';

const MODI = [
  { modus: 'text', label: 'Text' },
  { modus: 'html', label: 'HTML' },
];

export function useProfilSignatur() {
  const [text, setText] = useState('');
  const [modus, setModus] = useState('text');
  const [gespeicherterModus, setGespeicherterModus] = useState('text');
  const [html, setHtml] = useState('');
  const [erlaubt, setErlaubt] = useState(false);
  const [entfernt, setEntfernt] = useState([]);
  // Zählt gespeicherte Stände – die Vorschau zeigt nur den gespeicherten.
  const [stand, setStand] = useState(0);
  // Gespeicherter Text und gespeichertes HTML – daran misst „geändert“.
  const [gespeichert, setGespeichert] = useState({ text: '', html: '' });

  /** Stand aus `GET /users/{id}` oder der Antwort von `PATCH /users/me`. */
  const ausAntwort = useCallback((daten) => {
    const m = daten?.email_signature_modus === 'html' ? 'html' : 'text';
    setText(daten?.email_signature || '');
    setModus(m);
    setGespeicherterModus(m);
    setHtml(daten?.email_signature_html || '');
    setGespeichert({ text: daten?.email_signature || '', html: daten?.email_signature_html || '' });
    setErlaubt(daten?.signatur_html_erlaubt === true);
    setEntfernt(Array.isArray(daten?.email_signature_html_entfernt) ? daten.email_signature_html_entfernt : []);
    setStand((n) => n + 1);
  }, []);

  /**
   * Felder für den PATCH-Rumpf. Modus und HTML nur mit Freigabe – sonst
   * lehnte der Server ein gespeichertes HTML mit 409 ab.
   */
  const rumpf = useCallback(() => {
    const teil = { email_signature: text.trim() ? text : null };
    if (erlaubt) {
      teil.email_signature_modus = modus;
      teil.email_signature_html = html.trim() ? html : null;
    }
    return teil;
  }, [text, erlaubt, modus, html]);

  const htmlAendern = useCallback((wert) => {
    setHtml(wert);
    setEntfernt([]);
  }, []);

  // Modus und HTML zählen nur mit Freigabe – ohne gehen sie nicht in den Rumpf.
  const geaendert = text !== gespeichert.text
    || (erlaubt && (modus !== gespeicherterModus || html !== gespeichert.html));

  return {
    text, setText, modus, setModus, gespeicherterModus, html, setHtml: htmlAendern,
    erlaubt, entfernt, stand, geaendert, ausAntwort, rumpf,
  };
}

/** Vorschau des gespeicherten Stands über die Signatur „Verkauf“. */
const GespeicherteVorschau = ({ apiClient, stand }) => {
  const [vorschau, setVorschau] = useState('');
  const [fehler, setFehler] = useState('');

  useEffect(() => {
    let abgebrochen = false;
    apiClient.post('/mail-signatures/verkauf/preview', { language: 'de' })
      .then((res) => {
        if (abgebrochen) return;
        setVorschau(res.data?.html || '');
        setFehler('');
      })
      .catch((err) => {
        if (abgebrochen) return;
        const detail = err?.response?.data?.detail;
        setFehler(typeof detail === 'string' ? detail : 'Vorschau konnte nicht geladen werden.');
      });
    return () => { abgebrochen = true; };
  }, [apiClient, stand]);

  return (
    <div className="space-y-1">
      <p className="form-label">Vorschau des gespeicherten Stands</p>
      <iframe
        sandbox=""
        srcDoc={vorschau}
        title="Vorschau der gespeicherten Signatur"
        data-testid="profil-signatur-vorschau"
        className="w-full rounded-md border border-gray-300 bg-white"
        style={{ height: 240 }}
      />
      <p className="text-xs text-gray-500">
        So erscheint die gespeicherte Signatur in einer Mail mit der Abteilungssignatur „Verkauf“.
      </p>
      {fehler ? <p className="text-xs text-red-600" data-testid="profil-signatur-vorschau-fehler">{fehler}</p> : null}
    </div>
  );
};

const ProfilSignatur = ({ sig, apiClient, darfVorschau }) => {
  const htmlModus = sig.erlaubt && sig.modus === 'html';

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        {/* Sichtbar steht „E-Mail-Signatur“ schon als Zwischenüberschrift
            der Karte; die Beschriftung bleibt fürs Feld (Screenreader). */}
        <label className="sr-only" htmlFor={htmlModus ? 'profile-email-signature-html' : 'profile-email-signature'}>
          E-Mail-Signatur
        </label>
        {sig.erlaubt ? (
          <div className="inline-flex rounded-md border border-gray-300 overflow-hidden" role="group" aria-label="Art der Signatur">
            {MODI.map(({ modus, label }) => (
              <button
                key={modus}
                type="button"
                onClick={() => sig.setModus(modus)}
                aria-pressed={sig.modus === modus}
                data-testid={`profil-signatur-modus-${modus}`}
                className={`px-3 py-1 text-xs font-medium ${
                  sig.modus === modus ? 'bg-[#86154B] text-white' : 'bg-white text-gray-700 hover:bg-gray-50'
                }`}
              >
                {label}
              </button>
            ))}
          </div>
        ) : null}
      </div>

      {htmlModus ? (
        <>
          <HtmlSignaturFeld
            id="profile-email-signature-html"
            value={sig.html}
            onChange={sig.setHtml}
            testid="profil-signatur-html"
            hilfe={HTML_HILFE}
            platzhalter={PLATZHALTER_PROFIL}
            entfernt={sig.entfernt}
            entferntTestid="profil-signatur-html-entfernt"
          />
          {sig.gespeicherterModus === 'html' && darfVorschau ? (
            <GespeicherteVorschau apiClient={apiClient} stand={sig.stand} />
          ) : (
            <p className="text-xs text-gray-500" data-testid="profil-signatur-vorschau-hinweis">
              Die Vorschau sehen Sie nach dem Speichern in der Mail-Vorschau eines Angebots.
            </p>
          )}
        </>
      ) : (
        <div>
          <Textarea
            id="profile-email-signature"
            value={sig.text}
            onChange={(e) => sig.setText(e.target.value)}
            rows={5}
            maxLength={2000}
            data-testid="profile-email-signature"
          />
          <p className="text-xs text-gray-500 mt-1">
            Ihr persönlicher Teil über dem Firmenblock der Mails (Angebot, Auftragsbestätigung, Einkauf); leer = Name, Funktion und Durchwahl.
          </p>
          {!sig.erlaubt && sig.gespeicherterModus === 'html' ? (
            <p className="text-xs text-gray-500 mt-1 rounded bg-gray-100 px-2 py-1" data-testid="profil-signatur-html-gesperrt">
              Ihre HTML-Signatur ist derzeit nicht freigegeben – es gilt der Text.
            </p>
          ) : null}
          {sig.erlaubt ? (
            <div className="mt-2">
              <EntferntHinweis entfernt={sig.entfernt} testid="profil-signatur-html-entfernt" />
            </div>
          ) : null}
        </div>
      )}
    </div>
  );
};

/**
 * Abschnitt „E-Mail-Signatur“ der Karte „Eigener Mailversand“: eigener
 * Zustand, eigener Knopf. `daten` ist die Antwort von `GET /users/{id}`, die
 * die Profilseite ohnehin lädt – so gibt es keinen zweiten Abruf.
 */
export const ProfilSignaturAbschnitt = ({ apiClient, daten, darfVorschau }) => {
  const { toast } = useToast();
  const sig = useProfilSignatur();
  const { ausAntwort } = sig;
  const [speichert, setSpeichert] = useState(false);

  useEffect(() => {
    if (daten) ausAntwort(daten);
  }, [daten, ausAntwort]);

  const speichern = async (e) => {
    e.preventDefault();
    setSpeichert(true);
    try {
      const res = await apiClient.patch('/users/me', sig.rumpf());
      ausAntwort(res.data);
      toast({ title: 'Erfolg', description: 'Signatur gespeichert' });
    } catch (err) {
      const detail = err?.response?.data?.detail;
      toast({
        title: 'Fehler',
        description: typeof detail === 'string' && detail ? detail : 'Signatur konnte nicht gespeichert werden',
        variant: 'destructive',
      });
    } finally {
      setSpeichert(false);
    }
  };

  return (
    <form onSubmit={speichern} className="space-y-3">
      <ProfilSignatur sig={sig} apiClient={apiClient} darfVorschau={darfVorschau} />
      <Button type="submit" disabled={!sig.geaendert || speichert} data-testid="profil-signatur-speichern">
        <Save className="h-4 w-4 mr-2" />
        Signatur speichern
      </Button>
    </form>
  );
};

export default ProfilSignatur;
