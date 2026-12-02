import React from 'react';
import { Plus } from 'lucide-react';
import { Button } from '../../ui/button';
import { useTableSort, SortableTh, creatorSortName } from '../../shared/useTableSort';
import { BelegStatus } from '../../shared/BelegStatusFeld';
import { statusSortwert } from '../../shared/belegStatus';
import { kuerzelZuNutzer } from '../../../utils/vertreterKuerzel';
import { OrdnerAuswahlLeiste } from '../../shared/ordner/OrdnerAuswahlLeiste';
import { AuswahlKopf, AuswahlZelle, OrdnerFeld } from '../../shared/ordner/OrdnerZellen';
import { useBelegAuswahl } from '../../shared/ordner/useBelegAuswahl';


// `vorgaenge` und `ordner` kommen aus `usePurchaseInquiries` (ein Aufruf je
// Übersicht, auch für den Statusfilter und die Ordnerregeln).
const InquiriesListTable = ({
  filteredInquiries, vorgaenge = {}, ordner, users, navigate,
}) => {
  const sort = useTableSort(filteredInquiries, {
    inquiry_number: (i) => i.inquiry_number,
    sales_inquiry: (i) => i.sales_inquiry_number,
    customer: (i) => i.customer_name,
    folder: (i) => ordner.ordnerName(i),
    positions: (i) => i.items?.length || 0,
    status: (i) => statusSortwert(vorgaenge, i, 'Einkaufsanfrage'),
    created: (i) => i.created_at,
    creator: (i) => creatorSortName(users, i.created_by),
  }, 'created', 'desc');
  const auswahl = useBelegAuswahl(sort.sorted.map((i) => i.id));

  return (
  <>
  <OrdnerAuswahlLeiste ordner={ordner} auswahl={auswahl} />
  <div className="card">
    <div className="card-body">
      {filteredInquiries.length > 0 ? (
        <div className="overflow-x-auto">
          <table className="min-w-full">
            <thead>
              <tr className="border-b">
                <AuswahlKopf auswahl={auswahl} className="py-3 px-1 w-8" />
                <SortableTh sort={sort} columnKey="inquiry_number" className="text-left py-3 px-4">Anfrage-Nr.</SortableTh>
                <SortableTh sort={sort} columnKey="sales_inquiry" className="text-left py-3 px-4">Von Verkauf</SortableTh>
                <SortableTh sort={sort} columnKey="customer" className="text-left py-3 px-4">Kunde</SortableTh>
                <SortableTh sort={sort} columnKey="folder" className="text-left py-3 px-4">Ordner</SortableTh>
                <SortableTh sort={sort} columnKey="positions" className="text-left py-3 px-4">Positionen</SortableTh>
                <SortableTh sort={sort} columnKey="status" className="text-left py-3 px-4">Status</SortableTh>
                <SortableTh sort={sort} columnKey="created" className="text-left py-3 px-4">Erstellt</SortableTh>
                <SortableTh sort={sort} columnKey="creator" className="text-left py-3 px-4">Vertreter</SortableTh>
              </tr>
            </thead>
            <tbody>
              {sort.sorted.map(inquiry => (
                <tr key={inquiry.id} className={`border-b hover:bg-gray-50 cursor-pointer ${auswahl.istGewaehlt(inquiry.id) ? 'bg-[#86154B]/5' : ''}`}
                  onClick={() => navigate(`/purchase/inquiries/${inquiry.id}`)}>
                  <AuswahlZelle auswahl={auswahl} id={inquiry.id} className="py-3 px-1 w-8 text-center" />
                  <td className="py-3 px-4 font-mono">{inquiry.inquiry_number}</td>
                  <td className="py-3 px-4 text-sm text-gray-600">{inquiry.sales_inquiry_number || '-'}</td>
                  <td className="py-3 px-4">{inquiry.customer_name}</td>
                  <td className="py-3 px-4" onClick={(e) => e.stopPropagation()}>
                    <OrdnerFeld ordner={ordner} beleg={inquiry} />
                  </td>
                  <td className="py-3 px-4">{inquiry.items?.length || 0}</td>
                  <td className="py-3 px-4">
                    <BelegStatus status={inquiry.status} stufe={vorgaenge[inquiry.project_number]} projekt={inquiry.project_number} belegart="Einkaufsanfrage" />
                  </td>
                  <td className="py-3 px-4 text-sm text-gray-600">{new Date(inquiry.created_at).toLocaleDateString('de-DE')}</td>
                  <td className="py-3 px-4">
                    <span className="inline-flex items-center justify-center w-8 h-8 rounded-full bg-primary/10 text-primary text-xs font-bold"
                      title={users.find(u => u.id === inquiry.created_by)?.email || ''}>
                      {kuerzelZuNutzer(users, inquiry.created_by)}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="text-center py-12 text-gray-500">
          <p>Keine Einkaufsanfragen gefunden</p>
          <Button className="mt-4" onClick={() => navigate('/sales/inquiries?createForPurchase=true')}>
            <Plus className="h-4 w-4 mr-2" />Erste Anfrage erstellen
          </Button>
        </div>
      )}
    </div>
  </div>
  </>
  );
};

export default InquiriesListTable;
