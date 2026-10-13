import { describe, expect, it } from 'vitest';
import { SALUTATIONS, salutationLabel, contactName, contactFunctionLabel } from './contactLabels';

describe('salutationLabel', () => {
  it('nennt Frau und Herr', () => {
    expect(salutationLabel('frau')).toBe('Frau');
    expect(salutationLabel('herr')).toBe('Herr');
  });

  it('nimmt Großschreibung hin', () => {
    expect(salutationLabel('Frau')).toBe('Frau');
  });

  it('bleibt leer ohne Anrede, bei „keine“ und bei Unbekanntem', () => {
    expect(salutationLabel(null)).toBe('');
    expect(salutationLabel(undefined)).toBe('');
    expect(salutationLabel('')).toBe('');
    expect(salutationLabel('keine')).toBe('');
    expect(salutationLabel('divers')).toBe('');
  });

  it('bietet genau die Schlüssel an, die das Backend annimmt', () => {
    expect(SALUTATIONS.map((s) => s.value)).toEqual(['frau', 'herr']);
  });
});

describe('contactName / contactFunctionLabel', () => {
  it('bleiben unverändert', () => {
    expect(contactName({ first_name: 'Erika', last_name: 'Muster' })).toBe('Erika Muster');
    expect(contactName({})).toBe('');
    expect(contactFunctionLabel('buyer')).toBe('Einkäufer');
    expect(contactFunctionLabel('neu_wert')).toBe('neu wert');
  });
});
