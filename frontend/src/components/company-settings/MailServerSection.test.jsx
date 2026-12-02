import { act, fireEvent, render, renderHook, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { MailServerSection } from './MailServerSection';
import { speicherRumpf, useCompanySettings } from './useCompanySettings';

const TOAST = { toast: vi.fn() };
vi.mock('../../hooks/use-toast', () => ({ useToast: () => TOAST }));
vi.mock('../shared/firmenauftritt', () => ({ firmenauftrittNeuLaden: vi.fn() }));

// Mailserver für das eigene Postfach (CLAUDE.md §5.9a).
describe('MailServerSection', () => {
  it('zeigt Server und Port und meldet Änderungen', () => {
    const updateField = vi.fn();
    render(<MailServerSection formData={{ smtp_host: 'smtp.firma.de', smtp_port: 465 }} updateField={updateField} />);
    expect(screen.getByTestId('company-smtp-host')).toHaveValue('smtp.firma.de');
    expect(screen.getByTestId('company-smtp-port')).toHaveValue('465');
    fireEvent.change(screen.getByTestId('company-smtp-host'), { target: { value: 'mail.firma.de' } });
    expect(updateField).toHaveBeenCalledWith('smtp_host', 'mail.firma.de');
    fireEvent.change(screen.getByTestId('company-smtp-port'), { target: { value: '587' } });
    expect(updateField).toHaveBeenCalledWith('smtp_port', 587);
  });

  it('ohne Wert: leerer Server, Port 587', () => {
    render(<MailServerSection formData={{ smtp_host: null, smtp_port: null }} updateField={vi.fn()} />);
    expect(screen.getByTestId('company-smtp-host')).toHaveValue('');
    expect(screen.getByTestId('company-smtp-port')).toHaveValue('587');
  });
});

// Fehlt `smtp_host` im Rumpf, behält der Server den gespeicherten Mailserver –
// ein geleertes Feld muss deshalb als "" mitgehen.
describe('useCompanySettings – speicherRumpf', () => {
  it('schickt smtp_host und smtp_port auch bei leerem Host', () => {
    const rumpf = speicherRumpf({ company_name: 'X', smtp_host: null, smtp_port: null });
    expect(rumpf).toHaveProperty('smtp_host', '');
    expect(rumpf).toHaveProperty('smtp_port', 587);
    expect(rumpf.company_name).toBe('X');
  });

  it('übernimmt Host (getrimmt) und Port als Zahl', () => {
    expect(speicherRumpf({ smtp_host: ' smtp.firma.de ', smtp_port: '465' }))
      .toMatchObject({ smtp_host: 'smtp.firma.de', smtp_port: 465 });
  });

  it('auch ohne die Felder im Zustand', () => {
    const rumpf = speicherRumpf({ company_name: 'X' });
    expect(Object.keys(rumpf)).toEqual(expect.arrayContaining(['smtp_host', 'smtp_port']));
  });
});

describe('useCompanySettings – Speichern', () => {
  it('PUT enthält smtp_host "" und smtp_port, wenn der Server keinen Mailserver kennt', async () => {
    const apiClient = {
      get: vi.fn().mockResolvedValue({ data: { company_name: 'X', smtp_host: null, smtp_port: null } }),
      put: vi.fn((pfad, rumpf) => Promise.resolve({ data: rumpf })),
    };
    const { result } = renderHook(() => useCompanySettings(apiClient));
    await waitFor(() => expect(result.current.loading).toBe(false));
    await act(async () => { await result.current.save(); });
    expect(apiClient.put).toHaveBeenCalledWith('/company-settings',
      expect.objectContaining({ smtp_host: '', smtp_port: 587 }));
  });

  it('PUT enthält den eingetragenen Server', async () => {
    const apiClient = {
      get: vi.fn().mockResolvedValue({ data: { company_name: 'X' } }),
      put: vi.fn((pfad, rumpf) => Promise.resolve({ data: rumpf })),
    };
    const { result } = renderHook(() => useCompanySettings(apiClient));
    await waitFor(() => expect(result.current.loading).toBe(false));
    act(() => { result.current.updateField('smtp_host', 'smtp.firma.de'); });
    act(() => { result.current.updateField('smtp_port', 465); });
    await act(async () => { await result.current.save(); });
    expect(apiClient.put.mock.calls[0][1]).toMatchObject({ smtp_host: 'smtp.firma.de', smtp_port: 465 });
  });
});
