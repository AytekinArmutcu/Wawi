import React from 'react';
import CustomerFilesSection from './documents/CustomerFilesSection';
import DocumentsHistorySection from './documents/DocumentsHistorySection';

/**
 * Drucksachen-Tab: oben die beim Kunden hinterlegten Dateien (aus den
 * Positions-Uploads der Belege), darunter unverändert die Beleg-Historie.
 */
const CustomerDocumentsTab = ({
  documentsData,
  filesData, filesLoading,
  filesQuery, setFilesQuery,
  filesTypeFilter, setFilesTypeFilter,
}) => (
  <div className="space-y-6">
    <CustomerFilesSection
      filesData={filesData}
      loading={filesLoading}
      query={filesQuery}
      onQueryChange={setFilesQuery}
      typeFilter={filesTypeFilter}
      onTypeFilterChange={setFilesTypeFilter}
    />
    <DocumentsHistorySection documentsData={documentsData} />
  </div>
);

export default CustomerDocumentsTab;
