import React from 'react';
import { Combine, EyeOff, Flame, Calculator, Truck } from 'lucide-react';
import { Button } from '../../ui/button';
import { FreightShippingInfoBadge } from './FreightShippingInfoBadge';

const PendingItemRow = ({ item, standalone, onCalc, onRegister }) => (
  <div className={standalone
    ? `p-3 border rounded-lg ${item.is_urgent ? 'bg-red-50/40 border-red-200' : item.is_anonymous ? 'bg-indigo-50/40 border-indigo-200' : 'bg-amber-50/30 border-amber-200'}`
    : 'flex items-center gap-4 text-sm px-2 py-1.5 border-l-4 border-l-purple-300 ml-2 mb-1'}
    data-testid={standalone ? `pending-freight-${item.id}` : undefined}
  >
    {standalone ? (
      <>
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-4 text-sm">
            {item.is_anonymous && <span className="text-[10px] font-bold text-indigo-600 bg-indigo-100 px-1.5 py-0.5 rounded flex items-center gap-1"><EyeOff className="h-3 w-3" /> ANONYM</span>}
            {item.is_urgent && <span className="text-[10px] font-bold text-red-600 bg-red-100 px-1.5 py-0.5 rounded flex items-center gap-1"><Flame className="h-3 w-3" /> EILIG</span>}
            <span className="font-mono text-xs text-gray-500">{item.order_number}</span>
            <span className="font-medium">{item.customer_name}</span>
            <span className="text-gray-500">{item.article_name}</span>
            <span className="text-gray-400">{item.quantity_packed} Stk.</span>
            {item.weight_kg > 0 && <span className="text-gray-400 text-xs">{item.weight_kg} kg</span>}
          </div>
          <div className="flex items-center gap-2">
            <Button size="sm" variant="outline" className="text-xs h-7 text-[#86154B] border-[#86154B]/30 hover:bg-[#86154B]/5" onClick={onCalc} data-testid={`calc-pending-${item.id}`}>
              <Calculator className="h-3 w-3 mr-1" /> Transportrechner
            </Button>
            <Button size="sm" className="text-xs h-7 bg-[#86154B] hover:bg-[#6e1140]" onClick={onRegister} data-testid={`register-pending-${item.id}`}>
              <Truck className="h-3 w-3 mr-1" /> Fracht anmelden
            </Button>
          </div>
        </div>
        {item.shipping_info && <FreightShippingInfoBadge items={[item]} />}
      </>
    ) : (
      <>
        <span className="font-mono text-xs text-gray-500">{item.order_number}</span>
        <span className="font-medium">{item.customer_name}</span>
        <span className="text-gray-500">{item.article_name}</span>
        <span className="text-gray-400">{item.quantity_packed} Stk.</span>
        {item.weight_kg > 0 && <span className="text-gray-400 text-xs">{item.weight_kg} kg</span>}
      </>
    )}
  </div>
);

const PendingGroupCard = ({ groupId, items, onCalc, onRegister }) => {
  const anyUrgent = items.some((i) => i.is_urgent);
  const anyAnonymous = items.some((i) => i.is_anonymous);
  return (
    <div className={`border-2 rounded-lg p-3 ${anyUrgent ? 'border-red-200 bg-red-50/10' : 'border-purple-200 bg-purple-50/20'}`}>
      <div className="flex items-center justify-between mb-2">
        <div className="flex items-center gap-2">
          <Combine className="h-4 w-4 text-purple-500" />
          <span className="text-xs font-medium text-purple-700">Frachtgruppe ({items.length} Pos.)</span>
          {anyAnonymous && <span className="text-[10px] font-bold text-indigo-600 bg-indigo-100 px-1.5 py-0.5 rounded flex items-center gap-1"><EyeOff className="h-3 w-3" /> ANONYM</span>}
          {anyUrgent && <span className="text-[10px] font-bold text-red-600 bg-red-100 px-1.5 py-0.5 rounded flex items-center gap-1"><Flame className="h-3 w-3" /> EILIG</span>}
        </div>
        <div className="flex items-center gap-2">
          <Button size="sm" variant="outline" className="text-xs h-7 text-[#86154B] border-[#86154B]/30 hover:bg-[#86154B]/5" onClick={() => onCalc(items)} data-testid={`calc-pending-group-${groupId}`}>
            <Calculator className="h-3 w-3 mr-1" /> Transportrechner
          </Button>
          <Button size="sm" className="text-xs h-7 bg-[#86154B] hover:bg-[#6e1140]" onClick={() => onRegister(items)} data-testid={`register-pending-group-${groupId}`}>
            <Truck className="h-3 w-3 mr-1" /> Gruppe als Fracht anmelden
          </Button>
        </div>
      </div>
      <FreightShippingInfoBadge items={items} />
      {items.map((item) => (
        <PendingItemRow key={item.id} item={item} standalone={false} />
      ))}
    </div>
  );
};

export const PendingFreightList = ({ groups, ungrouped, onCalc, onRegister }) => (
  <>
    {Object.entries(groups).map(([gid, items]) => (
      <PendingGroupCard key={gid} groupId={gid} items={items} onCalc={onCalc} onRegister={onRegister} />
    ))}
    {ungrouped.map((item) => (
      <PendingItemRow
        key={item.id}
        item={item}
        standalone
        onCalc={() => onCalc([item])}
        onRegister={() => onRegister([item])}
      />
    ))}
  </>
);
