import React, { useState, useEffect } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import { FileText, CheckCircle, FolderPlus, Plus, X, Search } from 'lucide-react';
import ViewRunningSheetModal from './quote/ViewRunningSheetModal';
import QuoteFormView from './quote/form/QuoteFormView';
import { CreatorFilter, getDefaultCreatorFilters, matchesCreatorFilter } from '../shared/CreatorFilter';
import { useTableSort, SortableTh, creatorSortName } from '../shared/useTableSort';

import { useConfirm } from '../../hooks/useConfirm';
import { useToast } from '../../hooks/use-toast';
const SalesQuotesPage = ({ apiClient }) => {
  const navigate = useNavigate();
  const location = useLocation();
  const confirm = useConfirm();
  const { toast } = useToast();
  // Neues Angebot direkt anlegen — ohne vorherige Anfrage. `?duplicate=<id>`
  // öffnet dasselbe Formular, vorbefüllt aus einem bestehenden Angebot;
  // `?stock_article=<id>` vorbefüllt aus einer Lagerware (Logistik →
  // Lagerbestand → „Angebot erstellen"). Beide legen erst beim Speichern einen
  // Beleg an, ein Abbruch hinterlässt also keine Lücke im Nummernkreis.
  const [showForm, setShowForm] = useState(false);
  const searchParams = new URLSearchParams(location.search);
  const duplicateFrom = searchParams.get('duplicate');
  const stockArticleId = searchParams.get('stock_article');
  const [quotes, setQuotes] = useState([]);
  const [folders, setFolders] = useState([]);
  const [users, setUsers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [selectedRunningSheet, setSelectedRunningSheet] = useState(null);
  const [showRunningSheetModal, setShowRunningSheetModal] = useState(false);
  
  // Folder state
  const [selectedFolder, setSelectedFolder] = useState('all');
  const [showFolderModal, setShowFolderModal] = useState(false);
  const [folderName, setFolderName] = useState('');
  const [folderColor, setFolderColor] = useState('#3B82F6');
  const [folderIsPublic, setFolderIsPublic] = useState(false);
  
  // Search state
  const [searchTerm, setSearchTerm] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  // Ersteller-Filter (Mehrfachauswahl), Vorbelegung = nur eigene Angebote
  const [creatorFilters, setCreatorFilters] = useState(getDefaultCreatorFilters);

  useEffect(() => {
    fetchData();
  }, []);

  useEffect(() => {
    if (duplicateFrom || stockArticleId) setShowForm(true);
  }, [duplicateFrom, stockArticleId]);

  const fetchData = async () => {
    try {
      const [quotesRes, foldersRes, usersRes] = await Promise.all([
        apiClient.get('/sales-quotes'),
        apiClient.get('/quote-folders'),
        apiClient.get('/users').catch(() => ({ data: [] }))
      ]);
      setQuotes(quotesRes.data);
      setFolders(foldersRes.data);
      setUsers(usersRes.data);
    } catch (error) {
      console.error('Error loading data:', error);
    } finally {
      setLoading(false);
    }
  };

  const createFolder = async () => {
    if (!folderName.trim()) {
      alert('Bitte geben Sie einen Ordner-Namen ein');
      return;
    }
    try {
      await apiClient.post('/quote-folders', {
        name: folderName,
        color: folderColor,
        is_public: folderIsPublic
      });
      setFolderName('');
      setFolderColor('#3B82F6');
      setFolderIsPublic(false);
      setShowFolderModal(false);
      fetchData();
    } catch (error) {
      console.error('Error creating folder:', error);
    }
  };

  const deleteFolder = async (folderId) => {
    if (!(await confirm('Ordner wirklich löschen?'))) return;
    try {
      await apiClient.delete(`/quote-folders/${folderId}`);
      setSelectedFolder('all');
      fetchData();
    } catch (error) {
      console.error('Error deleting folder:', error);
    }
  };

  const assignToFolder = async (quoteId, folderId) => {
    try {
      await apiClient.put(`/sales-quotes/${quoteId}`, {
        folder_id: folderId || null
      });
      fetchData();
    } catch (error) {
      console.error('Error assigning to folder:', error);
    }
  };

  const viewRunningSheet = async (quoteId, e) => {
    e.stopPropagation();
    try {
      const response = await apiClient.get(`/running-sheets/by-quote/${quoteId}`);
      setSelectedRunningSheet(response.data);
      setShowRunningSheetModal(true);
    } catch (error) {
      console.error('Error loading running sheet:', error);
      alert('Kein Laufzettel vorhanden');
    }
  };

  // Filter quotes
  const filteredQuotes = quotes.filter(quote => {
    const searchMatch = !searchTerm || 
      quote.quote_number?.toLowerCase().includes(searchTerm.toLowerCase()) ||
      quote.customer_name?.toLowerCase().includes(searchTerm.toLowerCase());
    
    const folderMatch = selectedFolder === 'all' 
      || (selectedFolder === 'none' && !quote.folder_id)
      || quote.folder_id === selectedFolder;
    
    const statusMatch = statusFilter === 'all' || quote.status === statusFilter;

    const creatorMatch = matchesCreatorFilter(creatorFilters, quote.created_by);

    return searchMatch && folderMatch && statusMatch && creatorMatch;
  });

  // Sortiert wird das, was in der Spalte steht — beim Ordner also sein Name,
  // nicht die ID. Beim Vertreter ist es der Name statt des Kürzels: nach „ABC"
  // sucht niemand, und zwei Kollegen können dasselbe Kürzel tragen.
  const sort = useTableSort(filteredQuotes, {
    quote_number: (q) => q.quote_number,
    customer: (q) => q.customer_name,
    folder: (q) => folders.find((f) => f.id === q.folder_id)?.name,
    positions: (q) => q.items?.length || 0,
    total: (q) => q.total_amount || 0,
    status: (q) => q.status,
    creator: (q) => creatorSortName(users, q.created_by),
    running_sheet: (q) => (q.has_running_sheet ? 0 : 1),
    created: (q) => q.created_at,
  }, 'created', 'desc');

  if (loading) {
    return <div className="flex items-center justify-center h-64"><div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary"></div></div>;
  }

  const getUserShortName = (userId) => {
    const user = users.find(u => u.id === userId);
    if (!user) return '–';
    const fn = (user.first_name || '').trim();
    const ln = (user.last_name || '').trim();
    if (fn && ln) return (fn.substring(0, 2) + ln.substring(0, 1)).toUpperCase();
    if (fn) return fn.substring(0, 3).toUpperCase();
    const prefix = (user.email || '').split('@')[0];
    return prefix.substring(0, 3).toUpperCase();
  };

  if (showForm) {
    return (
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">
            {duplicateFrom ? 'Angebot duplizieren'
              : stockArticleId ? 'Angebot über Lagerware' : 'Neues Angebot'}
          </h1>
          <p className="text-gray-600">
            {duplicateFrom
              ? 'Kopie anpassen — die Angebotsnummer wird beim Speichern vergeben'
              : stockArticleId
                ? 'Ware aus dem eigenen Lager anbieten — Festpreis ist vorbelegt'
                : 'Angebot direkt anlegen — ohne vorherige Anfrage'}
          </p>
        </div>
        <QuoteFormView
          key={duplicateFrom || stockArticleId || 'new'}
          apiClient={apiClient}
          toast={toast}
          duplicateFrom={duplicateFrom}
          stockArticleId={stockArticleId}
          onClose={() => { setShowForm(false); navigate('/sales/quotes'); fetchData(); }}
        />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex justify-between items-center">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Verkaufsangebote</h1>
          <p className="text-gray-600">Angebote verwalten und freigeben</p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => setShowFolderModal(true)}
            className="btn btn-secondary flex items-center gap-2"
          >
            <FolderPlus className="h-4 w-4" />
            Neuer Ordner
          </button>
          <button
            onClick={() => setShowForm(true)}
            className="btn btn-primary flex items-center gap-2"
            data-testid="new-quote-btn"
          >
            <Plus className="h-4 w-4" />
            Neues Angebot
          </button>
        </div>
      </div>

      {/* Folder Filter Buttons */}
      <div className="flex flex-wrap gap-2">
        <button
          onClick={() => setSelectedFolder('all')}
          className={`px-4 py-2 rounded-lg text-sm font-medium transition-colors ${
            selectedFolder === 'all' ? 'bg-[#86154B] text-white' : 'bg-gray-100 text-gray-700 hover:bg-gray-200'
          }`}
        >
          Alle ({quotes.length})
        </button>
        <button
          onClick={() => setSelectedFolder('none')}
          className={`px-4 py-2 rounded-lg text-sm font-medium transition-colors ${
            selectedFolder === 'none' ? 'bg-[#86154B] text-white' : 'bg-gray-100 text-gray-700 hover:bg-gray-200'
          }`}
        >
          Ohne Ordner ({quotes.filter(q => !q.folder_id).length})
        </button>
        {folders.map(folder => (
          <button
            key={folder.id}
            onClick={() => setSelectedFolder(folder.id)}
            className={`px-4 py-2 rounded-lg text-sm font-medium transition-colors flex items-center gap-2 ${
              selectedFolder === folder.id ? 'bg-[#86154B] text-white' : 'bg-gray-100 text-gray-700 hover:bg-gray-200'
            }`}
            style={selectedFolder === folder.id ? {} : { borderLeft: `4px solid ${folder.color || '#3B82F6'}` }}
          >
            {folder.name} ({quotes.filter(q => q.folder_id === folder.id).length})
            {selectedFolder === folder.id && (
              <X 
                className="h-4 w-4 hover:text-red-200" 
                onClick={(e) => { e.stopPropagation(); deleteFolder(folder.id); }}
              />
            )}
          </button>
        ))}
      </div>

      {/* Search Box and Status Filter */}
      <div className="flex gap-4 items-center">
        <div className="relative flex-1">
          <Search className="absolute left-3 top-1/2 transform -translate-y-1/2 h-5 w-5 text-gray-400" />
          <input
            type="text"
            placeholder="Suchen nach Angebots-Nr. oder Kunde..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            className="w-full pl-10 pr-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-[#86154B]"
          />
        </div>
        <select
          className="border rounded px-3 py-2 w-40"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
        >
          <option value="all">Alle Status</option>
          <option value="draft">Entwurf</option>
          <option value="sent">Versendet</option>
          <option value="accepted">Angenommen</option>
          <option value="rejected">Abgelehnt</option>
        </select>
        <CreatorFilter
          users={users}
          value={creatorFilters}
          onChange={setCreatorFilters}
          testId="quote-creator-filter"
        />
      </div>

      <div className="card">
        <div className="card-body">
          {filteredQuotes.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="min-w-full">
                <thead>
                  <tr className="border-b">
                    <SortableTh sort={sort} columnKey="quote_number" className="text-left py-2 px-4">Angebots-Nr.</SortableTh>
                    <SortableTh sort={sort} columnKey="customer" className="text-left py-2 px-4">Kunde</SortableTh>
                    <SortableTh sort={sort} columnKey="folder" className="text-left py-2 px-4">Ordner</SortableTh>
                    <SortableTh sort={sort} columnKey="positions" className="text-left py-2 px-4">Positionen</SortableTh>
                    <SortableTh sort={sort} columnKey="total" className="text-left py-2 px-4">Gesamtbetrag</SortableTh>
                    <SortableTh sort={sort} columnKey="status" className="text-left py-2 px-4">Status</SortableTh>
                    <SortableTh sort={sort} columnKey="creator" className="text-left py-2 px-4">Vertreter</SortableTh>
                    <SortableTh sort={sort} columnKey="running_sheet" className="text-left py-2 px-4">Laufzettel</SortableTh>
                    <SortableTh sort={sort} columnKey="created" className="text-left py-2 px-4">Erstellt</SortableTh>
                  </tr>
                </thead>
                <tbody>
                  {sort.sorted.map(quote => (
                    <tr key={quote.id} className="border-b hover:bg-gray-50 cursor-pointer" onClick={() => navigate(`/sales/quotes/${quote.id}`)}>
                      <td className="py-3 px-4 font-mono">{quote.quote_number}</td>
                      <td className="py-3 px-4">{quote.customer_name}</td>
                      <td className="py-3 px-4" onClick={(e) => e.stopPropagation()}>
                        <select
                          value={quote.folder_id || ''}
                          onChange={(e) => assignToFolder(quote.id, e.target.value)}
                          className="text-sm border rounded px-2 py-1"
                        >
                          <option value="">Kein Ordner</option>
                          {folders.map(folder => (
                            <option key={folder.id} value={folder.id}>{folder.name}</option>
                          ))}
                        </select>
                      </td>
                      <td className="py-3 px-4">{quote.items?.length || 0}</td>
                      <td className="py-3 px-4 font-semibold">{quote.total_amount?.toFixed(2)} €</td>
                      <td className="py-3 px-4">
                        <span className={`px-2 py-1 text-xs rounded ${
                          quote.status === 'draft' ? 'bg-gray-100 text-gray-800' :
                          quote.status === 'sent' ? 'bg-blue-100 text-blue-800' :
                          quote.status === 'accepted' ? 'bg-green-100 text-green-800' :
                          quote.status === 'rejected' ? 'bg-red-100 text-red-800' :
                          'bg-gray-100 text-gray-800'
                        }`}>
                          {quote.status === 'draft' ? 'Entwurf' :
                           quote.status === 'sent' ? 'Versendet' :
                           quote.status === 'accepted' ? 'Angenommen' :
                           quote.status === 'approved' ? 'Freigegeben' :
                           quote.status === 'ordered' ? 'Bestellt' :
                           quote.status === 'rejected' ? 'Abgelehnt' : quote.status}
                        </span>
                      </td>
                      <td className="py-3 px-4">
                        <span 
                          className="inline-flex items-center justify-center w-8 h-8 rounded-full bg-primary/10 text-primary text-xs font-bold"
                          title={users.find(u => u.id === quote.created_by)?.email || ''}
                        >
                          {getUserShortName(quote.created_by)}
                        </span>
                      </td>
                      <td className="py-3 px-4" onClick={(e) => e.stopPropagation()}>
                        {quote.has_running_sheet ? (
                          <button
                            onClick={(e) => viewRunningSheet(quote.id, e)}
                            className="text-[#86154B] hover:text-blue-800 text-sm underline"
                            data-testid={`running-sheet-link-${quote.id}`}
                          >
                            Laufzettel
                          </button>
                        ) : (
                          <span className="text-xs text-gray-400">-</span>
                        )}
                      </td>
                      <td className="py-3 px-4 text-sm text-gray-600">
                        {new Date(quote.created_at).toLocaleDateString('de-DE')}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="text-center py-12">
              <FileText className="h-16 w-16 mx-auto mb-4 text-gray-300" />
              <p className="text-gray-500">Keine Angebote gefunden</p>
              <p className="text-sm text-gray-400 mt-2">
                Legen Sie ein Angebot direkt an oder erstellen Sie es aus einer Verkaufs- bzw. Einkaufsanfrage
              </p>
            </div>
          )}
        </div>
      </div>

      {/* Running Sheet Modal - Breit mit PDF Export */}
      {showRunningSheetModal && selectedRunningSheet && (
        <ViewRunningSheetModal
          sheet={selectedRunningSheet}
          onClose={() => setShowRunningSheetModal(false)}
          apiClient={apiClient}
        />
      )}

      {/* New Folder Modal */}
      {showFolderModal && (
        <div className="modal-overlay" onClick={() => setShowFolderModal(false)}>
          <div className="modal" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <h3 className="modal-title">Neuer Ordner</h3>
            </div>
            <div className="modal-body space-y-4">
              <div>
                <label className="form-label">Ordner-Name</label>
                <input
                  type="text"
                  value={folderName}
                  onChange={(e) => setFolderName(e.target.value)}
                  className="form-input"
                  placeholder="z.B. Wichtige Angebote"
                />
              </div>
              <div>
                <label className="form-label">Farbe</label>
                <input
                  type="color"
                  value={folderColor}
                  onChange={(e) => setFolderColor(e.target.value)}
                  className="w-full h-10 cursor-pointer"
                />
              </div>
              <label className="flex items-center gap-2 cursor-pointer select-none text-sm">
                <input
                  type="checkbox"
                  checked={folderIsPublic}
                  onChange={(e) => setFolderIsPublic(e.target.checked)}
                  className="h-4 w-4 accent-[#86154B]"
                  data-testid="folder-is-public-input"
                />
                <span>Ordner öffentlich (für alle User sichtbar)</span>
              </label>
            </div>
            <div className="modal-footer">
              <button className="btn btn-secondary" onClick={() => setShowFolderModal(false)}>Abbrechen</button>
              <button className="btn btn-primary" onClick={createFolder}>Erstellen</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default SalesQuotesPage;
