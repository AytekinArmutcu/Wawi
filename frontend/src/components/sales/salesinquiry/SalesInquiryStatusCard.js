import React from 'react';
import { BelegStatus } from '../../shared/BelegStatusFeld';
import { useVorgaenge } from '../../shared/useVorgaenge';

const SalesInquiryStatusCard = ({ inquiry }) => {
  const vorgaenge = useVorgaenge([inquiry.project_number]);
  return (
  <div className="card">
    <div className="card-body">
      {/* Fünf Spalten: die Kundenreferenz steht mit in der Reihe (seit 2026-11-27,
          vorher in einer eigenen Zeile darunter). */}
      <div className="grid grid-cols-5 gap-4">
        <div>
          <p className="text-sm text-gray-600">Status</p>
          <BelegStatus status={inquiry.status} stufe={vorgaenge[inquiry.project_number]} projekt={inquiry.project_number} belegart="Anfrage" form="detail" />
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
        {/* Geändert wird über „Bearbeiten“ (Formular), CLAUDE.md §5.13. */}
        <div className="min-w-0">
          <p className="text-sm text-gray-600">Kundenreferenz</p>
          <p className="font-medium break-words" data-testid="inquiry-customer-reference-anzeige">{inquiry.customer_reference || '–'}</p>
        </div>
      </div>
    </div>
  </div>
  );
};

export default SalesInquiryStatusCard;
