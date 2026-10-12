import React, { useState } from 'react';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { Plus, Trash2, Package, Pencil, Check, X } from 'lucide-react';
import { createPropertyResolver } from '../../utils/propertyResolver';

/** Frei wählbar, höchstens 40 Zeichen (seit 2026-10-12, vorher genau 7 Ziffern).
 *  Hier nur Leer und Länge als Hilfe beim Tippen; was sonst nicht geht
 *  (Tab, unsichtbare Zeichen) und ob die Nummer frei ist, sagt der Server
 *  (helpers/artikelnummer) - die Meldung erscheint als Toast. */
const MAX_LAENGE = 40;

/** Die Artikelnummer mit Stift zum Ändern. Ob sie frei ist, weiß nur der
 *  Server: er antwortet mit 409 und nennt das Produkt, das sie schon trägt. */
const Artikelnummer = ({ variant, onChangeNumber }) => {
  const nummer = variant.article_number_7 || '';
  const [bearbeiten, setBearbeiten] = useState(false);
  const [wert, setWert] = useState(nummer);
  const [speichert, setSpeichert] = useState(false);
  const zeichen = [...wert.trim()].length;
  const gueltig = zeichen > 0 && zeichen <= MAX_LAENGE;

  if (!bearbeiten) {
    return (
      <div className="flex items-center gap-2">
        <h4 className="font-semibold text-gray-900 text-lg" data-testid={`variant-number-${variant.id}`}>{nummer || variant.name}</h4>
        {onChangeNumber && (
          <button type="button" onClick={() => { setWert(nummer); setBearbeiten(true); }}
            className="text-gray-400 hover:text-[#86154B]" title="Artikelnummer ändern"
            data-testid={`variant-number-edit-${variant.id}`}>
            <Pencil className="h-3.5 w-3.5" />
          </button>
        )}
      </div>
    );
  }
  const speichern = async () => {
    if (!gueltig || speichert) return;
    setSpeichert(true);
    const ok = await onChangeNumber(variant.id, wert.trim());
    setSpeichert(false);
    if (ok) setBearbeiten(false);
  };
  return (
    <div>
      <div className="flex items-center gap-2">
        <Input value={wert} onChange={(e) => setWert(e.target.value)} maxLength={MAX_LAENGE}
          className="w-64 font-semibold" autoFocus
          onKeyDown={(e) => { if (e.key === 'Enter') speichern(); if (e.key === 'Escape') setBearbeiten(false); }}
          data-testid={`variant-number-input-${variant.id}`} />
        <Button size="sm" onClick={speichern} disabled={!gueltig || speichert} data-testid={`variant-number-save-${variant.id}`}>
          <Check className="h-4 w-4" />
        </Button>
        <Button size="sm" variant="ghost" onClick={() => setBearbeiten(false)}>
          <X className="h-4 w-4" />
        </Button>
      </div>
      <p className={`text-xs mt-1 ${gueltig || !wert ? 'text-gray-500' : 'text-red-600'}`}>
        Frei wählbar, höchstens {MAX_LAENGE} Zeichen, nicht doppelt (auch nicht in anderer Groß-/Kleinschreibung).
        Offene Anfragen und Angebote übernehmen die neue Nummer, bestellte und berechnete Belege behalten die alte.
      </p>
    </div>
  );
};

const ArticleVariantsTab = ({ article, productSettings, onAddVariant, onDeleteVariant, onChangeNumber }) => {
  // Druckseiten und Farbanzahl sind Options-Slugs aus Einstellungen → Produkt
  // (z. B. `ds1`, `fz2`). Ohne Auflösung stand hier jeder Wert außer `one_sided`
  // als „Beidseitig" und die Farbanzahl als roher Slug.
  const resolveProperty = createPropertyResolver(productSettings);
  return (
  <div className="space-y-6">
    <div className="flex justify-between items-center">
      <h3 className="text-lg font-semibold">Artikel</h3>
      <Button onClick={onAddVariant} data-testid="add-variant-btn">
        <Plus className="h-4 w-4 mr-2" />Neuen Artikel erstellen
      </Button>
    </div>

    {article.variants && article.variants.length > 0 ? (
      <div className="grid grid-cols-1 gap-4">
        {article.variants.map((variant, index) => (
          <div key={variant.id || index} className="card">
            <div className="card-body">
              <div className="flex justify-between items-start mb-4">
                <Artikelnummer variant={variant} onChangeNumber={onChangeNumber} />
                <Button size="sm" variant="ghost" onClick={() => onDeleteVariant(index)}>
                  <Trash2 className="h-4 w-4 text-red-500" />
                </Button>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                {/* Grunddaten & Maße */}
                <div className="space-y-2">
                  <h5 className="font-medium text-sm text-gray-700">Grunddaten & Maße</h5>
                  {variant.unit_price && <p className="text-sm"><strong>Preis:</strong> {variant.unit_price.toFixed(2)} €</p>}
                  {variant.width && <p className="text-sm"><strong>Breite:</strong> {variant.width} mm</p>}
                  {variant.length && <p className="text-sm"><strong>Länge:</strong> {variant.length} mm</p>}
                  {variant.bottom_width && <p className="text-sm"><strong>Breite unten:</strong> {variant.bottom_width} mm</p>}
                  {variant.bottom_fold && <p className="text-sm"><strong>Bodenfalte:</strong> {variant.bottom_fold} mm</p>}
                  {variant.header_size && <p className="text-sm"><strong>Header:</strong> {variant.header_size} mm</p>}
                  {variant.side_pocket && <p className="text-sm"><strong>Seitentasche:</strong> {variant.side_pocket} mm</p>}
                  {variant.folds && <p className="text-sm"><strong>Falten:</strong> {variant.folds} mm</p>}
                  {variant.flap && <p className="text-sm"><strong>Klappe:</strong> {variant.flap} mm</p>}
                  {variant.weight_per_1000 && <p className="text-sm"><strong>Gewicht/1000:</strong> {variant.weight_per_1000} kg</p>}
                </div>

                {/* Material & Druck */}
                <div className="space-y-2">
                  {article.has_material && variant.material && (
                    <>
                      <h5 className="font-medium text-sm text-gray-700">Material</h5>
                      <p className="text-sm"><strong>Typ:</strong> {variant.material?.toUpperCase()}</p>
                      {variant.material_thickness && <p className="text-sm"><strong>Stärke:</strong> {variant.material_thickness} µ</p>}
                    </>
                  )}
                  {article.has_printing && (
                    <>
                      <h5 className="font-medium text-sm text-gray-700">Druck</h5>
                      {variant.print_sides && variant.print_sides !== 'none' && (
                        <p className="text-sm"><strong>Seiten:</strong> {resolveProperty(variant.print_sides, 'print_sides')}</p>
                      )}
                      {variant.color_count && String(variant.color_count) !== '0' && (
                        <p className="text-sm"><strong>Farben:</strong> {resolveProperty(variant.color_count, 'color_count')}</p>
                      )}
                    </>
                  )}
                </div>
              </div>
            </div>
          </div>
        ))}
      </div>
    ) : (
      <div className="card">
        <div className="card-body text-center py-12">
          <Package className="h-16 w-16 mx-auto mb-4 text-gray-300" />
          <h3 className="text-lg font-medium text-gray-900 mb-2">Keine Artikel</h3>
          <p className="text-gray-500 mb-4">Erstellen Sie Artikel mit spezifischen Eigenschaften</p>
          <Button onClick={onAddVariant}><Plus className="h-4 w-4 mr-2" />Ersten Artikel erstellen</Button>
        </div>
      </div>
      )}
    </div>
  );
};

export default ArticleVariantsTab;
