import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import Dashboard from './Dashboard';
import { Toaster } from './ui/toaster';
import { SPEICHER_NUR_MEINE, SPEICHER_REITER } from './dashboard/useDashboard';

// Dashboard mit Reitern je Bereich. Welche Reiter und Abschnitte es gibt,
// sagt der Server (AUDIT.md #131); ein Ladefehler meldet sich und laesst neu
// laden (Nachtrag zu #138), statt wie "keine Rechte" auszusehen.

const zeigen = (apiClient) => render(
  <MemoryRouter>
    <Dashboard apiClient={apiClient} />
    <Toaster />
  </MemoryRouter>,
);

const fehler = (status) => Object.assign(new Error(`HTTP ${status}`), { response: { status } });

/**
 * Attrappe fuer `apiClient.get` nach Pfad. Ein Wert ist die Antwort, eine
 * Liste wird der Reihe nach abgegeben (der letzte Eintrag bleibt), eine
 * Funktion bekommt die Konfiguration. Ein Error wird abgelehnt.
 */
const api = (routen) => {
  const zaehler = {};
  return {
    get: vi.fn((pfad, config) => {
      let wert = routen[pfad];
      if (Array.isArray(wert)) {
        const i = zaehler[pfad] || 0;
        zaehler[pfad] = i + 1;
        wert = wert[Math.min(i, wert.length - 1)];
      }
      if (typeof wert === 'function') wert = wert(config);
      if (wert === undefined) return Promise.reject(fehler(404));
      return wert instanceof Error ? Promise.reject(wert) : Promise.resolve({ data: wert });
    }),
  };
};

const bereiche = (...namen) => ({ bereiche: namen });
const aufrufe = (client, pfad) => client.get.mock.calls.filter(([p]) => p === pfad);

const VERKAUF = {
  bereich: 'verkauf',
  stand: '2026-12-02T08:00:00',
  zu_erledigen: [
    { schluessel: 'offene_anfragen', titel: 'Offene Anfragen', anzahl: 3, betrag: null, hinweis: 'ohne Angebot' },
    { schluessel: 'angebote_nachfassen', titel: 'Angebote nachfassen', anzahl: 0, betrag: null, hinweis: null },
    { schluessel: 'freigegeben_ohne_ab', titel: 'Freigegeben ohne AB', anzahl: 2, betrag: 12500, hinweis: null },
    { schluessel: 'neu_vom_server', titel: 'Etwas Neues', anzahl: 1, betrag: null, hinweis: null },
  ],
  kennzahlen: [
    { schluessel: 'umsatz_jahr', titel: 'Umsatz Jahr', wert: 84300, einheit: 'eur', vorjahr: 75000, hinweis: 'netto', zusatz: 'Jahr: 512.400 €' },
    { schluessel: 'menge', titel: 'Menge', wert: 412000, einheit: 'stueck', vorjahr: 0, hinweis: null },
    { schluessel: 'quote', titel: 'Abschlussquote', wert: null, einheit: 'prozent', vorjahr: null, hinweis: null },
  ],
};

afterEach(() => {
  vi.restoreAllMocks();
});

describe('Dashboard: Reiter', () => {
  it('zeigt genau die Reiter des Servers, der erste ist gewaehlt', async () => {
    const client = api({
      '/dashboard/bereiche': bereiche('verkauf', 'lager'),
      '/dashboard/bereich/verkauf': VERKAUF,
      '/dashboard/bereich/lager': { zu_erledigen: [], kennzahlen: [] },
    });
    zeigen(client);

    const verkauf = await screen.findByTestId('dashboard-tab-verkauf');
    expect(verkauf).toHaveTextContent('Verkauf');
    expect(screen.getByTestId('dashboard-tab-lager')).toHaveTextContent('Lager & Logistik');
    expect(screen.queryByTestId('dashboard-tab-ueberblick')).not.toBeInTheDocument();
    expect(screen.queryByTestId('dashboard-tab-buchhaltung')).not.toBeInTheDocument();
    expect(verkauf).toHaveAttribute('aria-selected', 'true');
    expect(await screen.findByTestId('dashboard-bereich-verkauf')).toBeInTheDocument();
    expect(client.get).toHaveBeenCalledWith('/dashboard/bereich/verkauf', { params: { nur_meine: true } });
  });

  it('merkt den gewaehlten Reiter und startet beim naechsten Mal dort', async () => {
    window.localStorage.setItem(SPEICHER_REITER, 'lager');
    const client = api({
      '/dashboard/bereiche': bereiche('verkauf', 'lager'),
      '/dashboard/bereich/verkauf': VERKAUF,
      '/dashboard/bereich/lager': { zu_erledigen: [], kennzahlen: [] },
    });
    zeigen(client);

    expect(await screen.findByTestId('dashboard-bereich-lager')).toBeInTheDocument();
    expect(screen.getByTestId('dashboard-tab-lager')).toHaveAttribute('aria-selected', 'true');
    // Ohne „Nur meine": nur der Verkauf kennt den Parameter.
    expect(client.get).toHaveBeenCalledWith('/dashboard/bereich/lager', undefined);
    expect(screen.queryByTestId('dashboard-nur-meine')).not.toBeInTheDocument();

    fireEvent.click(screen.getByTestId('dashboard-tab-verkauf'));
    expect(await screen.findByTestId('dashboard-bereich-verkauf')).toBeInTheDocument();
    expect(window.localStorage.getItem(SPEICHER_REITER)).toBe('verkauf');
  });

  it('ein gemerkter Reiter, den es nicht mehr gibt, faellt auf den ersten zurueck', async () => {
    window.localStorage.setItem(SPEICHER_REITER, 'buchhaltung');
    zeigen(api({
      '/dashboard/bereiche': bereiche('einkauf', 'lager'),
      '/dashboard/bereich/einkauf': { zu_erledigen: [] },
    }));
    expect(await screen.findByTestId('dashboard-bereich-einkauf')).toBeInTheDocument();
  });

  it('ein kaputter Speicher bricht nichts', async () => {
    vi.spyOn(window.Storage.prototype, 'getItem').mockImplementation(() => { throw new Error('gesperrt'); });
    vi.spyOn(window.Storage.prototype, 'setItem').mockImplementation(() => { throw new Error('voll'); });
    const client = api({
      '/dashboard/bereiche': bereiche('verkauf', 'lager'),
      '/dashboard/bereich/verkauf': VERKAUF,
      '/dashboard/bereich/lager': { zu_erledigen: [] },
    });
    zeigen(client);

    expect(await screen.findByTestId('dashboard-bereich-verkauf')).toBeInTheDocument();
    // Vorgabe „Nur meine", obwohl nichts gelesen werden konnte.
    expect(client.get).toHaveBeenCalledWith('/dashboard/bereich/verkauf', { params: { nur_meine: true } });
    fireEvent.click(screen.getByTestId('dashboard-tab-lager'));
    expect(await screen.findByTestId('dashboard-bereich-lager')).toBeInTheDocument();
  });

  it('ohne erlaubten Bereich sagt es das, statt leer zu bleiben', async () => {
    zeigen(api({ '/dashboard/bereiche': bereiche() }));
    expect(await screen.findByTestId('dashboard-ohne-kennzahlen')).toBeInTheDocument();
    expect(screen.queryByRole('tablist')).not.toBeInTheDocument();
  });
});

describe('Dashboard: Verkauf', () => {
  it('„Nur meine | Alle" laedt mit nur_meine neu und wird gemerkt', async () => {
    const client = api({
      '/dashboard/bereiche': bereiche('verkauf'),
      '/dashboard/bereich/verkauf': (config) => ({ ...VERKAUF, nur_meine: config.params.nur_meine }),
    });
    zeigen(client);
    const schalter = await screen.findByTestId('dashboard-nur-meine');
    expect(within(schalter).getByRole('button', { name: 'Nur meine' })).toHaveAttribute('aria-pressed', 'true');

    fireEvent.click(within(schalter).getByRole('button', { name: 'Alle' }));
    await waitFor(() => expect(client.get).toHaveBeenCalledWith(
      '/dashboard/bereich/verkauf', { params: { nur_meine: false } },
    ));
    expect(window.localStorage.getItem(SPEICHER_NUR_MEINE)).toBe('false');
    expect(within(schalter).getByRole('button', { name: 'Alle' })).toHaveAttribute('aria-pressed', 'true');
  });

  it('ein gemerktes „Alle" gilt beim naechsten Laden', async () => {
    window.localStorage.setItem(SPEICHER_NUR_MEINE, 'false');
    const client = api({ '/dashboard/bereiche': bereiche('verkauf'), '/dashboard/bereich/verkauf': VERKAUF });
    zeigen(client);
    await screen.findByTestId('dashboard-bereich-verkauf');
    expect(client.get).toHaveBeenCalledWith('/dashboard/bereich/verkauf', { params: { nur_meine: false } });
  });

  it('Leiste „Zu erledigen": Felder verlinken laut Tabelle, ein unbekannter Schluessel ohne Link', async () => {
    zeigen(api({ '/dashboard/bereiche': bereiche('verkauf'), '/dashboard/bereich/verkauf': VERKAUF }));

    const anfragen = await screen.findByTestId('dashboard-todo-offene_anfragen');
    expect(anfragen.tagName).toBe('A');
    expect(anfragen).toHaveAttribute('href', '/sales/inquiries');
    expect(anfragen).toHaveTextContent('3');
    expect(anfragen).toHaveTextContent('Offene Anfragen');
    // Hinweis und Betrag stehen beim Ueberfahren, nicht im Feld.
    expect(anfragen).toHaveAttribute('title', 'ohne Angebot');
    expect(anfragen).not.toHaveTextContent('ohne Angebot');

    const freigegeben = screen.getByTestId('dashboard-todo-freigegeben_ohne_ab');
    expect(freigegeben).toHaveAttribute('href', '/sales/quotes');
    expect(freigegeben).toHaveAttribute('title', '12.500 €');

    // Ein erledigter Punkt (0) steht nicht mehr da.
    expect(screen.queryByTestId('dashboard-todo-angebote_nachfassen')).not.toBeInTheDocument();

    const neu = screen.getByTestId('dashboard-todo-neu_vom_server');
    expect(neu.tagName).not.toBe('A');
    expect(neu).toHaveTextContent('Etwas Neues');
    expect(neu).not.toHaveAttribute('title');
    expect(screen.queryByTestId('dashboard-nichts-zu-erledigen')).not.toBeInTheDocument();
  });

  it('die Kennzahlen stehen ueber der Leiste, ohne Ueberschrift', async () => {
    zeigen(api({ '/dashboard/bereiche': bereiche('verkauf'), '/dashboard/bereich/verkauf': VERKAUF }));

    const bereich = await screen.findByTestId('dashboard-bereich-verkauf');
    const kennzahlen = within(bereich).getByTestId('dashboard-kennzahlen');
    const leiste = within(bereich).getByTestId('dashboard-zu-erledigen');
    const abschnitte = Array.from(bereich.children);
    expect(abschnitte.indexOf(kennzahlen)).toBe(0);
    expect(abschnitte.indexOf(leiste)).toBe(1);
    expect(screen.queryByText('Wie läuft es')).not.toBeInTheDocument();
    expect(within(leiste).getByText('Zu erledigen')).toBeInTheDocument();
  });

  it('Kennzahlen: Wert, Hinweis, Vorjahr und Zusatzzeile', async () => {
    zeigen(api({ '/dashboard/bereiche': bereiche('verkauf'), '/dashboard/bereich/verkauf': VERKAUF }));

    const umsatz = await screen.findByTestId('dashboard-kpi-umsatz_jahr');
    expect(umsatz).toHaveTextContent('Umsatz Jahr');
    expect(umsatz).toHaveTextContent('84.300 €');
    expect(umsatz).toHaveTextContent('netto');
    expect(within(umsatz).getByTestId('dashboard-kpi-vorjahr')).toHaveTextContent('+12 % zum Vorjahr');
    expect(within(umsatz).getByTestId('dashboard-kpi-zusatz')).toHaveTextContent('Jahr: 512.400 €');
    // Ohne `zusatz` keine leere Zeile.
    expect(within(screen.getByTestId('dashboard-kpi-menge')).queryByTestId('dashboard-kpi-zusatz'))
      .not.toBeInTheDocument();

    const menge = screen.getByTestId('dashboard-kpi-menge');
    expect(menge).toHaveTextContent('412.000 Stk.');
    expect(menge).toHaveTextContent('Vorjahr: –');

    expect(screen.getByTestId('dashboard-kpi-quote')).toHaveTextContent('–');
  });

  it('eine Dauer steht in Tagen', async () => {
    zeigen(api({
      '/dashboard/bereiche': bereiche('einkauf'),
      '/dashboard/bereich/einkauf': {
        kennzahlen: [
          { schluessel: 'lieferzeit_90', titel: 'Ø Lieferzeit', wert: 23.4, einheit: 'tage', hinweis: null },
          { schluessel: 'liefertreue_90', titel: 'Liefertreue', wert: null, einheit: 'prozent', hinweis: 'noch kein Wareneingang mit Datum' },
        ],
      },
    }));
    expect(await screen.findByTestId('dashboard-kpi-lieferzeit_90')).toHaveTextContent('23,4 Tage');
    const treue = screen.getByTestId('dashboard-kpi-liefertreue_90');
    expect(treue).toHaveTextContent('–');
    expect(treue).toHaveTextContent('noch kein Wareneingang mit Datum');
  });

  it('alles 0: „Nichts zu erledigen", kein Feld', async () => {
    zeigen(api({
      '/dashboard/bereiche': bereiche('verkauf'),
      '/dashboard/bereich/verkauf': {
        zu_erledigen: [{ schluessel: 'offene_anfragen', titel: 'Offene Anfragen', anzahl: 0, betrag: null, hinweis: null }],
      },
    }));
    expect(await screen.findByTestId('dashboard-nichts-zu-erledigen')).toHaveTextContent('Nichts zu erledigen');
    expect(screen.queryByTestId('dashboard-todo-offene_anfragen')).not.toBeInTheDocument();
  });
});

describe('Dashboard: fehlende Felder', () => {
  it('eine leere Antwort zeigt nichts und bricht nichts', async () => {
    zeigen(api({ '/dashboard/bereiche': bereiche('einkauf'), '/dashboard/bereich/einkauf': {} }));
    const bereich = await screen.findByTestId('dashboard-bereich-einkauf');
    expect(bereich).toBeEmptyDOMElement();
  });

  it('nur Kennzahlen, ohne „Zu erledigen"', async () => {
    zeigen(api({
      '/dashboard/bereiche': bereiche('einkauf'),
      '/dashboard/bereich/einkauf': {
        kennzahlen: [{ schluessel: 'x', titel: 'Offene Bestellungen', wert: 4, einheit: 'anzahl', hinweis: null }],
      },
    }));
    const karte = await screen.findByTestId('dashboard-kpi-x');
    expect(karte).toHaveTextContent('4');
    // Ohne Feld `vorjahr` kein Vergleich.
    expect(within(karte).queryByTestId('dashboard-kpi-vorjahr')).not.toBeInTheDocument();
    expect(screen.queryByTestId('dashboard-zu-erledigen')).not.toBeInTheDocument();
  });
});

describe('Dashboard: Ueberblick und Buchhaltung', () => {
  const UEBERBLICK = {
    bereich: 'ueberblick',
    stand: '2026-12-02T08:00:00',
    aufgaben_je_bereich: [
      { bereich: 'verkauf', anzahl: 7 }, { bereich: 'einkauf', anzahl: 0 },
      { bereich: 'buchhaltung', anzahl: 2 }, { bereich: 'lager', anzahl: 1 },
    ],
    // Der Server schickt im Überblick eine leere Liste - sie darf keinen
    // zweiten Kasten „Zu erledigen" erzeugen.
    zu_erledigen: [],
    kennzahlen: [],
    umsatz_12_monate: Array.from({ length: 12 }, (_, i) => ({
      monat: `2026-${String(i + 1).padStart(2, '0')}`, netto: (i + 1) * 10000,
    })),
    top_kunden: [{ kunde_id: 'k1', name: 'Muster GmbH', netto: 120000 }],
  };

  it('zeigt Aufgaben je Bereich, Umsatz und Top-Kunden; ein Klick wechselt den Reiter', async () => {
    const client = api({
      '/dashboard/bereiche': bereiche('ueberblick', 'verkauf', 'lager'),
      '/dashboard/bereich/ueberblick': UEBERBLICK,
      '/dashboard/bereich/verkauf': VERKAUF,
    });
    zeigen(client);

    const zeile = await screen.findByTestId('dashboard-aufgaben-verkauf');
    expect(zeile.tagName).toBe('BUTTON');
    expect(zeile).toHaveTextContent('7');
    expect(zeile).toHaveTextContent('Verkauf');
    expect(zeile).toHaveAttribute('title', 'Verkauf: 7 Aufgaben');
    expect(screen.getByTestId('dashboard-aufgaben-lager'))
      .toHaveAttribute('title', 'Lager & Logistik: 1 Aufgabe');
    // Die Buchhaltung hat hier keinen Reiter: nur Text, kein Knopf.
    const buchhaltung = screen.getByTestId('dashboard-aufgaben-buchhaltung');
    expect(buchhaltung.tagName).not.toBe('BUTTON');
    expect(buchhaltung).toHaveTextContent('2');
    // Ein Bereich ohne offene Aufgabe steht nicht in der Leiste.
    expect(screen.queryByTestId('dashboard-aufgaben-einkauf')).not.toBeInTheDocument();
    expect(screen.queryByTestId('dashboard-nichts-zu-erledigen')).not.toBeInTheDocument();
    expect(screen.getByText('Umsatz netto, letzte 12 Monate')).toBeInTheDocument();
    expect(screen.getByTestId('dashboard-umsatz-2026-03')).toHaveTextContent('Mär');
    expect(screen.getByTestId('dashboard-umsatz-2026-03')).toHaveTextContent('30');
    expect(screen.getByText('Top 5 Kunden 2026')).toBeInTheDocument();
    expect(screen.getByTestId('dashboard-top-kunden')).toHaveTextContent('Muster GmbH');
    expect(screen.getByTestId('dashboard-top-kunden')).toHaveTextContent('120.000 €');

    fireEvent.click(zeile);
    expect(await screen.findByTestId('dashboard-bereich-verkauf')).toBeInTheDocument();
    expect(screen.getByTestId('dashboard-tab-verkauf')).toHaveAttribute('aria-selected', 'true');
    expect(window.localStorage.getItem(SPEICHER_REITER)).toBe('verkauf');
  });

  it('Verkauf und Einkauf zeigen ihren Verlauf und ihre Rangliste', async () => {
    const monate = Array.from({ length: 12 }, (_, i) => ({
      monat: `2026-${String(i + 1).padStart(2, '0')}`, netto: (i + 1) * 1000,
    }));
    const client = api({
      '/dashboard/bereiche': bereiche('verkauf', 'einkauf'),
      '/dashboard/bereich/verkauf': {
        stand: '2026-12-02T08:00:00',
        auftragseingang_12_monate: monate,
        top_kunden_auftrag: [{ kunde_id: 'k1', name: 'Muster GmbH', netto: 92000 }],
      },
      '/dashboard/bereich/einkauf': {
        stand: '2026-12-02T08:00:00',
        bestellvolumen_12_monate: monate,
        top_lieferanten: [],
      },
    });
    zeigen(client);

    expect(await screen.findByText('Auftragseingang netto, letzte 12 Monate')).toBeInTheDocument();
    expect(screen.getByTestId('dashboard-auftragseingang-2026-03')).toHaveTextContent('3');
    const rangliste = screen.getByTestId('dashboard-top-kunden-auftrag');
    expect(rangliste).toHaveTextContent('Top 5 Kunden 2026');
    expect(rangliste).toHaveTextContent('nach Auftragseingang, netto');
    expect(rangliste).toHaveTextContent('92.000 €');
    expect(screen.queryByTestId('dashboard-top-kunden')).not.toBeInTheDocument();

    fireEvent.click(screen.getByTestId('dashboard-tab-einkauf'));
    expect(await screen.findByText('Bestellvolumen netto, letzte 12 Monate')).toBeInTheDocument();
    expect(screen.getByTestId('dashboard-top-lieferanten'))
      .toHaveTextContent('Noch keine Bestellung in diesem Jahr.');
  });

  it('Buchhaltung zeigt offene Posten nach Alter', async () => {
    zeigen(api({
      '/dashboard/bereiche': bereiche('buchhaltung'),
      '/dashboard/bereich/buchhaltung': {
        op_alter: [
          { bereich: '0-30', betrag: 20000, anzahl: 4 },
          { bereich: 'ueber-90', betrag: 5000, anzahl: 1 },
        ],
      },
    }));
    expect(await screen.findByText('Offene Posten nach Alter')).toBeInTheDocument();
    expect(screen.getByTestId('dashboard-op-0-30')).toHaveTextContent('0–30 Tage');
    expect(screen.getByTestId('dashboard-op-0-30')).toHaveTextContent('20.000 €');
    expect(screen.getByTestId('dashboard-op-ueber-90')).toHaveTextContent('über 90 Tage');
  });
});

describe('Dashboard: Ladefehler', () => {
  it('scheitern die Reiter, meldet es sich und laesst neu laden', async () => {
    const client = api({
      '/dashboard/bereiche': [fehler(500), bereiche('verkauf')],
      '/dashboard/bereich/verkauf': VERKAUF,
    });
    zeigen(client);

    expect(await screen.findByTestId('dashboard-ladefehler')).toBeInTheDocument();
    // `findAll`: Radix legt den Toast-Text für Screenreader kurz ein zweites
    // Mal an (2026-10-12).
    expect((await screen.findAllByText(/Die Kennzahlen konnten nicht geladen werden\. Bitte/)).length).toBeGreaterThan(0);
    expect(screen.queryByTestId('dashboard-ohne-kennzahlen')).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Erneut laden/ }));
    expect(await screen.findByTestId('dashboard-bereich-verkauf')).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByTestId('dashboard-ladefehler')).not.toBeInTheDocument());
    expect(aufrufe(client, '/dashboard/bereiche')).toHaveLength(2);
  });

  it('scheitert ein Bereich, laedt „Erneut laden" diesen Bereich', async () => {
    const client = api({
      '/dashboard/bereiche': bereiche('verkauf'),
      '/dashboard/bereich/verkauf': [fehler(500), VERKAUF],
    });
    zeigen(client);

    expect(await screen.findByTestId('dashboard-ladefehler')).toBeInTheDocument();
    expect(screen.getByTestId('dashboard-tab-verkauf')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Erneut laden/ }));
    expect(await screen.findByTestId('dashboard-bereich-verkauf')).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByTestId('dashboard-ladefehler')).not.toBeInTheDocument());
    expect(aufrufe(client, '/dashboard/bereiche')).toHaveLength(1);
    expect(aufrufe(client, '/dashboard/bereich/verkauf')).toHaveLength(2);
  });

  it('ein 403 auf einen Bereich laedt die Reiter neu', async () => {
    const client = api({
      '/dashboard/bereiche': [bereiche('verkauf', 'lager'), bereiche('lager')],
      '/dashboard/bereich/verkauf': fehler(403),
      '/dashboard/bereich/lager': { zu_erledigen: [] },
    });
    zeigen(client);

    expect(await screen.findByTestId('dashboard-bereich-lager')).toBeInTheDocument();
    expect(screen.queryByTestId('dashboard-tab-verkauf')).not.toBeInTheDocument();
    expect(aufrufe(client, '/dashboard/bereiche')).toHaveLength(2);
    expect(screen.queryByTestId('dashboard-ladefehler')).not.toBeInTheDocument();
  });

  it('bleibt es nach dem Neuladen beim 403, steht der Ladefehler da statt einer Schleife', async () => {
    const client = api({
      '/dashboard/bereiche': bereiche('verkauf'),
      '/dashboard/bereich/verkauf': fehler(403),
    });
    zeigen(client);

    expect(await screen.findByTestId('dashboard-ladefehler')).toBeInTheDocument();
    expect(aufrufe(client, '/dashboard/bereiche')).toHaveLength(2);
    expect(aufrufe(client, '/dashboard/bereich/verkauf')).toHaveLength(2);
  });
});
