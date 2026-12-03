import React from 'react';

const knopf = (aktiv) => `px-3 py-1.5 text-sm font-medium transition-colors ${
  aktiv ? 'bg-[#86154B] text-white' : 'bg-white text-gray-600 hover:bg-gray-50'
}`;

/** „Nur meine | Alle" im Verkauf. */
const NurMeineSchalter = ({ nurMeine, onChange }) => (
  <div
    className="inline-flex overflow-hidden rounded-md border border-gray-200"
    role="group"
    aria-label="Belege anzeigen"
    data-testid="dashboard-nur-meine"
  >
    <button type="button" aria-pressed={nurMeine} className={knopf(nurMeine)} onClick={() => onChange(true)}>
      Nur meine
    </button>
    <button
      type="button"
      aria-pressed={!nurMeine}
      className={`${knopf(!nurMeine)} border-l border-gray-200`}
      onClick={() => onChange(false)}
    >
      Alle
    </button>
  </div>
);

export default NurMeineSchalter;
