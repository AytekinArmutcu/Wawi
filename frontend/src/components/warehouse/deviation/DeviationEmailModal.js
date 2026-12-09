import React, { useEffect, useRef, useState } from 'react';
import { sanitizeMailPreview } from '../../../utils/mailPreview';
import { Mail } from 'lucide-react';
import { Input } from '../../ui/input';
import { Button } from '../../ui/button';
import { useToast } from '../../../hooks/use-toast';

/**
 * DeviationEmailModal – wiederverwendbarer Editor für die Abweichungs-Mail.
 *
 * Props:
 *   item: {
 *     order_id, item_index,
 *     order_number, article_name, article_id,
 *     dimensions,
 *     expected_quantity, delivered_quantity,   // Soll & Ist
 *     customer_email, customer_name,
 *     tolerance: { status: 'over'|'under'|'ok' }
 *   }
 *   apiClient, onClose, onSuccess (item)
 */
const DeviationEmailModal = ({ item, apiClient, onClose, onSuccess }) => {
  const { toast } = useToast();
  const [loading, setLoading] = useState(true);
  const [lang, setLang] = useState('de');
  const [tab, setTab] = useState('edit');
  const [to, setTo] = useState(item?.customer_email || '');
  const [subject, setSubject] = useState('');
  const [intro, setIntro] = useState('');
  const [rows, setRows] = useState([]);
  const [closing, setClosing] = useState('');
  const [signOff, setSignOff] = useState('');
  const [company, setCompany] = useState('');
  const itemRef = useRef(item);

  useEffect(() => { itemRef.current = item; }, [item]);

  const loadPreview = async (language) => {
    setLoading(true);
    try {
      const it = itemRef.current;
      const res = await apiClient.post('/warehouse/incoming/deviation-email-preview', {
        customer_name: it.customer_name,
        order_number: it.order_number,
        article_name: it.article_name,
        article_id: it.article_id,
        dimensions: it.dimensions,
        expected_quantity: it.expected_quantity,
        delivered_quantity: it.delivered_quantity,
        deviation_type: it.tolerance?.status || 'over',
        language,
      });
      setSubject(res.data.subject);
      setIntro(res.data.intro_text);
      setRows(res.data.table_rows);
      setClosing(res.data.closing_text);
      setSignOff(res.data.sign_off);
      setCompany(res.data.company_name);
    } catch {
      toast({ title: 'Fehler beim Laden', variant: 'destructive' });
    } finally {
      setLoading(false);
    }
  };

  // eslint-disable-next-line
  useEffect(() => { loadPreview(lang); }, []);

  const onLangChange = (l) => { setLang(l); loadPreview(l); };

  // Nur Textteile - das HTML baut der Server (AUDIT.md #73). Vorher baute
  // dieser Dialog es selbst; der Server escaped den Rumpf aber vollständig,
  // und beim Kunden kam sichtbarer Quelltext an, während die Vorschau hier
  // das gerenderte HTML zeigte.
  const parts = () => ({
    intro_text: intro,
    table_rows: rows,
    closing_text: closing,
    sign_off: signOff,
    company_name: company,
  });

  // Die Vorschau kommt vom selben Server-Code wie die Mail, damit sie nie
  // wieder etwas anderes zeigt als das, was verschickt wird.
  const [previewHtml, setPreviewHtml] = useState('');
  const showPreview = async () => {
    setTab('preview');
    setPreviewHtml('');
    try {
      const res = await apiClient.post('/warehouse/incoming/deviation-email-render', parts());
      setPreviewHtml(res.data.html);
    } catch (err) {
      toast({ title: 'Vorschau fehlgeschlagen', description: err?.response?.data?.detail, variant: 'destructive' });
    }
  };

  const send = async () => {
    try {
      const it = itemRef.current;
      await apiClient.post('/warehouse/incoming/send-deviation-email', {
        to_email: to,
        subject,
        ...parts(),
        order_id: it?.order_id,
        item_index: it?.item_index,
      });
      toast({ title: 'E-Mail gesendet', description: `An ${to}` });
      onSuccess?.(it);
      onClose();
    } catch (err) {
      toast({ title: 'Fehler', description: err?.response?.data?.detail || 'E-Mail konnte nicht gesendet werden', variant: 'destructive' });
    }
  };

  return (
    <div className="fixed inset-0 bg-black/40 z-50 flex items-center justify-center p-4">
      <div className="bg-white rounded-lg shadow-xl versand-dialog w-full max-h-[90vh] flex flex-col" data-testid="deviation-email-modal">
        <div className="px-5 py-4 border-b flex items-center justify-between">
          <div>
            <h3 className="font-semibold">Abweichungs-E-Mail</h3>
            <p className="text-xs text-gray-500 mt-0.5">{item.order_number} – {item.article_name}</p>
          </div>
          <select
            className="h-8 rounded-md border border-gray-200 bg-white px-2 text-sm"
            value={lang} onChange={(e) => onLangChange(e.target.value)}
            data-testid="deviation-email-lang"
          >
            <option value="de">Deutsch</option>
            <option value="en">English</option>
            <option value="tr">Türkçe</option>
          </select>
        </div>
        {loading ? (
          <div className="px-5 py-12 text-center text-gray-400">Laden...</div>
        ) : (
          <div className="flex-1 overflow-y-auto">
            <div className="px-5 pt-4 pb-2 grid grid-cols-2 gap-3">
              <div>
                <label className="text-xs font-medium text-gray-500 block mb-1">An</label>
                <Input value={to} onChange={(e) => setTo(e.target.value)} placeholder="kunde@beispiel.de" data-testid="deviation-email-to" />
              </div>
              <div>
                <label className="text-xs font-medium text-gray-500 block mb-1">Betreff</label>
                <Input value={subject} onChange={(e) => setSubject(e.target.value)} data-testid="deviation-email-subject" />
              </div>
            </div>
            <div className="px-5 pb-4">
              <div className="border rounded-lg overflow-hidden">
                <div className="flex border-b bg-gray-50">
                  <button className={`px-4 py-2 text-xs font-medium ${tab === 'edit' ? 'bg-white border-b-2 border-gray-900 text-gray-900' : 'text-gray-500'}`} onClick={() => setTab('edit')}>Bearbeiten</button>
                  <button className={`px-4 py-2 text-xs font-medium ${tab === 'preview' ? 'bg-white border-b-2 border-gray-900 text-gray-900' : 'text-gray-500'}`} onClick={showPreview}>Vorschau</button>
                </div>
                {tab === 'edit' ? (
                  <div className="p-4 space-y-4">
                    <div>
                      <label className="text-xs font-medium text-gray-500 block mb-1">Text über der Tabelle</label>
                      <textarea className="w-full border rounded-md p-2 text-sm min-h-[60px] resize-y" value={intro} onChange={(e) => setIntro(e.target.value)} />
                    </div>
                    <div>
                      <label className="text-xs font-medium text-gray-500 block mb-2">Tabelle</label>
                      <div className="border rounded-md divide-y">
                        {rows.map((row, i) => (
                          <div key={`row-${i}`} className="flex items-center gap-2 px-3 py-1.5">
                            <Input className="flex-1 h-8 text-sm font-medium" value={row.label}
                              onChange={(e) => { const u = [...rows]; u[i] = { ...u[i], label: e.target.value }; setRows(u); }} />
                            <Input className="flex-1 h-8 text-sm" value={row.value}
                              onChange={(e) => { const u = [...rows]; u[i] = { ...u[i], value: e.target.value }; setRows(u); }} />
                          </div>
                        ))}
                      </div>
                    </div>
                    <div>
                      <label className="text-xs font-medium text-gray-500 block mb-1">Text unter der Tabelle</label>
                      <textarea className="w-full border rounded-md p-2 text-sm min-h-[60px] resize-y" value={closing} onChange={(e) => setClosing(e.target.value)} />
                    </div>
                    <div className="flex gap-3">
                      <div className="flex-1">
                        <label className="text-xs font-medium text-gray-500 block mb-1">Grußformel</label>
                        <Input value={signOff} onChange={(e) => setSignOff(e.target.value)} />
                      </div>
                      <div className="flex-1">
                        <label className="text-xs font-medium text-gray-500 block mb-1">Firma</label>
                        <Input value={company} onChange={(e) => setCompany(e.target.value)} />
                      </div>
                    </div>
                  </div>
                ) : (
                  <div className="p-4 text-sm bg-white min-h-[280px]" data-testid="deviation-email-preview" dangerouslySetInnerHTML={{ __html: sanitizeMailPreview(previewHtml) }} />
                )}
              </div>
            </div>
          </div>
        )}
        <div className="px-5 py-3 border-t flex justify-end gap-2">
          <Button variant="ghost" onClick={onClose}>Abbrechen</Button>
          <Button onClick={send} disabled={!to || loading} data-testid="deviation-email-send">
            <Mail className="h-4 w-4 mr-1.5" />Senden
          </Button>
        </div>
      </div>
    </div>
  );
};

export default DeviationEmailModal;
