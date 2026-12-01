import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { Button } from '../ui/button';
import { useToast } from '../../hooks/use-toast';
import { useMitarbeiterAuswahl } from '../shared/useMitarbeiterAuswahl';
import { useConfirm } from '../../hooks/useConfirm';
import { Search, FileText, Download, FolderPlus, X } from 'lucide-react';
import { CreatorFilter, matchesCreatorFilter } from '../shared/CreatorFilter';
import { useCreatorFilters } from '../shared/useCreatorFilters';
import { useTableSort, SortableTh, creatorSortName } from '../shared/useTableSort';
import { openPdfInNewTab } from '../../utils/downloadFile';
import { bestellnummernText } from './confirmation/bestellnummern';
import { kuerzelZuNutzer, verkaeuferId, verkaeuferTitel } from '../../utils/vertreterKuerzel';
import JahrFilter from '../shared/JahrFilter';
import {
  anzeigeOptionen, anzeigeWort, statusLabel, statusSortwert,
} from '../shared/belegStatus';
import { BelegStatus } from '../shared/BelegStatusFeld';
import { useVorgaenge } from '../shared/useVorgaenge';

const OrderConfirmationsPage = ({ apiClient }) => {
  const navigate = useNavigate();
  const { toast } = useToast();
  const confirm = useConfirm();

  const [confirmations, setConfirmations] = useState([]);
  const vorgaenge = useVorgaenge(confirmations.map((c) => c.project_number));
  const [folders, setFolders] = useState([]);
  // Schlanke Mitarbeiterliste fuer Kuerzel, Namen und Ersteller-Filter -
  // fuer jeden Angemeldeten (GET /users/lookup, CLAUDE.md §5.11).
  const { mitarbeiter: users } = useMitarbeiterAuswahl(apiClient, toast);
  const [loading, setLoading] = useState(true);
  const [searchTerm, setSearchTerm] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  // Ersteller-Filter (Mehrfachauswahl), Vorbelegung = nur eigene Auftragsbestätigungen
  // Gemeinsam für alle fünf Belegübersichten, je Benutzer gemerkt (shared/useCreatorFilters).
  const [creatorFilters, setCreatorFilters] = useCreatorFilters(users);

  // Folder state
  const [selectedFolder, setSelectedFolder] = useState('all');
  const [showFolderModal, setShowFolderModal] = useState(false);
  const [folderName, setFolderName] = useState('');
  const [folderColor, setFolderColor] = useState('#3B82F6');
  const [folderIsPublic, setFolderIsPublic] = useState(false);

  // Der Jahresfilter geht an den **Server** (AUDIT.md #41): ohne ihn kommen
  // nur die 2.000 neuesten Belege an, und die Suche in dieser Tabelle findet
  // einen aelteren nie - er ist gar nicht geladen.
  const [jahr, setJahr] = useState(0);

  useEffect(() => {
    loadConfirmations();
  }, [jahr]);

  const loadConfirmations = async () => {
    try {
      const [confirmationsRes, foldersRes] = await Promise.all([
        apiClient.get('/order-confirmations', { params: jahr ? { jahr } : {} }),
        apiClient.get('/confirmation-folders'),
      ]);
      setConfirmations(confirmationsRes.data);
      setFolders(foldersRes.data);
    } catch (error) {
      console.error('Error loading confirmations:', error);
    } finally {
      setLoading(false);
    }
  };

  const createFolder = async () => {
    if (!folderName.trim()) {
      toast({ title: 'Name fehlt', description: 'Bitte einen Ordner-Namen eingeben', variant: 'destructive' });
      return;
    }
    try {
      await apiClient.post('/confirmation-folders', {
        name: folderName,
        color: folderColor,
        is_public: folderIsPublic,
      });
      setFolderName('');
      setFolderColor('#3B82F6');
      setFolderIsPublic(false);
      setShowFolderModal(false);
      loadConfirmations();
    } catch (error) {
      console.error('Error creating folder:', error);
      toast({ title: 'Fehler', description: 'Ordner konnte nicht erstellt werden', variant: 'destructive' });
    }
  };

  const deleteFolder = async (folderId) => {
    if (!(await confirm('Ordner wirklich löschen?'))) return;
    try {
      await apiClient.delete(`/confirmation-folders/${folderId}`);
      setSelectedFolder('all');
      loadConfirmations();
    } catch (error) {
      console.error('Error deleting folder:', error);
      toast({ title: 'Fehler', description: 'Ordner konnte nicht gelöscht werden', variant: 'destructive' });
    }
  };

  const assignToFolder = async (confirmationId, folderId) => {
    try {
      await apiClient.put(`/order-confirmations/${confirmationId}`, {
        folder_id: folderId || null,
      });
      loadConfirmations();
    } catch (error) {
      console.error('Error assigning to folder:', error);
    }
  };

  // Beleg-PDFs werden im neuen Tab **angezeigt** statt heruntergeladen
  // (`utils/downloadFile.openPdfInNewTab`). Speichern geht aus dem PDF-Viewer.
  const downloadPDF = async (confirmation) => {
    if (!(await openPdfInNewTab(`/order-confirmations/${confirmation.id}/pdf`))) {
      toast({
        title: "Fehler",
        description: "PDF konnte nicht geöffnet werden — bitte Popup-Blocker prüfen",
        variant: "destructive"
      });
    }
  };

  const updateStatus = async (confirmationId, newStatus) => {
    try {
      await apiClient.put(`/order-confirmations/${confirmationId}`, { status: newStatus });
      await loadConfirmations();
      toast({
        title: "Status aktualisiert",
        description: `Status wurde auf „${statusLabel(newStatus)}" geändert`
      });
    } catch (error) {
      toast({
        title: "Fehler",
        description: "Status konnte nicht aktualisiert werden",
        variant: "destructive"
      });
    }
  };

  // Eine Pille: eigener Status oder Vorgangsstand (`shared/BelegStatusFeld.jsx`).
  const getStatusBadge = (confirmation) => (
    <BelegStatus status={confirmation.status} stufe={vorgaenge[confirmation.project_number]} projekt={confirmation.project_number} belegart="AB" />
  );

  const filteredConfirmations = confirmations.filter(c => {
    const searchMatch = !searchTerm ||
      c.confirmation_number?.toLowerCase().includes(searchTerm.toLowerCase()) ||
      c.customer_name?.toLowerCase().includes(searchTerm.toLowerCase()) ||
      bestellnummernText(c).toLowerCase().includes(searchTerm.toLowerCase());
    const folderMatch = selectedFolder === 'all'
      || (selectedFolder === 'none' && !c.folder_id)
      || c.folder_id === selectedFolder;
    // Gefiltert wird über das Wort der Pille (`belegStatus.belegAnzeige`).
    const statusMatch = statusFilter === 'all' || anzeigeWort(vorgaenge, c, 'AB') === statusFilter;
    // „Meine“ = ich bin Verkäufer (CLAUDE.md §5.11), nicht Anleger.
    const creatorMatch = matchesCreatorFilter(creatorFilters, verkaeuferId(c));
    return searchMatch && folderMatch && statusMatch && creatorMatch;
  });

  const sort = useTableSort(filteredConfirmations, {
    confirmation_number: (c) => c.confirmation_number,
    order: (c) => bestellnummernText(c),
    customer: (c) => c.customer_name,
    folder: (c) => folders.find((f) => f.id === c.folder_id)?.name,
    total: (c) => c.total_amount || 0,
    status: (c) => statusSortwert(vorgaenge, c, 'AB'),
    creator: (c) => creatorSortName(users, verkaeuferId(c)) || c.seller_name || '',
    created: (c) => c.created_at,
  }, 'created', 'desc');

  if (loading) {
    return <div className="flex items-center justify-center h-64"><div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary"></div></div>;
  }

  return (
    <div className="space-y-6">
      <div className="flex justify-between items-center">
        <div>
          <h1 className="text-3xl font-bold text-gray-900">Auftragsbestätigungen</h1>
          <p className="text-gray-600 mt-1">Automatisch erstellt wenn Bestellung auf &quot;bestellt&quot; gesetzt wird</p>
        </div>
        <button
          onClick={() => setShowFolderModal(true)}
          className="btn btn-secondary flex items-center gap-2"
          data-testid="new-folder-btn"
        >
          <FolderPlus className="h-4 w-4" />
          Neuer Ordner
        </button>
      </div>

      {/* Folder Filter Buttons */}
      <div className="flex flex-wrap gap-2">
        <button
          onClick={() => setSelectedFolder('all')}
          className={`px-4 py-2 rounded-lg text-sm font-medium transition-colors ${
            selectedFolder === 'all' ? 'bg-[#86154B] text-white' : 'bg-gray-100 text-gray-700 hover:bg-gray-200'
          }`}
          data-testid="folder-filter-all"
        >
          Alle ({confirmations.length})
        </button>
        <button
          onClick={() => setSelectedFolder('none')}
          className={`px-4 py-2 rounded-lg text-sm font-medium transition-colors ${
            selectedFolder === 'none' ? 'bg-[#86154B] text-white' : 'bg-gray-100 text-gray-700 hover:bg-gray-200'
          }`}
          data-testid="folder-filter-none"
        >
          Ohne Ordner ({confirmations.filter(c => !c.folder_id).length})
        </button>
        {folders.map(folder => (
          <button
            key={folder.id}
            onClick={() => setSelectedFolder(folder.id)}
            className={`px-4 py-2 rounded-lg text-sm font-medium transition-colors flex items-center gap-2 ${
              selectedFolder === folder.id ? 'bg-[#86154B] text-white' : 'bg-gray-100 text-gray-700 hover:bg-gray-200'
            }`}
            style={selectedFolder === folder.id ? {} : { borderLeft: `4px solid ${folder.color || '#3B82F6'}` }}
            data-testid={`folder-filter-${folder.id}`}
          >
            {folder.name}
            {folder.is_public && <span className="text-[10px] uppercase tracking-wide opacity-70">öffentlich</span>}
            <span>({confirmations.filter(c => c.folder_id === folder.id).length})</span>
            {selectedFolder === folder.id && (
              <X
                className="h-4 w-4 hover:text-red-200"
                onClick={(e) => { e.stopPropagation(); deleteFolder(folder.id); }}
                data-testid={`folder-delete-${folder.id}`}
              />
            )}
          </button>
        ))}
      </div>

      {/* Search and Filter */}
      <div className="flex gap-4 items-center">
        <div className="relative flex-1">
          <Search className="absolute left-3 top-1/2 transform -translate-y-1/2 h-5 w-5 text-gray-400" />
          <input
            type="text"
            placeholder="Suchen nach AB-Nr., Kunde oder Bestellnummer..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            className="w-full pl-10 pr-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-green-500 focus:border-green-500"
          />
        </div>
        <select
          className="border rounded px-3 py-2 w-40"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
        >
          <option value="all">Alle Status</option>
          {anzeigeOptionen(confirmations, 'AB', vorgaenge, statusFilter).map((wort) => (
            <option key={wort} value={wort}>{wort}</option>
          ))}
        </select>
        <CreatorFilter
          users={users}
          value={creatorFilters}
          onChange={setCreatorFilters}
          testId="confirmation-creator-filter"
        />
        {/* Geht an den Server, nicht an die geladene Liste (AUDIT.md #41). */}
        <JahrFilter jahr={jahr} onChange={setJahr} />
      </div>

      {/* Confirmations Table */}
      {filteredConfirmations.length === 0 ? (
        <div className="card">
          <div className="card-body text-center py-12">
            <FileText className="h-16 w-16 text-gray-300 mx-auto mb-4" />
            <h3 className="text-lg font-medium text-gray-600 mb-2">Keine Auftragsbestätigungen</h3>
            <p className="text-gray-500">
              {confirmations.length > 0
                ? 'Keine Treffer - Versuchen Sie andere Filter.'
                : 'Auftragsbestätigungen werden automatisch erstellt, wenn eine Einkaufsbestellung auf "Bestellt" gesetzt wird.'}
            </p>
          </div>
        </div>
      ) : (
        <div className="card">
          <div className="card-body">
            <div className="overflow-x-auto">
              <table className="w-full">
                <thead>
                  <tr className="border-b">
                    <SortableTh sort={sort} columnKey="confirmation_number" className="text-left py-3 px-4">AB-Nr.</SortableTh>
                    <SortableTh sort={sort} columnKey="order" className="text-left py-3 px-4">Bestellung</SortableTh>
                    <SortableTh sort={sort} columnKey="customer" className="text-left py-3 px-4">Kunde</SortableTh>
                    <SortableTh sort={sort} columnKey="folder" className="text-left py-3 px-4">Ordner</SortableTh>
                    <SortableTh sort={sort} columnKey="total" className="text-right py-3 px-4">Betrag</SortableTh>
                    <SortableTh sort={sort} columnKey="status" className="text-left py-3 px-4">Status</SortableTh>
                    <SortableTh sort={sort} columnKey="creator" className="text-left py-3 px-4">Vertreter</SortableTh>
                    <SortableTh sort={sort} columnKey="created" className="text-left py-3 px-4">Erstellt</SortableTh>
                    <th className="text-right py-3 px-4">Aktionen</th>
                  </tr>
                </thead>
                <tbody>
                  {sort.sorted.map((confirmation) => (
                    <tr
                      key={confirmation.id}
                      className="border-b hover:bg-gray-50 cursor-pointer"
                      onClick={() => navigate(`/sales/order-confirmations/${confirmation.id}`)}
                    >
                      <td className="py-3 px-4">
                        <span className="font-medium text-green-600">{confirmation.confirmation_number}</span>
                      </td>
                      <td className="py-3 px-4">
                        {/* Alle Bestellungen der AB (eine AB je Angebot, CLAUDE.md §5.5e). */}
                        <span className="text-[#86154B]" data-testid={`ab-bestellungen-${confirmation.id}`}>{bestellnummernText(confirmation)}</span>
                        {confirmation.sales_quote_number && (
                          <span className="text-gray-400 text-sm block">
                            Angebot: {confirmation.sales_quote_number}
                          </span>
                        )}
                      </td>
                      <td className="py-3 px-4">{confirmation.customer_name}</td>
                      <td className="py-3 px-4" onClick={(e) => e.stopPropagation()}>
                        <select
                          value={confirmation.folder_id || ''}
                          onChange={(e) => assignToFolder(confirmation.id, e.target.value)}
                          className="text-sm border rounded px-2 py-1"
                          data-testid={`folder-select-${confirmation.id}`}
                        >
                          <option value="">Kein Ordner</option>
                          {folders.map(folder => (
                            <option key={folder.id} value={folder.id}>{folder.name}</option>
                          ))}
                        </select>
                      </td>
                      <td className="py-3 px-4 text-right font-medium">
                        {new Intl.NumberFormat('de-DE', { style: 'currency', currency: 'EUR' }).format(confirmation.total_amount)}
                      </td>
                      <td className="py-3 px-4">{getStatusBadge(confirmation)}</td>
                      <td className="py-3 px-4">
                        <span
                          className="inline-flex items-center justify-center w-8 h-8 rounded-full bg-primary/10 text-primary text-xs font-bold"
                          title={verkaeuferTitel(users, confirmation)}
                          data-testid={`vertreter-${confirmation.id}`}
                        >
                          {kuerzelZuNutzer(users, verkaeuferId(confirmation))}
                        </span>
                      </td>
                      <td className="py-3 px-4 text-gray-500">
                        {new Date(confirmation.created_at).toLocaleDateString('de-DE')}
                      </td>
                      <td className="py-3 px-4" onClick={(e) => e.stopPropagation()}>
                        <div className="flex justify-end gap-2">
                          <Button
                            variant="outline"
                            size="sm"
                            onClick={() => downloadPDF(confirmation)}
                          >
                            <Download className="h-4 w-4" />
                          </Button>
                          {confirmation.status === 'draft' && (
                            <Button
                              variant="default"
                              size="sm"
                              onClick={() => updateStatus(confirmation.id, 'confirmed')}
                            >
                              Bestätigen
                            </Button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* New Folder Modal */}
      {showFolderModal && (
        <div className="modal-overlay" data-testid="folder-modal" onClick={() => setShowFolderModal(false)}>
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
                  placeholder="z.B. Wichtige Kunden"
                  data-testid="folder-name-input"
                />
              </div>
              <div>
                <label className="form-label">Farbe</label>
                <input
                  type="color"
                  value={folderColor}
                  onChange={(e) => setFolderColor(e.target.value)}
                  className="w-full h-10 cursor-pointer"
                  data-testid="folder-color-input"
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
              <button className="btn btn-primary" onClick={createFolder} data-testid="folder-create-btn">Erstellen</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default OrderConfirmationsPage;
