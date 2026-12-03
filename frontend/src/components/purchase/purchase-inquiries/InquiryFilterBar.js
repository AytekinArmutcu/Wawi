import React from 'react';
import { Input } from '../../ui/input';
import { CreatorFilter } from '../../shared/CreatorFilter';
import { anzeigeOptionen } from '../../shared/belegStatus';
import { OrdnerLeiste } from '../../shared/ordner/OrdnerLeiste';

const InquiryFilterBar = ({
  inquiries, ordner, ausgeblendet = 0,
  searchTerm, setSearchTerm, statusFilter, setStatusFilter,
  users, creatorFilters, setCreatorFilters, vorgaenge = {},
}) => (
  <>
    {/* Ordnerleiste (`shared/ordner`) */}
    <OrdnerLeiste ordner={ordner} ausgeblendet={ausgeblendet} />

    {/* Search & Status */}
    <div className="knopfleiste gap-4">
      <div className="flex-1 max-md:min-w-[14rem]">
        <Input placeholder="Suchen nach Anfrage-Nr. oder Kunde..." value={searchTerm} onChange={(e) => setSearchTerm(e.target.value)} />
      </div>
      <select className="border rounded px-3 py-2 w-40" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
        <option value="all">Alle</option>
        {/* Die Wörter der Pillen, die in der Liste vorkommen (`belegStatus.anzeigeOptionen`). */}
        {anzeigeOptionen(inquiries, 'Einkaufsanfrage', vorgaenge, statusFilter).map((wort) => (
          <option key={wort} value={wort}>{wort}</option>
        ))}
      </select>
      <CreatorFilter
        users={users}
        value={creatorFilters}
        onChange={setCreatorFilters}
        testId="purchase-inquiry-creator-filter"
      />
    </div>
  </>
);

export default InquiryFilterBar;
