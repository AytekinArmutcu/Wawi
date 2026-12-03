import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';

import { useConfirm } from '../../hooks/useConfirm';
import { resolveWeightAssignment } from './weightAssignment';

const EMPTY_ARTICLE = {
  name: '', product_group: '', article_type: 'stock_item', article_text: '',
  supplier_id: '', purchase_price: null, sales_price: null, invoice_price: null,
  weight: null, is_active: true,
  has_material: true, has_printing: true, has_length: true,
  has_bottom_width: false, has_bottom_fold: false, has_header: false,
  has_side_pocket: false, has_folds: false, has_flap: false,
  variants: [],
  translations: { en: { name: '' }, tr: { name: '' } }
};

/**
 * Was das geladene Produkt trägt, aber beim Speichern der Stammdaten nicht
 * mitgeht: die Artikel (eigene Wege: angehängt aus den Belegen, gelöscht über
 * `DELETE /articles/{id}/variants/{variant_id}`) und die Systemfelder.
 */
export const NICHT_STAMMDATEN = ['variants', 'id', 'created_at', 'updated_at'];

export default function useArticleDetail({ articleId, apiClient, toast, initialTab = 'details' }) {
  const navigate = useNavigate();
  const confirm = useConfirm();
  const isNewArticle = articleId === 'new';

  const [article, setArticle] = useState(isNewArticle ? EMPTY_ARTICLE : null);
  const [loading, setLoading] = useState(!isNewArticle);
  const [editing, setEditing] = useState(isNewArticle);
  const [activeTab, setActiveTab] = useState(initialTab);
  const [editForm, setEditForm] = useState(isNewArticle ? EMPTY_ARTICLE : {});
  const [suppliers, setSuppliers] = useState([]);
  const [productSettings, setProductSettings] = useState(null);
  const [businessRules, setBusinessRules] = useState(null);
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
    try { const r = await apiClient.get('/business-rules/forms'); setBusinessRules(r.data); }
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

  // Das Produkt neu vom Server holen, ohne den Bearbeiten-Modus zu verlassen
  // (eine laufende Eingabe bleibt stehen).
  const produktNachladen = async () => {
    try {
      const r = await apiClient.get(`/articles/${articleId}`);
      setArticle(r.data);
    } catch (e) {
      console.error('Produkt konnte nicht neu geladen werden:', e);
    }
  };

  const saveArticle = async () => {
    setLoading(true);
    try {
      // Die Stammdaten ohne die Artikel (seit 2026-11-25): ohne `variants`
      // lässt der Server sie unberührt, ein inzwischen angelegter Artikel
      // geht beim Speichern nicht mehr verloren. Weggelassen wird nur, was
      // nicht zu den Stammdaten gehört - jedes andere fehlende Feld fiele
      // serverseitig auf seine Vorgabe zurück (CLAUDE.md 5.15).
      const stammdaten = { ...editForm };
      NICHT_STAMMDATEN.forEach((feld) => { delete stammdaten[feld]; });
      const updateData = {
        ...stammdaten, name: editForm.name || article?.name || '',
        supplier_id: editForm.supplier_id || null, product_group: editForm.product_group || null,
        article_text: editForm.article_text || null
      };
      if (isNewArticle) {
        // Kein Standard-Artikel mehr (2026-10-12): echte Artikel entstehen
        // automatisch, sobald das Produkt in Anfrage oder Angebot benutzt wird.
        // Ein leerer Artikel ohne Nummer stand nur als leere Zeile im Weg.
        const r = await apiClient.post('/articles', { ...updateData, variants: [] });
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
      // Ohne `variants` gibt es beim Speichern kein 409 mehr; kommt doch eins
      // (das Produkt hat sich inzwischen geändert), zeigt die Seite den
      // aktuellen Stand. Die Eingaben im Formular bleiben stehen.
      if (!isNewArticle && error.response?.status === 409) {
        await produktNachladen();
        msg += ' Das Produkt wurde neu geladen.';
      }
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

  // Einen Artikel löschen - über seine ID (seit 2026-11-25), nicht mehr über
  // die Stelle in der geladenen Liste und ein ganzes Array per PUT.
  const deleteVariant = async (variantId) => {
    if (!variantId) {
      // Altbestand ohne ID: über den Server nicht einzeln ansprechbar.
      toast({ title: 'Fehler', description: 'Dieser Artikel hat keine ID und lässt sich hier nicht löschen.', variant: 'destructive' });
      return;
    }
    if (!(await confirm('Artikel wirklich löschen?'))) return;
    try {
      const r = await apiClient.delete(`/articles/${articleId}/variants/${encodeURIComponent(variantId)}`);
      setArticle(r.data.article);
      toast({ title: 'Erfolg', description: 'Artikel erfolgreich gelöscht' });
    } catch (error) {
      const status = error.response?.status;
      let msg = error.response?.data?.detail || 'Artikel konnte nicht gelöscht werden';
      // 404: schon weg; 409: Verweise oder inzwischen geänderte Nummer. In
      // beiden Fällen zeigt die Seite danach den Stand des Servers.
      if (status === 404 || status === 409) {
        await produktNachladen();
        if (status === 404) msg += ' Das Produkt wurde neu geladen.';
      }
      toast({ title: 'Fehler', description: msg, variant: 'destructive' });
    }
  };

  return {
    article, loading, editing, setEditing, activeTab, setActiveTab,
    editForm, setEditForm, isNewArticle, suppliers,
    productSettings, businessRules,
    weightAssignment, setWeightAssignment,
    saveArticle, deleteArticle, deleteVariant, changeVariantNumber, navigate
  };
}
