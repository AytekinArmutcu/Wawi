import React from 'react';
import RechtlicheSeite, { Abschnitt, BetreiberAngaben, BetreiberFehlt } from './legal/RechtlicheSeite';
import useBetreiber from './legal/useBetreiber';

// Impressum aus den Firmendaten (AUDIT.md #121). Bis 2026-09-25 stand hier
// fest der Entwickler der Anwendung - samt seiner Steuerangaben und dem
// Link auf die inzwischen abgeschaltete EU-Streitschlichtungsplattform.
// Anbieter ist aber, wer die Anwendung betreibt.
const ImpressumPage = () => {
  const { laedt, fehler, betreiber } = useBetreiber();

  return (
    <RechtlicheSeite titel="Impressum">
      {laedt && <p className="text-gray-500">Wird geladen …</p>}
      {!laedt && !betreiber && <BetreiberFehlt fehler={fehler} />}
      {!laedt && betreiber && (
        <>
          <Abschnitt titel="Angaben gemäß § 5 DDG">
            <BetreiberAngaben betreiber={betreiber} />
          </Abschnitt>

          {betreiber.managing_director && (
            <Abschnitt titel="Vertreten durch">
              <p>{betreiber.managing_director}</p>
            </Abschnitt>
          )}

          {(betreiber.commercial_register || betreiber.commercial_register_number) && (
            <Abschnitt titel="Registereintrag">
              {betreiber.commercial_register && <p>Registergericht: {betreiber.commercial_register}</p>}
              {betreiber.commercial_register_number && (
                <p>Registernummer: {betreiber.commercial_register_number}</p>
              )}
            </Abschnitt>
          )}

          {betreiber.vat_id && (
            <Abschnitt titel="Umsatzsteuer-Identifikationsnummer">
              <p>gemäß § 27a Umsatzsteuergesetz: {betreiber.vat_id}</p>
            </Abschnitt>
          )}
        </>
      )}
    </RechtlicheSeite>
  );
};

export default ImpressumPage;
