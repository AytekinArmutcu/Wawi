import { render, renderHook, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  STATUS, TON, VORGANG, anzeigeOptionen, anzeigeWort, belegAnzeige, statusKlasse, statusLabel,
  statusOptionen, statusSortwert, vorgangKlasse, vorgangLabel, vorgangRang,
} from './belegStatus';
import { StatusBadge } from './StatusBadge';
import { useTableSort } from './useTableSort';
import { useVorgaenge } from './useVorgaenge';
import apiClient from '../../utils/apiClient';

vi.mock('../../utils/apiClient', () => ({ default: { get: vi.fn() } }));

// Gleicher Status, gleiche Farbe - auf jeder Seite (2026-10-12). Vorher legte
// jeder Bildschirm seine Farben selbst fest.

describe('belegStatus', () => {
  it('jeder Status und jede Vorgangsstufe hat einen bekannten Ton', () => {
    for (const [, ton] of [...Object.values(STATUS), ...Object.values(VORGANG)]) {
      expect(TON[ton]).toBeTruthy();
    }
  });

  it('pending heißt überall „Entwurf" (grau wie draft)', () => {
    expect(statusLabel('pending')).toBe('Entwurf');
    expect(statusKlasse('pending')).toBe(statusKlasse('draft'));
  });

  it('delivered (Bestellung) heißt „Angeliefert", „Geliefert" bleibt die Vorgangsstufe', () => {
    expect(statusLabel('delivered')).toBe('Angeliefert');
    expect(statusKlasse('delivered')).toBe(TON.lila);
    expect(vorgangLabel('geliefert')).toBe('Geliefert');
  });

  it('dieselbe Aussage hat dasselbe Aussehen', () => {
    expect(statusKlasse('approved')).toBe(statusKlasse('confirmed'));
    expect(statusKlasse('cancelled')).toBe(statusKlasse('storniert'));
    // Blau hieß früher im Einkauf „Bestellt" - jetzt hat Bestellt seine eigene Farbe.
    expect(statusKlasse('ordered')).not.toBe(statusKlasse('sent'));
  });

  // Seit 2026-12-04: Farbton = Thema, Füllung = Stufe. Vorher teilten sich 20
  // Wörter neun Farben, „Versendet" und „Angeboten" sahen gleich aus.
  describe('jedes Wort sieht anders aus', () => {
    const wortZuTon = {};
    for (const [wort, ton] of [...Object.values(STATUS), ...Object.values(VORGANG)]) {
      (wortZuTon[wort] ||= new Set()).add(ton);
    }
    // Dieselbe Aussage an verschiedenen Belegen darf gleich aussehen.
    const GLEICHE_AUSSAGE = [
      ['Freigegeben', 'Angenommen', 'Bestätigt'],   // zugesagt: Angebot, Altstatus, AB
      ['Bestellt', 'In Bestellung'],                // Status und Vorgangsstufe
      ['Im Einkauf', 'In Prüfung'],                 // wartet bei uns
    ];

    it('ein Wort hat überall denselben Ton (Status und Vorgangsstufe)', () => {
      for (const [wort, toene] of Object.entries(wortZuTon)) {
        expect([wort, [...toene]]).toEqual([wort, [[...toene][0]]]);
      }
    });

    it('zwei Wörter teilen kein Aussehen - außer bei derselben Aussage', () => {
      const gruppe = (wort) => GLEICHE_AUSSAGE.find((g) => g.includes(wort))?.[0] ?? wort;
      const jeTon = {};
      for (const [wort, toene] of Object.entries(wortZuTon)) {
        (jeTon[[...toene][0]] ||= new Set()).add(gruppe(wort));
      }
      for (const [ton, woerter] of Object.entries(jeTon)) {
        expect([ton, [...woerter]]).toEqual([ton, [[...woerter][0]]]);
      }
    });

    it('der gemeldete Fall: Versendet, Angeboten, Im Angebot und Berechnet sind vier Aussehen', () => {
      const vier = [statusKlasse('sent'), statusKlasse('quoted'), vorgangKlasse('im_angebot'), vorgangKlasse('berechnet')];
      expect(new Set(vier).size).toBe(4);
    });

    it('kräftig sind nur echte Endstände', () => {
      const kraeftig = Object.entries(wortZuTon)
        .filter(([, toene]) => [...toene][0].endsWith('_voll')).map(([wort]) => wort).sort();
      expect(kraeftig).toEqual(['Abgeschlossen', 'Bezahlt', 'Geliefert', 'Geschlossen', 'Konvertiert', 'Überfällig']);
    });

    it('der Rahmen verändert die Größe der Pille nicht (ring nach innen, kein border)', () => {
      for (const ton of ['lila_rahmen', 'rot_rahmen']) {
        expect(TON[ton]).toContain('ring-inset');
        expect(TON[ton]).not.toMatch(/\bborder\b/);
      }
      expect(statusKlasse('partially_delivered')).toBe(TON.lila_rahmen);
      expect(statusKlasse('cancelled')).toBe(TON.rot_rahmen);
    });
  });

  it('ein unbekannter Status ist grau und behält sein Wort - nie rot', () => {
    expect(statusKlasse('irgendwas')).toBe(TON.grau);
    expect(statusKlasse('irgendwas')).not.toContain('red');
    expect(statusLabel('irgendwas')).toBe('irgendwas');
    expect(statusLabel(undefined)).toBe('');
  });

  it('Auswahllisten nehmen dieselben Wörter', () => {
    expect(statusOptionen(['pending', 'ordered'])).toEqual([
      { value: 'pending', label: 'Entwurf' }, { value: 'ordered', label: 'Bestellt' },
    ]);
  });
});

describe('StatusBadge', () => {
  it('zeigt Wort und Farbe des Status', () => {
    render(<StatusBadge status="approved" />);
    const badge = screen.getByText('Freigegeben');
    expect(badge.className).toContain('bg-green-100');
  });
});

describe('Vorgangsstufen', () => {
  it('kennt die Stufen vor dem Angebot (seit 2026-12-01)', () => {
    expect(vorgangLabel('angefragt')).toBe('Entwurf');
    expect(vorgangLabel('im_einkauf')).toBe('Im Einkauf');
    expect(vorgangLabel('im_angebot')).toBe('Im Angebot');
    expect(vorgangLabel('in_bestellung')).toBe('In Bestellung');
    expect(vorgangKlasse('angefragt')).toBe(TON.grau);
    expect(vorgangKlasse('im_einkauf')).toBe(TON.gelb);
    expect(vorgangKlasse('im_angebot')).toBe(TON.pink_mittel);
    expect(vorgangKlasse('in_bestellung')).toBe(TON.petrol);
  });

  it('die Reihenfolge der Schlüssel ist die Treppe', () => {
    expect(Object.keys(VORGANG)).toEqual([
      'angefragt', 'im_einkauf', 'im_angebot', 'in_bestellung',
      'teilgeliefert', 'geliefert', 'berechnet', 'ueberfaellig', 'bezahlt', 'abgelehnt',
      'zusammengefuehrt',
    ]);
    expect(vorgangRang('angefragt')).toBe(0);
    expect(vorgangRang('im_einkauf')).toBe(1);
    expect(vorgangRang('in_bestellung')).toBeGreaterThan(vorgangRang('im_angebot'));
    expect(vorgangRang('bezahlt')).toBeGreaterThan(vorgangRang('berechnet'));
  });

  it('eine unbekannte Stufe hat keinen Rang und steht grau mit ihrem Schlüssel da', () => {
    expect(vorgangRang('gibt_es_nicht')).toBeNull();
    expect(vorgangRang(undefined)).toBeNull();
    expect(vorgangKlasse('gibt_es_nicht')).toBe(TON.grau);
    expect(vorgangLabel('gibt_es_nicht')).toBe('gibt_es_nicht');
    expect(vorgangLabel(undefined)).toBe('');
  });
});

// Eine Pille je Beleg (2026-12-01): der vorderste Beleg zeigt seinen eigenen
// Status, die Belege davor, wohin der Vorgang weitergegangen ist.
describe('belegAnzeige', () => {
  it.each([
    ['Anfrage', 'draft', 'im_einkauf', 'Im Einkauf', true],
    ['Anfrage', 'converted', 'im_angebot', 'Im Angebot', true],
    ['Anfrage', 'draft', 'in_bestellung', 'In Bestellung', true],
    ['Anfrage', 'draft', 'angefragt', 'Entwurf', false],
    ['Einkaufsanfrage', 'pending', 'im_einkauf', 'Entwurf', false],
    ['Einkaufsanfrage', 'draft', 'im_einkauf', 'Entwurf', false],
    ['Einkaufsanfrage', 'sent', 'im_einkauf', 'Versendet', false],
    ['Einkaufsanfrage', 'quoted', 'im_angebot', 'Im Angebot', true],
    ['Angebot', 'draft', 'im_angebot', 'Entwurf', false],
    ['Angebot', 'sent', 'im_angebot', 'Versendet', false],
    // Auch mit AB ohne Bestellung bleibt der Vorgang beim Angebot.
    ['Angebot', 'approved', 'im_angebot', 'Freigegeben', false],
    ['Angebot', 'approved', 'in_bestellung', 'In Bestellung', true],
    ['Angebot', 'ordered', 'in_bestellung', 'In Bestellung', true],
    ['Bestellung', 'draft', 'in_bestellung', 'Entwurf', false],
    ['Bestellung', 'pending', 'in_bestellung', 'Entwurf', false],
    ['Bestellung', 'ordered', 'in_bestellung', 'Bestellt', false],
    ['Bestellung', 'ordered', 'geliefert', 'Geliefert', true],
    ['Bestellung', 'ordered', 'teilgeliefert', 'Teilgeliefert', true],
    // Angeliefert = vom Lieferanten bei uns; Geliefert = beim Kunden (Stufe).
    ['Bestellung', 'delivered', 'in_bestellung', 'Angeliefert', false],
    ['Bestellung', 'delivered', 'geliefert', 'Geliefert', true],
    ['AB', 'confirmed', 'in_bestellung', 'Bestätigt', false],
    ['AB', 'sent', 'im_angebot', 'Versendet', false],
    ['AB', 'confirmed', 'bezahlt', 'Bezahlt', true],
    ['AB', 'confirmed', 'ueberfaellig', 'Überfällig', true],
    // Eigene Endstände gewinnen immer.
    ['Angebot', 'rejected', 'in_bestellung', 'Abgelehnt', false],
    ['Angebot', 'merged', 'im_angebot', 'Zusammengeführt', false],
    ['Angebot', 'merged', 'bezahlt', 'Zusammengeführt', false],
    ['Bestellung', 'cancelled', 'geliefert', 'Storniert', false],
    ['Einkaufsanfrage', 'cancelled', 'im_angebot', 'Storniert', false],
    // Abgelehnt/zusammengeführt stehen auf der Ebene des Angebots.
    ['Anfrage', 'draft', 'abgelehnt', 'Abgelehnt', true],
    ['Einkaufsanfrage', 'quoted', 'zusammengefuehrt', 'Zusammengeführt', true],
    // Ohne Stufe: der eigene Status, pending auch dort als Entwurf.
    ['Angebot', 'approved', undefined, 'Freigegeben', false],
    ['Einkaufsanfrage', 'pending', undefined, 'Entwurf', false],
    // Unbekannte Belegart oder unbekannte Stufe: der eigene Status.
    ['', 'sent', 'bezahlt', 'Versendet', false],
    ['Angebot', 'sent', 'gibt_es_nicht', 'Versendet', false],
  ])('%s %s + %s -> %s', (belegart, status, stufe, wort, vomVorgang) => {
    const anzeige = belegAnzeige(belegart, status, stufe);
    expect(anzeige.label).toBe(wort);
    expect(anzeige.vomVorgang).toBe(vomVorgang);
    expect(anzeige.klasse).toBe(vomVorgang ? vorgangKlasse(stufe) : statusKlasse(status));
  });

  it('pending steht in der Pille wie überall als „Entwurf" (grau)', () => {
    expect(belegAnzeige('Einkaufsanfrage', 'pending', null).klasse).toBe(TON.grau);
    expect(belegAnzeige('Einkaufsanfrage', 'pending', null).label).toBe(statusLabel('pending'));
  });

  it('ohne Status zeigt sie die Stufe (Projektfenster), ohne beides nichts', () => {
    expect(belegAnzeige(undefined, undefined, 'bezahlt')).toMatchObject(
      { label: 'Bezahlt', vomVorgang: true });
    expect(belegAnzeige('Angebot', undefined, undefined)).toBeNull();
    expect(belegAnzeige()).toBeNull();
  });

  it('anzeigeWort liest die Stufe über die Projektnummer', () => {
    const vorgaenge = { 'PRJ-1': 'in_bestellung' };
    expect(anzeigeWort(vorgaenge, { status: 'approved', project_number: 'PRJ-1' }, 'Angebot'))
      .toBe('In Bestellung');
    expect(anzeigeWort(vorgaenge, { status: 'approved', project_number: 'PRJ-2' }, 'Angebot'))
      .toBe('Freigegeben');
    expect(anzeigeWort({}, {}, 'Angebot')).toBe('');
  });
});

describe('statusSortwert', () => {
  const VORGAENGE = {
    'PRJ-1': 'in_bestellung', 'PRJ-2': 'im_angebot', 'PRJ-3': 'im_angebot', 'PRJ-4': 'bezahlt',
  };
  const BELEGE = [
    { nr: 'ohne-pille', project_number: null },
    { nr: 'in-bestellung', project_number: 'PRJ-1', status: 'approved' },
    { nr: 'versendet', project_number: 'PRJ-3', status: 'sent' },
    { nr: 'abgelehnt', project_number: 'PRJ-1', status: 'rejected' },
    { nr: 'entwurf', project_number: 'PRJ-2', status: 'draft' },
    { nr: 'bezahlt', project_number: 'PRJ-4', status: 'ordered' },
    { nr: 'zusammengefuehrt', project_number: 'PRJ-2', status: 'merged' },
    { nr: 'freigegeben-ohne-stufe', project_number: 'PRJ-9', status: 'approved' },
  ];
  const sortiert = (dir) => {
    const { result } = renderHook(() => useTableSort(
      BELEGE, { status: (b) => statusSortwert(VORGAENGE, b, 'Angebot') }, 'status', dir,
    ));
    return result.current.sorted.map((b) => b.nr);
  };

  it('sortiert nach der angezeigten Pille', () => {
    expect(statusSortwert(VORGAENGE, BELEGE[1], 'Angebot')[1]).toBe('In Bestellung');
    expect(statusSortwert(VORGAENGE, BELEGE[4], 'Angebot')[1]).toBe('Entwurf');
    expect(statusSortwert({}, BELEGE[0], 'Angebot')).toEqual([null, '']);
  });

  it('eigene Status, dann die Stufen, dann die Endstände; ohne Pille unten', () => {
    expect(sortiert('asc')).toEqual([
      'entwurf', 'versendet', 'freigegeben-ohne-stufe', 'in-bestellung', 'bezahlt',
      'abgelehnt', 'zusammengefuehrt', 'ohne-pille',
    ]);
  });

  it('absteigend dreht die Reihenfolge, ohne Pille bleibt unten', () => {
    expect(sortiert('desc')).toEqual([
      'zusammengefuehrt', 'abgelehnt', 'bezahlt', 'in-bestellung', 'freigegeben-ohne-stufe',
      'versendet', 'entwurf', 'ohne-pille',
    ]);
  });
});

describe('anzeigeOptionen', () => {
  const VORGAENGE = { 'PRJ-1': 'in_bestellung', 'PRJ-2': 'im_angebot' };
  const BELEGE = [
    { project_number: 'PRJ-1', status: 'approved' },
    { project_number: 'PRJ-2', status: 'rejected' },
    { project_number: 'PRJ-2', status: 'sent' },
    { project_number: 'PRJ-1', status: 'ordered' },
    { project_number: 'PRJ-2', status: 'draft' },
    { project_number: 'PRJ-3', status: 'draft' },
    {},
  ];

  it('die vorkommenden Wörter in Sortierreihenfolge, ohne Dubletten', () => {
    expect(anzeigeOptionen(BELEGE, 'Angebot', VORGAENGE)).toEqual(
      ['Entwurf', 'Versendet', 'In Bestellung', 'Abgelehnt'],
    );
  });

  it('draft und pending ergeben ein „Entwurf" und stehen nebeneinander', () => {
    const belege = [
      { status: 'ordered' }, { status: 'pending' }, { status: 'delivered' }, { status: 'draft' },
    ];
    expect(anzeigeOptionen(belege, 'Bestellung', {})).toEqual(['Entwurf', 'Bestellt', 'Angeliefert']);
    const [draft, pending, ordered] = ['draft', 'pending', 'ordered']
      .map((status) => statusSortwert({}, { status }, 'Bestellung')[0]);
    expect(pending - draft).toBe(1);
    expect(ordered).toBeGreaterThan(pending);
  });

  it('ein gewählter Wert, der nicht mehr vorkommt, bleibt stehen', () => {
    expect(anzeigeOptionen(BELEGE, 'Angebot', VORGAENGE, 'Bezahlt')).toEqual(
      ['Entwurf', 'Versendet', 'In Bestellung', 'Abgelehnt', 'Bezahlt'],
    );
    expect(anzeigeOptionen(BELEGE, 'Angebot', VORGAENGE, 'all')).toHaveLength(4);
    expect(anzeigeOptionen([], 'Angebot', {}, 'Entwurf')).toEqual(['Entwurf']);
  });
});

describe('useVorgaenge', () => {
  afterEach(() => vi.clearAllMocks());

  it('eine Übersicht fragt einmal, jede Projektnummer nur einmal', async () => {
    apiClient.get.mockResolvedValue({ data: { vorgaenge: { 'PRJ-1': 'bestellt' } } });
    const { result } = renderHook(() => useVorgaenge(['PRJ-2', 'PRJ-1', null, 'PRJ-1']));
    await waitFor(() => expect(result.current).toEqual({ 'PRJ-1': 'bestellt' }));
    expect(apiClient.get).toHaveBeenCalledTimes(1);
    expect(apiClient.get).toHaveBeenCalledWith('/vorgaenge', { params: { projekte: 'PRJ-1,PRJ-2' } });
  });

  it('ohne Projektnummer fragt es gar nicht', () => {
    renderHook(() => useVorgaenge([undefined]));
    expect(apiClient.get).not.toHaveBeenCalled();
  });

  it('ohne Rechte bleibt es still und leer', async () => {
    const fehler = vi.spyOn(console, 'error').mockImplementation(() => {});
    apiClient.get.mockRejectedValue({ response: { status: 403 } });
    const { result } = renderHook(() => useVorgaenge(['PRJ-1']));
    await waitFor(() => expect(apiClient.get).toHaveBeenCalled());
    expect(result.current).toEqual({});
    expect(fehler).not.toHaveBeenCalled();
    fehler.mockRestore();
  });
});
