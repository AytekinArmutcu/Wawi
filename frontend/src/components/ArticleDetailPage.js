import React from 'react';
import { useParams, useSearchParams } from 'react-router-dom';
import { Button } from './ui/button';
import { useToast } from '../hooks/use-toast';
import { ArrowLeft, Edit, Save, X, Trash2 } from 'lucide-react';
import useArticleDetail from './article-detail/useArticleDetail';
import ArticleDetailsTab from './article-detail/ArticleDetailsTab';
import ArticleVariantsTab from './article-detail/ArticleVariantsTab';
import ArticleHistoryTab from './article-detail/ArticleHistoryTab';

const TABS = [
  { id: 'details', name: 'Details' },
  { id: 'variants', name: 'Artikel' },
  { id: 'history', name: 'Historie' }
];

const ArticleDetailPage = ({ apiClient }) => {
  const { articleId } = useParams();
  // `?artikel=<nummer>` kommt aus der Produktliste, wenn die Suche über eine
  // Artikelnummer traf: gleich der Reiter „Artikel“, die Nummer im Suchfeld.
  const [searchParams] = useSearchParams();
  const artikelSuche = searchParams.get('artikel') || '';
  const { toast } = useToast();
  const ad = useArticleDetail({ articleId, apiClient, toast, initialTab: artikelSuche ? 'variants' : 'details' });

  if (ad.loading && !ad.article) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary"></div>
      </div>
    );
  }
  if (!ad.article) {
    return <div className="text-center py-8"><p className="text-gray-500">Produkt nicht gefunden</p></div>;
  }

  return (
    <div className="space-y-6 pb-10">
      {/* Header */}
      <div className="seitenkopf">
        <div className="flex items-center space-x-4">
          <Button variant="ghost" size="sm" onClick={() => ad.navigate('/articles')}>
            <ArrowLeft className="h-4 w-4 mr-2" />Zurück
          </Button>
          <div className="min-w-0">
            <h1 className="text-2xl font-bold text-gray-900">{ad.isNewArticle ? 'Neues Produkt' : ad.article.name}</h1>
            {!ad.isNewArticle && <p className="text-sm text-gray-500">{ad.article.name}</p>}
          </div>
        </div>
        <div className="knopfleiste items-center">
          {ad.editing ? (
            <>
              <Button variant="ghost" onClick={() => { ad.isNewArticle ? ad.navigate('/articles') : (ad.setEditing(false), ad.setEditForm(ad.article)); }}>
                <X className="h-4 w-4 mr-2" />Abbrechen
              </Button>
              <Button onClick={ad.saveArticle} disabled={ad.loading}>
                <Save className="h-4 w-4 mr-2" />Speichern
              </Button>
            </>
          ) : (
            <>
              <Button variant="outline" onClick={ad.deleteArticle}>
                <Trash2 className="h-4 w-4 mr-2" />Löschen
              </Button>
              <Button onClick={() => ad.setEditing(true)}>
                <Edit className="h-4 w-4 mr-2" />Bearbeiten
              </Button>
            </>
          )}
        </div>
      </div>

      {/* Tabs */}
      {!ad.isNewArticle && (
        <div className="border-b border-gray-200">
          <nav className="-mb-px reiterleiste space-x-8">
            {TABS.map((tab) => (
              <button key={tab.id} onClick={() => ad.setActiveTab(tab.id)}
                className={`py-2 px-1 border-b-2 font-medium text-sm transition-colors ${
                  ad.activeTab === tab.id ? 'border-primary text-primary' : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300'
                }`}>
                {tab.id === 'variants' ? `Artikel (${ad.article.variants?.length || 0})` : tab.name}
              </button>
            ))}
          </nav>
        </div>
      )}

      {/* Details Tab */}
      {(ad.activeTab === 'details' || ad.isNewArticle) && (
        <ArticleDetailsTab editing={ad.editing} editForm={ad.editForm} setEditForm={ad.setEditForm}
          article={ad.article} businessRules={ad.businessRules}
          weightAssignment={ad.weightAssignment} setWeightAssignment={ad.setWeightAssignment} />
      )}

      {/* Variants Tab */}
      {ad.activeTab === 'variants' && (
        <ArticleVariantsTab article={ad.article} productSettings={ad.productSettings}
          apiClient={apiClient} initialSearch={artikelSuche}
          onDeleteVariant={ad.deleteVariant}
          onChangeNumber={ad.changeVariantNumber} />
      )}

      {/* History Tab */}
      {ad.activeTab === 'history' && !ad.isNewArticle && (
        <ArticleHistoryTab articleId={articleId} apiClient={apiClient} toast={toast}
          variants={ad.article.variants} productSettings={ad.productSettings} />
      )}
    </div>
  );
};

export default ArticleDetailPage;
