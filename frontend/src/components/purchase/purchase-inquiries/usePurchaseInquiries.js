import { useState, useEffect } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';

import { useConfirm } from '../../../hooks/useConfirm';
import { meldeUnlesbare } from '../../../utils/unreadableNotice';
import { validierungstext } from '../../../utils/apiClient';
import { ladefehler } from '../../../utils/ladefehler';
import { matchesCreatorFilter } from '../../shared/CreatorFilter';
import { anzeigeWort } from '../../shared/belegStatus';
import { useVorgaenge } from '../../shared/useVorgaenge';
import { useCreatorFilters } from '../../shared/useCreatorFilters';
import { useMitarbeiterAuswahl } from '../../shared/useMitarbeiterAuswahl';
import { positionenZumSpeichern, staffelnFuersFormular } from './positionenZumSpeichern';
import { createPropertyResolver } from '../../../utils/propertyResolver';
import { kundenName } from '../../../utils/kundenAuswahl';
import { useKundenAuswahl } from '../../shared/useKundenAuswahl';
import { useProduktAuswahl } from '../../shared/useProduktAuswahl';
import { ladeArtikel } from '../../../utils/produktAuswahl';
/**
 * Anzeigename eines Kunden.
 *
 * Ein Kunde hat **kein** Feld `name` — er hat `company` oder Vor-/Nachname
 * (`models/customer.py`). Das Formular las bis 2026-08-17 `c.name` und zeigte
 * deshalb für **jeden** Kunden einen leeren Eintrag. Auswirkung war rein
 * optisch: `POST /purchase-inquiries` leitet `customer_name` serverseitig aus
 * dem Kundenstamm ab (`routes/purchase.py`), gespeichert war also immer das
 * Richtige.
 *
 * Seit 2026-11-24 über `utils/kundenAuswahl.kundenName`, die eine Stelle für
 * den Namen; hier nur der Rückfall auf die Nummer.
 */
export const customerLabel = (c) => {
  if (!c) return '';
  return kundenName(c) || c.customer_number || 'Unbenannter Kunde';
};

function createEmptyPosition(positionNumber) {
  return {
    position_number: positionNumber, order_number: '', date: new Date().toISOString().split('T')[0],
    quantity: '', sales_price_per_1000: '', purchase_price_per_1000: '',
    article_id: '', article_name: '', variant_id: '', variant_number: '',
    supplier_id: '', supplier_name: '',
    // Kern-Spezifikation (statisch)
    material: '', material_thickness: '', material_look: '', material_alternatives: [],
    print_sides: 'none', color_count: '0', print_motif: '', print_alternatives: [],
    width: '', length: '', weight_per_1000: '',
    bottom_width: '', bottom_fold: '', header_size: '', side_pocket: '', folds: '', flap: '',
    compound_materials: [],
    // Die erste Staffel ist die Menge (CLAUDE.md §5.1b); eine leere Zeile,
    // damit sie sofort eintippbar ist — ein eigenes Mengenfeld gibt es nicht.
    staffed_prices: [{ quantity: '' }], attachments: [], total_price: '',
    template_id: null, template_version: null, template_values: {}
  };
}

export default function usePurchaseInquiries({ apiClient, toast }) {
  const navigate = useNavigate();
  const confirm = useConfirm();
  const location = useLocation();

  const [inquiries, setInquiries] = useState([]);
  // Schlanke, vollständige Kundenauswahl (seit 2026-11-24, CLAUDE.md §5.10).
  const { kunden: customers } = useKundenAuswahl(apiClient, toast);
  // Schlanke Produktauswahl ohne Artikel (seit 2026-11-24, CLAUDE.md §5.10);
  // die Artikel eines gewählten Produkts lädt die Position über `mitArtikeln`.
  const { produkte: articles, mitArtikeln, laedtArtikel } = useProduktAuswahl(apiClient, toast);
  const [suppliers, setSuppliers] = useState([]);
  const [folders, setFolders] = useState([]);
  // Schlanke Mitarbeiterliste fuer Kuerzel, Namen und Ersteller-Filter -
  // fuer jeden Angemeldeten (GET /users/lookup, CLAUDE.md §5.11).
  const { mitarbeiter: users } = useMitarbeiterAuswahl(apiClient, toast);
  const [loading, setLoading] = useState(true);
  const [showForm, setShowForm] = useState(false);
  const [productSettings, setProductSettings] = useState(null);
  const [productTemplates, setProductTemplates] = useState([]);

  // Folder
  const [folderName, setFolderName] = useState('');
  const [folderColor, setFolderColor] = useState('#3B82F6');
  const [folderIsPublic, setFolderIsPublic] = useState(false);
  const [showFolderModal, setShowFolderModal] = useState(false);
  const [selectedFolder, setSelectedFolder] = useState('all');

  // Search & Filter
  const [searchTerm, setSearchTerm] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  // Ersteller-Filter (Mehrfachauswahl), Vorbelegung = nur eigene Anfragen
  // Gemeinsam für alle fünf Belegübersichten, je Benutzer gemerkt (shared/useCreatorFilters).
  const [creatorFilters, setCreatorFilters] = useCreatorFilters(users);

  // Form
  const [selectedCustomer, setSelectedCustomer] = useState('');
  const [selectedFolderForNewInquiry, setSelectedFolderForNewInquiry] = useState('');
  const [positions, setPositions] = useState([createEmptyPosition(1)]);
  const [notes, setNotes] = useState('');
  // Nur intern, nie in der Mail an den Lieferanten (CLAUDE.md §5.1d).
  const [internalNotes, setInternalNotes] = useState('');
  const [editingInquiryId, setEditingInquiryId] = useState(null);
  // Gesetzt, wenn das Formular aus „Nachbestellen" heraus geöffnet wurde.
  // Der Empfänger steht dann fest (das eigene Lager) und ist nicht wählbar —
  // eine Nachbestellung an einen anderen Kunden wäre keine Nachbestellung.
  const [reorderStockArticle, setReorderStockArticle] = useState(null);

  // Article search
  const [articleSearchTerms, setArticleSearchTerms] = useState({});
  const [variantSearchTerms, setVariantSearchTerms] = useState({});
  const [showArticleDropdown, setShowArticleDropdown] = useState({});
  const [showVariantDropdown, setShowVariantDropdown] = useState({});
  // Höchstens eine Suchliste offen, über alle Positionen: wer ein Suchfeld
  // betritt, schließt zuerst alle (wie useSalesInquiries.schliesseAlleListen).
  const schliesseAlleListen = () => { setShowArticleDropdown({}); setShowVariantDropdown({}); };

  useEffect(() => {
    fetchData();
    const params = new URLSearchParams(location.search);
    const editId = params.get('edit');
    if (editId) loadInquiryForEdit(editId);
    const stockArticleId = params.get('stock_article');
    if (stockArticleId) loadStockArticleForReorder(stockArticleId);
    const handleClickOutside = () => schliesseAlleListen();
    document.addEventListener('click', handleClickOutside);
    return () => document.removeEventListener('click', handleClickOutside);
  }, [location.search]);

  const fetchData = async () => {
    try {
      const [inquiriesRes, suppliersRes, foldersRes, settingsRes, templatesRes] = await Promise.all([
        apiClient.get('/purchase-inquiries'),
        apiClient.get('/suppliers'),
        apiClient.get('/purchase-folders'),
        apiClient.get('/product-settings').catch(ladefehler(toast, 'Produkteinstellungen', { data: null })),
        apiClient.get('/product-templates').catch(() => ({ data: [] }))
      ]);
      setInquiries(inquiriesRes.data);
      meldeUnlesbare(inquiriesRes, toast, 'Anfrage(n)');
      setSuppliers(suppliersRes.data);
      setFolders(foldersRes.data); setProductSettings(settingsRes.data);
      setProductTemplates(templatesRes.data || []);
    } catch (error) { console.error('Error loading data:', error); }
    finally { setLoading(false); }
  };

  const loadInquiryForEdit = async (inquiryId) => {
    try {
      const r = await apiClient.get(`/purchase-inquiries/${inquiryId}`);
      const inquiry = r.data;
      setEditingInquiryId(inquiryId);
      setSelectedCustomer(inquiry.customer_id);
      setSelectedFolderForNewInquiry(inquiry.folder_id || '');
      setNotes(inquiry.notes || '');
      setInternalNotes(inquiry.internal_notes || '');
      const loaded = inquiry.items.map((item, i) => ({
        ...createEmptyPosition(i + 1), ...item, position_number: item.position_number || i + 1,
        staffed_prices: staffelnFuersFormular(item),
      }));
      setPositions(loaded.length > 0 ? loaded : [createEmptyPosition(1)]);
      setShowForm(true);
    } catch {
      toast({ title: 'Fehler', description: 'Anfrage konnte nicht geladen werden', variant: 'destructive' });
    }
  };

  /**
   * Nachbestellung einer Lagerware (Logistik → Lagerbestand → „Nachbestellen").
   *
   * Legt bewusst **keinen** Beleg an, sondern befüllt nur das Formular:
   * Empfänger ist der Lager-Kunde, damit die Ware nach dem Wareneingang direkt
   * wieder im Lagerbestand landet (CLAUDE.md §5.5a). Ein Abbruch hinterlässt so
   * weder eine Anfrage noch eine Lücke im Nummernkreis — dieselbe Begründung
   * wie beim Duplizieren eines Angebots.
   *
   * Den Lager-Kunden holt `GET /customers/internal-warehouse` gezielt (seit
   * 2026-11-24). Vorher wurde er in `GET /customers` gesucht; die Liste
   * liefert höchstens 2.000 Kunden, neueste zuerst, und bei einem großen
   * Stamm fiel er heraus — der Knopf meldete dann „Kein Lager-Kunde".
   *
   * Der Artikel kommt seit 2026-11-24 über `ladeArtikel` (ein Artikel statt
   * aller Produkte samt Artikel, CLAUDE.md §5.10).
   */
  const loadStockArticleForReorder = async (stockArticleId) => {
    try {
      const [stockRes, warehouseRes] = await Promise.all([
        apiClient.get('/stock-articles'),
        apiClient.get('/customers/internal-warehouse'),
      ]);
      const stockArticle = (stockRes.data || []).find((sa) => sa.id === stockArticleId);
      if (!stockArticle) {
        toast({ title: 'Lagerware nicht gefunden', description: 'Sie wurde inzwischen entfernt.', variant: 'destructive' });
        return;
      }
      const warehouse = warehouseRes.data;
      if (!warehouse) {
        toast({ title: 'Kein Lager-Kunde', description: 'Der Lager-Kunde konnte nicht ermittelt werden.', variant: 'destructive' });
        return;
      }
      // Ohne Variante oder gelöscht: `null`, die Position trägt dann nur den Stammsatz.
      const artikel = await ladeArtikel(apiClient, stockArticle.variant_id);
      const article = artikel?.article || null;
      const variant = artikel?.variant || null;

      const position = {
        ...createEmptyPosition(1),
        article_id: stockArticle.article_id,
        article_name: stockArticle.article_name || article?.name || '',
        variant_id: stockArticle.variant_id || '',
        variant_number: stockArticle.variant_number || variant?.article_number_7 || '',
        supplier_id: stockArticle.supplier_id || '',
        supplier_name: stockArticle.supplier_name || '',
        purchase_price_per_1000: stockArticle.purchase_price_per_1000 ?? '',
        sales_price_per_1000: stockArticle.price_per_1000 ?? '',
      };
      if (variant) {
        Object.assign(position, {
          material: variant.material || '', material_thickness: variant.material_thickness || '',
          material_look: variant.material_look || '',
          width: variant.width || '', length: variant.length || '',
          weight_per_1000: variant.weight_per_1000 || '',
          bottom_width: variant.bottom_width || '', bottom_fold: variant.bottom_fold || '',
          header_size: variant.header_size || '', side_pocket: variant.side_pocket || '',
          folds: variant.folds || '', flap: variant.flap || '',
          print_sides: variant.print_sides || 'none',
          color_count: variant.color_count || '0',
          print_motif: variant.print_motif || '',
          compound_materials: variant.compound_materials || [],
          template_id: variant.template_id || null,
          template_version: variant.template_version || null,
          template_values: variant.template_values || {},
        });
      }

      setEditingInquiryId(null);
      setSelectedCustomer(warehouse.id);
      setReorderStockArticle({ ...stockArticle, customer_name: customerLabel(warehouse) });
      setPositions([position]);
      setNotes(`Nachbestellung Lagerware: ${position.article_name}`);
      setArticleSearchTerms({ 0: position.article_name });
      setVariantSearchTerms({ 0: position.variant_number });
      setShowForm(true);
    } catch {
      toast({ title: 'Fehler', description: 'Nachbestellung konnte nicht vorbereitet werden', variant: 'destructive' });
    }
  };

  // Folder CRUD
  const createFolder = async () => {
    if (!folderName.trim()) {
      toast({ title: 'Name fehlt', description: 'Bitte einen Ordner-Namen eingeben', variant: 'destructive' });
      return;
    }
    try {
      await apiClient.post('/purchase-folders', { name: folderName, color: folderColor, is_public: folderIsPublic });
      toast({ title: 'Erfolg', description: 'Ordner erfolgreich erstellt' });
      setFolderName(''); setFolderColor('#3B82F6'); setFolderIsPublic(false); setShowFolderModal(false); fetchData();
    } catch { toast({ title: 'Fehler', description: 'Ordner konnte nicht erstellt werden', variant: 'destructive' }); }
  };
  const deleteFolder = async (folderId) => {
    if (!(await confirm('Ordner wirklich löschen?'))) return;
    try { await apiClient.delete(`/purchase-folders/${folderId}`); toast({ title: 'Erfolg', description: 'Ordner erfolgreich gelöscht' }); fetchData(); }
    catch { toast({ title: 'Fehler', description: 'Ordner konnte nicht gelöscht werden', variant: 'destructive' }); }
  };
  const assignToFolder = async (inquiryId, folderId) => {
    try { await apiClient.put(`/purchase-inquiries/${inquiryId}`, { folder_id: folderId }); fetchData(); }
    catch (e) {
      console.error('Ordner-Zuweisung fehlgeschlagen:', e);
      toast({ title: "Fehler", description: e.response?.data?.detail || "Ordner konnte nicht zugewiesen werden", variant: "destructive" });
    }
  };

  // Position helpers
  const addPosition = () => setPositions([...positions, createEmptyPosition(positions.length + 1)]);
  const removePosition = (index) => {
    if (positions.length > 1) {
      const updated = positions.filter((_, i) => i !== index);
      updated.forEach((p, i) => { p.position_number = i + 1; });
      setPositions(updated);
    }
  };
  // Funktional aktualisieren (`prev`), nicht über die Kopie aus dem Render:
  // zwei Aufrufe in **einem** Handler gingen sonst beide vom selben alten Stand
  // aus, und der zweite überschrieb den ersten. Genau so verlor die
  // Lieferantenauswahl ihre `supplier_id`, weil direkt danach `supplier_name`
  // gesetzt wurde.
  const updatePosition = (index, field, value) => {
    setPositions((prev) => prev.map((pos, i) => (
      i === index ? { ...pos, [field]: value } : pos
    )));
  };

  // Patch multiple fields in a single state update (avoids React batching issues
  // when several related fields must be updated atomically, e.g. template select).
  const updatePositionFields = (index, patch) => {
    setPositions((prev) => {
      const updated = [...prev];
      updated[index] = { ...updated[index], ...patch };
      return updated;
    });
  };

  const selectArticle = (index, article) => {
    const tpl = (productTemplates || []).find(
      (t) => t.is_active && t.article_id === article.id
    );
    const defaults = {};
    (tpl?.fields || []).forEach((f) => {
      if (f.default_value !== null && f.default_value !== undefined) {
        defaults[f.key] = f.default_value;
      }
    });
    setPositions((prev) => {
      const updated = [...prev];
      updated[index] = {
        ...updated[index],
        article_id: article.id,
        article_name: article.name,
        variant_id: '',
        variant_number: '',
        // Der Verbund gehört zum Artikel des alten Produkts (seit 2026-11-25).
        compound_materials: [],
        template_id: tpl?.id || null,
        template_version: tpl?.version || null,
        template_values: defaults,
      };
      return updated;
    });
    setArticleSearchTerms({ ...articleSearchTerms, [index]: article.name });
    setShowArticleDropdown({ ...showArticleDropdown, [index]: false });
  };

  const selectVariant = (index, variant, article) => {
    setPositions((prev) => {
      const updated = [...prev];
      updated[index] = {
        ...updated[index], variant_id: variant.id, variant_number: variant.article_number_7 || variant.name,
        material: variant.material || '', material_thickness: variant.material_thickness || '',
        material_look: variant.material_look || '',
        width: variant.width || '', length: variant.length || '', weight_per_1000: variant.weight_per_1000 || '',
        bottom_width: variant.bottom_width || '', bottom_fold: variant.bottom_fold || '',
        header_size: variant.header_size || '', side_pocket: variant.side_pocket || '',
        folds: variant.folds || '', flap: variant.flap || '',
        print_sides: variant.print_sides || 'none',
        color_count: variant.color_count || '0',
        print_motif: variant.print_motif || '',
        compound_materials: variant.compound_materials || [],
        template_id: variant.template_id || updated[index].template_id || null,
        template_version: variant.template_version || updated[index].template_version || null,
        template_values: variant.template_values || updated[index].template_values || {},
      };
      return updated;
    });
    setVariantSearchTerms({ ...variantSearchTerms, [index]: variant.article_number_7 || variant.name });
    setShowVariantDropdown({ ...showVariantDropdown, [index]: false });
  };

  // Upload und Anzeigename liegen in `shared/AttachmentUploader`; hier wird nur
  // noch das fertige Referenz-Array in die Position übernommen.
  const setAttachments = (positionIndex, next) => {
    setPositions(prev => prev.map((pos, i) => (
      i === positionIndex ? { ...pos, attachments: next } : pos
    )));
  };

  const saveInquiry = async () => {
    if (!selectedCustomer) { toast({ title: 'Fehler', description: 'Bitte Kunde auswählen', variant: 'destructive' }); return; }
    const customer = customers.find(c => c.id === selectedCustomer);
    // Menge aus der ersten Staffel, Zahlen geparst, Varianten an die Staffeln
    // angeglichen (`positionenZumSpeichern`).
    const resolveProperty = productSettings ? createPropertyResolver(productSettings) : undefined;
    const items = positionenZumSpeichern(positions, resolveProperty);
    const data = { customer_id: selectedCustomer, customer_name: customerLabel(customer) || reorderStockArticle?.customer_name || '', folder_id: selectedFolderForNewInquiry || null, items, notes, internal_notes: internalNotes || null, status: 'pending' };
    try {
      if (editingInquiryId) { await apiClient.put(`/purchase-inquiries/${editingInquiryId}`, data); toast({ title: 'Erfolg', description: 'Einkaufsanfrage aktualisiert' }); }
      else { await apiClient.post('/purchase-inquiries', data); toast({ title: 'Erfolg', description: 'Einkaufsanfrage erstellt' }); }
      resetForm(); fetchData();
    } catch (error) {
      // Die Server-Meldung durchreichen statt sie zu verschlucken: der
      // Validierungsfehler oben blieb genau deshalb so lange unentdeckt.
      // Mit Feldnamen: "Input should be a valid string" allein sagt nicht, wo.
      const { detail, detail_liste: liste } = error.response?.data || {};
      const message = liste ? validierungstext(liste, { mitFeld: true })
        : typeof detail === 'string' ? detail
        : 'Anfrage konnte nicht gespeichert werden';
      toast({ title: 'Fehler', description: message, variant: 'destructive', duration: 8000 });
    }
  };

  const resetForm = () => {
    setShowForm(false); setEditingInquiryId(null); setSelectedCustomer('');
    setSelectedFolderForNewInquiry(''); setPositions([createEmptyPosition(1)]);
    setNotes(''); setInternalNotes(''); setArticleSearchTerms({}); setVariantSearchTerms({});
    setReorderStockArticle(null);
    navigate('/purchase/inquiries', { replace: true });
  };

  // Derived
  // Vorgangsstand für die **ungefilterte** Liste - ein Aufruf je Übersicht;
  // Filter, Optionen und Tabelle nehmen dieselbe Karte.
  const vorgaenge = useVorgaenge(inquiries.map((i) => i.project_number));
  const filteredInquiries = inquiries.filter(i => {
    const folderMatch = selectedFolder === 'all' ? true : selectedFolder === 'none' ? !i.folder_id : i.folder_id === selectedFolder;
    const searchMatch = !searchTerm || i.inquiry_number?.toLowerCase().includes(searchTerm.toLowerCase()) || i.customer_name?.toLowerCase().includes(searchTerm.toLowerCase()) || i.sales_inquiry_number?.toLowerCase().includes(searchTerm.toLowerCase());
    // Gefiltert wird über das Wort der Pille (`belegStatus.belegAnzeige`).
    const statusMatch = statusFilter === 'all'
      || anzeigeWort(vorgaenge, i, 'Einkaufsanfrage') === statusFilter;
    const creatorMatch = matchesCreatorFilter(creatorFilters, i.created_by);
    return folderMatch && searchMatch && statusMatch && creatorMatch;
  });

  return {
    inquiries, customers, articles, mitArtikeln, laedtArtikel, suppliers, folders, users, loading,
    showForm, setShowForm, productSettings, productTemplates,
    folderName, setFolderName, folderColor, setFolderColor,
    folderIsPublic, setFolderIsPublic,
    showFolderModal, setShowFolderModal, selectedFolder, setSelectedFolder,
    searchTerm, setSearchTerm, statusFilter, setStatusFilter,
    creatorFilters, setCreatorFilters,
    selectedCustomer, setSelectedCustomer,
    selectedFolderForNewInquiry, setSelectedFolderForNewInquiry,
    positions, notes, setNotes, internalNotes, setInternalNotes, editingInquiryId, reorderStockArticle,
    articleSearchTerms, setArticleSearchTerms,
    variantSearchTerms, setVariantSearchTerms,
    showArticleDropdown, setShowArticleDropdown,
    showVariantDropdown, setShowVariantDropdown,
    schliesseAlleListen,
    filteredInquiries, vorgaenge,
    createFolder, deleteFolder, assignToFolder,
    addPosition, removePosition, updatePosition, updatePositionFields,
    selectArticle, selectVariant,
    setAttachments,
    saveInquiry, resetForm, navigate,
    // für den Anhang-Upload in den Positionen
    apiClient, toast
  };
}
