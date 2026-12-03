import React from 'react';
import { AlertTriangle, RefreshCw } from 'lucide-react';
import { useToast } from '../hooks/use-toast';
import useDashboard, { MIT_NUR_MEINE } from './dashboard/useDashboard';
import BereichReiter from './dashboard/BereichReiter';
import BereichAnsicht from './dashboard/BereichAnsicht';
import NurMeineSchalter from './dashboard/NurMeineSchalter';

/**
 * Dashboard mit einem Reiter je Bereich (Überblick, Verkauf, Einkauf,
 * Buchhaltung, Lager & Logistik). Welche Reiter und welche Abschnitte es
 * gibt, entscheidet der Server nach den Rechten (§5.8); die Seite zeigt nur,
 * was geliefert wird. Laden und Merken der Auswahl: `dashboard/useDashboard`.
 */
const Dashboard = ({ apiClient }) => {
  const { toast } = useToast();
  const d = useDashboard({ apiClient, toast });

  if (d.bereicheLaden && d.bereiche === null) {
    return (
      <div className="flex items-center justify-center h-64" data-testid="dashboard-laedt">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary"></div>
      </div>
    );
  }

  const reiter = d.bereiche || [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Dashboard</h1>
        <p className="text-gray-600">Überblick über Ihr Warenwirtschaftssystem</p>
      </div>

      {/* Scheitert das Laden, sagt das Dashboard es – sonst sähe es aus wie
          ein Nutzer ohne Leserechte (Nachtrag zu AUDIT.md #138). */}
      {d.ladeFehler && (
        <div className="card border border-red-200 bg-red-50" data-testid="dashboard-ladefehler">
          <div className="card-body flex items-center justify-between gap-4">
            <div className="flex items-center gap-3 text-red-800">
              <AlertTriangle className="h-5 w-5 flex-shrink-0" />
              <span>Die Kennzahlen konnten nicht geladen werden.</span>
            </div>
            <button className="btn btn-secondary" onClick={d.erneutLaden}>
              <RefreshCw className="h-4 w-4" />
              Erneut laden
            </button>
          </div>
        </div>
      )}
      {!d.ladeFehler && d.bereiche !== null && reiter.length === 0 && (
        <p className="text-sm text-gray-500" data-testid="dashboard-ohne-kennzahlen">
          Für Ihre Berechtigungen gibt es hier keine Kennzahlen.
        </p>
      )}

      {reiter.length > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-3">
          <BereichReiter bereiche={reiter} aktiv={d.aktiv} onWaehle={d.waehle} />
          {MIT_NUR_MEINE.includes(d.aktiv) && (
            <NurMeineSchalter nurMeine={d.nurMeine} onChange={d.setzeNurMeine} />
          )}
        </div>
      )}

      {d.aktiv && !d.daten && d.laedt && (
        <div className="space-y-3" data-testid="dashboard-bereich-laedt">
          <p className="text-sm text-gray-500">Lädt …</p>
          <div className="h-32 animate-pulse rounded-lg bg-gray-100" />
          <div className="h-24 animate-pulse rounded-lg bg-gray-100" />
        </div>
      )}
      {d.aktiv && d.daten && (
        <BereichAnsicht name={d.aktiv} daten={d.daten} reiter={reiter} onWaehle={d.waehle} />
      )}
    </div>
  );
};

export default Dashboard;
