import React from 'react';
import { Calendar } from 'lucide-react';
import ProductionPlanRow from './ProductionPlanRow';

const TABLE_HEADERS = [
  { label: 'Bestellung', align: 'text-left' },
  { label: 'Kunde', align: 'text-left' },
  { label: 'Lieferant', align: 'text-left' },
  { label: 'Bedruckt', align: 'text-center' },
  { label: 'Anonym', align: 'text-center' },
  { label: 'RPT', align: 'text-center' },
  { label: 'Format', align: 'text-left' },
  { label: 'Material', align: 'text-left' },
  { label: 'Menge', align: 'text-right' },
  { label: 'KW', align: 'text-center' },
  { label: 'Aktionen', align: 'text-center' },
];

const ProductionPlanTable = ({
  entries,
  selectedWeek,
  selectedYear,
  editingId,
  editForm,
  setEditForm,
  expandedRows,
  loadingItems,
  orderItems,
  onToggleExpand,
  onStartEdit,
  onSaveEdit,
  onCancelEdit,
  resolveProperty,
  formatDimensions,
  saveDeliveredQuantity,
  onDeliveriesChanged,
  apiClient,
}) => {
  if (entries.length === 0) {
    return (
      <div className="text-center py-12">
        <Calendar className="h-16 w-16 mx-auto mb-4 text-gray-300" />
        <p className="text-gray-500" data-testid="empty-state">Keine Eintr&auml;ge f&uuml;r KW {selectedWeek}/{selectedYear}</p>
        <p className="text-sm text-gray-400 mt-2">
          Eintr&auml;ge werden automatisch erstellt, wenn Bestellungen auf &quot;Bestellt&quot; gesetzt werden
        </p>
      </div>
    );
  }

  return (
    <div className="overflow-x-auto">
      <table className="min-w-full" data-testid="production-plan-table">
        <thead className="bg-gray-50">
          <tr>
            {TABLE_HEADERS.map((h) => (
              <th key={h.label} className={`${h.align} py-3 px-4 text-sm font-semibold`}>{h.label}</th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-gray-200">
          {entries.map((entry) => (
            <ProductionPlanRow
              key={entry.id}
              entry={entry}
              isExpanded={!!expandedRows[entry.id]}
              isEditing={editingId === entry.id}
              editForm={editForm}
              setEditForm={setEditForm}
              onToggleExpand={onToggleExpand}
              onStartEdit={onStartEdit}
              onSaveEdit={onSaveEdit}
              onCancelEdit={onCancelEdit}
              loadingItems={loadingItems}
              orderItems={orderItems}
              resolveProperty={resolveProperty}
              formatDimensions={formatDimensions}
              saveDeliveredQuantity={saveDeliveredQuantity}
              onDeliveriesChanged={onDeliveriesChanged}
              apiClient={apiClient}
            />
          ))}
        </tbody>
      </table>
    </div>
  );
};

export default ProductionPlanTable;
