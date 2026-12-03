import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';
import { ZIELE, iconFuer, zielFuer } from './ziele';

// Die Schlüssel, die der Server je Bereich in `zu_erledigen` liefert.
const SCHLUESSEL = [
  'offene_anfragen', 'angebote_entwurf', 'angebote_nachfassen', 'freigegeben_ohne_ab',
  'lagerware_nicht_ausgelagert',
  'anfragen_warten_auf_preis', 'freigegeben_nicht_bestellt', 'bestellentwuerfe',
  'lieferungen_ueberfaellig', 'lagerware_unter_mindestbestand',
  'versendet_nicht_berechnet', 'rechnungsentwuerfe', 'ueberfaellige_rechnungen',
  'eingangsrechnungen_faellig', 'nicht_an_datev',
  'wareneingaenge_diese_woche', 'erfasst_nicht_an_logistik', 'in_kommissionierung',
  'bereit_zur_abholung', 'offene_musterauftraege', 'toleranzabweichungen', 'offene_pickliste',
];

const APP = readFileSync(join(dirname(fileURLToPath(import.meta.url)), '..', '..', 'App.js'), 'utf8');
const ROUTEN = [...APP.matchAll(/<Route path="([^"]+)"/g)].map((t) => t[1]);

describe('Ziele der Zeilen „Zu erledigen"', () => {
  it('jeder Schlüssel des Servers hat ein Ziel', () => {
    SCHLUESSEL.forEach((s) => expect(zielFuer(s), s).toBeTruthy());
    expect(Object.keys(ZIELE).sort()).toEqual([...SCHLUESSEL].sort());
  });

  it('jedes Ziel ist eine Route der App', () => {
    expect(ROUTEN.length).toBeGreaterThan(20);
    Object.entries(ZIELE).forEach(([schluessel, { pfad }]) => {
      expect(ROUTEN, `${schluessel} → ${pfad}`).toContain(pfad.split('?')[0]);
    });
  });

  it('Filter nur dort, wo die Seite sie liest', () => {
    expect(zielFuer('lagerware_unter_mindestbestand')).toBe('/logistik?tab=lagerbestand&critical=1');
    expect(zielFuer('offene_pickliste')).toBe('/logistik?tab=packliste');
    expect(zielFuer('ueberfaellige_rechnungen')).toBe('/accounting');
  });

  it('ein unbekannter Schlüssel hat kein Ziel, aber ein Symbol', () => {
    expect(zielFuer('gibt_es_nicht')).toBeNull();
    expect(zielFuer('constructor')).toBeNull();
    expect(iconFuer('gibt_es_nicht')).toBeTruthy();
  });
});
