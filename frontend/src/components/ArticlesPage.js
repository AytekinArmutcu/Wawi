import React from 'react';
import { useNavigate } from 'react-router-dom';
import { Plus, Trash2, Search } from 'lucide-react';

import ArtikelTreffer from './articles/ArtikelTreffer';
import ProduktTabelle from './articles/ProduktTabelle';
import { artikelPfad, trefferText, zahl } from './articles/produktAnzeige';
import { useProduktliste } from './articles/useProduktliste';

/**
 * Produktliste (seit 2026-11-25 als Tabelle, 50 je Seite, Suche am Server -
 * CLAUDE.md §5.1a, §5.10). Die Logik steht in `articles/useProduktliste`.
 */
const ArticlesPage = ({ apiClient }) => {
  const navigate = useNavigate();
  const {
    produkte, gesamt, q, seite, seiten, suchtext, setSuchtext, geheZuSeite,
    ersteLadung, laedt, stillgelegte, stillgelegteZeigen, artikelTreffer, artikelGekappt,
    loeschModus, setLoeschModus, loeschModusBeenden,
    auswahl, auswahlUmschalten, alleAufSeite, seiteUmschalten, loeschen,
  } = useProduktliste(apiClient);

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
          <h1 className="text-2xl font-bold text-gray-900">Produkte</h1>
          <p className="text-gray-600">Verwalten Sie Ihre Produkte und Artikel</p>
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
              <button onClick={() => navigate('/articles/new')} className="btn btn-primary">
                <Plus className="h-4 w-4" />
                Neues Produkt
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
                placeholder="Produkt oder Artikelnummer suchen …"
                data-testid="produkt-suche"
                className="form-input pl-10"
                value={suchtext}
                onChange={(e) => setSuchtext(e.target.value)}
              />
            </div>
            {gesamt !== null && (
              <span className="text-sm text-gray-600 whitespace-nowrap" data-testid="produkte-anzahl">
                {trefferText(gesamt, Boolean(q))}
              </span>
            )}
            <label className="flex items-center gap-2 text-sm text-gray-700 whitespace-nowrap cursor-pointer">
              <input
                type="checkbox"
                checked={stillgelegte}
                onChange={(e) => stillgelegteZeigen(e.target.checked)}
                className="h-4 w-4 rounded border-gray-300"
                data-testid="articles-show-inactive"
              />
              Stillgelegte anzeigen
            </label>
          </div>
        </div>
      </div>

      <ArtikelTreffer
        treffer={artikelTreffer}
        gekappt={artikelGekappt}
        gesperrt={loeschModus}
        onArtikel={(produkt, artikel) => navigate(artikelPfad(produkt.id, artikel))}
      />

      <ProduktTabelle
        produkte={produkte}
        laedt={laedt}
        loeschModus={loeschModus}
        auswahl={auswahl}
        alleAufSeite={alleAufSeite}
        onZeile={(id) => navigate(`/articles/${id}`)}
        onAuswahl={auswahlUmschalten}
        onSeiteAuswaehlen={seiteUmschalten}
      />

      <div className="flex items-center justify-between">
        <span className="text-sm text-gray-600" data-testid="produkte-seite">
          Seite {zahl(seite)} von {zahl(seiten)}
        </span>
        <div className="flex items-center space-x-2">
          <button
            onClick={() => geheZuSeite(seite - 1)}
            disabled={seite <= 1}
            className="btn btn-secondary"
            data-testid="produkte-zurueck"
          >
            Zurück
          </button>
          <button
            onClick={() => geheZuSeite(seite + 1)}
            disabled={seite >= seiten}
            className="btn btn-secondary"
            data-testid="produkte-weiter"
          >
            Weiter
          </button>
        </div>
      </div>
    </div>
  );
};

export default ArticlesPage;
