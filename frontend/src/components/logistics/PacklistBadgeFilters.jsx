import React from 'react';
import { Inbox, PackageCheck, CheckCircle2, Truck, CalendarClock, X } from 'lucide-react';

/** Generischer Badge-Stil – aktiver Filter erhält Ring + Schatten. */
const badgeClass = (active) =>
  `rounded-lg px-4 py-2.5 text-sm flex items-center gap-2 cursor-pointer transition-all select-none ${
    active ? 'ring-2 ring-offset-1 ring-gray-900 shadow-sm' : 'hover:shadow-sm'
  }`;

/**
 * Status-Filter für die Packliste – analog zu `FreightBadgeFilters` aus dem Fracht-Tab.
 *
 * Props:
 *  - `statusFilter` (string|'') : aktiver Statusfilter
 *  - `setStatusFilter` (fn)
 *  - `scheduledOnly` (boolean)  : zusätzlicher "Nur geplante"-Toggle
 *  - `setScheduledOnly` (fn)
 *  - `counts` (object)          : Anzahl je Status (offen, in_verpackung, fertig, versendet, scheduled)
 */
const PacklistBadgeFilters = ({
  statusFilter,
  setStatusFilter,
  scheduledOnly,
  setScheduledOnly,
  counts,
}) => {
  const toggleStatus = (s) => setStatusFilter((prev) => (prev === s ? '' : s));
  const toggleScheduled = () => setScheduledOnly((prev) => !prev);
  const hasAnyFilter = statusFilter || scheduledOnly;

  return (
    <div className="flex gap-3 flex-wrap items-center">
      <button
        type="button"
        className={`${badgeClass(statusFilter === 'offen')} bg-amber-50`}
        onClick={() => toggleStatus('offen')}
        data-testid="packlist-filter-offen"
      >
        <Inbox className="h-4 w-4 text-amber-600" />
        <span className="text-amber-700 font-bold">{counts.offen ?? 0}</span>
        <span className="text-amber-600">Offen</span>
      </button>

      <button
        type="button"
        className={`${badgeClass(statusFilter === 'in_verpackung')} bg-blue-50`}
        onClick={() => toggleStatus('in_verpackung')}
        data-testid="packlist-filter-in_verpackung"
      >
        <PackageCheck className="h-4 w-4 text-blue-600" />
        <span className="text-blue-700 font-bold">{counts.in_verpackung ?? 0}</span>
        <span className="text-blue-600">Wird verpackt</span>
      </button>

      <button
        type="button"
        className={`${badgeClass(statusFilter === 'fertig')} bg-green-50`}
        onClick={() => toggleStatus('fertig')}
        data-testid="packlist-filter-fertig"
      >
        <CheckCircle2 className="h-4 w-4 text-green-600" />
        <span className="text-green-700 font-bold">{counts.fertig ?? 0}</span>
        <span className="text-green-600">Fertig</span>
      </button>

      <button
        type="button"
        className={`${badgeClass(statusFilter === 'versendet')} bg-gray-100`}
        onClick={() => toggleStatus('versendet')}
        data-testid="packlist-filter-versendet"
      >
        <Truck className="h-4 w-4 text-gray-600" />
        <span className="text-gray-700 font-bold">{counts.versendet ?? 0}</span>
        <span className="text-gray-600">Versendet</span>
      </button>

      <button
        type="button"
        className={`${badgeClass(scheduledOnly)} bg-purple-50`}
        onClick={toggleScheduled}
        data-testid="packlist-filter-scheduled"
        title="Nur geplante Positionen anzeigen (kombinierbar mit Status)"
      >
        <CalendarClock className="h-4 w-4 text-purple-600" />
        <span className="text-purple-700 font-bold">{counts.scheduled ?? 0}</span>
        <span className="text-purple-600">Geplant</span>
      </button>

      {hasAnyFilter && (
        <button
          type="button"
          className="text-xs text-gray-400 hover:text-gray-600 flex items-center gap-1"
          onClick={() => {
            setStatusFilter('');
            setScheduledOnly(false);
          }}
          data-testid="packlist-clear-filter"
        >
          <X className="h-3.5 w-3.5" /> Filter aufheben
        </button>
      )}
    </div>
  );
};

export default PacklistBadgeFilters;
