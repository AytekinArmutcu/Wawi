import React, { useState, useEffect, useMemo } from 'react';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { Label } from '../ui/label';
import { Textarea } from '../ui/textarea';
import { Switch } from '../ui/switch';
import { Checkbox } from '../ui/checkbox';
import { Select, SelectTrigger, SelectValue, SelectContent, SelectItem } from '../ui/select';
import { Badge } from '../ui/badge';
import { useToast } from '../../hooks/use-toast';
import { useConfirm } from '../../hooks/useConfirm';
import {
  Plus, Trash2, Edit, Save, X, GripVertical, ArrowUp, ArrowDown,
  FileText, Library, Check, Copy
} from 'lucide-react';
import DynamicFormRenderer from '../shared/DynamicFormRenderer';
import { SPRACHEN, feldTexte, feldTextePayload, nameInDerMail } from './feldTexte';

const FIELD_TYPES = [
  { value: 'text', label: 'Textfeld' },
  { value: 'number', label: 'Zahl' },
  { value: 'textarea', label: 'Langer Text' },
  { value: 'select', label: 'Dropdown (Einzelauswahl)' },
  { value: 'multiselect', label: 'Mehrfachauswahl' },
  { value: 'toggle', label: 'Ja/Nein (Toggle)' },
  { value: 'date', label: 'Datum' },
];

const emptyField = () => ({
  label: '',
  key: '',
  type: 'text',
  required: false,
  allow_alternatives: false,
  allow_multiple: false,
  options: [],
  default_value: null,
  condition: null,
  // Feldname je Sprache, Einheit und ihre Übersetzung (`feldTexte.js`).
  ...feldTexte(null),
});

const ProductTemplatesPage = ({ apiClient, embedded = false }) => {
  const { toast } = useToast();
  const confirm = useConfirm();
  const [templates, setTemplates] = useState([]);
  const [articles, setArticles] = useState([]);
  const [libraryItems, setLibraryItems] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [loading, setLoading] = useState(true);
  const [includeInactive, setIncludeInactive] = useState(false);

  // Editor state
  const [newTemplateName, setNewTemplateName] = useState('');
  const [newTemplateDesc, setNewTemplateDesc] = useState('');
  const [newTemplateArticleId, setNewTemplateArticleId] = useState('');
  const [editingFieldId, setEditingFieldId] = useState(null);
  const [fieldDraft, setFieldDraft] = useState(emptyField());
  const [dragId, setDragId] = useState(null);

  // Library modal state
  const [showLibraryModal, setShowLibraryModal] = useState(false);
  const [libraryDraft, setLibraryDraft] = useState(emptyField());
  const [editingLibraryId, setEditingLibraryId] = useState(null);

  // Duplicate modal state
  const [showDuplicateModal, setShowDuplicateModal] = useState(false);
  const [duplicateSource, setDuplicateSource] = useState(null);
  const [duplicateName, setDuplicateName] = useState('');
  const [duplicateArticleId, setDuplicateArticleId] = useState('');
  const [duplicating, setDuplicating] = useState(false);
  const [calcMappingOptions, setCalcMappingOptions] = useState({});

  const selected = useMemo(
    () => templates.find((t) => t.id === selectedId) || null,
    [templates, selectedId]
  );

  useEffect(() => {
    loadAll();
  }, [includeInactive]);

  useEffect(() => {
    // Einmalig die Kalk-Mapping-Gruppen laden (für das Option-Dropdown).
    apiClient.get('/price-calc/mapping-options')
      .then((res) => setCalcMappingOptions(res.data?.groups || {}))
      .catch(() => setCalcMappingOptions({}));
  }, []);

  const loadAll = async () => {
    try {
      setLoading(true);
      const [tplRes, libRes, artRes] = await Promise.all([
        apiClient.get('/product-templates', { params: { include_inactive: includeInactive } }),
        apiClient.get('/field-library'),
        // Schlanke Produktauswahl (§5.10): `id` und `name` genügen, inaktive bleiben drin.
        apiClient.get('/articles/lookup').catch(() => ({ data: [] })),
      ]);
      setTemplates(tplRes.data);
      setLibraryItems(libRes.data);
      setArticles(artRes.data || []);
      if (!selectedId && tplRes.data.length > 0) {
        setSelectedId(tplRes.data[0].id);
      }
    } catch (e) {
      console.error(e);
      toast({ title: 'Fehler', description: 'Daten konnten nicht geladen werden', variant: 'destructive' });
    } finally {
      setLoading(false);
    }
  };

  const articleById = useMemo(() => {
    const map = {};
    articles.forEach((a) => { map[a.id] = a; });
    return map;
  }, [articles]);

  const articlesWithoutActiveTemplate = useMemo(() => {
    const taken = new Set(
      templates.filter((t) => t.is_active && t.article_id).map((t) => t.article_id)
    );
    return articles.filter((a) => !taken.has(a.id));
  }, [articles, templates]);

  // --------------------------------------------------------------
  // Template CRUD
  // --------------------------------------------------------------
  const createTemplate = async () => {
    if (!newTemplateName.trim()) {
      toast({ title: 'Name erforderlich', variant: 'destructive' });
      return;
    }
    try {
      const res = await apiClient.post('/product-templates', {
        name: newTemplateName.trim(),
        description: newTemplateDesc.trim() || null,
        article_id: newTemplateArticleId || null,
        fields: [],
      });
      setTemplates((prev) => [...prev, res.data]);
      setSelectedId(res.data.id);
      setNewTemplateName('');
      setNewTemplateDesc('');
      setNewTemplateArticleId('');
      toast({ title: 'Template erstellt' });
    } catch (e) {
      toast({
        title: 'Fehler',
        description: e.response?.data?.detail || 'Template konnte nicht erstellt werden',
        variant: 'destructive',
      });
    }
  };

  const updateTemplateMeta = async (id, patch) => {
    try {
      const res = await apiClient.put(`/product-templates/${id}`, patch);
      setTemplates((prev) => prev.map((t) => (t.id === id ? res.data : t)));
    } catch (e) {
      toast({
        title: 'Fehler',
        description: e.response?.data?.detail || 'Update fehlgeschlagen',
        variant: 'destructive',
      });
    }
  };

  const hardDeleteTemplate = async (id) => {
    const ok = await confirm({
      title: 'Template ENDGÜLTIG löschen?',
      description: 'Diese Aktion kann nicht rückgängig gemacht werden. Alle Versionen und Felder dieses Templates werden dauerhaft entfernt.',
      confirmText: 'Endgültig löschen',
      destructive: true,
    });
    if (!ok) return;
    try {
      await apiClient.delete(`/product-templates/${id}?hard=true`);
      toast({ title: 'Template gelöscht' });
      setSelectedId(null);
      loadAll();
    } catch (e) {
      toast({ title: 'Fehler', description: e.response?.data?.detail || '-', variant: 'destructive' });
    }
  };

  const openDuplicateModal = (template) => {
    setDuplicateSource(template);
    setDuplicateName(`${template.name} (Kopie)`);
    setDuplicateArticleId('');
    setShowDuplicateModal(true);
  };

  const performDuplicate = async () => {
    if (!duplicateSource) return;
    if (!duplicateName.trim()) {
      toast({ title: 'Name erforderlich', variant: 'destructive' });
      return;
    }
    try {
      setDuplicating(true);
      // Clone fields without ids (backend generates new uuids + order via idx)
      const fieldsPayload = (duplicateSource.fields || []).map((f) => ({
        key: f.key,
        label: f.label,
        type: f.type,
        required: !!f.required,
        allow_alternatives: !!f.allow_alternatives,
        allow_multiple: !!f.allow_multiple,
        options: (f.options || []).map(serializeOption),
        default_value: f.default_value ?? null,
        library_field_id: f.library_field_id || null,
        condition: f.condition
          ? { field_key: f.condition.field_key, values: [...(f.condition.values || [])] }
          : null,
        ...feldTextePayload(f),
      }));
      const res = await apiClient.post('/product-templates', {
        name: duplicateName.trim(),
        description: duplicateSource.description || null,
        article_id: duplicateArticleId || null,
        is_active: true,
        fields: fieldsPayload,
      });
      toast({
        title: 'Template dupliziert',
        description: `${fieldsPayload.length} Felder übernommen`,
      });
      setShowDuplicateModal(false);
      setDuplicateSource(null);
      await loadAll();
      setSelectedId(res.data.id);
    } catch (e) {
      toast({
        title: 'Fehler',
        description: e.response?.data?.detail || 'Duplizieren fehlgeschlagen',
        variant: 'destructive',
      });
    } finally {
      setDuplicating(false);
    }
  };

  // --------------------------------------------------------------
  // Field CRUD
  // --------------------------------------------------------------
  const addField = async () => {
    if (!selected) return;
    if (!fieldDraft.label.trim()) {
      toast({ title: 'Bezeichnung erforderlich', variant: 'destructive' });
      return;
    }
    try {
      const payload = {
        ...fieldDraft,
        key: fieldDraft.key || undefined,
        options: (fieldDraft.options || []).map(serializeOption),
        condition: serializeCondition(fieldDraft.condition),
        ...feldTextePayload(fieldDraft),
      };
      const res = await apiClient.post(`/product-templates/${selected.id}/fields`, payload);
      setTemplates((prev) => prev.map((t) => (t.id === selected.id ? res.data : t)));
      setFieldDraft(emptyField());
      toast({ title: 'Feld hinzugefügt' });
    } catch (e) {
      toast({
        title: 'Fehler',
        description: e.response?.data?.detail || 'Feld konnte nicht hinzugefügt werden',
        variant: 'destructive',
      });
    }
  };

  const saveEditedField = async () => {
    if (!selected || !editingFieldId) return;
    try {
      const payload = {
        label: fieldDraft.label,
        key: fieldDraft.key || undefined,
        type: fieldDraft.type,
        required: fieldDraft.required,
        allow_alternatives: !!fieldDraft.allow_alternatives,
        allow_multiple: !!fieldDraft.allow_multiple,
        options: (fieldDraft.options || []).map(serializeOption),
        default_value: fieldDraft.default_value,
        condition: serializeCondition(fieldDraft.condition),
        ...feldTextePayload(fieldDraft),
      };
      const res = await apiClient.put(
        `/product-templates/${selected.id}/fields/${editingFieldId}`,
        payload
      );
      setTemplates((prev) => prev.map((t) => (t.id === selected.id ? res.data : t)));
      setEditingFieldId(null);
      setFieldDraft(emptyField());
      toast({ title: 'Feld aktualisiert' });
    } catch (e) {
      toast({
        title: 'Fehler',
        description: e.response?.data?.detail || '-',
        variant: 'destructive',
      });
    }
  };

  const COLLECTION_LABELS = {
    sales_inquiries: 'Verkaufsanfragen',
    sales_quotes: 'Angebote',
    purchase_inquiries: 'Einkaufsanfragen',
    purchase_orders: 'Bestellungen',
    order_confirmations: 'Auftragsbestätigungen',
    invoices: 'Rechnungen',
    credit_notes: 'Gutschriften',
    article_variants: 'Artikel',
  };

  const deleteField = async (fieldId) => {
    if (!selected) return;

    // Verwendung des Feldes ermitteln
    let usage = { total: 0, by_collection: {}, dependent_fields: [], field_label: '' };
    try {
      const r = await apiClient.get(`/product-templates/${selected.id}/fields/${fieldId}/usage`);
      usage = r.data || usage;
    } catch {
      // Fallback: Endpoint nicht verfügbar → einfache Warnung
    }

    let description = 'Dieses Feld und alle zugehörigen Optionen werden aus dem Template entfernt.';
    if (usage.total > 0) {
      const lines = Object.entries(usage.by_collection || {})
        .map(([coll, c]) => `• ${COLLECTION_LABELS[coll] || coll}: ${c}`)
        .join('\n');
      description = `Achtung – das Feld "${usage.field_label || ''}" hat in ${usage.total} bestehenden Datensätzen einen Wert:\n\n${lines}\n\nNach dem Löschen werden diese Werte in den betroffenen Belegen NICHT mehr angezeigt (bleiben aber in der DB erhalten). Neue Positionen können dieses Feld nicht mehr ausfüllen.`;
    } else {
      description += '\n\nDas Feld wird derzeit in keinem Datensatz verwendet – Löschen ist unkritisch.';
    }
    if ((usage.dependent_fields || []).length > 0) {
      const depLabels = usage.dependent_fields.map((d) => `"${d.label}"`).join(', ');
      description += `\n\nFolgende Felder hängen per Bedingung von diesem Feld ab und verlieren ihre Bedingung: ${depLabels}`;
    }

    const ok = await confirm({
      title: usage.total > 0 ? `Feld wirklich löschen? (${usage.total} Verwendungen)` : 'Feld löschen?',
      description,
      confirmText: 'Trotzdem löschen',
      destructive: true,
    });
    if (!ok) return;
    try {
      const res = await apiClient.delete(`/product-templates/${selected.id}/fields/${fieldId}`);
      setTemplates((prev) => prev.map((t) => (t.id === selected.id ? res.data : t)));
      if (editingFieldId === fieldId) {
        setEditingFieldId(null);
        setFieldDraft(emptyField());
      }
      toast({ title: 'Feld gelöscht' });
    } catch (e) {
      toast({ title: 'Fehler', description: e.response?.data?.detail || '-', variant: 'destructive' });
    }
  };

  const moveField = async (fieldId, direction) => {
    if (!selected) return;
    const ids = selected.fields.map((f) => f.id);
    const idx = ids.indexOf(fieldId);
    const targetIdx = idx + direction;
    if (targetIdx < 0 || targetIdx >= ids.length) return;
    [ids[idx], ids[targetIdx]] = [ids[targetIdx], ids[idx]];
    await reorderFields(ids);
  };

  const reorderFields = async (ids) => {
    if (!selected) return;
    try {
      const res = await apiClient.put(`/product-templates/${selected.id}/reorder`, { field_ids: ids });
      setTemplates((prev) => prev.map((t) => (t.id === selected.id ? res.data : t)));
    } catch (e) {
      toast({ title: 'Fehler', description: e.response?.data?.detail || '-', variant: 'destructive' });
    }
  };

  const onDrop = (targetId) => {
    if (!dragId || dragId === targetId || !selected) return;
    const ids = selected.fields.map((f) => f.id);
    const srcIdx = ids.indexOf(dragId);
    const tgtIdx = ids.indexOf(targetId);
    if (srcIdx < 0 || tgtIdx < 0) return;
    ids.splice(srcIdx, 1);
    ids.splice(tgtIdx, 0, dragId);
    setDragId(null);
    reorderFields(ids);
  };

  // --------------------------------------------------------------
  // Options editor (for select / multiselect)
  // --------------------------------------------------------------
  // Serialisiert eine Option für den API-Payload — erhält translations
  // sowie das neu hinzugekommene `calc_mapping`.
  const serializeOption = (o) => ({
    value: o.value,
    label: o.label,
    translations: o.translations || {},
    calc_mapping: o.calc_mapping || null,
  });

  // Bedingungs-Payload aufbereiten: nur senden, wenn beide Pflichtteile gesetzt sind.
  const serializeCondition = (c) => {
    if (!c || !c.field_key || !Array.isArray(c.values) || c.values.length === 0) {
      return null;
    }
    return { field_key: c.field_key, values: c.values.map((v) => String(v)) };
  };

  const addOption = () => {
    setFieldDraft((d) => ({
      ...d,
      options: [...(d.options || []), { value: '', label: '', translations: {}, calc_mapping: null }],
    }));
  };
  const updateOption = (i, patch) => {
    setFieldDraft((d) => ({
      ...d,
      options: d.options.map((o, idx) => (idx === i ? { ...o, ...patch } : o)),
    }));
  };
  const updateOptionTranslation = (i, lang, val) => {
    setFieldDraft((d) => ({
      ...d,
      options: d.options.map((o, idx) =>
        idx === i ? { ...o, translations: { ...(o.translations || {}), [lang]: val } } : o
      ),
    }));
  };
  const removeOption = (i) => {
    setFieldDraft((d) => ({ ...d, options: d.options.filter((_, idx) => idx !== i) }));
  };

  const startEditField = (f) => {
    setEditingFieldId(f.id);
    setFieldDraft({
      label: f.label,
      key: f.key,
      type: f.type,
      required: f.required,
      allow_alternatives: !!f.allow_alternatives,
      allow_multiple: !!f.allow_multiple,
      options: (f.options || []).map((o) => ({
        value: o.value,
        label: o.label,
        translations: o.translations || {},
        calc_mapping: o.calc_mapping || null,
      })),
      default_value: f.default_value,
      condition: f.condition
        ? { field_key: f.condition.field_key, values: [...(f.condition.values || [])] }
        : null,
      ...feldTexte(f),
    });
  };

  // --------------------------------------------------------------
  // Field Library
  // --------------------------------------------------------------
  const saveLibraryItem = async () => {
    if (!libraryDraft.label.trim()) {
      toast({ title: 'Bezeichnung erforderlich', variant: 'destructive' });
      return;
    }
    try {
      const payload = {
        label: libraryDraft.label,
        key: libraryDraft.key || undefined,
        type: libraryDraft.type,
        options: (libraryDraft.options || []).map(serializeOption),
        ...feldTextePayload(libraryDraft),
      };
      if (editingLibraryId) {
        await apiClient.put(`/field-library/${editingLibraryId}`, payload);
      } else {
        await apiClient.post('/field-library', payload);
      }
      setShowLibraryModal(false);
      setEditingLibraryId(null);
      setLibraryDraft(emptyField());
      const libRes = await apiClient.get('/field-library');
      setLibraryItems(libRes.data);
      toast({ title: editingLibraryId ? 'Feld aktualisiert' : 'Feld zur Bibliothek hinzugefügt' });
    } catch (e) {
      toast({ title: 'Fehler', description: e.response?.data?.detail || '-', variant: 'destructive' });
    }
  };

  const deleteLibraryItem = async (id) => {
    const ok = await confirm({
      title: 'Bibliotheks-Feld löschen?',
      description: 'Das Feld wird aus der Bibliothek entfernt. Bereits einem Template hinzugefügte Kopien bleiben bestehen.',
      confirmText: 'Löschen',
      destructive: true,
    });
    if (!ok) return;
    try {
      await apiClient.delete(`/field-library/${id}`);
      setLibraryItems((prev) => prev.filter((i) => i.id !== id));
      toast({ title: 'Gelöscht' });
    } catch (e) {
      toast({ title: 'Fehler', description: e.response?.data?.detail || '-', variant: 'destructive' });
    }
  };

  const useLibraryField = async (item) => {
    if (!selected) {
      toast({ title: 'Kein Template gewählt', variant: 'destructive' });
      return;
    }
    try {
      const payload = {
        label: item.label,
        key: item.key,
        type: item.type,
        required: false,
        options: (item.options || []).map(serializeOption),
        library_field_id: item.id,
        ...feldTextePayload(item),
      };
      const res = await apiClient.post(`/product-templates/${selected.id}/fields`, payload);
      setTemplates((prev) => prev.map((t) => (t.id === selected.id ? res.data : t)));
      toast({ title: `"${item.label}" hinzugefügt` });
    } catch (e) {
      toast({ title: 'Fehler', description: e.response?.data?.detail || '-', variant: 'destructive' });
    }
  };

  const needsOptions = fieldDraft.type === 'select' || fieldDraft.type === 'multiselect';
  const libraryNeedsOptions = libraryDraft.type === 'select' || libraryDraft.type === 'multiselect';

  if (loading) {
    return <div className="p-6">Lade Templates...</div>;
  }

  return (
    <div className="space-y-6" data-testid="product-templates-page">
      <div className="seitenkopf items-start">
        {!embedded ? (
          <div>
            <h1 className="text-2xl font-semibold text-gray-900">Produkt-Templates</h1>
            <p className="text-sm text-gray-500 mt-1">
              Erstelle dynamische Formular-Vorlagen für Verkaufs- und Einkaufsanfragen.
            </p>
          </div>
        ) : <div />}
        <div className="knopfleiste gap-3 items-center">
          <label className="flex items-center gap-2 text-sm text-gray-600">
            <Switch
              checked={includeInactive}
              onCheckedChange={setIncludeInactive}
              className="data-[state=checked]:bg-[#86154B]"
              data-testid="toggle-include-inactive"
            />
            Inaktive anzeigen
          </label>
          <Button
            variant="outline"
            onClick={() => {
              setEditingLibraryId(null);
              setLibraryDraft(emptyField());
              setShowLibraryModal(true);
            }}
            data-testid="open-library-btn"
          >
            <Library className="h-4 w-4 mr-2" />
            Feld-Bibliothek
          </Button>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* LIST */}
        <div className="lg:col-span-4 bg-white rounded-lg border border-gray-200 p-4">
          <h2 className="text-sm font-semibold text-gray-900 mb-3">Templates</h2>

          <div className="space-y-2 mb-4">
            {templates.length === 0 && (
              <p className="text-sm text-gray-500">Noch keine Templates angelegt.</p>
            )}
            {templates.map((t) => (
              <button
                key={t.id}
                onClick={() => setSelectedId(t.id)}
                data-testid={`template-list-item-${t.id}`}
                className={`w-full text-left px-3 py-2 rounded-md border transition-colors ${
                  selectedId === t.id
                    ? 'bg-[#86154B]/10 border-[#86154B] text-[#86154B]'
                    : 'border-gray-200 hover:bg-gray-50'
                }`}
              >
                <div className="flex items-center justify-between">
                  <div className="min-w-0">
                    <div className="font-medium truncate">{t.name}</div>
                    <div className="text-xs text-gray-500">
                      {articleById[t.article_id]?.name || (t.article_id ? '⚠ Unbekannter Artikel' : '⚠ Kein Artikel')}
                      {' · '}
                      {t.fields.length} Felder · v{t.version}
                    </div>
                  </div>
                  {!t.is_active && <Badge variant="secondary">Inaktiv</Badge>}
                </div>
              </button>
            ))}
          </div>

          <div className="border-t border-gray-100 pt-4 space-y-2">
            <Label className="text-xs text-gray-600">Neues Template</Label>
            <select
              className="form-input w-full text-sm"
              value={newTemplateArticleId}
              onChange={(e) => setNewTemplateArticleId(e.target.value)}
              data-testid="new-template-article"
            >
              <option value="">— Artikel wählen (erforderlich für Auto-Anwendung) —</option>
              {articlesWithoutActiveTemplate.map((a) => (
                <option key={a.id} value={a.id}>{a.name}</option>
              ))}
            </select>
            <Input
              placeholder="Name (z.B. Headerformular)"
              value={newTemplateName}
              onChange={(e) => setNewTemplateName(e.target.value)}
              data-testid="new-template-name"
            />
            <Input
              placeholder="Beschreibung (optional)"
              value={newTemplateDesc}
              onChange={(e) => setNewTemplateDesc(e.target.value)}
              data-testid="new-template-desc"
            />
            <Button onClick={createTemplate} className="w-full" data-testid="create-template-btn">
              <Plus className="h-4 w-4 mr-2" />
              Anlegen
            </Button>
          </div>
        </div>

        {/* EDITOR */}
        <div className="lg:col-span-8 space-y-4">
          {!selected ? (
            <div className="bg-white rounded-lg border border-gray-200 p-8 text-center text-gray-500">
              <FileText className="h-10 w-10 mx-auto text-gray-300 mb-2" />
              Wähle links ein Template oder lege ein neues an.
            </div>
          ) : (
            <>
              {/* Meta */}
              <div className="bg-white rounded-lg border border-gray-200 p-4">
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  <div>
                    <Label>Name</Label>
                    <Input
                      value={selected.name}
                      onChange={(e) =>
                        setTemplates((prev) =>
                          prev.map((t) => (t.id === selected.id ? { ...t, name: e.target.value } : t))
                        )
                      }
                      onBlur={(e) => updateTemplateMeta(selected.id, { name: e.target.value })}
                      data-testid="template-name-input"
                    />
                  </div>
                  <div>
                    <Label>Aktiv</Label>
                    <div className="pt-2">
                      <Switch
                        checked={selected.is_active}
                        onCheckedChange={(v) => updateTemplateMeta(selected.id, { is_active: v })}
                        className="data-[state=checked]:bg-[#86154B]"
                        data-testid="template-active-toggle"
                      />
                    </div>
                  </div>
                  <div className="md:col-span-2">
                    <Label>Artikel</Label>
                    <select
                      className="form-input w-full"
                      value={selected.article_id || ''}
                      onChange={(e) => updateTemplateMeta(selected.id, { article_id: e.target.value || null })}
                      data-testid="template-article-select"
                    >
                      <option value="">— Kein Artikel —</option>
                      {articles
                        .filter((a) => !templates.some(
                          (t) => t.is_active && t.article_id === a.id && t.id !== selected.id
                        ))
                        .map((a) => (
                          <option key={a.id} value={a.id}>{a.name}</option>
                        ))}
                    </select>
                  </div>
                  <div className="md:col-span-2">
                    <Label>Beschreibung</Label>
                    <Textarea
                      rows={2}
                      value={selected.description || ''}
                      onChange={(e) =>
                        setTemplates((prev) =>
                          prev.map((t) =>
                            t.id === selected.id ? { ...t, description: e.target.value } : t
                          )
                        )
                      }
                      onBlur={(e) =>
                        updateTemplateMeta(selected.id, { description: e.target.value })
                      }
                      data-testid="template-desc-input"
                    />
                  </div>
                </div>
                <div className="flex justify-between mt-3">
                  <div className="text-xs text-gray-500">
                    Version {selected.version} · {selected.fields.length} Felder
                  </div>
                  <div className="flex gap-2">
                    <Button
                      variant="outline"
                      onClick={() => openDuplicateModal(selected)}
                      data-testid="duplicate-template-btn"
                    >
                      <Copy className="h-4 w-4 mr-2" />
                      Duplizieren
                    </Button>
                    {!selected.is_active && (
                      <Button
                        variant="outline"
                        className="text-red-700 bg-red-50 hover:bg-red-100 border-red-200"
                        onClick={() => hardDeleteTemplate(selected.id)}
                        data-testid="hard-delete-template-btn"
                      >
                        <Trash2 className="h-4 w-4 mr-2" />
                        Endgültig löschen
                      </Button>
                    )}
                  </div>
                </div>
              </div>

              {/* Fields list */}
              <div className="bg-white rounded-lg border border-gray-200 p-4">
                <h3 className="text-sm font-semibold text-gray-900 mb-3">Felder</h3>
                {selected.fields.length === 0 && (
                  <p className="text-sm text-gray-500">
                    Noch keine Felder. Füge unten ein Feld hinzu oder nutze die Feld-Bibliothek.
                  </p>
                )}
                <div className="space-y-2">
                  {selected.fields.map((f, idx) => (
                    <div
                      key={f.id}
                      onDragOver={(e) => e.preventDefault()}
                      onDrop={() => onDrop(f.id)}
                      data-testid={`field-row-${f.id}`}
                      className={`flex items-start gap-2 p-2 rounded-md border ${
                        dragId === f.id ? 'bg-blue-50 border-blue-300' : 'border-gray-200'
                      }`}
                    >
                      <span
                        draggable
                        onDragStart={() => setDragId(f.id)}
                        onDragEnd={() => setDragId(null)}
                        className="cursor-grab active:cursor-grabbing"
                        data-testid={`field-drag-handle-${f.id}`}
                      >
                        <GripVertical className="h-4 w-4 text-gray-400 mt-2" />
                      </span>
                      <div className="flex flex-col">
                        <button
                          onClick={() => moveField(f.id, -1)}
                          disabled={idx === 0}
                          className="p-0.5 text-gray-500 hover:text-[#86154B] disabled:opacity-30"
                          data-testid={`field-up-${f.id}`}
                        >
                          <ArrowUp className="h-4 w-4" />
                        </button>
                        <button
                          onClick={() => moveField(f.id, 1)}
                          disabled={idx === selected.fields.length - 1}
                          className="p-0.5 text-gray-500 hover:text-[#86154B] disabled:opacity-30"
                          data-testid={`field-down-${f.id}`}
                        >
                          <ArrowDown className="h-4 w-4" />
                        </button>
                      </div>
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="font-medium">{f.label}</span>
                          <Badge variant="outline" className="text-xs">
                            {FIELD_TYPES.find((t) => t.value === f.type)?.label || f.type}
                          </Badge>
                          {f.required && (
                            <Badge className="text-xs bg-red-100 text-red-700">Pflicht</Badge>
                          )}
                          {!nameInDerMail(f) && (
                            <Badge
                              variant="outline"
                              className="text-xs text-gray-500"
                              title="In der Mail der Einkaufsanfrage steht nur der Wert, ohne die Bezeichnung davor."
                              data-testid={`field-mail-label-badge-${f.id}`}
                            >
                              Mail ohne Bezeichnung
                            </Badge>
                          )}
                          {f.condition && f.condition.field_key && (() => {
                            const parent = selected.fields.find((p) => p.key === f.condition.field_key);
                            const labelFor = (val) => {
                              if (!parent) return val;
                              if (parent.type === 'toggle') {
                                return String(val) === 'true' ? 'Ja' : 'Nein';
                              }
                              const opt = (parent.options || []).find((o) => String(o.value) === String(val));
                              return opt?.label || val;
                            };
                            const valueLabels = (f.condition.values || []).map(labelFor).join(' / ');
                            return (
                              <Badge
                                variant="outline"
                                className="text-xs border-amber-300 text-amber-700 bg-amber-50"
                                data-testid={`field-condition-badge-${f.id}`}
                              >
                                Bedingt: {parent?.label || f.condition.field_key}
                                {valueLabels && ` = ${valueLabels}`}
                              </Badge>
                            );
                          })()}
                        </div>
                        {(f.type === 'select' || f.type === 'multiselect') && f.options?.length > 0 && (
                          <div className="text-xs text-gray-500 mt-0.5">
                            Optionen: {f.options.map((o) => o.label).join(', ')}
                          </div>
                        )}
                      </div>
                      <div className="flex gap-1">
                        <Button
                          size="sm"
                          variant="outline"
                          type="button"
                          onClick={(e) => { e.stopPropagation(); e.preventDefault(); startEditField(f); }}
                          data-testid={`field-edit-${f.id}`}
                        >
                          <Edit className="h-3 w-3" />
                        </Button>
                        <Button
                          size="sm"
                          variant="outline"
                          type="button"
                          className="text-red-600 hover:bg-red-50"
                          onClick={(e) => { e.stopPropagation(); e.preventDefault(); deleteField(f.id); }}
                          data-testid={`field-delete-${f.id}`}
                        >
                          <Trash2 className="h-3 w-3" />
                        </Button>
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              {/* Field Editor */}
              <div className="bg-white rounded-lg border border-gray-200 p-4">
                <h3 className="text-sm font-semibold text-gray-900 mb-3">
                  {editingFieldId ? 'Feld bearbeiten' : 'Neues Feld'}
                </h3>
                <FieldEditor
                  draft={fieldDraft}
                  setDraft={setFieldDraft}
                  needsOptions={needsOptions}
                  addOption={addOption}
                  updateOption={updateOption}
                  updateOptionTranslation={updateOptionTranslation}
                  removeOption={removeOption}
                  calcMappingOptions={calcMappingOptions}
                  conditionParents={(selected?.fields || []).filter(
                    (f) =>
                      ['select', 'multiselect', 'toggle'].includes(f.type) &&
                      f.id !== editingFieldId,
                  )}
                />
                <div className="flex justify-end gap-2 mt-3">
                  {editingFieldId && (
                    <Button
                      variant="outline"
                      onClick={() => {
                        setEditingFieldId(null);
                        setFieldDraft(emptyField());
                      }}
                      data-testid="cancel-field-edit-btn"
                    >
                      <X className="h-4 w-4 mr-2" />
                      Abbrechen
                    </Button>
                  )}
                  <Button
                    onClick={editingFieldId ? saveEditedField : addField}
                    data-testid="save-field-btn"
                  >
                    <Save className="h-4 w-4 mr-2" />
                    {editingFieldId ? 'Speichern' : 'Feld hinzufügen'}
                  </Button>
                </div>
              </div>

              {/* Library shortcuts */}
              {libraryItems.length > 0 && (
                <div className="bg-white rounded-lg border border-gray-200 p-4">
                  <div className="flex items-center justify-between mb-2">
                    <h3 className="text-sm font-semibold text-gray-900">
                      Aus Feld-Bibliothek übernehmen
                    </h3>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {libraryItems.map((item) => (
                      <Button
                        key={item.id}
                        size="sm"
                        variant="outline"
                        onClick={() => useLibraryField(item)}
                        data-testid={`use-library-${item.id}`}
                      >
                        <Plus className="h-3 w-3 mr-1" />
                        {item.label}
                      </Button>
                    ))}
                  </div>
                </div>
              )}

              {/* Preview */}
              <div className="bg-white rounded-lg border border-gray-200 p-4">
                <h3 className="text-sm font-semibold text-gray-900 mb-3">Live-Vorschau</h3>
                <DynamicFormRenderer
                  template={selected}
                  values={{}}
                  onChange={() => {}}
                  readOnly
                />
              </div>
            </>
          )}
        </div>
      </div>

      {/* LIBRARY MODAL */}
      {showLibraryModal && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
          {/* relative: die Radix-Hilfsfelder des FieldEditor haengen sonst am Overlay */}
          <div className="relative bg-white rounded-lg max-w-3xl w-full max-h-[90vh] overflow-y-auto p-6">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-lg font-semibold">Feld-Bibliothek</h2>
              <button
                onClick={() => setShowLibraryModal(false)}
                className="text-gray-500 hover:text-gray-900"
                data-testid="close-library-modal"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="space-y-2 mb-6">
              {libraryItems.length === 0 && (
                <p className="text-sm text-gray-500">Noch keine Bibliotheks-Felder.</p>
              )}
              {libraryItems.map((item) => (
                <div
                  key={item.id}
                  className="flex items-center justify-between p-2 border border-gray-200 rounded-md"
                >
                  <div className="min-w-0">
                    <div className="font-medium text-sm">{item.label}</div>
                    <div className="text-xs text-gray-500">
                      {FIELD_TYPES.find((t) => t.value === item.type)?.label || item.type}
                    </div>
                  </div>
                  <div className="flex gap-1">
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => {
                        setEditingLibraryId(item.id);
                        setLibraryDraft({
                          label: item.label,
                          key: item.key,
                          type: item.type,
                          required: false,
                          options: (item.options || []).map((o) => ({
                            value: o.value,
                            label: o.label,
                            translations: o.translations || {},
                            calc_mapping: o.calc_mapping || null,
                          })),
                          default_value: item.default_value,
                          ...feldTexte(item),
                        });
                      }}
                      data-testid={`library-edit-${item.id}`}
                    >
                      <Edit className="h-3 w-3" />
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      className="text-red-600"
                      onClick={() => deleteLibraryItem(item.id)}
                      data-testid={`library-delete-${item.id}`}
                    >
                      <Trash2 className="h-3 w-3" />
                    </Button>
                  </div>
                </div>
              ))}
            </div>

            <div className="border-t border-gray-200 pt-4">
              <h3 className="text-sm font-semibold mb-3">
                {editingLibraryId ? 'Bibliotheks-Feld bearbeiten' : 'Neues Bibliotheks-Feld'}
              </h3>
              <FieldEditor
                draft={libraryDraft}
                setDraft={setLibraryDraft}
                needsOptions={libraryNeedsOptions}
                addOption={() =>
                  setLibraryDraft((d) => ({
                    ...d,
                    options: [...(d.options || []), { value: '', label: '', translations: {}, calc_mapping: null }],
                  }))
                }
                updateOption={(i, patch) =>
                  setLibraryDraft((d) => ({
                    ...d,
                    options: d.options.map((o, idx) => (idx === i ? { ...o, ...patch } : o)),
                  }))
                }
                updateOptionTranslation={(i, lang, val) =>
                  setLibraryDraft((d) => ({
                    ...d,
                    options: d.options.map((o, idx) =>
                      idx === i
                        ? { ...o, translations: { ...(o.translations || {}), [lang]: val } }
                        : o
                    ),
                  }))
                }
                removeOption={(i) =>
                  setLibraryDraft((d) => ({
                    ...d,
                    options: d.options.filter((_, idx) => idx !== i),
                  }))
                }
                calcMappingOptions={calcMappingOptions}
                hideRequired
              />
              <div className="flex justify-end gap-2 mt-3">
                {editingLibraryId && (
                  <Button
                    variant="outline"
                    onClick={() => {
                      setEditingLibraryId(null);
                      setLibraryDraft(emptyField());
                    }}
                  >
                    Abbrechen
                  </Button>
                )}
                <Button onClick={saveLibraryItem} data-testid="save-library-btn">
                  <Check className="h-4 w-4 mr-2" />
                  {editingLibraryId ? 'Speichern' : 'Anlegen'}
                </Button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Duplicate Template Modal */}
      {showDuplicateModal && duplicateSource && (
        <div
          className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4"
          data-testid="duplicate-template-modal"
        >
          <div className="bg-white rounded-lg shadow-xl max-w-lg w-full">
            <div className="flex items-center justify-between px-5 py-3 border-b border-gray-200">
              <h3 className="text-sm font-semibold text-gray-900">
                Template duplizieren
              </h3>
              <button
                onClick={() => setShowDuplicateModal(false)}
                className="text-gray-400 hover:text-gray-600"
                data-testid="duplicate-close-btn"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="p-5 space-y-4">
              <div className="bg-gray-50 border border-gray-200 rounded p-3 text-xs text-gray-600">
                Quelle: <span className="font-medium text-gray-900">{duplicateSource.name}</span>
                {' · '}
                {duplicateSource.fields?.length || 0} Felder
              </div>

              <div>
                <Label htmlFor="dup-name">Name des neuen Templates *</Label>
                <Input
                  id="dup-name"
                  value={duplicateName}
                  onChange={(e) => setDuplicateName(e.target.value)}
                  placeholder="Template-Name"
                  data-testid="duplicate-name-input"
                  className="mt-1"
                />
              </div>

              <div>
                <Label htmlFor="dup-article">Artikel zuweisen (optional)</Label>
                <select
                  id="dup-article"
                  value={duplicateArticleId}
                  onChange={(e) => setDuplicateArticleId(e.target.value)}
                  data-testid="duplicate-article-select"
                  className="form-input w-full text-sm mt-1"
                >
                  <option value="">— Kein Artikel (später zuweisen) —</option>
                  {articlesWithoutActiveTemplate.map((a) => (
                    <option key={a.id} value={a.id}>{a.name}</option>
                  ))}
                </select>
                <p className="text-xs text-gray-500 mt-1">
                  Nur Artikel ohne aktives Template werden angezeigt. Das Original bleibt unverändert.
                </p>
              </div>
            </div>
            <div className="flex justify-end gap-2 px-5 py-3 border-t border-gray-200">
              <Button
                variant="outline"
                onClick={() => setShowDuplicateModal(false)}
                disabled={duplicating}
                data-testid="duplicate-cancel-btn"
              >
                Abbrechen
              </Button>
              <Button
                onClick={performDuplicate}
                disabled={duplicating || !duplicateName.trim()}
                data-testid="duplicate-confirm-btn"
              >
                <Copy className="h-4 w-4 mr-2" />
                {duplicating ? 'Dupliziere…' : 'Duplizieren'}
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

// --------------------------------------------------------------
// Shared Field Editor
// --------------------------------------------------------------
export const FieldEditor = ({ draft, setDraft, needsOptions, addOption, updateOption, updateOptionTranslation, removeOption, hideRequired, calcMappingOptions = {}, conditionParents = null }) => {
  const supportsAlt = draft.type === 'text' || draft.type === 'number' || draft.type === 'select';
  const supportsCondition = Array.isArray(conditionParents) && conditionParents.length > 0;
  const conditionEnabled = !!draft.condition;
  const selectedParent = conditionEnabled
    ? (conditionParents || []).find((p) => p.key === draft.condition.field_key)
    : null;

  const setCondition = (next) => setDraft((d) => ({ ...d, condition: next }));

  const toggleCondition = (on) => {
    if (!on) {
      setCondition(null);
      return;
    }
    // Default: erstes mögliches Eltern-Feld vorbelegen, ohne Werte
    const first = (conditionParents || [])[0];
    setCondition({ field_key: first ? first.key : '', values: [] });
  };

  const setParent = (key) => {
    setCondition({ field_key: key, values: [] });
  };

  const toggleTriggerValue = (val) => {
    const current = draft.condition?.values || [];
    const next = current.includes(val)
      ? current.filter((v) => v !== val)
      : [...current, val];
    setCondition({ ...draft.condition, values: next });
  };

  // Trigger-Optionen je Eltern-Typ:
  // - select / multiselect: pro definierter Option ein Toggle
  // - toggle: zwei feste Optionen (true / false)
  const triggerOptions = (() => {
    if (!selectedParent) return [];
    if (selectedParent.type === 'toggle') {
      return [
        { value: 'true', label: 'Ja (aktiv)' },
        { value: 'false', label: 'Nein (inaktiv)' },
      ];
    }
    return (selectedParent.options || []).map((o) => ({
      value: String(o.value),
      label: o.label || o.value,
    }));
  })();

  return (
  <div className="space-y-3">
    <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
      <div>
        <Label>Bezeichnung *</Label>
        <Input
          value={draft.label}
          onChange={(e) => setDraft((d) => ({ ...d, label: e.target.value }))}
          placeholder="z.B. Gewicht (kg)"
          data-testid="field-label-input"
        />
      </div>
      <div>
        <Label>Typ</Label>
        <Select value={draft.type} onValueChange={(v) => setDraft((d) => ({ ...d, type: v }))}>
          <SelectTrigger data-testid="field-type-select">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {FIELD_TYPES.map((t) => (
              <SelectItem key={t.value} value={t.value}>
                {t.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>
      {!hideRequired && (
        <div>
          <Label>Pflichtfeld</Label>
          <div className="pt-2">
            <Switch
              checked={!!draft.required}
              onCheckedChange={(v) => setDraft((d) => ({ ...d, required: v }))}
              className="data-[state=checked]:bg-[#86154B]"
              data-testid="field-required-toggle"
            />
          </div>
        </div>
      )}
      {supportsAlt && !hideRequired && (
        <div>
          <Label>Alternativen erlauben</Label>
          <div className="pt-2">
            <Switch
              checked={!!draft.allow_alternatives}
              onCheckedChange={(v) => setDraft((d) => ({
                ...d,
                allow_alternatives: v,
                // Alternativen + Multi gegenseitig ausschliessen
                allow_multiple: v ? false : d.allow_multiple,
              }))}
              className="data-[state=checked]:bg-[#86154B]"
              data-testid="field-allow-alt-toggle"
            />
          </div>
        </div>
      )}
      {supportsAlt && !hideRequired && (
        <div>
          <Label>Weitere hinzufügen erlauben</Label>
          <div className="pt-2">
            <Switch
              checked={!!draft.allow_multiple}
              onCheckedChange={(v) => setDraft((d) => ({
                ...d,
                allow_multiple: v,
                allow_alternatives: v ? false : d.allow_alternatives,
              }))}
              className="data-[state=checked]:bg-[#86154B]"
              data-testid="field-allow-multiple-toggle"
            />
            <p className="text-[11px] text-gray-500 mt-1">
              Erlaubt mehrere unabhängige Einträge pro Position.
            </p>
          </div>
        </div>
      )}
    </div>

    {/* Steht der Feldname in der Mail der Einkaufsanfrage vor dem Wert? Ein
        Ja/Nein-Feld zeigt ihn immer - „Ja“ allein sagt nichts. */}
    {draft.type !== 'toggle' && (
      <div
        className="border-t border-gray-100 pt-3 flex items-start justify-between gap-4"
        data-testid="field-mail-label-block"
      >
        <div>
          <Label>Bezeichnung in der Mail zeigen</Label>
          <p className="text-[11px] text-gray-500">
            {draft.show_label_in_mail !== false
              ? `In der Mail der Einkaufsanfrage steht „${draft.label || 'Bezeichnung'}: Wert“.`
              : 'In der Mail der Einkaufsanfrage steht nur der Wert.'}
            {' '}Auf den PDFs steht die Bezeichnung immer.
          </p>
        </div>
        <Switch
          checked={draft.show_label_in_mail !== false}
          onCheckedChange={(v) => setDraft((d) => ({ ...d, show_label_in_mail: v }))}
          className="data-[state=checked]:bg-[#86154B] shrink-0"
          data-testid="field-mail-label-toggle"
        />
      </div>
    )}

    {/* Feldname in den Sprachen der Mails und Belege. Leer gilt der deutsche. */}
    <div className="border-t border-gray-100 pt-3" data-testid="field-translations">
      <Label>Bezeichnung in anderen Sprachen</Label>
      <p className="text-[11px] text-gray-500 mb-2">
        Für Mails und Belege in dieser Sprache. Ohne Eintrag steht die deutsche Bezeichnung da.
      </p>
      <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
        {SPRACHEN.map(({ code, kurz, name }) => (
          <div key={code}>
            <Label className="text-[10px] uppercase text-gray-500">{kurz} – {name}</Label>
            <Input
              value={(draft.translations && draft.translations[code]) || ''}
              onChange={(e) => setDraft((d) => ({
                ...d,
                translations: { ...(d.translations || {}), [code]: e.target.value },
              }))}
              placeholder={draft.label || 'Bezeichnung'}
              className="text-sm"
              data-testid={`field-label-${code}`}
            />
          </div>
        ))}
      </div>
    </div>

    {/* Einheit: nur am Zahlenfeld, steht hinter dem Wert („500 Stück“). */}
    {draft.type === 'number' && (
      <div className="border-t border-gray-100 pt-3" data-testid="field-unit-block">
        <Label>Einheit</Label>
        <p className="text-[11px] text-gray-500 mb-2">
          Steht hinter der Zahl, zum Beispiel „500 Stück“. Ohne Übersetzung gilt die deutsche Einheit.
        </p>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-2">
          <div>
            <Label className="text-[10px] uppercase text-gray-500">DE – Deutsch</Label>
            <Input
              value={draft.unit || ''}
              onChange={(e) => setDraft((d) => ({ ...d, unit: e.target.value }))}
              placeholder="Stück"
              className="text-sm"
              data-testid="field-unit-de"
            />
          </div>
          {SPRACHEN.map(({ code, kurz, name }) => (
            <div key={code}>
              <Label className="text-[10px] uppercase text-gray-500">{kurz} – {name}</Label>
              <Input
                value={(draft.unit_translations && draft.unit_translations[code]) || ''}
                onChange={(e) => setDraft((d) => ({
                  ...d,
                  unit_translations: { ...(d.unit_translations || {}), [code]: e.target.value },
                }))}
                placeholder={draft.unit || 'Einheit'}
                disabled={!(draft.unit || '').trim()}
                className="text-sm"
                data-testid={`field-unit-${code}`}
              />
            </div>
          ))}
        </div>
      </div>
    )}

    {needsOptions && (
      <div className="border-t border-gray-100 pt-3">
        <div className="flex items-center justify-between mb-2">
          <Label>Optionen</Label>
          <Button type="button" size="sm" variant="outline" onClick={addOption}>
            <Plus className="h-3 w-3 mr-1" />
            Option
          </Button>
        </div>        <div className="space-y-3">
          {(draft.options || []).map((o, i) => (
            <div key={i} className="border rounded-md p-2 space-y-2 bg-gray-50">
              <div className="flex items-center gap-2">
                <Input
                  placeholder="Anzeige-Label (DE)"
                  value={o.label}
                  onChange={(e) => updateOption(i, { label: e.target.value })}
                  className="flex-1"
                  data-testid={`option-label-de-${i}`}
                />
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  className="text-red-600"
                  onClick={() => removeOption(i)}
                  data-testid={`option-remove-${i}`}
                >
                  <Trash2 className="h-3 w-3" />
                </Button>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <Label className="text-[10px] uppercase text-gray-500">EN – Übersetzung</Label>
                  <Input
                    placeholder="English label (optional)"
                    value={(o.translations && o.translations.en) || ''}
                    onChange={(e) => updateOptionTranslation(i, 'en', e.target.value)}
                    className="text-sm"
                    data-testid={`option-label-en-${i}`}
                  />
                </div>
                <div>
                  <Label className="text-[10px] uppercase text-gray-500">TR – Çeviri</Label>
                  <Input
                    placeholder="Türkçe etiket (opsiyonel)"
                    value={(o.translations && o.translations.tr) || ''}
                    onChange={(e) => updateOptionTranslation(i, 'tr', e.target.value)}
                    className="text-sm"
                    data-testid={`option-label-tr-${i}`}
                  />
                </div>
              </div>
              <div>
                <Label className="text-[10px] uppercase text-gray-500 flex items-center gap-1">
                  Kalk-Wert
                  <span
                    title="Bei welcher Preiskalkulations-Eingabe wird diese Option automatisch eingesetzt?"
                    className="text-gray-400 cursor-help"
                  >(?)</span>
                </Label>
                <select
                  value={o.calc_mapping || ''}
                  onChange={(e) => updateOption(i, { calc_mapping: e.target.value || null })}
                  className="w-full h-8 text-sm border rounded px-2 bg-white"
                  data-testid={`option-calc-mapping-${i}`}
                >
                  <option value="">— keine Zuordnung —</option>
                  {Object.entries(calcMappingOptions).map(([category, values]) => (
                    <optgroup key={category} label={category.charAt(0).toUpperCase() + category.slice(1)}>
                      {values.map((v) => (
                        <option key={`${category}-${v}`} value={v}>{v}</option>
                      ))}
                    </optgroup>
                  ))}
                </select>
              </div>
            </div>
          ))}
        </div>
      </div>
    )}

    {supportsCondition && (
      <div className="border-t border-gray-100 pt-3">
        <div className="flex items-center justify-between">
          <div>
            <Label>Bedingt anzeigen</Label>
            <p className="text-[11px] text-gray-500 mt-0.5">
              Das Feld erscheint nur, wenn ein anderes Feld einen bestimmten Wert hat.
            </p>
          </div>
          <Switch
            checked={conditionEnabled}
            onCheckedChange={toggleCondition}
            className="data-[state=checked]:bg-[#86154B]"
            data-testid="field-condition-toggle"
          />
        </div>

        {conditionEnabled && (
          <div className="mt-3 space-y-3 bg-gray-50 border border-gray-200 rounded-md p-3">
            <div>
              <Label className="text-xs">Abhängig von Feld</Label>
              <Select
                value={draft.condition?.field_key || ''}
                onValueChange={setParent}
              >
                <SelectTrigger data-testid="field-condition-parent-select">
                  <SelectValue placeholder="Feld wählen..." />
                </SelectTrigger>
                <SelectContent>
                  {(conditionParents || []).map((p) => (
                    <SelectItem key={p.key} value={p.key}>
                      {p.label} <span className="text-xs text-gray-400 ml-1">({p.type})</span>
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>

            {selectedParent && (
              <div>
                <Label className="text-xs">
                  Sichtbar wenn{selectedParent.type === 'multiselect' ? ' einer dieser Werte ausgewählt ist:' : ' der Wert einer dieser Optionen ist:'}
                </Label>
                {triggerOptions.length === 0 ? (
                  <p className="text-xs text-amber-700 mt-1">
                    Das gewählte Eltern-Feld hat keine Optionen.
                  </p>
                ) : (
                  <div className="mt-2 space-y-1">
                    {triggerOptions.map((opt) => {
                      const checked = (draft.condition?.values || []).includes(opt.value);
                      return (
                        <label
                          key={opt.value}
                          className={`flex items-center gap-2 text-sm cursor-pointer rounded px-2 py-1 transition-colors ${
                            checked
                              ? 'bg-[#86154B]/10 border border-[#86154B]/30 text-[#86154B] font-medium'
                              : 'border border-transparent hover:bg-gray-100'
                          }`}
                        >
                          <Checkbox
                            checked={checked}
                            onCheckedChange={() => toggleTriggerValue(opt.value)}
                            className="data-[state=checked]:bg-[#86154B] data-[state=checked]:border-[#86154B] data-[state=checked]:text-white"
                            data-testid={`field-condition-value-${opt.value}`}
                          />
                          {opt.label}
                        </label>
                      );
                    })}
                  </div>
                )}
                {(draft.condition?.values || []).length === 0 && triggerOptions.length > 0 && (
                  <p className="text-[11px] text-amber-700 mt-2">
                    Bitte mindestens einen Wert wählen, sonst wird die Bedingung nicht gespeichert.
                  </p>
                )}
              </div>
            )}
          </div>
        )}
      </div>
    )}
  </div>
  );
};

export default ProductTemplatesPage;
