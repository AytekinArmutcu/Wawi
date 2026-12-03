import React from 'react';
import { Inbox, PackageCheck, CheckCircle2, Truck, CalendarClock, X } from 'lucide-react';
import { PICKLISTE, logistikKachel, logistikLabel } from '../shared/logistikStatus';

// Je Status eine Kachel im Farbton seiner Pille (`logistikStatus.js`).
const KACHELN = [
  { status: 'offen', Icon: Inbox },
  { status: 'in_verpackung', Icon: PackageCheck },
  { status: 'fertig', Icon: CheckCircle2 },
  { status: 'versendet', Icon: Truck },
];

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
      {KACHELN.map(({ status, Icon }) => {
        const farbe = logistikKachel(PICKLISTE, status);
        return (
          <button
            key={status}
            type="button"
            className={`${badgeClass(statusFilter === status)} ${farbe.flaeche}`}
            onClick={() => toggleStatus(status)}
            data-testid={`packlist-filter-${status}`}
          >
            <Icon className={`h-4 w-4 ${farbe.symbol}`} />
            <span className={`${farbe.zahl} font-bold`}>{counts[status] ?? 0}</span>
            <span className={farbe.wort}>{logistikLabel(PICKLISTE, status)}</span>
          </button>
        );
      })}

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
