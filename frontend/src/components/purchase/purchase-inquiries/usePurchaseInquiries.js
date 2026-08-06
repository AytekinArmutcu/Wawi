import { useState, useEffect, useRef } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';

import { useConfirm } from '../../../hooks/useConfirm';
import { getDefaultCreatorFilters, matchesCreatorFilter } from '../../shared/CreatorFilter';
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
    staffed_prices: [], attachments: [], total_price: '',
    template_id: null, template_version: null, template_values: {}
  };
}

export default function usePurchaseInquiries({ apiClient, toast }) {
  const navigate = useNavigate();
  const confirm = useConfirm();
  const location = useLocation();
  const fileInputRef = useRef(null);

  const [inquiries, setInquiries] = useState([]);
  const [customers, setCustomers] = useState([]);
  const [articles, setArticles] = useState([]);
  const [suppliers, setSuppliers] = useState([]);
  const [folders, setFolders] = useState([]);
  const [users, setUsers] = useState([]);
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
  const [creatorFilters, setCreatorFilters] = useState(getDefaultCreatorFilters);

  // Form
  const [selectedCustomer, setSelectedCustomer] = useState('');
  const [selectedFolderForNewInquiry, setSelectedFolderForNewInquiry] = useState('');
  const [positions, setPositions] = useState([createEmptyPosition(1)]);
  const [notes, setNotes] = useState('');
  const [uploadingFile, setUploadingFile] = useState(false);
  const [editingInquiryId, setEditingInquiryId] = useState(null);

  // Article search
  const [articleSearchTerms, setArticleSearchTerms] = useState({});
  const [variantSearchTerms, setVariantSearchTerms] = useState({});
  const [showArticleDropdown, setShowArticleDropdown] = useState({});
  const [showVariantDropdown, setShowVariantDropdown] = useState({});

  useEffect(() => {
    fetchData();
    const params = new URLSearchParams(location.search);
    const editId = params.get('edit');
    if (editId) loadInquiryForEdit(editId);
    const handleClickOutside = () => { setShowArticleDropdown({}); setShowVariantDropdown({}); };
    document.addEventListener('click', handleClickOutside);
    return () => document.removeEventListener('click', handleClickOutside);
  }, [location.search]);

  const fetchData = async () => {
    try {
      const [inquiriesRes, customersRes, articlesRes, suppliersRes, foldersRes, settingsRes, usersRes, templatesRes] = await Promise.all([
        apiClient.get('/purchase-inquiries'), apiClient.get('/customers'),
        apiClient.get('/articles'), apiClient.get('/suppliers'),
        apiClient.get('/purchase-folders'), apiClient.get('/product-settings'),
        apiClient.get('/users').catch(() => ({ data: [] })),
        apiClient.get('/product-templates').catch(() => ({ data: [] }))
      ]);
      setInquiries(inquiriesRes.data); setCustomers(customersRes.data);
      setArticles(articlesRes.data); setSuppliers(suppliersRes.data);
      setFolders(foldersRes.data); setProductSettings(settingsRes.data);
      setUsers(usersRes.data);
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
      const loaded = inquiry.items.map((item, i) => ({
        ...createEmptyPosition(i + 1), ...item, position_number: item.position_number || i + 1
      }));
      setPositions(loaded.length > 0 ? loaded : [createEmptyPosition(1)]);
      setShowForm(true);
    } catch {
      toast({ title: 'Fehler', description: 'Anfrage konnte nicht geladen werden', variant: 'destructive' });
    }
  };

  // Folder CRUD
  const createFolder = async () => {
    if (!folderName.trim()) { alert('Bitte geben Sie einen Ordner-Namen ein'); return; }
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
    try { await apiClient.put(`/purchase-inquiries/${inquiryId}`, { folder_id: folderId }); fetchData(); } catch {}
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
  const updatePosition = (index, field, value) => {
    const updated = [...positions];
    updated[index] = { ...updated[index], [field]: value };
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

  const handleFileUpload = async (e, positionIndex) => {
    const files = Array.from(e.target.files);
    if (files.length === 0) return;
    setUploadingFile(true);
    try {
      const newAttachments = [];
      for (const file of files) {
        const reader = new FileReader();
        const fileData = await new Promise((resolve, reject) => {
          reader.onload = () => resolve(reader.result.split(',')[1]);
          reader.onerror = reject; reader.readAsDataURL(file);
        });
        newAttachments.push({ id: Date.now().toString() + Math.random().toString(36).substr(2, 9), filename: file.name, file_type: file.type, file_size: file.size, file_data: fileData });
      }
      const updated = [...positions];
      updated[positionIndex] = { ...updated[positionIndex], attachments: [...(updated[positionIndex].attachments || []), ...newAttachments] };
      setPositions(updated);
      toast({ title: 'Erfolg', description: `${files.length} Datei(en) hochgeladen` });
    } catch { toast({ title: 'Fehler', description: 'Dateien konnten nicht hochgeladen werden', variant: 'destructive' }); }
    finally { setUploadingFile(false); if (fileInputRef.current) fileInputRef.current.value = ''; }
  };

  const removeAttachment = (positionIndex, attachmentIndex) => {
    const updated = [...positions];
    updated[positionIndex].attachments = updated[positionIndex].attachments.filter((_, i) => i !== attachmentIndex);
    setPositions(updated);
  };

  const saveInquiry = async () => {
    if (!selectedCustomer) { toast({ title: 'Fehler', description: 'Bitte Kunde auswählen', variant: 'destructive' }); return; }
    const customer = customers.find(c => c.id === selectedCustomer);
    const items = positions.filter(p => p.article_id || p.quantity).map(p => ({
      ...p, quantity: parseInt(p.quantity) || 0,
      sales_price_per_1000: parseFloat(p.sales_price_per_1000) || 0,
      purchase_price_per_1000: parseFloat(p.purchase_price_per_1000) || null,
      material_thickness: parseFloat(p.material_thickness) || null,
      width: parseFloat(p.width) || null, length: parseFloat(p.length) || null,
      weight_per_1000: parseFloat(p.weight_per_1000) || null,
      bottom_width: parseFloat(p.bottom_width) || null, bottom_fold: parseFloat(p.bottom_fold) || null,
      header_size: parseFloat(p.header_size) || null, side_pocket: parseFloat(p.side_pocket) || null,
      folds: parseFloat(p.folds) || null, flap: parseFloat(p.flap) || null,
      color_count: parseInt(p.color_count) || 0
    }));
    const data = { customer_id: selectedCustomer, customer_name: customer?.name || '', folder_id: selectedFolderForNewInquiry || null, items, notes, status: 'pending' };
    try {
      if (editingInquiryId) { await apiClient.put(`/purchase-inquiries/${editingInquiryId}`, data); toast({ title: 'Erfolg', description: 'Einkaufsanfrage aktualisiert' }); }
      else { await apiClient.post('/purchase-inquiries', data); toast({ title: 'Erfolg', description: 'Einkaufsanfrage erstellt' }); }
      resetForm(); fetchData();
    } catch { toast({ title: 'Fehler', description: 'Anfrage konnte nicht gespeichert werden', variant: 'destructive' }); }
  };

  const resetForm = () => {
    setShowForm(false); setEditingInquiryId(null); setSelectedCustomer('');
    setSelectedFolderForNewInquiry(''); setPositions([createEmptyPosition(1)]);
    setNotes(''); setArticleSearchTerms({}); setVariantSearchTerms({});
    navigate('/purchase/inquiries', { replace: true });
  };

  // Derived
  const filteredInquiries = inquiries.filter(i => {
    const folderMatch = selectedFolder === 'all' ? true : selectedFolder === 'none' ? !i.folder_id : i.folder_id === selectedFolder;
    const searchMatch = !searchTerm || i.inquiry_number?.toLowerCase().includes(searchTerm.toLowerCase()) || i.customer_name?.toLowerCase().includes(searchTerm.toLowerCase()) || i.sales_inquiry_number?.toLowerCase().includes(searchTerm.toLowerCase());
    const statusMatch = statusFilter === 'all' || i.status === statusFilter;
    const creatorMatch = matchesCreatorFilter(creatorFilters, i.created_by);
    return folderMatch && searchMatch && statusMatch && creatorMatch;
  });

  const getUserShortName = (userId) => {
    const user = users.find(u => u.id === userId);
    if (!user) return '–';
    const fn = (user.first_name || '').trim();
    const ln = (user.last_name || '').trim();
    if (fn && ln) return (fn.substring(0, 2) + ln.substring(0, 1)).toUpperCase();
    if (fn) return fn.substring(0, 3).toUpperCase();
    return (user.email || '').split('@')[0].substring(0, 3).toUpperCase();
  };

  return {
    inquiries, customers, articles, suppliers, folders, users, loading,
    showForm, setShowForm, productSettings, productTemplates,
    folderName, setFolderName, folderColor, setFolderColor,
    folderIsPublic, setFolderIsPublic,
    showFolderModal, setShowFolderModal, selectedFolder, setSelectedFolder,
    searchTerm, setSearchTerm, statusFilter, setStatusFilter,
    creatorFilters, setCreatorFilters,
    selectedCustomer, setSelectedCustomer,
    selectedFolderForNewInquiry, setSelectedFolderForNewInquiry,
    positions, notes, setNotes, uploadingFile, editingInquiryId,
    articleSearchTerms, setArticleSearchTerms,
    variantSearchTerms, setVariantSearchTerms,
    showArticleDropdown, setShowArticleDropdown,
    showVariantDropdown, setShowVariantDropdown,
    fileInputRef, filteredInquiries,
    createFolder, deleteFolder, assignToFolder,
    addPosition, removePosition, updatePosition, updatePositionFields,
    selectArticle, selectVariant,
    handleFileUpload, removeAttachment,
    saveInquiry, resetForm, getUserShortName, navigate
  };
}
