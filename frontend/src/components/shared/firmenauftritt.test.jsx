import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

// Firmenname und Logo im Rahmen der Anwendung (seit 2026-11-27): ein Abruf
// je Seitenaufruf, still zurück aufs Standardzeichen, Neuladen nach dem
// Speichern der Firmendaten.

vi.mock('../../utils/apiClient', () => ({ default: { get: vi.fn() } }));

const LOGO = 'data:image/png;base64,AAAA';

// Der Cache lebt im Modul - je Test ein frisches Modul.
async function frisch() {
  vi.resetModules();
  const apiClient = (await import('../../utils/apiClient')).default;
  const modul = await import('./firmenauftritt');
  return { apiClient, ...modul };
}

function Anzeige({ useFirmenauftritt, Firmenlogo, id }) {
  const { name, logo } = useFirmenauftritt();
  return (
    <div>
      <span data-testid={`name-${id}`}>{name === null ? 'null' : name}</span>
      <Firmenlogo logo={logo} alt="Logo" data-testid={`logo-${id}`} />
    </div>
  );
}

describe('firmenauftritt', () => {
  beforeEach(() => vi.clearAllMocks());

  it('ohne Firmendaten: Name null und das Standardzeichen', async () => {
    const m = await frisch();
    m.apiClient.get.mockResolvedValue({ data: { company_name: null, logo_data: null } });
    render(<Anzeige {...m} id="a" />);
    await waitFor(() => expect(m.apiClient.get).toHaveBeenCalledWith('/public/branding'));
    expect(screen.getByTestId('name-a')).toHaveTextContent('null');
    expect(screen.getByTestId('logo-a').tagName.toLowerCase()).toBe('svg');
  });

  it('Fehler beim Laden: still zurück aufs Standardzeichen', async () => {
    const m = await frisch();
    m.apiClient.get.mockRejectedValue(new Error('offline'));
    render(<Anzeige {...m} id="a" />);
    await waitFor(() => expect(m.apiClient.get).toHaveBeenCalled());
    expect(screen.getByTestId('name-a')).toHaveTextContent('null');
    expect(screen.getByTestId('logo-a').tagName.toLowerCase()).toBe('svg');
  });

  it('mit Logo: ein Bild mit der data-URL, mit Name', async () => {
    const m = await frisch();
    m.apiClient.get.mockResolvedValue({ data: { company_name: ' Folien Muster ', logo_data: LOGO } });
    render(<Anzeige {...m} id="a" />);
    expect(await screen.findByText('Folien Muster')).toBeInTheDocument();
    const bild = screen.getByTestId('logo-a');
    expect(bild.tagName.toLowerCase()).toBe('img');
    expect(bild).toHaveAttribute('src', LOGO);
    expect(bild.className).toContain('object-contain');
  });

  it('ein fremder Wert ist kein Logo', async () => {
    const m = await frisch();
    m.apiClient.get.mockResolvedValue({ data: { company_name: 'X', logo_data: 'javascript:alert(1)' } });
    render(<Anzeige {...m} id="a" />);
    expect(await screen.findByText('X')).toBeInTheDocument();
    expect(screen.getByTestId('logo-a').tagName.toLowerCase()).toBe('svg');
  });

  it('ein Bild, das nicht lädt, fällt aufs Standardzeichen zurück', async () => {
    const m = await frisch();
    render(<m.Firmenlogo logo={LOGO} data-testid="logo" />);
    fireEvent.error(screen.getByTestId('logo'));
    expect(screen.getByTestId('logo').tagName.toLowerCase()).toBe('svg');
  });

  it('zwei Hooks laden nur einmal', async () => {
    const m = await frisch();
    m.apiClient.get.mockResolvedValue({ data: { company_name: 'Folien Muster', logo_data: LOGO } });
    render(<><Anzeige {...m} id="a" /><Anzeige {...m} id="b" /></>);
    await waitFor(() => expect(screen.getByTestId('name-b')).toHaveTextContent('Folien Muster'));
    expect(screen.getByTestId('name-a')).toHaveTextContent('Folien Muster');
    // Ein später eingebundener Hook bekommt den Stand ohne neuen Abruf.
    render(<Anzeige {...m} id="c" />);
    expect(screen.getByTestId('name-c')).toHaveTextContent('Folien Muster');
    expect(m.apiClient.get).toHaveBeenCalledTimes(1);
  });

  it('firmenauftrittNeuLaden aktualisiert alle eingebundenen Hooks', async () => {
    const m = await frisch();
    m.apiClient.get.mockResolvedValueOnce({ data: { company_name: 'Alt', logo_data: null } });
    render(<><Anzeige {...m} id="a" /><Anzeige {...m} id="b" /></>);
    await waitFor(() => expect(screen.getByTestId('name-a')).toHaveTextContent('Alt'));

    m.apiClient.get.mockResolvedValueOnce({ data: { company_name: 'Neu', logo_data: LOGO } });
    await act(() => m.firmenauftrittNeuLaden());
    expect(screen.getByTestId('name-a')).toHaveTextContent('Neu');
    expect(screen.getByTestId('name-b')).toHaveTextContent('Neu');
    expect(screen.getByTestId('logo-b')).toHaveAttribute('src', LOGO);
    expect(m.apiClient.get).toHaveBeenCalledTimes(2);
  });
});
