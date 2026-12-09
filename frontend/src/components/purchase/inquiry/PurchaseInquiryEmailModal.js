import React, { useState, useCallback, useMemo } from 'react';
import { sanitizeMailPreview } from '../../../utils/mailPreview';
import { Button } from '../../ui/button';
import { Input } from '../../ui/input';
import { Mail, Plus, X, ChevronDown, ChevronRight } from 'lucide-react';
import { useToast } from '../../../hooks/use-toast';
import EmailPreviewPanel from '../../shared/EmailPreviewPanel';
import PrintDataSelector from '../../shared/PrintDataSelector';
import SearchField from '../../shared/SearchField';
import { preselectedFileIds, usePrintFiles } from '../../shared/usePrintFiles';

/**
 * Alle im Stamm hinterlegten Adressen eines Lieferanten.
 *
 * Ein Lieferant hat oft getrennte Postfächer — Anfragen, Bestellungen und
 * eigens eines für die Druckdatenbearbeitung — plus Kontaktpersonen. Früher bot
 * der Dialog nur `email_inquiries` an; jede weitere musste man eintippen und
 * verlor dabei die Lieferantenzuordnung (und damit die richtige Vorauswahl der
 * Druckdaten).
 */
const supplierEmailOptions = (supplier) => {
  const options = [];
  const add = (email, role) => {
    if (email && !options.some(o => o.email === email)) options.push({ email, role });
  };
  add(supplier?.email_inquiries, 'Anfragen');
  add(supplier?.email_orders, 'Bestellungen');
  add(supplier?.email_print_data, 'Druckdaten');
  for (const contact of supplier?.contacts || []) {
    const name = [contact.first_name, contact.last_name].filter(Boolean).join(' ').trim();
    add(contact.email, name ? `Kontakt: ${name}` : 'Kontakt');
  }
  return options;
};

/**
 * Empfänger zu Mails bündeln — **je Lieferant eine**.
 *
 * Seit 2026-09-17 gehen mehrere Postfächer desselben Hauses in einer einzigen
 * Mail raus und sehen einander. Vorher bekam jede Adresse ihre eigene, und der
 * Einkauf und die Druckdatenabteilung desselben Lieferanten wussten nichts
 * voneinander.
 *
 * **Über Lieferanten hinweg wird niemals gebündelt.** Dieser Dialog bietet
 * bewusst alle Lieferanten an (CLAUDE.md §5.9) — eine gemeinsame Mail zeigte
 * Lieferant A, dass dieselbe Anfrage beim Wettbewerber liegt. Das ist der
 * eigentliche Grund für diese Funktion.
 *
 * Frei eingetippte Adressen haben keine Zuordnung und bekommen je eine eigene
 * Mail: zu welchem Haus sie gehören, ist nicht bekannt, und Raten wäre hier
 * genau der Fehler, den die Funktion verhindern soll.
 *
 * @returns {{supplierId: string|null, emails: string[]}[]} Reihenfolge der
 *   ersten Nennung, damit die Anzeige nicht springt.
 */
export const groupRecipientsBySupplier = (emails, supplierMap = {}) => {
  const gruppen = [];
  const index = new Map();
  for (const email of emails) {
    const supplierId = supplierMap[email] || null;
    if (supplierId === null) {
      gruppen.push({ supplierId: null, emails: [email] });
      continue;
    }
    if (!index.has(supplierId)) {
      index.set(supplierId, gruppen.length);
      gruppen.push({ supplierId, emails: [] });
    }
    gruppen[index.get(supplierId)].emails.push(email);
  }
  return gruppen;
};

/*
 * Anrede, Einleitung, Schluss, Gruß und Signatur der Mail stehen seit
 * 2026-10-13 fest im Backend (`email_service.LIEFERANTENMAIL`, CLAUDE.md
 * §5.9c) — die Anrede richtet sich je Mail nach deren Empfängern. Vorher
 * schickte dieser Dialog Einleitung und Schluss als bearbeitbaren
 * `custom_text`; geblieben ist der Freitext (`message`), ein Absatz nach der
 * Positionsliste.
 */
const PurchaseInquiryEmailModal = ({ apiClient, inquiryId, suppliers, purchaseInquiry, salesInquiry, onClose }) => {
  const { toast } = useToast();

  const [emailPreview, setEmailPreview] = useState('');
  const [emailMessage, setEmailMessage] = useState('');
  const [recipientEmails, setRecipientEmails] = useState([]);
  const [customEmail, setCustomEmail] = useState('');
  const [emailLanguage, setEmailLanguage] = useState('de');
  const [sendingEmail, setSendingEmail] = useState(false);
  const [emailAttachments, setEmailAttachments] = useState([]);
  const [selectedAttachments, setSelectedAttachments] = useState([]);
  const [customFileAttachment, setCustomFileAttachment] = useState(null);
  const [emailSupplierMap, setEmailSupplierMap] = useState({});
  const [supplierSearch, setSupplierSearch] = useState('');
  const [initialized, setInitialized] = useState(false);

  // Position & RPT selection state
  // { itemId: { selected: true, rptSelections: { 0: true, 1: false, ... } } }
  const [itemSelections, setItemSelections] = useState({});
  const [positionSectionExpanded, setPositionSectionExpanded] = useState(true);

  // Druckdaten je Empfänger: { email: [file_id, ...] }.
  // Getrennt, weil dieselbe Anfrage an mehrere Lieferanten geht und jeder nur
  // seine eigenen Druckdaten bekommen soll.
  const printFiles = usePrintFiles(apiClient, 'purchase_inquiry', inquiryId, { defaultSelected: false });
  const [filesByRecipient, setFilesByRecipient] = useState({});

  // Ein neuer Empfänger startet mit allem, was ihm zusteht — die Einkaufsanfrage
  // hat ihre Druckdaten schon immer mitgeschickt, das bleibt die Vorbelegung.
  // Entfernte Empfänger fliegen wieder raus, sonst würde eine alte Auswahl
  // wiederbelebt, wenn dieselbe Adresse erneut hinzugefügt wird.
  React.useEffect(() => {
    if (printFiles.loading) return;
    setFilesByRecipient(prev => {
      const next = {};
      let changed = false;
      for (const email of recipientEmails) {
        if (prev[email] !== undefined) {
          next[email] = prev[email];
        } else {
          next[email] = preselectedFileIds(printFiles.files, emailSupplierMap[email] || null);
          changed = true;
        }
      }
      if (!changed && Object.keys(prev).length === Object.keys(next).length) return prev;
      return next;
    });
  }, [recipientEmails, emailSupplierMap, printFiles.files, printFiles.loading]);

  const toggleFileForRecipient = (email, fileId) => {
    setFilesByRecipient(prev => {
      const current = prev[email] || [];
      return {
        ...prev,
        [email]: current.includes(fileId) ? current.filter(id => id !== fileId) : [...current, fileId],
      };
    });
  };

  const setAllFilesForRecipient = (email, on, ids) => {
    setFilesByRecipient(prev => ({ ...prev, [email]: on ? ids : [] }));
  };

  const totalSelectedFiles = Object.values(filesByRecipient).reduce((sum, ids) => sum + ids.length, 0);

  // Vereinigungsmenge der Druckdaten: in einer gemeinsamen Mail kann es nur
  // **eine** Auswahl geben. Wer eine Datei für eines der Postfächer angehakt
  // hat, will sie beim Lieferanten haben.
  const dateienDerGruppe = (emails) => [...new Set(emails.flatMap(e => filesByRecipient[e] || []))];

  // RPT-Angaben einer Position: die eigene Kopie der Einkaufsanfrage (dort
  // steht ein geänderter Preis, seit 2026-11-26, §5.5g), ohne sie die der
  // Verkaufsanfrage – dieselbe Regel und Reihenfolge wie der Server, sonst
  // träfe die Auswahl je Index eine andere Angabe.
  const getItemRptInfos = useCallback((piItem) => {
    if (piItem?.rpt_infos?.length) return piItem.rpt_infos;
    if (!salesInquiry?.items) return [];
    const siItem = salesInquiry.items.find(si =>
      (piItem.variant_id && piItem.variant_id === si.variant_id) ||
      (!piItem.variant_id && piItem.article_id && piItem.article_id === si.article_id)
    );
    return siItem?.rpt_infos || [];
  }, [salesInquiry]);

  // Build selection payload for backend
  const getSelectionPayload = useCallback((selections) => {
    const selectedItemIds = [];
    const rptSelectionsMap = {};
    for (const [itemId, sel] of Object.entries(selections)) {
      if (!sel.selected) continue;
      selectedItemIds.push(itemId);
      const selectedRptIndices = [];
      for (const [idx, checked] of Object.entries(sel.rptSelections || {})) {
        if (checked) selectedRptIndices.push(parseInt(idx));
      }
      rptSelectionsMap[itemId] = selectedRptIndices;
    }
    return { selected_item_ids: selectedItemIds, rpt_selections: rptSelectionsMap };
  }, []);

  // Update preview from backend
  const updatePreview = useCallback(async (lang, selections) => {
    try {
      const { selected_item_ids, rpt_selections } = getSelectionPayload(selections);
      const response = await apiClient.post(`/purchase-inquiries/${inquiryId}/email-preview`, {
        language: lang,
        selected_item_ids,
        rpt_selections
      });
      setEmailPreview(response.data.positions_html || response.data.html);
    } catch (error) {
      console.error('Error updating preview:', error);
    }
  }, [apiClient, inquiryId, getSelectionPayload]);

  // Load on mount
  React.useEffect(() => {
    if (initialized) return;
    setInitialized(true);
    (async () => {
      try {
        // Initialize item selections
        const items = purchaseInquiry?.items || [];
        const initial = {};
        items.forEach(item => {
          const rptInfos = getItemRptInfos(item);
          const rptSel = {};
          rptInfos.forEach((_, idx) => { rptSel[idx] = true; });
          initial[item.id] = { selected: true, rptSelections: rptSel };
        });
        setItemSelections(initial);

        // Load preview with all items selected
        const { selected_item_ids, rpt_selections } = getSelectionPayload(initial);
        const response = await apiClient.post(`/purchase-inquiries/${inquiryId}/email-preview`, {
          language: 'de',
          selected_item_ids,
          rpt_selections
        });
        setEmailPreview(response.data.positions_html || response.data.html);
        try { const r = await apiClient.get('/email-attachments/list'); setEmailAttachments(r.data); } catch { setEmailAttachments([]); }
      } catch (error) {
        toast({ title: "Fehler", description: "E-Mail-Vorschau konnte nicht geladen werden", variant: "destructive" });
      }
    })();
  }, [initialized, apiClient, inquiryId, toast, purchaseInquiry, getItemRptInfos, getSelectionPayload]);

  const changeLanguage = async (lang) => {
    setEmailLanguage(lang);
    await updatePreview(lang, itemSelections);
  };

  const toggleItemSelection = async (itemId) => {
    const updated = { ...itemSelections, [itemId]: { ...itemSelections[itemId], selected: !itemSelections[itemId]?.selected } };
    setItemSelections(updated);
    await updatePreview(emailLanguage, updated);
  };

  const toggleRptSelection = async (itemId, rptIdx) => {
    const itemSel = { ...itemSelections[itemId] };
    itemSel.rptSelections = { ...itemSel.rptSelections, [rptIdx]: !itemSel.rptSelections[rptIdx] };
    const updated = { ...itemSelections, [itemId]: itemSel };
    setItemSelections(updated);
    await updatePreview(emailLanguage, updated);
  };

  const selectAllPositions = async () => {
    const updated = { ...itemSelections };
    for (const itemId of Object.keys(updated)) {
      updated[itemId] = { ...updated[itemId], selected: true };
    }
    setItemSelections(updated);
    await updatePreview(emailLanguage, updated);
  };

  const deselectAllPositions = async () => {
    const updated = { ...itemSelections };
    for (const itemId of Object.keys(updated)) {
      updated[itemId] = { ...updated[itemId], selected: false };
    }
    setItemSelections(updated);
    await updatePreview(emailLanguage, updated);
  };

  const addSupplierEmail = (supplier, email) => {
    const address = email || supplier.email_inquiries;
    if (address && !recipientEmails.includes(address)) {
      setRecipientEmails([...recipientEmails, address]);
      setEmailSupplierMap(prev => ({ ...prev, [address]: supplier.id }));
    }
  };

  const addCustomEmail = () => {
    if (customEmail && !recipientEmails.includes(customEmail)) {
      if (/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(customEmail)) {
        setRecipientEmails([...recipientEmails, customEmail]);
        setCustomEmail('');
      } else {
        toast({ title: "Fehler", description: "Bitte gültige E-Mail-Adresse eingeben", variant: "destructive" });
      }
    }
  };

  const removeEmail = (emailToRemove) => {
    setRecipientEmails(recipientEmails.filter(e => e !== emailToRemove));
    setEmailSupplierMap(prev => { const next = { ...prev }; delete next[emailToRemove]; return next; });
  };

  const handleFileAttachment = (e) => {
    const file = e.target.files?.[0];
    if (!file) { setCustomFileAttachment(null); return; }
    const reader = new FileReader();
    reader.onload = () => { setCustomFileAttachment({ filename: file.name, content: reader.result.split(',')[1] }); };
    reader.readAsDataURL(file);
  };

  const sendEmail = async () => {
    if (recipientEmails.length === 0) { toast({ title: "Fehler", description: "Bitte mindestens eine E-Mail-Adresse hinzufügen", variant: "destructive" }); return; }
    setSendingEmail(true);
    try {
      const { selected_item_ids, rpt_selections } = getSelectionPayload(itemSelections);
      const gruppen = groupRecipientsBySupplier(recipientEmails, emailSupplierMap);
      const results = await Promise.allSettled(
        gruppen.map(({ supplierId, emails }) => {
          const dateien = dateienDerGruppe(emails);
          return apiClient.post(`/purchase-inquiries/${inquiryId}/send-email`, {
            recipient_emails: emails, language: emailLanguage, message: emailMessage,
            selected_file_ids: dateien,
            attachment_ids: selectedAttachments,
            filter_supplier_id: supplierId, custom_attachment: customFileAttachment,
            selected_item_ids, rpt_selections
          });
        })
      );
      const successCount = results
        .map((r, i) => (r.status === 'fulfilled' ? gruppen[i].emails.length : 0))
        .reduce((a, b) => a + b, 0);
      const failCount = results
        .map((r, i) => (r.status === 'rejected' ? gruppen[i].emails.length : 0))
        .reduce((a, b) => a + b, 0);
      const extras = [];
      if (totalSelectedFiles > 0) extras.push(`${totalSelectedFiles} Druckdatei(en)`);
      if (selectedAttachments.length > 0) extras.push(`${selectedAttachments.length} zusätzliche Anlage(n)`);
      const attachmentText = extras.length > 0 ? ` mit ${extras.join(' und ')}` : '';
      if (successCount > 0) {
        // Zahl der **Mails** mitnennen: sie kann kleiner sein als die der
        // Empfänger, und genau das ist der Sinn der Gruppierung.
        const mails = results.filter(r => r.status === 'fulfilled').length;
        const mailText = mails === 1 ? 'in einer E-Mail' : `in ${mails} E-Mails`;
        toast({ title: "Erfolg", description: `An ${successCount} Empfänger ${mailText} gesendet${attachmentText}${failCount > 0 ? ` (${failCount} fehlgeschlagen)` : ''}` });
        setRecipientEmails([]); setCustomEmail('');
      }
      if (failCount > 0 && successCount === 0) {
        // Der Grund steht seit AUDIT.md #16 im Fehlerobjekt (502/503 statt
        // eines stillen 200) und gehoert dem Nutzer gesagt — "Key fehlt" und
        // "Adresse abgelehnt" verlangen ganz verschiedene Reaktionen.
        const grund = results.find(r => r.status === 'rejected')?.reason?.response?.data?.detail;
        toast({ title: "Fehler", description: grund || "E-Mails konnten nicht gesendet werden", variant: "destructive" });
      }
      setSelectedAttachments([]);
    } catch (error) {
      toast({ title: "Fehler", description: error.response?.data?.detail || "E-Mail konnte nicht gesendet werden", variant: "destructive" });
    } finally { setSendingEmail(false); }
  };

  const items = purchaseInquiry?.items || [];
  const selectedCount = Object.values(itemSelections).filter(s => s.selected).length;

  // Die Vorschau zeigt die **erste** Mail: je Lieferant geht eine eigene, und
  // die Anrede richtet sich nach deren Empfängern (CLAUDE.md §5.9b, §5.9c).
  // Gerendert wird mit denselben Angaben wie beim Versand dieser Mail.
  const vorschauGruppen = groupRecipientsBySupplier(recipientEmails, emailSupplierMap);
  const ersteMail = vorschauGruppen[0] || null;
  const vorschauPayload = {
    language: emailLanguage,
    message: emailMessage,
    ...getSelectionPayload(itemSelections),
    recipient_emails: ersteMail ? ersteMail.emails : [],
    filter_supplier_id: ersteMail ? ersteMail.supplierId : null,
    ...(ersteMail ? { selected_file_ids: dateienDerGruppe(ersteMail.emails) } : {}),
  };

  // Lieferanten mit mindestens einer hinterlegten Adresse — nur die lassen sich
  // überhaupt auswählen und bilden die Bezugsgröße der Trefferanzeige.
  const selectableSuppliers = useMemo(
    () => (suppliers || [])
      .map(supplier => ({ supplier, options: supplierEmailOptions(supplier) }))
      .filter(entry => entry.options.length > 0),
    [suppliers],
  );
  const selectableSupplierCount = selectableSuppliers.length;

  /* Suche über Lieferantenname, Adresse und Postfach-Bezeichnung. Trifft der
     Name, bleiben alle Postfächer des Lieferanten stehen — sonst müsste man
     erst den Namen und dann nochmal die Adresse suchen. */
  const filteredSuppliers = useMemo(() => {
    const needle = supplierSearch.trim().toLowerCase();
    if (!needle) return selectableSuppliers;
    return selectableSuppliers
      .map(({ supplier, options }) => {
        if ((supplier.name || '').toLowerCase().includes(needle)) return { supplier, options };
        const hits = options.filter(opt =>
          opt.email.toLowerCase().includes(needle) || opt.role.toLowerCase().includes(needle));
        return hits.length > 0 ? { supplier, options: hits } : null;
      })
      .filter(Boolean);
  }, [selectableSuppliers, supplierSearch]);

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="modal versand-dialog" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <h3 className="modal-title flex items-center gap-2"><Mail className="h-5 w-5" />Anfrage per E-Mail versenden</h3>
        </div>
        <div className="modal-body max-h-[70vh] overflow-y-auto space-y-4">
          {/* Supplier Selection */}
          <div>
            <label className="form-label">Lieferant auswählen (Mehrfachauswahl)</label>
            <SearchField
              className="mb-2"
              value={supplierSearch}
              onChange={setSupplierSearch}
              placeholder="Lieferant, E-Mail oder Postfach suchen..."
              resultCount={filteredSuppliers.length}
              totalCount={selectableSupplierCount}
              entityLabel="Lieferanten"
              emptyText="Kein Lieferant gefunden"
              testId="supplier-search"
            />
            <select
              className="form-input w-full"
              value=""
              onChange={(e) => {
                // Wert ist "<supplierId>|<email>", weil ein Lieferant mehrere
                // Postfächer haben kann (Anfragen, Bestellungen, Druckdaten, Kontakte).
                const [supplierId, email] = e.target.value.split('|');
                const s = suppliers.find(x => x.id === supplierId);
                if (s) addSupplierEmail(s, email);
              }}
              data-testid="supplier-email-select"
            >
              <option value="">-- Lieferant auswählen --</option>
              {filteredSuppliers.map(({ supplier: s, options }) => {
                const posCount = purchaseInquiry?.items?.filter(it => it.supplier_id === s.id).length || 0;
                return (
                  <optgroup key={s.id} label={`${s.name}${posCount > 0 ? ` (${posCount} Pos.)` : ''}`}>
                    {options.map(opt => (
                      <option
                        key={opt.email}
                        value={`${s.id}|${opt.email}`}
                        disabled={recipientEmails.includes(opt.email)}
                      >
                        {opt.email} – {opt.role}{recipientEmails.includes(opt.email) ? ' ✓' : ''}
                      </option>
                    ))}
                  </optgroup>
                );
              })}
            </select>
          </div>

          {/* Custom Email */}
          <div>
            <label className="form-label">Eigene E-Mail-Adresse hinzufügen</label>
            <div className="flex gap-2">
              <Input type="email" value={customEmail} onChange={(e) => setCustomEmail(e.target.value)} placeholder="beispiel@email.de" onKeyPress={(e) => e.key === 'Enter' && addCustomEmail()} data-testid="custom-email-input" />
              <Button variant="outline" onClick={addCustomEmail} data-testid="add-email-btn"><Plus className="h-4 w-4" /></Button>
            </div>
          </div>

          {/* Selected Recipients */}
          <div>
            <label className="form-label">Ausgewählte Empfänger ({recipientEmails.length})</label>
            {recipientEmails.length > 0 ? (
              <div className="flex flex-wrap gap-2 p-3 bg-gray-50 rounded-lg border">
                {recipientEmails.map(email => {
                  const suppId = emailSupplierMap[email];
                  const supplier = suppId ? suppliers.find(s => s.id === suppId) : null;
                  const posCount = supplier ? purchaseInquiry?.items?.filter(it => it.supplier_id === suppId).length : null;
                  return (
                    <span key={email} className="px-3 py-1.5 bg-[#86154B]/10 text-[#86154B] rounded-full text-sm flex items-center gap-2">
                      {/* Adresse immer mit anzeigen: ein Lieferant kann mit
                          mehreren Postfächern in der Liste stehen. */}
                      {supplier ? `${supplier.name} · ${email}` : email}
                      {posCount != null && <span className="text-xs opacity-70">({posCount} Pos.)</span>}
                      <button onClick={() => removeEmail(email)} className="hover:text-red-600"><X className="h-3.5 w-3.5" /></button>
                    </span>
                  );
                })}
              </div>
            ) : (
              <div className="p-3 bg-gray-50 rounded-lg border text-gray-500 text-sm">Keine Empfänger ausgewählt.</div>
            )}
          </div>

          {/* Language & Custom File */}
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="form-label">Sprache</label>
              <select className="form-input w-full" value={emailLanguage} onChange={(e) => changeLanguage(e.target.value)} data-testid="email-language-select">
                <option value="de">Deutsch</option><option value="en">English</option><option value="tr">Türkçe</option>
              </select>
            </div>
            <div>
              <label className="form-label">Individueller Anhang</label>
              <input type="file" onChange={handleFileAttachment} className="block w-full text-sm text-gray-500 file:mr-2 file:py-1.5 file:px-3 file:rounded file:border-0 file:text-sm file:font-medium file:bg-blue-50 file:text-blue-700 hover:file:bg-blue-100" data-testid="email-custom-file" />
              {customFileAttachment && (
                <div className="flex items-center gap-2 mt-1 text-xs text-green-700">
                  <span>{customFileAttachment.filename}</span>
                  <button onClick={() => setCustomFileAttachment(null)} className="text-red-500 hover:text-red-700"><X className="h-3 w-3" /></button>
                </div>
              )}
            </div>
          </div>

          {/* Position Selection */}
          <div className="bg-gray-50 border rounded-lg overflow-hidden" data-testid="position-selection-section">
            <div
              className="w-full flex items-center justify-between px-3 py-2 bg-gray-100 hover:bg-gray-200 transition-colors cursor-pointer"
              onClick={() => setPositionSectionExpanded(!positionSectionExpanded)}
            >
              <span className="text-sm font-medium text-gray-700 flex items-center gap-2">
                {positionSectionExpanded ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
                Positionen auswählen ({selectedCount}/{items.length})
              </span>
              <div className="flex gap-2">
                <span className="text-xs px-2 py-0.5 rounded bg-white border hover:bg-blue-50 text-blue-700 cursor-pointer" role="button" onClick={(e) => { e.stopPropagation(); selectAllPositions(); }}>Alle</span>
                <span className="text-xs px-2 py-0.5 rounded bg-white border hover:bg-red-50 text-red-700 cursor-pointer" role="button" onClick={(e) => { e.stopPropagation(); deselectAllPositions(); }}>Keine</span>
              </div>
            </div>
            {positionSectionExpanded && (
              <div className="divide-y divide-gray-200">
                {items.map((item, idx) => {
                  const rptInfos = getItemRptInfos(item);
                  const sel = itemSelections[item.id] || { selected: false, rptSelections: {} };
                  const supplierName = item.supplier_id ? suppliers.find(s => s.id === item.supplier_id)?.name : null;
                  return (
                    <div key={item.id} className={`px-3 py-2 ${sel.selected ? 'bg-white' : 'bg-gray-50 opacity-60'}`}>
                      <label className="flex items-center gap-3 cursor-pointer" data-testid={`position-checkbox-${idx}`}>
                        <input
                          type="checkbox"
                          checked={sel.selected}
                          onChange={() => toggleItemSelection(item.id)}
                          className="h-4 w-4 rounded border-gray-300 text-[#86154B] focus:ring-[#86154B]"
                        />
                        <div className="flex-1 min-w-0">
                          <span className="text-sm font-medium text-gray-800">
                            Pos. {item.position_number || idx + 1} – {item.article_name || 'Artikel'}
                          </span>
                          {item.quantity > 0 && (
                            <span className="ml-2 text-xs text-gray-500">({item.quantity?.toLocaleString('de-DE')} Stk)</span>
                          )}
                          {supplierName && (
                            <span className="ml-2 text-xs px-1.5 py-0.5 rounded bg-blue-50 text-blue-700">{supplierName}</span>
                          )}
                        </div>
                      </label>
                      {/* RPT Info Checkboxes */}
                      {rptInfos.length > 0 && sel.selected && (
                        <div className="ml-7 mt-1.5 space-y-1">
                          {rptInfos.map((rpt, rptIdx) => {
                            const rptChecked = sel.rptSelections[rptIdx] !== false;
                            const rptParts = [];
                            if (rpt.order_number) rptParts.push(rpt.order_number);
                            if (rpt.date) {
                              try { rptParts.push(new Date(rpt.date).toLocaleDateString('de-DE')); } catch { rptParts.push(rpt.date); }
                            }
                            if (rpt.quantity) rptParts.push(`${parseInt(rpt.quantity).toLocaleString('de-DE')} Stk`);
                            if (rpt.price_per_1000) rptParts.push(`${parseFloat(rpt.price_per_1000).toFixed(2).replace('.', ',')} €/1000`);
                            const rptSupplierName = rpt.supplier_id ? suppliers.find(s => s.id === rpt.supplier_id)?.name : null;
                            return (
                              <label key={rptIdx} className="flex items-center gap-2 cursor-pointer group" data-testid={`rpt-checkbox-${idx}-${rptIdx}`}>
                                <input
                                  type="checkbox"
                                  checked={rptChecked}
                                  onChange={() => toggleRptSelection(item.id, rptIdx)}
                                  className="h-3.5 w-3.5 rounded border-gray-300 text-amber-600 focus:ring-amber-500"
                                />
                                <span className="text-xs text-gray-600 group-hover:text-gray-800">
                                  RPT: {rptParts.join(' – ')}
                                  {rptSupplierName && <span className="ml-1 text-gray-400">({rptSupplierName})</span>}
                                </span>
                              </label>
                            );
                          })}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          {/* Email Content */}
          <div className="space-y-3">
            <label className="form-label mb-0">E-Mail-Inhalt:</label>
            <div className="border rounded-lg bg-gray-50 overflow-hidden">
              <div className="px-3 py-1.5 bg-gray-100 border-b text-xs text-gray-500 font-medium">Positionen (automatisch generiert – {selectedCount} ausgewählt)</div>
              <div className="p-3 text-sm max-h-[400px] overflow-y-auto" style={{ lineHeight: '1.5' }} dangerouslySetInnerHTML={{ __html: sanitizeMailPreview(emailPreview) }} data-testid="email-positions-preview" />
            </div>
            {/* Freitext: steht in der Mail als Absatz nach der Positionsliste. */}
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Nachricht (optional)</label>
              <textarea
                className="form-input w-full text-sm"
                rows="3"
                placeholder="Zusätzliche Nachricht an den Lieferanten..."
                value={emailMessage}
                onChange={(e) => setEmailMessage(e.target.value)}
                data-testid="email-message-input"
              />
            </div>
          </div>

          {/* Druckdaten je Empfänger — jeder Lieferant bekommt nur die Dateien
              seiner eigenen Positionen, plus die ohne Zuordnung. */}
          {recipientEmails.length === 0 ? (
            <p className="text-xs text-gray-400" data-testid="print-data-no-recipient">
              Druckdaten lassen sich auswählen, sobald ein Empfänger hinzugefügt ist.
            </p>
          ) : (
            <div className="space-y-3">
              {recipientEmails.map(email => {
                const supplierId = emailSupplierMap[email] || null;
                const supplier = suppliers?.find(s => s.id === supplierId);
                const recipientLabel = supplier
                  ? `${supplier.company || supplier.name || 'Lieferant'} · ${email}`
                  : email;
                return (
                  <PrintDataSelector
                    key={email}
                    files={printFiles.files}
                    loading={printFiles.loading}
                    supplierId={supplierId}
                    selectedIds={filesByRecipient[email] || []}
                    onToggle={(fileId) => toggleFileForRecipient(email, fileId)}
                    onSetAll={(on, ids) => setAllFilesForRecipient(email, on, ids)}
                    title={`Druckdaten für ${recipientLabel}`}
                    testId={`print-data-${email}`}
                  />
                );
              })}
            </div>
          )}

          {/* Fixed Email Attachments */}
          {emailAttachments.length > 0 && (
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">Zusätzliche Anlagen (optional)</label>
              <div className="border rounded-lg divide-y max-h-32 overflow-auto">
                {emailAttachments.map(att => (
                  <label key={att.id} className="flex items-center gap-3 p-2 hover:bg-gray-50 cursor-pointer">
                    <input type="checkbox" checked={selectedAttachments.includes(att.id)} onChange={() => setSelectedAttachments(prev => prev.includes(att.id) ? prev.filter(id => id !== att.id) : [...prev, att.id])} className="rounded" />
                    <div className="flex-1"><div className="font-medium text-sm">{att.name}</div><div className="text-xs text-gray-500">{att.filename}</div></div>
                  </label>
                ))}
              </div>
            </div>
          )}

          <EmailPreviewPanel
            apiClient={apiClient}
            endpoint={`/purchase-inquiries/${inquiryId}/email-preview`}
            payload={vorschauPayload}
            disabled={sendingEmail}
          />
          {vorschauGruppen.length > 1 && (
            <p className="text-xs text-gray-500" data-testid="email-preview-first-mail-hint">
              Je Lieferant geht eine eigene E-Mail; die Vorschau zeigt die an {ersteMail.emails.join(', ')}.
            </p>
          )}
        </div>

        <div className="modal-footer flex justify-between">
          <Button variant="ghost" onClick={onClose} data-testid="close-email-btn"><X className="h-4 w-4 mr-2" />Fertig</Button>
          <Button onClick={sendEmail} disabled={sendingEmail || recipientEmails.length === 0 || selectedCount === 0} data-testid="send-email-submit-btn">
            {sendingEmail ? (<><div className="animate-spin rounded-full h-4 w-4 border-b-2 border-white mr-2"></div>Sende...</>) : (<><Mail className="h-4 w-4 mr-2" />Senden {recipientEmails.length > 0 && `(${recipientEmails.length})`}{(selectedAttachments.length + totalSelectedFiles) > 0 && ` +${selectedAttachments.length + totalSelectedFiles} Anhang/Anhänge`}</>)}
          </Button>
        </div>
      </div>
    </div>
  );
};

export default PurchaseInquiryEmailModal;
