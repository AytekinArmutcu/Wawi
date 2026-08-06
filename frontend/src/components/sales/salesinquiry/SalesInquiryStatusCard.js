import React from 'react';

const SalesInquiryStatusCard = ({ inquiry }) => (
  <div className="card">
    <div className="card-body">
      <div className="grid grid-cols-4 gap-4">
        <div>
          <p className="text-sm text-gray-600">Status</p>
          <span className={`inline-block px-3 py-1 mt-1 rounded-full text-sm font-medium ${
            inquiry.status === 'draft' ? 'bg-gray-100 text-gray-800' :
            inquiry.status === 'sent' ? 'bg-blue-100 text-blue-800' :
            inquiry.status === 'accepted' ? 'bg-green-100 text-green-800' :
            inquiry.status === 'in_purchase' ? 'bg-purple-100 text-purple-800' :
            inquiry.status === 'quoted' ? 'bg-indigo-100 text-indigo-800' :
            inquiry.status === 'ordered' ? 'bg-teal-100 text-teal-800' :
            inquiry.status === 'rejected' ? 'bg-red-100 text-red-800' :
            'bg-gray-100 text-gray-800'
          }`}>
            {inquiry.status === 'draft' ? 'Entwurf' :
             inquiry.status === 'sent' ? 'Versendet' :
             inquiry.status === 'accepted' ? 'Angenommen' :
             inquiry.status === 'in_purchase' ? 'Im Einkauf' :
             inquiry.status === 'quoted' ? 'Angeboten' :
             inquiry.status === 'ordered' ? 'Bestellt' :
             inquiry.status === 'rejected' ? 'Abgelehnt' : inquiry.status}
          </span>
        </div>
        <div>
          <p className="text-sm text-gray-600">Erstellt am</p>
          <p className="font-medium">{new Date(inquiry.created_at).toLocaleDateString('de-DE')}</p>
        </div>
        <div>
          <p className="text-sm text-gray-600">Anzahl Positionen</p>
          <p className="font-medium">{inquiry.items?.length || 0}</p>
        </div>
        <div>
          <p className="text-sm text-gray-600">Letzte &Auml;nderung</p>
          <p className="font-medium">
            {inquiry.updated_at ? new Date(inquiry.updated_at).toLocaleDateString('de-DE') : '-'}
          </p>
        </div>
      </div>
    </div>
  </div>
);

export default SalesInquiryStatusCard;
