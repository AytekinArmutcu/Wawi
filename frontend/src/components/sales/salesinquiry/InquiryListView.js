import React from 'react';
import { useNavigate } from 'react-router-dom';
import { Plus, Folder, Trash2 } from 'lucide-react';
import { Button } from '../../ui/button';
import { Input } from '../../ui/input';
import { CreatorFilter, matchesCreatorFilter } from '../../shared/CreatorFilter';
import { kuerzelZuNutzer } from '../../../utils/vertreterKuerzel';
import { useTableSort, SortableTh, creatorSortName } from '../../shared/useTableSort';
import { BelegStatus } from '../../shared/BelegStatusFeld';
import { anzeigeOptionen, anzeigeWort, statusSortwert } from '../../shared/belegStatus';
import { useVorgaenge } from '../../shared/useVorgaenge';

export const InquiryListView = ({
  inquiries, folders, users,
  searchTerm, onSearchTermChange,
  statusFilter, onStatusFilterChange,
  creatorFilters, onCreatorFiltersChange,
  selectedFolder, onSelectedFolderChange,
  onDeleteFolder, onAssignToFolder,
  onNewInquiry,
}) => {
  const navigate = useNavigate();
  const vorgaenge = useVorgaenge(inquiries.map((i) => i.project_number));

  // Leere Liste = kein Ersteller-Filter (alle anzeigen)
  const hasCreatorFilter = (creatorFilters || []).length > 0;

  const filteredInquiries = inquiries.filter(inquiry => {
    const searchMatch = !searchTerm ||
      inquiry.inquiry_number?.toLowerCase().includes(searchTerm.toLowerCase()) ||
      inquiry.customer_name?.toLowerCase().includes(searchTerm.toLowerCase());
    // Gefiltert wird über das Wort der Pille (`belegStatus.belegAnzeige`).
    const statusMatch = statusFilter === 'all'
      || anzeigeWort(vorgaenge, inquiry, 'Anfrage') === statusFilter;
    const creatorMatch = matchesCreatorFilter(creatorFilters, inquiry.created_by);
    const folderMatch = selectedFolder === 'all'
      || (selectedFolder === 'none' && !inquiry.folder_id)
      || inquiry.folder_id === selectedFolder;
    return searchMatch && statusMatch && creatorMatch && folderMatch;
  });

  const sort = useTableSort(filteredInquiries, {
    inquiry_number: (i) => i.inquiry_number,
    customer: (i) => i.customer_name,
    folder: (i) => folders.find((f) => f.id === i.folder_id)?.name,
    positions: (i) => i.items?.length || 0,
    status: (i) => statusSortwert(vorgaenge, i, 'Anfrage'),
    created: (i) => i.created_at,
    creator: (i) => creatorSortName(users, i.created_by),
  }, 'created', 'desc');

  return (
    <>
      {/* Folder Filter */}
      <div className="flex gap-2 overflow-x-auto pb-2">
        <button
          onClick={() => onSelectedFolderChange('all')}
          className={`px-4 py-2 rounded-lg whitespace-nowrap ${
            selectedFolder === 'all' ? 'bg-[#86154B] text-white' : 'bg-gray-100 text-gray-700 hover:bg-gray-200'
          }`}
          data-testid="folder-filter-all"
        >
          Alle ({inquiries.length})
        </button>
        <button
          onClick={() => onSelectedFolderChange('none')}
          className={`px-4 py-2 rounded-lg whitespace-nowrap ${
            selectedFolder === 'none' ? 'bg-[#86154B] text-white' : 'bg-gray-100 text-gray-700 hover:bg-gray-200'
          }`}
          data-testid="folder-filter-none"
        >
          Ohne Ordner ({inquiries.filter(i => !i.folder_id).length})
        </button>
        {folders.map(folder => (
          <button
            key={folder.id}
            onClick={() => onSelectedFolderChange(folder.id)}
            className={`px-4 py-2 rounded-lg whitespace-nowrap flex items-center gap-2 ${
              selectedFolder === folder.id ? 'bg-[#86154B] text-white' : 'bg-gray-100 text-gray-700 hover:bg-gray-200'
            }`}
            style={selectedFolder === folder.id ? {} : { borderLeft: `4px solid ${folder.color || '#3B82F6'}` }}
          >
            <Folder className="h-4 w-4" />
            {folder.name} ({inquiries.filter(i => i.folder_id === folder.id).length})
            {selectedFolder === folder.id && (
              <button
                onClick={(e) => {
                  e.stopPropagation();
                  onDeleteFolder(folder.id);
                }}
                className="ml-2 hover:text-red-300"
              >
                <Trash2 className="h-3 w-3" />
              </button>
            )}
          </button>
        ))}
      </div>

      {/* Search & Status Filter */}
      <div className="bg-white rounded-lg shadow p-4">
        <div className="flex gap-4">
          <div className="flex-1">
            <Input
              placeholder="Suchen nach Anfrage-Nr. oder Kunde..."
              value={searchTerm}
              onChange={(e) => onSearchTermChange(e.target.value)}
              data-testid="inquiry-search-input"
            />
          </div>
          <select
            className="border rounded px-3 py-2 w-40"
            value={statusFilter}
            onChange={(e) => onStatusFilterChange(e.target.value)}
            data-testid="inquiry-status-filter"
          >
            <option value="all">Alle</option>
            {/* Die Wörter der Pillen, die in der Liste vorkommen (`belegStatus.anzeigeOptionen`). */}
            {anzeigeOptionen(inquiries, 'Anfrage', vorgaenge, statusFilter).map((wort) => (
              <option key={wort} value={wort}>{wort}</option>
            ))}
          </select>
          <CreatorFilter
            users={users}
            value={creatorFilters}
            onChange={onCreatorFiltersChange}
            testId="inquiry-creator-filter"
          />
        </div>
      </div>

      {/* Table */}
      {filteredInquiries.length > 0 ? (
        <div className="bg-white rounded-lg shadow overflow-hidden">
          <table className="min-w-full">
            <thead className="bg-gray-50 border-b">
              <tr>
                <SortableTh sort={sort} columnKey="inquiry_number" className="text-left py-3 px-6 font-semibold text-gray-700">Anfrage-Nr.</SortableTh>
                <SortableTh sort={sort} columnKey="customer" className="text-left py-3 px-6 font-semibold text-gray-700">Kunde</SortableTh>
                <SortableTh sort={sort} columnKey="folder" className="text-left py-3 px-6 font-semibold text-gray-700">Ordner</SortableTh>
                <SortableTh sort={sort} columnKey="positions" className="text-left py-3 px-6 font-semibold text-gray-700">Positionen</SortableTh>
                <SortableTh sort={sort} columnKey="status" className="text-left py-3 px-6 font-semibold text-gray-700">Status</SortableTh>
                <SortableTh sort={sort} columnKey="created" className="text-left py-3 px-6 font-semibold text-gray-700">Erstellt</SortableTh>
                <SortableTh sort={sort} columnKey="creator" className="text-left py-3 px-6 font-semibold text-gray-700">Vertreter</SortableTh>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-200">
              {sort.sorted.map(inquiry => (
                <tr key={inquiry.id} className="hover:bg-gray-50">
                  <td
                    className="py-4 px-6 font-mono cursor-pointer"
                    onClick={() => navigate(`/sales/inquiries/${inquiry.id}`)}
                    data-testid={`inquiry-row-${inquiry.inquiry_number}`}
                  >
                    {inquiry.inquiry_number}
                  </td>
                  <td
                    className="py-4 px-6 cursor-pointer"
                    onClick={() => navigate(`/sales/inquiries/${inquiry.id}`)}
                  >
                    {inquiry.customer_name}
                  </td>
                  <td className="py-4 px-6">
                    <select
                      className="text-sm border rounded px-2 py-1"
                      value={inquiry.folder_id || ''}
                      onChange={(e) => onAssignToFolder(inquiry.id, e.target.value || null)}
                      onClick={(e) => e.stopPropagation()}
                    >
                      <option value="">Kein Ordner</option>
                      {folders.map(folder => (
                        <option key={folder.id} value={folder.id}>
                          {folder.name}
                        </option>
                      ))}
                    </select>
                  </td>
                  <td
                    className="py-4 px-6 cursor-pointer"
                    onClick={() => navigate(`/sales/inquiries/${inquiry.id}`)}
                  >
                    {inquiry.items?.length || 0}
                  </td>
                  <td
                    className="py-4 px-6 cursor-pointer"
                    onClick={() => navigate(`/sales/inquiries/${inquiry.id}`)}
                  >
                    <BelegStatus status={inquiry.status} stufe={vorgaenge[inquiry.project_number]} projekt={inquiry.project_number} belegart="Anfrage" />
                  </td>
                  <td
                    className="py-4 px-6 text-sm text-gray-600 cursor-pointer"
                    onClick={() => navigate(`/sales/inquiries/${inquiry.id}`)}
                  >
                    {new Date(inquiry.created_at).toLocaleDateString('de-DE')}
                  </td>
                  <td className="py-4 px-6">
                    <span
                      className="inline-flex items-center justify-center w-8 h-8 rounded-full bg-primary/10 text-primary text-xs font-bold cursor-pointer"
                      title={users.find(u => u.id === inquiry.created_by)?.email || ''}
                      onClick={() => navigate(`/sales/inquiries/${inquiry.id}`)}
                      data-testid="vertreter-badge"
                    >
                      {kuerzelZuNutzer(users, inquiry.created_by)}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="bg-white rounded-lg shadow p-12 text-center">
          <p className="text-gray-500">
            {searchTerm || statusFilter !== 'all' || hasCreatorFilter
              ? 'Keine Anfragen gefunden - Versuchen Sie andere Filter'
              : 'Noch keine Anfragen vorhanden'}
          </p>
          {!searchTerm && statusFilter === 'all' && !hasCreatorFilter && (
            <Button onClick={onNewInquiry} className="mt-4" data-testid="first-inquiry-btn">
              <Plus className="h-4 w-4 mr-2" />
              Erste Anfrage erstellen
            </Button>
          )}
        </div>
      )}
    </>
  );
};
