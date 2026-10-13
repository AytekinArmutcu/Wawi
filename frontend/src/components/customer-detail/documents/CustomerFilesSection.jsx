/**
 * Beim Kunden hinterlegte Dateien — Anzeige, Suche, Öffnen im neuen Tab.
 *
 * Die Dateien entstehen beim Upload an einer Beleg-Position (Verkaufsanfrage,
 * Angebot, Auftragsbestätigung, Einkaufsanfrage, Bestellung) und liegen zentral
 * in `customer_files`. Die „Fundstellen" werden serverseitig live über die fünf
 * Beleg-Collections ermittelt: eine Datei, die von der Anfrage bis zur
 * Bestellung durchgereicht wurde, erscheint hier **einmal** mit allen Belegen,
 * in denen sie vorkommt.
 *
 * Bewusst read-only: Hochladen passiert an der Position, endgültiges Löschen
 * nur über den API-Endpunkt und nur, solange keine Fundstelle existiert.
 */
import React from 'react';
import { Search, ExternalLink, FileText, Image as ImageIcon, File as FileIcon } from 'lucide-react';
import { Input } from '../../ui/input';
import { Button } from '../../ui/button';
import { oeffneAnhang } from '../../../utils/downloadAttachment';

const DOCUMENT_TYPE_FILTERS = [
  { value: '', label: 'Alle Belegarten' },
  { value: 'sales_inquiry', label: 'Verkaufsanfrage' },
  { value: 'sales_quote', label: 'Angebot' },
  { value: 'order_confirmation', label: 'Auftragsbestätigung' },
  { value: 'purchase_inquiry', label: 'Einkaufsanfrage' },
  { value: 'purchase_order', label: 'Bestellung' },
  { value: 'unused', label: 'Ohne Beleg' },
];

const formatFileSize = (bytes) => {
  if (!bytes) return '-';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1048576) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1048576).toFixed(1)} MB`;
};

const formatDate = (value) => (value ? new Date(value).toLocaleDateString('de-DE') : '-');

const getFileIcon = (fileType) => {
  if (!fileType) return FileIcon;
  if (fileType.startsWith('image/')) return ImageIcon;
  if (fileType.includes('pdf')) return FileText;
  return FileIcon;
};

const CustomerFilesSection = ({ filesData, loading, query, onQueryChange, typeFilter, onTypeFilterChange }) => {
  const files = filesData?.files || [];
  const isFiltered = Boolean(query?.trim() || typeFilter);

  return (
    <div className="bg-white shadow rounded-lg p-6" data-testid="customer-files-section">
      <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
        <h3 className="text-lg font-medium">
          Hinterlegte Dateien{filesData ? ` (${filesData.total_files})` : ''}
        </h3>
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <Search className="absolute left-2 top-1/2 -translate-y-1/2 h-4 w-4 text-gray-400" />
            <Input
              className="pl-8 w-64"
              value={query}
              onChange={(e) => onQueryChange(e.target.value)}
              placeholder="Name, Datei oder Belegnummer..."
              data-testid="customer-files-search"
            />
          </div>
          <select
            className="form-input"
            value={typeFilter}
            onChange={(e) => onTypeFilterChange(e.target.value)}
            data-testid="customer-files-type-filter"
          >
            {DOCUMENT_TYPE_FILTERS.map((opt) => (
              <option key={opt.value} value={opt.value}>{opt.label}</option>
            ))}
          </select>
        </div>
      </div>

      {loading && !filesData ? (
        <div className="text-center py-4">Laden...</div>
      ) : files.length === 0 ? (
        <p className="text-gray-500">
          {isFiltered ? 'Keine Dateien gefunden' : 'Noch keine Dateien hinterlegt'}
        </p>
      ) : (
        <div className="overflow-x-auto">
          <table className="min-w-full table-auto">
            <thead>
              <tr className="bg-gray-50">
                <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">Name</th>
                <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">Datei</th>
                <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">Größe</th>
                <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">Hochgeladen</th>
                <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">Verwendet in</th>
                <th className="px-4 py-3 text-right text-xs font-medium text-gray-500 uppercase">Datei</th>
              </tr>
            </thead>
            <tbody className="bg-white divide-y divide-gray-200">
              {files.map((file, index) => {
                const IconComp = getFileIcon(file.file_type);
                return (
                  <tr key={file.id} data-testid={`customer-file-row-${index}`}>
                    <td className="px-4 py-3 text-sm text-gray-900">
                      <div className="flex items-center gap-2">
                        <IconComp className="h-4 w-4 text-gray-400 shrink-0" />
                        <span className="font-medium">{file.display_name}</span>
                      </div>
                    </td>
                    <td className="px-4 py-3 text-sm text-gray-500 max-w-xs truncate" title={file.filename}>
                      {file.filename}
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap text-sm text-gray-500">
                      {formatFileSize(file.file_size)}
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap text-sm text-gray-500">
                      {formatDate(file.uploaded_at)}
                      {file.uploaded_by_name && (
                        <span className="block text-xs text-gray-400">{file.uploaded_by_name}</span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-sm text-gray-700">
                      {file.usages.length === 0 ? (
                        <span className="text-xs text-gray-400">Keinem Beleg zugeordnet</span>
                      ) : (
                        <div className="flex flex-wrap gap-1">
                          {file.usages.map((usage, uIdx) => (
                            <span
                              key={`${usage.document_id}-${usage.position_number}-${uIdx}`}
                              className="inline-flex items-center px-2 py-0.5 rounded text-xs bg-gray-100 border border-gray-200"
                              title={`${usage.document_label}${usage.article_name ? ` · ${usage.article_name}` : ''}`}
                            >
                              {usage.document_number || usage.document_label}
                              {usage.position_number ? ` · Pos. ${usage.position_number}` : ''}
                            </span>
                          ))}
                        </div>
                      )}
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap text-right">
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => oeffneAnhang({ file_id: file.id })}
                        title={`${file.display_name} öffnen`}
                        data-testid={`customer-file-download-${index}`}
                      >
                        <ExternalLink className="h-4 w-4" />
                      </Button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};

export default CustomerFilesSection;
