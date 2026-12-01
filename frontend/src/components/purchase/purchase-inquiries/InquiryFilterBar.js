import React from 'react';
import { X } from 'lucide-react';
import { Input } from '../../ui/input';
import { CreatorFilter } from '../../shared/CreatorFilter';
import { anzeigeOptionen } from '../../shared/belegStatus';

const InquiryFilterBar = ({
  inquiries, folders, selectedFolder, setSelectedFolder, deleteFolder,
  searchTerm, setSearchTerm, statusFilter, setStatusFilter,
  users, creatorFilters, setCreatorFilters, vorgaenge = {},
}) => (
  <>
    {/* Folder Filter */}
    <div className="flex flex-wrap gap-2">
      <button onClick={() => setSelectedFolder('all')}
        className={`px-4 py-2 rounded-lg text-sm font-medium transition-colors ${selectedFolder === 'all' ? 'bg-[#86154B] text-white' : 'bg-gray-100 text-gray-700 hover:bg-gray-200'}`}>
        Alle ({inquiries.length})
      </button>
      <button onClick={() => setSelectedFolder('none')}
        className={`px-4 py-2 rounded-lg text-sm font-medium transition-colors ${selectedFolder === 'none' ? 'bg-[#86154B] text-white' : 'bg-gray-100 text-gray-700 hover:bg-gray-200'}`}>
        Ohne Ordner ({inquiries.filter(i => !i.folder_id).length})
      </button>
      {folders.map(folder => (
        <button key={folder.id} onClick={() => setSelectedFolder(folder.id)}
          className={`px-4 py-2 rounded-lg text-sm font-medium transition-colors flex items-center gap-2 ${selectedFolder === folder.id ? 'bg-[#86154B] text-white' : 'bg-gray-100 text-gray-700 hover:bg-gray-200'}`}
          style={selectedFolder === folder.id ? {} : { borderLeft: `4px solid ${folder.color || '#3B82F6'}` }}>
          {folder.name} ({inquiries.filter(i => i.folder_id === folder.id).length})
          {selectedFolder === folder.id && (
            <X className="h-4 w-4 hover:text-red-200" onClick={(e) => { e.stopPropagation(); deleteFolder(folder.id); }} />
          )}
        </button>
      ))}
    </div>

    {/* Search & Status */}
    <div className="flex gap-4">
      <div className="flex-1">
        <Input placeholder="Suchen nach Anfrage-Nr. oder Kunde..." value={searchTerm} onChange={(e) => setSearchTerm(e.target.value)} />
      </div>
      <select className="border rounded px-3 py-2 w-40" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
        <option value="all">Alle</option>
        {/* Die Wörter der Pillen, die in der Liste vorkommen (`belegStatus.anzeigeOptionen`). */}
        {anzeigeOptionen(inquiries, 'Einkaufsanfrage', vorgaenge, statusFilter).map((wort) => (
          <option key={wort} value={wort}>{wort}</option>
        ))}
      </select>
      <CreatorFilter
        users={users}
        value={creatorFilters}
        onChange={setCreatorFilters}
        testId="purchase-inquiry-creator-filter"
      />
    </div>
  </>
);

export default InquiryFilterBar;
