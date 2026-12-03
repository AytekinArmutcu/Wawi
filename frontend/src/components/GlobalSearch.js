import React, { useState, useRef, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { Search, FileText, ShoppingCart, Package, ClipboardCheck, X } from 'lucide-react';
import apiClient from '../utils/apiClient';
import { StatusBadge } from './shared/StatusBadge';

const typeIcons = {
  sales_inquiry: <FileText className="h-4 w-4 text-blue-500" />,
  purchase_inquiry: <ShoppingCart className="h-4 w-4 text-orange-500" />,
  sales_quote: <FileText className="h-4 w-4 text-green-600" />,
  purchase_order: <Package className="h-4 w-4 text-purple-500" />,
  order_confirmation: <ClipboardCheck className="h-4 w-4 text-emerald-600" />
};

// `className` setzt die Breite: im Desktop-Kopf fest 288 px (w-72), auf
// schmalen Bildschirmen die ganze Zeile (Header, seit 2026-12-02).
const GlobalSearch = ({ className = 'w-72' }) => {
  const [query, setQuery] = useState('');
  const [results, setResults] = useState([]);
  const [loading, setLoading] = useState(false);
  const [open, setOpen] = useState(false);
  const ref = useRef(null);
  const navigate = useNavigate();
  const debounceRef = useRef(null);

  useEffect(() => {
    const handleClickOutside = (e) => {
      if (ref.current && !ref.current.contains(e.target)) setOpen(false);
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  const doSearch = async (term) => {
    if (!term || term.length < 2) { setResults([]); setOpen(false); return; }
    setLoading(true);
    try {
      const res = await apiClient.get(`/project/search?q=${encodeURIComponent(term)}`);
      setResults(res.data.results || []);
      setOpen(true);
    } catch { setResults([]); }
    setLoading(false);
  };

  const handleChange = (e) => {
    const val = e.target.value;
    setQuery(val);
    clearTimeout(debounceRef.current);
    debounceRef.current = setTimeout(() => doSearch(val), 300);
  };

  const handleSelect = (result) => {
    setOpen(false);
    setQuery('');
    navigate(result.link);
  };

  return (
    <div ref={ref} className={`relative ${className}`} data-testid="global-search">
      <div className="relative">
        <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-gray-400" />
        <input
          className="w-full pl-9 pr-8 py-2 text-sm border rounded-lg focus:outline-none focus:ring-2 focus:ring-[#86154B]/30 focus:border-[#86154B]"
          placeholder="Projekt, Angebot, VA suchen..."
          value={query}
          onChange={handleChange}
          onFocus={() => { if (results.length > 0) setOpen(true); }}
          data-testid="global-search-input"
        />
        {query && (
          <button onClick={() => { setQuery(''); setResults([]); setOpen(false); }} className="absolute right-2 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-600">
            <X className="h-3.5 w-3.5" />
          </button>
        )}
      </div>
      {open && (
        <div className="absolute z-50 w-full mt-1 bg-white border rounded-lg shadow-xl max-h-80 overflow-y-auto" data-testid="global-search-results">
          {loading && <div className="px-4 py-3 text-sm text-gray-500">Suche...</div>}
          {!loading && results.length === 0 && <div className="px-4 py-3 text-sm text-gray-500">Keine Ergebnisse</div>}
          {results.map((r, i) => (
            <button key={`${r.type}-${r.id}-${i}`} onClick={() => handleSelect(r)} className="w-full text-left px-3 py-2.5 hover:bg-gray-50 flex items-center gap-3 border-b last:border-0 transition-colors" data-testid={`search-result-${i}`}>
              {typeIcons[r.type] || <FileText className="h-4 w-4 text-gray-400" />}
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2">
                  <span className="text-sm font-medium truncate">{r.number}</span>
                  <span className="text-xs px-1.5 py-0.5 bg-gray-100 rounded text-gray-600">{r.label}</span>
                </div>
                <div className="flex items-center gap-2 text-xs text-gray-500">
                  {r.project_number && <span className="text-[#86154B] font-medium">{r.project_number}</span>}
                  {r.customer_name && <span className="truncate">{r.customer_name}</span>}
                </div>
              </div>
              {r.status && <StatusBadge status={r.status} />}
            </button>
          ))}
        </div>
      )}
    </div>
  );
};

export default GlobalSearch;
