import React from 'react';
import { ChevronLeft, ChevronRight, Calendar, Search, X } from 'lucide-react';
import { Button } from '../../ui/button';
import { Input } from '../../ui/input';

const ProductionPlanHeader = ({
  searchTerm,
  setSearchTerm,
  searchMode,
  onSearch,
  onClearSearch,
  allEntriesCount,
  suppliers,
  selectedSupplierId,
  setSelectedSupplierId,
  selectedWeek,
  selectedYear,
  onNavigateWeek,
  onCreateOrder,
}) => (
  <>
    {/* Title + Search */}
    <div className="flex justify-between items-center">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Produktionsplan</h1>
        <p className="text-gray-600">&Uuml;bersicht der geplanten Lieferungen</p>
      </div>
      <div className="flex items-center gap-2">
        {onCreateOrder && (
          <Button onClick={onCreateOrder} variant="default" data-testid="quick-create-order-btn" className="bg-emerald-600 hover:bg-emerald-700">
            + Neue Bestellung
          </Button>
        )}
        <div className="relative">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-gray-400" />
          <Input
            type="text"
            placeholder="Bestellung, Kunde, Material..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            onKeyPress={(e) => e.key === 'Enter' && onSearch()}
            className="pl-9 w-64"
            data-testid="production-plan-search"
          />
        </div>
        <Button onClick={onSearch} variant="default" data-testid="search-btn">
          Suchen
        </Button>
        {searchMode && (
          <Button onClick={onClearSearch} variant="outline" data-testid="clear-search-btn">
            <X className="h-4 w-4 mr-1" />
            Zur&uuml;cksetzen
          </Button>
        )}
      </div>
    </div>

    {/* Search Results Info */}
    {searchMode && (
      <div className="bg-yellow-50 border border-yellow-200 rounded-lg p-3 flex items-center justify-between">
        <p className="text-sm text-yellow-800">
          <strong>Suchergebnisse f&uuml;r &quot;{searchTerm}&quot;:</strong> {allEntriesCount} Eintr&auml;ge gefunden (alle Wochen)
        </p>
        <Button size="sm" variant="ghost" onClick={onClearSearch}>
          Zur Wochenansicht zur&uuml;ck
        </Button>
      </div>
    )}

    {/* Supplier Filter */}
    {!searchMode && (
      <div className="flex items-center gap-2">
        <label className="text-sm text-gray-600 font-medium">Lieferant:</label>
        <select
          className="form-input text-sm w-64"
          value={selectedSupplierId}
          onChange={(e) => setSelectedSupplierId(e.target.value)}
          data-testid="supplier-filter"
        >
          <option value="">Alle Lieferanten</option>
          {suppliers.map(s => (
            <option key={s.id} value={s.id}>{s.company_name || s.name}</option>
          ))}
        </select>
        {selectedSupplierId && (
          <Button variant="ghost" size="sm" onClick={() => setSelectedSupplierId('')}>
            <X className="h-4 w-4" />
          </Button>
        )}
      </div>
    )}

    {/* Week Navigation */}
    {!searchMode && (
      <div className="bg-white rounded-lg shadow p-4">
        <div className="flex items-center justify-between">
          <Button variant="outline" onClick={() => onNavigateWeek(-1)} data-testid="prev-week-btn">
            <ChevronLeft className="h-4 w-4 mr-2" />
            Vorherige Woche
          </Button>
          <div className="flex items-center gap-3">
            <Calendar className="h-5 w-5 text-gray-500" />
            <div className="text-center">
              <p className="text-2xl font-bold text-gray-900" data-testid="current-week">KW {selectedWeek}</p>
              <p className="text-sm text-gray-500">{selectedYear}</p>
            </div>
          </div>
          <Button variant="outline" onClick={() => onNavigateWeek(1)} data-testid="next-week-btn">
            N&auml;chste Woche
            <ChevronRight className="h-4 w-4 ml-2" />
          </Button>
        </div>
      </div>
    )}
  </>
);

export default ProductionPlanHeader;
