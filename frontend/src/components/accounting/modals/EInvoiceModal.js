import React, { useState } from 'react';
import { Download, CheckCircle, AlertCircle, Loader2 } from 'lucide-react';

const EInvoiceModal = ({ invoice, formats, onDownload, onClose }) => {
  const [loadingFormat, setLoadingFormat] = useState(null);

  const handleClick = async (format) => {
    if (loadingFormat) return;
    setLoadingFormat(format);
    try {
      await onDownload(invoice.id, invoice.invoice_number, format);
    } finally {
      setLoadingFormat(null);
    }
  };

  return (
    <div className="modal-overlay" onClick={(e) => { if (e.target === e.currentTarget && !loadingFormat) onClose(); }} data-testid="einvoice-modal">
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header"><h3 className="modal-title">E-Rechnung generieren - {invoice.invoice_number}</h3></div>
        <div className="modal-body space-y-4">
          <div className="bg-blue-50 p-4 rounded-lg border-l-4 border-blue-400">
            <h4 className="font-semibold text-blue-800 mb-2">Deutsche E-Rechnung Standards</h4>
            <p className="text-blue-700 text-sm">Wählen Sie das gewünschte E-Rechnung-Format. Die Datei wird automatisch heruntergeladen.</p>
          </div>
          <div className="space-y-3">
            {formats.map((format) => (
              <div key={format.value} className="border border-gray-200 rounded-lg p-4 hover:bg-gray-50">
                <div className="flex items-start justify-between">
                  <div className="flex-1">
                    <h5 className="font-semibold text-gray-900 mb-1">{format.label}</h5>
                    <p className="text-sm text-gray-600 mb-3">{format.description}</p>
                    {format.value === 'xrechnung' && (<div className="text-xs text-gray-500 bg-gray-100 p-2 rounded"><strong>Format:</strong> Reine XML-Datei<br /><strong>Verwendung:</strong> Öffentliche Auftraggeber, B2G<br /><strong>Standard:</strong> EN 16931 konform</div>)}
                    {format.value === 'zugferd' && (<div className="text-xs text-gray-500 bg-gray-100 p-2 rounded"><strong>Format:</strong> PDF mit eingebetteter XML<br /><strong>Verwendung:</strong> B2B Geschäftsverkehr<br /><strong>Standard:</strong> ZUGFeRD 2.0 / Factur-X</div>)}
                  </div>
                  <button
                    onClick={() => handleClick(format.value)}
                    disabled={!!loadingFormat}
                    className="btn btn-primary ml-4 disabled:opacity-60"
                    data-testid={`einvoice-download-${format.value}`}
                  >
                    {loadingFormat === format.value ? (
                      <><Loader2 className="h-4 w-4 mr-2 animate-spin" /> Wird erstellt...</>
                    ) : (
                      <><Download className="h-4 w-4 mr-2" /> Download {format.value === 'xrechnung' ? 'XML' : 'PDF'}</>
                    )}
                  </button>
                </div>
              </div>
            ))}
          </div>
          <div className="border-t pt-4">
            <h5 className="font-semibold text-gray-900 mb-2">Status der E-Rechnung</h5>
            <div className="grid grid-cols-2 gap-4">
              <div className="flex items-center">
                {invoice.e_invoice_generated ? <CheckCircle className="h-5 w-5 text-green-600 mr-2" /> : <AlertCircle className="h-5 w-5 text-gray-400 mr-2" />}
                <span className={`text-sm ${invoice.e_invoice_generated ? 'text-green-700' : 'text-gray-600'}`}>XRechnung {invoice.e_invoice_generated ? 'generiert' : 'nicht generiert'}</span>
              </div>
              <div className="flex items-center">
                {invoice.zugferd_generated ? <CheckCircle className="h-5 w-5 text-green-600 mr-2" /> : <AlertCircle className="h-5 w-5 text-gray-400 mr-2" />}
                <span className={`text-sm ${invoice.zugferd_generated ? 'text-green-700' : 'text-gray-600'}`}>ZUGFeRD {invoice.zugferd_generated ? 'generiert' : 'nicht generiert'}</span>
              </div>
            </div>
          </div>
          <div className="bg-yellow-50 p-4 rounded-lg border-l-4 border-yellow-400">
            <h5 className="font-semibold text-yellow-800 mb-1">Wichtiger Hinweis</h5>
            <p className="text-yellow-700 text-sm">Stellen Sie sicher, dass alle Kundendaten vollständig sind.</p>
          </div>
        </div>
        <div className="modal-footer">
          <button onClick={onClose} disabled={!!loadingFormat} className="btn btn-secondary disabled:opacity-60">Schließen</button>
        </div>
      </div>
    </div>
  );
};

export default EInvoiceModal;
