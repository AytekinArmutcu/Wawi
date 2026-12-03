import React, { useState, useEffect, useCallback, useMemo } from 'react';
import { hatLaenge } from '../shared/articleFields';
import { X, Plus, Trash2, Info } from 'lucide-react';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import DynamicFormRenderer from '../shared/DynamicFormRenderer';
import { useToast } from '../../hooks/use-toast';
import { ladefehler } from '../../utils/ladefehler';
import { waehlbareProdukte } from '../../utils/produktAuswahl';
import { kundenName, waehlbareKunden } from '../../utils/kundenAuswahl';
import { useKundenAuswahl } from '../shared/useKundenAuswahl';
import { useProduktAuswahl } from '../shared/useProduktAuswahl';

/**
 * QuickPurchaseOrderModal – Schnellanlage einer Bestellung direkt aus dem
 * Produktionsplan. Optimiert für kleine Aufträge mit knapper Eingabe.
 */
const emptyPosition = () => ({
  article_id: '',
  article_name: '',
  variant_id: '',
  variant_number: '',
  quantity: '',
  purchase_price_per_1000: '',
  sales_price_per_1000: '',
  width: '',
  length: '',
  bottom_fold: '',
  bottom_width: '',
  header_size: '',
  side_pocket: '',
  folds: '',
  flap: '',
  material: '',
  material_thickness: '',
  material_look: '',
  print_sides: 'none',
  color_count: '0',
  print_motif: '',
  template_id: null,
  template_version: null,
  template_values: {},
});

const QuickPurchaseOrderModal = ({ show, onClose, onCreated, apiClient }) => {
  const { toast } = useToast();

  // Schlanke, vollständige Kundenauswahl, geladen beim Öffnen (seit 2026-11-24).
  const { kunden: customers } = useKundenAuswahl(apiClient, toast, { aktiv: show });
  const [suppliers, setSuppliers] = useState([]);
  // Schlanke Produktauswahl, geladen beim Öffnen (seit 2026-11-24, §5.10);
  // die Artikel eines gewählten Produkts kommen über `mitArtikeln`.
  const { produkte: articles, mitArtikeln, laedtArtikel } = useProduktAuswahl(apiClient, toast, { aktiv: show });
  const [templates, setTemplates] = useState([]);
  const [productSettings, setProductSettings] = useState(null);

  const [customerId, setCustomerId] = useState('');
  const [supplierId, setSupplierId] = useState('');
  const [statusTarget, setStatusTarget] = useState('draft');
  const [createSalesQuote, setCreateSalesQuote] = useState(false);
  const [deliveryWeek, setDeliveryWeek] = useState('');
  const [deliveryYear, setDeliveryYear] = useState(new Date().getFullYear());

  const [positions, setPositions] = useState([emptyPosition()]);
  const [saving, setSaving] = useState(false);

  // Initial-Laden – Stammdaten holen
  useEffect(() => {
    if (!show) return undefined;
    let cancelled = false;
    Promise.all([
      apiClient.get('/suppliers'),
      apiClient.get('/product-templates').catch(ladefehler(toast, 'Produkt-Templates', { data: [] })),
      apiClient.get('/product-settings').catch(ladefehler(toast, 'Produkteinstellungen', { data: null })),
    ]).then(([sR, tR, psR]) => {
      if (cancelled) return;
      const ext = (d) => (Array.isArray(d) ? d : d?.items || d?.suppliers || []);
      setSuppliers(ext(sR.data));
      setTemplates(Array.isArray(tR.data) ? tR.data : tR.data?.items || []);
      setProductSettings(psR.data || null);
    }).catch(() => {
      if (!cancelled) toast({ title: 'Fehler', description: 'Stammdaten konnten nicht geladen werden', variant: 'destructive' });
    });
    return () => { cancelled = true; };
  }, [show, apiClient, toast]);

  const articlesById = useMemo(() => {
    const m = {};
    articles.forEach((a) => { m[a.id] = a; });
    return m;
  }, [articles]);
  const templatesByArticleId = useMemo(() => {
    const m = {};
    templates.forEach((t) => {
      if (t.is_active && t.article_id) m[t.article_id] = t;
    });
    return m;
  }, [templates]);

  const updatePos = useCallback((idx, patch) => {
    setPositions((prev) => {
      const next = [...prev];
      next[idx] = { ...next[idx], ...patch };
      return next;
    });
  }, []);

  const onArticleChange = (idx, articleId) => {
    const a = articlesById[articleId];
    const tpl = templatesByArticleId[articleId];
    const patch = {
      article_id: articleId,
      article_name: a?.name || '',
      variant_id: '',
      variant_number: '',
      template_id: tpl?.id || null,
      template_version: tpl?.version || null,
      template_values: {},
    };
    updatePos(idx, patch);
    if (articleId) mitArtikeln(articleId);
  };

  const onSelectVariant = (idx, variant) => {
    const VARIANT_KEYS = [
      'material', 'material_thickness', 'material_look',
      'width', 'length', 'bottom_width', 'bottom_fold',
      'header_size', 'side_pocket', 'folds', 'flap',
      'print_sides', 'color_count', 'print_motif',
      'compound_materials',
      'template_id', 'template_version', 'template_values',
    ];
    const patch = {
      variant_id: variant.id,
      variant_number: variant.article_number_7 || variant.name || '',
    };
    VARIANT_KEYS.forEach((k) => {
      if (variant[k] !== undefined && variant[k] !== null) patch[k] = variant[k];
    });
    updatePos(idx, patch);
  };

  const addPosition = () => setPositions((prev) => [...prev, emptyPosition()]);
  const removePosition = (idx) => setPositions((prev) => prev.filter((_, i) => i !== idx));

  const canSave = customerId && supplierId && positions.length > 0
    && positions.every((p) => p.article_id && parseFloat(p.quantity) > 0);

  const handleSave = async () => {
    if (!canSave) {
      toast({ title: 'Unvollständig', description: 'Bitte Kunde, Lieferant, Artikel und Menge ausfüllen', variant: 'destructive' });
      return;
    }
    setSaving(true);
    try {
      const payload = {
        customer_id: customerId,
        supplier_id: supplierId,
        status_target: statusTarget,
        create_sales_quote: createSalesQuote,
        delivery_week: deliveryWeek ? parseInt(deliveryWeek, 10) : null,
        delivery_year: deliveryYear ? parseInt(deliveryYear, 10) : null,
        items: positions.map((p, i) => ({
          ...p,
          position_number: i + 1,
          quantity: parseFloat(p.quantity) || 0,
          purchase_price_per_1000: parseFloat(p.purchase_price_per_1000) || 0,
          sales_price_per_1000: parseFloat(p.sales_price_per_1000) || 0,
          width: p.width ? parseFloat(p.width) : null,
          length: p.length ? parseFloat(p.length) : null,
          bottom_fold: p.bottom_fold ? parseFloat(p.bottom_fold) : null,
          bottom_width: p.bottom_width ? parseFloat(p.bottom_width) : null,
          header_size: p.header_size ? parseFloat(p.header_size) : null,
          side_pocket: p.side_pocket ? parseFloat(p.side_pocket) : null,
          folds: p.folds ? parseFloat(p.folds) : null,
          flap: p.flap ? parseFloat(p.flap) : null,
          material_thickness: p.material_thickness ? parseFloat(p.material_thickness) : null,
        })),
      };
      const res = await apiClient.post('/purchase-orders/quick-create', payload);
      toast({ title: 'Bestellung angelegt', description: `Bestellnummer: ${res.data.order_number}` });
      onCreated?.(res.data);
      onClose();
    } catch (e) {
      toast({ title: 'Fehler', description: e.response?.data?.detail || 'Bestellung konnte nicht angelegt werden', variant: 'destructive' });
    }
    setSaving(false);
  };

  if (!show) return null;

  const customerOpts = waehlbareKunden(customers, customerId);
  const supplierOpts = suppliers.filter((s) => s.is_active !== false);
  const customerLabel = (c) => kundenName(c) || c.customer_number || c.id;
  const supplierLabel = (s) => s.company || s.name || [s.first_name, s.last_name].filter(Boolean).join(' ') || s.id;

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4" data-testid="quick-po-modal">
      <div className="bg-white rounded-lg shadow-xl max-w-5xl w-full max-h-[92vh] overflow-y-auto">
        <div className="flex justify-between items-center p-5 border-b sticky top-0 bg-white z-10">
          <h2 className="text-xl font-bold">Neue Bestellung (Schnellanlage)</h2>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-700" data-testid="quick-po-close">
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="p-5 space-y-5">
          {/* Globale Felder */}
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <div>
              <label className="form-label text-xs">Kunde *</label>
              <select className="form-input" value={customerId} onChange={(e) => setCustomerId(e.target.value)} data-testid="quick-po-customer">
                <option value="">Bitte wählen…</option>
                {customerOpts.map((c) => (
                  <option key={c.id} value={c.id}>{customerLabel(c)}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="form-label text-xs">Lieferant *</label>
              <select className="form-input" value={supplierId} onChange={(e) => setSupplierId(e.target.value)} data-testid="quick-po-supplier">
                <option value="">Bitte wählen…</option>
                {supplierOpts.map((s) => (
                  <option key={s.id} value={s.id}>{supplierLabel(s)}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="form-label text-xs">Liefer-KW</label>
              <Input type="number" min="1" max="53" value={deliveryWeek} onChange={(e) => setDeliveryWeek(e.target.value)} data-testid="quick-po-week" />
            </div>
            <div>
              <label className="form-label text-xs">Jahr</label>
              <Input type="number" value={deliveryYear} onChange={(e) => setDeliveryYear(e.target.value)} data-testid="quick-po-year" />
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-6 bg-gray-50 rounded p-3">
            <label className="flex items-center gap-2 text-sm">
              <input type="radio" name="status" value="draft" checked={statusTarget === 'draft'} onChange={() => setStatusTarget('draft')} data-testid="quick-po-status-draft" />
              Als Entwurf speichern
            </label>
            <label className="flex items-center gap-2 text-sm">
              <input type="radio" name="status" value="ordered" checked={statusTarget === 'ordered'} onChange={() => setStatusTarget('ordered')} data-testid="quick-po-status-ordered" />
              Sofort bestellen
            </label>
            <label className="flex items-center gap-2 text-sm ml-auto">
              <input type="checkbox" checked={createSalesQuote} onChange={(e) => setCreateSalesQuote(e.target.checked)} data-testid="quick-po-create-quote" />
              Kundenauftrag dazu erzeugen
              <span
                className="inline-flex items-center text-gray-400 hover:text-gray-600 cursor-help"
                title="Legt zusätzlich ein freigegebenes Angebot + Auftragsbestätigung an, damit der Folgeprozess (Lieferschein, Rechnung) wie üblich greift."
                data-testid="quick-po-create-quote-info"
              >
                <Info className="h-4 w-4" />
              </span>
            </label>
          </div>

          {/* Positionen */}
          {positions.map((pos, idx) => {
            const article = articlesById[pos.article_id];
            const variants = article?.variants || [];
            const tpl = pos.article_id ? templatesByArticleId[pos.article_id] : null;
            return (
              <div key={idx} className="border rounded-lg p-4 space-y-3" data-testid={`quick-po-position-${idx}`}>
                <div className="flex items-center justify-between">
                  <div className="text-sm font-semibold">Position {idx + 1}</div>
                  {positions.length > 1 && (
                    <button onClick={() => removePosition(idx)} className="text-red-500 hover:text-red-700" data-testid={`quick-po-remove-${idx}`}>
                      <Trash2 className="h-4 w-4" />
                    </button>
                  )}
                </div>

                <div className="grid grid-cols-3 gap-3">
                  <div>
                    <label className="form-label text-xs">Produkt *</label>
                    <select className="form-input" value={pos.article_id} onChange={(e) => onArticleChange(idx, e.target.value)} data-testid={`quick-po-article-${idx}`}>
                      <option value="">Bitte wählen…</option>
                      {/* Stillgelegte Produkte stehen nicht zur Wahl, das gewählte bleibt (CLAUDE.md §5.1a). */}
                      {waehlbareProdukte(articles, pos.article_id).map((a) => (
                        <option key={a.id} value={a.id}>{a.name}</option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="form-label text-xs">Artikel</label>
                    <select className="form-input" value={pos.variant_id} onChange={(e) => {
                      const v = variants.find((vv) => vv.id === e.target.value);
                      if (v) onSelectVariant(idx, v);
                      else updatePos(idx, { variant_id: '', variant_number: '' });
                    }} data-testid={`quick-po-variant-${idx}`}>
                      <option value="">– neu –</option>
                      {laedtArtikel(pos.article_id) && !Array.isArray(article?.variants) && (
                        <option value="" disabled>Artikel werden geladen…</option>
                      )}
                      {variants.map((v) => (
                        <option key={v.id} value={v.id}>{v.article_number_7 || v.name}</option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="form-label text-xs">Menge *</label>
                    <Input type="number" value={pos.quantity} onChange={(e) => updatePos(idx, { quantity: e.target.value })} data-testid={`quick-po-qty-${idx}`} />
                  </div>
                </div>

                <div className="grid grid-cols-3 gap-3">
                  <div>
                    <label className="form-label text-xs">EK-Preis pro 1000</label>
                    <Input type="number" step="0.01" value={pos.purchase_price_per_1000} onChange={(e) => updatePos(idx, { purchase_price_per_1000: e.target.value })} data-testid={`quick-po-ek-${idx}`} />
                  </div>
                  <div>
                    <label className="form-label text-xs">VK-Preis pro 1000</label>
                    <Input type="number" step="0.01" value={pos.sales_price_per_1000} onChange={(e) => updatePos(idx, { sales_price_per_1000: e.target.value })} data-testid={`quick-po-vk-${idx}`} />
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="form-label text-xs">Breite (mm)</label>
                    <Input type="number" value={pos.width} onChange={(e) => updatePos(idx, { width: e.target.value })} />
                  </div>
                  {/* Meterware ohne Länge blendet das Feld aus, ein Wert hält es. */}
                  {hatLaenge(article, pos) && (
                    <div>
                      <label className="form-label text-xs">Länge (mm)</label>
                      <Input type="number" value={pos.length} onChange={(e) => updatePos(idx, { length: e.target.value })} />
                    </div>
                  )}
                </div>

                <div className="grid grid-cols-3 gap-3">
                  <div>
                    <label className="form-label text-xs">Material</label>
                    <select className="form-input" value={pos.material || ''} onChange={(e) => updatePos(idx, { material: e.target.value })}>
                      <option value="">–</option>
                      {(productSettings?.material_types || []).filter((m) => m.is_active).map((m) => (
                        <option key={m.value} value={m.value}>{m.label}</option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="form-label text-xs">Stärke (µ)</label>
                    <Input type="number" step="0.1" value={pos.material_thickness} onChange={(e) => updatePos(idx, { material_thickness: e.target.value })} />
                  </div>
                  <div>
                    <label className="form-label text-xs">Material-Optik</label>
                    <select className="form-input" value={pos.material_look || ''} onChange={(e) => updatePos(idx, { material_look: e.target.value })}>
                      <option value="">–</option>
                      {(productSettings?.material_look_options || []).filter((m) => m.is_active).map((m) => (
                        <option key={m.value} value={m.value}>{m.label}</option>
                      ))}
                    </select>
                  </div>
                </div>

                <div className="grid grid-cols-3 gap-3">
                  <div>
                    <label className="form-label text-xs">Druckseiten</label>
                    <select className="form-input" value={pos.print_sides || 'none'} onChange={(e) => updatePos(idx, { print_sides: e.target.value })}>
                      <option value="none">Kein Druck</option>
                      {(productSettings?.print_sides_options || []).filter((p) => p.is_active).map((p) => (
                        <option key={p.value} value={p.value}>{p.label}</option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="form-label text-xs">Farbanzahl</label>
                    <select className="form-input" value={pos.color_count || '0'} onChange={(e) => updatePos(idx, { color_count: e.target.value })}>
                      <option value="0">0</option>
                      {(productSettings?.color_count_options || []).filter((c) => c.is_active).map((c) => (
                        <option key={c.value} value={c.value}>{c.label}</option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="form-label text-xs">Druckmotiv</label>
                    <select className="form-input" value={pos.print_motif || ''} onChange={(e) => updatePos(idx, { print_motif: e.target.value })}>
                      <option value="">–</option>
                      {(productSettings?.print_motif_options || []).filter((p) => p.is_active).map((p) => (
                        <option key={p.value} value={p.value}>{p.label}</option>
                      ))}
                    </select>
                  </div>
                </div>

                {tpl && tpl.fields?.length > 0 && (
                  <div className="bg-blue-50/50 border border-blue-200 rounded p-3">
                    <div className="text-xs font-semibold text-blue-900 mb-2">Produkt-Template: {tpl.name}</div>
                    <DynamicFormRenderer
                      template={tpl}
                      values={pos.template_values || {}}
                      onChange={(values) => updatePos(idx, { template_values: values })}
                    />
                  </div>
                )}
              </div>
            );
          })}

          <Button variant="outline" onClick={addPosition} data-testid="quick-po-add-position" className="w-full">
            <Plus className="h-4 w-4 mr-2" /> Weitere Position
          </Button>
        </div>

        <div className="flex justify-end gap-2 p-5 border-t sticky bottom-0 bg-white">
          <Button variant="outline" onClick={onClose} disabled={saving}>Abbrechen</Button>
          <Button onClick={handleSave} disabled={!canSave || saving} data-testid="quick-po-save">
            {saving ? 'Speichere…' : statusTarget === 'ordered' ? 'Bestellen' : 'Als Entwurf speichern'}
          </Button>
        </div>
      </div>
    </div>
  );
};

export default QuickPurchaseOrderModal;
