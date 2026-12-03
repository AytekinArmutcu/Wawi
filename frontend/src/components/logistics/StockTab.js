import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Loader2, AlertCircle, Search, ChevronRight, ChevronDown, CalendarClock, Plus,
} from 'lucide-react';
import { Input } from '../ui/input';
import { Button } from '../ui/button';
import LagerPickModal from './LagerPickModal';
import StockCorrectModal from './StockCorrectModal';
import useStockData from './stock/useStockData';
import StockGroupDetails from './stock/StockGroupDetails';
import PlannedDetails from './stock/PlannedDetails';
import StockArticleModal from './stock/StockArticleModal';
import StockBookingModal from './stock/StockBookingModal';
import StockReorderModal from './stock/StockReorderModal';
import { formatNum, formatPrice, GRID_COLS, SortHeader, StockLevelBadge } from './stock/stockFormat';
import { zulaufBadgeText, zulaufTooltip, zulaufZusammenfassung } from './stock/zulauf';

/** Lagerbestand-Tab: Bestände aggregiert pro Artikel + Variante (Fingerprint-konsistent),
 *  zusammengeführt mit den Lagerartikel-Stammsätzen.
 *
 *  Aggregation, Zählweise, Warnstufe und Historie kommen serverseitig aus
 *  `GET /api/internal-warehouse-stock` – dort ist auch festgelegt, dass
 *  `versendet` Historie und kein Bestand ist (STOCK_STATUSES) und wann eine
 *  Lagerware als leer oder fast leer gilt (`stock_level`).
 *
 *  Die Datenhaltung liegt in `stock/useStockData.js`, die Detailbereiche und
 *  Dialoge in `stock/` — diese Datei ist nur noch die Tabellen-Shell.
 */
const StockTab = ({ toast, initialCriticalOnly = false }) => {
  const navigate = useNavigate();
  const sd = useStockData({ toast, initialCriticalOnly });

  const [pickModal, setPickModal] = useState({ open: false, group: null, submitting: false });
  const [correctModal, setCorrectModal] = useState({ open: false, group: null, position: null, submitting: false });
  const [articleModal, setArticleModal] = useState({ open: false, existing: null, presetGroup: null, submitting: false });
  const [bookingModal, setBookingModal] = useState({ open: false, group: null, submitting: false });
  const [reorderModal, setReorderModal] = useState({ open: false, group: null, submitting: false });

  // ─── Auslagern ──────────────────────────────────────────────────
  const openPick = (group) => setPickModal({ open: true, group, submitting: false });
  const closePick = () => setPickModal({ open: false, group: null, submitting: false });
  const confirmPick = async (payload) => {
    setPickModal((p) => ({ ...p, submitting: true }));
    try {
      await sd.pick(pickModal.group, payload);
      closePick();
    } catch (err) {
      sd.fail(err, 'Auslagern fehlgeschlagen');
      setPickModal((p) => ({ ...p, submitting: false }));
    }
  };

  // ─── Menge korrigieren ──────────────────────────────────────────
  const openCorrect = (group, position) =>
    setCorrectModal({ open: true, group, position, submitting: false });
  const closeCorrect = () =>
    setCorrectModal({ open: false, group: null, position: null, submitting: false });
  const confirmCorrect = async (payload) => {
    setCorrectModal((p) => ({ ...p, submitting: true }));
    try {
      await sd.correct(correctModal.position, payload);
      closeCorrect();
    } catch (err) {
      sd.fail(err, 'Korrektur fehlgeschlagen');
      setCorrectModal((p) => ({ ...p, submitting: false }));
    }
  };

  // ─── Lagerware anlegen / bearbeiten ─────────────────────────────
  const openNewArticle = () => setArticleModal({ open: true, existing: null, presetGroup: null, submitting: false });
  const openArticleForGroup = (group) =>
    setArticleModal({ open: true, existing: null, presetGroup: group, submitting: false });
  // `group.stock_article` enthält nur die Stammsatz-Felder (Preise, Schwelle);
  // Produkt und Artikel stehen an der Bestandszeile selbst. Beide gehören mit
  // in den Dialog, sonst wüsste er nicht, welche Ware er gerade bearbeitet.
  const openEditArticle = (group) =>
    setArticleModal({
      open: true,
      existing: {
        ...group.stock_article,
        article_id: group.article_id,
        article_name: group.article_name,
        variant_id: group.variant_id,
        variant_number: group.variant_number,
      },
      presetGroup: null,
      submitting: false,
    });
  const closeArticle = () => setArticleModal({ open: false, existing: null, presetGroup: null, submitting: false });
  const confirmArticle = async (payload, existingId) => {
    setArticleModal((p) => ({ ...p, submitting: true }));
    try {
      await sd.saveStockArticle(payload, existingId);
      closeArticle();
    } catch (err) {
      sd.fail(err, 'Speichern fehlgeschlagen');
      setArticleModal((p) => ({ ...p, submitting: false }));
    }
  };

  // ─── Zugang buchen ──────────────────────────────────────────────
  const openBooking = (group) => setBookingModal({ open: true, group, submitting: false });
  const closeBooking = () => setBookingModal({ open: false, group: null, submitting: false });
  const confirmBooking = async (payload) => {
    setBookingModal((p) => ({ ...p, submitting: true }));
    try {
      await sd.bookIn(bookingModal.group.stock_article.id, payload);
      closeBooking();
    } catch (err) {
      sd.fail(err, 'Zugang fehlgeschlagen');
      setBookingModal((p) => ({ ...p, submitting: false }));
    }
  };

  // ─── Angebot ────────────────────────────────────────────────────
  // Befüllt bewusst nur das Formular. Ein Abbruch hinterlässt so weder einen
  // Beleg noch eine Lücke im Nummernkreis (wie beim Duplizieren, §5.1b).
  const createQuote = (group) => navigate(`/sales/quotes?stock_article=${group.stock_article.id}`);

  // ─── Nachbestellen ──────────────────────────────────────────────
  // Zwei Wege, je nach Datenlage: Steht am Lagerartikel ein Lieferant, ist die
  // Frage „bei wem und zu welchem Preis" beantwortet — dann entsteht direkt
  // eine Bestellung. Fehlt er, führt der Weg über die Einkaufsanfrage: dort
  // fragt man Preise an und trägt den Lieferanten danach am Lagerartikel nach.
  const openReorder = (group) => {
    if (group.stock_article?.supplier_id) {
      setReorderModal({ open: true, group, submitting: false });
    } else {
      navigate(`/purchase/inquiries?stock_article=${group.stock_article.id}`);
    }
  };
  const closeReorder = () => setReorderModal({ open: false, group: null, submitting: false });
  const confirmReorder = async (payload) => {
    setReorderModal((p) => ({ ...p, submitting: true }));
    try {
      const data = await sd.reorder(reorderModal.group, payload);
      closeReorder();
      navigate(`/purchase/orders/${data.order_id}`);
    } catch (err) {
      sd.fail(err, 'Bestellung konnte nicht angelegt werden');
      setReorderModal((p) => ({ ...p, submitting: false }));
    }
  };

  if (sd.loading) {
    return (
      <div className="flex items-center justify-center py-12 text-gray-500">
        <Loader2 className="h-5 w-5 animate-spin mr-2" /> Lade Lagerbestand...
      </div>
    );
  }

  if (!sd.hasWarehouse) {
    return (
      <div className="rounded-lg border border-amber-200 bg-amber-50 p-6 flex items-start gap-3" data-testid="stock-no-warehouse-customer">
        <AlertCircle className="h-6 w-6 text-amber-600 flex-shrink-0 mt-0.5" />
        <div>
          <h3 className="font-semibold text-amber-900">Kein Lager-Kunde vorhanden</h3>
          <p className="text-sm text-amber-800 mt-1">
            Der Lager-Kunde wird beim Start automatisch angelegt. Erscheint dieser
            Hinweis, konnte der Server ihn nicht erreichen — bitte das Backend prüfen.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {/* Suche + Filter + Anlegen */}
      <div className="flex items-center gap-3 flex-wrap">
        <div className="relative max-w-sm flex-1 min-w-[220px]">
          <Search className="absolute left-2.5 top-2 h-4 w-4 text-gray-400" />
          <Input
            className="pl-8 h-8 text-sm"
            placeholder="Produkt / Artikel suchen..."
            value={sd.search}
            onChange={(e) => sd.setSearch(e.target.value)}
            data-testid="stock-search"
          />
        </div>
        <label className="flex items-center gap-2 text-sm cursor-pointer select-none">
          <input
            type="checkbox"
            className="h-4 w-4 rounded"
            checked={sd.criticalOnly}
            onChange={(e) => sd.setCriticalOnly(e.target.checked)}
            data-testid="stock-critical-only"
          />
          Nur kritische
          {sd.totals.kritisch > 0 && (
            <span className="text-[11px] font-semibold text-red-700 bg-red-100 px-1.5 py-0.5 rounded">
              {sd.totals.kritisch}
            </span>
          )}
        </label>
        <label className="flex items-center gap-2 text-sm cursor-pointer select-none">
          <input
            type="checkbox"
            className="h-4 w-4 rounded"
            checked={sd.plannedOnly}
            onChange={(e) => sd.setPlannedOnly(e.target.checked)}
            data-testid="stock-planned-only"
          />
          Nur geplante
          {sd.totals.geplant > 0 && (
            <span className="text-[11px] font-semibold text-amber-800 bg-amber-100 px-1.5 py-0.5 rounded">
              {formatNum(sd.totals.geplant)} Stk.
            </span>
          )}
        </label>
        <Button
          size="sm"
          className="ml-auto text-xs h-8 bg-[#86154B] hover:bg-[#6e1140]"
          onClick={openNewArticle}
          data-testid="stock-add-article-btn"
        >
          <Plus className="h-3 w-3 mr-1" /> Lagerware hinzufügen
        </Button>
      </div>

      {/* Kopf und Zeilen teilen sich feste Spalten (`GRID_COLS`): schmal wird
          die Liste als Ganzes gewischt, statt rechts abgeschnitten zu werden.
          Ohne Zeilen keine Mindestbreite, sonst stuende der Leerhinweis
          ausserhalb des Bildes. */}
      <div className="max-md:overflow-x-auto">
        <div className={`${sd.groups.length > 0 ? 'max-md:min-w-[60rem] ' : ''}space-y-4`}>
          {/* Tabellen-Header */}
          <div className={`grid ${GRID_COLS} gap-2 px-3 text-xs font-medium text-gray-500 uppercase tracking-wider`}>
            <span></span>
            <SortHeader label="Produkt" sortKey="article_name" sortConfig={sd.sortConfig} onSort={sd.requestSort} />
            <SortHeader label="Artikel" sortKey="variant_number" sortConfig={sd.sortConfig} onSort={sd.requestSort} />
            <SortHeader label="Festpreis" sortKey="preis" sortConfig={sd.sortConfig} onSort={sd.requestSort} align="right" />
            <SortHeader label="Eingelagert" sortKey="eingelagert" sortConfig={sd.sortConfig} onSort={sd.requestSort} align="right" />
            <SortHeader label="Geplant" sortKey="geplant" sortConfig={sd.sortConfig} onSort={sd.requestSort} align="right" />
            <SortHeader label="In Kommissionierung" sortKey="in_verpackung" sortConfig={sd.sortConfig} onSort={sd.requestSort} align="right" />
            <SortHeader label="Fertig" sortKey="fertig" sortConfig={sd.sortConfig} onSort={sd.requestSort} align="right" />
          </div>

          {/* Artikel-Gruppen */}
          <div className="space-y-1.5">
            {sd.groups.length === 0 && (
              <div className="text-center text-gray-400 py-10 border rounded" data-testid="stock-empty">
                {sd.criticalOnly
                  ? 'Keine kritische Lagerware — alle Bestände sind ausreichend.'
                  : sd.plannedOnly
                    ? 'Keine geplanten Auslagerungen vorhanden.'
                    : 'Keine Lagerbestände vorhanden.'}
              </div>
            )}

            {sd.groups.map((g) => {
              const isOpen = sd.expanded.has(g.key);
              if (g.isPlanned) {
                return (
                  <div key={g.key} className="border rounded-lg bg-amber-50/50 border-amber-200 shadow-sm" data-testid={`stock-planned-${g.id}`}>
                    <button
                      type="button"
                      onClick={() => sd.toggle(g.key)}
                      className={`w-full grid ${GRID_COLS} gap-2 px-3 py-3 items-center hover:bg-amber-50 text-left`}
                      data-testid={`stock-toggle-${g.key}`}
                    >
                      {isOpen ? <ChevronDown className="h-4 w-4 text-amber-500" /> : <ChevronRight className="h-4 w-4 text-amber-500" />}
                      <span className="min-w-0">
                        <span className="font-semibold text-gray-900 text-sm truncate block">{g.article_name}</span>
                        <span className="text-[11px] text-amber-800 inline-flex items-center gap-1">
                          <CalendarClock className="h-3 w-3" />
                          GEPLANT KW {g.calendar_week}/{g.calendar_year} → {g.planned_customer_name || '—'}
                        </span>
                      </span>
                      <span className="text-gray-600 text-sm truncate">{g.variant_number || '—'}</span>
                      <span className="text-right text-sm text-gray-300">—</span>
                      <span className="text-right text-sm text-gray-300">—</span>
                      <span className="text-right tabular-nums text-sm font-semibold text-amber-700">{formatNum(g.quantity)}</span>
                      <span className="text-right text-sm text-gray-300">—</span>
                      <span className="text-right text-sm text-gray-300">—</span>
                    </button>

                    {isOpen && (
                      <PlannedDetails
                        planned={g}
                        onCancelPlan={sd.cancelPlan}
                      />
                    )}
                  </div>
                );
              }
              const critical = g.stock_level === 'empty' || g.stock_level === 'low';
              return (
                <div
                  key={g.key}
                  className={`border rounded-lg shadow-sm ${critical ? 'bg-red-50/40 border-red-200' : 'bg-white'}`}
                  data-testid={`stock-group-${g.key}`}
                >
                  <button
                    type="button"
                    onClick={() => sd.toggle(g.key)}
                    className={`w-full grid ${GRID_COLS} gap-2 px-3 py-3 items-center hover:bg-gray-50 text-left`}
                    data-testid={`stock-toggle-${g.key}`}
                  >
                    {isOpen ? <ChevronDown className="h-4 w-4 text-gray-400" /> : <ChevronRight className="h-4 w-4 text-gray-400" />}
                    <span className="min-w-0">
                      <span className="font-semibold text-gray-900 text-sm truncate block">{g.article_name}</span>
                      <StockLevelBadge
                        level={g.stock_level}
                        minStock={g.stock_article?.min_stock}
                        testId={`stock-level-${g.key}`}
                      />
                      {/* Nachbestellt, aber noch nicht eingelagert (Bestellung auf
                          das Lager, Liefer-KW aus der Bestellung). */}
                      {zulaufZusammenfassung(g).menge > 0 && (
                        <span
                          className="ml-1.5 text-[10px] px-1.5 py-0.5 rounded-full bg-sky-50 text-sky-700 border border-sky-200 whitespace-nowrap"
                          title={zulaufTooltip(g)}
                          data-testid={`stock-zulauf-${g.key}`}
                        >
                          {zulaufBadgeText(g)}
                        </span>
                      )}
                      {/* Herkunft der eingelagerten Lose. Bei mehreren Kunden in
                          einer Zeile steht hier „gemischt" — der Auslager-Dialog
                          belegt dann bewusst nichts vor (§5.5a). */}
                      {g.origin_customer ? (
                        <span
                          className="ml-1.5 text-[10px] px-1.5 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200"
                          title="Für diesen Kunden produziert und über die Pickliste eingelagert"
                          data-testid={`stock-origin-${g.key}`}
                        >
                          für {g.origin_customer.customer_name}
                        </span>
                      ) : (g.origin_customers || []).length > 1 && (
                        <span
                          className="ml-1.5 text-[10px] px-1.5 py-0.5 rounded-full bg-amber-50 text-amber-700 border border-amber-200"
                          title={(g.origin_customers || [])
                            .map((o) => `${o.customer_name || 'ohne Herkunft'}: ${(o.quantity || 0).toLocaleString('de-DE')} Stk.`)
                            .join('\n')}
                          data-testid={`stock-origin-mixed-${g.key}`}
                        >
                          Herkunft gemischt
                        </span>
                      )}
                    </span>
                    <span className="text-gray-600 text-sm truncate">{g.variant_number || '—'}</span>
                    <span className="text-right tabular-nums text-sm text-gray-700">
                      {formatPrice(g.stock_article?.price_per_1000)}
                    </span>
                    <span className="text-right tabular-nums text-sm font-semibold text-[#86154B]">{formatNum(g.offen)}</span>
                    <span className="text-right text-sm text-gray-300">—</span>
                    <span className="text-right tabular-nums text-sm">{formatNum(g.in_verpackung)}</span>
                    <span className="text-right tabular-nums text-sm">{formatNum(g.fertig)}</span>
                  </button>

                  {isOpen && (
                    <StockGroupDetails
                      group={g}
                      onOpenPick={openPick}
                      onCorrect={openCorrect}
                      onDelete={sd.deletePosition}
                      onBookIn={openBooking}
                      onEditMaster={openEditArticle}
                      onDeleteMaster={sd.deleteStockArticle}
                      onCreateMaster={openArticleForGroup}
                      onCreateQuote={createQuote}
                      onReorder={openReorder}
                    />
                  )}
                </div>
              );
            })}
          </div>
        </div>
      </div>

      <LagerPickModal
        open={pickModal.open}
        onClose={closePick}
        onConfirm={confirmPick}
        groupInfo={pickModal.group ? {
          article_id: pickModal.group.article_id,
          article_name: pickModal.group.article_name,
          variant_id: pickModal.group.variant_id,
          variant_number: pickModal.group.variant_number,
          available_qty: pickModal.group.offen,
          // Herkunftskunde der eingelagerten Lose: `origin_customer` ist nur
          // gesetzt, wenn er eindeutig ist (§5.5a) — dann belegt der Dialog ihn
          // vor. `origin_customers` listet bei gemischtem Bestand alle auf.
          origin_customer: pickModal.group.origin_customer,
          origin_customers: pickModal.group.origin_customers,
        } : null}
        submitting={pickModal.submitting}
      />

      <StockCorrectModal
        open={correctModal.open}
        onClose={closeCorrect}
        onConfirm={confirmCorrect}
        position={correctModal.position}
        articleName={correctModal.group?.article_name}
        submitting={correctModal.submitting}
      />

      <StockArticleModal
        open={articleModal.open}
        onClose={closeArticle}
        onConfirm={confirmArticle}
        existing={articleModal.existing}
        presetGroup={articleModal.presetGroup}
        submitting={articleModal.submitting}
      />

      <StockBookingModal
        open={bookingModal.open}
        onClose={closeBooking}
        onConfirm={confirmBooking}
        group={bookingModal.group}
        submitting={bookingModal.submitting}
      />

      <StockReorderModal
        open={reorderModal.open}
        onClose={closeReorder}
        onConfirm={confirmReorder}
        group={reorderModal.group}
        submitting={reorderModal.submitting}
      />
    </div>
  );
};

export default StockTab;
