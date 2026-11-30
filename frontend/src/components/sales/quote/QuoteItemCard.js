import { masseText } from '../../shared/masse';
import React, { useState, useEffect } from 'react';
import { Button } from '../../ui/button';
import { Input } from '../../ui/input';
import { Package, Sparkles, Trash2, Calculator, ChevronDown, ChevronUp, Warehouse } from 'lucide-react';
import ProductSpecDisplay, { druckAlternativeText, materialAlternativeText } from '../../shared/ProductSpecDisplay';
import TemplateValuesDisplay from '../../shared/TemplateValuesDisplay';
import DynamicFormRenderer from '../../shared/DynamicFormRenderer';
import ClicheCostsDisplay from '../../shared/ClicheCostsDisplay';
import AttachmentUploader from '../../shared/AttachmentUploader';
// Summenlogik liegt in quoteTotals.js, damit das Neuanlage-Formular dieselbe nutzt.
import { calcItemTotalFromVariants, frachtbetrag, recalcTotals } from './quoteTotals';
import { taxFactorFromDocument } from '../../../utils/taxRate';
import { zusatzmasse, hatMaterial, hatDruck, hatLaenge } from '../../shared/articleFields';
import { staffelnOhnePreis } from './pdfStaffeln';
import { ohneMenge, ohneVerkaufspreis } from './verkaufspreis';
import { angeboteneSpezifikation, gewaehlteZeile, kombiSchluessel } from '../../../utils/preiszeilen';
import PreiszeilenTabelle, { PreisFeld } from '../../shared/PreiszeilenTabelle';
import { maskenPosition } from './zeilenAbgleich';

const QuoteItemCard = ({ item, index, editing, editItem, resolveProperty, productSettings, quote, quoteId, apiClient, toast, onUpdateItem, onRemovePosition, onOpenDecorate, onLoadData, editForm, setEditForm, suppliers, saveEndpoint, hidePriceCategories, freiHausSchwelle, articles = [], lieferantenNotiz = false, pdfHinweis = false }) => {
  const [isCollapsed, setIsCollapsed] = useState(false);
  const endpoint = saveEndpoint || `/sales-quotes/${quoteId}`;
  const colorCountOptions = productSettings?.color_count_options || [];

  // Die Freigabe legt die gewählte Staffelmenge in `selected_quantity`;
  // `quantity` bleibt die angebotene Basismenge. Ab dann zählt die gewählte —
  // genau wie serverseitig in `utils/pricing.effective_quantity`, aus dem
  // Bestellung, AB und Produktionsplan ihre Menge ziehen.
  const releasedQty = item.selected_quantity ?? null;
  const effectiveQty = releasedQty ?? item.quantity;

  /* Staffelmengen — die freigegebene Menge ist hervorgehoben. Ohne die Markierung
     stand die Auswahl nirgends am Beleg und war nur im Freigabe-Dialog zu sehen.
     Der Block steht im Bearbeiten- und im Anzeigemodus, deshalb einmal hier. */
  const staffedPricesBlock = item.staffed_prices && item.staffed_prices.length > 0 ? (
    <div className="mt-3 border-t pt-3">
      <h5 className="font-semibold text-gray-900 mb-2 text-sm">Staffelmengen</h5>
      <div className="flex flex-wrap gap-2">
        {item.staffed_prices.map((staff, idx) => {
          const freigegeben = releasedQty != null && Number(staff.quantity) === Number(releasedQty);
          return (
            <span
              key={idx}
              className={`border rounded px-3 py-1 text-sm font-medium inline-flex items-center gap-1.5 ${
                freigegeben
                  ? 'bg-green-100 border-green-400 text-green-800 font-semibold'
                  : 'bg-gray-100'
              }`}
              data-testid={`quote-staffel-${index}-${idx}`}
            >
              {(staff.quantity || 0).toLocaleString('de-DE')} Stk
              {freigegeben && <span className="text-[10px] uppercase tracking-wide">freigegeben</span>}
            </span>
          );
        })}
      </div>
      {releasedQty != null && !item.staffed_prices.some((s) => Number(s.quantity) === Number(releasedQty)) && (
        // Freigegeben wurde eine Menge, die es als Staffel nicht (mehr) gibt —
        // etwa weil die Staffeln nach der Freigabe geändert wurden.
        <p className="text-[11px] text-amber-700 mt-1" data-testid={`quote-staffel-orphan-${index}`}>
          Freigegeben: {releasedQty.toLocaleString('de-DE')} Stk. — steht in keiner Staffel.
        </p>
      )}
    </div>
  ) : null;

  /* Hinweis auf der Angebotsseite (`pdfHinweis`, CLAUDE.md §5.5i): Stückzahlen,
     die im Angebots-PDF ohne VK stünden – dort steht dann ein Strich. Beim
     Bearbeiten mit den Werten des Formulars, damit der Hinweis beim Eintragen
     des VK verschwindet. */
  const aufloesen = (wert, feld) => (resolveProperty ? resolveProperty(wert, feld) : wert);
  const ohnePreis = pdfHinweis
    ? staffelnOhnePreis(editing && editItem ? editItem : item,
      (wert) => aufloesen(wert, 'material'), aufloesen)
    : [];
  /* Position ohne Verkaufspreis (seit 2026-11-26 für jedes Angebot): der
     Server sperrt Freigabe, Versand und AB (`sales.assert_verkaufspreise`).
     Auf der Angebotsseite (`pdfHinweis`) als Sperre gesagt, auf der AB nur
     festgestellt. Nach der Freigabe zählt die freigegebene Staffel. */
  const ohneVk = ohneVerkaufspreis(editing && editItem ? { ...item, ...editItem } : item);
  const keinVkText = pdfHinweis
    ? 'Kein Verkaufspreis – Freigabe, Versand und AB gesperrt'
    : 'Kein Verkaufspreis';
  const hatVarianten = (item.variants || []).length > 0;
  const vkSperreBlock = ohneVk && hatVarianten ? (
    <p className="mt-2 text-xs font-medium text-red-600" data-testid={`quote-kein-vk-${index}`}>
      {keinVkText}
    </p>
  ) : null;
  /* Position ohne Menge (Preis je Kombination, seit 2026-11-27): dieselbe
     Sperre wie ohne Verkaufspreis (`sales.assert_mengen`) – ein Angebot aus
     einer Einkaufsanfrage ohne Menge bekommt die Menge erst hier. */
  const keineMenge = ohneMenge(editing && editItem ? { ...item, ...editItem } : item);
  const keineMengeBlock = keineMenge ? (
    <p className="mt-2 text-xs font-medium text-red-600" data-testid={`quote-keine-menge-${index}`}>
      {pdfHinweis ? 'Keine Menge – Freigabe, Versand und AB gesperrt' : 'Keine Menge'}
      {pdfHinweis && !editing ? ' – Menge über „Bearbeiten“ eintragen' : ''}
    </p>
  ) : null;
  /* Menge für eine Position mit Preiszeilen, die noch keine trägt (Angebot
     aus einer Einkaufsanfrage ohne Menge, seit 2026-11-27): nur auf der
     Angebotsseite (`pdfHinweis`) – dort gleicht das Speichern die Zeilen ab
     (`quote/zeilenAbgleich`), und die Zeile ohne Menge wird mit allen Werten
     die Zeile der Basismenge. Entschieden wird am **gespeicherten** Stand,
     damit das Feld beim Tippen stehen bleibt. Positionen mit Mengen oder
     Staffeln bekommen es nicht – deren Staffeln bleiben unveränderlich. */
  const mengeNachtragen = pdfHinweis && hatVarianten
    && !(Number(item.quantity) > 0) && !(item.staffed_prices || []).length;
  const pdfHinweisBlock = ohnePreis.length > 0 ? (
    <div className="mt-2 space-y-0.5" data-testid={`quote-pdf-ohne-preis-${index}`}>
      {ohnePreis.map(({ menge, material, druck }) => (
        <p key={JSON.stringify([material || '', druck || '', menge])} className="text-[11px] text-amber-700">
          Staffel {menge.toLocaleString('de-DE')} Stk
          {[material, druck ? `Druck: ${druck}` : null].filter(Boolean).length
            ? ` (${[material, druck ? `Druck: ${druck}` : null].filter(Boolean).join(', ')})` : ''}
          {' '}ohne VK – erscheint im PDF mit Strich
        </p>
      ))}
    </div>
  ) : null;

  // Welche Felder das Produkt hat (`shared/articleFields`). Ein Maß mit Wert
  // bleibt sichtbar, auch wenn das Produkt es nicht mehr kennt — es steht
  // auf dem Beleg und muss änderbar bleiben.
  const editArticle = articles.find((a) => a.id === (editItem?.article_id || item?.article_id)) || null;
  const editMasse = zusatzmasse(editArticle, editItem);
  const editMaterial = hatMaterial(editArticle) || Boolean(editItem?.material);
  const editDruck = hatDruck(editArticle) || Boolean(editItem?.print_sides && editItem.print_sides !== 'none');
  const editLaenge = hatLaenge(editArticle, editItem);

  // Load product-template for dynamic form in edit mode
  const [template, setTemplate] = useState(null);
  useEffect(() => {
    const articleId = editing ? editItem?.article_id : item?.article_id;
    if (!editing || !articleId || !apiClient) { setTemplate(null); return; }
    let cancelled = false;
    (async () => {
      try {
        const res = await apiClient.get(`/articles/${articleId}/template`);
        if (!cancelled) setTemplate(res.data);
      } catch {
        if (!cancelled) setTemplate(null);
      }
    })();
    return () => { cancelled = true; };
  }, [editing, editItem?.article_id, item?.article_id, apiClient]);

  const selectPrice = async (priceStr, label) => {
    const parsePrice = (val) => val ? parseFloat(val.replace(/[^\d.,]/g, '').replace(',', '.')) : null;
    const pricePer1000 = parsePrice(priceStr);
    if (!pricePer1000) return;
    const unitPrice = pricePer1000 / 1000;
    const qty = editing ? (editItem?.quantity || 0) : (item.quantity || 0);
    const totalPrice = Math.round(unitPrice * qty * 100) / 100;
    if (editing) {
      const items = [...editForm.items];
      items[index] = { ...items[index], price_per_1000: pricePer1000, unit_price: unitPrice, total_price: totalPrice };
      const totals = recalcTotals(items, quote?.status, colorCountOptions, taxFactorFromDocument(quote),
                             frachtbetrag({ ...quote, items }, freiHausSchwelle));
      setEditForm({ ...editForm, items, ...totals });
      toast({ title: "Preis übernommen", description: `${label}: ${pricePer1000.toFixed(2)} €/1000` });
    } else {
      try {
        const updatedItems = [...quote.items];
        updatedItems[index] = { ...updatedItems[index], price_per_1000: pricePer1000, unit_price: unitPrice, total_price: totalPrice };
        const totals = recalcTotals(updatedItems, quote?.status, colorCountOptions, taxFactorFromDocument(quote),
                                     frachtbetrag({ ...quote, items: updatedItems }, freiHausSchwelle));
        await apiClient.put(endpoint, { ...quote, items: updatedItems, ...totals });
        toast({ title: "Preis übernommen", description: `${label}: ${pricePer1000.toFixed(2)} €/1000` });
        onLoadData();
      } catch (err) {
        console.error('[selectPrice] failed:', err);
        toast({ title: "Fehler", description: "Preis konnte nicht gespeichert werden", variant: "destructive" });
      }
    }
    setIsCollapsed(true);
  };

  const renderPriceCategories = () => {
    const calcResult = item.price_calculation?.result;
    const preise = calcResult?.preise;
    const rptList = calcResult?.rpt;
    const rptArt = rptList?.[0]?.art;
    const hasPreise = preise?.some(p => p?.v);
    const hasRpt = rptList?.some(rr => rr?.vk || rr?.vk_3_rabatt || rr?.vk_5_rabatt);
    if (!hasPreise && !hasRpt) return null;

    if (isCollapsed) {
      return (
        <button
          onClick={() => setIsCollapsed(false)}
          className="flex items-center gap-2 text-xs text-green-700 hover:text-green-900 transition-colors"
          data-testid={`price-categories-expand-${index}`}
          title="Preiskategorien anzeigen"
        >
          <Calculator className="h-3.5 w-3.5" />
          <span>Preiskategorien anzeigen</span>
        </button>
      );
    }

    return (
      <div className="space-y-2">
        {hasPreise && (
          <div className="bg-green-50 border border-green-200 rounded-lg p-3">
            <div className="flex items-center gap-3 mb-2">
              <p className="text-xs font-semibold text-green-800" data-testid={`price-categories-label-${index}`}>Preiskategorien</p>
              {rptArt && <span className="text-xs bg-amber-100 text-amber-800 px-2 py-0.5 rounded">RPT: {rptArt}</span>}
              <span className="text-xs text-green-600">(Klick = Verkaufspreis übernehmen)</span>
            </div>
            <div className="grid grid-cols-3 gap-2">
              {preise.map((p, pi) => (
                p.v ? (
                  <div key={pi} className="bg-white rounded p-2 border border-green-100 text-sm" data-testid={`price-category-${index}-${pi}`}>
                    <p className="text-xs text-gray-500 font-medium mb-1">Kategorie {pi + 1}</p>
                    {[{l:'VK', v: p.v}, {l:'VK -3%', v: p.vk_3_rabatt}, {l:'VK -5%', v: p.vk_5_rabatt}].map(({l, v}) => (
                      <div key={l}
                        data-testid={`price-select-${index}-${pi}-${l.replace(/\s+/g, '')}`}
                        className={`flex justify-between ${v ? 'cursor-pointer hover:bg-green-100 rounded px-1 -mx-1 transition-colors' : ''}`}
                        onClick={() => v && selectPrice(v, l)}
                      >
                        <span className="text-xs text-gray-500">{l}:</span>
                        <span className="font-semibold text-xs">{v || '-'}</span>
                      </div>
                    ))}
                  </div>
                ) : null
              ))}
            </div>
          </div>
        )}
        {hasRpt && (
          <div className="bg-amber-50 border border-amber-200 rounded-lg p-3">
            <div className="flex items-center gap-3 mb-2">
              <p className="text-xs font-semibold text-amber-700" data-testid={`rpt-categories-label-${index}`}>RPT-Preise</p>
              <span className="text-xs text-amber-600">(Orientierung)</span>
            </div>
            <div className="grid grid-cols-3 gap-2">
              {rptList.filter(rr => rr?.vk || rr?.vk_3_rabatt || rr?.vk_5_rabatt).map((rr, ri) => (
                <div key={ri} className="bg-white rounded p-2 border border-amber-100 text-sm" data-testid={`rpt-category-${index}-${ri}`}>
                  {rr.art && <p className="text-xs font-semibold text-amber-800 mb-1">{rr.art}</p>}
                  {[{l:'VK', v: rr.vk}, {l:'VK -3%', v: rr.vk_3_rabatt}, {l:'VK -5%', v: rr.vk_5_rabatt}].map(({l, v}) => (
                    <div key={l}
                      data-testid={`rpt-select-${index}-${ri}-${l.replace(/\s+/g, '')}`}
                      className="flex justify-between px-1 -mx-1"
                    >
                      <span className="text-xs text-gray-500">{l}:</span>
                      <span className="font-semibold text-xs">{v || '-'}</span>
                    </div>
                  ))}
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    );
  };

  /* Nach der Freigabe zeigt das **Angebot** weiter das Angebotene (Preis je
     Kombination, Schritt D): Hauptauswahl aus `offered_spec`, Alternativen
     als „(Alt: …)“ – die gewählte Alternative steht dort, nicht noch einmal
     als Hauptauswahl. Darunter eine Zeile „Freigegeben: …“ mit der gewählten
     Spezifikation (Hauptfelder) und Menge. Nur auf der Angebotsseite
     (`pdfHinweis`); die AB trägt kein `offered_spec` und zeigt die gewählte.
     Ohne `offered_spec` (Altbestand) bleibt es, wie es war. */
  const angebotsAnsicht = pdfHinweis && item.offered_spec && typeof item.offered_spec === 'object';
  const angeboten = angebotsAnsicht ? angeboteneSpezifikation(item) : null;
  const specItem = angebotsAnsicht
    ? { ...item, ...angeboten, compound_materials: angeboten.compound_materials || [] }
    : item;
  const freigabeZeile = angebotsAnsicht && item.approved === true && releasedQty != null
    && (hatVarianten || kombiSchluessel(item) !== kombiSchluessel(angeboten));

  const renderProductSpec = () => (
    <>
      <ProductSpecDisplay item={specItem} resolveProperty={resolveProperty} decorations={item.decorations} mitAlternativen />
      {freigabeZeile && (
        <p
          className="mt-2 inline-flex flex-wrap items-center gap-1.5 bg-green-100 border border-green-400 text-green-800 rounded px-2 py-1 text-sm"
          data-testid={`quote-freigegeben-${index}`}
        >
          <span className="text-[10px] uppercase tracking-wide font-semibold">Freigegeben:</span>
          <span className="font-medium">
            {[
              materialAlternativeText(item, aufloesen) || 'ohne Material',
              druckAlternativeText(item, aufloesen) || 'unbedruckt',
              `${Number(effectiveQty || 0).toLocaleString('de-DE')} Stk`,
            ].join(' · ')}
          </span>
        </p>
      )}
    </>
  );

  return (
    <div className="card">
      <div className="card-header flex justify-between items-center">
        <div className="min-w-0">
          <h3 className="card-title flex items-center gap-2 flex-wrap">
            <Package className="h-4 w-4" />
            Position {item.position_number} - {item.article_name}
            {/* Lagerware wird nicht bestellt, sondern über die AB aus dem Bestand
                entnommen — das muss man der Position ansehen. */}
            {item.is_stock_item && (
              <span
                className="text-xs bg-emerald-50 text-emerald-700 border border-emerald-200 px-2 py-0.5 rounded-full inline-flex items-center gap-1"
                data-testid={`quote-item-stock-badge-${index}`}
              >
                <Warehouse className="h-3 w-3" /> Lagerware
              </span>
            )}
            {item.approved === false && quote.approved && (
              <span className="text-xs bg-red-100 text-red-600 px-2 py-0.5 rounded-full">Nicht gewählt</span>
            )}
            {item.approved === true && (
              <span className="text-xs bg-green-100 text-green-700 px-2 py-0.5 rounded-full">Freigegeben</span>
            )}
            {item.decorated_number && (
              <span className="text-xs bg-[#86154B]/10 text-[#86154B] px-2 py-0.5 rounded-full">{item.decoration_name || item.decorated_number}</span>
            )}
          </h3>
          {/* Artikelnummer wie auf dem Beleg (pdf_service._render_position_row):
              ohne sie ist bei mehreren Artikeln je Produkt nicht erkennbar,
              welcher gemeint ist. */}
          {item.variant_number && (
            <p
              className="text-xs text-gray-500 mt-0.5"
              data-testid={`quote-item-variant-number-${index}`}
            >
              Artikel {item.variant_number}
            </p>
          )}
        </div>
        <div className="flex gap-2 flex-shrink-0">
          {!editing && (
            <Button variant="outline" size="sm" onClick={() => onOpenDecorate(item, index)}
              className={`${item.decorations && Object.keys(item.decorations).length > 0 ? 'bg-[#86154B]/5 border-[#86154B]/30 text-[#86154B]' : ''}`}
              data-testid={`decorate-btn-${index}`}>
              <Sparkles className="h-3 w-3 mr-1" />
              Schmücken
              {item.decorations && Object.keys(item.decorations).length > 0 && (
                <span className="ml-1 text-xs bg-[#86154B]/20 px-1 rounded">✓</span>
              )}
            </Button>
          )}
          <Button variant="ghost" size="sm" onClick={() => onRemovePosition(index)}
            className="text-red-500 hover:text-red-700 hover:bg-red-50"
            data-testid={`remove-position-btn-${index}`}
            title="Position entfernen">
            <Trash2 className="h-3.5 w-3.5" />
          </Button>
        </div>
      </div>
      <div className="card-body space-y-4">
        {/* Einkaufsinformationen - nur anzeigen wenn KEINE Artikel existieren */}
        {!(item.variants && item.variants.length > 0) && (item.supplier_name || item.cliche_costs !== null || item.delivery_time_min || item.delivery_time_max || item.supplier_delivery_time_min || item.supplier_delivery_time_max) && (
          <div className="bg-blue-50 border border-blue-200 rounded-lg p-3">
            <h4 className="font-semibold text-blue-800 mb-2 text-sm flex items-center gap-2">
              <Package className="h-4 w-4" />
              Einkaufsinformationen
            </h4>
            <div className="grid grid-cols-3 gap-4 text-sm">
              {item.supplier_name && (
                <div>
                  <span className="text-[#86154B]">Lieferant:</span>
                  <span className="font-medium ml-2">{item.supplier_name}</span>
                </div>
              )}
              {/* Im Bearbeiten-Modus immer sichtbar – vorher gab es ohne bereits
                  gesetzten Wert gar kein Eingabefeld (Bestellung machte es anders). */}
              {(editing || (item.cliche_costs !== null && item.cliche_costs !== undefined)) && (
                <ClicheCostsDisplay
                  item={editing ? { ...item, ...editItem } : item}
                  colorCountOptions={colorCountOptions}
                  editing={editing}
                  onChange={(v) => onUpdateItem(index, 'cliche_costs', v)}
                  testId={index}
                  compact
                />
              )}
              {(item.delivery_time_min || item.delivery_time_max) && (
                <div>
                  <span className="text-[#86154B]">Lieferzeit:</span>
                  <span className="font-medium ml-2">
                    {item.delivery_time_min && item.delivery_time_max
                      ? `${item.delivery_time_min} - ${item.delivery_time_max} Wochen`
                      : item.delivery_time_min
                        ? `ab ${item.delivery_time_min} Wochen`
                        : `bis ${item.delivery_time_max} Wochen`
                    }
                  </span>
                  {(item.supplier_delivery_time_min || item.supplier_delivery_time_max) && (
                    <span className="text-blue-500 ml-1 text-xs">
                      (Lieferant: {item.supplier_delivery_time_min && item.supplier_delivery_time_max
                        ? `${item.supplier_delivery_time_min} - ${item.supplier_delivery_time_max} Wo.`
                        : item.supplier_delivery_time_min
                          ? `ab ${item.supplier_delivery_time_min} Wo.`
                          : `bis ${item.supplier_delivery_time_max} Wo.`
                      })
                    </span>
                  )}
                </div>
              )}
              {!(item.delivery_time_min || item.delivery_time_max) && (item.supplier_delivery_time_min || item.supplier_delivery_time_max) && (
                <div>
                  <span className="text-[#86154B]">Lieferzeit (Lieferant):</span>
                  <span className="font-medium ml-2">
                    {item.supplier_delivery_time_min && item.supplier_delivery_time_max
                      ? `${item.supplier_delivery_time_min} - ${item.supplier_delivery_time_max} Wochen`
                      : item.supplier_delivery_time_min
                        ? `ab ${item.supplier_delivery_time_min} Wochen`
                        : `bis ${item.supplier_delivery_time_max} Wochen`
                    }
                  </span>
                </div>
              )}
            </div>
          </div>
        )}

        {/* Klischeekosten bei Artikel separat anzeigen */}
        {(item.variants && item.variants.length > 0) && (editing || (item.cliche_costs !== null && item.cliche_costs !== undefined)) && (
          <div className="bg-orange-50 border border-orange-200 rounded-lg p-3">
            <div className="text-sm">
              <ClicheCostsDisplay
                item={editing ? { ...item, ...editItem } : item}
                colorCountOptions={colorCountOptions}
                editing={editing}
                onChange={(v) => onUpdateItem(index, 'cliche_costs', v)}
                testId={`var-${index}`}
                compact
              />
            </div>
          </div>
        )}

        {/* Preiskategorien */}
        {!hidePriceCategories && renderPriceCategories()}

        {editing && mengeNachtragen && (
          <div className="grid grid-cols-2 gap-4">
            <div>
              <p className="text-xs text-gray-600">Menge</p>
              <Input
                type="number"
                min="1"
                step="1"
                value={editItem?.quantity || ''}
                onChange={(e) => onUpdateItem(index, 'quantity', Math.max(parseInt(e.target.value, 10) || 0, 0))}
                data-testid={`quote-item-menge-ohne-${index}`}
              />
            </div>
          </div>
        )}

        {/* Menge & Preis – nur anzeigen wenn KEINE Artikeltabelle vorhanden */}
        {!(item.variants && item.variants.length > 0) && (
        <div className="grid grid-cols-2 gap-4">
          <div>
            <p className="text-xs text-gray-600">Menge</p>
            {editing ? (
              <Input type="number" value={editItem?.quantity || ''} onChange={(e) => onUpdateItem(index, 'quantity', parseInt(e.target.value) || 0)} />
            ) : (
              <>
                {/* Hier steht die **wirksame** Menge — markiert wird die Freigabe
                    aber nur an einer Stelle, nämlich bei den Staffelmengen.
                    Zweimal dasselbe Badge las sich wie zwei Aussagen. */}
                <p className="font-medium" data-testid={`quote-item-quantity-${index}`}>
                  {effectiveQty?.toLocaleString('de-DE')} Stück
                </p>
                {/* Weicht die freigegebene Menge von der angebotenen ab, muss beides
                    sichtbar sein — sonst wirkt der Beleg widersprüchlich. */}
                {releasedQty != null && Number(releasedQty) !== Number(item.quantity) && (
                  <p className="text-[11px] text-gray-500">
                    angeboten: {item.quantity?.toLocaleString('de-DE')} Stk.
                  </p>
                )}
              </>
            )}
          </div>
          <div>
            {/* Der Verkaufspreis. Aus der Einkaufsanfrage kommt eine einfache
                Position seit 2026-11-25 ohne ihn (0, nie der EK) - er wird hier
                eingetragen. Ohne ihn sperrt der Server seit 2026-11-26 bei
                jedem Angebot Freigabe, Versand und AB. */}
            <p className="text-xs text-gray-600">Verkaufspreis/1000</p>
            {editing ? (
              <Input
                type="number"
                step="0.01"
                value={editItem?.price_per_1000 != null ? Math.round(editItem.price_per_1000 * 100) / 100 : ''}
                onChange={(e) => {
                  const pricePer1000 = parseFloat(e.target.value) || 0;
                  const items = [...editForm.items];
                  const unitPrice = pricePer1000 / 1000;
                  const qty = items[index]?.quantity || 0;
                  const totalPrice = qty * unitPrice;
                  items[index] = { ...items[index], price_per_1000: pricePer1000, unit_price: unitPrice, total_price: totalPrice };
                  const subtotal = items.reduce((sum, it) => sum + (it.total_price || 0), 0);
                  // Steuersatz aus dem Beleg, nicht pauschal 19 % (AUDIT.md #17).
                  const tax_amount = subtotal * taxFactorFromDocument(quote);
                  setEditForm({ ...editForm, items, subtotal, tax_amount, total_amount: subtotal + tax_amount });
                }}
                data-testid={`edit-price-per-1000-${index}`}
                className="font-semibold"
              />
            ) : (
              <p className="font-semibold text-primary">{(item.price_per_1000 || 0).toFixed(2)} € / 1.000</p>
            )}
            {ohneVk && !hatVarianten && (
              <p className="text-xs font-medium text-red-600 mt-1" data-testid={`quote-kein-vk-${index}`}>
                {keinVkText}
              </p>
            )}
          </div>
        </div>
        )}

        {/* Maße & Gewicht */}
        <div className="grid grid-cols-2 gap-4 mt-2">
          <div className="text-sm">
            <p className="text-gray-500">Maße</p>
            <p className="font-medium">
              {(() => {
                const parts = [
                  masseText(item.width, item.length) || null,
                  item.bottom_width ? `Breite u.: ${item.bottom_width}` : null,
                  item.bottom_fold ? `Bodenf.: ${item.bottom_fold}` : null,
                  item.header_size ? `Header: ${item.header_size}` : null,
                  item.side_pocket ? `Seit.: ${item.side_pocket}` : null,
                  item.folds ? `Falten: ${item.folds}` : null,
                  item.flap ? `Klappe: ${item.flap}` : null
                ].filter(Boolean);
                return parts.length > 0 ? parts.join(' | ') : '-';
              })()}
            </p>
          </div>
          <div className="text-sm">
            <p className="text-gray-500">Gewicht</p>
            <p className="font-medium">{item.weight_per_1000 ? `${item.weight_per_1000} kg/1000` : '-'}</p>
          </div>
        </div>

        {/* Kunden-Artikelnummer: steht nur auf dem Lieferschein (CLAUDE.md §5.15).
            Bearbeitbar auch bei Lagerware – sie gehört zum Kundenauftrag. */}
        {(editing || item.customer_article_number) && (
          <div className="grid grid-cols-2 gap-4">
            <div className="text-sm">
              <p className="text-gray-500">Kunden-Artikelnummer</p>
              {editing ? (
                <Input
                  value={editItem?.customer_article_number ?? ''}
                  onChange={(e) => onUpdateItem(index, 'customer_article_number', e.target.value)}
                  maxLength={60}
                  className="text-sm"
                  aria-label="Kunden-Artikelnummer"
                  data-testid={`quote-item-customer-article-number-${index}`}
                />
              ) : (
                <p className="font-medium" data-testid={`quote-item-customer-article-number-view-${index}`}>
                  {item.customer_article_number}
                </p>
              )}
            </div>
          </div>
        )}

        {/* Notiz für den Lieferanten: läuft mit der Position in die Bestellung
            und steht nur auf dem Bestell-PDF (CLAUDE.md §5.5g). Nur auf der
            Angebotsseite (`lieferantenNotiz`), nicht auf der AB, die dieselbe
            Karte nutzt – dort ginge eine Änderung in keine Bestellung mehr. */}
        {lieferantenNotiz && (editing || item.notes) && (
          <div className="text-sm">
            <label className="text-gray-500 block" htmlFor={`quote-item-notes-${index}`}>
              Notiz für den Lieferanten
            </label>
            {editing ? (
              <textarea
                id={`quote-item-notes-${index}`}
                className="form-input w-full text-sm"
                rows={2}
                maxLength={2000}
                value={editItem?.notes ?? ''}
                onChange={(e) => onUpdateItem(index, 'notes', e.target.value)}
                data-testid={`quote-item-notes-${index}`}
              />
            ) : (
              <p className="font-medium whitespace-pre-wrap" data-testid={`quote-item-notes-view-${index}`}>
                {item.notes}
              </p>
            )}
          </div>
        )}

        {/* Produktspezifikation — Lagerware bleibt auch im Bearbeiten-Modus nur
            lesbar: die Ware liegt fertig im Lager, ihre Spezifikation gehört zum
            Artikel und nicht zum Beleg (CLAUDE.md §5.5c). Menge und Preis der
            Position sind davon nicht betroffen. */}
        {editing && !item.is_stock_item ? (
          <div className="border-t pt-4">
            <h4 className="font-semibold text-gray-900 text-sm mb-3">Produktspezifikation bearbeiten</h4>
            <div className="space-y-3">
              {/* Material */}
              {editMaterial && (
              <div>
                <p className="text-xs font-semibold text-gray-700 mb-1.5">Material</p>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="text-xs text-gray-500">Material</label>
                    <select className="form-input w-full text-sm" value={editItem?.material || ''} onChange={(e) => onUpdateItem(index, 'material', e.target.value)} data-testid={`quote-item-material-${index}`}>
                      <option value="">-- Auswählen --</option>
                      {productSettings?.material_types?.map(opt => <option key={opt.value} value={opt.value}>{opt.label}</option>)}
                    </select>
                  </div>
                  <div>
                    <label className="text-xs text-gray-500">Stärke (µ)</label>
                    <Input type="number" value={editItem?.material_thickness ?? ''} onChange={(e) => onUpdateItem(index, 'material_thickness', e.target.value ? parseFloat(e.target.value) : null)} data-testid={`quote-item-thickness-${index}`} />
                  </div>
                </div>
              </div>
              )}
              {/* Druck */}
              {editDruck && (
              <div>
                <p className="text-xs font-semibold text-gray-700 mb-1.5">Druck</p>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="text-xs text-gray-500">Druckseiten</label>
                    <select className="form-input w-full text-sm" value={editItem?.print_sides || 'none'} onChange={(e) => onUpdateItem(index, 'print_sides', e.target.value)} data-testid={`quote-item-print-sides-${index}`}>
                      <option value="none">Kein Druck</option>
                      {productSettings?.print_sides_options?.map(opt => <option key={opt.value} value={opt.value}>{opt.label}</option>)}
                    </select>
                  </div>
                  <div>
                    <label className="text-xs text-gray-500">Farben</label>
                    <select className="form-input w-full text-sm" value={editItem?.color_count || '0'} onChange={(e) => onUpdateItem(index, 'color_count', e.target.value)} data-testid={`quote-item-color-count-${index}`}>
                      <option value="0">0</option>
                      {productSettings?.color_count_options?.map(opt => <option key={opt.value} value={opt.value}>{opt.label}</option>)}
                    </select>
                  </div>
                </div>
              </div>
              )}
              {/* Maße im Bearbeitungsmodus: Zusatzmaße nach dem Produkt */}
              <div>
                <p className="text-xs font-semibold text-gray-700 mb-1.5">Maße</p>
                <div className="grid grid-cols-4 gap-3">
                  <div>
                    <label className="text-xs text-gray-500">Breite (mm)</label>
                    <Input type="number" value={editItem?.width ?? ''} onChange={(e) => onUpdateItem(index, 'width', e.target.value ? parseFloat(e.target.value) : null)} data-testid={`quote-item-width-${index}`} />
                  </div>
                  {editLaenge && (
                    <div>
                      <label className="text-xs text-gray-500">Länge (mm)</label>
                      <Input type="number" value={editItem?.length ?? ''} onChange={(e) => onUpdateItem(index, 'length', e.target.value ? parseFloat(e.target.value) : null)} data-testid={`quote-item-length-${index}`} />
                    </div>
                  )}
                  <div>
                    <label className="text-xs text-gray-500">Gewicht/1000 (kg)</label>
                    <Input type="number" step="0.01" value={editItem?.weight_per_1000 ?? ''} onChange={(e) => onUpdateItem(index, 'weight_per_1000', e.target.value ? parseFloat(e.target.value) : null)} data-testid={`quote-item-weight-${index}`} />
                  </div>
                  {editMasse.map((m) => (
                    <div key={m.key}>
                      <label className="text-xs text-gray-500">{m.label}</label>
                      <Input type="number" step="0.1" value={editItem?.[m.key] ?? ''} onChange={(e) => onUpdateItem(index, m.key, e.target.value ? parseFloat(e.target.value) : null)} data-testid={`quote-item-${m.key}-${index}`} />
                    </div>
                  ))}
                </div>
              </div>

              {/* Produkt-Template (dynamisch, editierbar) */}
              {template ? (
                <div className="border-t pt-3">
                  <div className="flex items-center justify-between mb-2">
                    <div>
                      <div className="text-xs font-semibold text-gray-700">Produkt-Template</div>
                      <div className="text-[10px] text-gray-500">{template.name} (v{template.version})</div>
                    </div>
                  </div>
                  <div className="p-3 bg-gray-50 border border-gray-200 rounded-lg" data-testid={`quote-template-edit-${index}`}>
                    <DynamicFormRenderer
                      template={template}
                      values={editItem?.template_values || {}}
                      onChange={(vals) => onUpdateItem(index, 'template_values', vals)}
                    />
                  </div>
                </div>
              ) : editItem?.article_id ? (
                <div className="text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded p-2">
                  Kein Produkt-Template für diesen Artikel hinterlegt.
                </div>
              ) : null}
            </div>

            {/* Staffelmengen + Artikel auch im Bearbeitungsmodus */}
            {staffedPricesBlock}

            {item.variants && item.variants.length > 0 && (
              <QuoteVariantsSection
                freiHausSchwelle={freiHausSchwelle}
                variants={editForm.items?.[index]?.variants || item.variants}
                position={editForm.items?.[index] || item}
                index={index}
                quote={quote}
                quoteId={quoteId}
                apiClient={apiClient}
                toast={toast}
                onLoadData={onLoadData}
                editing={editing}
                editForm={editForm}
                setEditForm={setEditForm}
                suppliers={suppliers || []}
                saveEndpoint={endpoint}
                colorCountOptions={colorCountOptions}
                selectedQuantity={releasedQty}
                resolveProperty={resolveProperty}
              />
            )}
            {vkSperreBlock}
            {keineMengeBlock}
            {pdfHinweisBlock}
          </div>
        ) : (
          <div className="border-t pt-4">
            <div className="flex items-center justify-between mb-3">
              <h4 className="font-semibold text-gray-900 text-sm">Produktspezifikation</h4>
              {item.decorated_number && (
                <span className="text-xs bg-[#86154B]/10 text-[#86154B] px-2 py-0.5 rounded-full flex items-center gap-1">
                  <Sparkles className="h-3 w-3" />{item.decoration_name || item.decorated_number}
                </span>
              )}
            </div>
            <div className="bg-gray-50 rounded-lg p-3">
              {renderProductSpec()}
            </div>

            <TemplateValuesDisplay
              templateId={item.template_id}
              templateVersion={item.template_version}
              templateValues={item.template_values}
              apiClient={apiClient}
              decorations={item.decorations}
            />

            {/* Staffelmengen */}
            {staffedPricesBlock}

            {/* Artikel */}
            {item.variants && item.variants.length > 0 && (
              <QuoteVariantsSection
                freiHausSchwelle={freiHausSchwelle}
                variants={item.variants}
                position={item}
                index={index}
                quote={quote}
                quoteId={quoteId}
                apiClient={apiClient}
                toast={toast}
                onLoadData={onLoadData}
                editing={editing}
                editForm={editForm}
                setEditForm={setEditForm}
                suppliers={suppliers || []}
                saveEndpoint={endpoint}
                colorCountOptions={colorCountOptions}
                selectedQuantity={releasedQty}
                resolveProperty={resolveProperty}
              />
            )}
            {vkSperreBlock}
            {keineMengeBlock}
            {pdfHinweisBlock}
          </div>
        )}

        {/* Anh&auml;nge — Dateien werden beim Kunden des Belegs hinterlegt.
            Bewusst AUSSERHALB des `editing`-Ternaers: die Karte rendert Formular
            und Ansicht in zwei sich ausschliessenden Zweigen, im Ansichtszweig
            waere `readOnly` immer true und der Upload-Button nie erreichbar. */}
        <AttachmentUploader
          readOnly={!editing}
          customerId={quote?.customer_id}
          attachments={(editing ? editItem?.attachments : item.attachments) || []}
          onChange={(next) => onUpdateItem(index, 'attachments', next)}
          apiClient={apiClient}
          toast={toast}
          readOnlyHint={'Zum Hochladen oben auf „Bearbeiten" klicken'}
          testIdPrefix={`position-${index}-attachment`}
        />
      </div>
    </div>
  );
};

/**
 * Die Preiszeilen einer Angebotsposition in der gemeinsamen Maske
 * `shared/PreiszeilenTabelle` (Preis je Kombination, Schritt C, CLAUDE.md
 * §5.1a/§5.4): ein Block je Druck, eine Zeile je Material, die Mengen als
 * Spalten. Je Zelle steht der **VK** (`selected_vk_per_1000`) als Hauptwert,
 * darunter klein der **EK**, die aufklappbare Kalkulation und nach der
 * Freigabe die Markierung der gewählten Zelle.
 *
 * Auch vom Neuanlage-Formular (`quote/form/QuotePositionForm`) genutzt: dort mit
 * `editing={true}` und `quote={{ status: 'draft' }}`, sodass der Direkt-PUT-Zweig
 * nie erreicht wird und alle Änderungen über `setEditForm` in den Formular-State
 * laufen.
 *
 * Zwei Wege zu schreiben, wie bisher:
 * - **Bearbeiten** (`editing`): VK, EK, Lieferant, Lieferzeit und „Anbieten“
 *   sind Felder; jede Änderung geht in `editForm` samt neuer Summen.
 * - **Anzeige**: nur der Klick auf einen Preis der Kalkulation übernimmt einen
 *   VK – sofort per `PUT` des ganzen Angebots (`selectVariantVk`).
 */
export const QuoteVariantsSection = ({ variants, position = null, index, quote, quoteId, apiClient, toast, onLoadData, editing, editForm, setEditForm, suppliers, saveEndpoint, colorCountOptions, selectedQuantity = null, taxFactor = null, freiHausSchwelle, resolveProperty = (v) => v }) => {
  const [expandedVariant, setExpandedVariant] = useState(null);
  const endpoint = saveEndpoint || `/sales-quotes/${quoteId}`;

  const parsePrice = (val) => val ? parseFloat(String(val).replace(/[^\d.,]/g, '').replace(',', '.')) : null;

  // Bind shared helpers to this component's quote status
  const calcItemTotal = (item) => calcItemTotalFromVariants(item, quote?.status);
  // Im Adapter-Modus des Neuanlage-Formulars gibt es noch keinen gespeicherten
  // Beleg — dort reicht der Aufrufer den Satz des ausgewaehlten Kunden herein
  // (AUDIT.md #17).
  const satz = taxFactor != null ? taxFactor : taxFactorFromDocument(quote);
  // Die Fracht ist ein **Belegfeld**: eine Positionsaenderung darf sie nicht
  // aus der Summe kippen (CLAUDE.md §5.6b). Ob sie berechnet wird, haengt am
  // Warenwert der **neuen** Positionen (Frei Haus, seit 2026-11-26).
  const recalc = (items) => recalcTotals(items, quote?.status, colorCountOptions, satz,
                                         frachtbetrag({ ...quote, items }, freiHausSchwelle));

  const selectVariantVk = async (vi, priceStr, label) => {
    const vkPer1000 = parsePrice(priceStr);
    if (!vkPer1000) return;

    if (editing) {
      const items = [...editForm.items];
      const updatedVariants = [...(items[index].variants || [])];
      updatedVariants[vi] = { ...updatedVariants[vi], selected_vk_per_1000: vkPer1000 };
      items[index] = { ...items[index], variants: updatedVariants };
      items[index].total_price = calcItemTotal(items[index]);
      const totals = recalc(items);
      setEditForm({ ...editForm, items, ...totals });
      toast({ title: "VK übernommen", description: `Artikel: ${label} = ${vkPer1000.toFixed(2)} €/1000` });
    } else {
      try {
        const updatedItems = [...quote.items];
        const updatedVariants = [...(updatedItems[index].variants || [])];
        updatedVariants[vi] = { ...updatedVariants[vi], selected_vk_per_1000: vkPer1000 };
        updatedItems[index] = { ...updatedItems[index], variants: updatedVariants };
        updatedItems[index].total_price = calcItemTotal(updatedItems[index]);
        const totals = recalc(updatedItems);
        await apiClient.put(endpoint, { ...quote, items: updatedItems, ...totals });
        toast({ title: "VK übernommen", description: `Artikel: ${label} = ${vkPer1000.toFixed(2)} €/1000` });
        onLoadData();
      } catch {
        toast({ title: "Fehler", description: "VK konnte nicht gespeichert werden", variant: "destructive" });
      }
    }
  };

  // Der neue Zeilensatz aus der Maske (nur im Bearbeiten-Modus): Summen neu,
  // denn VK und „Anbieten“ ändern den Positionswert.
  const zeilenUebernehmen = (neu) => {
    if (!editing) return;
    const items = [...editForm.items];
    items[index] = { ...items[index], variants: neu };
    items[index].total_price = calcItemTotal(items[index]);
    setEditForm({ ...editForm, items, ...recalc(items) });
  };

  // Lieferzeit samt Transportzeit des Lieferanten (aus dem Stamm).
  const transportText = (v) => {
    if (!(v?.supplier_delivery_time_min || v?.supplier_delivery_time_max)) return null;
    const dtMin = (v.delivery_time_min || 0) + (v.supplier_delivery_time_min || 0);
    const dtMax = (v.delivery_time_max || 0) + (v.supplier_delivery_time_max || 0);
    let gesamt = '-';
    if (dtMin && dtMax) gesamt = `${dtMin}–${dtMax} Wo.`;
    else if (dtMin) gesamt = `ab ${dtMin} Wo.`;
    else if (dtMax) gesamt = `bis ${dtMax} Wo.`;
    return { transport: `${v.supplier_delivery_time_min || 0}–${v.supplier_delivery_time_max || 0} Wo.`, gesamt };
  };

  // Nach der Freigabe gilt genau **eine** Zeile – dieselbe wie Summe, AB und
  // Rechnung (`utils/preiszeilen.gewaehlteZeile`: Menge, dann Material der
  // Position mit Stärke und Verbund, Optik und Druck). Markiert wird ihre
  // **Zelle** (Menge × Material × Druck).
  const freigegebeneZeile = selectedQuantity != null
    ? gewaehlteZeile({ ...(position || {}), variants, selected_quantity: selectedQuantity })
    : null;
  const freigegebenIndex = freigegebeneZeile ? variants.indexOf(freigegebeneZeile) : -1;

  const kalkulation = (v) => {
    const calcResult = v?.price_calculation?.result;
    const hasCalcPrices = calcResult?.preise?.some((p) => p?.v);
    const hasRptPrices = calcResult?.rpt?.some((rr) => rr?.vk || rr?.vk_3_rabatt || rr?.vk_5_rabatt);
    return { calcResult, hasCalcPrices, hasRptPrices, hasAnyPrices: hasCalcPrices || hasRptPrices };
  };

  const euro = (wert) => `${Number(wert).toLocaleString('de-DE', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

  // Unter dem VK einer Zelle: EK (Anzeige oder Feld), Kalkulation, Freigabe.
  const zelleZusatz = ({ index: vi, zeile: v, bearbeiten, setzeFelder }) => {
    const { hasAnyPrices } = kalkulation(v);
    const ek = v?.purchase_price_per_1000;
    const hatEk = ek !== null && ek !== undefined && ek !== '' && Number.isFinite(Number(ek));
    return (
      <div className="mt-1 space-y-1">
        {bearbeiten ? (
          <label className="flex items-center gap-1 text-[11px] text-gray-500">
            EK
            <PreisFeld wert={ek} placeholder="EK" className="h-6 text-xs max-w-[5rem]"
              testId={`quote-variant-ek-input-${vi}`}
              onWert={(w) => setzeFelder({ purchase_price_per_1000: w })} />
          </label>
        ) : (
          <span className="block text-[11px] text-gray-500" data-testid={`quote-variant-ek-${vi}`}>
            EK {hatEk ? euro(ek) : '–'}
          </span>
        )}
        {hasAnyPrices && (
          <button
            type="button"
            onClick={() => setExpandedVariant(expandedVariant === vi ? null : vi)}
            className="inline-flex items-center gap-0.5 text-[11px] text-green-600 hover:text-green-800"
            title="VK-Preise anzeigen"
            data-testid={`quote-variant-vk-toggle-${vi}`}
          >
            {expandedVariant === vi ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
            Kalkulation
          </button>
        )}
        {vi === freigegebenIndex && (
          <span
            className="bg-green-100 border border-green-400 text-green-800 rounded px-1.5 py-0.5 inline-flex items-center text-[10px] uppercase tracking-wide"
            data-testid={`quote-variant-selected-${index}-${vi}`}
          >
            freigegeben
          </span>
        )}
      </div>
    );
  };

  // Die aufgeklappte Kalkulation einer Zelle, über die ganze Breite unter
  // ihrer Tabellenzeile.
  const zeileNachher = (tz) => {
    if (expandedVariant === null || !tz.indizes.includes(expandedVariant)) return null;
    const vi = expandedVariant;
    const v = variants[vi];
    const { calcResult, hasCalcPrices, hasRptPrices, hasAnyPrices } = kalkulation(v);
    if (!hasAnyPrices) return null;
    return (
      <div className="space-y-2" data-testid={`quote-variant-calc-${vi}`}>
        <p className="text-xs font-medium text-gray-600">
          Kalkulation {v.label || ''}{v.quantity ? ` · ${Number(v.quantity).toLocaleString('de-DE')} Stk` : ''}
        </p>
        {hasCalcPrices && (
          <div className="bg-green-50 rounded-lg p-2">
            <p className="text-xs text-green-700 font-medium mb-2">VK auswählen (Klick = übernehmen)</p>
            <div className="grid grid-cols-3 gap-2">
              {calcResult.preise.filter(p => p?.v).map((p, pi) => (
                <div key={pi} className="bg-white rounded p-2 border border-green-100 text-sm" data-testid={`quote-variant-vk-cat-${vi}-${pi}`}>
                  <p className="text-xs text-gray-500 font-medium mb-1">Kategorie {pi + 1}</p>
                  {[{l:'VK', v: p.v}, {l:'VK -3%', v: p.vk_3_rabatt}, {l:'VK -5%', v: p.vk_5_rabatt}].map(({l, v: val}) => (
                    <div key={l}
                      className={`flex justify-between ${val ? 'cursor-pointer hover:bg-green-100 rounded px-1 -mx-1 transition-colors' : ''}`}
                      onClick={() => val && selectVariantVk(vi, val, l)}
                      data-testid={`quote-variant-vk-select-${vi}-${pi}-${l.replace(/\s+/g, '')}`}
                    >
                      <span className="text-xs text-gray-500">{l}:</span>
                      <span className="font-semibold text-xs">{val || '-'}</span>
                    </div>
                  ))}
                </div>
              ))}
            </div>
          </div>
        )}
        {hasRptPrices && (
          <div className="bg-amber-50 rounded-lg p-2">
            <p className="text-xs text-amber-700 font-medium mb-2">RPT-Preise (Orientierung)</p>
            <div className="grid grid-cols-3 gap-2">
              {calcResult.rpt.filter(rr => rr?.vk || rr?.vk_3_rabatt || rr?.vk_5_rabatt).map((rr, ri) => (
                <div key={ri} className="bg-white rounded p-2 border border-amber-100 text-sm" data-testid={`quote-variant-rpt-cat-${vi}-${ri}`}>
                  {rr.art && <p className="text-xs font-semibold text-amber-800 mb-1">{rr.art}</p>}
                  {[{l:'VK', v: rr.vk}, {l:'VK -3%', v: rr.vk_3_rabatt}, {l:'VK -5%', v: rr.vk_5_rabatt}].map(({l, v: val}) => (
                    <div key={l}
                      className="flex justify-between px-1 -mx-1"
                      data-testid={`quote-variant-rpt-select-${vi}-${ri}-${l.replace(/\s+/g, '')}`}
                    >
                      <span className="text-xs text-gray-500">{l}:</span>
                      <span className="font-semibold text-xs">{val || '-'}</span>
                    </div>
                  ))}
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    );
  };

  // Unter der Lieferzeit einer Tabellenzeile: Transportzeit des Lieferanten
  // und die Gesamt-Lieferzeit (Produktion + Transport).
  const wochenZusatz = (tz) => {
    const t = transportText(variants[tz.indizes[0]]);
    if (!t) return null;
    return (
      <div className="mt-0.5" data-testid={`quote-variant-transport-${tz.indizes[0]}`}>
        <div className="text-[10px] text-gray-400">+ Transport: {t.transport}</div>
        <div className="text-[10px] text-green-600 font-medium">= {t.gesamt}</div>
      </div>
    );
  };

  return (
    <div className="mt-3" data-testid={`quote-variants-section-${index}`}>
      <PreiszeilenTabelle
        position={maskenPosition(position, variants)}
        zeilen={variants}
        editing={editing}
        suppliers={suppliers || []}
        resolveProperty={resolveProperty}
        onChange={zeilenUebernehmen}
        testIdPrefix={index}
        preisFeld="selected_vk_per_1000"
        preisBeschriftung="VK"
        hinweisOptionen={{ preisName: 'VK', mitLieferant: false }}
        preisTestId={(vi) => (editing ? `quote-variant-vk-input-${vi}` : `quote-variant-vk-${vi}`)}
        zelleZusatz={zelleZusatz}
        zelleKlasse={(vi) => (vi === freigegebenIndex ? 'bg-green-50 ring-1 ring-inset ring-green-400' : '')}
        zeileNachher={zeileNachher}
        wochenZusatz={wochenZusatz}
        lieferantFelder={(s) => ({
          supplier_delivery_time_min: s?.delivery_time_min || null,
          supplier_delivery_time_max: s?.delivery_time_max || null,
        })}
      />
    </div>
  );
};

export default QuoteItemCard;
