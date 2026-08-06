import React from 'react';
import { ChevronDown, Edit, Save, X } from 'lucide-react';
import { Button } from '../../ui/button';
import { Input } from '../../ui/input';
import ProductionPlanItemDetails from './ProductionPlanItemDetails';

const ProductionPlanRow = ({
  entry,
  isExpanded,
  isEditing,
  editForm,
  setEditForm,
  onToggleExpand,
  onStartEdit,
  onSaveEdit,
  onCancelEdit,
  loadingItems,
  orderItems,
  resolveProperty,
  formatDimensions,
  saveDeliveredQuantity,
  onDeliveriesChanged,
  apiClient,
}) => {
  const stopProp = (e) => e.stopPropagation();

  return (
    <React.Fragment>
      <tr
        className={`hover:bg-gray-50 cursor-pointer ${isExpanded ? 'bg-blue-50' : ''}`}
        onClick={() => onToggleExpand(entry.id)}
        data-testid={`production-row-${entry.id}`}
      >
        {/* Bestellung */}
        <td className="py-3 px-4">
          <div className="flex items-center gap-2">
            <span className={`transition-transform duration-200 ${isExpanded ? 'rotate-180' : ''}`}>
              <ChevronDown className="h-4 w-4 text-gray-400" />
            </span>
            <div>
              <p className="font-mono text-sm">{entry.order_number}</p>
              <p className="text-xs text-gray-500">#{entry.customer_number || 'N/A'}</p>
            </div>
          </div>
        </td>

        {/* Kunde */}
        <td className="py-3 px-4">
          <p className="font-medium">{entry.customer_name}</p>
        </td>

        {/* Lieferant */}
        <td className="py-3 px-4">
          <p className="text-sm">{entry.supplier_name || '-'}</p>
        </td>

        {/* Bedruckt */}
        <td className="py-3 px-4 text-center">
          <Badge active={entry.is_printed} label={entry.is_printed ? 'Ja' : 'Nein'} color="blue" />
        </td>

        {/* Anonym */}
        <td className="py-3 px-4 text-center" onClick={stopProp}>
          {isEditing ? (
            <input
              type="checkbox"
              checked={editForm.anonymous_labels}
              onChange={(e) => setEditForm({ ...editForm, anonymous_labels: e.target.checked })}
              className="h-4 w-4"
            />
          ) : (
            <Badge active={entry.anonymous_labels} label={entry.anonymous_labels ? 'Ja' : 'Nein'} color="purple" />
          )}
        </td>

        {/* RPT */}
        <td className="py-3 px-4 text-center" onClick={stopProp}>
          {isEditing ? (
            <input
              type="checkbox"
              checked={editForm.is_repeat_order}
              onChange={(e) => setEditForm({ ...editForm, is_repeat_order: e.target.checked })}
              className="h-4 w-4"
            />
          ) : (
            <Badge active={entry.is_repeat_order} label={entry.is_repeat_order ? 'Ja' : 'Nein'} color="green" />
          )}
        </td>

        {/* Format */}
        <td className="py-3 px-4 text-sm">{entry.format || '-'}</td>

        {/* Material */}
        <td className="py-3 px-4 text-sm">{entry.material || '-'}</td>

        {/* Menge: Summe aller Lieferungen / Bestellmenge (bestellungsweit, KW-übergreifend) */}
        <td className="py-3 px-4 text-right text-sm">
          <div className="flex flex-col items-end">
            <span className={`font-semibold ${entry.is_remainder ? 'text-amber-700' : ''}`}>
              {new Intl.NumberFormat('de-DE').format(entry.total_delivered || 0)}
            </span>
            <span className="text-[10px] text-gray-400">
              von {new Intl.NumberFormat('de-DE').format(entry.quantity)}
            </span>
          </div>
        </td>

        {/* KW */}
        <td className="py-3 px-4 text-center" onClick={stopProp}>
          {isEditing ? (
            <Input
              type="number"
              min="1"
              max="52"
              value={editForm.delivery_week || ''}
              onChange={(e) => setEditForm({ ...editForm, delivery_week: parseInt(e.target.value) || null })}
              className="w-16 text-center"
              placeholder="KW"
            />
          ) : (
            <span className={`font-semibold ${entry.delivery_week ? 'text-[#86154B]' : 'text-red-500'}`}>
              {entry.delivery_week || 'Nicht gesetzt'}
            </span>
          )}
        </td>

        {/* Aktionen */}
        <td className="py-3 px-4 text-center" onClick={stopProp}>
          {isEditing ? (
            <div className="flex gap-1 justify-center">
              <Button size="sm" onClick={() => onSaveEdit(entry.id)} data-testid={`save-edit-${entry.id}`}>
                <Save className="h-3 w-3" />
              </Button>
              <Button size="sm" variant="ghost" onClick={onCancelEdit} data-testid={`cancel-edit-${entry.id}`}>
                <X className="h-3 w-3" />
              </Button>
            </div>
          ) : (
            <Button size="sm" variant="ghost" onClick={() => onStartEdit(entry)} data-testid={`edit-btn-${entry.id}`}>
              <Edit className="h-4 w-4" />
            </Button>
          )}
        </td>
      </tr>

      {/* Expanded Row */}
      {isExpanded && (
        <tr>
          <td colSpan="11" className="bg-gray-50 p-0">
            <div className="border-t border-b border-blue-200 bg-white">
              <ProductionPlanItemDetails
                entryId={entry.id}
                loadingItems={loadingItems}
                orderItems={orderItems}
                resolveProperty={resolveProperty}
                formatDimensions={formatDimensions}
                apiClient={apiClient}
                entryWeek={entry.delivery_week}
                entryYear={entry.delivery_year}
                onDeliveriesChanged={onDeliveriesChanged}
              />
            </div>
          </td>
        </tr>
      )}
    </React.Fragment>
  );
};

const Badge = ({ active, label, color }) => {
  const colors = {
    blue: active ? 'bg-blue-100 text-blue-800' : 'bg-gray-100 text-gray-600',
    purple: active ? 'bg-purple-100 text-purple-800' : 'bg-gray-100 text-gray-600',
    green: active ? 'bg-green-100 text-green-800' : 'bg-gray-100 text-gray-600',
  };
  return <span className={`px-2 py-1 rounded text-xs ${colors[color]}`}>{label}</span>;
};

export default ProductionPlanRow;
