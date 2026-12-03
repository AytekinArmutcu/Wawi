import React, { useState, useEffect } from 'react';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { FileText, Download, Plus, Search, Edit2, Trash2, Eye, ShieldAlert, ShieldCheck } from 'lucide-react';
import apiClient from '../../utils/apiClient';

import { useConfirm } from '../../hooks/useConfirm';
import { openPdfInNewTab } from '../../utils/downloadFile';
const statusColors = {
  entwurf: 'bg-gray-100 text-gray-700',
  erstellt: 'bg-blue-100 text-blue-800',
  gedruckt: 'bg-green-100 text-green-800',
};

const DeliveryNoteTab = ({ toast }) => {
  const [notes, setNotes] = useState([]);
  const confirm = useConfirm();
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [editingId, setEditingId] = useState(null);
  const [confirmations, setConfirmations] = useState([]);
  const [companyData, setCompanyData] = useState(null);
  const [form, setForm] = useState({
    order_confirmation_id: '', confirmation_number: '', running_sheet_id: '',
    sender_name: '', sender_address: '', sender_zip: '', sender_city: '', sender_country: 'Deutschland',
    recipient_name: '', recipient_address: '', recipient_zip: '', recipient_city: '', recipient_country: 'Deutschland',
    is_anonymous: false, anonymous_sender_name: '', anonymous_sender_address: '', anonymous_sender_zip: '',
    anonymous_sender_city: '', anonymous_sender_country: '',
    customer_name: '', delivery_date: '', notes: '',
    items: [{ position_number: 1, article_name: '', variant_number: '', quantity: 0, unit: 'Stück', notes: '' }]
  });

  useEffect(() => { loadNotes(); loadCompanyData(); }, []);

  const loadNotes = async () => {
    setLoading(true);
    try {
      const res = await apiClient.get('/delivery-notes');
      setNotes(res.data || []);
    } catch { setNotes([]); }
    setLoading(false);
  };

  // Absender aus `/public/imprint` (Name und Anschrift), nicht aus den
  // Firmendaten: die verlangen „Einstellungen ansehen“ (seit 2026-10-12).
  const loadCompanyData = async () => {
    try {
      const res = await apiClient.get('/public/imprint');
      setCompanyData(res.data?.betreiber || null);
    } catch { /* ohne Firmendaten bleibt der Absender leer und lässt sich eintippen */ }
  };

  const loadConfirmations = async () => {
    try {
      const res = await apiClient.get('/order-confirmations');
      setConfirmations(res.data || []);
    } catch { setConfirmations([]); }
  };

  const getCompanySender = () => ({
    sender_name: companyData?.company_name || '',
    sender_address: companyData?.street || '',
    sender_zip: companyData?.postal_code || '',
    sender_city: companyData?.city || '',
    sender_country: companyData?.country || 'Deutschland',
  });

  const resetForm = () => {
    const sender = getCompanySender();
    setForm({
      order_confirmation_id: '', confirmation_number: '', running_sheet_id: '',
      ...sender,
      recipient_name: '', recipient_address: '', recipient_zip: '', recipient_city: '', recipient_country: 'Deutschland',
      is_anonymous: false, anonymous_sender_name: '', anonymous_sender_address: '', anonymous_sender_zip: '',
      anonymous_sender_city: '', anonymous_sender_country: '',
      customer_name: '', delivery_date: '', notes: '',
      items: [{ position_number: 1, article_name: '', variant_number: '', quantity: 0, unit: 'Stück', notes: '' }]
    });
    setEditingId(null);
  };

  const createFromConfirmation = async (conf) => {
    const sender = getCompanySender();
    let recipient = { recipient_name: conf.customer_name || '', recipient_address: '', recipient_zip: '', recipient_city: '', recipient_country: 'Deutschland' };
    if (conf.customer_id) {
      try {
        const custRes = await apiClient.get(`/customers/${conf.customer_id}`);
        const cust = custRes.data;
        if (cust) {
          // Priority: delivery_addresses[0] → billing_address → fallback
          const delAddr = (cust.delivery_addresses || [])[0];
          const billAddr = cust.billing_address;
          const addr = delAddr || billAddr;
          recipient = {
            recipient_name: (addr?.company) || (addr?.name) || cust.name || conf.customer_name || '',
            recipient_address: addr?.street || '',
            recipient_zip: addr?.postal_code || '',
            recipient_city: addr?.city || '',
            recipient_country: addr?.country || 'Deutschland',
          };
        }
      } catch { /* fallback to conf.customer_name */ }
    }
    setForm(prev => ({
      ...prev,
      ...sender,
      ...recipient,
      order_confirmation_id: conf.id,
      confirmation_number: conf.confirmation_number,
      customer_name: conf.customer_name,
      items: (conf.items || []).map((item, i) => ({
        position_number: item.position_number || i + 1,
        article_name: item.article_name || '',
        variant_number: item.variant_number || '',
        quantity: item.quantity || 0,
        unit: 'Stück',
        notes: ''
      }))
    }));
  };

  const saveNote = async () => {
    try {
      const payload = {
        ...form,
        delivery_date: form.delivery_date || null,
        items: form.items.filter(i => i.article_name || i.quantity > 0)
      };
      if (editingId) {
        await apiClient.put(`/delivery-notes/${editingId}`, payload);
        toast({ title: "Aktualisiert" });
      } else {
        await apiClient.post('/delivery-notes', payload);
        toast({ title: "Erstellt", description: "Lieferschein erstellt" });
      }
      loadNotes();
      setShowCreateModal(false);
      resetForm();
    } catch (e) {
      toast({ title: "Fehler", description: "Speichern fehlgeschlagen", variant: "destructive" });
    }
  };

  const editNote = (note) => {
    setForm({
      order_confirmation_id: note.order_confirmation_id || '',
      confirmation_number: note.confirmation_number || '',
      running_sheet_id: note.running_sheet_id || '',
      sender_name: note.sender_name || '',
      sender_address: note.sender_address || '',
      sender_zip: note.sender_zip || '',
      sender_city: note.sender_city || '',
      sender_country: note.sender_country || 'Deutschland',
      recipient_name: note.recipient_name || '',
      recipient_address: note.recipient_address || '',
      recipient_zip: note.recipient_zip || '',
      recipient_city: note.recipient_city || '',
      recipient_country: note.recipient_country || 'Deutschland',
      is_anonymous: note.is_anonymous || false,
      anonymous_sender_name: note.anonymous_sender_name || '',
      anonymous_sender_address: note.anonymous_sender_address || '',
      anonymous_sender_zip: note.anonymous_sender_zip || '',
      anonymous_sender_city: note.anonymous_sender_city || '',
      anonymous_sender_country: note.anonymous_sender_country || '',
      customer_name: note.customer_name || '',
      delivery_date: note.delivery_date ? note.delivery_date.split('T')[0] : '',
      notes: note.notes || '',
      items: note.items && note.items.length > 0 ? note.items :
        [{ position_number: 1, article_name: '', variant_number: '', quantity: 0, unit: 'Stück', notes: '' }]
    });
    setEditingId(note.id);
    setShowCreateModal(true);
  };

  const deleteNote = async (id) => {
    if (!(await confirm('Lieferschein wirklich löschen?'))) return;
    try {
      await apiClient.delete(`/delivery-notes/${id}`);
      toast({ title: "Gelöscht" });
      loadNotes();
    } catch { toast({ title: "Fehler", variant: "destructive" }); }
  };

  // Im neuen Tab anzeigen statt herunterladen (`openPdfInNewTab`).
  const downloadPdf = async (id) => {
    if (!(await openPdfInNewTab(`/delivery-notes/${id}/pdf`))) {
      toast({ title: "Fehler", description: "PDF konnte nicht geöffnet werden — bitte Popup-Blocker prüfen", variant: "destructive" });
      return;
    }
    // Der Endpunkt setzt den Lieferschein beim Abruf auf „gedruckt". Weil der
    // Abruf jetzt im anderen Tab läuft, wird die Liste kurz verzögert neu
    // geladen — sonst zeigte sie noch den alten Status.
    setTimeout(loadNotes, 1500);
  };

  const addItem = () => {
    setForm(prev => ({
      ...prev,
      items: [...prev.items, { position_number: prev.items.length + 1, article_name: '', variant_number: '', quantity: 0, unit: 'Stück', notes: '' }]
    }));
  };

  const updateItem = (index, field, value) => {
    setForm(prev => {
      const items = [...prev.items];
      items[index] = { ...items[index], [field]: value };
      return { ...prev, items };
    });
  };

  const removeItem = (index) => {
    setForm(prev => ({ ...prev, items: prev.items.filter((_, i) => i !== index) }));
  };

  const filtered = notes.filter(n => {
    if (!search) return true;
    const s = search.toLowerCase();
    return (n.delivery_note_number || '').toLowerCase().includes(s) ||
           (n.customer_name || '').toLowerCase().includes(s) ||
           (n.recipient_name || '').toLowerCase().includes(s) ||
           (n.confirmation_number || '').toLowerCase().includes(s);
  });

  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between gap-3">
        <div className="relative flex-1 max-w-sm">
          <Search className="absolute left-2.5 top-2 h-4 w-4 text-gray-400" />
          <Input className="pl-8 h-8 text-sm" placeholder="Suchen..." value={search} onChange={(e) => setSearch(e.target.value)} data-testid="delivery-note-search" />
        </div>
        <Button size="sm" className="h-8 bg-[#86154B] hover:bg-[#6e1140] text-xs" onClick={() => { resetForm(); loadConfirmations(); setShowCreateModal(true); }} data-testid="create-delivery-note-btn">
          <Plus className="h-3.5 w-3.5 mr-1" /> Neuer Lieferschein
        </Button>
      </div>

      {/* Table */}
      {loading ? (
        <div className="text-center py-8 text-gray-500">Laden...</div>
      ) : filtered.length === 0 ? (
        <div className="text-center py-12 text-gray-400">
          <FileText className="h-10 w-10 mx-auto mb-2 opacity-50" />
          <p className="text-sm">Keine Lieferscheine vorhanden</p>
        </div>
      ) : (
        <div className="border rounded-lg overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-gray-50">
              <tr>
                <th className="px-4 py-2 text-left text-xs font-medium text-gray-500">Nr.</th>
                <th className="px-4 py-2 text-left text-xs font-medium text-gray-500">Empfänger</th>
                <th className="px-4 py-2 text-left text-xs font-medium text-gray-500">AB-Nr.</th>
                <th className="px-4 py-2 text-center text-xs font-medium text-gray-500">Datum</th>
                <th className="px-4 py-2 text-center text-xs font-medium text-gray-500">Status</th>
                <th className="px-4 py-2 text-center text-xs font-medium text-gray-500">Anonym</th>
                <th className="px-4 py-2 text-right text-xs font-medium text-gray-500">Aktionen</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {filtered.map(note => (
                <tr key={note.id} className="hover:bg-gray-50">
                  <td className="px-4 py-2 font-mono font-medium">{note.delivery_note_number}</td>
                  <td className="px-4 py-2">
                    <div className="font-medium text-sm">{note.recipient_name || note.customer_name || '-'}</div>
                    {(note.recipient_address || note.recipient_zip || note.recipient_city) && (
                      <div className="text-xs text-gray-500">{[note.recipient_address, [note.recipient_zip, note.recipient_city].filter(Boolean).join(' ')].filter(Boolean).join(', ')}</div>
                    )}
                  </td>
                  <td className="px-4 py-2 text-xs text-gray-500">{note.confirmation_number || '-'}</td>
                  <td className="px-4 py-2 text-center text-xs">
                    {note.delivery_date ? new Date(note.delivery_date).toLocaleDateString('de-DE') : note.created_at ? new Date(note.created_at).toLocaleDateString('de-DE') : '-'}
                  </td>
                  <td className="px-4 py-2 text-center">
                    <span className={`text-xs px-2 py-0.5 rounded-full ${statusColors[note.status] || 'bg-gray-100'}`}>{note.status}</span>
                  </td>
                  <td className="px-4 py-2 text-center">
                    {note.is_anonymous ? (
                      <span className="inline-flex items-center gap-1 text-xs bg-red-100 text-red-700 px-2 py-0.5 rounded-full font-semibold" data-testid="anonymous-badge">
                        <ShieldAlert className="h-3 w-3" /> ANONYMISIERT
                      </span>
                    ) : (
                      <ShieldCheck className="h-4 w-4 text-gray-300 mx-auto" />
                    )}
                  </td>
                  <td className="px-4 py-2 text-right">
                    <div className="flex gap-1 justify-end">
                      <Button size="sm" variant="ghost" className="h-7 w-7 p-0" onClick={() => downloadPdf(note.id, note.delivery_note_number)} title="PDF">
                        <Download className="h-3.5 w-3.5" />
                      </Button>
                      <Button size="sm" variant="ghost" className="h-7 w-7 p-0" onClick={() => editNote(note)} title="Bearbeiten">
                        <Edit2 className="h-3.5 w-3.5" />
                      </Button>
                      <Button size="sm" variant="ghost" className="h-7 w-7 p-0 text-red-500" onClick={() => deleteNote(note.id)} title="Löschen">
                        <Trash2 className="h-3.5 w-3.5" />
                      </Button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Create/Edit Modal */}
      {showCreateModal && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
          <div className="bg-white rounded-lg w-full max-w-3xl max-h-[90vh] overflow-hidden flex flex-col">
            <div className="p-4 border-b flex justify-between items-center sticky top-0 bg-white z-10">
              <h3 className="font-semibold">{editingId ? 'Lieferschein bearbeiten' : 'Neuer Lieferschein'}</h3>
              <button onClick={() => { setShowCreateModal(false); resetForm(); }} className="text-gray-400 hover:text-gray-600">x</button>
            </div>
            <div className="flex-1 overflow-y-auto p-4 space-y-5">
              {/* From AB */}
              {!editingId && confirmations.length > 0 && (
                <div>
                  <label className="text-xs font-medium text-gray-500 mb-1 block">Aus Auftragsbestätigung übernehmen (optional)</label>
                  <select className="h-8 w-full border rounded px-2 text-sm" value={form.order_confirmation_id}
                    onChange={(e) => {
                      const conf = confirmations.find(c => c.id === e.target.value);
                      if (conf) createFromConfirmation(conf);
                    }}
                    data-testid="delivery-note-from-ab">
                    <option value="">Manuell erstellen</option>
                    {confirmations.map(c => (
                      <option key={c.id} value={c.id}>{c.confirmation_number} – {c.customer_name}</option>
                    ))}
                  </select>
                </div>
              )}

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="text-xs text-gray-500">Kunde</label>
                  <Input className="h-8 text-sm" value={form.customer_name} onChange={(e) => setForm({...form, customer_name: e.target.value})} />
                </div>
                <div>
                  <label className="text-xs text-gray-500">Lieferdatum</label>
                  <Input className="h-8 text-sm" type="date" value={form.delivery_date} onChange={(e) => setForm({...form, delivery_date: e.target.value})} />
                </div>
              </div>

              {/* Anonymization */}
              <div className={`border rounded-lg p-3 space-y-2 ${form.is_anonymous ? 'border-red-300 bg-red-50/50' : ''}`}>
                <div className="flex items-center gap-2">
                  <input type="checkbox" checked={form.is_anonymous} onChange={(e) => setForm({...form, is_anonymous: e.target.checked})} className="h-4 w-4 rounded" data-testid="anonymous-checkbox" />
                  <p className="text-xs font-semibold text-gray-600 flex items-center gap-1">
                    <ShieldAlert className="h-3.5 w-3.5" /> Lieferung anonymisieren
                  </p>
                  {form.is_anonymous && <span className="text-xs bg-red-100 text-red-700 px-2 py-0.5 rounded-full font-bold">ANONYMISIERT</span>}
                </div>
                {form.is_anonymous && (
                  <>
                    <p className="text-xs text-red-600">Absenderdaten auf dem Lieferschein werden durch die folgenden Alternativdaten ersetzt:</p>
                    <div className="grid grid-cols-2 gap-2">
                      <Input className="h-8 text-sm border-red-200" placeholder="Alternativer Absender" value={form.anonymous_sender_name} onChange={(e) => setForm({...form, anonymous_sender_name: e.target.value})} data-testid="anon-sender-name" />
                      <Input className="h-8 text-sm border-red-200" placeholder="Alternative Adresse" value={form.anonymous_sender_address} onChange={(e) => setForm({...form, anonymous_sender_address: e.target.value})} />
                    </div>
                    <div className="grid grid-cols-3 gap-2">
                      <Input className="h-8 text-sm border-red-200" placeholder="PLZ" value={form.anonymous_sender_zip} onChange={(e) => setForm({...form, anonymous_sender_zip: e.target.value})} />
                      <Input className="h-8 text-sm border-red-200" placeholder="Ort" value={form.anonymous_sender_city} onChange={(e) => setForm({...form, anonymous_sender_city: e.target.value})} />
                      <Input className="h-8 text-sm border-red-200" placeholder="Land" value={form.anonymous_sender_country} onChange={(e) => setForm({...form, anonymous_sender_country: e.target.value})} />
                    </div>
                  </>
                )}
              </div>

              {/* Sender - hidden when anonymous */}
              {!form.is_anonymous && (
                <div className="border rounded-lg p-3 space-y-2">
                  <p className="text-xs font-semibold text-gray-600">Absender</p>
                  <div className="grid grid-cols-2 gap-2">
                    <Input className="h-8 text-sm" placeholder="Firmenname" value={form.sender_name} onChange={(e) => setForm({...form, sender_name: e.target.value})} />
                    <Input className="h-8 text-sm" placeholder="Adresse" value={form.sender_address} onChange={(e) => setForm({...form, sender_address: e.target.value})} />
                  </div>
                  <div className="grid grid-cols-3 gap-2">
                    <Input className="h-8 text-sm" placeholder="PLZ" value={form.sender_zip} onChange={(e) => setForm({...form, sender_zip: e.target.value})} />
                    <Input className="h-8 text-sm" placeholder="Ort" value={form.sender_city} onChange={(e) => setForm({...form, sender_city: e.target.value})} />
                    <Input className="h-8 text-sm" placeholder="Land" value={form.sender_country} onChange={(e) => setForm({...form, sender_country: e.target.value})} />
                  </div>
                </div>
              )}

              {/* Recipient */}
              <div className="border rounded-lg p-3 space-y-2">
                <p className="text-xs font-semibold text-gray-600">Empfänger</p>
                <div className="grid grid-cols-2 gap-2">
                  <Input className="h-8 text-sm" placeholder="Name" value={form.recipient_name} onChange={(e) => setForm({...form, recipient_name: e.target.value})} />
                  <Input className="h-8 text-sm" placeholder="Adresse" value={form.recipient_address} onChange={(e) => setForm({...form, recipient_address: e.target.value})} />
                </div>
                <div className="grid grid-cols-3 gap-2">
                  <Input className="h-8 text-sm" placeholder="PLZ" value={form.recipient_zip} onChange={(e) => setForm({...form, recipient_zip: e.target.value})} />
                  <Input className="h-8 text-sm" placeholder="Ort" value={form.recipient_city} onChange={(e) => setForm({...form, recipient_city: e.target.value})} />
                  <Input className="h-8 text-sm" placeholder="Land" value={form.recipient_country} onChange={(e) => setForm({...form, recipient_country: e.target.value})} />
                </div>
              </div>

              {/* Items */}
              <div>
                <p className="text-xs font-semibold text-gray-600 mb-2">Positionen</p>
                <div className="space-y-2">
                  {form.items.map((item, i) => (
                    <div key={i} className="flex gap-2 items-end">
                      <div className="w-10 text-center text-xs text-gray-400 pt-5">{i + 1}</div>
                      <div className="flex-1">
                        {i === 0 && <label className="text-xs text-gray-400">Produkt</label>}
                        <Input className="h-8 text-sm" value={item.article_name} onChange={(e) => updateItem(i, 'article_name', e.target.value)} placeholder="Produktname" />
                      </div>
                      <div className="w-32">
                        {i === 0 && <label className="text-xs text-gray-400">Artikel</label>}
                        <Input className="h-8 text-sm" value={item.variant_number} onChange={(e) => updateItem(i, 'variant_number', e.target.value)} placeholder="Artikel" />
                      </div>
                      <div className="w-20">
                        {i === 0 && <label className="text-xs text-gray-400">Menge</label>}
                        <Input className="h-8 text-sm" type="number" value={item.quantity} onChange={(e) => updateItem(i, 'quantity', parseInt(e.target.value) || 0)} />
                      </div>
                      <div className="w-20">
                        {i === 0 && <label className="text-xs text-gray-400">Einheit</label>}
                        <Input className="h-8 text-sm" value={item.unit} onChange={(e) => updateItem(i, 'unit', e.target.value)} />
                      </div>
                      {form.items.length > 1 && (
                        <button onClick={() => removeItem(i)} className="h-8 w-8 flex items-center justify-center text-red-400 hover:text-red-600">x</button>
                      )}
                    </div>
                  ))}
                </div>
              </div>

              <div>
                <label className="text-xs text-gray-500">Notizen</label>
                <textarea className="w-full border rounded px-3 py-2 text-sm h-16 resize-none" value={form.notes} onChange={(e) => setForm({...form, notes: e.target.value})} placeholder="Optionale Notizen..." />
              </div>
            </div>
            <div className="p-4 border-t flex justify-end gap-2">
              <Button variant="ghost" onClick={() => { setShowCreateModal(false); resetForm(); }}>Abbrechen</Button>
              <Button onClick={saveNote} className="bg-[#86154B] hover:bg-[#6e1140]" data-testid="save-delivery-note-btn">
                {editingId ? 'Speichern' : 'Lieferschein erstellen'}
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default DeliveryNoteTab;
