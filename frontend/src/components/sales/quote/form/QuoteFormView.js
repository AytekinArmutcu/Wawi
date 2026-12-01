import React from 'react';
import { Plus, Save, X } from 'lucide-react';
import { Button } from '../../../ui/button';
import { Input } from '../../../ui/input';
import QuotePositionForm from './QuotePositionForm';
import useQuoteForm from './useQuoteForm';
import { kundenName } from '../../../../utils/kundenAuswahl';
import KundenreferenzFeld from '../../../shared/KundenreferenzFeld';
import InteressentSchnellanlage from '../../../shared/InteressentSchnellanlage';
import VerkaeuferFeld from '../../../shared/VerkaeuferFeld';

/**
 * Formular „Neues Angebot" — Shell nach dem Muster von `SalesInquiryFormView`.
 * Der gesamte State liegt im Hook `useQuoteForm`; der Hook wird hier und nicht
 * auf der Angebotsseite aufgerufen, damit die Stammdaten erst geladen werden,
 * wenn das Formular tatsächlich geöffnet ist.
 */
const QuoteFormView = ({ apiClient, toast, onClose, duplicateFrom, stockArticleId }) => {
  const qf = useQuoteForm({ apiClient, toast, onClose, duplicateFrom, stockArticleId });

  if (qf.loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary"></div>
      </div>
    );
  }

  return (
  <form onSubmit={qf.handleSubmit} className="space-y-6">
    {qf.sourceQuote ? (
      <div className="bg-amber-50 border border-amber-200 rounded-lg p-4" data-testid="quote-duplicate-hint">
        <p className="text-sm text-amber-900">
          <strong>Kopie von {qf.sourceQuote.quote_number}:</strong> Passen Sie an,
          was diesmal anders ist. Beim Speichern entsteht ein eigenständiges
          Angebot mit neuer Nummer und eigener Projektnummer — das Original
          bleibt unverändert.
        </p>
      </div>
    ) : stockArticleId ? (
      <div className="bg-emerald-50 border border-emerald-200 rounded-lg p-4" data-testid="quote-stock-hint">
        <p className="text-sm text-emerald-900">
          <strong>Angebot über Lagerware:</strong> Produkt, Spezifikation und
          Festpreis sind übernommen — tragen Sie noch Kunde und Menge ein. Die
          Ware wird nicht bestellt, sondern nach der Freigabe über die
          Auftragsbestätigung aus dem Lager entnommen.
        </p>
      </div>
    ) : (
      <div className="bg-blue-50 border border-blue-200 rounded-lg p-4">
        <p className="text-sm text-blue-800">
          <strong>Neues Angebot:</strong> Erfassen Sie hier alle Daten direkt — ohne
          vorherige Anfrage. Freigabe, Bestellung und Auftragsbestätigung laufen
          danach wie gewohnt.
        </p>
      </div>
    )}

    {/* Kunde und Ordner */}
    <div className="card">
      <div className="card-header">
        <h3 className="card-title">Kunde und Ordner</h3>
      </div>
      <div className="card-body space-y-4">
        <div className="relative" onClick={(e) => e.stopPropagation()}>
          <label className="form-label">Kunde auswählen *</label>
          <Input
            type="text" className="form-input w-full"
            value={qf.customerSearchTerm}
            onChange={(e) => {
              qf.setCustomerSearchTerm(e.target.value);
              qf.setShowCustomerDropdown(true);
              if (!e.target.value) qf.selectCustomer({ id: '' });
            }}
            onFocus={() => { qf.schliesseAlleListen(); qf.setShowCustomerDropdown(true); }}
            placeholder="Kunde suchen (Name, Firma, Nummer)..."
            required
            data-testid="quote-customer-search-input"
          />
          {qf.showCustomerDropdown && (
            <div className="absolute z-50 w-full mt-1 bg-white border rounded-lg shadow-lg max-h-60 overflow-y-auto" onClick={(e) => e.stopPropagation()}>
              {qf.getFilteredCustomers().map((customer) => (
                <div key={customer.id} className="p-3 hover:bg-gray-50 cursor-pointer border-b last:border-b-0"
                  onClick={() => qf.selectCustomer(customer)}>
                  <div className="flex items-center gap-2">
                    <p className="font-medium text-sm">{kundenName(customer)}</p>
                    {customer.customer_type === 'interessent' && (
                      <span className="text-[10px] px-1.5 py-0.5 rounded-full bg-amber-100 text-amber-700 font-medium">Interessent</span>
                    )}
                  </div>
                  <p className="text-xs text-gray-500">#{customer.customer_number}</p>
                </div>
              ))}
              {qf.customerSearchTerm.trim() && !qf.customers.some((c) =>
                kundenName(c).toLowerCase() === qf.customerSearchTerm.trim().toLowerCase()
              ) && (
                <div className="p-3 hover:bg-amber-50 cursor-pointer border-t bg-amber-50/50" onClick={qf.quickCreateCustomer}>
                  <p className="font-medium text-sm text-amber-800">+ "{qf.customerSearchTerm.trim()}" als Interessent anlegen</p>
                  <p className="text-xs text-amber-600">Anschrift optional – im nächsten Schritt</p>
                </div>
              )}
            </div>
          )}
        </div>
        {qf.sourceQuote && (
          <p className="text-xs text-gray-500 -mt-2">
            Der Kunde lässt sich wechseln — Positionsanhänge werden dann in dessen Ablage kopiert.
          </p>
        )}
        <div>
          <label className="form-label">Ordner (optional)</label>
          <select className="form-input w-full" value={qf.selectedFolder}
            onChange={(e) => qf.setSelectedFolder(e.target.value)}
            data-testid="quote-folder-select">
            <option value="">Kein Ordner</option>
            {qf.folders.map((folder) => <option key={folder.id} value={folder.id}>{folder.name}</option>)}
          </select>
        </div>
        <KundenreferenzFeld value={qf.customerReference} onChange={qf.setCustomerReference}
          testId="quote-customer-reference" />
        <VerkaeuferFeld editing value={qf.sellerId} users={qf.mitarbeiter}
          onChange={qf.setSellerId} testId="quote-form-seller" />
      </div>
    </div>
    <InteressentSchnellanlage open={qf.schnellanlageOffen} firma={qf.customerSearchTerm.trim()}
      apiClient={apiClient} toast={toast}
      onClose={() => qf.setSchnellanlageOffen(false)} onCreated={qf.interessentAngelegt} />

    {/* Positionen */}
    {qf.form.items.map((position, posIndex) => (
      <QuotePositionForm key={position._uid} qf={qf} position={position} posIndex={posIndex} />
    ))}

    <div className="flex justify-center">
      <Button type="button" variant="outline" onClick={qf.addPosition} data-testid="quote-add-position-btn">
        <Plus className="h-4 w-4 mr-2" />Weitere Position hinzufügen
      </Button>
    </div>

    {/* Notizen */}
    <div className="card">
      <div className="card-header"><h3 className="card-title">Notizen</h3></div>
      <div className="card-body space-y-4">
        <div>
          <label className="form-label">Notizen (erscheinen auf dem Angebot)</label>
          <textarea className="form-input w-full" rows="3" value={qf.notes}
            onChange={(e) => qf.setNotes(e.target.value)}
            placeholder="Optionale Notizen zum Angebot..." data-testid="quote-notes" />
        </div>
        <div>
          <label className="form-label">Interne Notizen</label>
          <textarea className="form-input w-full" rows="2" value={qf.internalNotes}
            onChange={(e) => qf.setInternalNotes(e.target.value)}
            placeholder="Nur intern sichtbar..." data-testid="quote-internal-notes" />
        </div>
      </div>
    </div>

    {/* Summen */}
    <div className="card">
      <div className="card-body">
        <div className="flex justify-end">
          <div className="w-full max-w-xs space-y-1 text-sm">
            <div className="flex justify-between">
              <span className="text-gray-500">Nettobetrag</span>
              <span data-testid="quote-form-subtotal">{(qf.form.subtotal || 0).toFixed(2)} €</span>
            </div>
            <div className="flex justify-between">
              <span className="text-gray-500">{qf.steuerLabel}</span>
              <span>{(qf.form.tax_amount || 0).toFixed(2)} €</span>
            </div>
            <div className="flex justify-between border-t pt-1 font-semibold">
              <span>Gesamtbetrag</span>
              <span data-testid="quote-form-total">{(qf.form.total_amount || 0).toFixed(2)} €</span>
            </div>
          </div>
        </div>
      </div>
    </div>

    {/* Aktionen */}
    <div className="flex justify-end space-x-3 pb-6">
      <Button type="button" variant="outline" onClick={qf.resetForm} data-testid="cancel-quote-btn">
        <X className="h-4 w-4 mr-2" />Abbrechen
      </Button>
      <Button type="submit" disabled={qf.saving} data-testid="save-quote-btn">
        <Save className="h-4 w-4 mr-2" />{qf.saving ? 'Wird gespeichert…' : 'Angebot speichern'}
      </Button>
    </div>
  </form>
  );
};

export default QuoteFormView;
