import React from 'react';
import { useNavigate } from 'react-router-dom';
import { Plus } from 'lucide-react';
import { Button } from '../../ui/button';
import { Input } from '../../ui/input';
import { CreatorFilter, matchesCreatorFilter } from '../../shared/CreatorFilter';
import { kuerzelZuNutzer } from '../../../utils/vertreterKuerzel';
import { useTableSort, SortableTh, creatorSortName } from '../../shared/useTableSort';
import { BelegStatus } from '../../shared/BelegStatusFeld';
import { anzeigeOptionen, anzeigeWort, statusSortwert } from '../../shared/belegStatus';
import { OrdnerLeiste } from '../../shared/ordner/OrdnerLeiste';
import { OrdnerAuswahlLeiste } from '../../shared/ordner/OrdnerAuswahlLeiste';
import { AuswahlKopf, AuswahlZelle, OrdnerFeld } from '../../shared/ordner/OrdnerZellen';
import { useBelegAuswahl } from '../../shared/ordner/useBelegAuswahl';

// `ordner` (Leiste, Regeln, Zuordnung) und `vorgaenge` kommen aus
// `useSalesInquiries` - ein Aufruf je Übersicht (`shared/ordner`).
export const InquiryListView = ({
  inquiries, ordner, vorgaenge = {}, users,
  searchTerm, onSearchTermChange,
  statusFilter, onStatusFilterChange,
  creatorFilters, onCreatorFiltersChange,
  onNewInquiry,
}) => {
  const navigate = useNavigate();

  // Leere Liste = kein Ersteller-Filter (alle anzeigen)
  const hasCreatorFilter = (creatorFilters || []).length > 0;

  const vorgefiltert = inquiries.filter(inquiry => {
    const searchMatch = !searchTerm ||
      inquiry.inquiry_number?.toLowerCase().includes(searchTerm.toLowerCase()) ||
      inquiry.customer_name?.toLowerCase().includes(searchTerm.toLowerCase());
    // Gefiltert wird über das Wort der Pille (`belegStatus.belegAnzeige`).
    const statusMatch = statusFilter === 'all'
      || anzeigeWort(vorgaenge, inquiry, 'Anfrage') === statusFilter;
    const creatorMatch = matchesCreatorFilter(creatorFilters, inquiry.created_by);
    return searchMatch && statusMatch && creatorMatch;
  });
  // Der Ordner zuletzt: nach dem wirksamen Ordner, mit Ausblenden (`ordnerRegel`).
  const { sichtbar: filteredInquiries, ausgeblendet } = ordner.filtern(vorgefiltert);

  const sort = useTableSort(filteredInquiries, {
    inquiry_number: (i) => i.inquiry_number,
    customer: (i) => i.customer_name,
    folder: (i) => ordner.ordnerName(i),
    positions: (i) => i.items?.length || 0,
    status: (i) => statusSortwert(vorgaenge, i, 'Anfrage'),
    created: (i) => i.created_at,
    creator: (i) => creatorSortName(users, i.created_by),
  }, 'created', 'desc');
  const auswahl = useBelegAuswahl(sort.sorted.map((i) => i.id));

  return (
    <>
      {/* Ordnerleiste (`shared/ordner`) */}
      <OrdnerLeiste ordner={ordner} ausgeblendet={ausgeblendet} />

      {/* Search & Status Filter */}
      <div className="bg-white rounded-lg shadow p-4">
        <div className="flex gap-4">
          <div className="flex-1">
            <Input
              placeholder="Suchen nach Anfrage-Nr. oder Kunde..."
              value={searchTerm}
              onChange={(e) => onSearchTermChange(e.target.value)}
              data-testid="inquiry-search-input"
            />
          </div>
          <select
            className="border rounded px-3 py-2 w-40"
            value={statusFilter}
            onChange={(e) => onStatusFilterChange(e.target.value)}
            data-testid="inquiry-status-filter"
          >
            <option value="all">Alle</option>
            {/* Die Wörter der Pillen, die in der Liste vorkommen (`belegStatus.anzeigeOptionen`). */}
            {anzeigeOptionen(inquiries, 'Anfrage', vorgaenge, statusFilter).map((wort) => (
              <option key={wort} value={wort}>{wort}</option>
            ))}
          </select>
          <CreatorFilter
            users={users}
            value={creatorFilters}
            onChange={onCreatorFiltersChange}
            testId="inquiry-creator-filter"
          />
        </div>
      </div>

      <OrdnerAuswahlLeiste ordner={ordner} auswahl={auswahl} />

      {/* Table */}
      {filteredInquiries.length > 0 ? (
        <div className="bg-white rounded-lg shadow overflow-hidden">
          <table className="min-w-full">
            <thead className="bg-gray-50 border-b">
              <tr>
                <AuswahlKopf auswahl={auswahl} className="py-3 pl-6 pr-2 w-10" />
                <SortableTh sort={sort} columnKey="inquiry_number" className="text-left py-3 px-6 font-semibold text-gray-700">Anfrage-Nr.</SortableTh>
                <SortableTh sort={sort} columnKey="customer" className="text-left py-3 px-6 font-semibold text-gray-700">Kunde</SortableTh>
                <SortableTh sort={sort} columnKey="folder" className="text-left py-3 px-6 font-semibold text-gray-700">Ordner</SortableTh>
                <SortableTh sort={sort} columnKey="positions" className="text-left py-3 px-6 font-semibold text-gray-700">Positionen</SortableTh>
                <SortableTh sort={sort} columnKey="status" className="text-left py-3 px-6 font-semibold text-gray-700">Status</SortableTh>
                <SortableTh sort={sort} columnKey="created" className="text-left py-3 px-6 font-semibold text-gray-700">Erstellt</SortableTh>
                <SortableTh sort={sort} columnKey="creator" className="text-left py-3 px-6 font-semibold text-gray-700">Vertreter</SortableTh>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-200">
              {sort.sorted.map(inquiry => (
                <tr key={inquiry.id} className={`hover:bg-gray-50 ${auswahl.istGewaehlt(inquiry.id) ? 'bg-[#86154B]/5' : ''}`}>
                  <AuswahlZelle auswahl={auswahl} id={inquiry.id} className="py-4 pl-6 pr-2 text-center" />
                  <td
                    className="py-4 px-6 font-mono cursor-pointer"
                    onClick={() => navigate(`/sales/inquiries/${inquiry.id}`)}
                    data-testid={`inquiry-row-${inquiry.inquiry_number}`}
                  >
                    {inquiry.inquiry_number}
                  </td>
                  <td
                    className="py-4 px-6 cursor-pointer"
                    onClick={() => navigate(`/sales/inquiries/${inquiry.id}`)}
                  >
                    {inquiry.customer_name}
                  </td>
                  <td className="py-4 px-6">
                    <OrdnerFeld ordner={ordner} beleg={inquiry} />
                  </td>
                  <td
                    className="py-4 px-6 cursor-pointer"
                    onClick={() => navigate(`/sales/inquiries/${inquiry.id}`)}
                  >
                    {inquiry.items?.length || 0}
                  </td>
                  <td
                    className="py-4 px-6 cursor-pointer"
                    onClick={() => navigate(`/sales/inquiries/${inquiry.id}`)}
                  >
                    <BelegStatus status={inquiry.status} stufe={vorgaenge[inquiry.project_number]} projekt={inquiry.project_number} belegart="Anfrage" />
                  </td>
                  <td
                    className="py-4 px-6 text-sm text-gray-600 cursor-pointer"
                    onClick={() => navigate(`/sales/inquiries/${inquiry.id}`)}
                  >
                    {new Date(inquiry.created_at).toLocaleDateString('de-DE')}
                  </td>
                  <td className="py-4 px-6">
                    <span
                      className="inline-flex items-center justify-center w-8 h-8 rounded-full bg-primary/10 text-primary text-xs font-bold cursor-pointer"
                      title={users.find(u => u.id === inquiry.created_by)?.email || ''}
                      onClick={() => navigate(`/sales/inquiries/${inquiry.id}`)}
                      data-testid="vertreter-badge"
                    >
                      {kuerzelZuNutzer(users, inquiry.created_by)}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="bg-white rounded-lg shadow p-12 text-center">
          <p className="text-gray-500">
            {searchTerm || statusFilter !== 'all' || hasCreatorFilter
              ? 'Keine Anfragen gefunden - Versuchen Sie andere Filter'
              : 'Noch keine Anfragen vorhanden'}
          </p>
          {!searchTerm && statusFilter === 'all' && !hasCreatorFilter && (
            <Button onClick={onNewInquiry} className="mt-4" data-testid="first-inquiry-btn">
              <Plus className="h-4 w-4 mr-2" />
              Erste Anfrage erstellen
            </Button>
          )}
        </div>
      )}
    </>
  );
};
