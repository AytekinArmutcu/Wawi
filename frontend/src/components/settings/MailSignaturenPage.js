import React from 'react';
import { Loader2 } from 'lucide-react';
import { angemeldeterNutzer } from '../../utils/sessionUser';
import { useMailSignaturen } from './mail-signaturen/useMailSignaturen';
import SignaturKarten from './mail-signaturen/SignaturKarten';
import SignaturFormular from './mail-signaturen/SignaturFormular';
import SignaturVorschau from './mail-signaturen/SignaturVorschau';
import SignaturOptionen from './mail-signaturen/SignaturOptionen';

/**
 * Einstellungen → E-Mail-Signaturen (CLAUDE.md §5.9c, „Mail-Signaturen“).
 * Dünne Shell: Zustand im Hook, Darstellung in den Sub-Komponenten.
 * Speichern darf nur ein Admin (wie die Firmendaten); der Server prüft das.
 * `eingebettet`: als Reiter in Einstellungen → E-Mail, ohne eigene Überschrift.
 */
const MailSignaturenPage = ({ apiClient, user, eingebettet = false }) => {
  const nutzer = user || angemeldeterNutzer();
  const istAdmin = nutzer?.role === 'admin';
  const s = useMailSignaturen({ apiClient, istAdmin });

  return (
    <div className="space-y-6">
      <div>
        {eingebettet ? null : <h1 className="text-2xl font-bold text-gray-900">E-Mail-Signaturen</h1>}
        <p className="text-gray-600">
          Der Firmenblock unter Ihren Mails – je Abteilung einmal gepflegt. Leere Felder übernehmen die Firmendaten.
        </p>
      </div>

      {s.laden ? (
        <div className="flex items-center text-gray-500" data-testid="signatur-laden">
          <Loader2 className="h-4 w-4 mr-2 animate-spin" /> Signaturen werden geladen …
        </div>
      ) : null}

      {!s.laden && s.liste.length ? (
        <SignaturKarten liste={s.liste} gewaehlt={s.gewaehlt} onWaehlen={s.waehlen} />
      ) : null}

      {s.form && s.eintrag ? (
        <div className="grid grid-cols-1 xl:grid-cols-2 gap-6 items-start">
          <SignaturFormular
            form={s.form}
            eintrag={s.eintrag}
            istAdmin={istAdmin}
            geaendert={s.geaendert}
            speichern={s.speichern}
            logoGeaendert={s.logoGeaendert}
            setFeld={s.setFeld}
            setBezeichnung={s.setBezeichnung}
            logoWaehlen={s.logoWaehlen}
            logoEntfernen={s.logoEntfernen}
            onSpeichern={s.speichernAusfuehren}
            entfernt={s.entfernt}
          />
          <SignaturVorschau
            html={s.vorschauHtml}
            fehler={s.vorschauFehler}
            laedt={s.vorschauLaedt}
            sprache={s.sprache}
            onSprache={s.setSprache}
          />
        </div>
      ) : null}

      {/* Eigenes HTML der Mitarbeiter im Profil (CLAUDE.md §5.9c, „Eigenes HTML“). */}
      <SignaturOptionen apiClient={apiClient} istAdmin={istAdmin} />
    </div>
  );
};

export default MailSignaturenPage;
