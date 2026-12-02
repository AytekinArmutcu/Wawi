import { describe, expect, it } from 'vitest';
import {
  imFilter, istAusgeblendet, ordnerFiltern, ordnerZaehler, ordnerZuordnung, regelPasst,
  wirksamerOrdner,
} from './ordnerRegel';
import { ORDNERARTEN, VORGANG_EINTRAEGE } from './ordnerArten';
import { STATUS, VORGANG } from '../belegStatus';

// Ordner in Leistenreihenfolge.
const ENTWUERFE = { id: 'o-entwurf', name: 'Entwürfe', regel_art: 'status', regel_werte: ['draft'] };
const ALLE_OFFENEN = { id: 'o-offen', name: 'Offen', regel_art: 'status', regel_werte: ['draft', 'sent'] };
const BESTELLT = { id: 'o-bestellt', name: 'In Bestellung', regel_art: 'vorgang', regel_werte: ['in_bestellung'] };
const ARCHIV = {
  id: 'o-archiv', name: 'Archiv', regel_art: 'status', regel_werte: ['rejected'], ausblenden: true,
};
const HAND = { id: 'o-hand', name: 'Von Hand' };
const ORDNER = [ENTWUERFE, ALLE_OFFENEN, BESTELLT, ARCHIV, HAND];

const beleg = (id, status, extra = {}) => ({ id, status, ...extra });

describe('regelPasst', () => {
  it('Belegstatus: der Status steht in den Werten', () => {
    expect(regelPasst(ENTWUERFE, beleg('a', 'draft'), {})).toBe(true);
    expect(regelPasst(ENTWUERFE, beleg('a', 'sent'), {})).toBe(false);
  });

  it('Vorgangsstand: die Stufe des Projekts steht in den Werten', () => {
    const b = beleg('a', 'approved', { project_number: 'PRJ-1' });
    expect(regelPasst(BESTELLT, b, { 'PRJ-1': 'in_bestellung' })).toBe(true);
    expect(regelPasst(BESTELLT, b, { 'PRJ-1': 'im_angebot' })).toBe(false);
    expect(regelPasst(BESTELLT, b, {})).toBe(false);
    expect(regelPasst(BESTELLT, beleg('b', 'approved'), { undefined: 'in_bestellung' })).toBe(false);
  });

  it('ohne Regel, ohne Werte oder mit unbekannter Art passt nichts (Altbestand)', () => {
    expect(regelPasst(HAND, beleg('a', 'draft'), {})).toBe(false);
    expect(regelPasst({ id: 'x', regel_art: 'status', regel_werte: [] }, beleg('a', 'draft'), {})).toBe(false);
    expect(regelPasst({ id: 'x', regel_art: 'status' }, beleg('a', 'draft'), {})).toBe(false);
    expect(regelPasst({ id: 'x', regel_art: 'kunde', regel_werte: ['draft'] }, beleg('a', 'draft'), {})).toBe(false);
  });
});

describe('wirksamerOrdner', () => {
  it('von Hand gewählt geht vor jeder Regel', () => {
    expect(wirksamerOrdner(beleg('a', 'draft', { folder_id: 'o-hand' }), ORDNER, {}))
      .toEqual({ ordner: HAND, automatisch: false });
  });

  it('ohne eigenen Ordner der erste passende in Leistenreihenfolge', () => {
    // „Entwürfe" und „Offen" passen beide - es gewinnt der vordere.
    expect(wirksamerOrdner(beleg('a', 'draft'), ORDNER, {})).toEqual({ ordner: ENTWUERFE, automatisch: true });
    expect(wirksamerOrdner(beleg('a', 'draft'), [ALLE_OFFENEN, ENTWUERFE], {}))
      .toEqual({ ordner: ALLE_OFFENEN, automatisch: true });
    expect(wirksamerOrdner(beleg('b', 'sent'), ORDNER, {})).toEqual({ ordner: ALLE_OFFENEN, automatisch: true });
  });

  it('nach dem Vorgangsstand', () => {
    const b = beleg('a', 'approved', { project_number: 'PRJ-1' });
    expect(wirksamerOrdner(b, ORDNER, { 'PRJ-1': 'in_bestellung' }))
      .toEqual({ ordner: BESTELLT, automatisch: true });
  });

  it('ein nicht sichtbarer manueller Ordner zählt wie keiner - die Regel greift', () => {
    expect(wirksamerOrdner(beleg('a', 'draft', { folder_id: 'fremd' }), ORDNER, {}))
      .toEqual({ ordner: ENTWUERFE, automatisch: true });
    expect(wirksamerOrdner(beleg('a', 'approved', { folder_id: 'fremd' }), ORDNER, {})).toBeNull();
  });

  it('ohne passenden Ordner: null', () => {
    expect(wirksamerOrdner(beleg('a', 'approved'), ORDNER, {})).toBeNull();
    expect(wirksamerOrdner(beleg('a', 'draft'), [], {})).toBeNull();
    expect(wirksamerOrdner(beleg('a', 'draft'), undefined, {})).toBeNull();
  });
});

describe('Filter, Ausblenden und Suche', () => {
  const BELEGE = [
    beleg('entwurf', 'draft'),
    beleg('hand', 'rejected', { folder_id: 'o-hand' }),
    beleg('abgelehnt', 'rejected'),
    beleg('freigegeben', 'approved'),
    beleg('bestellt', 'approved', { project_number: 'PRJ-1' }),
  ];
  const VORGAENGE = { 'PRJ-1': 'in_bestellung' };
  const zuordnung = ordnerZuordnung(BELEGE, ORDNER, VORGAENGE);
  const ids = (liste) => liste.map((b) => b.id);

  it('„Alle" lässt ausgeblendete weg, außer eingeblendet oder bei einer Suche', () => {
    expect(istAusgeblendet(zuordnung.get('abgelehnt'))).toBe(true);
    // Von Hand in „Von Hand" - die Archiv-Regel greift dann nicht.
    expect(istAusgeblendet(zuordnung.get('hand'))).toBe(false);
    expect(ids(ordnerFiltern(BELEGE, zuordnung, 'all').sichtbar))
      .toEqual(['entwurf', 'hand', 'freigegeben', 'bestellt']);
    expect(ordnerFiltern(BELEGE, zuordnung, 'all').ausgeblendet).toBe(1);
    expect(ids(ordnerFiltern(BELEGE, zuordnung, 'all', { ausgeblendeteZeigen: true }).sichtbar))
      .toContain('abgelehnt');
    // Eingeblendet bleibt die Zahl stehen - der Umschalter muss zurück können.
    expect(ordnerFiltern(BELEGE, zuordnung, 'all', { ausgeblendeteZeigen: true }).ausgeblendet).toBe(1);
    const mitSuche = ordnerFiltern(BELEGE, zuordnung, 'all', { suche: 'ANG' });
    expect(ids(mitSuche.sichtbar)).toContain('abgelehnt');
    expect(mitSuche.ausgeblendet).toBe(0);
    // Nur Leerzeichen sind keine Suche.
    expect(ids(ordnerFiltern(BELEGE, zuordnung, 'all', { suche: '  ' }).sichtbar)).not.toContain('abgelehnt');
  });

  it('über den Ordner-Chip bleiben ausgeblendete sichtbar', () => {
    const r = ordnerFiltern(BELEGE, zuordnung, 'o-archiv');
    expect(ids(r.sichtbar)).toEqual(['abgelehnt']);
    expect(r.ausgeblendet).toBe(0);
  });

  it('„Ohne Ordner" nach dem wirksamen Ordner', () => {
    expect(ids(ordnerFiltern(BELEGE, zuordnung, 'none').sichtbar)).toEqual(['freigegeben']);
    expect(imFilter(null, 'none')).toBe(true);
    expect(imFilter({ ordner: HAND, automatisch: false }, 'none')).toBe(false);
  });

  it('ein Ordner-Chip zeigt manuelle und automatische Belege', () => {
    expect(ids(ordnerFiltern(BELEGE, zuordnung, 'o-bestellt').sichtbar)).toEqual(['bestellt']);
    expect(ids(ordnerFiltern(BELEGE, zuordnung, 'o-hand').sichtbar)).toEqual(['hand']);
  });

  it('Zähler nach dem wirksamen Ordner; „Alle" ohne die ausgeblendeten', () => {
    const z = ordnerZaehler(BELEGE, zuordnung, ORDNER);
    expect(z).toEqual({
      all: 4, none: 1, ausgeblendet: 1,
      je: { 'o-entwurf': 1, 'o-offen': 0, 'o-bestellt': 1, 'o-archiv': 1, 'o-hand': 1 },
    });
    expect(ordnerZaehler(BELEGE, zuordnung, ORDNER, { ausgeblendeteZeigen: true }).all).toBe(5);
  });

  it('ohne Ordner ändert sich nichts (Altbestand)', () => {
    const leer = ordnerZuordnung(BELEGE, [], {});
    expect(ids(ordnerFiltern(BELEGE, leer, 'all').sichtbar)).toEqual(ids(BELEGE));
    expect(ordnerZaehler(BELEGE, leer, []).none).toBe(BELEGE.length);
  });
});

describe('ordnerArten', () => {
  it('jeder angebotene Status hat ein Wort in belegStatus', () => {
    Object.values(ORDNERARTEN).forEach((art) => {
      art.status.forEach((e) => e.werte.forEach((w) => expect(STATUS[w]).toBeDefined()));
      const worte = art.status.map((e) => e.label);
      expect(new Set(worte).size).toBe(worte.length);
    });
  });

  it('die Vorgangsstufen in Treppenreihenfolge, Buchhaltungsstufen markiert', () => {
    expect(VORGANG_EINTRAEGE.map((e) => e.werte[0])).toEqual(Object.keys(VORGANG));
    expect(VORGANG_EINTRAEGE.filter((e) => e.nurBuchhaltung).map((e) => e.werte[0]))
      .toEqual(['berechnet', 'ueberfaellig', 'bezahlt']);
  });
});
