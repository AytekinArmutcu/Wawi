import React from 'react';
import { Sparkles } from 'lucide-react';

const CustomerProductsTab = ({ decoratedArticles }) => (
  <div className="bg-white shadow rounded-lg p-6">
    <h3 className="text-lg font-medium mb-4 flex items-center gap-2">
      <Sparkles className="h-5 w-5 text-purple-600" />
      Geschmückte Produkte
    </h3>
    {decoratedArticles.length > 0 ? (
      <div className="space-y-6">
        {(() => {
          const angebotItems = decoratedArticles.filter(da => da.version !== 'bestellung');
          const bestellungItems = decoratedArticles.filter(da => da.version === 'bestellung');

          const renderTable = (items, colorClass) => (
            <div className="overflow-x-auto">
              <table className="min-w-full table-auto">
                <thead>
                  <tr style={colorClass === 'brand' ? { backgroundColor: 'rgba(134,21,75,0.08)' } : undefined}
                    className={colorClass !== 'brand' ? `bg-${colorClass}-50` : ''}>
                    <th className="px-4 py-2 text-left text-xs font-medium" style={colorClass === 'brand' ? { color: '#86154B' } : undefined}>Nr. / Schmückung</th>
                    <th className="px-4 py-2 text-left text-xs font-medium" style={colorClass === 'brand' ? { color: '#86154B' } : undefined}>Produkt</th>
                    <th className="px-4 py-2 text-left text-xs font-medium" style={colorClass === 'brand' ? { color: '#86154B' } : undefined}>Ergänzungen</th>
                    <th className="px-4 py-2 text-left text-xs font-medium" style={colorClass === 'brand' ? { color: '#86154B' } : undefined}>Erstellt / Von</th>
                  </tr>
                </thead>
                <tbody className="bg-white divide-y divide-gray-200">
                  {items.map(da => (
                    <tr key={da.id}>
                      <td className="px-4 py-2 text-sm whitespace-nowrap">
                        <span className="text-gray-400 text-xs">{da.variant_number || '-'}</span>{' '}
                        <span className="font-semibold text-purple-700">{da.decoration_name || '-'}</span>
                      </td>
                      <td className="px-4 py-2 text-sm text-gray-900">{da.article_name || '-'}</td>
                      <td className="px-4 py-2 text-sm">
                        <div className="flex flex-wrap gap-1">
                          {Object.entries(da.decorations || {}).map(([key, val]) => {
                            const sourceVal = (da.source_specs || {})[key];
                            const bgColor = colorClass === 'brand' ? 'rgba(134,21,75,0.08)' : undefined;
                            const textColor = colorClass === 'brand' ? '#86154B' : undefined;
                            return (
                              <span key={key}
                                className={`inline-block px-2 py-0.5 text-xs rounded-full ${colorClass !== 'brand' ? `bg-${colorClass}-50 text-${colorClass}-700` : ''}`}
                                style={colorClass === 'brand' ? { backgroundColor: bgColor, color: textColor } : undefined}>
                                {sourceVal ? `${sourceVal} → ${val}` : val}
                              </span>
                            );
                          })}
                        </div>
                      </td>
                      <td className="px-4 py-2 text-sm text-gray-500 whitespace-nowrap">
                        {da.created_at ? new Date(da.created_at).toLocaleDateString('de-DE') : '-'}
                        {da.created_by_name ? ` ${da.created_by_name.split(' ').map(n => n[0]).join('').toUpperCase()}` : ''}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          );

          return (
            <>
              {angebotItems.length > 0 && (
                <div>
                  <h4 className="text-sm font-semibold mb-2" style={{ color: '#86154B' }}>Angebot ({angebotItems.length})</h4>
                  {renderTable(angebotItems, 'brand')}
                </div>
              )}
              {bestellungItems.length > 0 && (
                <div>
                  <h4 className="text-sm font-semibold text-green-700 mb-2">Bestellung ({bestellungItems.length})</h4>
                  {renderTable(bestellungItems, 'green')}
                </div>
              )}
            </>
          );
        })()}
      </div>
    ) : (
      <p className="text-gray-500">Keine geschmückten Produkte vorhanden</p>
    )}
  </div>
);

export default CustomerProductsTab;
