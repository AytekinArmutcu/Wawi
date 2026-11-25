import React from 'react';
import { Plus, Folder } from 'lucide-react';
import { Button } from '../ui/button';
import { useToast } from '../../hooks/use-toast';
import useSalesInquiries from './salesinquiry/useSalesInquiries';
import { InquiryListView } from './salesinquiry/InquiryListView';
import { InquiryFolderModal } from './salesinquiry/InquiryFolderModal';
import { InquiryPoImportModal } from './salesinquiry/InquiryPoImportModal';
import SalesInquiryFormView from './salesinquiry/SalesInquiryFormView';

const SalesInquiriesPage = ({ apiClient }) => {
  const { toast } = useToast();
  const si = useSalesInquiries({ apiClient, toast });

  if (si.loading) {
    return <div className="flex items-center justify-center h-64"><div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary"></div></div>;
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex justify-between items-center">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Verkaufsanfragen</h1>
          <p className="text-gray-600">Kundenanfragen erfassen und verwalten</p>
        </div>
        {!si.showForm && (
          <div className="flex gap-2">
            <Button onClick={() => si.setShowForm(true)} data-testid="new-inquiry-btn">
              <Plus className="h-4 w-4 mr-2" />Neue Anfrage
            </Button>
            <Button onClick={() => si.setShowFolderModal(true)} variant="outline" data-testid="new-folder-btn">
              <Folder className="h-4 w-4 mr-2" />Neuer Ordner
            </Button>
          </div>
        )}
      </div>

      {/* List View */}
      {!si.showForm && (
        <InquiryListView
          inquiries={si.inquiries} folders={si.folders} users={si.users}
          searchTerm={si.searchTerm} onSearchTermChange={si.setSearchTerm}
          statusFilter={si.statusFilter} onStatusFilterChange={si.setStatusFilter}
          creatorFilters={si.creatorFilters} onCreatorFiltersChange={si.setCreatorFilters}
          selectedFolder={si.selectedFolder} onSelectedFolderChange={si.setSelectedFolder}
          onDeleteFolder={si.deleteFolder} onAssignToFolder={si.assignToFolder}
          onNewInquiry={() => si.setShowForm(true)}
        />
      )}

      {/* Folder Modal */}
      <InquiryFolderModal show={si.showFolderModal}
        folderName={si.folderName} onFolderNameChange={si.setFolderName}
        folderColor={si.folderColor} onFolderColorChange={si.setFolderColor}
        folderIsPublic={si.folderIsPublic} onFolderIsPublicChange={si.setFolderIsPublic}
        onClose={() => si.setShowFolderModal(false)} onCreate={si.createFolder} />

      {/* Form */}
      {si.showForm && <SalesInquiryFormView si={si} />}

      {/* PO Import Modal */}
      <InquiryPoImportModal show={si.showPoImportModal}
        purchaseOrder={si.selectedPurchaseOrder} positions={si.positions} artikelnummern={si.poArtikelnummern}
        selectedItems={si.selectedPoItems} onToggleItem={si.togglePoItemSelection}
        onSelectAll={() => si.setSelectedPoItems(si.selectedPurchaseOrder?.items?.map((_, idx) => idx) || [])}
        onSelectNone={() => si.setSelectedPoItems([])}
        importMode={si.poImportMode} onImportModeChange={si.setPoImportMode}
        attachmentSelection={si.poAttachmentSelection} onToggleAttachments={si.togglePoAttachmentSelection}
        targetCustomerId={si.selectedCustomer} importing={si.poImporting}
        onClose={() => si.setShowPoImportModal(false)} onImport={si.importSelectedPoItems} />
    </div>
  );
};

export default SalesInquiriesPage;
