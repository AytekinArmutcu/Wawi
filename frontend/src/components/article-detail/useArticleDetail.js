import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';

import { useConfirm } from '../../hooks/useConfirm';
import { resolveWeightAssignment } from './weightAssignment';

const EMPTY_ARTICLE = {
  name: '', product_group: '', article_type: 'stock_item', article_text: '',
  supplier_id: '', purchase_price: null, sales_price: null, invoice_price: null,
  weight: null, is_active: true,
  has_material: true, has_printing: true,
  has_bottom_width: false, has_bottom_fold: false, has_header: false,
  has_side_pocket: false, has_folds: false, has_flap: false,
  variants: [],
  translations: { en: { name: '' }, tr: { name: '' } }
};

const EMPTY_VARIANT_FORM = {
  name: '',
  material: '', material_thickness: '',
  print_sides: 'none', color_count: '0',
  width: '', length: '', weight_per_1000: '',
  bottom_width: '', bottom_fold: '', header_size: '', side_pocket: '', folds: '', flap: '',
  unit_price: ''
};

export default function useArticleDetail({ articleId, apiClient, toast }) {
  const navigate = useNavigate();
  const confirm = useConfirm();
  const isNewArticle = articleId === 'new';

  const [article, setArticle] = useState(isNewArticle ? EMPTY_ARTICLE : null);
  const [loading, setLoading] = useState(!isNewArticle);
  const [editing, setEditing] = useState(isNewArticle);
  const [activeTab, setActiveTab] = useState('details');
  const [editForm, setEditForm] = useState(isNewArticle ? EMPTY_ARTICLE : {});
  const [suppliers, setSuppliers] = useState([]);
  const [productSettings, setProductSettings] = useState(null);
  const [businessRules, setBusinessRules] = useState(null);
  const [showVariantModal, setShowVariantModal] = useState(false);
  const [variantForm, setVariantForm] = useState(EMPTY_VARIANT_FORM);
  // Gewichtsformel/Längenzuschläge: liegen in den Geschäftsregeln, nicht am
  // Artikel – deshalb eigener State und ein eigener Save-Call.
  const [weightAssignment, setWeightAssignment] = useState({ formula_id: null, length_adjustment_ids: [] });

  useEffect(() => {
    if (!isNewArticle) loadArticleData();
    else { setArticle(EMPTY_ARTICLE); setEditForm(EMPTY_ARTICLE); }
    loadProductSettings();
    loadBusinessRules();
    loadSuppliers();
  }, [articleId]);

  const loadSuppliers = async () => {
    // Ein stummes Scheitern hinterlaesst ein leeres Auswahlfeld ohne Grund
    // (AUDIT.md #38). Kein Toast je Liste - das waeren drei auf einmal -,
    // aber im Log muss es stehen.
    try { const r = await apiClient.get('/suppliers'); setSuppliers(r.data); }
    catch (e) { console.error('Lieferanten konnten nicht geladen werden:', e); }
  };
  const loadProductSettings = async () => {
    try { const r = await apiClient.get('/product-settings'); setProductSettings(r.data); }
    catch (e) { console.error('Produkteinstellungen konnten nicht geladen werden:', e); }
  };
  const loadBusinessRules = async () => {
    try { const r = await apiClient.get('/settings/business-rules'); setBusinessRules(r.data); }
    catch (e) { console.error('Geschaeftsregeln konnten nicht geladen werden:', e); }
  };

  // Zuordnung aus den Geschäftsregeln übernehmen – nur außerhalb des
  // Bearbeiten-Modus, sonst würde eine laufende Auswahl überschrieben.
  // Nebeneffekt (gewollt): Abbrechen setzt die Auswahl wieder zurück.
  useEffect(() => {
    if (editing || !businessRules) return;
    const { formulaId, adjustmentIds } = resolveWeightAssignment(businessRules, article?.name);
    setWeightAssignment({ formula_id: formulaId, length_adjustment_ids: adjustmentIds });
  }, [businessRules, article?.name, editing]);

  const loadArticleData = async () => {
    setLoading(true);
    try {
      const r = await apiClient.get(`/articles/${articleId}`);
      setArticle(r.data); setEditForm(r.data);
    } catch {
      toast({ title: 'Fehler', description: 'Produkt konnte nicht geladen werden', variant: 'destructive' });
      navigate('/articles');
    } finally { setLoading(false); }
  };

  /**
   * Formel-/Zuschlag-Zuordnung in die Geschäftsregeln schreiben.
   * Bewusst als eigener Call und nicht Teil des Artikel-Payloads – die
   * Zuordnung gehört zu den Geschäftsregeln, nicht zum Artikel-Dokument.
   * Ein Fehler hier darf das Speichern des Produkts nicht scheitern lassen.
   */
  const saveWeightAssignment = async (id) => {
    if (!(businessRules?.weight_calculation?.formulas || []).length) return;
    try {
      await apiClient.put(`/articles/${id}/weight-assignment`, {
        formula_id: weightAssignment.formula_id || null,
        length_adjustment_ids: weightAssignment.length_adjustment_ids || [],
      });
      await loadBusinessRules();
    } catch (error) {
      toast({
        title: 'Zuordnung nicht gespeichert',
        description: error.response?.data?.detail || 'Gewichtsformel konnte nicht zugeordnet werden',
        variant: 'destructive',
      });
    }
  };

  const saveArticle = async () => {
    setLoading(true);
    try {
      const updateData = {
        ...editForm, name: editForm.name || article?.name || '',
        supplier_id: editForm.supplier_id || null, product_group: editForm.product_group || null,
        article_text: editForm.article_text || null
      };
      if (isNewArticle) {
        const r = await apiClient.post('/articles', { ...updateData, variants: [{ name: 'Standard', additional_info: {} }] });
        const d = r.data.article || r.data;
        await saveWeightAssignment(d.id);
        toast({ title: 'Erfolg', description: 'Produkt erfolgreich erstellt' });
        navigate(`/articles/${d.id}`, { replace: true });
      } else {
        const r = await apiClient.put(`/articles/${articleId}`, updateData);
        const d = r.data.article || r.data;
        // Nach dem Artikel speichern, damit eine Umbenennung serverseitig schon
        // durch ist und die Zuordnung auf den neuen Namen geschrieben wird.
        await saveWeightAssignment(articleId);
        setArticle(d); setEditForm(d); setEditing(false);
        toast({ title: 'Erfolg', description: 'Produkt erfolgreich aktualisiert' });
      }
    } catch (error) {
      let msg = 'Produkt konnte nicht gespeichert werden';
      if (error.response?.data?.detail) {
        const d = error.response.data.detail;
        if (typeof d === 'string') msg = d;
        else if (Array.isArray(d)) msg = d.map(e => e.msg || JSON.stringify(e)).join(', ');
        else if (typeof d === 'object') msg = d.msg || JSON.stringify(d);
      } else if (error.message) msg = error.message;
      toast({ title: 'Fehler', description: msg, variant: 'destructive' });
    } finally { setLoading(false); }
  };

  const deleteArticle = async () => {
    if (!(await confirm('Möchten Sie dieses Produkt wirklich löschen? Diese Aktion kann nicht rückgängig gemacht werden.'))) return;
    setLoading(true);
    try {
      await apiClient.delete(`/articles/${articleId}`);
      toast({ title: 'Erfolg', description: 'Produkt erfolgreich gelöscht' });
      navigate('/articles');
    } catch (error) {
      toast({ title: 'Fehler', description: error.response?.data?.detail || 'Produkt konnte nicht gelöscht werden', variant: 'destructive' });
      setLoading(false);
    }
  };

  const addVariant = async () => {
    try {
      const nv = {
        name: variantForm.name,
        material: article.has_material ? (variantForm.material || null) : null,
        material_thickness: article.has_material ? (parseFloat(variantForm.material_thickness) || null) : null,
        print_sides: article.has_printing ? variantForm.print_sides : null,
        color_count: article.has_printing ? variantForm.color_count : null,
        width: parseFloat(variantForm.width) || null,
        length: parseFloat(variantForm.length) || null,
        weight_per_1000: parseFloat(variantForm.weight_per_1000) || null,
        bottom_width: article.has_bottom_width ? (parseFloat(variantForm.bottom_width) || null) : null,
        bottom_fold: article.has_bottom_fold ? (parseFloat(variantForm.bottom_fold) || null) : null,
        header_size: article.has_header ? (parseFloat(variantForm.header_size) || null) : null,
        side_pocket: article.has_side_pocket ? (parseFloat(variantForm.side_pocket) || null) : null,
        folds: article.has_folds ? (parseFloat(variantForm.folds) || null) : null,
        flap: article.has_flap ? (parseFloat(variantForm.flap) || null) : null,
        unit_price: parseFloat(variantForm.unit_price) || null
      };
      const r = await apiClient.post(`/articles/${articleId}/add-variant`, nv);
      if (r.data.is_duplicate) {
        toast({ title: 'Artikel existiert bereits', description: `Ein Artikel mit diesen Eigenschaften existiert bereits: "${r.data.variant.article_number_7 || r.data.variant.name}". Der existierende Artikel wird verwendet.` });
      } else {
        toast({ title: 'Erfolg', description: 'Artikel erfolgreich hinzugefügt' });
      }
      const ar = await apiClient.get(`/articles/${articleId}`);
      setArticle(ar.data);
      setVariantForm(EMPTY_VARIANT_FORM);
      setShowVariantModal(false);
    } catch {
      toast({ title: 'Fehler', description: 'Artikel konnte nicht hinzugefügt werden', variant: 'destructive' });
    }
  };

  // Artikelnummer ändern (seit 2026-10-07, frei wählbar seit 2026-10-12).
  // Gültigkeit und „nicht doppelt" prüft der Server; dort ziehen auch die
  // offenen Belege nach.
  const changeVariantNumber = async (variantId, nummer) => {
    try {
      const r = await apiClient.put(`/articles/${articleId}/variants/${variantId}/number`, { article_number_7: nummer });
      const anzahl = Object.values(r.data.nachgezogen || {}).reduce((a, b) => a + b, 0);
      toast({
        title: 'Artikelnummer geändert',
        description: r.data.vorher
          ? `${r.data.vorher} → ${r.data.article_number_7}${anzahl ? `, ${anzahl} offene Belege/Stammsätze nachgezogen` : ''}.`
          : `Neue Nummer ${r.data.article_number_7}.`,
      });
      const ar = await apiClient.get(`/articles/${articleId}`);
      setArticle(ar.data);
      return true;
    } catch (error) {
      toast({ title: 'Fehler', description: error.response?.data?.detail || 'Artikelnummer konnte nicht geändert werden', variant: 'destructive' });
      return false;
    }
  };

  const deleteVariant = async (variantIndex) => {
    if (!(await confirm('Artikel wirklich löschen?'))) return;
    try {
      const updatedVariants = article.variants.filter((_, i) => i !== variantIndex);
      const r = await apiClient.put(`/articles/${articleId}`, { ...article, variants: updatedVariants });
      // PUT antwortet mit { article, duplicate_variants_removed, message } -
      // die Hülle als Produkt abgelegt, stand im Reiter „Keine Artikel".
      setArticle(r.data.article || r.data);
      toast({ title: 'Erfolg', description: 'Artikel erfolgreich gelöscht' });
    } catch (error) {
      toast({ title: 'Fehler', description: error.response?.data?.detail || 'Artikel konnte nicht gelöscht werden', variant: 'destructive' });
    }
  };

  return {
    article, loading, editing, setEditing, activeTab, setActiveTab,
    editForm, setEditForm, isNewArticle, suppliers,
    productSettings, businessRules,
    weightAssignment, setWeightAssignment,
    showVariantModal, setShowVariantModal, variantForm, setVariantForm,
    saveArticle, deleteArticle, addVariant, deleteVariant, changeVariantNumber, navigate
  };
}
