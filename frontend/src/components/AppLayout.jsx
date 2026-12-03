import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useLocation } from 'react-router-dom';
import Sidebar from './Sidebar';
import Header from './Header';
import { useIstDesktop } from '../hooks/useIstDesktop';

// Seitenrahmen der angemeldeten Seiten: Seitenleiste, Kopf, Inhalt.
//
// Ab 768 px (Desktop) wie bisher: die Seitenleiste steht links im Fluss und
// lässt sich auf Symbole einklappen. Darunter (seit 2026-12-02) ist sie ein
// Overlay hinter dem Menüknopf im Kopf, geschlossen beim Start – auf einem
// Handy belegte sie sonst 256 von 390 px, und der Inhalt wurde rechts
// abgeschnitten (CLAUDE.md §7, „Schmale Bildschirme“).
const AppLayout = ({ children, user, onLogout }) => {
  const istDesktop = useIstDesktop();
  const mobil = !istDesktop;
  const [menueOffen, setMenueOffen] = useState(false);
  const menueKnopf = useRef(null);
  const location = useLocation();

  const oeffnen = useCallback(() => setMenueOffen(true), []);
  // Nach X, Escape oder einem Klick daneben geht der Fokus zurück an den
  // Menüknopf (Tastatur, Screenreader); nach einem Link nicht - dort zählt
  // die neue Seite.
  const schliessen = useCallback((fokusZurueck = true) => {
    setMenueOffen(false);
    if (fokusZurueck && menueKnopf.current) menueKnopf.current.focus();
  }, []);

  // Jeder Seitenwechsel schließt das Menü, auch „Zurück“ im Browser.
  useEffect(() => {
    setMenueOffen(false);
  }, [location.pathname, location.search]);

  // Wird das Fenster breit, gibt es kein Overlay mehr; offen bliebe es beim
  // nächsten Schmalwerden sonst stehen.
  useEffect(() => {
    if (istDesktop) setMenueOffen(false);
  }, [istDesktop]);

  return (
    <div className="min-h-screen bg-gray-50 flex">
      <Sidebar
        user={user}
        onLogout={onLogout}
        mobil={mobil}
        offen={menueOffen}
        onSchliessen={schliessen}
      />
      <div className="flex-1 flex flex-col overflow-hidden">
        <Header
          user={user}
          mobil={mobil}
          menueOffen={menueOffen}
          onMenue={oeffnen}
          menueKnopfRef={menueKnopf}
        />
        {/* relative: Radix legt zu Checkbox, Switch und Select ein unsichtbares
            Hilfsfeld mit position:absolute an. Ohne positionierten Vorfahren
            haengt es an der ganzen Seite, verlaengert sie, und es entstehen
            zwei Scrollbalken (Seite und <main>). */}
        <main
          className={`relative flex-1 overflow-x-hidden overflow-y-auto bg-gray-50 ${mobil ? 'p-4' : 'p-6'}`}
          data-testid="seiteninhalt"
        >
          {children}
        </main>
      </div>
    </div>
  );
};

export default AppLayout;
