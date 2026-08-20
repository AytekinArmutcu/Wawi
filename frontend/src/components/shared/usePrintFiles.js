import { useCallback, useEffect, useState } from 'react';

/**
 * Lädt die Druckdaten, die beim Mailversand eines Belegs zur Auswahl stehen.
 *
 * Quelle ist `GET /print-files/{documentType}/{documentId}` — dort steckt auch
 * die Vorbeleg-Kette (Anfrage → Angebot → Bestellung → AB), damit keine Datei
 * fehlt, nur weil sie am Vorbeleg hängt und nicht am Beleg selbst.
 *
 * `defaultSelected` entscheidet über die Vorauswahl: die Einkaufsanfrage hat
 * ihre Druckdaten schon immer mitgeschickt (alles an), Angebot, AB und
 * Bestellung noch nie (alles aus) — dort soll ein Versand nicht plötzlich
 * Dateien mitnehmen, die vorher nie mitgingen.
 */
export const usePrintFiles = (apiClient, documentType, documentId, { enabled = true, defaultSelected = false } = {}) => {
  const [files, setFiles] = useState([]);
  const [loading, setLoading] = useState(false);
  const [selectedIds, setSelectedIds] = useState([]);

  useEffect(() => {
    if (!enabled || !documentType || !documentId) return;
    let cancelled = false;
    (async () => {
      setLoading(true);
      try {
        const res = await apiClient.get(`/print-files/${documentType}/${documentId}`);
        if (cancelled) return;
        const loaded = res.data || [];
        setFiles(loaded);
        setSelectedIds(defaultSelected ? loaded.map(f => f.file_id) : []);
      } catch {
        if (!cancelled) { setFiles([]); setSelectedIds([]); }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => { cancelled = true; };
  }, [apiClient, documentType, documentId, enabled, defaultSelected]);

  const toggle = useCallback((fileId) => {
    setSelectedIds(prev => prev.includes(fileId) ? prev.filter(id => id !== fileId) : [...prev, fileId]);
  }, []);

  const setAll = useCallback((on, ids) => {
    setSelectedIds(on ? (ids || files.map(f => f.file_id)) : []);
  }, [files]);

  return { files, loading, selectedIds, setSelectedIds, toggle, setAll };
};

/**
 * Ordnet die Dateien eines Empfängers in drei Töpfe: seine eigenen, die ohne
 * Zuordnung und die fremder Lieferanten.
 *
 * **Sichtbar sind immer alle drei.** Eine Filterung würde Dateien wortlos
 * verschlucken, und in der Praxis muss man auch mal die Druckdaten eines
 * anderen Lieferanten mitschicken (Werkzeugwechsel, Nachproduktion bei einem
 * zweiten Lieferanten). Die Zuordnung steuert deshalb nur noch die
 * **Vorauswahl** (`preselectedFileIds`) und die Gruppenüberschriften.
 *
 * Die Zuordnung steckt an der Position (`supplier_id`) und ist im Bestand
 * lückenhaft — Dateien ohne sie gehören keinem Empfänger exklusiv.
 * Ohne `supplierId` (frei eingetippte Adresse) gibt es keine „eigenen".
 */
export const groupFilesBySupplier = (files, supplierId) => {
  const own = [];
  const unassigned = [];
  const foreign = [];
  for (const file of files || []) {
    const ids = file.supplier_ids || [];
    if (ids.length === 0) unassigned.push(file);
    else if (supplierId && ids.includes(supplierId)) own.push(file);
    else foreign.push(file);
  }
  return { own, unassigned, foreign };
};

/**
 * Dateien, die für diesen Empfänger vorausgewählt werden: seine eigenen und die
 * ohne Zuordnung. Fremde bleiben ungehakt — sichtbar, aber bewusst zuzuwählen,
 * damit beim schnellen Durchklicken keine fremden Druckdaten mitgehen.
 *
 * Ohne `supplierId` weiß das System nicht, wem die Adresse gehört; dann ist
 * alles vorausgewählt.
 */
export const preselectedFileIds = (files, supplierId) =>
  (files || [])
    .filter(file => {
      const ids = file.supplier_ids || [];
      return ids.length === 0 || !supplierId || ids.includes(supplierId);
    })
    .map(file => file.file_id);

/** Lieferantennamen einer Datei, aus den Fundstellen zusammengetragen. */
export const supplierNamesOf = (file) => {
  const names = [];
  for (const pos of file?.positions || []) {
    if (pos.supplier_name && !names.includes(pos.supplier_name)) names.push(pos.supplier_name);
  }
  return names;
};

/** Menschenlesbare Dateigröße; 0/unbekannt ergibt einen leeren String. */
export const formatFileSize = (bytes) => {
  const value = Number(bytes) || 0;
  if (!value) return '';
  if (value < 1024) return `${value} B`;
  if (value < 1024 * 1024) return `${Math.round(value / 1024)} KB`;
  return `${(value / (1024 * 1024)).toFixed(1)} MB`;
};

/** Kurzer Herkunftstext: „Pos. 2" bzw. „Pos. 2 · Einkaufsanfrage EA-2026-00017". */
export const originLabel = (file) => {
  const positions = file?.positions || [];
  if (positions.length === 0) return '';
  const own = positions.find(p => p.is_own_document);
  const source = own || positions[0];
  const pos = source.position_number ? `Pos. ${source.position_number}` : '';
  if (own) return [pos, source.article_name].filter(Boolean).join(' · ');
  const doc = [source.document_label, source.document_number].filter(Boolean).join(' ');
  return [pos, doc].filter(Boolean).join(' · ');
};
