import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { Plus, Trash2, Package, Search, ExternalLink } from 'lucide-react';

import { useConfirm } from '../hooks/useConfirm';
import { matchArticles } from './shared/articleSearch';
import { useToast } from '../hooks/use-toast';
import { mehrfachLoeschenText } from '../utils/produktAuswahl';

const ArticlesPage = ({ apiClient }) => {
  const navigate = useNavigate();
  const confirm = useConfirm();
  const { toast } = useToast();
  const [articles, setArticles] = useState([]);
  const [suppliers, setSuppliers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [searchTerm, setSearchTerm] = useState('');
  const [selectedArticles, setSelectedArticles] = useState([]);
  const [deleteMode, setDeleteMode] = useState(false);
  // Stillgelegte Produkte (CLAUDE.md §5.1a) sind standardmäßig ausgeblendet;
  // die Suche findet sie nur mit eingeschaltetem Umschalter.
  const [inaktiveZeigen, setInaktiveZeigen] = useState(false);

  useEffect(() => {
    fetchArticles();
    fetchSuppliers();
  }, []);

  const fetchArticles = async () => {
    try {
      const response = await apiClient.get('/articles');
      setArticles(response.data);
    } catch (error) {
      console.error('Fehler beim Laden der Artikel:', error);
    } finally {
      setLoading(false);
    }
  };

  const fetchSuppliers = async () => {
    try {
      const response = await apiClient.get('/suppliers');
      setSuppliers(response.data);
    } catch (error) {
      console.error('Fehler beim Laden der Lieferanten:', error);
    }
  };

  const handleDelete = async (id) => {
    if ((await confirm('Artikel wirklich löschen? Diese Aktion kann nicht rückgängig gemacht werden.'))) {
      try {
        await apiClient.delete(`/articles/${id}`);
        fetchArticles();
        toast({ title: 'Gelöscht', description: 'Produkt erfolgreich gelöscht' });
      } catch (error) {
        console.error('Fehler beim Löschen:', error);
        toast({ title: 'Fehler beim Löschen',
                description: error.response?.data?.detail || 'Nur Admins können Produkte löschen',
                variant: 'destructive' });
      }
    }
  };

  const handleBulkDelete = async () => {
    if (selectedArticles.length === 0) {
      toast({ title: 'Nichts ausgewählt', description: 'Bitte mindestens ein Produkt auswählen',
              variant: 'destructive' });
      return;
    }
    
    if ((await confirm(`${selectedArticles.length} Artikel wirklich löschen? Diese Aktion kann nicht rückgängig gemacht werden.`))) {
      try {
        const { data } = await apiClient.post('/articles/bulk-delete', selectedArticles);
        setSelectedArticles([]);
        fetchArticles();
        // Produkte mit Verweisen bleiben stehen (seit 2026-11-12); der Server
        // nennt sie mit Grund in `nicht_geloescht`.
        const ergebnis = mehrfachLoeschenText(data);
        toast({ title: ergebnis.teilweise ? 'Teilweise gelöscht' : 'Gelöscht', description: ergebnis.text });
      } catch (error) {
        console.error('Fehler beim Löschen:', error);
        toast({ title: 'Fehler beim Löschen',
                description: error.response?.data?.detail || 'Nur Admins können Produkte löschen',
                variant: 'destructive' });
      }
    }
  };

  const toggleArticleSelection = (articleId) => {
    if (selectedArticles.includes(articleId)) {
      setSelectedArticles(selectedArticles.filter(id => id !== articleId));
    } else {
      setSelectedArticles([...selectedArticles, articleId]);
    }
  };

  const toggleSelectAll = () => {
    if (selectedArticles.length === filteredArticles.length) {
      setSelectedArticles([]);
    } else {
      setSelectedArticles(filteredArticles.map(a => a.id));
    }
  };

  const getSupplierName = (supplierId) => {
    const supplier = suppliers.find(s => s.id === supplierId);
    return supplier ? supplier.name : 'Unbekannt';
  };

  // Name **und** Artikelnummer (seit 2026-10-12, vorher nur der Name).
  // Traf die Nummer eines Artikels, steht er unter dem Produkt und führt
  // direkt in den Reiter „Artikel“, gefiltert auf diese Nummer.
  const sichtbar = inaktiveZeigen ? articles : articles.filter((a) => a.is_active !== false);
  const treffer = matchArticles(sichtbar, searchTerm);
  const filteredArticles = treffer.map((t) => t.article);
  const artikelTreffer = Object.fromEntries(treffer.map((t) => [t.article.id, t.variants]));
  const zumArtikel = (article, variant) => navigate(
    `/articles/${article.id}?artikel=${encodeURIComponent(variant.article_number_7 || variant.name || '')}`);

  if (loading) {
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
          {deleteMode ? (
            <>
              <button
                onClick={() => {
                  setDeleteMode(false);
                  setSelectedArticles([]);
                }}
                className="btn btn-secondary"
              >
                Abbrechen
              </button>
              {selectedArticles.length > 0 && (
                <button
                  onClick={handleBulkDelete}
                  className="btn btn-danger"
                >
                  <Trash2 className="h-4 w-4 mr-2" />
                  {selectedArticles.length} Löschen
                </button>
              )}
            </>
          ) : (
            <>
              <button
                onClick={() => setDeleteMode(true)}
                className="btn btn-outline"
              >
                <Trash2 className="h-4 w-4 mr-2" />
                Löschen
              </button>
              <button
                onClick={() => navigate('/articles/new')}
                className="btn btn-primary"
              >
                <Plus className="h-4 w-4" />
                Neues Produkt
              </button>
            </>
          )}
        </div>
      </div>

      {/* Search & Bulk Actions */}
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
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
              />
            </div>
            <label className="flex items-center gap-2 text-sm text-gray-700 whitespace-nowrap cursor-pointer">
              <input
                type="checkbox"
                checked={inaktiveZeigen}
                onChange={(e) => setInaktiveZeigen(e.target.checked)}
                className="h-4 w-4 rounded border-gray-300"
                data-testid="articles-show-inactive"
              />
              Inaktive anzeigen
            </label>
            {deleteMode && (
              <button
                onClick={toggleSelectAll}
                className="btn btn-secondary whitespace-nowrap"
              >
                {selectedArticles.length === filteredArticles.length && filteredArticles.length > 0 ? 'Alle abwählen' : 'Alle auswählen'}
              </button>
            )}
          </div>
        </div>
      </div>

      {/* Articles Table */}
      <div className="card">
        <div className="card-body p-0">
          <table className="table">
            <thead>
              <tr>
                {deleteMode && <th className="w-12"></th>}
                <th>Name</th>
                <th>Aktionen</th>
              </tr>
            </thead>
            <tbody>
              {filteredArticles.map((article) => (
                <tr 
                  key={article.id}
                  className={`hover:bg-gray-50 transition-colors ${
                    selectedArticles.includes(article.id) ? 'bg-blue-50' : ''
                  }`}
                >
                  {deleteMode && (
                    <td onClick={(e) => e.stopPropagation()}>
                      <input
                        type="checkbox"
                        checked={selectedArticles.includes(article.id)}
                        onChange={() => toggleArticleSelection(article.id)}
                        className="h-4 w-4 rounded border-gray-300 cursor-pointer"
                      />
                    </td>
                  )}
                  <td onClick={() => !deleteMode && navigate(`/articles/${article.id}`)} className="cursor-pointer">
                    <div className="flex items-center">
                      <Package className="h-4 w-4 text-gray-400 mr-2" />
                      <div>
                        <div className="font-medium text-gray-900 flex items-center">
                          {article.name}
                          {article.is_active === false && (
                            <span className="badge badge-error ml-2" data-testid={`produkt-inaktiv-${article.id}`}>
                              Inaktiv
                            </span>
                          )}
                          <ExternalLink className="h-3 w-3 ml-2 text-gray-400" />
                        </div>
                        {article.description && (
                          <div className="text-sm text-gray-500">{article.description}</div>
                        )}
                        {(artikelTreffer[article.id] || []).length > 0 && (
                          <div className="mt-1 flex flex-wrap items-center gap-1"
                            data-testid={`produkt-artikeltreffer-${article.id}`}>
                            {artikelTreffer[article.id].slice(0, 5).map((v) => (
                              <button key={v.id} type="button" disabled={deleteMode}
                                onClick={(e) => { e.stopPropagation(); zumArtikel(article, v); }}
                                className="rounded bg-gray-100 px-1.5 py-0.5 text-xs text-gray-700 hover:bg-[#86154B]/10 hover:text-[#86154B]">
                                Artikel {v.article_number_7 || v.name}
                              </button>
                            ))}
                            {artikelTreffer[article.id].length > 5 && (
                              <button type="button" disabled={deleteMode}
                                onClick={(e) => {
                                  e.stopPropagation();
                                  navigate(`/articles/${article.id}?artikel=${encodeURIComponent(searchTerm.trim())}`);
                                }}
                                className="text-xs text-gray-500 hover:text-[#86154B]">
                                +{artikelTreffer[article.id].length - 5} weitere
                              </button>
                            )}
                          </div>
                        )}
                      </div>
                    </div>
                  </td>
                  <td onClick={(e) => e.stopPropagation()}>
                    {!deleteMode && (
                      <div className="flex items-center space-x-2">
                        <button
                          onClick={() => handleDelete(article.id)}
                          className="btn btn-sm btn-danger"
                        >
                          <Trash2 className="h-3 w-3" />
                        </button>
                      </div>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {filteredArticles.length === 0 && (
            <div className="text-center py-8 text-gray-500">
              <Package className="h-12 w-12 mx-auto mb-4 text-gray-300" />
              <p>Keine Produkte gefunden</p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

export default ArticlesPage;