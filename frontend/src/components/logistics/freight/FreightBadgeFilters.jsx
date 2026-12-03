import React from 'react';
import { PackageCheck, Truck, CheckCircle2, X, Search, Plus } from 'lucide-react';
import { Button } from '../../ui/button';
import { Input } from '../../ui/input';

const badgeClass = (filter, f) => {
  const active = filter === f;
  return `rounded-lg px-4 py-2.5 text-sm flex items-center gap-2 cursor-pointer transition-all select-none ${active ? 'ring-2 ring-offset-1 ring-gray-900 shadow-sm' : 'hover:shadow-sm'}`;
};

export const FreightBadgeFilters = ({
  filter, setFilter,
  pendingCount, registeredCount, sentCount,
  search, setSearch,
  onCreate,
}) => {
  const toggleFilter = (f) => setFilter((prev) => (prev === f ? null : f));
  return (
    <div className="flex items-center justify-between flex-wrap gap-3">
      <div className="knopfleiste gap-3">
        <button className={`${badgeClass(filter, 'pending')} bg-amber-50`} onClick={() => toggleFilter('pending')} data-testid="filter-pending">
          <PackageCheck className="h-4 w-4 text-amber-600" />
          <span className="text-amber-700 font-bold">{pendingCount}</span>
          <span className="text-amber-600">Noch anzumelden</span>
        </button>
        <button className={`${badgeClass(filter, 'registered')} bg-blue-50`} onClick={() => toggleFilter('registered')} data-testid="filter-registered">
          <Truck className="h-4 w-4 text-blue-600" />
          <span className="text-blue-700 font-bold">{registeredCount}</span>
          <span className="text-blue-600">Angemeldet</span>
        </button>
        <button className={`${badgeClass(filter, 'sent')} bg-green-50`} onClick={() => toggleFilter('sent')} data-testid="filter-sent">
          <CheckCircle2 className="h-4 w-4 text-green-600" />
          <span className="text-green-700 font-bold">{sentCount}</span>
          <span className="text-green-600">Im Warenausgang</span>
        </button>
        {filter && (
          <button className="text-xs text-gray-400 hover:text-gray-600 flex items-center gap-1" onClick={() => setFilter(null)} data-testid="clear-filter">
            <X className="h-3.5 w-3.5" /> Filter aufheben
          </button>
        )}
      </div>
      <div className="knopfleiste items-center">
        <div className="relative w-64">
          <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 h-4 w-4 text-gray-400" />
          <Input className="pl-9 h-9 text-sm" placeholder="Suchen..." value={search} onChange={(e) => setSearch(e.target.value)} data-testid="freight-search" />
        </div>
        <Button size="sm" className="h-9 bg-[#86154B] hover:bg-[#6e1140] text-xs" onClick={onCreate} data-testid="create-freight-btn">
          <Plus className="h-3.5 w-3.5 mr-1" /> Fracht anmelden
        </Button>
      </div>
    </div>
  );
};
