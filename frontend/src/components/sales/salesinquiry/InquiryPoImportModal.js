import React from 'react';
import { Paperclip } from 'lucide-react';
import { Button } from '../../ui/button';

export const InquiryPoImportModal = ({
  show, purchaseOrder, positions, articles,
  selectedItems, onToggleItem, onSelectAll, onSelectNone,
  importMode, onImportModeChange,
  attachmentSelection = {}, onToggleAttachments, targetCustomerId, importing = false,
  onClose, onImport,
}) => {
  if (!show || !purchaseOrder) return null;

  // Anhänge der Bestellung gehören deren Kunden. Bei einem anderen Zielkunden
  // werden sie beim Import zusätzlich dort hinterlegt.
  const otherCustomer = Boolean(
    targetCustomerId && purchaseOrder.customer_id && targetCustomerId !== purchaseOrder.customer_id,
  );

  return (
    <div className="modal-overlay" data-testid="po-import-modal" onClick={onClose}>
      <div className="modal max-w-4xl" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <h3 className="modal-title">
            Positionen aus Bestellung importieren
          </h3>
          <p className="text-sm text-gray-500 mt-1">
            {purchaseOrder.order_number} &bull; {purchaseOrder.customer_name}
            {purchaseOrder.created_at && ` • ${new Date(purchaseOrder.created_at).toLocaleDateString('de-DE')}`}
          </p>
        </div>
        <div className="modal-body">
          {/* Import-Modus Auswahl */}
          <div className="bg-gray-50 border rounded-lg p-3 mb-4">
            <label className="form-label text-sm font-medium mb-2">Import-Modus</label>
            <div className="flex gap-4">
              <label className="flex items-center gap-2 cursor-pointer">
                <input
                  type="radio"
                  name="importMode"
                  value="replace"
                  checked={importMode === 'replace'}
                  onChange={() => onImportModeChange('replace')}
                  className="text-[#86154B]"
                />
                <span className="text-sm">
                  <strong>Ersetzen</strong> - Bestehende Positionen werden ersetzt
                </span>
              </label>
              <label className="flex items-center gap-2 cursor-pointer">
                <input
                  type="radio"
                  name="importMode"
                  value="add"
                  checked={importMode === 'add'}
                  onChange={() => onImportModeChange('add')}
                  className="text-[#86154B]"
                />
                <span className="text-sm">
                  <strong>Hinzuf&uuml;gen</strong> - Zu bestehenden Positionen erg&auml;nzen
                </span>
              </label>
            </div>
          </div>

          {importMode === 'replace' && positions.length > 0 && positions[0].article_id && (
            <div className="bg-amber-50 border border-amber-200 rounded-lg p-3 mb-4">
              <p className="text-sm text-amber-700">
                <strong>Hinweis:</strong> Die ausgew&auml;hlten Positionen ersetzen alle {positions.length} bestehenden Position(en) in dieser Anfrage.
              </p>
            </div>
          )}

          {importMode === 'add' && (
            <div className="bg-green-50 border border-green-200 rounded-lg p-3 mb-4">
              <p className="text-sm text-green-700">
                <strong>Hinweis:</strong> Die ausgew&auml;hlten Positionen werden zu den bestehenden {positions.length} Position(en) hinzugef&uuml;gt.
              </p>
            </div>
          )}

          <div className="flex items-center justify-between mb-3">
            <span className="text-sm font-medium">
              {selectedItems.length} von {purchaseOrder.items.length} Position(en) ausgew&auml;hlt
            </span>
            <div className="flex gap-2">
              <Button type="button" size="sm" variant="outline" onClick={onSelectAll}>
                Alle ausw&auml;hlen
              </Button>
              <Button type="button" size="sm" variant="outline" onClick={onSelectNone}>
                Keine ausw&auml;hlen
              </Button>
            </div>
          </div>

          <div className="border rounded-lg divide-y max-h-96 overflow-auto">
            {purchaseOrder.items.map((item, idx) => {
              const variantExistsInPositions = item.variant_id && positions.some(pos => pos.variant_id === item.variant_id);

              return (
                <div
                  key={item.id || idx}
                  className={`${selectedItems.includes(idx) ? 'bg-blue-50' : ''} ${
                    variantExistsInPositions ? 'border-l-4 border-l-green-500' : ''
                  }`}
                >
                <label className="flex items-start gap-3 p-3 pb-2 cursor-pointer hover:bg-gray-50">
                  <input
                    type="checkbox"
                    checked={selectedItems.includes(idx)}
                    onChange={() => onToggleItem(idx)}
                    className="mt-1 rounded"
                  />
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="font-medium">Position {item.position_number || idx + 1}</span>
                      <span className="text-sm text-gray-600">&bull; {item.article_name}</span>
                      {item.variant_number && (
                        <span className="text-xs text-gray-500">({item.variant_number}{(() => {
                          const art = articles.find(a => a.variants?.some(v => v.id === item.variant_id));
                          const vrnt = art?.variants?.find(v => v.id === item.variant_id);
                          return vrnt?.article_number_7 ? ` – ${vrnt.article_number_7}` : '';
                        })()})</span>
                      )}
                      {variantExistsInPositions && (
                        <span className="text-xs bg-green-100 text-green-700 px-2 py-0.5 rounded-full font-medium">
                          &#10003; Artikel vorhanden &rarr; wird als RPT-Info erg&auml;nzt
                        </span>
                      )}
                    </div>
                    <div className="grid grid-cols-5 gap-2 mt-2 text-xs text-gray-600">
                      <div>
                        <span className="text-gray-400">Menge:</span>{' '}
                        {item.quantity?.toLocaleString('de-DE') || '-'} Stk
                      </div>
                      <div>
                        <span className="text-gray-400">Preis/1000:</span>{' '}
                        {item.price_per_1000 || item.purchase_price_per_1000
                          ? `${(item.price_per_1000 || item.purchase_price_per_1000).toFixed(2)} €`
                          : '-'}
                      </div>
                      <div>
                        <span className="text-gray-400">Material:</span>{' '}
                        {item.material || '-'}
                      </div>
                      <div>
                        <span className="text-gray-400">Ma&szlig;e:</span>{' '}
                        {item.width && item.length ? `${item.width}x${item.length} mm` : '-'}
                        {item.bottom_width ? ` | B.u.: ${item.bottom_width}` : ''}
                        {item.bottom_fold ? ` | Bodenf.: ${item.bottom_fold}` : ''}
                        {item.header_size ? ` | Header: ${item.header_size}` : ''}
                        {item.side_pocket ? ` | Seit.: ${item.side_pocket}` : ''}
                        {item.folds ? ` | Falten: ${item.folds}` : ''}
                        {item.flap ? ` | Klappe: ${item.flap}` : ''}
                      </div>
                      <div>
                        <span className="text-gray-400">Lieferant:</span>{' '}
                        {item.supplier_name || '-'}
                      </div>
                    </div>
                  </div>
                </label>

                {/* Anh&auml;nge der Bestellposition: Uebernahme abfragen.
                    Bewusst AUSSERHALB des Positions-Labels — eine Checkbox in
                    einem fremden <label> wuerde beim Klick auch dessen Checkbox
                    umschalten. */}
                {item.attachments?.length > 0 && (
                      <div className="mx-3 mb-3 ml-10 bg-blue-50 border border-blue-200 rounded p-2">
                        <label className="flex items-start gap-2 cursor-pointer">
                          <input
                            type="checkbox"
                            checked={Boolean(attachmentSelection[idx])}
                            disabled={!targetCustomerId}
                            onChange={() => onToggleAttachments(idx)}
                            className="mt-0.5 rounded"
                            data-testid={`po-import-attachments-${idx}`}
                          />
                          <span className="text-xs text-blue-900">
                            <strong>
                              {item.attachments.length === 1
                                ? 'Anhang mit übernehmen?'
                                : `${item.attachments.length} Anhänge mit übernehmen?`}
                            </strong>
                            <span className="block text-blue-700 mt-0.5">
                              <Paperclip className="inline h-3 w-3 mr-1" />
                              {item.attachments
                                .map((a) => a.display_name || a.filename)
                                .join(', ')}
                            </span>
                            {!targetCustomerId && (
                              <span className="block text-amber-700 mt-0.5">
                                Bitte zuerst einen Kunden auswählen
                              </span>
                            )}
                            {targetCustomerId && otherCustomer && (
                              <span className="block text-blue-700 mt-0.5">
                                Die Datei wird zusätzlich beim Kunden dieser Anfrage hinterlegt.
                              </span>
                            )}
                          </span>
                        </label>
                      </div>
                )}
                </div>
              );
            })}
          </div>
        </div>
        <div className="modal-footer">
          <Button type="button" variant="ghost" onClick={onClose}>
            Abbrechen
          </Button>
          <Button
            type="button"
            onClick={onImport}
            disabled={selectedItems.length === 0 || importing}
            data-testid="po-import-confirm-btn"
          >
            {importing
              ? 'Wird importiert…'
              : `${selectedItems.length} Position(en) ${importMode === 'add' ? 'hinzufügen' : 'importieren'}`}
          </Button>
        </div>
      </div>
    </div>
  );
};
