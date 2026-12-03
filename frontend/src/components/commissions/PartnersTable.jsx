import React from 'react';
import { Users, FileText, Edit, Trash2, Mail, Phone } from 'lucide-react';

const AddressCell = ({ partner }) => {
  if (!partner.street && !partner.city) return '-';
  return (
    <>
      {partner.street && `${partner.street} ${partner.house_number || ''}`}
      {partner.street && partner.city && <br />}
      {partner.postal_code && `${partner.postal_code} `}{partner.city}
    </>
  );
};

export const PartnersTable = ({ partners, onEdit, onDelete, onReport }) => (
  <div className="card">
    <div className="card-body p-0 overflow-x-auto">
      <table className="table">
        <thead>
          <tr>
            <th>Name</th>
            <th>Firma</th>
            <th>Adresse</th>
            <th>Kontakt</th>
            <th>USt-ID-Nr.</th>
            <th>Provision</th>
            <th>Status</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          {partners.map((partner) => (
            <tr key={partner.id} data-testid={`partner-row-${partner.id}`}>
              <td className="font-medium">{partner.name}</td>
              <td className="text-gray-600">{partner.company || '-'}</td>
              <td className="text-sm text-gray-600"><AddressCell partner={partner} /></td>
              <td className="text-sm">
                {partner.email && <div className="flex items-center gap-1 text-gray-600"><Mail className="h-3 w-3" />{partner.email}</div>}
                {partner.phone && <div className="flex items-center gap-1 text-gray-600"><Phone className="h-3 w-3" />{partner.phone}</div>}
              </td>
              <td className="text-sm font-mono text-gray-600">{partner.vat_id || '-'}</td>
              <td className="text-sm">
                <div className="text-green-700 font-medium">Neukunden: {partner.commission_rate_new ?? partner.commission_rate ?? 3}%</div>
                <div className="text-blue-700 font-medium">Bestand: {partner.commission_rate_existing ?? 1}%</div>
              </td>
              <td>
                <span className={`badge ${partner.is_active ? 'badge-success' : 'badge-error'}`}>
                  {partner.is_active ? 'Aktiv' : 'Inaktiv'}
                </span>
              </td>
              <td>
                <div className="flex space-x-1">
                  <button onClick={() => onReport(partner)} className="btn btn-sm btn-secondary" title="Report"><FileText className="h-3 w-3" /></button>
                  <button onClick={() => onEdit(partner)} className="btn btn-sm btn-secondary" data-testid={`edit-partner-${partner.id}`}><Edit className="h-3 w-3" /></button>
                  <button onClick={() => onDelete(partner.id)} className="btn btn-sm btn-danger" data-testid={`delete-partner-${partner.id}`}><Trash2 className="h-3 w-3" /></button>
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {partners.length === 0 && (
        <div className="text-center py-12">
          <Users className="h-16 w-16 mx-auto mb-4 text-gray-300" />
          <h3 className="text-lg font-medium text-gray-900 mb-2">Keine Vertriebspartner gefunden</h3>
          <p className="text-gray-500">Fügen Sie Ihren ersten Vertriebspartner hinzu.</p>
        </div>
      )}
    </div>
  </div>
);
