import { useState, useEffect, useRef, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import { createEmptyPosition, calculateWeight } from '../../salesinquiry/InquiryFormHelpers';
import { generateVariants } from '../../../purchase/inquiry/VariantsTable';
import {
  angeboteneSpezifikation, kombiDerZeile, kombiSchluessel, kombinationen, volleIdentitaet,
  zeilenSchluessel,
} from '../../../../utils/preiszeilen';
import { createPropertyResolver } from '../../../../utils/propertyResolver';
import { recalcTotals, calcItemTotalFromVariants } from '../quoteTotals';
import { taxFactorForCustomer, taxLabelForCustomer } from '../../../../utils/taxRate';
import { kundenName, kundeTrifft, ladeKunde, waehlbareKunden } from '../../../../utils/kundenAuswahl';
import { useKundenAuswahl } from '../../../shared/useKundenAuswahl';
import { useProduktAuswahl } from '../../../shared/useProduktAuswahl';
import { ladeArtikel } from '../../../../utils/produktAuswahl';
import { ladefehler } from '../../../../utils/ladefehler';
import { mitVorlagenNummer, ohneVorlagenNummern } from './kundenArtikelnummer';
import { useMitarbeiter } from '../../../shared/VerkaeuferFeld';
import { angemeldeterNutzer } from '../../../../utils/sessionUser';

/**
 * Angebot direkt anlegen — ohne vorherige Verkaufs- oder Einkaufsanfrage.
 *
 * Der State ist bewusst ein Objekt `{ items, subtotal, tax_amount, total_amount }`:
 * `QuoteVariantsSection` (aus `quote/QuoteItemCard`) schreibt Varianten **und**
 * Belegsummen über `setEditForm({ ...editForm, items, ...totals })` zurück und
 * lässt sich so unverändert wiederverwenden.
 *
 * Nur Neuanlage — bestehende Angebote werden weiterhin auf der Detailseite
 * bearbeitet.
 */

// Felder, aus denen sich die Varianten ergeben (Material × Druck × Menge).
// Nur ihre Änderung darf die Tabelle neu bauen — sonst zerstörte jeder
// Tastendruck im EK-Feld die bereits eingegebenen Preise. Seit 2026-11-27
// (Preis je Kombination, Schritt C) aus den Kombinationen der Position
// (`utils/preiszeilen.kombinationen` + `kombiSchluessel`): Material, Stärke,
// Optik, Verbund, Druck **und** Druck-Alternativen. Vorher kannte die
// Signatur weder Optik noch Druck – ein geänderter Druck baute nichts neu.
export const variantSignature = (pos) => JSON.stringify({
  k: kombinationen(pos).map(kombiSchluessel),
  q: Number(pos.quantity) || 0,
  st: (pos.staffed_prices || []).map((s) => Number(s.quantity) || 0),
});

// Schlüssel des Orphan-Caches: Material × Optik × Druck × Menge
// (`utils/preiszeilen.zeilenSchluessel`) und Lieferant. Seit 2026-11-27
// erzeugt `generateVariants` auch Zeilen je Druck; mit dem alten Schlüssel aus
// Material, Stärke und Menge verdrängte die Zeile des einen Drucks die des
// anderen im Cache, und deren Preise gingen beim nächsten Neuaufbau verloren.
// Der Lieferant gehört dazu, weil eine Kombination und Menge mehrere
// Lieferanten haben kann (Duplizieren eines solchen Angebots).
const variantKey = (v) => JSON.stringify([zeilenSchluessel(v), v.supplier_id || null]);

/**
 * Den Orphan-Cache nach einem Neuaufbau nachführen: die neuen Zeilen rein,
 * und Altzeilen (Joker, `key_version` 1), die dabei zu einer Kombination der
 * Position gehoben wurden, raus – sie stehen jetzt mit voller Identität in
 * `next`. Blieben sie, ordnete der nächste Abgleich beide derselben
 * Kombination und Menge zu, und die Zeile stünde doppelt da.
 */
export const cacheNachfuehren = (cache, pos, next) => {
  if (!next.length) return cache;
  const kombis = kombinationen(pos);
  Object.keys(cache).forEach((k) => {
    if (!volleIdentitaet(cache[k]) && kombiDerZeile(cache[k], kombis) >= 0) delete cache[k];
  });
  next.forEach((v) => { cache[variantKey(v)] = v; });
  return cache;
};

// generateVariants vergleicht Mengen mit `===`. `staffed_prices[].quantity` ist
// eine Zahl, `position.quantity` startet als String — ohne Normalisierung
// entstünden Duplikate und die Basis-Variante würde nie erkannt.
const normalizeForVariants = (pos) => ({
  ...pos,
  quantity: Number(pos.quantity) || 0,
  staffed_prices: (pos.staffed_prices || []).map((s) => ({ ...s, quantity: Number(s.quantity) || 0 })),
});

// Die **erste Staffelmenge ist die Menge** der Position – dieselbe Konvention
// wie in der Verkaufsanfrage (`useSalesInquiries.handleSubmit`), wo die Zeile
// mit „Menge:" beschriftet ist. Ein zweites Mengenfeld gäbe es damit doppelt.
export const positionQuantity = (pos) => Number(pos?.staffed_prices?.[0]?.quantity) || 0;

// Schlüssel einer Lagerware: Produkt + Artikel(Variante). `''` und `null` sind
// dieselbe Aussage („ohne Variante") — Spiegel von
// `models/stock_article.normalize_variant_id`.
export const stockKey = (articleId, variantId) => `${articleId || ''}|${variantId || ''}`;

// Spezifikationsfelder, die eine Lagerware-Position aus der Artikel-Variante
// übernimmt. Die Variante ist die Wahrheit über die Ware — im Formular werden
// sie nur angezeigt, nicht bearbeitet.
const STOCK_SPEC_FIELDS = [
  'material', 'material_thickness', 'material_look',
  'print_sides', 'color_count', 'print_motif',
  'width', 'length', 'weight_per_1000',
  'bottom_width', 'bottom_fold', 'header_size', 'side_pocket', 'folds', 'flap',
  'compound_materials', 'template_id', 'template_version', 'template_values',
];

const newPosition = (positionNumber) => ({
  ...createEmptyPosition(positionNumber),
  _uid: crypto.randomUUID(),
  // Eine leere Staffelzeile vorgeben: ohne Menge lässt sich nichts anbieten.
  staffed_prices: [{ quantity: '' }],
  purchase_price_per_1000: '',
  cliche_costs: '',
  delivery_time_min: '',
  delivery_time_max: '',
  variants: [],
});

/**
 * Eine Position eines bestehenden Angebots in eine Formular-Position übersetzen.
 *
 * Was bewusst **nicht** mitkommt: die Freigabe (`approved`, `selected_quantity`)
 * und die IDs von Position und Varianten — die Kopie ist ein eigener Beleg und
 * durchläuft die Freigabe von vorn. Die inhaltlichen Auswahlen (gewähltes
 * Material, aufgelöste Alternativen) bleiben als Ausgangspunkt stehen.
 */
/**
 * Eine Lagerware in eine Formular-Position übersetzen.
 *
 * Preis und EK kommen aus dem Stammsatz (Vorbelegung, im Formular änderbar),
 * die Spezifikation aus der Artikel-Variante. Die **Menge bleibt leer** — sie
 * kommt wie überall aus der ersten Staffelmenge (`positionQuantity`).
 *
 * Lieferant und Lieferzeit bleiben leer: Lagerware wird nicht bestellt.
 */
// `artikel` ist die Antwort von `ladeArtikel` (`{ article, variant }`) oder
// `null` – seit 2026-11-24 wird der eine Artikel geladen statt in der Liste
// aller Produkte gesucht (CLAUDE.md §5.10).
const stockVariantNumber = (stockArticle, artikel) =>
  stockArticle.variant_number || artikel?.variant?.article_number_7 || '';

const positionFromStockArticle = (stockArticle, artikel, positionNumber) => {
  const article = artikel?.article || null;
  const variant = artikel?.variant || null;

  const spec = {};
  STOCK_SPEC_FIELDS.forEach((field) => {
    if (variant && variant[field] !== undefined && variant[field] !== null) spec[field] = variant[field];
  });

  return {
    ...newPosition(positionNumber),
    ...spec,
    article_id: stockArticle.article_id,
    article_name: stockArticle.article_name || article?.name || '',
    variant_id: stockArticle.variant_id || '',
    variant_number: stockVariantNumber(stockArticle, artikel),
    price_per_1000: stockArticle.price_per_1000 ?? '',
    purchase_price_per_1000: stockArticle.purchase_price_per_1000 ?? '',
    is_stock_item: true,
    stock_article_id: stockArticle.id,
  };
};

export const positionFromQuoteItem = (item, index) => {
  const base = createEmptyPosition(index + 1);
  // Die Kopie startet vom **Angebotenen** (seit 2026-11-27, CLAUDE.md §5.1b):
  // nach einer Freigabe tragen die Hauptfelder die gewählte Alternative, die
  // angebotene Hauptauswahl steht in `offered_spec`. Sie kommt zurück in die
  // Hauptfelder; `offered_spec` und die `selected_*`-Auswahl gehen nicht mit.
  const angeboten = item.offered_spec && typeof item.offered_spec === 'object'
    ? angeboteneSpezifikation(item) : null;
  // Die Mengen: Basismenge zuerst, danach die weiteren Staffelmengen. Erste
  // Staffelmenge = Menge der Position (siehe positionQuantity).
  const quantities = [];
  [Number(item.quantity) || 0, ...(item.staffed_prices || []).map((sp) => Number(sp.quantity) || 0)]
    .forEach((q) => { if (q > 0 && !quantities.includes(q)) quantities.push(q); });

  // `deliveries` (Teillieferungen) gehören zum Lebenslauf des Originals.
  // Der geschmückte Artikel bleibt dagegen erhalten — gleiches Produkt, gleicher Text.
  const {
    id: _id, approved: _approved, selected_quantity: _sq, deliveries: _deliveries,
    unit_price: _up, total_price: _tp, offered_spec: _os,
    selected_material_alt: _sma, selected_print_alt: _spa, ...rest
  } = item;

  // Die übernommene Kunden-Artikelnummer gehört dem Kunden der Vorlage –
  // beim Kundenwechsel geht sie wieder (`ohneVorlagenNummern`).
  return mitVorlagenNummer({
    ...base,
    ...rest,
    ...(angeboten ? { ...angeboten, compound_materials: angeboten.compound_materials || [] } : {}),
    _uid: crypto.randomUUID(),
    position_number: index + 1,
    quantity: quantities[0] || 0,
    staffed_prices: quantities.length > 0 ? quantities.map((q) => ({ quantity: q })) : [{ quantity: '' }],
    variants: (item.variants || []).map(({ id: _vid, ...variant }) => ({ ...variant })),
    attachments: item.attachments || [],
    template_values: item.template_values || {},
  });
};

export default function useQuoteForm({ apiClient, toast, onClose, duplicateFrom, stockArticleId }) {
  const navigate = useNavigate();

  // Schlanke, vollständige Kundenauswahl (seit 2026-11-24, CLAUDE.md §5.10).
  // Sie trägt `is_vat_free` – mehr braucht die Steuervorschau nicht.
  const { kunden: customers, hinzufuegen: kundeAufnehmen } = useKundenAuswahl(apiClient, toast);
  // Schlanke Produktauswahl ohne Artikel (seit 2026-11-24, CLAUDE.md §5.10).
  // Die Artikel eines gewählten Produkts lädt die Position über `mitArtikeln`;
  // das ändert `articles`, nie eine Position – der Varianten-Effekt unten
  // hängt nur an den Positionen und bleibt still.
  const { produkte: articles, mitArtikeln, laedtArtikel } = useProduktAuswahl(apiClient, toast);
  const [suppliers, setSuppliers] = useState([]);
  const [folders, setFolders] = useState([]);
  // Lagerware: Stammsätze (Festpreis) + freier Bestand je Artikel/Variante.
  // Der Bestand kommt aus derselben Quelle wie der Lagerbestand-Tab, damit das
  // Formular keine zweite Zählweise erfindet.
  const [stockArticles, setStockArticles] = useState([]);
  const [stockLevels, setStockLevels] = useState({});
  const [productSettings, setProductSettings] = useState(null);
  const [weightRules, setWeightRules] = useState(null);
  const [productTemplates, setProductTemplates] = useState([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  const [form, setForm] = useState({
    items: [newPosition(1)], subtotal: 0, tax_amount: 0, total_amount: 0,
  });
  const [selectedCustomer, setSelectedCustomer] = useState('');
  const [selectedFolder, setSelectedFolder] = useState('');
  const [notes, setNotes] = useState('');
  const [internalNotes, setInternalNotes] = useState('');
  // Steht im PDF bei „Ihre Anfrage“ (CLAUDE.md §5.13). Beim Duplizieren
  // bewusst leer: die Kopie ist ein neuer Vorgang mit eigener Referenz.
  const [customerReference, setCustomerReference] = useState('');
  // Verkäufer (CLAUDE.md §5.11): vorbelegt mit dem angemeldeten Nutzer, auch
  // beim Duplizieren – der Kopierende verkauft die Kopie.
  const [sellerId, setSellerId] = useState(() => angemeldeterNutzer()?.id || '');
  const mitarbeiter = useMitarbeiter(apiClient, toast);
  const [schnellanlageOffen, setSchnellanlageOffen] = useState(false);
  // Beim Duplizieren: das Angebot, aus dem vorbefüllt wurde
  const [sourceQuote, setSourceQuote] = useState(null);

  const [customerSearchTerm, setCustomerSearchTerm] = useState('');
  const [showCustomerDropdown, setShowCustomerDropdown] = useState(false);
  const [articleSearchTerms, setArticleSearchTerms] = useState({});
  const [variantSearchTerms, setVariantSearchTerms] = useState({});
  const [showArticleDropdown, setShowArticleDropdown] = useState({});
  const [showVariantDropdown, setShowVariantDropdown] = useState({});

  const colorCountOptions = productSettings?.color_count_options || [];
  const resolveProperty = useMemo(() => createPropertyResolver(productSettings), [productSettings]);

  // Schließt alle Suchlisten (Kunde, Produkt, Artikel). Aufgerufen beim Klick
  // ins Leere und beim Betreten eines Suchfelds (`onFocus`, auch per Tab) –
  // das Feld öffnet danach nur seine eigene Liste. Die Listen-Hüllen stoppen
  // den Klick, deshalb reichte der Dokument-Handler allein nicht.
  const schliesseAlleListen = () => {
    setShowArticleDropdown({}); setShowVariantDropdown({}); setShowCustomerDropdown(false);
  };

  useEffect(() => {
    fetchData();
    const handleClickOutside = () => schliesseAlleListen();
    document.addEventListener('click', handleClickOutside);
    return () => document.removeEventListener('click', handleClickOutside);
  }, [duplicateFrom, stockArticleId]);

  const fetchData = async () => {
    try {
      const [suppliersRes, foldersRes, settingsRes, rulesRes, templatesRes,
        stockArticlesRes, stockRes] =
        await Promise.all([
          apiClient.get('/suppliers'), apiClient.get('/quote-folders'),
          apiClient.get('/product-settings').catch(ladefehler(toast, 'Produkteinstellungen', { data: null })),
          apiClient.get('/business-rules/forms').catch(() => ({ data: null })),
          apiClient.get('/product-templates').catch(() => ({ data: [] })),
          apiClient.get('/stock-articles?active_only=true').catch(() => ({ data: [] })),
          apiClient.get('/internal-warehouse-stock').catch(() => ({ data: null })),
        ]);
      setSuppliers(suppliersRes.data); setFolders(foldersRes.data);
      setProductSettings(settingsRes.data);
      setProductTemplates(templatesRes.data || []);
      const loadedStockArticles = stockArticlesRes.data || [];
      setStockArticles(loadedStockArticles);
      // `offen` ist die auslagerbare Menge – dieselbe Größe, mit der der
      // Lagerbestand-Tab und `perform_lager_pick` rechnen.
      const levels = {};
      (stockRes.data?.items || []).forEach((row) => {
        levels[stockKey(row.article_id, row.variant_id)] = row.offen || 0;
      });
      setStockLevels(levels);
      if (rulesRes.data?.weight_calculation) setWeightRules(rulesRes.data.weight_calculation);
      if (duplicateFrom) {
        await loadTemplateQuote(duplicateFrom, settingsRes.data?.color_count_options || []);
      } else if (stockArticleId) {
        await loadStockArticlePosition(stockArticleId, loadedStockArticles,
          settingsRes.data?.color_count_options || []);
      }
    } catch (error) {
      console.error('Error loading data:', error);
      toast({ title: 'Fehler', description: 'Stammdaten konnten nicht geladen werden', variant: 'destructive' });
    } finally {
      setLoading(false);
    }
  };

  /** Formular aus einem bestehenden Angebot vorbefüllen („Duplizieren"). */
  const loadTemplateQuote = async (quoteId, loadedColorOptions) => {
    try {
      const { data: source } = await apiClient.get(`/sales-quotes/${quoteId}`);
      const items = (source.items || []).map(positionFromQuoteItem);
      const positions = items.length > 0 ? items : [newPosition(1)];

      // Varianten-Signatur vorbelegen, damit der Regenerierungs-Effekt die
      // übernommenen Varianten (samt EK/VK) nicht sofort neu baut. Der
      // Orphan-Cache hält sie zusätzlich fest, falls später doch eine Menge
      // oder ein Material geändert wird.
      positions.forEach((pos) => {
        variantSigRef.current[pos._uid] = variantSignature(pos);
        const cache = orphanRef.current[pos._uid] || (orphanRef.current[pos._uid] = {});
        (pos.variants || []).forEach((v) => { cache[variantKey(v)] = v; });
      });

      // Farbanzahl-Optionen explizit durchreichen: der State ist in diesem Tick
      // noch nicht gesetzt, sonst fehlte der Klischee-Faktor in der Summe.
      setForm((prev) => ({ ...prev, ...applyTotals(positions, loadedColorOptions) }));
      setSelectedCustomer(source.customer_id || '');
      setSelectedFolder(source.folder_id || '');
      setNotes(source.notes || '');
      setInternalNotes(source.internal_notes || '');
      setSourceQuote({ id: source.id, quote_number: source.quote_number, customer_id: source.customer_id });

      // Der Name steht am Angebot; nur ein Altbeleg ohne ihn lädt den einen
      // Kunden nach (die Auswahl ist hier womöglich noch nicht geladen).
      const kunde = source.customer_name ? null
        : await ladeKunde(apiClient, source.customer_id)
          .catch(ladefehler(toast, 'Kunde der Vorlage', null));
      setCustomerSearchTerm(source.customer_name || kundenName(kunde));
      const terms = {};
      const variantTerms = {};
      positions.forEach((pos, index) => {
        if (pos.article_name) terms[index] = pos.article_name;
        if (pos.variant_number) variantTerms[index] = pos.variant_number;
      });
      setArticleSearchTerms(terms);
      // Ohne das blieb das Feld „Artikel" in der Kopie leer, obwohl die Position
      // die Artikelnummer trägt.
      setVariantSearchTerms(variantTerms);

      toast({
        title: 'Angebot dupliziert',
        description: `Kopie von ${source.quote_number} — Nummer wird beim Speichern vergeben`,
      });
    } catch (error) {
      toast({
        title: 'Fehler',
        description: 'Das Angebot konnte nicht geladen werden',
        variant: 'destructive',
      });
    }
  };

  // ─── Lagerware ────────────────────────────────────────────────

  /** Freier Bestand einer Lagerware (0, wenn nichts da ist). */
  const availableStock = (articleId, variantId) => stockLevels[stockKey(articleId, variantId)] || 0;

  /**
   * Eine Position auf eine Lagerware umstellen.
   *
   * Belegt zusätzlich `variantSigRef` vor: sonst liefe der Regenerierungs-Effekt
   * einmal an und baute aus der Staffelmenge eine Variantentabelle — dann
   * verschwände das VK-Feld mit dem Festpreis (dieselbe Falle wie beim
   * Duplizieren).
   */
  /** Den Artikel einer Lagerware laden (`ladeArtikel`); ohne Variante,
   *  gelöscht oder bei einem Fehler `null` – dann trägt die Position nur, was
   *  im Stammsatz steht, wie früher ohne gefundene Variante. */
  const artikelDerLagerware = (stockArticle) =>
    ladeArtikel(apiClient, stockArticle.variant_id)
      .catch(ladefehler(toast, 'Artikel der Lagerware', null));

  const applyStockArticle = async (index, stockArticle) => {
    const artikel = await artikelDerLagerware(stockArticle);
    patchItems((items) => items.map((pos, i) => {
      if (i !== index) return pos;
      const next = {
        ...positionFromStockArticle(stockArticle, artikel, pos.position_number),
        _uid: pos._uid,
        // Eine bereits eingetragene Menge bleibt stehen.
        staffed_prices: pos.staffed_prices?.[0]?.quantity ? pos.staffed_prices : [{ quantity: '' }],
      };
      variantSigRef.current[pos._uid] = variantSignature(next);
      return next;
    }));
    setArticleSearchTerms((prev) => ({ ...prev, [index]: stockArticle.article_name || '' }));
    // Die Suchfelder von Produkt **und** Artikel sind eigener State — ohne das
    // stand die Artikelnummer zwar in der Position, das Feld „Artikel" blieb
    // aber leer und sah aus wie „kein Artikel gewählt".
    setVariantSearchTerms((prev) => ({ ...prev, [index]: stockVariantNumber(stockArticle, artikel) }));
  };

  /** Eine Position von Lagerware zurück auf eine normale Position stellen. */
  const clearStockArticle = (index) => patchItems((items) => items.map((pos, i) => (
    i === index ? { ...pos, is_stock_item: false, stock_article_id: null } : pos
  )));

  /** Formular mit einer Lagerware vorbefüllen (Button „Angebot erstellen"). */
  const loadStockArticlePosition = async (id, loadedStockArticles, loadedColorOptions) => {
    const stockArticle = (loadedStockArticles || []).find((sa) => sa.id === id);
    if (!stockArticle) {
      toast({
        title: 'Lagerware nicht gefunden',
        description: 'Die Lagerware ist inzwischen entfernt oder inaktiv.',
        variant: 'destructive',
      });
      return;
    }
    const artikel = await artikelDerLagerware(stockArticle);
    const position = positionFromStockArticle(stockArticle, artikel, 1);
    variantSigRef.current[position._uid] = variantSignature(position);
    setForm((prev) => ({ ...prev, ...applyTotals([position], loadedColorOptions) }));
    setArticleSearchTerms({ 0: position.article_name || '' });
    setVariantSearchTerms({ 0: position.variant_number || '' });
  };

  // ─── Summen ───────────────────────────────────────────────────
  // Positionen ohne Varianten rechnen aus Menge × VK/1.000, Positionen mit
  // Varianten aus der Basis-Variante (Spiegel von utils/pricing.py).

  // Der Steuersatz haengt am ausgewaehlten Kunden (AUDIT.md #17). Hier gibt es
  // noch keinen gespeicherten Beleg, aus dem er sich ablesen liesse — deshalb
  // die Regel aus `utils/taxRate`, dem Spiegel von `utils/tax.resolve_tax_case`.
  const steuerKunde = customers.find((c) => c.id === selectedCustomer) || null;
  const steuerFaktor = taxFactorForCustomer(steuerKunde);
  const steuerLabel = taxLabelForCustomer(steuerKunde);

  const applyTotals = (items, options = colorCountOptions) => {
    const next = items.map((raw) => {
      // Menge immer aus der ersten Staffelmenge ableiten, damit Anzeige,
      // Varianten-Erzeugung und Payload denselben Wert sehen.
      const pos = { ...raw, quantity: positionQuantity(raw) };
      if (pos.variants?.length > 0) {
        return { ...pos, total_price: calcItemTotalFromVariants(pos, 'draft') };
      }
      const vk = parseFloat(pos.price_per_1000) || 0;
      return { ...pos, total_price: pos.quantity && vk ? Math.round((pos.quantity * vk) / 10) / 100 : 0 };
    });
    return { items: next, ...recalcTotals(next, 'draft', options, steuerFaktor) };
  };

  const patchItems = (updater) => {
    setForm((prev) => {
      const items = typeof updater === 'function' ? updater(prev.items) : updater;
      return { ...prev, ...applyTotals(items) };
    });
  };

  // ─── Positionen ───────────────────────────────────────────────

  const addPosition = () => patchItems((items) => [...items, newPosition(items.length + 1)]);

  const removePosition = (index) => patchItems((items) => {
    if (items.length <= 1) return items;
    return items.filter((_, i) => i !== index).map((pos, i) => ({ ...pos, position_number: i + 1 }));
  });

  const duplicatePositionForDimensions = (index) => {
    const targetIndex = form.items.length;
    setArticleSearchTerms((prev) => ({ ...prev, [targetIndex]: articleSearchTerms[index] || '' }));
    setVariantSearchTerms((prev) => ({ ...prev, [targetIndex]: variantSearchTerms[index] || '' }));
    patchItems((items) => {
      const groupId = items[index].group_id || `grp_${Date.now()}`;
      const updated = items.map((pos, i) => (i === index && !pos.group_id ? { ...pos, group_id: groupId } : pos));
      const copy = JSON.parse(JSON.stringify(updated[index]));
      Object.assign(copy, {
        _uid: crypto.randomUUID(), position_number: updated.length + 1, group_id: groupId,
        width: '', length: '', bottom_width: '', bottom_fold: '', header_size: '',
        side_pocket: '', folds: '', flap: '', weight_per_1000: '',
        staffed_prices: [{ quantity: '' }], variants: [],
      });
      return [...updated, copy];
    });
  };

  // Gewicht kommt aus den Geschäftsregeln, sobald ein Maß oder das Material
  // steht (Spiegel von backend/utils/weight.py, wie in useSalesInquiries).
  const WEIGHT_FIELDS = ['material', 'material_thickness', 'width', 'length', 'side_pocket',
    'folds', 'header_size', 'bottom_fold', 'flap', 'bottom_width', 'compound_materials'];

  const withWeight = (pos) => {
    const calcWeight = calculateWeight(pos, pos.article_name || '', weightRules, productSettings);
    return calcWeight !== null ? { ...pos, weight_per_1000: calcWeight } : pos;
  };

  const updatePosition = (index, field, value) => patchItems((items) => items.map((pos, i) => {
    if (i !== index) return pos;
    let next = { ...pos, [field]: value };
    if (field === 'article_id' && value) {
      const article = articles.find((a) => a.id === value);
      if (article) { next.article_name = article.name; next.variant_id = ''; next.variant_number = ''; }
    }
    if (WEIGHT_FIELDS.includes(field)) next = withWeight(next);
    return next;
  }));

  const updatePositionFields = (index, patch) => patchItems((items) =>
    items.map((pos, i) => {
      if (i !== index) return pos;
      const next = { ...pos, ...patch };
      // Auch ein Sammel-Patch kann Maße mitbringen (Artikel-Variante übernehmen).
      return WEIGHT_FIELDS.some((f) => f in patch) ? withWeight(next) : next;
    }));

  const setAttachments = (index, next) => patchItems((items) =>
    items.map((pos, i) => (i === index ? { ...pos, attachments: next } : pos)));

  // ─── Varianten (Material × Druck × Staffelmenge) ──────────────
  // Ein Orphan-Cache je Position hält EK/VK/Lieferant zu bereits gesehenen
  // Kombinationen fest: beim Tippen einer Menge durchläuft `quantity` die
  // Zwischenwerte 2, 25, 250 … und ohne Cache wären die Eingaben danach weg.

  const variantSigRef = useRef({});
  const orphanRef = useRef({});
  const positionsSignature = form.items.map((p) => `${p._uid}:${variantSignature(p)}`).join('|');

  useEffect(() => {
    const timer = setTimeout(() => {
      setForm((prev) => {
        let changed = false;
        const items = prev.items.map((pos) => {
          // Lagerware hat genau eine Menge und einen Festpreis. Eine
          // Variantentabelle brächte Lieferant und EK zurück und verdrängte
          // das VK-Feld — die Position sähe wieder bestellbar aus.
          if (pos.is_stock_item) return pos;
          const sig = variantSignature(pos);
          if (variantSigRef.current[pos._uid] === sig) return pos;
          variantSigRef.current[pos._uid] = sig;

          const cache = orphanRef.current[pos._uid] || (orphanRef.current[pos._uid] = {});
          (pos.variants || []).forEach((v) => { cache[variantKey(v)] = v; });

          const normal = normalizeForVariants(pos);
          const next = generateVariants(normal, resolveProperty, Object.values(cache));
          cacheNachfuehren(cache, normal, next);
          if (JSON.stringify(next) === JSON.stringify(pos.variants || [])) return pos;
          changed = true;
          return { ...pos, variants: next };
        });
        if (!changed) return prev;
        return { ...prev, ...applyTotals(items) };
      });
    }, 600);
    return () => clearTimeout(timer);
  }, [positionsSignature, resolveProperty]);

  // ─── Kundensuche ──────────────────────────────────────────────

  const getFilteredCustomers = () => {
    const auswahl = waehlbareKunden(customers, selectedCustomer);
    // Name, Nummer, Ort und PLZ (`kundeTrifft`); ein Feld `email` hatte die
    // Liste nie.
    return auswahl.filter((c) => kundeTrifft(c, customerSearchTerm));
  };

  /**
   * Beim Duplizieren auf einen anderen Kunden die aus der Vorlage übernommenen
   * Kunden-Artikelnummern leeren – sonst merkte der Server die Nummer des
   * alten Kunden für den neuen. Selbst eingetippte bleiben.
   */
  const kundenArtikelnummernFuer = (customerId) => {
    if (sourceQuote && customerId !== sourceQuote.customer_id) patchItems(ohneVorlagenNummern);
  };

  const selectCustomer = (customer) => {
    kundenArtikelnummernFuer(customer.id);
    setSelectedCustomer(customer.id);
    setCustomerSearchTerm(customer.id ? kundenName(customer) : '');
    setShowCustomerDropdown(false);
  };

  // Öffnet den Dialog (`shared/InteressentSchnellanlage`); angelegt wird dort.
  const quickCreateCustomer = () => {
    setShowCustomerDropdown(false);
    setSchnellanlageOffen(true);
  };

  const interessentAngelegt = (newCustomer) => {
    kundeAufnehmen(newCustomer);
    kundenArtikelnummernFuer(newCustomer.id);
    setSelectedCustomer(newCustomer.id);
    setCustomerSearchTerm(newCustomer.company);
    setSchnellanlageOffen(false);
  };

  // ─── Speichern ────────────────────────────────────────────────

  const num = (v) => (v === '' || v === null || v === undefined ? null : (parseFloat(v) || 0));
  const int = (v) => (v === '' || v === null || v === undefined ? null : (parseInt(v, 10) || 0));

  /**
   * Beim Duplizieren auf einen anderen Kunden müssen die Positionsanhänge in
   * dessen Ablage liegen — sonst hängen sie zwar am Beleg, sind aber in den
   * Drucksachen des neuen Kunden unsichtbar. Serverseitiges Kopieren
   * dedupliziert über den Inhalts-Hash (gleiche Logik wie beim Bestellimport
   * in `useSalesInquiries.buildImportedAttachments`).
   */
  const adoptAttachmentsForCustomer = async (positions) => {
    if (!sourceQuote || sourceQuote.customer_id === selectedCustomer) return positions;
    const result = [];
    for (const pos of positions) {
      const attachments = [];
      for (const att of pos.attachments || []) {
        if (!att.file_id) continue; // Legacy-Inline-Anhang: nicht referenzierbar
        try {
          const { data } = await apiClient.post(`/customer-files/${att.file_id}/copy`,
            { customer_id: selectedCustomer });
          attachments.push({
            id: crypto.randomUUID(), file_id: data.id, display_name: data.display_name,
            filename: att.filename, file_type: att.file_type, file_size: att.file_size,
          });
        } catch {
          // einzelne Datei überspringen statt das Speichern abzubrechen
        }
      }
      result.push({ ...pos, attachments });
    }
    return result;
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (saving) return;
    if (!selectedCustomer) {
      toast({ title: 'Kunde fehlt', description: 'Bitte wählen Sie einen Kunden aus', variant: 'destructive' });
      return;
    }
    // Netz hinter `kundenArtikelnummernFuer`: weicht der Kunde von dem der
    // Vorlage ab, geht keine übernommene Nummer mit.
    const kundeGewechselt = sourceQuote && sourceQuote.customer_id !== selectedCustomer;
    const validPositions = (kundeGewechselt ? ohneVorlagenNummern(form.items) : form.items)
      .filter((pos) => pos.article_id);
    if (validPositions.length === 0) {
      toast({ title: 'Keine Position', description: 'Bitte wählen Sie mindestens ein Produkt aus', variant: 'destructive' });
      return;
    }
    const withoutQuantity = validPositions.filter((pos) => !positionQuantity(pos));
    if (withoutQuantity.length > 0) {
      toast({
        title: 'Menge fehlt',
        description: `Bitte tragen Sie bei Position ${withoutQuantity.map((p) => p.position_number).join(', ')} eine Menge ein`,
        variant: 'destructive',
      });
      return;
    }

    setSaving(true);
    let positionsForSave;
    try {
      positionsForSave = await adoptAttachmentsForCustomer(validPositions);
    } catch (error) {
      setSaving(false);
      toast({ title: 'Fehler', description: 'Anhänge konnten nicht übernommen werden', variant: 'destructive' });
      return;
    }

    const payload = {
      customer_id: selectedCustomer,
      folder_id: selectedFolder || null,
      notes: notes || null,
      internal_notes: internalNotes || null,
      customer_reference: customerReference.trim() || null,
      seller_id: sellerId || null,
      copied_from_quote_id: sourceQuote?.id || null,
      items: positionsForSave.map((pos, index) => ({
        position_number: index + 1,
        article_id: pos.article_id,
        article_name: pos.article_name || '',
        variant_id: pos.variant_id || null,
        variant_number: pos.variant_number || null,
        quantity: positionQuantity(pos),
        // VK je 1.000 — der Einkauf läuft über purchase_price_per_1000
        price_per_1000: num(pos.price_per_1000),
        purchase_price_per_1000: num(pos.purchase_price_per_1000),
        cliche_costs: num(pos.cliche_costs),
        supplier_id: pos.supplier_id || null,
        supplier_name: pos.supplier_name || null,
        delivery_time_min: int(pos.delivery_time_min),
        delivery_time_max: int(pos.delivery_time_max),
        // Kern-Spezifikation
        material: pos.material || null,
        material_thickness: num(pos.material_thickness),
        material_look: pos.material_look || null,
        material_alternatives: (pos.material_alternatives || []).map((alt) => ({
          material: alt.material || null,
          material_thickness: num(alt.material_thickness),
          material_look: alt.material_look || null,
          compound_materials: (alt.compound_materials || []).filter((cm) => cm.material)
            .map((cm) => ({ material: cm.material, thickness: num(cm.thickness) })),
        })),
        print_sides: pos.print_sides || null,
        color_count: pos.color_count || null,
        print_motif: pos.print_motif || null,
        print_alternatives: (pos.print_alternatives || []).map((alt) => ({
          print_sides: alt.print_sides || null,
          color_count: alt.color_count || null,
          print_motif: alt.print_motif || null,
        })),
        width: num(pos.width),
        length: num(pos.length),
        weight_per_1000: num(pos.weight_per_1000),
        bottom_width: num(pos.bottom_width),
        bottom_fold: num(pos.bottom_fold),
        header_size: num(pos.header_size),
        side_pocket: num(pos.side_pocket),
        folds: num(pos.folds),
        flap: num(pos.flap),
        compound_materials: (pos.compound_materials || [])
          .map((cm) => ({ material: cm.material || null, thickness: num(cm.thickness) }))
          .filter((cm) => cm.material && cm.thickness),
        staffed_prices: (pos.staffed_prices || [])
          .map((sp) => ({ quantity: int(sp.quantity) || 0 })).filter((sp) => sp.quantity > 0),
        variants: (pos.variants || []).map((v) => ({
          ...v,
          quantity: int(v.quantity) || 0,
          material_thickness: num(v.material_thickness),
          purchase_price_per_1000: num(v.purchase_price_per_1000),
          selected_vk_per_1000: num(v.selected_vk_per_1000),
          delivery_time_min: int(v.delivery_time_min),
          delivery_time_max: int(v.delivery_time_max),
        })),
        attachments: pos.attachments || [],
        group_id: pos.group_id || null,
        // Nur für den Lieferschein (CLAUDE.md §5.15); der Server bereinigt.
        customer_article_number: (pos.customer_article_number || '').trim() || null,
        // Nur fürs Bestell-PDF (CLAUDE.md §5.5g) – beim Duplizieren gehen
        // Notiz für den Lieferanten und RPT-Angaben mit.
        notes: (pos.notes || '').trim() || null,
        rpt_infos: pos.rpt_infos || [],
        // Lagerware: wird nicht bestellt, sondern über die Auftragsbestätigung
        // aus dem eigenen Lager entnommen.
        is_stock_item: Boolean(pos.is_stock_item),
        stock_article_id: pos.stock_article_id || null,
        advance_delivery: Boolean(pos.advance_delivery),
        template_id: pos.template_id || null,
        template_version: pos.template_version || null,
        template_values: pos.template_values || {},
      })),
    };

    try {
      const response = await apiClient.post('/sales-quotes', payload);
      toast({ title: 'Erfolg', description: `Angebot ${response.data.quote_number} erfolgreich erstellt` });
      navigate(`/sales/quotes/${response.data.id}`);
    } catch (error) {
      const detail = error.response?.data?.detail;
      // Eine Validierungsliste hat `apiClient` schon in Text umgewandelt.
      const message = typeof detail === 'string' ? detail
        : (error.message || 'Angebot konnte nicht erstellt werden');
      toast({ title: 'Fehler', description: message, variant: 'destructive' });
    } finally {
      setSaving(false);
    }
  };

  const resetForm = () => {
    variantSigRef.current = {}; orphanRef.current = {};
    setForm({ items: [newPosition(1)], subtotal: 0, tax_amount: 0, total_amount: 0 });
    setSelectedCustomer(''); setCustomerSearchTerm(''); setSelectedFolder('');
    setNotes(''); setInternalNotes(''); setCustomerReference(''); setSourceQuote(null);
    setArticleSearchTerms({}); setVariantSearchTerms({});
    if (onClose) onClose();
  };

  // Ein Kundenwechsel aendert den Steuersatz — ohne das bliebe die
  // Mehrwertsteuer des vorigen Kunden stehen, bis jemand eine Position anfasst.
  useEffect(() => {
    setForm((prev) => ({ ...prev, ...applyTotals(prev.items || []) }));
    // Absichtlich nur der Kunde: `applyTotals` haengt am gesamten
    // Formular-State und wuerde als Abhaengigkeit eine Schleife bauen.
    // `steuerFaktor` dazu, weil die Kundenauswahl seit 2026-11-24 neben dem
    // Formular laedt: beim Duplizieren steht der Kunde womoeglich fest, bevor
    // die Liste da ist, und der Satz stuende sonst auf 19 %.
  }, [selectedCustomer, steuerFaktor]);

  return {
    // Daten
    customers, articles, mitArtikeln, laedtArtikel, suppliers, folders, productSettings, weightRules,
    productTemplates, colorCountOptions, loading, saving,
    stockArticles, availableStock,
    // Formular-State
    form, setForm, selectedCustomer, selectedFolder, setSelectedFolder,
    notes, setNotes, internalNotes, setInternalNotes, sourceQuote,
    customerReference, setCustomerReference,
    sellerId, setSellerId, mitarbeiter,
    schnellanlageOffen, setSchnellanlageOffen, interessentAngelegt,
    customerSearchTerm, setCustomerSearchTerm, showCustomerDropdown, setShowCustomerDropdown,
    articleSearchTerms, setArticleSearchTerms, variantSearchTerms, setVariantSearchTerms,
    showArticleDropdown, setShowArticleDropdown, showVariantDropdown, setShowVariantDropdown,
    schliesseAlleListen,
    // Aktionen
    addPosition, removePosition, updatePosition, updatePositionFields,
    duplicatePositionForDimensions, setAttachments,
    applyStockArticle, clearStockArticle,
    getFilteredCustomers, selectCustomer, quickCreateCustomer,
    handleSubmit, resetForm,
    // Steuerfall des ausgewaehlten Kunden (AUDIT.md #17)
    steuerFaktor, steuerLabel,
    // für Anhang-Upload und Varianten-Tabelle (Beschriftung der Maske)
    apiClient, toast, resolveProperty,
  };
}
