import React, { useCallback, useEffect, useState } from 'react';
import { ChevronDown, ChevronUp, Send, AlertTriangle } from 'lucide-react';

/**
 * Versandprotokoll eines Belegs (AUDIT.md #7).
 *
 * Versendete Mails standen bis 2026-09-10 nirgends im System — die einzige
 * Kopie lag bei Resend. Die Frage „wo ist dieses Angebot hingegangen?" war
 * damit nicht zu beantworten. Hier steht sie am Beleg.
 *
 * Props:
 *  - apiClient: axios-Instanz
 *  - pfad:      Basispfad des Belegs, z. B. '/sales-quotes'
 *  - id:        Beleg-ID
 *  - reloadKey: ändert sich nach einem Versand, damit die Liste nachlädt
 */

// Woher der Empfänger stammt — gespiegelt aus `routes/helpers/versand.py`.
// Ein Versand an eine hinterlegte Adresse ist der Normalfall und bekommt
// deshalb **kein** Etikett; markiert wird nur, was davon abweicht.
const HERKUNFT = {
  domain: { text: 'gleiche Domain', klasse: 'bg-gray-100 text-gray-600' },
  intern: { text: 'intern', klasse: 'bg-gray-100 text-gray-600' },
  frei: { text: 'fremde Adresse', klasse: 'bg-amber-100 text-amber-800' },
};

/**
 * Einträge zu Mails bündeln.
 *
 * Seit 2026-09-17 geht **eine** Mail an mehrere Adressen desselben Hauses
 * (CLAUDE.md §5.9b). Das Protokoll führt trotzdem einen Eintrag je Empfänger —
 * nur so bleibt „welcher Beleg ging an welche Adresse" beantwortbar. Für die
 * Anzeige gehören sie wieder zusammen, sonst sähe eine Mail an zwei Postfächer
 * aus wie zwei Mails.
 *
 * **Altbestand hat keine `dispatch_id`.** Alle davon unter `undefined`
 * zusammenzufassen machte aus der gesamten bisherigen Historie eine einzige
 * Mail — deshalb bekommt jeder solche Eintrag seinen eigenen Schlüssel.
 */
export const gruppiereNachVersand = (eintraege) => {
  const gruppen = [];
  const index = new Map();
  (eintraege || []).forEach((e, i) => {
    const schluessel = e.dispatch_id || `einzeln:${e.id || i}`;
    if (!index.has(schluessel)) {
      index.set(schluessel, gruppen.length);
      gruppen.push({ schluessel, eintraege: [] });
    }
    gruppen[index.get(schluessel)].eintraege.push(e);
  });
  return gruppen;
};

const zeitpunkt = (wert) => {
  if (!wert) return '—';
  try {
    return new Date(wert).toLocaleString('de-DE', {
      day: '2-digit', month: '2-digit', year: '2-digit',
      hour: '2-digit', minute: '2-digit',
    });
  } catch {
    return String(wert);
  }
};

const Versandprotokoll = ({ apiClient, pfad, id, reloadKey }) => {
  const [offen, setOffen] = useState(false);
  const [eintraege, setEintraege] = useState([]);
  const [geladen, setGeladen] = useState(false);

  const laden = useCallback(async () => {
    if (!apiClient || !pfad || !id) return;
    try {
      const res = await apiClient.get(`${pfad}/${id}/mails`);
      setEintraege(Array.isArray(res.data) ? res.data : []);
    } catch {
      // Ein fehlendes Protokoll darf die Detailseite nicht aufhalten; wer das
      // Modul nicht sehen darf, bekommt hier ein 403 und schlicht keine Karte.
      setEintraege([]);
    } finally {
      setGeladen(true);
    }
  }, [apiClient, pfad, id]);

  useEffect(() => { laden(); }, [laden, reloadKey]);

  // Solange nichts verschickt wurde, gibt es auch nichts zu zeigen — eine
  // leere Karte auf jeder Detailseite wäre nur Rauschen.
  if (!geladen || eintraege.length === 0) return null;

  // Gezählt wird beides: **Mails** in der Überschrift, **Empfänger** in der
  // Warnung. Eine fremde Adresse bleibt eine fremde Adresse, auch wenn sie in
  // einer Mail mit zwei erlaubten steckt.
  const gruppen = gruppiereNachVersand(eintraege);
  const fremde = eintraege.filter((e) => e.herkunft === 'frei').length;

  return (
    <div className="bg-white border border-gray-200 rounded-lg" data-testid="versandprotokoll">
      <button
        type="button"
        onClick={() => setOffen((x) => !x)}
        className="w-full px-4 py-3 flex items-center justify-between hover:bg-gray-50 rounded-t-lg"
        data-testid="versandprotokoll-toggle"
      >
        <div className="flex items-center gap-2">
          <Send className="h-4 w-4 text-gray-500" />
          <span className="font-semibold text-sm">Versandprotokoll</span>
          <span className="text-xs text-gray-400">
            {gruppen.length} {gruppen.length === 1 ? 'E-Mail' : 'E-Mails'}
            {eintraege.length !== gruppen.length && ` an ${eintraege.length} Empfänger`}
          </span>
          {fremde > 0 && (
            <span className="flex items-center gap-1 text-xs text-amber-700">
              <AlertTriangle className="h-3 w-3" />
              {fremde} an eine fremde Adresse
            </span>
          )}
        </div>
        {offen ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
      </button>
      {offen && (
        <div className="border-t overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="bg-gray-50 text-gray-600">
              <tr>
                <th className="px-3 py-2 text-left font-medium">Wann</th>
                <th className="px-3 py-2 text-left font-medium">Wer</th>
                <th className="px-3 py-2 text-left font-medium">An</th>
                <th className="px-3 py-2 text-left font-medium">Betreff</th>
                <th className="px-3 py-2 text-left font-medium">Anhänge</th>
              </tr>
            </thead>
            <tbody>
              {/* Eine Zeile je **Mail**. Ging sie an mehrere Adressen, stehen
                  die untereinander in derselben Zeile — jede mit ihrer eigenen
                  Herkunft, die sich unterscheiden kann. */}
              {gruppen.map(({ schluessel, eintraege: mail }, i) => {
                const erster = mail[0];
                return (
                  <tr key={schluessel} className="border-t hover:bg-gray-50"
                      data-testid={`versandprotokoll-eintrag-${i}`}>
                    <td className="px-3 py-2 whitespace-nowrap text-gray-700 align-top">
                      {zeitpunkt(erster.sent_at)}
                    </td>
                    {/* `sent_by_name` löst der Server aus der Nutzer-ID auf
                        (CLAUDE.md 5.11). */}
                    <td className="px-3 py-2 text-gray-700 align-top">
                      {erster.sent_by_name || '—'}
                      {/* Versandweg (seit 2026-12-01, §5.9a): nur das eigene
                          Postfach wird markiert; Resend und Altbestand ohne
                          Feld sind der Normalfall. */}
                      {erster.versandweg === 'smtp' && (
                        <div className="text-[10px] text-gray-500" data-testid={`versandprotokoll-weg-${i}`}>
                          über eigenes Postfach
                        </div>
                      )}
                      {/* Antwortadresse des Absenders (seit 2026-11-26, §5.9a);
                          nach dem Löschen des Mitarbeiters steht dort seine
                          Kennung – dann keine Zeile. */}
                      {String(erster.reply_to || '').includes('@') && (
                        <div className="text-[10px] text-gray-500" data-testid={`versandprotokoll-antwort-${i}`}>
                          Antwort an {erster.reply_to}
                        </div>
                      )}
                    </td>
                    <td className="px-3 py-2 text-gray-900 align-top">
                      {mail.length > 1 && (
                        <div className="text-[10px] text-gray-500 mb-1">
                          gemeinsam in einer E-Mail an {mail.length} Empfänger
                        </div>
                      )}
                      <div className="space-y-0.5">
                        {mail.map((e, j) => {
                          const marke = HERKUNFT[e.herkunft];
                          return (
                            <div key={e.id || j}>
                              <span className="font-medium">{e.recipient}</span>
                              {marke && (
                                <span className={`ml-2 px-1.5 py-0.5 rounded text-[10px] ${marke.klasse}`}>
                                  {marke.text}
                                </span>
                              )}
                            </div>
                          );
                        })}
                      </div>
                    </td>
                    <td className="px-3 py-2 text-gray-700 align-top">
                      {erster.subject || '—'}
                    </td>
                    <td className="px-3 py-2 text-gray-500 align-top">
                      {(erster.attachments || []).length === 0
                        ? '—'
                        : (erster.attachments || []).join(', ')}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};

export default Versandprotokoll;
