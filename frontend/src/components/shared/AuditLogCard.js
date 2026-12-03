import React, { useState, useEffect } from 'react';
import { ChevronDown, ChevronUp, History } from 'lucide-react';

/**
 * Zeigt die Änderungs-Historie (audit_log) einer Entität als aufklappbare Card.
 *
 * Props:
 *  - log: Array[{ timestamp, user_id, user_name, position_number, article_name,
 *                 field, label, old_value, new_value, context }]
 *  - templateId / templateVersion (optional): zum Labeln von template_values.<key>
 *  - apiClient: axios instance (optional; nur gebraucht wenn templateId gesetzt ist)
 */
const formatDateTime = (iso) => {
  if (!iso) return '—';
  try {
    const d = new Date(iso);
    return d.toLocaleString('de-DE', {
      day: '2-digit', month: '2-digit', year: '2-digit',
      hour: '2-digit', minute: '2-digit',
    });
  } catch {
    return String(iso);
  }
};

const formatVal = (v) => {
  if (v === null || v === undefined || v === '') return <em className="text-gray-400">leer</em>;
  if (typeof v === 'object') return JSON.stringify(v);
  return String(v);
};

const AuditLogCard = ({ log, templateId, templateVersion, apiClient }) => {
  const [open, setOpen] = useState(false);
  const [schema, setSchema] = useState(null);

  useEffect(() => {
    if (!templateId || !apiClient) return;
    let cancelled = false;
    (async () => {
      try {
        const url = templateVersion != null
          ? `/product-templates/${templateId}/versions/${templateVersion}`
          : `/product-templates/${templateId}`;
        const r = await apiClient.get(url);
        if (!cancelled) setSchema(r.data);
      } catch { /* ignore */ }
    })();
    return () => { cancelled = true; };
  }, [templateId, templateVersion, apiClient]);

  const renderLabel = (entry) => {
    if (!entry.field?.startsWith('template_values.')) return entry.label;
    const k = entry.field.slice('template_values.'.length);
    const f = (schema?.fields || []).find((x) => x.key === k);
    return f?.label || k;
  };

  const renderVal = (entry, which) => {
    const v = entry[which];
    if (!entry.field?.startsWith('template_values.') || !schema) return formatVal(v);
    const k = entry.field.slice('template_values.'.length);
    const f = (schema.fields || []).find((x) => x.key === k);
    if (!f) return formatVal(v);
    if (v === null || v === undefined || v === '') return formatVal(v);
    if (f.type === 'select') {
      const opt = (f.options || []).find((o) => String(o.value) === String(v));
      return opt?.label || String(v);
    }
    if (f.type === 'toggle') return v ? 'Ja' : 'Nein';
    return formatVal(v);
  };

  if (!log || log.length === 0) return null;

  // Sort by timestamp desc (newest first)
  const sorted = [...log].sort((a, b) => (b.timestamp || '').localeCompare(a.timestamp || ''));

  return (
    <div className="bg-white border border-gray-200 rounded-lg" data-testid="audit-log-card">
      <button
        type="button"
        onClick={() => setOpen((x) => !x)}
        className="w-full px-4 py-3 flex items-center justify-between hover:bg-gray-50 rounded-t-lg"
        data-testid="audit-log-toggle"
      >
        <div className="flex items-center gap-2">
          <History className="h-4 w-4 text-gray-500" />
          <span className="font-semibold text-sm">Änderungs-Historie</span>
          <span className="text-xs text-gray-400">{sorted.length} Einträge</span>
        </div>
        {open ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
      </button>
      {open && (
        <div className="border-t overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="bg-gray-50 text-gray-600">
              <tr>
                <th className="px-3 py-2 text-left font-medium">Wann</th>
                <th className="px-3 py-2 text-left font-medium">Wer</th>
                <th className="px-3 py-2 text-left font-medium">Position</th>
                <th className="px-3 py-2 text-left font-medium">Feld</th>
                <th className="px-3 py-2 text-left font-medium">Alt</th>
                <th className="px-3 py-2 text-left font-medium">Neu</th>
              </tr>
            </thead>
            <tbody>
              {sorted.map((e, i) => (
                <tr
                  key={i}
                  className="border-t hover:bg-gray-50"
                  data-testid={`audit-log-entry-${i}`}
                >
                  <td className="px-3 py-2 whitespace-nowrap text-gray-700">{formatDateTime(e.timestamp)}</td>
                  {/* `user_name` liefert der Server aus `user_id`; `user_email`
                      steht nur noch an alten Einträgen (AUDIT.md #35). */}
                  <td className="px-3 py-2 text-gray-700">{e.user_name || e.user_email || '-'}</td>
                  <td className="px-3 py-2 text-gray-700">
                    {e.position_number}
                    {e.article_name && <span className="text-gray-400"> · {e.article_name}</span>}
                  </td>
                  <td className="px-3 py-2 font-medium text-gray-900">{renderLabel(e)}</td>
                  <td className="px-3 py-2 text-red-600">{renderVal(e, 'old_value')}</td>
                  <td className="px-3 py-2 text-green-700">{renderVal(e, 'new_value')}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};

export default AuditLogCard;
