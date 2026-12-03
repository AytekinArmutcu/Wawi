import React from 'react';
import { titelFuer } from './useDashboard';

/** Die Reiter des Dashboards, genau die, die der Server erlaubt. */
const BereichReiter = ({ bereiche, aktiv, onWaehle }) => (
  <div className="flex flex-wrap gap-2" role="tablist" aria-label="Bereiche">
    {bereiche.map((name) => {
      const istAktiv = name === aktiv;
      return (
        <button
          key={name}
          type="button"
          role="tab"
          aria-selected={istAktiv}
          data-testid={`dashboard-tab-${name}`}
          onClick={() => onWaehle(name)}
          className={`px-4 py-2 rounded-md text-sm font-medium transition-colors ${
            istAktiv
              ? 'bg-[#86154B] text-white'
              : 'bg-white text-gray-600 border border-gray-200 hover:bg-gray-50 hover:text-gray-900'
          }`}
        >
          {titelFuer(name)}
        </button>
      );
    })}
  </div>
);

export default BereichReiter;
