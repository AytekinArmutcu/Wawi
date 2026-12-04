import { describe, expect, it } from 'vitest';
import { feldEinheit, formatTemplateValueText } from './templateValueFormat';

const karton = { key: 'karton', label: 'Karton', type: 'number', unit: 'Stück' };

describe('Einheit eines Zahlenfelds', () => {
  it('hat nur das Zahlenfeld', () => {
    expect(feldEinheit(karton)).toBe('Stück');
    expect(feldEinheit({ type: 'text', unit: 'Stück' })).toBe('');
    expect(feldEinheit({ type: 'number' })).toBe('');
    expect(feldEinheit({ type: 'number', unit: '  ' })).toBe('');
    expect(feldEinheit({ type: 'number', unit: null })).toBe('');
    expect(feldEinheit(null)).toBe('');
  });

  it('steht hinter dem Wert', () => {
    expect(formatTemplateValueText(karton, 500)).toBe('500 Stück');
    expect(formatTemplateValueText({ ...karton, unit: undefined }, 500)).toBe('500');
  });

  it('auch an jeder Alternative', () => {
    expect(formatTemplateValueText(karton, { primary: 500, alternatives: [1000] }))
      .toBe('500 Stück (Alt: 1000 Stück)');
  });

  it('ein leerer Wert bleibt leer', () => {
    expect(formatTemplateValueText(karton, '')).toBe('');
    expect(formatTemplateValueText(karton, null)).toBe('');
  });

  it('andere Feldarten bleiben, wie sie waren', () => {
    expect(formatTemplateValueText({ type: 'toggle' }, false)).toBe('Nein');
    expect(formatTemplateValueText({ type: 'text' }, 'abc')).toBe('abc');
    expect(formatTemplateValueText(
      { type: 'select', options: [{ value: 'a', label: 'Alpha' }] }, 'a')).toBe('Alpha');
  });
});
