import React, { useState, useEffect } from 'react';
import { useLocation, Link } from 'react-router-dom';
import { 
  LayoutDashboard, 
  Package, 
  LogOut,
  UserCheck,
  Settings,
  ShoppingCart,
  ShoppingBag,
  ChevronDown,
  ChevronRight,
  PanelLeftClose,
  PanelLeft,
  Warehouse,
  Truck,
  Calculator,
  Factory,
  X
} from 'lucide-react';
import { initialen, nutzerName } from '../utils/sessionUser';
import {
  BILDZEICHEN_BIS, Firmenlogo, Markenzeichen, useFirmenauftritt, useLogoSeitenverhaeltnis,
} from './shared/firmenauftritt';

// Zwei Darstellungen (seit 2026-12-02, CLAUDE.md §7, „Schmale Bildschirme“):
//
// * Desktop (`mobil` falsch, Vorgabe): links im Fluss, über den Knopf oben auf
//   Symbole einklappbar - unverändert.
// * Schmal (`mobil`): ein Overlay über dem Inhalt, nur solange `offen`. Den
//   Zustand hält der Seitenrahmen (AppLayout), geöffnet wird über den
//   Menüknopf im Kopf. Geschlossen wird über X, Escape, einen Klick daneben
//   oder einen Link. Eingeklappt ist es nie - ein auf dem Desktop
//   eingeklapptes Menü zeigt hier trotzdem die Namen.
//
// `onSchliessen(fokusZurueck)`: mit `true` (X, Escape, daneben) gibt der
// Seitenrahmen den Fokus an den Menüknopf zurück, nach einem Link nicht.
const Sidebar = ({ user, onLogout, mobil = false, offen = false, onSchliessen }) => {
  const location = useLocation();
  const [collapsed, setCollapsed] = useState(false);
  const eingeklappt = collapsed && !mobil;
  const schliessen = (fokusZurueck) => { if (onSchliessen) onSchliessen(fokusZurueck); };
  // Name und Logo aus Einstellungen → Unternehmen, sonst das Standardzeichen.
  const { name: firmenname, logo: firmenlogo } = useFirmenauftritt();
  const anzeigename = firmenname || 'Business Central';
  // Ein etwa quadratisches Logo ist ein Bildzeichen ohne Schriftzug: dann
  // steht der Name daneben. Ein breites Logo steht allein (Entscheidung des
  // Nutzers 2026-11-27). Solange das Verhaeltnis unbekannt ist: allein.
  const seitenverhaeltnis = useLogoSeitenverhaeltnis(firmenlogo);
  const bildzeichen = Boolean(firmenlogo) && seitenverhaeltnis !== null
    && seitenverhaeltnis <= BILDZEICHEN_BIS;
  const einklappKnopf = mobil ? (
    <button
      type="button"
      onClick={() => schliessen(true)}
      aria-label="Menü schließen"
      // Das Overlay entsteht beim Öffnen neu: der Fokus landet hier.
      autoFocus
      className="p-1.5 rounded-md hover:bg-gray-100 text-gray-500 hover:text-gray-700 transition-colors flex-shrink-0"
      data-testid="sidebar-schliessen"
    >
      <X className="h-5 w-5" />
    </button>
  ) : (
    <button
      onClick={() => setCollapsed(!collapsed)}
      className="p-1.5 rounded-md hover:bg-gray-100 text-gray-500 hover:text-gray-700 transition-colors flex-shrink-0"
      data-testid="sidebar-toggle"
    >
      {collapsed ? <PanelLeft className="h-5 w-5" /> : <PanelLeftClose className="h-5 w-5" />}
    </button>
  );
  const [expandedMenus, setExpandedMenus] = useState({
    verkauf: false,
    einkauf: false,
    stammdaten: false,
    einstellungen: false
  });

  // Escape schließt das Overlay.
  useEffect(() => {
    if (!mobil || !offen) return undefined;
    const taste = (e) => {
      if (e.key === 'Escape' && onSchliessen) onSchliessen(true);
    };
    document.addEventListener('keydown', taste);
    return () => document.removeEventListener('keydown', taste);
  }, [mobil, offen, onSchliessen]);

  // Auto-expand parent menu when on a child route
  useEffect(() => {
    const path = location.pathname;
    setExpandedMenus(prev => ({
      ...prev,
      verkauf: prev.verkauf || path.startsWith('/sales'),
      einkauf: prev.einkauf || path.startsWith('/purchase'),
      stammdaten: prev.stammdaten || ['/customers', '/suppliers', '/articles', '/samples'].some(p => path.startsWith(p)),
      einstellungen: prev.einstellungen || path.startsWith('/settings')
    }));
  }, [location.pathname]);

  const toggleMenu = (menuName) => {
    if (eingeklappt) {
      setCollapsed(false);
      setExpandedMenus(prev => ({ ...prev, [menuName]: true }));
    } else {
      setExpandedMenus(prev => ({ ...prev, [menuName]: !prev[menuName] }));
    }
  };

  const isActive = (path) => location.pathname === path;

  const isChildActive = (path) => location.pathname.startsWith(path);

  const isSubmenuActive = (submenu) => submenu.some(item => isChildActive(item.href));

  const navigation = [
    { name: 'Dashboard', href: '/', icon: LayoutDashboard },
    { 
      name: 'Verkauf', key: 'verkauf', icon: ShoppingCart,
      submenu: [
        { name: 'Anfragen', href: '/sales/inquiries' },
        { name: 'Angebote', href: '/sales/quotes' },
        { name: 'Auftragsbestätigungen', href: '/sales/order-confirmations' }
      ]
    },
    { 
      name: 'Einkauf', key: 'einkauf', icon: ShoppingBag,
      submenu: [
        { name: 'Anfragen', href: '/purchase/inquiries' },
        { name: 'Bestellungen', href: '/purchase/orders' }
      ]
    },
    { name: 'Produktionsplan', href: '/purchase/production-plan', icon: Factory },
    { 
      name: 'Stammdaten', key: 'stammdaten', icon: Package,
      submenu: [
        { name: 'Kunden', href: '/customers' },
        { name: 'Lieferanten', href: '/suppliers' },
        { name: 'Produkte', href: '/articles' },
        { name: 'Muster', href: '/samples' }
      ]
    },
    { name: 'Lager', href: '/stock', icon: Warehouse },
    { name: 'Logistik', href: '/logistik', icon: Truck },
    { 
      name: 'Buchhaltung', key: 'buchhaltung', icon: Calculator,
      submenu: [
        { name: 'Rechnungen', href: '/accounting' },
        { name: 'Provisionsliste', href: '/commissions' }
      ]
    },
    { 
      name: 'Einstellungen', key: 'einstellungen', icon: Settings,
      submenu: [
        { name: 'Profil', href: '/settings/profile' },
        { name: 'Unternehmen', href: '/settings/company' },
        { name: 'Produkt', href: '/settings/product' },
        // Anlagen, Signaturen und Mailserver als Reiter einer Seite (?tab=…); aktiv bleibt
        // der Eintrag trotzdem, isActive vergleicht nur den Pfad.
        { name: 'E-Mail', href: '/settings/email' },
        // Admin-only wie im Backend (AUDIT.md #11): daran haengen Nummernkreise,
        // DATEV-Konten und die Gewichtsformel.
        { name: 'Geschäftsregeln', href: '/settings/business-rules', adminOnly: true },
        { name: 'Mitarbeiter', href: '/settings/employees', adminOnly: true },
        { name: 'Datenbank', href: '/settings/database', adminOnly: true }
      ]
    },
  ];

  // Schmal und geschlossen: nichts. Die Hooks oben bleiben erhalten, die
  // aufgeklappten Bereiche also auch.
  if (mobil && !offen) return null;

  const rahmen = mobil
    ? 'fixed inset-y-0 left-0 z-50 w-64 max-w-[85vw] bg-white border-r border-gray-200 flex flex-col shadow-xl'
    : `bg-white min-h-screen border-r border-gray-200 flex flex-col transition-all duration-200 ${eingeklappt ? 'w-16' : 'w-64'}`;

  const leiste = (
    <div
      className={rahmen}
      {...(mobil ? {
        id: 'seitenleiste', role: 'dialog', 'aria-modal': true, 'aria-label': 'Navigation',
        'data-testid': 'seitenleiste-overlay',
      } : {})}
    >
      {/* Logo */}
      {!eingeklappt && firmenlogo && !bildzeichen ? (
        // Mit Logo nur das Logo: es traegt den Namen meist selbst, daneben
        // stuende er doppelt. Der Name bleibt fuer Screenreader (sr-only) und
        // erscheint beim Draufzeigen.
        <div className="p-4 border-b border-gray-200">
          <h1 className="sr-only" data-testid="sidebar-firmenname">{anzeigename}</h1>
          <div className="flex items-center justify-between">
            <Firmenlogo
              logo={firmenlogo}
              alt={anzeigename}
              title={anzeigename}
              className="h-10 w-auto max-w-[180px]"
              fallbackClassName="h-10 w-10 flex-shrink-0"
              data-testid="sidebar-firmenlogo"
            />
            {einklappKnopf}
          </div>
        </div>
      ) : (
        <div className="p-4 border-b border-gray-200 flex items-center justify-between">
          {!eingeklappt && (
            <div className="flex items-center min-w-0">
              {bildzeichen ? (
                <Firmenlogo
                  logo={firmenlogo}
                  alt=""
                  className="h-8 w-8 flex-shrink-0"
                  fallbackClassName="h-8 w-8 flex-shrink-0"
                  data-testid="sidebar-firmenlogo"
                />
              ) : (
                <Markenzeichen className="h-8 w-8 flex-shrink-0" data-testid="sidebar-firmenlogo" />
              )}
              <div className="ml-2 min-w-0">
                <h1
                  className="text-sm font-semibold text-gray-900 leading-tight line-clamp-2 break-words"
                  title={anzeigename}
                  data-testid="sidebar-firmenname"
                >
                  {anzeigename}
                </h1>
                <p className="text-xs text-gray-500">Warenwirtschaft</p>
              </div>
            </div>
          )}
          {einklappKnopf}
        </div>
      )}

      {/* Navigation */}
      <nav className="flex-1 px-2 py-4 space-y-0.5 overflow-y-auto">
        {navigation.map((item) => {
          const Icon = item.icon;
          
          if (item.submenu) {
            const isExpanded = expandedMenus[item.key] && !eingeklappt;
            const hasActiveChild = isSubmenuActive(item.submenu);
            
            return (
              <div key={item.name}>
                <button
                  onClick={() => toggleMenu(item.key)}
                  title={eingeklappt ? item.name : undefined}
                  className={`
                    w-full flex items-center justify-between px-3 py-2 text-sm font-medium rounded-md transition-colors
                    ${hasActiveChild ? 'bg-[#86154B] text-white' : 'text-gray-700 hover:bg-[#86154B]/10 hover:text-[#86154B]'}
                  `}
                >
                  <div className="flex items-center">
                    <Icon className={`h-5 w-5 flex-shrink-0 ${eingeklappt ? '' : 'mr-3'}`} />
                    {!eingeklappt && item.name}
                  </div>
                  {!eingeklappt && (isExpanded ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />)}
                </button>
                
                {isExpanded && (
                  <div className="ml-8 mt-0.5 space-y-0.5">
                    {item.submenu
                      .filter(sub => !sub.adminOnly || user?.role === 'admin')
                      .map((sub) => (
                        <Link
                          key={sub.href}
                          to={sub.href}
                          onClick={mobil ? () => schliessen(false) : undefined}
                          className={`
                            block px-3 py-1.5 text-sm rounded-md transition-colors
                            ${isChildActive(sub.href)
                              ? 'bg-[#86154B] text-white font-medium'
                              : 'text-gray-600 hover:bg-[#86154B]/10 hover:text-[#86154B]'
                            }
                          `}
                        >
                          {sub.name}
                        </Link>
                      ))}
                  </div>
                )}
              </div>
            );
          }
          
          return (
            <Link
              key={item.name}
              to={item.href}
              onClick={mobil ? () => schliessen(false) : undefined}
              title={eingeklappt ? item.name : undefined}
              className={`
                flex items-center px-3 py-2 text-sm font-medium rounded-md transition-colors
                ${isActive(item.href)
                  ? 'bg-[#86154B] text-white'
                  : 'text-gray-700 hover:bg-[#86154B]/10 hover:text-[#86154B]'
                }
              `}
            >
              <Icon className={`h-5 w-5 flex-shrink-0 ${eingeklappt ? '' : 'mr-3'}`} />
              {!eingeklappt && item.name}
            </Link>
          );
        })}
      </nav>

      {/* User section */}
      <div className="p-3 border-t border-gray-200">
        {!eingeklappt && (
          <div className="flex items-center mb-2">
            <div className="h-7 w-7 bg-primary rounded-full flex items-center justify-center flex-shrink-0">
              <span className="text-xs font-medium text-white">{initialen(user)}</span>
            </div>
            <div className="ml-2 min-w-0">
              {/* Der Name statt der E-Mail-Adresse: die liegt seit AUDIT.md #35
                  nicht mehr im Browser. */}
              <p className="text-sm font-medium text-gray-700 truncate">{nutzerName(user) || user?.role}</p>
              <p className="text-xs text-gray-500 capitalize">{user?.role}</p>
            </div>
          </div>
        )}
        <button
          onClick={onLogout}
          title={eingeklappt ? 'Abmelden' : undefined}
          className="flex items-center w-full px-3 py-2 text-sm font-medium text-gray-700 rounded-md hover:bg-gray-100 transition-colors"
        >
          <LogOut className={`h-4 w-4 flex-shrink-0 ${eingeklappt ? '' : 'mr-3'}`} />
          {!eingeklappt && 'Abmelden'}
        </button>
      </div>
    </div>
  );

  if (!mobil) return leiste;

  return (
    <>
      <div
        className="fixed inset-0 z-40 bg-black/40"
        onClick={() => schliessen(true)}
        aria-hidden="true"
        data-testid="seitenleiste-hintergrund"
      />
      {leiste}
    </>
  );
};

export default Sidebar;
