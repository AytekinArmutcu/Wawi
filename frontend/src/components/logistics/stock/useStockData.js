import { useEffect, useState } from 'react';
import apiClient from '../../../utils/apiClient';
import { useConfirm } from '../../../hooks/useConfirm';
import { formatNum } from './stockFormat';
import { ladeArtikel } from '../../../utils/produktAuswahl';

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
  // Der Lager-Kunde ist der Empfänger einer Nachbestellung.
  const [warehouse, setWarehouse] = useState(null);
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
      setWarehouse(res.data?.warehouse_customer || null);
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
  // `quantity_before` ist die Menge, die der Dialog angezeigt hat: hat sich
  // der Bestand inzwischen bewegt, lehnt der Server ab, statt die eingegebene
  // Zahl auf einen überholten Stand zu schreiben (AUDIT.md #69).
  const correct = async (position, { quantity, note }) => {
    const res = await apiClient.post('/packing-items/lager-correct', {
      packing_item_id: position.id, quantity, note,
      quantity_before: position.quantity_production,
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

  /**
   * Nachbestellen als **Bestellung** (Entwurf) über `quick-create`.
   *
   * Empfänger ist der Lager-Kunde — nur so landet die Ware nach dem
   * Wareneingang wieder im Lagerbestand (§5.5a). Bewusst `status_target:
   * "draft"`: `"ordered"` würde serverseitig zusätzlich eine
   * Auftragsbestätigung anlegen, und eine AB an das eigene Lager ergibt keinen
   * Sinn. Ebenso kein Schatten-Angebot — es gibt keine Kundenrechnung, und der
   * Wareneingang braucht das Angebot nur optional für die Wunsch-KW.
   */
  const reorder = async (group, { quantity, week, year }) => {
    const master = group.stock_article || {};
    // Spezifikation aus der Artikel-Variante, damit auf der Bestellung steht,
    // was bestellt wird (Material, Maße) und nicht nur eine Nummer. Geladen
    // wird nur dieser eine Artikel (`ladeArtikel`, seit 2026-11-24), nicht
    // das ganze Produkt samt aller Artikel.
    let variant = null;
    try {
      variant = (await ladeArtikel(apiClient, group.variant_id))?.variant || null;
    } catch {
      // Ohne Variante geht es auch – dann eben ohne Spezifikation.
    }

    const item = {
      position_number: 1,
      article_id: group.article_id,
      article_name: group.article_name,
      variant_id: group.variant_id || null,
      variant_number: group.variant_number || null,
      quantity,
      purchase_price_per_1000: master.purchase_price_per_1000 || 0,
      sales_price_per_1000: master.price_per_1000 || 0,
      // Schützt vor einer Geistervariante: `_auto_link_articles` überspringt
      // Lagerware mit `variant_id`, statt über einen unvollständigen
      // Fingerprint eine neue Variante anzulegen.
      is_stock_item: true,
      stock_article_id: master.id || null,
    };
    if (variant) {
      ['material', 'material_thickness', 'material_look', 'print_sides', 'color_count',
        'print_motif', 'width', 'length', 'weight_per_1000', 'bottom_width', 'bottom_fold',
        'header_size', 'side_pocket', 'folds', 'flap', 'compound_materials',
        'template_id', 'template_version', 'template_values',
      ].forEach((f) => { if (variant[f] !== undefined && variant[f] !== null) item[f] = variant[f]; });
    }

    const res = await apiClient.post('/purchase-orders/quick-create', {
      customer_id: warehouse?.id,
      supplier_id: master.supplier_id,
      delivery_week: week,
      delivery_year: year,
      status_target: 'draft',
      items: [item],
    });
    toast({
      title: 'Bestellung angelegt',
      description: `${res.data.order_number} über ${formatNum(quantity)} Stk. — als Entwurf, bitte prüfen und absenden`,
      duration: 8000,
    });
    await load();
    return res.data;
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

  // Ein „Löschen" für geplante Auslagerungen gibt es bewusst **nicht** mehr: es
  // hätte die reservierte Menge ersatzlos entfernt, ohne sie ins Lager
  // zurückzubuchen. Wer eine Planung loswerden will, hebt sie auf — dann liegt
  // die Menge wieder frei im Bestand und lässt sich dort korrigieren.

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
    loading, hasWarehouse, warehouse, groups, totals, rows,
    search, setSearch,
    plannedOnly, setPlannedOnly,
    criticalOnly, setCriticalOnly,
    sortConfig, requestSort,
    expanded, toggle,
    load, fail,
    pick, correct, saveStockArticle, bookIn, deleteStockArticle, reorder,
    cancelPlan, deletePosition,
  };
};

export default useStockData;
