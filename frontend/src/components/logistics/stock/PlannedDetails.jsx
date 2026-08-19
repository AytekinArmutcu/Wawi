import React from 'react';
import { Undo2 } from 'lucide-react';
import { Button } from '../../ui/button';
import { formatNum, formatDateTime } from './stockFormat';

/** Detail-Ansicht einer geplanten (reservierten) Auslagerung. */
const PlannedDetails = ({ planned, onCancelPlan }) => (
  <div className="border-t border-amber-200 bg-amber-50/40 px-4 py-3 space-y-3" data-testid={`planned-details-${planned.id}`}>
    <div className="grid grid-cols-2 gap-4">
      <div className="space-y-2">
        <h4 className="text-[11px] font-semibold uppercase tracking-wider text-gray-500">Planung</h4>
        <dl className="text-xs grid grid-cols-[130px_1fr] gap-y-1 gap-x-3">
          <dt className="text-gray-500">Menge</dt>
          <dd className="text-gray-800 font-medium">{formatNum(planned.quantity)} Stk.</dd>
          <dt className="text-gray-500">Empfänger</dt>
          <dd className="text-gray-800">{planned.planned_customer_name || '—'}</dd>
          <dt className="text-gray-500">Versand</dt>
          <dd className="text-gray-800">
            KW {planned.calendar_week}/{planned.calendar_year} · {formatDateTime(planned.scheduled_send_at)}
          </dd>
          <dt className="text-gray-500">In die Pickliste</dt>
          <dd className="text-gray-800">{formatDateTime(planned.handover_at) || '—'}</dd>
          <dt className="text-gray-500">Spediteur</dt>
          <dd className="text-gray-800">{planned.transport_provider || '—'}</dd>
        </dl>
      </div>

      <div className="space-y-2">
        <h4 className="text-[11px] font-semibold uppercase tracking-wider text-gray-500">Funktionen</h4>
        <div className="flex flex-wrap gap-2">
          {/* Bewusst nur „Planung aufheben". Ein „Löschen" hätte die reservierte
              Menge ersatzlos entfernt, ohne sie ins Lager zurückzubuchen — ein
              Warenverlust per Mausklick, direkt neben dem harmlosen Knopf. */}
          <Button
            size="sm" variant="outline" className="text-xs h-8"
            onClick={() => onCancelPlan(planned)}
            data-testid={`planned-cancel-${planned.id}`}
          >
            <Undo2 className="h-3 w-3 mr-1" /> Planung aufheben
          </Button>
        </div>
        <p className="text-[11px] text-gray-500">
          „Planung aufheben" gibt die Menge als freien Bestand zurück. Danach
          lässt sie sich im Lagerbestand ganz normal korrigieren.
        </p>
      </div>
    </div>
  </div>
);

export default PlannedDetails;
