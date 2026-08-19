import React from 'react';
import { Plus } from 'lucide-react';
import { Button } from '../../ui/button';
import { useTableSort, SortableTh, creatorSortName } from '../../shared/useTableSort';

const STATUS_LABELS = {
  pending: 'Ausstehend', ordered: 'Bestellt',
  completed: 'Abgeschlossen', cancelled: 'Storniert', quoted: 'Angeboten'
};

const STATUS_COLORS = {
  pending: 'bg-yellow-100 text-yellow-800',
  ordered: 'bg-blue-100 text-blue-800',
  completed: 'bg-green-100 text-green-800'
};

const InquiriesListTable = ({ filteredInquiries, folders, users, assignToFolder, getUserShortName, navigate }) => {
  const sort = useTableSort(filteredInquiries, {
    inquiry_number: (i) => i.inquiry_number,
    sales_inquiry: (i) => i.sales_inquiry_number,
    customer: (i) => i.customer_name,
    folder: (i) => folders.find((f) => f.id === i.folder_id)?.name,
    positions: (i) => i.items?.length || 0,
    status: (i) => i.status,
    created: (i) => i.created_at,
    creator: (i) => creatorSortName(users, i.created_by),
  }, 'created', 'desc');

  return (
  <div className="card">
    <div className="card-body">
      {filteredInquiries.length > 0 ? (
        <div className="overflow-x-auto">
          <table className="min-w-full">
            <thead>
              <tr className="border-b">
                <SortableTh sort={sort} columnKey="inquiry_number" className="text-left py-3 px-4">Anfrage-Nr.</SortableTh>
                <SortableTh sort={sort} columnKey="sales_inquiry" className="text-left py-3 px-4">Von Verkauf</SortableTh>
                <SortableTh sort={sort} columnKey="customer" className="text-left py-3 px-4">Kunde</SortableTh>
                <SortableTh sort={sort} columnKey="folder" className="text-left py-3 px-4">Ordner</SortableTh>
                <SortableTh sort={sort} columnKey="positions" className="text-left py-3 px-4">Positionen</SortableTh>
                <SortableTh sort={sort} columnKey="status" className="text-left py-3 px-4">Status</SortableTh>
                <SortableTh sort={sort} columnKey="created" className="text-left py-3 px-4">Erstellt</SortableTh>
                <SortableTh sort={sort} columnKey="creator" className="text-left py-3 px-4">Vertreter</SortableTh>
              </tr>
            </thead>
            <tbody>
              {sort.sorted.map(inquiry => (
                <tr key={inquiry.id} className="border-b hover:bg-gray-50 cursor-pointer"
                  onClick={() => navigate(`/purchase/inquiries/${inquiry.id}`)}>
                  <td className="py-3 px-4 font-mono">{inquiry.inquiry_number}</td>
                  <td className="py-3 px-4 text-sm text-gray-600">{inquiry.sales_inquiry_number || '-'}</td>
                  <td className="py-3 px-4">{inquiry.customer_name}</td>
                  <td className="py-3 px-4" onClick={(e) => e.stopPropagation()}>
                    <select className="text-sm border rounded px-2 py-1" value={inquiry.folder_id || ''}
                      onChange={(e) => assignToFolder(inquiry.id, e.target.value || null)}>
                      <option value="">Kein Ordner</option>
                      {folders.map(f => <option key={f.id} value={f.id}>{f.name}</option>)}
                    </select>
                  </td>
                  <td className="py-3 px-4">{inquiry.items?.length || 0}</td>
                  <td className="py-3 px-4">
                    <span className={`px-2 py-1 text-xs rounded ${STATUS_COLORS[inquiry.status] || 'bg-red-100 text-red-800'}`}>
                      {STATUS_LABELS[inquiry.status] || inquiry.status}
                    </span>
                  </td>
                  <td className="py-3 px-4 text-sm text-gray-600">{new Date(inquiry.created_at).toLocaleDateString('de-DE')}</td>
                  <td className="py-3 px-4">
                    <span className="inline-flex items-center justify-center w-8 h-8 rounded-full bg-primary/10 text-primary text-xs font-bold"
                      title={users.find(u => u.id === inquiry.created_by)?.email || ''}>
                      {getUserShortName(inquiry.created_by)}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="text-center py-12 text-gray-500">
          <p>Keine Einkaufsanfragen gefunden</p>
          <Button className="mt-4" onClick={() => navigate('/sales/inquiries?createForPurchase=true')}>
            <Plus className="h-4 w-4 mr-2" />Erste Anfrage erstellen
          </Button>
        </div>
      )}
    </div>
  </div>
  );
};

export default InquiriesListTable;
