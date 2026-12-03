import React from 'react';

/** Auswahl der drei Signaturen als Karten nebeneinander. */
const SignaturKarten = ({ liste, gewaehlt, onWaehlen }) => (
  <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
    {liste.map((s) => {
      const aktiv = s.key === gewaehlt;
      return (
        <button
          key={s.key}
          type="button"
          onClick={() => onWaehlen(s.key)}
          aria-pressed={aktiv}
          data-testid={`signatur-karte-${s.key}`}
          className={`text-left rounded-lg border-2 bg-white px-4 py-3 transition-colors ${
            aktiv ? 'border-[#86154B] bg-[#86154B]/5' : 'border-gray-200 hover:border-[#86154B]/40'
          }`}
        >
          <div className={`text-lg font-semibold ${aktiv ? 'text-[#86154B]' : 'text-gray-900'}`}>{s.titel}</div>
          <div className="text-xs text-gray-500 mt-0.5">{s.belege}</div>
        </button>
      );
    })}
  </div>
);

export default SignaturKarten;
