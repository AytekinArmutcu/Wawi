import { useState, useEffect, useRef } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import { createEmptyPosition, calculateWeight, rptPreisAusBestellung } from './InquiryFormHelpers';
import { findDuplicatePosition } from '../../../utils/itemFingerprint';
import { ohneEkPreis } from '../../../utils/rptPreis';
import { useCreatorFilters } from '../../shared/useCreatorFilters';

import { useConfirm } from '../../../hooks/useConfirm';
import { meldeUnlesbare } from '../../../utils/unreadableNotice';
import { kundenName, kundeTrifft, waehlbareKunden } from '../../../utils/kundenAuswahl';
import { useKundenAuswahl } from '../../shared/useKundenAuswahl';
import { useMitarbeiterAuswahl } from '../../shared/useMitarbeiterAuswahl';
import { useProduktAuswahl } from '../../shared/useProduktAuswahl';
import { ladeArtikel } from '../../../utils/produktAuswahl';
import { ladefehler } from '../../../utils/ladefehler';
export default function useSalesInquiries({ apiClient, toast }) {
  const navigate = useNavigate();
  const confirm = useConfirm();
  const location = useLocation();

  const [inquiries, setInquiries] = useState([]);
  // Schlanke, vollständige Kundenauswahl (seit 2026-11-24, CLAUDE.md §5.10).
  const { kunden: customers, hinzufuegen: kundeAufnehmen } = useKundenAuswahl(apiClient, toast);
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
  const [weightRules, setWeightRules] = useState(null);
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
  // Ersteller-Filter: Liste von user_ids (Mehrfachauswahl). Leere Liste = alle
  // Ersteller anzeigen, Vorbelegung = nur eigene Anfragen.
  // Gemeinsam für alle fünf Belegübersichten, je Benutzer gemerkt (shared/useCreatorFilters).
  const [creatorFilters, setCreatorFilters] = useCreatorFilters(users);

  // Form
  const [selectedCustomer, setSelectedCustomer] = useState('');
  const [selectedFolderForNewInquiry, setSelectedFolderForNewInquiry] = useState('');
  const [positions, setPositions] = useState([createEmptyPosition(1)]);
  const [notes, setNotes] = useState('');
  // Nur intern, nie in Mail oder PDF; läuft bei jeder Umwandlung mit (CLAUDE.md §5.1d).
  const [internalNotes, setInternalNotes] = useState('');
  // Bestellnummer o. Ä. des Kunden; steht im Angebot bei „Ihre Anfrage“ (CLAUDE.md §5.13).
  const [customerReference, setCustomerReference] = useState('');
  // Schnellanlage eines Interessenten mit optionaler Anschrift (§5.1b).
  const [schnellanlageOffen, setSchnellanlageOffen] = useState(false);
  const [editingInquiryId, setEditingInquiryId] = useState(null);

  // Article search
  const [articleSearchTerms, setArticleSearchTerms] = useState({});
  const [variantSearchTerms, setVariantSearchTerms] = useState({});
  const [showArticleDropdown, setShowArticleDropdown] = useState({});
  const [showVariantDropdown, setShowVariantDropdown] = useState({});

  // Customer search
  const [customerSearchTerm, setCustomerSearchTerm] = useState('');
  const [showCustomerDropdown, setShowCustomerDropdown] = useState(false);

  // Purchase Order Import
  const [poSearchTerm, setPoSearchTerm] = useState('');
  const [poSearchResults, setPoSearchResults] = useState([]);
  const [showPoSearchDropdown, setShowPoSearchDropdown] = useState(false);
  const [loadingPoSearch, setLoadingPoSearch] = useState(false);
  const [showPoImportModal, setShowPoImportModal] = useState(false);
  const [selectedPurchaseOrder, setSelectedPurchaseOrder] = useState(null);
  const [selectedPoItems, setSelectedPoItems] = useState([]);
  const [poImportMode, setPoImportMode] = useState('replace');
  // { itemIndex: true } — Anhänge dieser Bestellposition mit übernehmen
  const [poAttachmentSelection, setPoAttachmentSelection] = useState({});
  // Der Import kopiert Anhänge ggf. serverseitig — solange läuft er asynchron.
  const [poImporting, setPoImporting] = useState(false);
  // Artikelnummern der Bestellpositionen, je `variant_id` über `ladeArtikel`
  // aufgelöst (vorher in der Liste aller Produkte gesucht).
  const [poArtikelnummern, setPoArtikelnummern] = useState({});
  const poArtikelnummernLauf = useRef(0);

  // Mode: Create for Purchase Inquiry
  const [createForPurchaseMode, setCreateForPurchaseMode] = useState(false);

  // Schließt alle Suchlisten (Kunde, Produkt, Artikel, Bestellimport). Beim
  // Klick ins Leere und beim Betreten eines Suchfelds (`onFocus`, auch per
  // Tab) – das Feld öffnet danach nur seine eigene Liste. Die Listen-Hüllen
  // stoppen den Klick, deshalb reichte der Dokument-Handler allein nicht.
  const schliesseAlleListen = () => {
    setShowArticleDropdown({}); setShowVariantDropdown({});
    setShowCustomerDropdown(false); setShowPoSearchDropdown(false);
  };

  useEffect(() => {
    fetchData();
    const params = new URLSearchParams(location.search);
    const editId = params.get('edit');
    if (editId) loadInquiryForEdit(editId);
    const createForPurchase = params.get('createForPurchase');
    if (createForPurchase === 'true') { setShowForm(true); setCreateForPurchaseMode(true); }
    const handleClickOutside = () => schliesseAlleListen();
    document.addEventListener('click', handleClickOutside);
    return () => document.removeEventListener('click', handleClickOutside);
  }, [location.search]);

  // ─── Data Loading ─────────────────────────────────────────────

  const fetchData = async () => {
    try {
      const [inquiriesRes, suppliersRes, foldersRes, settingsRes, rulesRes, templatesRes] = await Promise.all([
        apiClient.get('/sales-inquiries'),
        apiClient.get('/suppliers'),
        apiClient.get('/sales-folders'),
        apiClient.get('/product-settings').catch(ladefehler(toast, 'Produkteinstellungen', { data: null })),
        apiClient.get('/business-rules/forms').catch(() => ({ data: null })),
        apiClient.get('/product-templates').catch(() => ({ data: [] }))
      ]);
      setInquiries(inquiriesRes.data);
      meldeUnlesbare(inquiriesRes, toast, 'Anfrage(n)');
      setSuppliers(suppliersRes.data);
      setFolders(foldersRes.data); setProductSettings(settingsRes.data);
      setProductTemplates(templatesRes.data || []);
      if (rulesRes.data?.weight_calculation) setWeightRules(rulesRes.data.weight_calculation);
    } catch (error) { console.error('Error loading data:', error); }
    finally { setLoading(false); }
  };

  // Lookup: active template for a given article_id (from loaded list)
  const templateForArticle = (articleId) => {
    if (!articleId) return null;
    return productTemplates.find(
      (t) => t.is_active && t.article_id === articleId
    ) || null;
  };

  const loadInquiryForEdit = async (inquiryId) => {
    try {
      const response = await apiClient.get(`/sales-inquiries/${inquiryId}`);
      const inquiry = response.data;
      setEditingInquiryId(inquiryId);
      setSelectedCustomer(inquiry.customer_id);
      setSelectedFolderForNewInquiry(inquiry.folder_id || '');
      const transformedItems = (inquiry.items || []).map(item => ({
        ...item,
        // Ein Positionspreis, der dem Preis einer RPT-Angabe gleicht, ist
        // der alte Spiegel des Einkaufspreises (bis 2026-11-25) - weg damit,
        // sonst bliebe er nach einer Korrektur der RPT-Angabe als VK stehen.
        price_per_1000: ohneEkPreis(item.price_per_1000, item) || '',
        rpt_infos: item.rpt_infos && item.rpt_infos.length > 0
          ? item.rpt_infos.map(rpt => ({
              id: rpt.id || Date.now().toString() + Math.random(),
              order_number: rpt.order_number || '', date: rpt.date ? rpt.date.split('T')[0] : '',
              quantity: rpt.quantity || '', price_per_1000: rpt.price_per_1000 || '',
              supplier_id: rpt.supplier_id || '', supplier_name: rpt.supplier_name || ''
            }))
          : []
      }));
      setPositions(transformedItems.length > 0 ? transformedItems : [createEmptyPosition(1)]);
      setNotes(inquiry.notes || '');
      setInternalNotes(inquiry.internal_notes || '');
      setCustomerReference(inquiry.customer_reference || '');
      setShowForm(true);
      if (inquiry.customer_name) setCustomerSearchTerm(inquiry.customer_name);
      else { const customer = customers.find(c => c.id === inquiry.customer_id); if (customer) setCustomerSearchTerm(kundenName(customer)); }
      const searchTermsObj = {};
      (inquiry.items || []).forEach((item, index) => { if (item.article_name) searchTermsObj[index] = item.article_name; });
      setArticleSearchTerms(searchTermsObj);
      toast({ title: "Bearbeitungs-Modus", description: `Anfrage ${inquiry.inquiry_number} wird bearbeitet` });
    } catch {
      toast({ title: "Fehler", description: "Anfrage konnte nicht geladen werden", variant: "destructive" });
    }
  };

  // ─── Folder Operations ────────────────────────────────────────

  const createFolder = async () => {
    if (!folderName.trim()) {
      toast({ title: "Name fehlt", description: "Bitte einen Ordner-Namen eingeben", variant: "destructive" });
      return;
    }
    try {
      await apiClient.post('/sales-folders', { name: folderName, color: folderColor, is_public: folderIsPublic });
      toast({ title: "Erfolg", description: "Ordner erfolgreich erstellt" });
      setFolderName(''); setFolderColor('#3B82F6'); setFolderIsPublic(false); setShowFolderModal(false); fetchData();
    } catch { toast({ title: "Fehler", description: "Ordner konnte nicht erstellt werden", variant: "destructive" }); }
  };

  const deleteFolder = async (folderId) => {
    if (!(await confirm('Ordner wirklich löschen?'))) return;
    try { await apiClient.delete(`/sales-folders/${folderId}`); toast({ title: "Erfolg", description: "Ordner erfolgreich gelöscht" }); fetchData(); }
    catch { toast({ title: "Fehler", description: "Ordner konnte nicht gelöscht werden", variant: "destructive" }); }
  };

  const assignToFolder = async (inquiryId, folderId) => {
    // Nur das eine Feld (AUDIT.md #38). Vorher ging das komplette, lokal
    // zwischengespeicherte Objekt als PUT zurueck: hatte ein Kollege die
    // Anfrage inzwischen geaendert, ueberschrieb der Ordner-Klick seine
    // Positionen mit dem alten Stand - und der leere `catch` verschwieg es.
    try {
      await apiClient.patch(`/sales-inquiries/${inquiryId}/folder`, { folder_id: folderId });
      fetchData();
    } catch (e) {
      console.error('Ordner-Zuweisung fehlgeschlagen:', e);
      toast({ title: "Fehler", description: e.response?.data?.detail || "Ordner konnte nicht zugewiesen werden", variant: "destructive" });
    }
  };

  // ─── Position Operations ──────────────────────────────────────

  const addPosition = () => setPositions([...positions, createEmptyPosition(positions.length + 1)]);

  const duplicatePositionForDimensions = (index) => {
    const source = positions[index];
    const groupId = source.group_id || `grp_${Date.now()}`;
    const updated = [...positions];
    if (!updated[index].group_id) updated[index] = { ...updated[index], group_id: groupId };
    const newPos = JSON.parse(JSON.stringify(updated[index]));
    newPos.position_number = positions.length + 1;
    newPos.group_id = groupId;
    newPos.width = ''; newPos.length = ''; newPos.bottom_width = ''; newPos.bottom_fold = '';
    newPos.header_size = ''; newPos.side_pocket = ''; newPos.folds = ''; newPos.flap = '';
    newPos.weight_per_1000 = ''; newPos.staffed_prices = []; newPos.rpt_infos = [];
    updated.push(newPos);
    setPositions(updated);
    setArticleSearchTerms(prev => ({ ...prev, [updated.length - 1]: articleSearchTerms[index] || '' }));
    setVariantSearchTerms(prev => ({ ...prev, [updated.length - 1]: variantSearchTerms[index] || '' }));
  };

  const removePosition = (index) => {
    if (positions.length > 1) {
      const updated = positions.filter((_, i) => i !== index);
      updated.forEach((pos, i) => { pos.position_number = i + 1; });
      setPositions(updated);
    }
  };

  const updatePosition = (index, field, value) => {
    const updated = [...positions];
    updated[index] = { ...updated[index], [field]: value };
    if (field === 'article_id' && value) {
      const article = articles.find(a => a.id === value);
      if (article) { updated[index].article_name = article.name; updated[index].variant_id = ''; updated[index].variant_number = ''; }
    }
    if (field === 'variant_id' && value) {
      const article = articles.find(a => a.id === updated[index].article_id);
      const variant = article?.variants?.find(v => v.id === value);
      if (variant) {
        Object.assign(updated[index], {
          variant_number: variant.name, material: variant.material || null, material_thickness: variant.material_thickness || null,
          print_sides: variant.print_sides || null,
          color_count: variant.color_count || null,
          width: variant.width || null, length: variant.length || null,
          weight_per_1000: variant.weight_per_1000 || null, bottom_width: variant.bottom_width || null,
          bottom_fold: variant.bottom_fold || null, header_size: variant.header_size || null,
          side_pocket: variant.side_pocket || null, folds: variant.folds || null, flap: variant.flap || null,
          price_per_1000: variant.unit_price || null
        });
      }
    }
    const weightFields = ['material', 'material_thickness', 'width', 'length', 'side_pocket', 'folds', 'header_size', 'bottom_fold', 'flap', 'bottom_width', 'compound_materials'];
    if (weightFields.includes(field) || field === 'variant_id') {
      const calcWeight = calculateWeight(updated[index], updated[index].article_name || '', weightRules, productSettings);
      if (calcWeight !== null) updated[index].weight_per_1000 = calcWeight;
    }
    setPositions(updated);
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

  // ─── RPT-Info Operations ──────────────────────────────────────

  const addRptInfo = (positionIndex) => {
    const updated = [...positions];
    if (!updated[positionIndex].rpt_infos) updated[positionIndex].rpt_infos = [];
    updated[positionIndex].rpt_infos.push({
      id: Date.now().toString(), order_number: '', date: new Date().toISOString().split('T')[0],
      quantity: '', price_per_1000: '', supplier_id: '', supplier_name: ''
    });
    setPositions(updated);
  };

  const updateRptInfo = (positionIndex, rptIndex, field, value) => {
    const updated = [...positions];
    if (!updated[positionIndex].rpt_infos) return;
    updated[positionIndex].rpt_infos[rptIndex] = { ...updated[positionIndex].rpt_infos[rptIndex], [field]: value };
    if (rptIndex === 0) {
      if (field === 'order_number') updated[positionIndex].order_number = value;
      if (field === 'date') updated[positionIndex].date = value;
      if (field === 'quantity') updated[positionIndex].quantity = value;
      // Der Preis bleibt in der RPT-Angabe: er ist ein Einkaufspreis und
      // wurde bis 2026-11-25 hier zum Positionspreis - daraus machten
      // Angebot und Einkaufsanfrage den VK (CLAUDE.md §5.5g).
      if (field === 'supplier_id') updated[positionIndex].supplier_id = value;
      if (field === 'supplier_name') updated[positionIndex].supplier_name = value;
    }
    setPositions(updated);
  };

  const removeRptInfo = (positionIndex, rptIndex) => {
    const updated = [...positions];
    if (!updated[positionIndex].rpt_infos) return;
    updated[positionIndex].rpt_infos = updated[positionIndex].rpt_infos.filter((_, i) => i !== rptIndex);
    setPositions(updated);
  };

  // ─── Purchase Order Import ────────────────────────────────────

  const searchPurchaseOrders = async (searchValue) => {
    setPoSearchTerm(searchValue);
    if (searchValue.length < 2) { setPoSearchResults([]); setShowPoSearchDropdown(false); return; }
    setLoadingPoSearch(true);
    try {
      const response = await apiClient.get(`/purchase-orders/search/by-number?q=${encodeURIComponent(searchValue)}`);
      setPoSearchResults(response.data); setShowPoSearchDropdown(true);
    } catch { setPoSearchResults([]); } finally { setLoadingPoSearch(false); }
  };

  const selectPurchaseOrderForImport = async (poSummary) => {
    setShowPoSearchDropdown(false); setPoSearchTerm(poSummary.order_number);
    try {
      const response = await apiClient.get(`/purchase-orders/${poSummary.id}`);
      const fullOrder = response.data;
      if (fullOrder.items?.length > 0) {
        setSelectedPurchaseOrder(fullOrder); setSelectedPoItems(fullOrder.items.map((_, idx) => idx));
        // Anhänge standardmäßig mit übernehmen — abwählbar je Position.
        const preselected = {};
        fullOrder.items.forEach((item, idx) => { if (item.attachments?.length > 0) preselected[idx] = true; });
        setPoAttachmentSelection(preselected);
        setShowPoImportModal(true);
        ladePoArtikelnummern(fullOrder.items);
      } else { toast({ title: "Keine Positionen", description: "Diese Bestellung enthält keine Positionen zum Importieren.", variant: "destructive" }); }
    } catch { toast({ title: "Fehler", description: "Bestellung konnte nicht geladen werden.", variant: "destructive" }); }
  };

  /**
   * Die Artikelnummern der Bestellpositionen für den Import-Dialog: je
   * `variant_id` ein `ladeArtikel`, parallel und entdoppelt. Ein gelöschter
   * Artikel (404) bleibt ohne Nummer; ein anderer Fehler wird einmal gemeldet.
   */
  const ladePoArtikelnummern = async (items) => {
    const lauf = ++poArtikelnummernLauf.current;
    setPoArtikelnummern({});
    const ids = [...new Set((items || []).map((i) => i.variant_id).filter(Boolean))];
    if (ids.length === 0) return;
    const ergebnisse = await Promise.allSettled(ids.map((id) => ladeArtikel(apiClient, id)));
    if (lauf !== poArtikelnummernLauf.current) return;
    const nummern = {};
    const fehler = ergebnisse.find((e) => e.status === 'rejected');
    ergebnisse.forEach((e, i) => {
      const nummer = e.status === 'fulfilled' ? e.value?.variant?.article_number_7 : null;
      if (nummer) nummern[ids[i]] = nummer;
    });
    if (fehler) ladefehler(toast, 'Artikelnummern der Bestellung')(fehler.reason);
    setPoArtikelnummern(nummern);
  };

  const togglePoItemSelection = (itemIndex) => setSelectedPoItems(prev => prev.includes(itemIndex) ? prev.filter(i => i !== itemIndex) : [...prev, itemIndex]);

  const togglePoAttachmentSelection = (itemIndex) =>
    setPoAttachmentSelection(prev => ({ ...prev, [itemIndex]: !prev[itemIndex] }));

  /**
   * Anhänge einer Bestellposition als Referenzen für die Anfrage aufbereiten.
   *
   * Gehört die Bestellung einem anderen Kunden, wird die Datei serverseitig auch
   * beim Zielkunden hinterlegt (`/customer-files/{id}/copy`, dedupliziert über
   * den Inhalts-Hash). Ohne das hinge die Datei zwar an der Position, wäre aber
   * in den Drucksachen des neuen Kunden unsichtbar.
   */
  const buildImportedAttachments = async (poItem, sourceCustomerId, targetCustomerId) => {
    const source = poItem.attachments || [];
    if (source.length === 0 || !targetCustomerId) return [];
    const sameCustomer = sourceCustomerId === targetCustomerId;
    const result = [];
    for (const att of source) {
      if (!att.file_id) continue; // Legacy-Inline-Anhang: nicht referenzierbar
      let fileId = att.file_id;
      let displayName = att.display_name;
      if (!sameCustomer) {
        try {
          const { data } = await apiClient.post(`/customer-files/${att.file_id}/copy`,
            { customer_id: targetCustomerId });
          fileId = data.id; displayName = data.display_name;
        } catch {
          continue; // einzelne Datei überspringen statt den Import abzubrechen
        }
      }
      result.push({
        id: crypto.randomUUID(), file_id: fileId, display_name: displayName,
        filename: att.filename, file_type: att.file_type, file_size: att.file_size,
      });
    }
    return result;
  };

  const importSelectedPoItems = async () => {
    if (!selectedPurchaseOrder || selectedPoItems.length === 0) { toast({ title: "Keine Auswahl", description: "Bitte wählen Sie mindestens eine Position aus.", variant: "destructive" }); return; }
    if (poImporting) return;
    setPoImporting(true);
    try {
    let updatedPositions = poImportMode === 'replace' ? [] : (positions.length === 1 && !positions[0].article_id ? [] : [...positions]);
    let addedCount = 0, mergedCount = 0, attachmentCount = 0;
    const sortedIndexes = [...selectedPoItems].sort((a, b) => a - b);
    for (const itemIndex of sortedIndexes) {
      const poItem = selectedPurchaseOrder.items[itemIndex];

      // Anhänge nur übernehmen, wenn die Position dafür angehakt ist.
      const wantsAttachments = Boolean(poAttachmentSelection[itemIndex]) && poItem.attachments?.length > 0;
      const importedAttachments = wantsAttachments
        ? await buildImportedAttachments(
            poItem,
            poItem.source_customer_id || selectedPurchaseOrder.customer_id,
            selectedCustomer,
          )
        : [];
      attachmentCount += importedAttachments.length;

      const poDate = poItem.date || selectedPurchaseOrder.created_at ? new Date(poItem.date || selectedPurchaseOrder.created_at).toISOString().split('T')[0] : new Date().toISOString().split('T')[0];
      const newRptInfo = {
        id: Date.now().toString() + Math.random().toString(36).substr(2, 9),
        order_number: selectedPurchaseOrder.order_number, date: poDate,
        // Nur der EK der alten Bestellung, nie ihr VK (`rptPreisAusBestellung`).
        quantity: poItem.quantity || '', price_per_1000: rptPreisAusBestellung(poItem),
        supplier_id: poItem.supplier_id || '', supplier_name: poItem.supplier_name || ''
      };
      const existingPositionIndex = findDuplicatePosition(updatedPositions, poItem);
      if (existingPositionIndex !== -1) {
        const target = updatedPositions[existingPositionIndex];
        if (!target.rpt_infos) target.rpt_infos = [];
        target.rpt_infos.push(newRptInfo); mergedCount++;
        // Anhänge an die bestehende Position anhängen, ohne dieselbe Datei doppelt.
        if (importedAttachments.length > 0) {
          const known = new Set((target.attachments || []).map(a => a.file_id));
          target.attachments = [
            ...(target.attachments || []),
            ...importedAttachments.filter(a => !known.has(a.file_id)),
          ];
        }
      } else {
        updatedPositions.push({
          position_number: updatedPositions.length + 1, rpt_infos: [newRptInfo],
          order_number: selectedPurchaseOrder.order_number, date: poDate,
          // Kein Positionspreis aus der alten Bestellung: ihr EK steht in der
          // RPT-Angabe, ihr VK galt für einen früheren Auftrag (seit 2026-11-25).
          quantity: poItem.quantity || '', price_per_1000: '',
          article_id: poItem.article_id || '', article_name: poItem.article_name || '',
          variant_id: poItem.variant_id || '', variant_number: poItem.variant_number || '',
          supplier_id: poItem.supplier_id || '', supplier_name: poItem.supplier_name || '',
          material: poItem.material || '', material_thickness: poItem.material_thickness || '',
          material_alternatives: poItem.material_alternatives || [],
          // Gehören zur Spezifikation und zum Fingerprint (§5.2) - fehlten sie,
          // verlor die Position beim Import ihren Verbund, ihre Optik und ihr Motiv.
          compound_materials: (poItem.compound_materials || []).map((cm) => ({ ...cm })),
          material_look: poItem.material_look || '', print_motif: poItem.print_motif || '',
          print_sides: poItem.print_sides || 'none', color_count: poItem.color_count || '0',
          width: poItem.width || '', length: poItem.length || '', weight_per_1000: poItem.weight_per_1000 || '',
          bottom_width: poItem.bottom_width || '', bottom_fold: poItem.bottom_fold || '',
          header_size: poItem.header_size || '', side_pocket: poItem.side_pocket || '',
          folds: poItem.folds || '', flap: poItem.flap || '',
          // Produkt-Template übernehmen, damit Template-Inhalte beim Import erhalten bleiben.
          template_id: poItem.template_id || null,
          template_version: poItem.template_version || null,
          template_values: poItem.template_values || {},
          staffed_prices: poItem.staffed_prices || [], attachments: importedAttachments,
          total_price: poItem.total_price || ''
        });
        addedCount++;
      }
    }
    setPositions(updatedPositions);
    const newSearchTerms = {}, newVariantTerms = {};
    updatedPositions.forEach((pos, idx) => { if (pos.article_name) newSearchTerms[idx] = pos.article_name; if (pos.variant_number) newVariantTerms[idx] = pos.variant_number; });
    setArticleSearchTerms(newSearchTerms); setVariantSearchTerms(newVariantTerms);
    let message = addedCount > 0 && mergedCount > 0 ? `${addedCount} neue Position(en) erstellt, ${mergedCount} RPT-Info(s) zu bestehenden Positionen hinzugefügt.`
      : addedCount > 0 ? `${addedCount} Position(en) aus Bestellung ${selectedPurchaseOrder.order_number} importiert.`
      : mergedCount > 0 ? `${mergedCount} RPT-Info(s) zu bestehenden Positionen mit gleichen Eigenschaften hinzugefügt.` : '';
    if (attachmentCount > 0) {
      message += ` ${attachmentCount} Anhang/Anhänge übernommen.`;
    }
    toast({ title: "Import erfolgreich", description: message });
    setShowPoImportModal(false); setSelectedPurchaseOrder(null); setSelectedPoItems([]);
    setPoAttachmentSelection({}); setPoSearchTerm(''); setPoImportMode('replace');
    } finally {
      setPoImporting(false);
    }
  };

  // ─── Anhänge ──────────────────────────────────────────────────
  // Upload und Anzeigename liegen in `shared/AttachmentUploader`; hier wird nur
  // noch das fertige Referenz-Array in die Position übernommen.

  const setAttachments = (positionIndex, next) => {
    setPositions(prev => prev.map((pos, i) => (
      i === positionIndex ? { ...pos, attachments: next } : pos
    )));
  };

  // ─── Form Submit ──────────────────────────────────────────────

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!selectedCustomer) {
      toast({ title: "Kunde fehlt", description: "Bitte einen Kunden auswählen", variant: "destructive" });
      return;
    }
    const validPositions = positions.filter(pos => pos.article_id);
    if (validPositions.length === 0) {
      toast({ title: "Keine Position", description: "Bitte mindestens ein Produkt auswählen", variant: "destructive" });
      return;
    }
    try {
      const inquiryData = {
        customer_id: selectedCustomer,
        items: validPositions.map(pos => {
          const firstRpt = pos.rpt_infos?.[0] || {};
          return {
            position_number: pos.position_number,
            order_number: firstRpt.order_number || pos.order_number || null,
            date: firstRpt.date || pos.date || null,
            quantity: parseInt(pos.staffed_prices?.[0]?.quantity) || parseInt(firstRpt.quantity || pos.quantity) || 0,
            // Nur der Positionspreis, nie der der RPT-Angabe: der ist ein
            // Einkaufspreis und bleibt in `rpt_infos` (seit 2026-11-25).
            price_per_1000: parseFloat(pos.price_per_1000) || 0,
            rpt_infos: (pos.rpt_infos || []).map(rpt => ({ order_number: rpt.order_number || null, date: rpt.date || null, quantity: parseInt(rpt.quantity) || 0, price_per_1000: parseFloat(rpt.price_per_1000) || 0, supplier_id: rpt.supplier_id || null, supplier_name: rpt.supplier_name || null })),
            article_id: pos.article_id, article_name: pos.article_name || '',
            variant_id: pos.variant_id || null, variant_number: pos.variant_number || null,
            supplier_id: firstRpt.supplier_id || pos.supplier_id || null, supplier_name: firstRpt.supplier_name || pos.supplier_name || null,
            // Kern-Spezifikation (statisch)
            material: pos.material || null,
            material_thickness: pos.material_thickness ? parseFloat(pos.material_thickness) : null,
            material_look: pos.material_look || null,
            material_alternatives: (pos.material_alternatives || []).map(alt => ({
              material: alt.material || null,
              material_thickness: alt.material_thickness ? parseFloat(alt.material_thickness) : null,
              material_look: alt.material_look || null,
              compound_materials: (alt.compound_materials || []).filter(cm => cm.material).map(cm => ({ material: cm.material, thickness: cm.thickness ? parseFloat(cm.thickness) : null })),
            })),
            print_sides: pos.print_sides || null,
            color_count: pos.color_count || null,
            print_motif: pos.print_motif || null,
            print_alternatives: (pos.print_alternatives || []).map(alt => ({
              print_sides: alt.print_sides || null,
              color_count: alt.color_count || null,
              print_motif: alt.print_motif || null,
            })),
            width: pos.width ? parseFloat(pos.width) : null,
            length: pos.length ? parseFloat(pos.length) : null,
            weight_per_1000: pos.weight_per_1000 ? parseFloat(pos.weight_per_1000) : null,
            bottom_width: pos.bottom_width ? parseFloat(pos.bottom_width) : null,
            bottom_fold: pos.bottom_fold ? parseFloat(pos.bottom_fold) : null,
            header_size: pos.header_size ? parseFloat(pos.header_size) : null,
            side_pocket: pos.side_pocket ? parseFloat(pos.side_pocket) : null,
            folds: pos.folds ? parseFloat(pos.folds) : null,
            flap: pos.flap ? parseFloat(pos.flap) : null,
            compound_materials: (pos.compound_materials || []).map(cm => ({ material: cm.material || null, thickness: parseFloat(cm.thickness) || null })).filter(cm => cm.material && cm.thickness),
            total_price: pos.total_price ? parseFloat(pos.total_price) : null,
            staffed_prices: pos.staffed_prices.map(sp => ({ quantity: parseInt(sp.quantity) || 0 })).filter(sp => sp.quantity > 0),
            group_id: pos.group_id || null,
            // Anhänge unverändert durchreichen. Eine Feldliste hatte hier
            // `file_id`/`display_name` verschluckt (Altlast aus der Base64-Zeit):
            // die Datei landete in der Ablage, die Position trug aber nur noch
            // eine tote Hülle — nicht herunterladbar und ohne Beleg-Zuordnung
            // in den Drucksachen.
            attachments: pos.attachments || [],
            // Dynamic Product Template
            template_id: pos.template_id || null,
            template_version: pos.template_version || null,
            template_values: pos.template_values || {},
          };
        }),
        notes: notes || null, internal_notes: internalNotes || null,
        // Leer heißt beim Bearbeiten: entfernen. Der Server macht aus "" None.
        customer_reference: customerReference.trim() || null,
        folder_id: selectedFolderForNewInquiry || null, status: 'draft'
      };

      let response;
      if (editingInquiryId) {
        response = await apiClient.put(`/sales-inquiries/${editingInquiryId}`, inquiryData);
        toast({ title: "Erfolg", description: `Verkaufsanfrage ${response.data.inquiry_number} erfolgreich aktualisiert` });
        // Auf die bearbeitete Anfrage (seit 2026-11-26). Vorher lief danach
        // noch `resetForm()`, das auf die Liste navigierte - die zweite
        // Navigation gewann. Die Detailseite laedt beim Betreten neu.
        formularLeeren();
        navigate(`/sales/inquiries/${editingInquiryId}`);
        return;
      }
      response = await apiClient.post('/sales-inquiries', inquiryData);
      if (createForPurchaseMode) {
        try {
          const convertResponse = await apiClient.post(`/sales-inquiries/${response.data.id}/convert-to-purchase`);
          toast({ title: "Erfolg", description: `Einkaufsanfrage ${convertResponse.data.purchase_inquiry_number} erfolgreich erstellt` });
          setCreateForPurchaseMode(false); navigate(`/purchase/inquiries/${convertResponse.data.id}`); return;
        } catch {
          // Die Anfrage gibt es - also auf sie, mit einer Meldung (vorher
          // fiel das auf die Liste durch).
          toast({ title: "Warnung", description: `Verkaufsanfrage ${response.data.inquiry_number} erstellt, aber die Umwandlung in eine Einkaufsanfrage ist fehlgeschlagen`, variant: "destructive" });
          formularLeeren();
          navigate(`/sales/inquiries/${response.data.id}`);
          return;
        }
      }
      toast({ title: "Erfolg", description: `Verkaufsanfrage ${response.data.inquiry_number} erfolgreich erstellt` });
      navigate(`/sales/inquiries/${response.data.id}`);
    } catch (error) {
      let errorMessage = "Anfrage konnte nicht erstellt werden";
      if (error.response?.data?.detail) {
        const d = error.response.data.detail;
        if (typeof d === 'string') errorMessage = d;
        else if (Array.isArray(d)) errorMessage = d.map(e => e.msg || e).join(', ');
        else errorMessage = JSON.stringify(d);
      } else if (error.message) errorMessage = error.message;
      toast({ title: "Fehler", description: errorMessage, variant: "destructive" });
    }
  };

  // Formular leeren, ohne wegzunavigieren - das Speichern navigiert selbst.
  const formularLeeren = () => {
    setShowForm(false); setSelectedCustomer(''); setCustomerSearchTerm('');
    setSelectedFolderForNewInquiry(''); setPositions([createEmptyPosition(1)]);
    setNotes(''); setInternalNotes(''); setCustomerReference('');
    setEditingInquiryId(null); setCreateForPurchaseMode(false);
  };

  // „Abbrechen“: Formular leeren und zurück auf die Liste.
  const resetForm = () => {
    formularLeeren();
    navigate('/sales/inquiries');
  };

  // ─── Customer Search ──────────────────────────────────────────

  const getFilteredCustomers = () => {
    const auswahl = waehlbareKunden(customers, selectedCustomer);
    // Name, Nummer, Ort und PLZ (`kundeTrifft`); ein Feld `email` hatte die
    // Liste nie.
    return auswahl.filter(c => kundeTrifft(c, customerSearchTerm));
  };

  const selectCustomer = (customer) => {
    setSelectedCustomer(customer.id);
    setCustomerSearchTerm(kundenName(customer));
    setShowCustomerDropdown(false);
  };

  // Öffnet den Dialog (`shared/InteressentSchnellanlage`); angelegt wird dort.
  const quickCreateCustomer = () => {
    setShowCustomerDropdown(false);
    setSchnellanlageOffen(true);
  };

  const interessentAngelegt = (newCustomer) => {
    kundeAufnehmen(newCustomer);
    setSelectedCustomer(newCustomer.id);
    setCustomerSearchTerm(newCustomer.company);
    setSchnellanlageOffen(false);
  };

  return {
    // Data
    inquiries, customers, articles, mitArtikeln, laedtArtikel, suppliers, folders, users, loading,
    productSettings, weightRules, productTemplates, templateForArticle,
    // UI state
    showForm, setShowForm,
    folderName, setFolderName, folderColor, setFolderColor,
    folderIsPublic, setFolderIsPublic,
    showFolderModal, setShowFolderModal, selectedFolder, setSelectedFolder,
    searchTerm, setSearchTerm, statusFilter, setStatusFilter,
    creatorFilters, setCreatorFilters,
    // Form state
    selectedCustomer, selectedFolderForNewInquiry, setSelectedFolderForNewInquiry,
    positions, notes, setNotes, internalNotes, setInternalNotes, editingInquiryId, createForPurchaseMode,
    customerReference, setCustomerReference,
    schnellanlageOffen, setSchnellanlageOffen, interessentAngelegt,
    articleSearchTerms, setArticleSearchTerms, variantSearchTerms, setVariantSearchTerms,
    showArticleDropdown, setShowArticleDropdown, showVariantDropdown, setShowVariantDropdown,
    customerSearchTerm, setCustomerSearchTerm, showCustomerDropdown, setShowCustomerDropdown,
    schliesseAlleListen,
    // PO import
    poSearchTerm, poSearchResults, showPoSearchDropdown, loadingPoSearch, showPoImportModal,
    selectedPurchaseOrder, selectedPoItems, poImportMode, setPoImportMode,
    poAttachmentSelection, togglePoAttachmentSelection, poImporting, poArtikelnummern,
    setShowPoSearchDropdown, setSelectedPoItems,
    // Actions
    createFolder, deleteFolder, assignToFolder,
    addPosition, removePosition, updatePosition, updatePositionFields, duplicatePositionForDimensions,
    addRptInfo, updateRptInfo, removeRptInfo,
    searchPurchaseOrders, selectPurchaseOrderForImport, togglePoItemSelection, importSelectedPoItems,
    setAttachments,
    handleSubmit, resetForm,
    getFilteredCustomers, selectCustomer, quickCreateCustomer,
    navigate,
    // für den Anhang-Upload in den Positionen
    apiClient, toast
  };
}
