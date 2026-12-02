import { act, fireEvent, render, renderHook, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

vi.mock('../../../hooks/useConfirm', () => ({ useConfirm: () => vi.fn(() => Promise.resolve(true)) }));

import { OrdnerAuswahlLeiste } from './OrdnerAuswahlLeiste';
import { OrdnerLeiste } from './OrdnerLeiste';
import { useOrdner } from './useOrdner';
import { useBelegAuswahl } from './useBelegAuswahl';

// Mehrere Belege auf einmal verschieben (2026-12-02): PUT /<pfad>/zuordnung.

const ORDNER = [
  { id: 'o1', name: 'Wichtig', created_by: 'u1' },
  { id: 'o2', name: 'Archiv', created_by: 'u2', ausblenden: true, regel_art: 'status', regel_werte: ['rejected'] },
];

const api = () => ({
  get: vi.fn(() => Promise.resolve({ data: ORDNER })),
  put: vi.fn((pfad, rumpf) => Promise.resolve({ data: { verschoben: rumpf.beleg_ids.length, nicht_gefunden: [] } })),
  post: vi.fn(),
  delete: vi.fn(),
});

/** Die Leiste mit echtem `useOrdner` und echter Auswahl. */
const Aufbau = ({ apiClient, toast, nachLaden, ids }) => {
  const ordner = useOrdner({ pfad: 'quote-folders', apiClient, toast, belege: [], nachLaden });
  const auswahl = useBelegAuswahl(ids);
  return (
    <>
      <button type="button" onClick={() => ids.forEach((id) => auswahl.umschalten(id))}>alle wählen</button>
      <span data-testid="anzahl">{auswahl.anzahl}</span>
      <OrdnerAuswahlLeiste ordner={ordner} auswahl={auswahl} />
    </>
  );
};

const zeige = async (ueber = {}) => {
  const props = { apiClient: api(), toast: vi.fn(), nachLaden: vi.fn(), ids: ['q1', 'q2'], ...ueber };
  render(<Aufbau {...props} />);
  await waitFor(() => expect(props.apiClient.get).toHaveBeenCalledWith('/quote-folders'));
  return props;
};

describe('OrdnerAuswahlLeiste', () => {
  it('erscheint erst mit Auswahl', async () => {
    await zeige();
    expect(screen.queryByTestId('ordner-auswahl-leiste')).toBeNull();
    fireEvent.click(screen.getByText('alle wählen'));
    expect(screen.getByTestId('ordner-auswahl-anzahl')).toHaveTextContent('2 ausgewählt');
  });

  it('Verschieben: Rumpf mit beleg_ids und folder_id, danach neu laden und Auswahl leer', async () => {
    const p = await zeige();
    fireEvent.click(screen.getByText('alle wählen'));
    await waitFor(() => expect(screen.getAllByRole('option', { name: 'Wichtig' }).length).toBeGreaterThan(0));
    expect(screen.getByTestId('ordner-auswahl-verschieben')).toBeDisabled();
    fireEvent.change(screen.getByTestId('ordner-auswahl-ziel'), { target: { value: 'o1' } });
    await act(async () => { fireEvent.click(screen.getByTestId('ordner-auswahl-verschieben')); });
    expect(p.apiClient.put).toHaveBeenCalledWith('/quote-folders/zuordnung', { beleg_ids: ['q1', 'q2'], folder_id: 'o1' });
    expect(p.nachLaden).toHaveBeenCalled();
    expect(p.toast).toHaveBeenCalledWith(expect.objectContaining({ description: '2 Belege in „Wichtig“ verschoben' }));
    expect(screen.getByTestId('anzahl')).toHaveTextContent('0');
    expect(screen.queryByTestId('ordner-auswahl-leiste')).toBeNull();
  });

  it('Aus Ordner nehmen schickt folder_id null', async () => {
    const p = await zeige();
    fireEvent.click(screen.getByText('alle wählen'));
    await act(async () => { fireEvent.click(screen.getByTestId('ordner-auswahl-herausnehmen')); });
    expect(p.apiClient.put).toHaveBeenCalledWith('/quote-folders/zuordnung', { beleg_ids: ['q1', 'q2'], folder_id: null });
  });

  it('Fehler: Serverdetail als Toast, Auswahl bleibt', async () => {
    const apiClient = api();
    apiClient.put.mockRejectedValueOnce({ response: { status: 403, data: { detail: 'Kein Zugriff auf diesen Ordner' } } });
    const p = await zeige({ apiClient });
    fireEvent.click(screen.getByText('alle wählen'));
    await act(async () => { fireEvent.click(screen.getByTestId('ordner-auswahl-herausnehmen')); });
    expect(p.toast).toHaveBeenCalledWith(expect.objectContaining({
      description: 'Kein Zugriff auf diesen Ordner', variant: 'destructive',
    }));
    expect(screen.getByTestId('anzahl')).toHaveTextContent('2');
  });

  it('Auswahl aufheben leert ohne Aufruf', async () => {
    const p = await zeige();
    fireEvent.click(screen.getByText('alle wählen'));
    fireEvent.click(screen.getByTestId('ordner-auswahl-aufheben'));
    expect(screen.getByTestId('anzahl')).toHaveTextContent('0');
    expect(p.apiClient.put).not.toHaveBeenCalled();
  });
});

describe('useBelegAuswahl', () => {
  it('Kopfhäkchen wählt alle sichtbaren, unsichtbare fallen aus der Auswahl', () => {
    const { result, rerender } = renderHook(({ ids }) => useBelegAuswahl(ids), {
      initialProps: { ids: ['a', 'b', 'c'] },
    });
    act(() => result.current.umschalten('b'));
    expect(result.current.teilweise).toBe(true);
    act(() => result.current.alleUmschalten());
    expect(result.current.alle).toBe(true);
    expect(result.current.ids.sort()).toEqual(['a', 'b', 'c']);
    rerender({ ids: ['a', 'c'] });
    expect(result.current.ids.sort()).toEqual(['a', 'c']);
    act(() => result.current.alleUmschalten());
    expect(result.current.anzahl).toBe(0);
    // Kombinier-Modus: keine sichtbaren Häkchen, keine Auswahl.
    act(() => result.current.umschalten('a'));
    rerender({ ids: [] });
    expect(result.current.anzahl).toBe(0);
  });
});

describe('useOrdner – Zuordnung in Paketen', () => {
  it('mehr als 500 Belege gehen in mehreren Aufrufen', async () => {
    const apiClient = api();
    const toast = vi.fn();
    const { result } = renderHook(() => useOrdner({ pfad: 'order-folders', apiClient, toast }));
    const ids = Array.from({ length: 1001 }, (_, i) => `b${i}`);
    await act(async () => { await result.current.zuordnen(ids, null); });
    expect(apiClient.put).toHaveBeenCalledTimes(3);
    expect(apiClient.put.mock.calls[0][1].beleg_ids).toHaveLength(500);
    expect(apiClient.put.mock.calls[2][1].beleg_ids).toHaveLength(1);
    expect(toast).toHaveBeenCalledWith(expect.objectContaining({ description: '1001 Belege aus ihrem Ordner genommen' }));
  });
});

describe('OrdnerLeiste', () => {
  const Leiste = ({ apiClient, belege, user }) => {
    if (user) localStorage.setItem('user', JSON.stringify(user));
    const ordner = useOrdner({ pfad: 'quote-folders', apiClient, toast: vi.fn(), belege });
    const { ausgeblendet } = ordner.filtern(belege);
    return <OrdnerLeiste ordner={ordner} ausgeblendet={ausgeblendet} />;
  };
  const BELEGE = [
    { id: 'a', status: 'rejected' }, { id: 'b', status: 'draft', folder_id: 'o1' }, { id: 'c', status: 'draft' },
  ];

  it('Zähler nach wirksamem Ordner, Symbole, Zahnrad nur für Verwaltbare, Ausblenden-Hinweis', async () => {
    render(<Leiste apiClient={api()} belege={BELEGE} user={{ id: 'u1', role: 'employee' }} />);
    await screen.findByTestId('folder-filter-o2');
    expect(screen.getByTestId('folder-filter-all')).toHaveTextContent('Alle (2)');
    expect(screen.getByTestId('folder-filter-none')).toHaveTextContent('Ohne Ordner (1)');
    expect(screen.getByTestId('folder-filter-o2')).toHaveTextContent('Archiv(1)');
    expect(screen.getByTestId('folder-regel-o2')).toBeInTheDocument();
    expect(screen.getByTestId('folder-ausblenden-o2')).toBeInTheDocument();
    expect(screen.queryByTestId('folder-regel-o1')).toBeNull();
    expect(screen.getByTestId('folder-settings-o1')).toBeInTheDocument();
    expect(screen.queryByTestId('folder-settings-o2')).toBeNull();
    expect(screen.getByTestId('ordner-ausgeblendet-hinweis')).toHaveTextContent('1 in ausgeblendeten Ordnern · anzeigen');
    fireEvent.click(screen.getByTestId('ordner-ausgeblendet-umschalten'));
    expect(screen.getByTestId('ordner-ausgeblendet-hinweis')).toHaveTextContent('· ausblenden');
    expect(screen.getByTestId('folder-filter-all')).toHaveTextContent('Alle (3)');
    // Über den Chip: kein Hinweis.
    fireEvent.click(screen.getByTestId('folder-filter-o2'));
    expect(screen.queryByTestId('ordner-ausgeblendet-hinweis')).toBeNull();
  });

  it('ein Admin verwaltet jeden Ordner', async () => {
    render(<Leiste apiClient={api()} belege={[]} user={{ id: 'x', role: 'admin' }} />);
    await screen.findByTestId('folder-settings-o2');
    expect(screen.getByTestId('folder-settings-o1')).toBeInTheDocument();
  });
});

// Zähler folgen den Filtern der Seite (2026-12-02): `zaehlBelege` ist die
// Liste nach allen Filtern außer Suche und Ordner; die Zuordnung (Regeln)
// bleibt über die ganze Liste.
describe('useOrdner – Zähler über die Filterbasis', () => {
  const BELEGE = [
    { id: 'a', status: 'rejected' }, { id: 'b', status: 'draft', folder_id: 'o1' },
    { id: 'c', status: 'draft' }, { id: 'd', status: 'sent', folder_id: 'o1' },
  ];

  it('ohne `zaehlBelege` zählt die ganze Liste', async () => {
    const { result } = renderHook(() => useOrdner({ pfad: 'quote-folders', apiClient: api(), toast: vi.fn(), belege: BELEGE }));
    await waitFor(() => expect(result.current.ordner).toHaveLength(2));
    expect(result.current.zaehler).toEqual({ all: 3, none: 1, je: { o1: 2, o2: 1 }, ausgeblendet: 1 });
  });

  it('mit `zaehlBelege` zählen die Chips nur die gefilterte Liste', async () => {
    const nurEntwurf = BELEGE.filter((b) => b.status === 'draft');
    const { result } = renderHook(() => useOrdner({
      pfad: 'quote-folders', apiClient: api(), toast: vi.fn(), belege: BELEGE, zaehlBelege: nurEntwurf,
    }));
    await waitFor(() => expect(result.current.ordner).toHaveLength(2));
    expect(result.current.zaehler).toEqual({ all: 2, none: 1, je: { o1: 1, o2: 0 }, ausgeblendet: 0 });
    // Die Zuordnung bleibt über die ganze Liste: auch der abgelehnte hat seinen Ordner.
    expect(result.current.eintrag(BELEGE[0])?.ordner.id).toBe('o2');
    // Ein Zähler je Chip passt zur Liste unter dem Chip.
    expect(result.current.filtern(nurEntwurf).sichtbar).toHaveLength(result.current.zaehler.all);
  });
});
