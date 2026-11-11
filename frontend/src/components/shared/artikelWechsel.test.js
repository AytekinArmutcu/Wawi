import { describe, expect, it } from 'vitest';
import { artikelWechsel, artikelWechselBestellung } from './artikelWechsel';

// CLAUDE.md §5.1b (2026-11-12): nach dem Speichern meldet die Detailseite
// jede Position, deren Artikel der Spezifikation gefolgt ist.

const pos = (id, position_number, variant_number) => ({ id, position_number, variant_number });

describe('artikelWechsel', () => {
  it('meldet jede Position mit neuer Artikelnummer, über die id', () => {
    const vorher = [pos('a', 1, '1111111'), pos('b', 2, '2222222'), pos('c', 3, '3333333')];
    const nachher = [pos('c', 3, '3333333'), pos('b', 2, '7777777'), pos('a', 1, '9999999')];
    expect(artikelWechsel(vorher, nachher)).toEqual([
      'Position 2: Spezifikation geändert – Artikel jetzt 7777777.',
      'Position 1: Spezifikation geändert – Artikel jetzt 9999999.',
    ]);
  });

  it('meldet auch eine bisher unverknüpfte Position', () => {
    expect(artikelWechsel([pos('a', 1, null)], [pos('a', 1, '1234567')]))
      .toEqual(['Position 1: Spezifikation geändert – Artikel jetzt 1234567.']);
  });

  it('schweigt bei gleicher Nummer, neuer Position, ohne Nummer und ohne Daten', () => {
    expect(artikelWechsel([pos('a', 1, '1')], [pos('a', 1, '1')])).toEqual([]);
    expect(artikelWechsel([pos('a', 1, '1')], [pos('a', 1, '1'), pos('neu', 2, '5')])).toEqual([]);
    expect(artikelWechsel([pos('a', 1, '1')], [pos('a', 1, null)])).toEqual([]);
    expect(artikelWechsel([{ position_number: 1, variant_number: '1' }],
      [{ position_number: 1, variant_number: '2' }])).toEqual([]);
    expect(artikelWechsel(undefined, null)).toEqual([]);
  });
});

describe('artikelWechselBestellung', () => {
  const vorher = [pos('a', 1, '1111111')];
  const nachher = [pos('a', 1, '2222222')];

  it('bittet bei einer bestellten Bestellung, sie erneut zu senden', () => {
    ['ordered', 'delivered', 'completed'].forEach((status) => {
      expect(artikelWechselBestellung(vorher, nachher, status)).toEqual([
        'Position 1: Spezifikation geändert – Artikel jetzt 2222222.',
        'Bitte die Bestellung erneut an den Lieferanten senden.',
      ]);
    });
  });

  it('nicht im Entwurf und nicht ohne Wechsel', () => {
    expect(artikelWechselBestellung(vorher, nachher, 'draft'))
      .toEqual(['Position 1: Spezifikation geändert – Artikel jetzt 2222222.']);
    expect(artikelWechselBestellung(vorher, vorher, 'ordered')).toEqual([]);
  });
});
