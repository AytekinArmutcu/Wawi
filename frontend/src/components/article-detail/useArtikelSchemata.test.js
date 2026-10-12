import { render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import useArtikelSchemata from './useArtikelSchemata';

// Der Hook laedt je Template und Version einmal - auch wenn der Aufrufer bei
// jedem Rendern eine neue Liste reicht (2026-10-12).

const Probe = ({ client, zaehler }) => {
  zaehler.renders += 1;
  // Bei jedem Rendern ein neues Array mit demselben Inhalt.
  const schemaFuer = useArtikelSchemata([{ id: 'v', template_id: 'TPL-HOOK', template_version: 2 }], client);
  const schema = schemaFuer({ template_id: 'TPL-HOOK', template_version: 2 });
  return <span data-testid="name">{schema ? schema.name : '–'}</span>;
};

describe('useArtikelSchemata', () => {
  it('lädt einmal und kommt zur Ruhe, auch mit neuer Liste je Rendern', async () => {
    const client = { get: vi.fn(() => Promise.resolve({ data: { id: 'TPL-HOOK', name: 'Beutel', fields: [] } })) };
    const zaehler = { renders: 0 };
    render(<Probe client={client} zaehler={zaehler} />);
    expect(await screen.findByText('Beutel')).toBeInTheDocument();
    const nachDemLaden = zaehler.renders;
    await new Promise((fertig) => { setTimeout(fertig, 50); });
    expect(zaehler.renders).toBe(nachDemLaden);
    expect(nachDemLaden).toBeLessThan(5);
    expect(client.get).toHaveBeenCalledTimes(1);
    expect(client.get).toHaveBeenCalledWith('/product-templates/TPL-HOOK/versions/2');
  });

  it('ohne Templates fragt er nichts ab', async () => {
    const client = { get: vi.fn() };
    const Leer = () => { useArtikelSchemata([{ id: 'x' }], client); return null; };
    render(<Leer />);
    await new Promise((fertig) => { setTimeout(fertig, 10); });
    expect(client.get).not.toHaveBeenCalled();
  });
});
