import React from 'react';
import RechtlicheSeite, { Abschnitt, BetreiberAngaben, BetreiberFehlt } from './legal/RechtlicheSeite';
import useBetreiber, { firmierung } from './legal/useBetreiber';

// Datenschutzerklärung (AUDIT.md #121). Bis 2026-09-25 nannte sie den
// Entwickler als Verantwortlichen, sprach von Cookies, die die Anwendung nicht
// setzt, beschrieb eine Registrierung, die es nicht gibt, und verschwieg
// Resend und Make.com.
//
// Was hier steht, beschreibt, was die Anwendung **tatsächlich** tut:
// - Verantwortlicher aus den Firmendaten,
// - Empfänger aus derselben Liste wie die Auskunft nach Art. 15
//   (`auskunft.EMPFAENGER`), nur die eingerichteten,
// - Frist des Versandprotokolls aus SENT_EMAILS_AUFBEWAHRUNG_TAGE (#120).
// Wer hier etwas ergänzt, prüft es am Code - eine Erklärung, die etwas
// Falsches behauptet, ist schlimmer als eine knappe.

const Liste = ({ children }) => (
  <ul className="list-disc list-outside text-gray-700 space-y-1 ml-6">{children}</ul>
);

const DatenschutzPage = () => {
  const { laedt, fehler, betreiber, empfaenger, versandprotokollTage } = useBetreiber();
  const name = betreiber ? firmierung(betreiber) : 'der Betreiber';

  return (
    <RechtlicheSeite titel="Datenschutzerklärung">
      <Abschnitt titel="1. Verantwortlicher">
        {laedt && <p className="text-gray-500">Wird geladen …</p>}
        {!laedt && !betreiber && <BetreiberFehlt fehler={fehler} />}
        {!laedt && betreiber && (
          <>
            <p>Verantwortlich für die Verarbeitung personenbezogener Daten in dieser Anwendung ist:</p>
            <BetreiberAngaben betreiber={betreiber} />
          </>
        )}
      </Abschnitt>

      <Abschnitt titel="2. Worum es geht">
        <p>
          Diese Website gehört zu einer Warenwirtschaft, mit der {name} die eigene
          Geschäftsabwicklung führt: Anfragen, Angebote, Bestellungen, Lager, Versand und
          Rechnungen. Nutzen können sie nur Mitarbeiter, deren Zugang ein Administrator
          angelegt hat. Eine öffentliche Registrierung gibt es nicht.
        </p>
      </Abschnitt>

      <Abschnitt titel="3. Aufruf der Website">
        <p>
          Bei jedem Aufruf protokolliert der Server: IP-Adresse, Zeitpunkt, aufgerufene
          Adresse, Statuscode und die Kennung des Browsers. Zugangsschlüssel werden vor dem
          Schreiben aus dem Protokoll entfernt.
        </p>
        <p>
          Zweck ist der sichere Betrieb, also Fehler zu finden und Angriffe nachzuvollziehen.
          Rechtsgrundlage ist Art. 6 Abs. 1 lit. f DSGVO. Das Protokoll hat eine feste
          Höchstgröße und wird fortlaufend überschrieben.
        </p>
      </Abschnitt>

      <Abschnitt titel="4. Anmeldung und Nutzung">
        <p>Für jeden Zugang werden gespeichert:</p>
        <Liste>
          <li>E-Mail-Adresse und Name,</li>
          <li>das Passwort als nicht umkehrbarer Hash,</li>
          <li>Rolle und Berechtigungen.</li>
        </Liste>
        <p>
          Anmeldungen werden protokolliert: Zeitpunkt und Ergebnis, bei Fehlversuchen auch
          die IP-Adresse. An Belegen steht, wer sie angelegt oder geändert hat.
        </p>
        <p>
          Rechtsgrundlage ist Art. 6 Abs. 1 lit. b DSGVO (Beschäftigungsverhältnis),
          für das Anmeldeprotokoll Art. 6 Abs. 1 lit. f DSGVO (Schutz der Zugänge).
        </p>
      </Abschnitt>

      <Abschnitt titel="5. Geschäftsdaten">
        <p>
          Verarbeitet werden Angaben zu Kunden, Interessenten, Lieferanten, Handelsvertretern
          und deren Ansprechpartnern:
        </p>
        <Liste>
          <li>Namen, Anschriften und Kontaktdaten,</li>
          <li>Belege und Zahlungen,</li>
          <li>hinterlegte Dateien wie Druckdaten.</li>
        </Liste>
        <p>
          Zweck ist die Abwicklung der Geschäftsbeziehung und die Buchhaltung.
          Rechtsgrundlage ist Art. 6 Abs. 1 lit. b DSGVO; für die Aufbewahrung von Belegen
          Art. 6 Abs. 1 lit. c DSGVO in Verbindung mit § 257 HGB und § 147 AO.
        </p>
        <p>
          Für jede per E-Mail versandte Mail wird festgehalten: Empfängeradresse, Betreff,
          Namen der Anhänge, Zeitpunkt und zugehöriger Beleg.{' '}
          {versandprotokollTage
            ? `Diese Einträge werden nach ${versandprotokollTage} Tagen automatisch gelöscht.`
            : 'Eine automatische Löschfrist für diese Einträge ist derzeit nicht eingestellt.'}
        </p>
      </Abschnitt>

      <Abschnitt titel="6. Speicherung im Browser">
        <p>
          Die Anwendung setzt keine Cookies. Nach der Anmeldung legt sie den
          Anmeldeschlüssel sowie Name, Rolle und Berechtigungen im lokalen Speicher des
          Browsers ab; beim Abmelden werden sie entfernt.
        </p>
        <p>
          Es gibt keine Analyse- oder Werbedienste. Schriftarten und Skripte werden nicht
          von fremden Servern geladen.
        </p>
      </Abschnitt>

      <Abschnitt titel="7. Empfänger">
        <p>
          Die Anwendung läuft auf einem Server, den ein Hosting-Anbieter im Auftrag des
          Betreibers bereitstellt. Darüber hinaus gehen Daten nur an:
        </p>
        {laedt && <p className="text-gray-500">Wird geladen …</p>}
        {!laedt && empfaenger.length > 0 && (
          <div className="space-y-3" data-testid="empfaenger-liste">
            {empfaenger.map((e) => (
              <div key={e.dienst} className="bg-gray-50 rounded-lg p-4">
                <p className="font-semibold">
                  {e.dienst}
                  {e.sitz && <span className="font-normal text-gray-500"> · Sitz: {e.sitz}</span>}
                </p>
                <p>{e.zweck}</p>
                <p className="text-sm text-gray-600">Übermittelt: {e.uebermittelt}</p>
              </div>
            ))}
          </div>
        )}
        {!laedt && empfaenger.length === 0 && (
          <p>{fehler ? 'Die Liste konnte nicht geladen werden.' : 'Keine weiteren Empfänger.'}</p>
        )}
      </Abschnitt>

      <Abschnitt titel="8. Speicherdauer">
        <p>
          Belege wie Angebote, Auftragsbestätigungen, Rechnungen und Lieferscheine werden
          aufbewahrt, solange die handels- und steuerrechtlichen Pflichten laufen, in der
          Regel sechs bis zehn Jahre.
        </p>
        <p>
          Wird ein Kunde, Lieferant oder Handelsvertreter gelöscht, verschwindet der
          Stammsatz vollständig, solange kein Beleg daran hängt. Andernfalls wird er gesperrt
          und auf die Angaben reduziert, die der Beleg braucht. Zugänge ausgeschiedener
          Mitarbeiter werden pseudonymisiert.
        </p>
      </Abschnitt>

      <Abschnitt titel="9. Ihre Rechte">
        <p>Sie haben das Recht auf:</p>
        <Liste>
          <li>Auskunft (Art. 15 DSGVO),</li>
          <li>Berichtigung (Art. 16 DSGVO),</li>
          <li>Löschung (Art. 17 DSGVO),</li>
          <li>Einschränkung der Verarbeitung (Art. 18 DSGVO),</li>
          <li>Datenübertragbarkeit (Art. 20 DSGVO),</li>
          <li>Widerspruch (Art. 21 DSGVO).</li>
        </Liste>
        <p>
          Wenden Sie sich dafür an den Verantwortlichen unter Abschnitt 1. Sie können sich
          außerdem bei einer Datenschutz-Aufsichtsbehörde beschweren (Art. 77 DSGVO).
        </p>
      </Abschnitt>
    </RechtlicheSeite>
  );
};

export default DatenschutzPage;
