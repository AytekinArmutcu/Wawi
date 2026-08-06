import React from 'react';
import { Button } from '../../ui/button';
import { Input } from '../../ui/input';

const StandalonePositionsForm = ({
  positions, setPositions, country, setCountry,
  prefillData, setCustomerCountry, buildCombinations, hideValue
}) => (
  <div className="border rounded-lg p-4 space-y-3 bg-gray-50">
    <div className="flex items-center justify-between">
      <p className="text-sm font-medium text-gray-700">Positionen</p>
      {!prefillData && (
        <Button size="sm" variant="outline" className="h-7 text-xs"
          onClick={() => setPositions(prev => [...prev, { name: `Position ${prev.length + 1}`, weight: '', value: '' }])}
        >+ Position</Button>
      )}
    </div>
    <div className="space-y-2">
      {positions.map((pos, i) => (
        <div key={i} className="flex gap-2 items-end">
          <div className="flex-1">
            {i === 0 && <label className="text-xs text-gray-500 block mb-1">Bezeichnung</label>}
            <Input className="h-8 text-sm" value={pos.name}
              onChange={(e) => { const np = [...positions]; np[i] = { ...np[i], name: e.target.value }; setPositions(np); }}
              placeholder="Name" data-testid={`standalone-pos-name-${i}`} />
          </div>
          <div className="w-28">
            {i === 0 && <label className="text-xs text-gray-500 block mb-1">Gewicht (kg)</label>}
            <Input className="h-8 text-sm" type="number" step="0.1" value={pos.weight}
              onChange={(e) => { const np = [...positions]; np[i] = { ...np[i], weight: e.target.value }; setPositions(np); }}
              placeholder="kg" data-testid={`standalone-pos-weight-${i}`} />
          </div>
          {!hideValue && (
            <div className="w-28">
              {i === 0 && <label className="text-xs text-gray-500 block mb-1">Warenwert (&euro;)</label>}
              <Input className="h-8 text-sm" type="number" step="0.01" value={pos.value}
                onChange={(e) => { const np = [...positions]; np[i] = { ...np[i], value: e.target.value }; setPositions(np); }}
                placeholder="&euro;" data-testid={`standalone-pos-value-${i}`} />
            </div>
          )}
          {!prefillData && positions.length > 1 && (
            <button className="h-8 w-8 flex items-center justify-center text-red-400 hover:text-red-600 hover:bg-red-50 rounded"
              onClick={() => setPositions(prev => prev.filter((_, j) => j !== i))}>x</button>
          )}
        </div>
      ))}
    </div>
    <div className="flex gap-4 items-end">
      <div className="w-28">
        <label className="text-xs text-gray-500 block mb-1">Zielland</label>
        <select className="h-8 w-full border rounded px-2 text-sm" value={country}
          onChange={(e) => setCountry(e.target.value)} data-testid="standalone-country">
          <option value="de">Deutschland</option>
          <option value="au">Österreich</option>
          <option value="ch">Schweiz</option>
          <option value="nl">Niederlande</option>
          <option value="be">Belgien</option>
          <option value="fr">Frankreich</option>
          <option value="dk">Dänemark</option>
          <option value="swe">Schweden</option>
          <option value="cze">Tschechien</option>
        </select>
      </div>
      {!prefillData && (
        <Button size="sm" variant="outline" className="h-8 text-xs"
          onClick={() => { setCustomerCountry(country); buildCombinations(); }}
          data-testid="standalone-update-combos">Kombinationen aktualisieren</Button>
      )}
    </div>
  </div>
);

export default StandalonePositionsForm;
