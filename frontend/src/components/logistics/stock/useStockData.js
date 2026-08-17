import { useEffect, useState } from 'react';
import apiClient from '../../../utils/apiClient';
import { useConfirm } from '../../../hooks/useConfirm';
import { formatNum } from './stockFormat';

/**
 * Daten und Mutationen des Lagerbestand-Tabs.
 *
 * Aggregation, Zählweise, Warnstufe und Historie kommen serverseitig aus
 * `GET /api/internal-warehouse-stock` – dort ist auch festgelegt, dass
 * `versendet` Historie und kein Bestand ist (STOCK_STATUSES) und wann eine
 * Lagerware kritisch ist (`stock_level`). Hier wird nichts davon nachgerechnet.
 */
const useStockData = ({ toast, initialCriticalOnly = false }) => {
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [hasWarehouse, setHasWarehouse] = useState(true);
  const [search, setSearch] = useState('');
  const [expanded, setExpanded] = useState(new Set());
  const [sortConfig, setSortConfig] = useState({ key: 'article_name', direction: 'asc' });
  const [planned, setPlanned] = useState([]);
  const [totals, setTotals] = useState({});
  const [plannedOnly, setPlannedOnly] = useState(false);
  const [criticalOnly, setCriticalOnly] = useState(initialCriticalOnly);
  const confirm = useConfirm();

  useEffect(() => { load(); }, []);

  const load = async () => {
    setLoading(true);
    try {
      const res = await apiClient.get('/internal-warehouse-stock');
      // Ohne definierten Lager-Kunden liefert der Endpunkt warehouse_customer: null.
      setHasWarehouse(Boolean(res.data?.warehouse_customer));
      setRows(res.data?.items || []);
      // Reservierte Positionen kommen getrennt – sie zählen bewusst nicht in die
      // Bestandszeile des Artikels.
      setPlanned(res.data?.planned || []);
      setTotals(res.data?.totals || {});
    } catch (err) {
      // Netzwerk-/Serverfehler ist kein „kein Lager-Kunde" – Hinweis nicht fälschlich zeigen.
      setRows([]);
      setPlanned([]);
      setTotals({});
      toast({
        title: 'Fehler',
        description: err.response?.data?.detail || 'Lagerbestand konnte nicht geladen werden',
        variant: 'destructive',
      });
    }
    setLoading(false);
  };

  const fail = (err, fallback) => toast({
    title: 'Fehler',
    description: err.response?.data?.detail || fallback,
    variant: 'destructive',
  });

  const requestSort = (key) => {
    setSortConfig((prev) => prev.key === key
      ? { key, direction: prev.direction === 'asc' ? 'desc' : 'asc' }
      : { key, direction: 'asc' });
  };

  const toggle = (key) => {
    setExpanded((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key); else next.add(key);
      return next;
    });
  };

  // ─── Zeilen zusammenführen, filtern, sortieren ──────────────────
  // Freier Bestand und geplante Positionen landen in einer Liste, damit
  // Sortierung, Suche und Filter einheitlich wirken. Geplante Zeilen sind über
  // `isPlanned` unterscheidbar und bringen ihre Menge in `quantity` mit.
  const matchesSearch = (r) => {
    if (!search) return true;
    const s = search.toLowerCase();
    return (r.article_name || '').toLowerCase().includes(s)
      || (r.variant_number || '').toLowerCase().includes(s)
      || (r.planned_customer_name || '').toLowerCase().includes(s);
  };

  const isCritical = (r) => r.stock_level === 'empty' || r.stock_level === 'low';

  const stockRows = plannedOnly ? [] : rows
    .filter(matchesSearch)
    .filter((r) => !criticalOnly || isCritical(r))
    .map((r) => ({
      ...r,
      isPlanned: false,
      key: `${r.article_id || '_'}|${r.variant_id || '_'}`,
      variant_number: r.variant_number || '',
    }));

  // Eine geplante Auslagerung ist nie „kritisch" – der Filter blendet sie aus,
  // sonst stünden im Kritisch-Blick Zeilen ohne Warnung.
  const plannedRows = (criticalOnly ? [] : planned).filter(matchesSearch).map((p) => ({
    ...p,
    isPlanned: true,
    key: `planned|${p.id}`,
    variant_number: p.variant_number || '',
  }));

  const groups = [...stockRows, ...plannedRows];

  const getVal = (g, key) => {
    switch (key) {
      case 'article_name': return (g.article_name || '').toLowerCase();
      case 'variant_number': return (g.variant_number || '').toLowerCase();
      case 'preis': return g.stock_article?.price_per_1000 ?? -1;
      // Geplante Zeilen führen ihre Menge in `quantity` und haben keine
      // Status-Mengen – bei den Bestandsspalten zählen sie als 0.
      case 'eingelagert': return g.isPlanned ? 0 : (g.offen || 0);
      case 'geplant': return g.isPlanned ? (g.quantity || 0) : 0;
      case 'in_verpackung': return g.isPlanned ? 0 : (g.in_verpackung || 0);
      case 'fertig': return g.isPlanned ? 0 : (g.fertig || 0);
      default: return 0;
    }
  };
  groups.sort((a, b) => {
    const av = getVal(a, sortConfig.key);
    const bv = getVal(b, sortConfig.key);
    const cmp = typeof av === 'number' && typeof bv === 'number' ? av - bv : String(av).localeCompare(String(bv), 'de');
    return sortConfig.direction === 'asc' ? cmp : -cmp;
  });

  // ─── Mutationen ─────────────────────────────────────────────────

  const pick = async (group, { quantity, customer_id, transport_provider, scheduled_at }) => {
    const res = await apiClient.post('/packing-items/lager-pick', {
      article_id: group.article_id,
      variant_id: group.variant_id,
      quantity, customer_id, transport_provider, scheduled_at,
    });
    toast({
      title: scheduled_at ? 'Reserviert & geplant' : 'Ausgelagert',
      description: res.data.message,
    });
    await load();
  };

  // Korrektur einzelner Lager-Positionen: seit Lagerware nicht mehr in der
  // Packliste steht, ist das hier der einzige Weg, eine Fehlbuchung zu heilen.
  const correct = async (position, { quantity, note }) => {
    const res = await apiClient.post('/packing-items/lager-correct', {
      packing_item_id: position.id, quantity, note,
    });
    toast({ title: 'Korrigiert', description: res.data.message });
    await load();
  };

  const saveStockArticle = async (payload, existingId) => {
    if (existingId) {
      await apiClient.put(`/stock-articles/${existingId}`, payload);
      toast({ title: 'Gespeichert', description: 'Lagerware aktualisiert' });
    } else {
      await apiClient.post('/stock-articles', payload);
      toast({ title: 'Angelegt', description: 'Lagerware angelegt' });
    }
    await load();
  };

  const bookIn = async (stockArticleId, { quantity, note }) => {
    const res = await apiClient.post(`/stock-articles/${stockArticleId}/booking`, { quantity, note });
    toast({ title: 'Zugang gebucht', description: res.data.message });
    await load();
  };

  const deleteStockArticle = async (group) => {
    const master = group.stock_article;
    if (!master) return;
    const ok = await confirm({
      title: 'Lagerware entfernen',
      description:
        `Soll „${group.article_name}" nicht mehr als Lagerware geführt werden? `
        + 'Festpreis und Mindestbestand gehen verloren. Der vorhandene Bestand '
        + 'bleibt im Lager stehen und wird nur nicht mehr überwacht.',
      confirmText: 'Entfernen',
      cancelText: 'Abbrechen',
    });
    if (!ok) return;
    try {
      const res = await apiClient.delete(`/stock-articles/${master.id}`);
      toast({ title: 'Entfernt', description: res.data.message });
      await load();
    } catch (err) {
      fail(err, 'Entfernen fehlgeschlagen');
    }
  };

  const cancelPlan = async (p) => {
    const ok = await confirm({
      title: 'Planung aufheben',
      description:
        `Soll die geplante Auslagerung von ${formatNum(p.quantity)} Stk. „${p.article_name}" `
        + `an „${p.planned_customer_name || '—'}" (KW ${p.calendar_week}) aufgehoben werden? `
        + 'Die Menge steht danach wieder als freier Lagerbestand zur Verfügung.',
      confirmText: 'Planung aufheben',
      cancelText: 'Abbrechen',
    });
    if (!ok) return;
    try {
      const res = await apiClient.post('/packing-items/cancel-lager-plan', { packing_item_id: p.id });
      toast({ title: 'Planung aufgehoben', description: res.data.message });
      await load();
    } catch (err) {
      fail(err, 'Aufheben fehlgeschlagen');
    }
  };

  const deletePlanned = async (p) => {
    const ok = await confirm({
      title: 'Geplante Position löschen',
      description:
        `Sollen ${formatNum(p.quantity)} Stk. „${p.article_name}" endgültig entfernt werden? `
        + 'Die Menge kommt nicht in den Lagerbestand zurück – dafür „Planung aufheben" nutzen.',
      confirmText: 'Löschen',
      cancelText: 'Abbrechen',
    });
    if (!ok) return;
    try {
      await apiClient.delete(`/packing-items/${p.id}`);
      toast({ title: 'Gelöscht', description: 'Geplante Position entfernt' });
      await load();
    } catch (err) {
      fail(err, 'Löschen fehlgeschlagen');
    }
  };

  const deletePosition = async (group, position) => {
    const ok = await confirm({
      title: 'Position löschen',
      description:
        `Sollen ${formatNum(position.quantity_production)} Stk. `
        + `„${group.article_name}" endgültig aus dem Lagerbestand entfernt werden? `
        + 'Die Menge wird nicht an die Ursprungsposition zurückgegeben.',
      confirmText: 'Löschen',
      cancelText: 'Abbrechen',
    });
    if (!ok) return;
    try {
      await apiClient.delete(`/packing-items/${position.id}`);
      toast({ title: 'Gelöscht', description: 'Position aus dem Lagerbestand entfernt' });
      await load();
    } catch (err) {
      fail(err, 'Löschen fehlgeschlagen');
    }
  };

  return {
    loading, hasWarehouse, groups, totals, rows,
    search, setSearch,
    plannedOnly, setPlannedOnly,
    criticalOnly, setCriticalOnly,
    sortConfig, requestSort,
    expanded, toggle,
    load, fail,
    pick, correct, saveStockArticle, bookIn, deleteStockArticle,
    cancelPlan, deletePlanned, deletePosition,
  };
};

export default useStockData;
