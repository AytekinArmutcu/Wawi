import React from 'react';
import { StatusBadge } from '../../shared/StatusBadge';

const formatCurrency = (amount) => new Intl.NumberFormat('de-DE', { style: 'currency', currency: 'EUR' }).format(amount);
const formatDate = (dateString) => (dateString ? new Date(dateString).toLocaleDateString('de-DE') : '–');

const DocumentsHistorySection = ({ documentsData }) => (
  <div className="bg-white shadow rounded-lg p-6">
    <h3 className="text-lg font-medium mb-4">Historie der Druckdaten</h3>
    {documentsData ? (
      documentsData.documents.length > 0 ? (
        <div className="overflow-x-auto">
          <table className="min-w-full table-auto">
            <thead>
              <tr className="bg-gray-50">
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Typ</th>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Nummer</th>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Datum</th>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Status</th>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Betrag</th>
              </tr>
            </thead>
            <tbody className="bg-white divide-y divide-gray-200">
              {documentsData.documents.map((doc, index) => (
                <tr key={index}>
                  <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-900">
                    {doc.type === 'invoice' ? 'Rechnung' : doc.type === 'credit_note' ? 'Gutschrift' : 'Pickliste'}
                  </td>
                  <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-900">{doc.number}</td>
                  <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-900">{formatDate(doc.date)}</td>
                  <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-900">{doc.status ? <StatusBadge status={doc.status} /> : '–'}</td>
                  <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-900">
                    {/* null: ohne Buchhaltungsrecht liefert der Server keinen Betrag. */}
                    {doc.amount == null || doc.amount === 0 ? '–' : formatCurrency(doc.amount)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="text-gray-500">Keine Dokumente gefunden</p>
      )
    ) : (
      <div className="text-center py-4">Laden...</div>
    )}
  </div>
);

export default DocumentsHistorySection;
