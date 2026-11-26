import { masseText } from '../../shared/masse';
import React, { useEffect, useState } from 'react';
import { Button } from '../../ui/button';
import { Input } from '../../ui/input';
import { Info, Plus, Trash2, X } from 'lucide-react';
import { sucheProdukte } from '../../shared/articleSearch';
import { useArtikelSuche } from '../../shared/useArtikelSuche';
import { ladeArtikel, waehlbareProdukte } from '../../../utils/produktAuswahl';
import { ladefehler } from '../../../utils/ladefehler';
import TemplateFieldsSection from '../../shared/TemplateFieldsSection';
import { mitGewicht, gewichtGerechnet, describeWeightCalculation } from '../salesinquiry/InquiryFormHelpers';
import {
  zusatzmasse, hatMaterial, hatDruck, hatLaenge, templateVorbelegung, neuePosition, formAusVariante,
} from '../../shared/articleFields';

const neueStaffel = () => ({ _uid: crypto.randomUUID(), quantity: '', price_per_1000: '' });

const INITIAL_FORM = {
  material: '', material_thickness: '', material_look: '', compound_materials: [],
  width: '', length: '', weight_per_1000: '',
  bottom_width: '', bottom_fold: '', header_size: '', side_pocket: '', folds: '', flap: '',
  print_sides: 'none', color_count: '0', print_motif: '',
};

const aktiv = (optionen) => (optionen || []).filter((o) => o.is_active !== false);
const variantLabel = (v) => v.article_number_7 || v.name || '';

/**
 * „Position hinzufügen" auf der Angebots-Detailseite.
 *
 * Felder nach dem Produkt (`shared/articleFields`): nur die Zusatzmaße, die das
 * Produkt hat, Material und Druck nur, wenn es sie erfasst, darunter das
 * Produkt-Template. Bis 2026-10-07 waren alle Maße fest verdrahtet und das
 * Template fehlte ganz — die Position kam ohne `template_values` an.
 *
 * Mengen als Staffeln (seit 2026-10-12): die erste Zeile ist die Menge, jede
 * weitere eine Staffelmenge mit eigenem VK. Ab zwei Mengen baut
 * `neuePosition` daraus `staffed_prices` und je Menge eine Variante, wie beim
 * Neuanlegen. Vorher ging hier nur eine Menge.
 *
 * Produktauswahl ohne Artikel (seit 2026-11-24, CLAUDE.md §5.10): `articles`
 * ist die schlanke Liste, Artikelnummern sucht der Server (ab 2 Zeichen), die
 * Artikel des gewählten Produkts lädt `mitArtikeln`.
 */
const AddPositionModal = ({ show, onClose, quote, quoteId, apiClient, toast, articles, mitArtikeln, laedtArtikel, productSettings, weightRules, editForm, onDataRefresh }) => {
  const [articleSearch, setArticleSearch] = useState('');
  const [selectedArticle, setSelectedArticle] = useState(null);
  const [selectedVariant, setSelectedVariant] = useState(null);
  const [form, setForm] = useState({ ...INITIAL_FORM });
  const [staffeln, setStaffeln] = useState(() => [neueStaffel()]);
  const [template, setTemplate] = useState(null);
  const [templateLoading, setTemplateLoading] = useState(false);
  const [templateFelder, setTemplateFelder] = useState(null);

  // Das aktive Template des Produkts (1:1, §5.1). 404 heißt: keins hinterlegt.
  const articleId = selectedArticle?.id;
  useEffect(() => {
    setTemplate(null);
    if (!articleId) return undefined;
    let abgebrochen = false;
    setTemplateLoading(true);
    apiClient.get(`/articles/${articleId}/template`)
      .then((res) => { if (!abgebrochen) setTemplate(res.data); })
      .catch(() => { /* kein Template für dieses Produkt — der Abschnitt sagt das */ })
      .finally(() => { if (!abgebrochen) setTemplateLoading(false); });
    return () => { abgebrochen = true; };
  }, [articleId, apiClient]);

  // Ein anderes Template oder ein anderer Artikel setzt die Werte neu: ohne
  // Artikel die Vorgaben, mit Artikel seine gespeicherten Werte.
  useEffect(() => {
    setTemplateFelder(templateVorbelegung(template, selectedVariant));
  }, [template, selectedVariant]);

  const resetAndClose = () => {
    setArticleSearch('');
    setSelectedArticle(null);
    setSelectedVariant(null);
    setForm({ ...INITIAL_FORM });
    setStaffeln([neueStaffel()]);
    onClose();
  };

  const selectArticle = (article, variant = null) => {
    // Die Artikel des Produkts für „Bestehenden Artikel übernehmen“.
    if (!variant) mitArtikeln?.(article.id);
    setSelectedArticle(article);
    setArticleSearch(article.name);
    setSelectedVariant(variant);
    // Die Auswahl setzt alle Felder auf einmal - gerechnet wird gleich mit,
    // wie in „Neues Angebot". Bis 2026-10-07 erst bei der nächsten Eingabe.
    setForm((prev) => gewichtGerechnet(
      { ...INITIAL_FORM, ...formAusVariante(variant) },
      weightRules, article.name || '',
    ));
  };

  // Maß oder Material geändert: Gewicht/1000 aus den Geschäftsregeln, wie in
  // Anfrage und „Neues Angebot".
  const set = (key) => (e) => {
    const wert = e.target.value;
    setForm((prev) => mitGewicht({ ...prev, [key]: wert }, key, weightRules, selectedArticle?.name || ''));
  };

  /** Treffer der Nummernsuche: der volle Artikel (Spezifikation,
   *  `template_values`) kommt über `ladeArtikel`, die Suche liefert nur
   *  Kurzangaben. */
  const selectTreffer = async (article, treffer) => {
    let geladen;
    try {
      geladen = await ladeArtikel(apiClient, treffer.id);
    } catch (fehler) {
      ladefehler(toast, 'Artikel')(fehler);
      return;
    }
    if (!geladen) {
      toast({ title: 'Artikel nicht gefunden', description: 'Der Artikel wurde inzwischen gelöscht.', variant: 'destructive' });
      return;
    }
    selectArticle(article, geladen.variant);
  };

  const setStaffel = (index, key) => (e) => {
    const wert = e.target.value;
    setStaffeln((prev) => prev.map((s, i) => (i === index ? { ...s, [key]: wert } : s)));
  };
  const staffelDazu = () => setStaffeln((prev) => [...prev, neueStaffel()]);
  const staffelWeg = (index) => setStaffeln((prev) => prev.filter((_, i) => i !== index));

  const addPosition = async () => {
    if (!selectedArticle) {
      toast({ title: "Fehler", description: "Bitte wählen Sie einen Artikel aus.", variant: "destructive" });
      return;
    }
    const existingItems = editForm.items || quote.items || [];
    const newItem = neuePosition({
      id: crypto.randomUUID(),
      positionNumber: existingItems.length + 1,
      article: selectedArticle,
      variant: selectedVariant,
      form,
      template,
      templateFelder,
      staffeln,
    });

    // Eigener Endpunkt statt PUT mit dem ganzen Angebot: der Server vergibt
    // die Positionsnummer, verknüpft die Spezifikation mit einem bestehenden
    // Artikel oder legt einen neuen an und rechnet die Summen.
    try {
      const res = await apiClient.post(`/sales-quotes/${quoteId}/items`, newItem);
      const pos = res.data?.item || newItem;
      const artikel = pos.variant_number ? `, Artikel ${pos.variant_number}` : '';
      toast({ title: "Erfolg", description: `Position ${pos.position_number} (${selectedArticle.name}${artikel}) hinzugefügt.` });
      resetAndClose();
      onDataRefresh();
    } catch (error) {
      toast({
        title: "Fehler",
        description: error.response?.data?.detail || "Position konnte nicht hinzugefügt werden.",
        variant: "destructive",
      });
    }
  };

  // Namen aus der Produktauswahl, Artikelnummern vom Server – nur solange
  // gesucht und noch nichts gewählt ist. Vor dem `return null`: ein Hook.
  const sucheOffen = show && Boolean(articleSearch) && !selectedArticle;
  const artikelSuche = useArtikelSuche(apiClient, sucheOffen ? articleSearch : '', { toast });

  if (!show) return null;

  // Stillgelegte Produkte stehen nicht zur Wahl (CLAUDE.md §5.1a).
  const treffer = sucheOffen
    ? sucheProdukte(waehlbareProdukte(articles), articleSearch, artikelSuche.treffer) : [];
  // Die Artikel des gewählten Produkts, sobald geladen (`mitArtikeln`).
  const produktArtikel = (articles || []).find((a) => a.id === selectedArticle?.id)?.variants
    || selectedArticle?.variants || [];
  const artikelLaden = Boolean(selectedArticle && laedtArtikel?.(selectedArticle.id))
    && produktArtikel.length === 0;
  const masse = zusatzmasse(selectedArticle);
  const mitMaterial = hatMaterial(selectedArticle);
  const mitDruck = hatDruck(selectedArticle);
  const mitLaenge = hatLaenge(selectedArticle, form);
  const gewichtsHerleitung = describeWeightCalculation(form, selectedArticle?.name || '', weightRules);

  return (
    <div className="fixed inset-0 bg-black/50 flex items-start justify-center z-50 pt-10 overflow-y-auto">
      <div className="bg-white rounded-lg shadow-xl w-full max-w-3xl my-6 mx-4">
        <div className="flex items-center justify-between p-4 border-b">
          <h2 className="text-lg font-semibold">Neue Position hinzufügen</h2>
          <Button variant="ghost" size="sm" onClick={resetAndClose}><X className="h-4 w-4" /></Button>
        </div>
        <div className="p-4 space-y-4 max-h-[70vh] overflow-y-auto" style={{ overflow: !selectedArticle && articleSearch ? 'visible' : undefined }}>
          {/* Produkt- und Artikelsuche, über Name und Artikelnummer */}
          <div>
            <label className="text-sm font-medium text-gray-700 block mb-1">Produkt / Artikel suchen</label>
            <div className="relative">
              <Input
                placeholder="Produktname oder Artikelnummer..."
                value={articleSearch}
                onChange={(e) => { setArticleSearch(e.target.value); setSelectedArticle(null); setSelectedVariant(null); }}
                data-testid="add-pos-article-search"
              />
              {articleSearch && !selectedArticle && (
                treffer.length > 0 || artikelSuche.laedt ? (
                  <div className="absolute z-50 w-full mt-1 bg-white border rounded-lg shadow-lg max-h-60 overflow-y-auto">
                    {treffer.map(({ article, variants }) => (
                      <React.Fragment key={article.id}>
                        <button type="button" onClick={() => selectArticle(article)} className="w-full text-left px-3 py-2 hover:bg-gray-100 text-sm border-b">
                          <span className="font-medium">{article.name}</span>
                        </button>
                        {variants.map((v) => (
                          <button key={v.id} type="button" onClick={() => selectTreffer(article, v)} className="w-full text-left pl-8 pr-3 py-1.5 hover:bg-gray-100 text-sm border-b">
                            <span className="text-gray-700">{variantLabel(v)}</span>
                            {masseText(v.width, v.length) && <span className="text-gray-400 ml-2 text-xs">{masseText(v.width, v.length)}</span>}
                          </button>
                        ))}
                      </React.Fragment>
                    ))}
                    {artikelSuche.laedt && (
                      <div className="px-3 py-2 text-xs text-gray-500" data-testid="add-pos-article-searching">Artikelnummern werden gesucht…</div>
                    )}
                    {!artikelSuche.laedt && artikelSuche.gekappt && (
                      <div className="px-3 py-2 text-xs text-gray-500">Weitere Artikel gefunden – bitte die Suche genauer fassen.</div>
                    )}
                  </div>
                ) : (
                  <div className="absolute z-50 w-full mt-1 bg-white border rounded-lg shadow-lg">
                    <div className="px-3 py-2 text-sm text-gray-500">Kein Ergebnis gefunden</div>
                  </div>
                )
              )}
            </div>
            {selectedArticle && (
              <div className="mt-2 flex items-center gap-2 text-sm bg-gray-50 rounded px-3 py-2">
                <span className="font-medium">{selectedArticle.name}</span>
                {selectedVariant && <span className="text-gray-600">- {variantLabel(selectedVariant)}</span>}
                <button type="button" onClick={() => { setSelectedArticle(null); setSelectedVariant(null); setArticleSearch(''); }} className="ml-auto text-gray-400 hover:text-red-500"><X className="h-3.5 w-3.5" /></button>
              </div>
            )}
          </div>

          {/* Bestehenden Artikel wählen (optional) */}
          {selectedArticle && !selectedVariant && artikelLaden && (
            <p className="text-xs text-gray-500" data-testid="add-pos-variants-loading">Artikel des Produkts werden geladen…</p>
          )}
          {selectedArticle && !selectedVariant && produktArtikel.length > 0 && (
            <div>
              <label className="text-sm font-medium text-gray-700 block mb-1">Bestehenden Artikel übernehmen (optional)</label>
              <div className="space-y-1 max-h-40 overflow-y-auto">
                {produktArtikel.map((variant) => (
                  <button key={variant.id} type="button" onClick={() => selectArticle(selectedArticle, variant)} className="w-full text-left px-3 py-2 hover:bg-gray-100 text-sm border rounded">
                    <span className="font-medium">{variantLabel(variant)}</span>
                    {masseText(variant.width, variant.length) && <span className="text-gray-500 ml-2">{masseText(variant.width, variant.length)}</span>}
                  </button>
                ))}
              </div>
            </div>
          )}

          {selectedArticle && (
            <>
              {/* Menge und Staffelmengen, je Zeile mit VK/1.000 */}
              <div data-testid="add-pos-staffeln">
                <div className="grid grid-cols-[1fr_1fr_2rem] gap-x-4 gap-y-2 items-end">
                  {staffeln.map((s, i) => (
                    <React.Fragment key={s._uid}>
                      <div>
                        <label className="text-sm font-medium text-gray-700 block mb-1">{i === 0 ? 'Menge (Stück)' : `Staffelmenge ${i + 1} (Stück)`}</label>
                        <Input type="number" value={s.quantity} onChange={setStaffel(i, 'quantity')}
                          data-testid={i === 0 ? 'add-pos-quantity' : `add-pos-staffel-${i}-quantity`} placeholder="z.B. 10000" />
                      </div>
                      <div>
                        <label className="text-sm font-medium text-gray-700 block mb-1">Preis pro 1.000 Stk. (€)</label>
                        <Input type="number" step="0.01" value={s.price_per_1000} onChange={setStaffel(i, 'price_per_1000')}
                          data-testid={i === 0 ? 'add-pos-total-price' : `add-pos-staffel-${i}-price`} placeholder="z.B. 50.00" />
                      </div>
                      <div className="pb-2">
                        {i > 0 && (
                          <button type="button" onClick={() => staffelWeg(i)} className="text-gray-400 hover:text-red-500"
                            title="Staffelmenge entfernen" data-testid={`add-pos-staffel-${i}-remove`}>
                            <Trash2 className="h-4 w-4" />
                          </button>
                        )}
                      </div>
                    </React.Fragment>
                  ))}
                </div>
                <div className="flex items-center gap-3 mt-2">
                  <Button type="button" variant="outline" size="sm" onClick={staffelDazu} data-testid="add-pos-staffel-add">
                    <Plus className="h-3.5 w-3.5 mr-1" />Staffelmenge
                  </Button>
                  {staffeln.length > 1 && (
                    <span className="text-xs text-gray-500">
                      Je Menge entsteht eine Zeile in der Artikeltabelle; EK und Lieferant dort im Bearbeiten-Modus.
                    </span>
                  )}
                </div>
              </div>

              {/* Maße: Breite und Gewicht immer, Länge ohne Meterware (`hatLaenge`),
                  Zusatzmaße nur die des Produkts */}
              <div data-testid="add-pos-dimensions">
                <h4 className="text-sm font-semibold text-gray-800 mb-2">Maße & Gewicht</h4>
                <div className="grid grid-cols-3 gap-3">
                  <div>
                    <label className="text-xs text-gray-500">Breite (mm)</label>
                    <Input type="number" step="0.1" value={form.width} onChange={set('width')} />
                  </div>
                  {mitLaenge && (
                    <div>
                      <label className="text-xs text-gray-500">Länge (mm)</label>
                      <Input type="number" step="0.1" value={form.length} onChange={set('length')} />
                    </div>
                  )}
                  <div>
                    <label className="text-xs text-gray-500 flex items-center gap-1">
                      <span>Gewicht/1000 {weightRules?.enabled ? '(auto)' : '(kg)'}</span>
                      {gewichtsHerleitung && (
                        <span title={gewichtsHerleitung} className="text-gray-400 hover:text-[#86154B] cursor-help" data-testid="add-pos-weight-info" aria-label="Berechnungsdetails">
                          <Info className="h-3 w-3" />
                        </span>
                      )}
                    </label>
                    <Input type="number" step="0.01" value={form.weight_per_1000} onChange={set('weight_per_1000')} data-testid="add-pos-weight" />
                  </div>
                  {masse.map((m) => (
                    <div key={m.key}>
                      <label className="text-xs text-gray-500">{m.label}</label>
                      <Input type="number" step="0.1" value={form[m.key]} onChange={set(m.key)} data-testid={`add-pos-${m.key}`} />
                    </div>
                  ))}
                </div>
              </div>

              {mitMaterial && (
                <div>
                  <h4 className="text-sm font-semibold text-gray-800 mb-2">Material</h4>
                  <div className="grid grid-cols-3 gap-3">
                    <div>
                      <label className="text-xs text-gray-500">Material</label>
                      <select className="w-full border rounded-md px-3 py-2 text-sm" value={form.material} onChange={set('material')}>
                        <option value="">-- Auswählen --</option>
                        {aktiv(productSettings?.material_types).map((opt) => <option key={opt.value} value={opt.value}>{opt.label}</option>)}
                      </select>
                    </div>
                    <div>
                      <label className="text-xs text-gray-500">Stärke (µ)</label>
                      <Input type="number" step="0.1" value={form.material_thickness} onChange={set('material_thickness')} />
                    </div>
                    <div>
                      <label className="text-xs text-gray-500">Material-Optik</label>
                      <select className="w-full border rounded-md px-3 py-2 text-sm" value={form.material_look} onChange={set('material_look')}>
                        <option value="">-- Auswählen --</option>
                        {aktiv(productSettings?.material_look_options).map((opt) => <option key={opt.value} value={opt.value}>{opt.label}</option>)}
                      </select>
                    </div>
                  </div>
                </div>
              )}

              {mitDruck && (
                <div>
                  <h4 className="text-sm font-semibold text-gray-800 mb-2">Druck</h4>
                  <div className="grid grid-cols-3 gap-3">
                    <div>
                      <label className="text-xs text-gray-500">Druckseiten</label>
                      <select className="w-full border rounded-md px-3 py-2 text-sm" value={form.print_sides} onChange={set('print_sides')}>
                        <option value="none">Kein Druck</option>
                        {aktiv(productSettings?.print_sides_options).map((opt) => <option key={opt.value} value={opt.value}>{opt.label}</option>)}
                      </select>
                    </div>
                    <div>
                      <label className="text-xs text-gray-500">Farben</label>
                      <select className="w-full border rounded-md px-3 py-2 text-sm" value={form.color_count} onChange={set('color_count')}>
                        <option value="0">0</option>
                        {aktiv(productSettings?.color_count_options).map((opt) => <option key={opt.value} value={opt.value}>{opt.label}</option>)}
                      </select>
                    </div>
                    <div>
                      <label className="text-xs text-gray-500">Druckmotiv</label>
                      <select className="w-full border rounded-md px-3 py-2 text-sm" value={form.print_motif} onChange={set('print_motif')}>
                        <option value="">-- Auswählen --</option>
                        {aktiv(productSettings?.print_motif_options).map((opt) => <option key={opt.value} value={opt.value}>{opt.label}</option>)}
                      </select>
                    </div>
                  </div>
                </div>
              )}

              {/* Produkt-Template */}
              <TemplateFieldsSection
                template={template}
                loading={templateLoading}
                templateValues={templateFelder?.template_values || {}}
                onChange={(vals) => setTemplateFelder((prev) => ({ ...prev, template_values: vals }))}
              />
            </>
          )}
        </div>
        <div className="flex justify-end gap-2 p-4 border-t">
          <Button variant="ghost" onClick={resetAndClose}>Abbrechen</Button>
          <Button onClick={addPosition} disabled={!selectedArticle || templateLoading} data-testid="add-pos-confirm-btn">
            <Plus className="h-4 w-4 mr-2" />Hinzufügen
          </Button>
        </div>
      </div>
    </div>
  );
};

export default AddPositionModal;
