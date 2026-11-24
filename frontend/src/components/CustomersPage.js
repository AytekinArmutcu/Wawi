import React from 'react';
import { useNavigate } from 'react-router-dom';
import { Plus, Trash2, Search } from 'lucide-react';

import KundenTabelle from './customers/KundenTabelle';
import { trefferText, zahl } from './customers/kundenAnzeige';
import { useKundenliste } from './customers/useKundenliste';

/**
 * Kundenliste (seit 2026-11-24 als Tabelle, 50 je Seite, Suche am Server -
 * CLAUDE.md §5.10). Die Logik steht in `customers/useKundenliste`.
 */
const CustomersPage = ({ apiClient }) => {
  const navigate = useNavigate();
  const liste = useKundenliste(apiClient);
  const {
    kunden, gesamt, q, seite, seiten, suchtext, setSuchtext, geheZuSeite,
    ersteLadung, laedt, loeschModus, setLoeschModus, loeschModusBeenden,
    auswahl, auswahlUmschalten, alleAufSeite, seiteUmschalten, loeschen,
  } = liste;

  if (ersteLadung) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary"></div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex justify-between items-center">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Kunden</h1>
          <p className="text-gray-600">Verwalten Sie Ihre Kundendaten und Kommunikationshistorie</p>
        </div>
        <div className="flex items-center space-x-2">
          {loeschModus ? (
            <>
              <button onClick={loeschModusBeenden} className="btn btn-secondary">
                Abbrechen
              </button>
              {auswahl.length > 0 && (
                <button onClick={loeschen} className="btn btn-danger">
                  <Trash2 className="h-4 w-4 mr-2" />
                  {auswahl.length} Löschen
                </button>
              )}
            </>
          ) : (
            <>
              <button onClick={() => setLoeschModus(true)} className="btn btn-outline">
                <Trash2 className="h-4 w-4 mr-2" />
                Löschen
              </button>
              <button onClick={() => navigate('/customers/new')} className="btn btn-primary">
                <Plus className="h-4 w-4" />
                Neuer Kunde
              </button>
            </>
          )}
        </div>
      </div>

      <div className="card">
        <div className="card-body">
          <div className="flex items-center gap-4">
            <div className="relative flex-1">
              <Search className="absolute left-3 top-1/2 transform -translate-y-1/2 h-4 w-4 text-gray-400" />
              <input
                type="text"
                placeholder="Suchen nach Nummer, Name, Ort, PLZ oder E-Mail …"
                className="form-input pl-10"
                value={suchtext}
                onChange={(e) => setSuchtext(e.target.value)}
                data-testid="customers-search"
              />
            </div>
            {gesamt !== null && (
              <span className="text-sm text-gray-600 whitespace-nowrap" data-testid="customers-count">
                {trefferText(gesamt, Boolean(q))}
              </span>
            )}
          </div>
        </div>
      </div>

      <KundenTabelle
        kunden={kunden}
        laedt={laedt}
        loeschModus={loeschModus}
        auswahl={auswahl}
        alleAufSeite={alleAufSeite}
        onZeile={(id) => navigate(`/customers/${id}`)}
        onAuswahl={auswahlUmschalten}
        onSeiteAuswaehlen={seiteUmschalten}
      />

      <div className="flex items-center justify-between">
        <span className="text-sm text-gray-600" data-testid="customers-page">
          Seite {zahl(seite)} von {zahl(seiten)}
        </span>
        <div className="flex items-center space-x-2">
          <button
            onClick={() => geheZuSeite(seite - 1)}
            disabled={seite <= 1}
            className="btn btn-secondary"
            data-testid="customers-prev"
          >
            Zurück
          </button>
          <button
            onClick={() => geheZuSeite(seite + 1)}
            disabled={seite >= seiten}
            className="btn btn-secondary"
            data-testid="customers-next"
          >
            Weiter
          </button>
        </div>
      </div>
    </div>
  );
};

export default CustomersPage;
