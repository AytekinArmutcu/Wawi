import React from 'react';
import { StatusBadge, VorgangBadge } from '../../shared/StatusBadge';
import { useVorgaenge } from '../../shared/useVorgaenge';

const SalesInquiryStatusCard = ({ inquiry }) => {
  const vorgaenge = useVorgaenge([inquiry.project_number]);
  return (
  <div className="card">
    <div className="card-body">
      <div className="grid grid-cols-4 gap-4">
        <div>
          <p className="text-sm text-gray-600">Status</p>
          <StatusBadge status={inquiry.status} form="detail" />
          <div className="mt-1"><VorgangBadge stufe={vorgaenge[inquiry.project_number]} /></div>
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
};

export default SalesInquiryStatusCard;
