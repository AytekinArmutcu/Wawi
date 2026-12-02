import { act, renderHook, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { speicherRumpf, useCompanySettings } from './useCompanySettings';

const TOAST = { toast: vi.fn() };
vi.mock('../../hooks/use-toast', () => ({ useToast: () => TOAST }));
vi.mock('../shared/firmenauftritt', () => ({ firmenauftrittNeuLaden: vi.fn() }));

// Den Mailserver pflegt Einstellungen → E-Mail → Mailserver über einen eigenen
// Endpunkt (CLAUDE.md §5.9a). Der Firmendaten-PUT schickt ihn deshalb nicht
// mit – sonst überschriebe er einen inzwischen dort geänderten Server mit dem
// beim Laden gelesenen Stand. Fehlt `smtp_host`, behält der Server ihn.
describe('useCompanySettings – ohne Mailserver', () => {
  it('speicherRumpf nimmt smtp_host und smtp_port heraus', () => {
    const rumpf = speicherRumpf({ company_name: 'X', smtp_host: 'smtp.firma.de', smtp_port: 465 });
    expect(rumpf).toEqual({ company_name: 'X' });
  });

  it('der PUT enthält kein smtp_host, auch wenn GET einen Server liefert', async () => {
    const apiClient = {
      get: vi.fn().mockResolvedValue({ data: { company_name: 'X', smtp_host: 'smtp.firma.de', smtp_port: 465 } }),
      put: vi.fn((pfad, rumpf) => Promise.resolve({ data: rumpf })),
    };
    const { result } = renderHook(() => useCompanySettings(apiClient));
    await waitFor(() => expect(result.current.loading).toBe(false));
    await act(async () => { await result.current.save(); });
    expect(apiClient.put).toHaveBeenCalledTimes(1);
    const [pfad, rumpf] = apiClient.put.mock.calls[0];
    expect(pfad).toBe('/company-settings');
    expect(rumpf.company_name).toBe('X');
    expect(rumpf).not.toHaveProperty('smtp_host');
    expect(rumpf).not.toHaveProperty('smtp_port');
  });
});
