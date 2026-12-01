import React from 'react';
import { Plus, Folder } from 'lucide-react';
import { Button } from '../ui/button';
import { useToast } from '../../hooks/use-toast';
import usePurchaseInquiries from './purchase-inquiries/usePurchaseInquiries';
import InquiryFilterBar from './purchase-inquiries/InquiryFilterBar';
import InquiryForm from './purchase-inquiries/InquiryForm';
import InquiriesListTable from './purchase-inquiries/InquiriesListTable';
import FolderModal from './purchase-inquiries/FolderModal';

const PurchaseInquiriesPage = ({ apiClient }) => {
  const { toast } = useToast();
  const pi = usePurchaseInquiries({ apiClient, toast });

  if (pi.loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary"></div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex justify-between items-center">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Einkaufsanfragen</h1>
          <p className="text-gray-600">Anfragen vom Einkauf verwalten</p>
        </div>
        <div className="flex gap-2">
          {/* „Neuer Ordner" bleibt: der Dialog legt sich nur darüber, und das
              Formular hat ein Ordner-Feld — einen Ordner mittendrin anzulegen
              ist ein sinnvoller Griff (createFolder lädt die Liste neu). */}
          <Button variant="outline" onClick={() => pi.setShowFolderModal(true)}>
            <Folder className="h-4 w-4 mr-2" />Neuer Ordner
          </Button>
          {/* „Neue Anfrage" dagegen navigiert weg und verwürfe eine halb
              ausgefüllte Anfrage kommentarlos — bei offenem Formular ausblenden. */}
          {!pi.showForm && (
            <Button onClick={() => pi.navigate('/sales/inquiries?createForPurchase=true')}>
              <Plus className="h-4 w-4 mr-2" />Neue Anfrage
            </Button>
          )}
        </div>
      </div>

      {/* Filter Bar – gehört zur Liste. Über dem Formular filterte sie eine
          Tabelle, die gar nicht sichtbar ist. */}
      {!pi.showForm && (
        <InquiryFilterBar
          inquiries={pi.inquiries} folders={pi.folders}
          selectedFolder={pi.selectedFolder} setSelectedFolder={pi.setSelectedFolder}
          deleteFolder={pi.deleteFolder}
          searchTerm={pi.searchTerm} setSearchTerm={pi.setSearchTerm}
          statusFilter={pi.statusFilter} setStatusFilter={pi.setStatusFilter}
          users={pi.users} creatorFilters={pi.creatorFilters} setCreatorFilters={pi.setCreatorFilters}
          vorgaenge={pi.vorgaenge}
        />
      )}

      {/* Form */}
      {pi.showForm && (
        <InquiryForm
          editingInquiryId={pi.editingInquiryId}
          reorderStockArticle={pi.reorderStockArticle}
          customers={pi.customers} folders={pi.folders}
          selectedCustomer={pi.selectedCustomer} setSelectedCustomer={pi.setSelectedCustomer}
          selectedFolderForNewInquiry={pi.selectedFolderForNewInquiry} setSelectedFolderForNewInquiry={pi.setSelectedFolderForNewInquiry}
          notes={pi.notes} setNotes={pi.setNotes}
          internalNotes={pi.internalNotes} setInternalNotes={pi.setInternalNotes} positions={pi.positions}
          articles={pi.articles} mitArtikeln={pi.mitArtikeln} laedtArtikel={pi.laedtArtikel} suppliers={pi.suppliers} productSettings={pi.productSettings} productTemplates={pi.productTemplates}
          articleSearchTerms={pi.articleSearchTerms} setArticleSearchTerms={pi.setArticleSearchTerms}
          variantSearchTerms={pi.variantSearchTerms} setVariantSearchTerms={pi.setVariantSearchTerms}
          showArticleDropdown={pi.showArticleDropdown} setShowArticleDropdown={pi.setShowArticleDropdown}
          showVariantDropdown={pi.showVariantDropdown} setShowVariantDropdown={pi.setShowVariantDropdown}
          addPosition={pi.addPosition} removePosition={pi.removePosition} updatePosition={pi.updatePosition} updatePositionFields={pi.updatePositionFields}
          selectArticle={pi.selectArticle} selectVariant={pi.selectVariant}
          setAttachments={pi.setAttachments} apiClient={pi.apiClient} toast={pi.toast}
          saveInquiry={pi.saveInquiry} resetForm={pi.resetForm}
        />
      )}

      {/* List */}
      {!pi.showForm && (
        <InquiriesListTable
          filteredInquiries={pi.filteredInquiries} vorgaenge={pi.vorgaenge} folders={pi.folders}
          users={pi.users} assignToFolder={pi.assignToFolder}
          navigate={pi.navigate}
        />
      )}

      {/* Folder Modal */}
      {pi.showFolderModal && (
        <FolderModal
          folderName={pi.folderName} setFolderName={pi.setFolderName}
          folderColor={pi.folderColor} setFolderColor={pi.setFolderColor}
          folderIsPublic={pi.folderIsPublic} setFolderIsPublic={pi.setFolderIsPublic}
          onCreate={pi.createFolder} onClose={() => pi.setShowFolderModal(false)}
        />
      )}
    </div>
  );
};

export default PurchaseInquiriesPage;
