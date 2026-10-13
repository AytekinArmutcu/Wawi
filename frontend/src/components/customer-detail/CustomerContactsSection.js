import React from 'react';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { Plus, Trash2 } from 'lucide-react';
import { CONTACT_FUNCTIONS, SALUTATIONS, contactName, contactFunctionLabel, salutationLabel } from '../shared/contactLabels';

// Bezeichnungen liegen in `shared/contactLabels` — sie standen vorher dreifach
// im Projekt und die Anzeige zeigte trotzdem den rohen englischen Enum-Wert.
const FUNCTIONS = CONTACT_FUNCTIONS;

const CustomerContactsSection = ({
  editing, editForm, customer,
  addContact, updateContact, removeContact
}) => (
  <div className="mt-8">
    <div className="flex justify-between items-center mb-4">
      <h3 className="text-lg font-medium">Ansprechpartner</h3>
      {editing && (
        <Button onClick={addContact} variant="outline" size="sm">
          <Plus className="h-4 w-4 mr-2" />Ansprechpartner hinzufügen
        </Button>
      )}
    </div>
    {editing ? (
      <div className="space-y-4">
        {editForm.contacts?.map((contact, index) => (
          <div key={index} className="border border-gray-200 rounded-lg p-4">
            <div className="flex justify-between items-center mb-2">
              <h4 className="font-medium">Ansprechpartner {index + 1}</h4>
              <Button onClick={() => removeContact(index)} variant="outline" size="sm">
                <Trash2 className="h-4 w-4" />
              </Button>
            </div>
            <div className="grid grid-cols-2 gap-4">
              {/* Anrede fuer die Angebots- und AB-Mail (CLAUDE.md 5.9c); "–" = keine Angabe. */}
              <select value={contact.salutation || ''} onChange={(e) => updateContact(index, 'salutation', e.target.value || null)}
                aria-label="Anrede" className="border border-gray-300 rounded-md px-3 py-2"
                data-testid={`contact-salutation-${index}`}>
                <option value="">Anrede: –</option>
                {SALUTATIONS.map(s => <option key={s.value} value={s.value}>{s.label}</option>)}
              </select>
              <Input placeholder="Vorname" value={contact.first_name || ''} onChange={(e) => updateContact(index, 'first_name', e.target.value)} />
              <Input placeholder="Nachname" value={contact.last_name || ''} onChange={(e) => updateContact(index, 'last_name', e.target.value)} />
              <select value={contact.function || 'other'} onChange={(e) => updateContact(index, 'function', e.target.value)}
                className="border border-gray-300 rounded-md px-3 py-2">
                {FUNCTIONS.map(f => <option key={f.value} value={f.value}>{f.label}</option>)}
              </select>
              <Input placeholder="E-Mail" type="email" value={contact.email || ''} onChange={(e) => updateContact(index, 'email', e.target.value)} />
              <Input placeholder="Telefon" value={contact.phone || ''} onChange={(e) => updateContact(index, 'phone', e.target.value)} />
              <Input placeholder="Mobil" value={contact.mobile || ''} onChange={(e) => updateContact(index, 'mobile', e.target.value)} />
            </div>
          </div>
        ))}
      </div>
    ) : (
      customer.contacts?.length > 0 ? (
        <div className="space-y-4">
          {customer.contacts.map((contact, index) => (
            <div key={index} className="border border-gray-200 rounded-lg p-4">
              <div className="flex justify-between items-start">
                <div>
                  <h4 className="font-medium">{[salutationLabel(contact.salutation), contactName(contact)].filter(Boolean).join(' ')}</h4>
                  <p className="text-sm text-gray-600">{contactFunctionLabel(contact.function)}</p>
                </div>
                <div className="text-right text-sm text-gray-600">
                  {contact.email && <p>{contact.email}</p>}
                  {contact.phone && <p>{contact.phone}</p>}
                  {contact.mobile && <p>{contact.mobile}</p>}
                </div>
              </div>
            </div>
          ))}
        </div>
      ) : (
        <p className="text-gray-500">Keine Ansprechpartner hinterlegt</p>
      )
    )}
  </div>
);

export default CustomerContactsSection;
