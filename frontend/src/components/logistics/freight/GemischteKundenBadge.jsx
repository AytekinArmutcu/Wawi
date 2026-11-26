import React from 'react';
import { gemischteKundenDerFracht } from './gemischteKunden';

/**
 * Kennzeichen „Mehrere Kunden“ an einer Fracht mit Ware mehrerer Kunden
 * (seit 2026-11-26, CLAUDE.md §5.1c); die Namen stehen im Titel.
 */
export default function GemischteKunden({ fracht, className = 'ml-1' }) {
  const namen = gemischteKundenDerFracht(fracht);
  if (!namen.length) return null;
  return (
    <span className={`${className} text-[10px] px-1.5 py-0.5 rounded-full bg-amber-100 text-amber-800 font-medium whitespace-nowrap`}
      title={namen.join(', ')} data-testid={`gemischte-kunden-${fracht.id}`}>
      Mehrere Kunden
    </span>
  );
}
