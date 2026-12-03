import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { Bell, ChevronRight } from 'lucide-react';
import apiClientStandard from '../../utils/apiClient';
import { Popover, PopoverContent, PopoverTrigger } from '../ui/popover';
import { formatAnzahl } from './format';
import { titelFuer } from './useDashboard';
import useAufgabenGlocke from './useAufgabenGlocke';
import { iconFuer, zielFuer } from './ziele';

/**
 * Die Glocke im Kopf (seit 2026-12-03): Zahl der dringenden Aufgaben aus den
 * Dashboards, ein Klick öffnet die Liste je Bereich. Was dringend ist und wie
 * gezählt wird, sagt der Server (`GET /dashboard/glocke`, nur Zeilen mit
 * Anzahl > 0); hier steht nur die Darstellung. Ziele und Symbole wie im
 * Dashboard (`ziele.js`).
 */
export const DASHBOARD_PFAD = '/dashboard';

/** Text der Zahl an der Glocke: leer bei 0, über 99 „99+". */
export const zahlText = (anzahl) => {
  const n = Number(anzahl) || 0;
  if (n <= 0) return '';
  return n > 99 ? '99+' : String(n);
};

/** „HH:MM" aus dem Stand des Servers, leer ohne lesbaren Wert. */
export const standText = (stand) => {
  if (!stand) return '';
  const zeit = new Date(stand);
  if (Number.isNaN(zeit.getTime())) return '';
  return zeit.toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit' });
};

const gruppenTitel = (bereich, nurMeine) => {
  const titel = titelFuer(bereich);
  if (bereich !== 'verkauf') return titel;
  return `${titel} · ${nurMeine ? 'nur meine' : 'alle'}`;
};

const Zeile = ({ eintrag, onWahl }) => {
  const Icon = iconFuer(eintrag.schluessel);
  const ziel = zielFuer(eintrag.schluessel);
  const inhalt = (
    <>
      <Icon className="h-4 w-4 flex-shrink-0 text-[#86154B]" aria-hidden="true" />
      <span className="min-w-0 flex-1 text-sm text-gray-900">{eintrag.titel}</span>
      <span className="text-sm font-semibold text-gray-900">{formatAnzahl(eintrag.anzahl)}</span>
      <ChevronRight
        className={`h-4 w-4 flex-shrink-0 ${ziel ? 'text-gray-400' : 'invisible'}`}
        aria-hidden="true"
      />
    </>
  );
  const klasse = 'flex items-center gap-3 px-4 py-2';
  return (
    <li>
      {ziel ? (
        <Link
          to={ziel}
          onClick={onWahl}
          className={`${klasse} hover:bg-gray-50 focus:bg-gray-50 focus:outline-none`}
          data-testid={`aufgaben-zeile-${eintrag.schluessel}`}
        >
          {inhalt}
        </Link>
      ) : (
        <div className={klasse} data-testid={`aufgaben-zeile-${eintrag.schluessel}`}>
          {inhalt}
        </div>
      )}
    </li>
  );
};

const Inhalt = ({ daten, fehler, erneut, schliessen }) => {
  if (fehler) {
    return (
      <div className="px-4 py-3 text-sm text-gray-600" data-testid="aufgaben-glocke-fehler">
        <p>Aufgaben konnten nicht geladen werden</p>
        <button
          type="button"
          onClick={erneut}
          className="mt-1 text-sm font-medium text-[#86154B] hover:underline"
          data-testid="aufgaben-glocke-erneut"
        >
          Erneut versuchen
        </button>
      </div>
    );
  }
  if (!daten) {
    return <p className="px-4 py-3 text-sm text-gray-500">Wird geladen …</p>;
  }
  const bereiche = Array.isArray(daten.bereiche) ? daten.bereiche : [];
  const gruppen = bereiche
    .map((b) => ({ ...b, eintraege: (b.eintraege || []).filter((e) => Number(e.anzahl) > 0) }))
    .filter((b) => b.eintraege.length > 0);
  if (gruppen.length === 0) {
    return (
      <p className="px-4 py-3 text-sm text-gray-500" data-testid="aufgaben-glocke-leer">
        Nichts zu erledigen
      </p>
    );
  }
  return (
    <div className="max-h-[60vh] overflow-y-auto py-1">
      {gruppen.map((gruppe) => (
        <section key={gruppe.bereich} data-testid={`aufgaben-gruppe-${gruppe.bereich}`}>
          <h3 className="px-4 pt-2 pb-1 text-xs font-medium text-gray-500">
            {gruppenTitel(gruppe.bereich, daten.nur_meine)}
          </h3>
          <ul>
            {gruppe.eintraege.map((eintrag) => (
              <Zeile key={eintrag.schluessel} eintrag={eintrag} onWahl={schliessen} />
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
};

const AufgabenGlocke = ({ apiClient = apiClientStandard, mobil = false }) => {
  const { daten, fehler, erneut } = useAufgabenGlocke({ apiClient });
  const [offen, setOffen] = useState(false);
  const schliessen = () => setOffen(false);

  const anzahl = Number(daten?.anzahl) || 0;
  const zahl = zahlText(anzahl);
  const stand = standText(daten?.stand);
  // Unter 768 px fast die volle Breite; `collisionPadding` hält den Rand frei.
  const breite = mobil ? 'w-[calc(100vw-1.5rem)] max-w-[calc(100vw-1.5rem)]' : 'w-96';

  return (
    <Popover open={offen} onOpenChange={setOffen}>
      <PopoverTrigger asChild>
        <button
          type="button"
          aria-label={daten ? `Aufgaben (${anzahl})` : 'Aufgaben'}
          className="relative p-2 text-gray-400 hover:text-gray-600 rounded-md hover:bg-gray-100 flex-shrink-0"
          data-testid="aufgaben-glocke"
        >
          <Bell className="h-5 w-5" />
          {zahl && (
            <span
              className="absolute -top-0.5 -right-0.5 min-w-[1.25rem] h-5 px-1 rounded-full bg-[#86154B] text-white text-[11px] font-semibold leading-5 text-center"
              aria-hidden="true"
              data-testid="aufgaben-glocke-zahl"
            >
              {zahl}
            </span>
          )}
        </button>
      </PopoverTrigger>
      <PopoverContent
        align="end"
        collisionPadding={12}
        className={`${breite} p-0 bg-white`}
        data-testid="aufgaben-glocke-fenster"
      >
        <div className="flex items-baseline justify-between gap-3 border-b border-gray-100 px-4 py-3">
          <h2 className="text-sm font-semibold text-gray-900">Zu erledigen</h2>
          {stand && <span className="text-xs text-gray-500">Stand {stand}</span>}
        </div>
        <Inhalt daten={daten} fehler={fehler} erneut={erneut} schliessen={schliessen} />
        <div className="border-t border-gray-100 px-4 py-2">
          <Link
            to={DASHBOARD_PFAD}
            onClick={schliessen}
            className="text-sm font-medium text-[#86154B] hover:underline"
            data-testid="aufgaben-glocke-dashboard"
          >
            Zum Dashboard
          </Link>
        </div>
      </PopoverContent>
    </Popover>
  );
};

export default AufgabenGlocke;
