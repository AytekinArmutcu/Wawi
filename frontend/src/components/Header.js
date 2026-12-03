import React from 'react';
import { Bell, Menu } from 'lucide-react';
import GlobalSearch from './GlobalSearch';
import { initialen, nutzerName } from '../utils/sessionUser';

// Auf schmalen Bildschirmen (mobil, unter 768 px, seit 2026-12-02) steht links
// der Menüknopf für die Seitenleiste, Begrüßung, Glocke und Kürzel in einer
// Zeile und das Suchfeld über die ganze Breite darunter. Ab 768 px bleibt der
// Kopf, wie er war (CLAUDE.md §7, „Schmale Bildschirme“).
const Header = ({ user, mobil = false, menueOffen = false, onMenue, menueKnopfRef }) => {
  const currentTime = new Date().toLocaleDateString('de-DE', {
    weekday: 'long',
    year: 'numeric',
    month: 'long',
    day: 'numeric'
  });

  if (mobil) {
    return (
      <header className="bg-white border-b border-gray-200 px-3 py-3" data-testid="kopf-mobil">
        <div className="flex items-center gap-2">
          <button
            ref={menueKnopfRef}
            type="button"
            onClick={onMenue}
            aria-label="Menü öffnen"
            aria-expanded={menueOffen}
            aria-controls="seitenleiste"
            className="p-2 -ml-1 rounded-md text-gray-600 hover:bg-gray-100 hover:text-gray-900 flex-shrink-0"
            data-testid="menue-knopf"
          >
            <Menu className="h-6 w-6" />
          </button>
          <div className="min-w-0 flex-1">
            <h1 className="text-lg font-semibold text-gray-900 leading-tight truncate">
              Willkommen zurück
            </h1>
            <p className="text-xs text-gray-500 truncate">{currentTime}</p>
          </div>
          <button className="p-2 text-gray-400 hover:text-gray-600 rounded-md hover:bg-gray-100 flex-shrink-0">
            <Bell className="h-5 w-5" />
          </button>
          <div className="h-8 w-8 bg-primary rounded-full flex items-center justify-center flex-shrink-0">
            <span className="text-sm font-medium text-white" title={nutzerName(user)}>
              {initialen(user)}
            </span>
          </div>
        </div>
        <div className="mt-3">
          <GlobalSearch className="w-full" />
        </div>
      </header>
    );
  }

  return (
    <header className="bg-white border-b border-gray-200 px-6 py-4">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold text-gray-900">
            Willkommen zurück
          </h1>
          <p className="text-sm text-gray-500">{currentTime}</p>
        </div>

        <div className="flex items-center space-x-4">
          <GlobalSearch />

          {/* Notifications */}
          <button className="p-2 text-gray-400 hover:text-gray-600 rounded-md hover:bg-gray-100">
            <Bell className="h-5 w-5" />
          </button>

          {/* User avatar */}
          <div className="h-8 w-8 bg-primary rounded-full flex items-center justify-center">
            <span className="text-sm font-medium text-white" title={nutzerName(user)}>
              {initialen(user)}
            </span>
          </div>
        </div>
      </div>
    </header>
  );
};

export default Header;
