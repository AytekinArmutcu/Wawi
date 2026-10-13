import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

// Kundendateien und Positionsanhänge öffnen sich im neuen Tab (der Server
// schickt PDF und Bilder `inline`). Legacy-Anhänge mit Base64 bleiben ein
// Download, weil Chrome `data:`-URLs im neuen Tab blockiert.
vi.mock('./downloadFile', () => ({ openInNewTab: vi.fn() }));
vi.mock('../hooks/use-toast', () => ({ toast: vi.fn() }));

import { openInNewTab } from './downloadFile';
import { toast } from '../hooks/use-toast';
import { oeffneAnhang, attachmentLabel } from './downloadAttachment';

let klick;
beforeEach(() => {
  vi.clearAllMocks();
  klick = vi.spyOn(window.HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});
});
afterEach(() => {
  klick.mockRestore();
});

describe('oeffneAnhang', () => {
  it('öffnet eine Kundendatei über den Server im neuen Tab', async () => {
    openInNewTab.mockResolvedValue(true);
    await expect(oeffneAnhang({ file_id: 'abc-123' })).resolves.toBe(true);
    expect(openInNewTab).toHaveBeenCalledWith('/customer-files/abc-123/download');
    expect(toast).not.toHaveBeenCalled();
    expect(klick).not.toHaveBeenCalled();
  });

  it('meldet per Toast, wenn der Tab nicht aufging', async () => {
    openInNewTab.mockResolvedValue(false);
    await expect(oeffneAnhang({ file_id: 'abc-123' })).resolves.toBe(false);
    expect(toast).toHaveBeenCalledTimes(1);
    expect(toast.mock.calls[0][0]).toMatchObject({ variant: 'destructive' });
  });

  it('lädt einen Legacy-Anhang mit Base64 per <a download> herunter, ohne Tab', async () => {
    let link;
    klick.mockImplementation(function () { link = this; });
    const ok = await oeffneAnhang({ file_data: 'JVBERg==', file_type: 'application/pdf', filename: 'alt.pdf' });
    expect(ok).toBe(true);
    expect(openInNewTab).not.toHaveBeenCalled();
    expect(klick).toHaveBeenCalledTimes(1);
    expect(link.getAttribute('download')).toBe('alt.pdf');
    expect(link.getAttribute('href')).toBe('data:application/pdf;base64,JVBERg==');
  });

  it('gibt ohne Datei false zurück', async () => {
    await expect(oeffneAnhang({ filename: 'leer.pdf' })).resolves.toBe(false);
    await expect(oeffneAnhang(null)).resolves.toBe(false);
    expect(openInNewTab).not.toHaveBeenCalled();
    expect(toast).not.toHaveBeenCalled();
  });
});

describe('attachmentLabel', () => {
  it('nimmt den Anzeigenamen vor dem Dateinamen', () => {
    expect(attachmentLabel({ display_name: 'Logo', filename: 'logo.pdf' })).toBe('Logo');
    expect(attachmentLabel({ filename: 'logo.pdf' })).toBe('logo.pdf');
    expect(attachmentLabel(undefined)).toBe('Anhang');
  });
});
