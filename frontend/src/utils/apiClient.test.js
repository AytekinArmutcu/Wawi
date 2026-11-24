import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import apiClient, { detailAlsText, schwaerzeToken, validierungstext } from './apiClient';

// Die einzige axios-Instanz der Anwendung (AUDIT.md #36). Hier haengen:
// Token setzen, Token nach der Antwort schwaerzen (#114), 422-Listen als Text,
// 401 meldet ab - 403 nicht (#3), gekappte Listen melden sich (#20).

/** Antwortet ohne Netz: jede Anfrage bekommt `antwort`. */
const mitAntwort = (antwort) => {
  apiClient.defaults.adapter = async (config) => {
    const ergebnis = { data: antwort.data ?? {}, status: antwort.status, statusText: '',
      headers: antwort.headers || {}, config };
    if (antwort.status >= 400) {
      const fehler = new Error(`Status ${antwort.status}`);
      fehler.config = config;
      fehler.response = ergebnis;
      throw fehler;
    }
    return ergebnis;
  };
};

let replace;
beforeEach(() => {
  replace = vi.fn();
  vi.stubGlobal('location', { ...window.location, search: '', replace });
});
afterEach(() => {
  vi.unstubAllGlobals();
});

describe('Anfrage und Antwort', () => {
  it('setzt den Token und schwaerzt ihn danach im Config-Objekt', async () => {
    window.localStorage.setItem('token', 'geheim-123');
    let gesehen;
    apiClient.defaults.adapter = async (config) => {
      gesehen = config.headers.Authorization;
      return { data: {}, status: 200, statusText: '', headers: {}, config };
    };
    const antwort = await apiClient.get('/irgendwas');
    expect(gesehen).toBe('Bearer geheim-123');
    expect(antwort.config.headers.Authorization).toBe('Bearer [entfernt]');
  });

  it('401 meldet ab und fuehrt zur Anmeldung', async () => {
    window.localStorage.setItem('token', 't');
    window.localStorage.setItem('user', '{}');
    mitAntwort({ status: 401 });
    await expect(apiClient.get('/x')).rejects.toThrow();
    expect(window.localStorage.getItem('token')).toBeNull();
    expect(window.localStorage.getItem('user')).toBeNull();
    expect(replace).toHaveBeenCalledWith('/login?sitzung=abgelaufen');
  });

  it('403 meldet niemanden ab - fehlende Rechte sind kein kaputter Token', async () => {
    window.localStorage.setItem('token', 't');
    mitAntwort({ status: 403, data: { detail: 'Berechtigung fehlt' } });
    await expect(apiClient.get('/x')).rejects.toThrow();
    expect(window.localStorage.getItem('token')).toBe('t');
    expect(replace).not.toHaveBeenCalled();
  });

  it('eine 422-Liste wird zu Text, das Original bleibt daneben', async () => {
    const liste = [{ loc: ['body', 'menge'], msg: 'Value error, darf nicht negativ sein' }];
    mitAntwort({ status: 422, data: { detail: liste } });
    const fehler = await apiClient.get('/x').catch((f) => f);
    expect(fehler.response.data.detail).toBe('darf nicht negativ sein');
    expect(fehler.response.data.detail_liste).toEqual(liste);
    expect(fehler.config.headers.Authorization).toBeUndefined();
  });

  it('eine gekappte Liste meldet sich einmal je Pfad', async () => {
    const gemeldet = vi.fn();
    window.addEventListener('liste-gekappt', gemeldet);
    mitAntwort({ status: 200, data: [1, 2], headers: { 'x-truncated': 'true', 'x-total-count': '7' } });
    await apiClient.get('/kunden-gekappt?q=a');
    await apiClient.get('/kunden-gekappt?q=b');
    window.removeEventListener('liste-gekappt', gemeldet);
    expect(gemeldet).toHaveBeenCalledTimes(1);
    expect(gemeldet.mock.calls[0][0].detail).toEqual({ pfad: '/kunden-gekappt', geladen: 2, gesamt: 7 });
  });

  it('eine seitenweise Liste meldet keine Kappung und verbraucht den Pfad nicht', async () => {
    const gemeldet = vi.fn();
    window.addEventListener('liste-gekappt', gemeldet);
    mitAntwort({ status: 200, data: [1, 2], headers: { 'x-truncated': 'true', 'x-total-count': '7' } });
    await apiClient.get('/kunden-seitenweise', { params: { skip: 0, limit: 2 }, seitenweise: true });
    await apiClient.get('/kunden-seitenweise', { params: { skip: 2, limit: 2 }, seitenweise: true });
    expect(gemeldet).not.toHaveBeenCalled();
    // Ein gewoehnlicher Abruf desselben Pfads meldet die Kappung weiter.
    await apiClient.get('/kunden-seitenweise');
    window.removeEventListener('liste-gekappt', gemeldet);
    expect(gemeldet).toHaveBeenCalledTimes(1);
  });
});

describe('Hilfsfunktionen', () => {
  it('validierungstext: Meldungen ohne "Value error, ", auf Wunsch mit Feld', () => {
    const liste = [{ loc: ['body', 'a'], msg: 'Value error, zu gross' }, { loc: ['b'], msg: 'fehlt' }];
    expect(validierungstext(liste)).toBe('zu gross, fehlt');
    expect(validierungstext(liste, { mitFeld: true })).toBe('a: zu gross, b: fehlt');
  });

  it('detailAlsText laesst ein detail-Objekt (E-Rechnung) unberuehrt', () => {
    const antwort = { data: { detail: { message: 'E-Rechnung unvollstaendig', errors: ['x'] } } };
    detailAlsText(antwort);
    expect(antwort.data.detail).toEqual({ message: 'E-Rechnung unvollstaendig', errors: ['x'] });
  });

  it('schwaerzeToken kommt mit fehlenden Headern zurecht', () => {
    expect(() => schwaerzeToken(undefined)).not.toThrow();
    const config = { headers: { 'Content-Type': 'application/json' } };
    schwaerzeToken(config);
    expect(config.headers).toEqual({ 'Content-Type': 'application/json' });
  });
});
