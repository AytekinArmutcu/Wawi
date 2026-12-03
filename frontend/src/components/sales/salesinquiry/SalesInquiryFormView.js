import React from 'react';
import { Plus, Save, X } from 'lucide-react';
import { Button } from '../../ui/button';
import { Input } from '../../ui/input';
import { InquiryPositionForm } from './InquiryPositionForm';
import { kundenName } from '../../../utils/kundenAuswahl';
import KundenreferenzFeld from '../../shared/KundenreferenzFeld';
import InteressentSchnellanlage from '../../shared/InteressentSchnellanlage';

const SalesInquiryFormView = ({ si }) => (
  <form onSubmit={si.handleSubmit} className="space-y-6">
    {si.createForPurchaseMode && (
      <div className="bg-purple-50 border border-purple-200 rounded-lg p-4">
        <p className="text-sm text-purple-800">
          <strong>Neue Einkaufsanfrage:</strong> Füllen Sie das Formular aus.
          Nach dem Speichern wird automatisch eine Einkaufsanfrage erstellt.
        </p>
      </div>
    )}
    {si.editingInquiryId && (
      <div className="bg-blue-50 border border-blue-200 rounded-lg p-4">
        <p className="text-sm text-blue-800">
          <strong>Bearbeitungs-Modus:</strong> Sie bearbeiten eine bestehende Anfrage.
          Alle Änderungen werden beim Speichern übernommen.
        </p>
      </div>
    )}

    {/* Customer and Folder Selection */}
    <div className="card">
      <div className="card-header">
        <h3 className="card-title">{si.createForPurchaseMode ? 'Neue Einkaufsanfrage' : (si.editingInquiryId ? 'Anfrage bearbeiten' : 'Kunde und Ordner')}</h3>
      </div>
      <div className="card-body space-y-4">
        <div className="relative" onClick={(e) => e.stopPropagation()}>
          <label className="form-label">Kunde auswählen *</label>
          <Input type="text" className="form-input w-full"
            value={si.customerSearchTerm}
            onChange={(e) => { si.setCustomerSearchTerm(e.target.value); si.setShowCustomerDropdown(true); if (!e.target.value) si.selectCustomer({ id: '' }); }}
            onFocus={() => { si.schliesseAlleListen(); si.setShowCustomerDropdown(true); }}
            placeholder="Kunde suchen (Name, Firma, Nummer)..." required data-testid="customer-search-input" />
          {si.showCustomerDropdown && (
            <div className="absolute z-50 w-full mt-1 bg-white border rounded-lg shadow-lg max-h-60 overflow-y-auto" onClick={(e) => e.stopPropagation()}>
              {si.getFilteredCustomers().map(customer => (
                <div key={customer.id} className="p-3 hover:bg-gray-50 cursor-pointer border-b last:border-b-0"
                  onClick={() => si.selectCustomer(customer)}>
                  <div className="flex items-center gap-2">
                    <p className="font-medium text-sm">{kundenName(customer)}</p>
                    {customer.customer_type === 'interessent' && (
                      <span className="text-[10px] px-1.5 py-0.5 rounded-full bg-amber-100 text-amber-700 font-medium">Interessent</span>
                    )}
                  </div>
                  <p className="text-xs text-gray-500">#{customer.customer_number}</p>
                </div>
              ))}
              {si.customerSearchTerm.trim() && !si.customers.some(c =>
                kundenName(c).toLowerCase() === si.customerSearchTerm.trim().toLowerCase()
              ) && (
                <div className="p-3 hover:bg-amber-50 cursor-pointer border-t bg-amber-50/50" onClick={si.quickCreateCustomer}>
                  <p className="font-medium text-sm text-amber-800">+ "{si.customerSearchTerm.trim()}" als Interessent anlegen</p>
                  <p className="text-xs text-amber-600">Anschrift optional – im nächsten Schritt</p>
                </div>
              )}
            </div>
          )}
        </div>
        <div>
          <label className="form-label">Ordner (optional)</label>
          <select className="form-input w-full" value={si.selectedFolderForNewInquiry} onChange={(e) => si.setSelectedFolderForNewInquiry(e.target.value)}>
            <option value="">Kein Ordner</option>
            {si.folders.map(folder => <option key={folder.id} value={folder.id}>{folder.name}</option>)}
          </select>
        </div>
        <KundenreferenzFeld value={si.customerReference} onChange={si.setCustomerReference}
          testId="inquiry-customer-reference" />
      </div>
    </div>
    <InteressentSchnellanlage open={si.schnellanlageOffen} firma={si.customerSearchTerm.trim()}
      apiClient={si.apiClient} toast={si.toast}
      onClose={() => si.setSchnellanlageOffen(false)} onCreated={si.interessentAngelegt} />

    {/* Positions */}
    {si.positions.map((position, posIndex) => (
      <InquiryPositionForm key={posIndex}
        position={position} posIndex={posIndex} canRemove={si.positions.length > 1}
        articles={si.articles} mitArtikeln={si.mitArtikeln} laedtArtikel={si.laedtArtikel}
        suppliers={si.suppliers}
        productSettings={si.productSettings} weightRules={si.weightRules} productTemplates={si.productTemplates}
        articleSearchTerm={si.articleSearchTerms[posIndex] || ''}
        onArticleSearchTermChange={(val) => si.setArticleSearchTerms(prev => ({ ...prev, [posIndex]: val }))}
        showArticleDropdown={si.showArticleDropdown[posIndex] || false}
        onShowArticleDropdown={(val) => si.setShowArticleDropdown(prev => ({ ...prev, [posIndex]: val }))}
        variantSearchTerm={si.variantSearchTerms[posIndex] || ''}
        onVariantSearchTermChange={(val) => si.setVariantSearchTerms(prev => ({ ...prev, [posIndex]: val }))}
        showVariantDropdown={si.showVariantDropdown[posIndex] || false}
        onShowVariantDropdown={(val) => si.setShowVariantDropdown(prev => ({ ...prev, [posIndex]: val }))}
        poSearch={{
          term: si.poSearchTerm, results: si.poSearchResults, showDropdown: si.showPoSearchDropdown,
          loading: si.loadingPoSearch, onSearch: si.searchPurchaseOrders,
          onSelect: si.selectPurchaseOrderForImport, onShowDropdown: si.setShowPoSearchDropdown
        }}
        onSearchFocus={si.schliesseAlleListen}
        customerId={si.selectedCustomer}
        apiClient={si.apiClient}
        toast={si.toast}
        onUpdate={(field, value) => si.updatePosition(posIndex, field, value)}
        onPatchPosition={(patch) => si.updatePositionFields(posIndex, patch)}
        onRemove={() => si.removePosition(posIndex)}
        onAddRptInfo={() => si.addRptInfo(posIndex)}
        onUpdateRptInfo={(rptIdx, field, val) => si.updateRptInfo(posIndex, rptIdx, field, val)}
        onRemoveRptInfo={(rptIdx) => si.removeRptInfo(posIndex, rptIdx)}
        onAttachmentsChange={(next) => si.setAttachments(posIndex, next)}
        onDuplicateForDimensions={() => si.duplicatePositionForDimensions(posIndex)}
        groupPositions={si.positions.filter((p, i) => p.group_id && p.group_id === position.group_id && i !== posIndex)}
      />
    ))}

    <div className="flex justify-center">
      <Button type="button" variant="outline" onClick={si.addPosition} data-testid="add-position-btn">
        <Plus className="h-4 w-4 mr-2" />Weitere Position hinzufügen
      </Button>
    </div>

    {/* Notes */}
    <div className="card">
      <div className="card-header"><h3 className="card-title">Notizen</h3></div>
      <div className="card-body space-y-4">
        {/* Geht weiter an die Einkaufsanfrage (Mail an jeden Lieferanten) und
            ins Angebot (PDF für den Kunden) – CLAUDE.md §5.1d. */}
        <div>
          <label className="form-label">Notizen (gehen an Lieferant und Angebot)</label>
          <textarea className="form-input w-full" rows="4" value={si.notes}
            onChange={(e) => si.setNotes(e.target.value)} placeholder="Optionale Notizen zur Anfrage..." data-testid="inquiry-notes" />
        </div>
        <div className="border-l-4 border-l-amber-400 pl-3">
          <label className="form-label text-amber-700">Interne Notizen</label>
          <p className="text-xs text-amber-600 mb-1">Nur intern – steht in keiner Mail und auf keinem Beleg.</p>
          <textarea className="form-input w-full" rows="3" value={si.internalNotes}
            onChange={(e) => si.setInternalNotes(e.target.value)} placeholder="Interne Anmerkungen zur Anfrage..." data-testid="inquiry-internal-notes" />
        </div>
      </div>
    </div>

    {/* Action Buttons */}
    <div className="flex justify-end space-x-3 pb-6">
      <Button type="button" variant="outline" onClick={si.resetForm} data-testid="cancel-inquiry-btn">
        <X className="h-4 w-4 mr-2" />Abbrechen
      </Button>
      <Button type="submit" data-testid="save-inquiry-btn">
        <Save className="h-4 w-4 mr-2" />{si.createForPurchaseMode ? 'Einkaufsanfrage erstellen' : 'Anfrage speichern'}
      </Button>
    </div>
  </form>
);

export default SalesInquiryFormView;
