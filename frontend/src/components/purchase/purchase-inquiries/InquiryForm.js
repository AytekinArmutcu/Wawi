import React from 'react';
import { Plus, Save, X } from 'lucide-react';
import { Button } from '../../ui/button';
import { Input } from '../../ui/input';
import InquiryPositionCard from './InquiryPositionCard';
import { customerLabel } from './usePurchaseInquiries';
import { waehlbareKunden } from '../../../utils/kundenAuswahl';

const InquiryForm = ({
  editingInquiryId, reorderStockArticle, customers, folders,
  selectedCustomer, setSelectedCustomer,
  selectedFolderForNewInquiry, setSelectedFolderForNewInquiry,
  notes, setNotes, internalNotes = '', setInternalNotes, positions,
  articles, mitArtikeln, laedtArtikel, suppliers, productSettings, productTemplates = [],
  articleSearchTerms, setArticleSearchTerms,
  variantSearchTerms, setVariantSearchTerms,
  showArticleDropdown, setShowArticleDropdown,
  showVariantDropdown, setShowVariantDropdown,
  addPosition, removePosition, updatePosition, updatePositionFields,
  selectArticle, selectVariant,
  setAttachments, apiClient, toast,
  saveInquiry, resetForm
}) => (
  <div className="card">
    <div className="card-header flex justify-between items-center">
      <h2 className="card-title">
        {reorderStockArticle ? 'Lagerware nachbestellen'
          : editingInquiryId ? 'Einkaufsanfrage bearbeiten' : 'Neue Einkaufsanfrage'}
      </h2>
      <Button variant="ghost" size="sm" onClick={resetForm}><X className="h-4 w-4" /></Button>
    </div>
    <div className="card-body space-y-6">
      {/* Customer & Folder */}
      <div className="grid grid-cols-3 gap-4">
        <div>
          <label className="form-label">Kunde *</label>
          {reorderStockArticle ? (
            /* Nachbestellung: Empfänger ist zwingend das eigene Lager — nur so
               landet die Ware nach dem Wareneingang wieder im Lagerbestand.
               Eine Auswahl anzubieten hieße, einen falschen Weg zu erlauben. */
            <>
              <div className="form-input bg-gray-50 text-gray-700 cursor-not-allowed"
                   data-testid="inquiry-customer-locked">
                {/* Der Lager-Kunde muss nicht in der geladenen Kundenliste
                    stehen (höchstens 2.000, neueste zuerst) – dann gilt der
                    Name, den die Nachbestellung mitbringt. */}
                {customerLabel(customers.find(c => c.id === selectedCustomer))
                  || reorderStockArticle.customer_name} (Eigenes Lager)
              </div>
              <p className="text-[11px] text-gray-500 mt-1">
                Nachbestellungen laufen immer auf das eigene Lager.
              </p>
            </>
          ) : (
            <select
              className="form-input"
              value={selectedCustomer}
              onChange={(e) => setSelectedCustomer(e.target.value)}
              data-testid="inquiry-customer-select"
            >
              <option value="">Kunde auswählen...</option>
              {/* `customerLabel`, weil ein Kunde kein Feld `name` hat — das
                  Dropdown zeigte sonst für jeden Eintrag leeren Text. */}
              {waehlbareKunden(customers, selectedCustomer).map(c => (
                <option key={c.id} value={c.id}>
                  {customerLabel(c)}{c.is_internal_warehouse ? ' (Eigenes Lager)' : ''}
                </option>
              ))}
            </select>
          )}
        </div>
        <div>
          <label className="form-label">Ordner</label>
          <select className="form-input" value={selectedFolderForNewInquiry} onChange={(e) => setSelectedFolderForNewInquiry(e.target.value)}>
            <option value="">Kein Ordner</option>
            {folders.map(f => <option key={f.id} value={f.id}>{f.name}</option>)}
          </select>
        </div>
        <div>
          {/* Geht in die Mail an jeden angeschriebenen Lieferanten und ins
              Angebot (CLAUDE.md §5.1d). */}
          <label className="form-label">Notizen (gehen an Lieferant und Angebot)</label>
          <Input value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Allgemeine Notizen..." />
        </div>
      </div>

      <div className="border-l-4 border-l-amber-400 pl-3">
        <label className="form-label text-amber-700">Interne Notizen</label>
        <p className="text-xs text-amber-600 mb-1">Nur intern – steht in keiner Mail und auf keinem Beleg.</p>
        <textarea className="form-input w-full" rows="3" value={internalNotes}
          onChange={(e) => setInternalNotes(e.target.value)}
          placeholder="Interne Anmerkungen zur Anfrage..." data-testid="purchase-inquiry-internal-notes" />
      </div>

      {/* Positions */}
      <div className="space-y-4">
        <div className="flex justify-between items-center">
          <h3 className="font-semibold">Positionen</h3>
          <Button variant="outline" size="sm" onClick={addPosition}>
            <Plus className="h-4 w-4 mr-1" />Position hinzufügen
          </Button>
        </div>
        {positions.map((position, index) => (
          <InquiryPositionCard key={index}
            position={position} index={index} positionsCount={positions.length}
            articles={articles} mitArtikeln={mitArtikeln} laedtArtikel={laedtArtikel} suppliers={suppliers} productSettings={productSettings} productTemplates={productTemplates}
            articleSearchTerms={articleSearchTerms} setArticleSearchTerms={setArticleSearchTerms}
            variantSearchTerms={variantSearchTerms} setVariantSearchTerms={setVariantSearchTerms}
            showArticleDropdown={showArticleDropdown} setShowArticleDropdown={setShowArticleDropdown}
            showVariantDropdown={showVariantDropdown} setShowVariantDropdown={setShowVariantDropdown}
            updatePosition={updatePosition} updatePositionFields={updatePositionFields} removePosition={removePosition}
            selectArticle={selectArticle} selectVariant={selectVariant}
            customerId={selectedCustomer} apiClient={apiClient} toast={toast}
            setAttachments={setAttachments}
          />
        ))}
      </div>

      {/* Save */}
      <div className="flex justify-end gap-2 pt-4 border-t">
        <Button variant="outline" onClick={resetForm}>Abbrechen</Button>
        <Button onClick={saveInquiry}>
          <Save className="h-4 w-4 mr-2" />{editingInquiryId ? 'Aktualisieren' : 'Speichern'}
        </Button>
      </div>
    </div>
  </div>
);

export default InquiryForm;
