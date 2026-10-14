import React from 'react';
import { Phone } from 'lucide-react';
import { Input } from '../ui/input';
import { SectionCard, Field } from './SectionCard';

export const ContactSection = ({ formData, updateField }) => (
  <SectionCard icon={Phone} title="Kontaktdaten">
    <div className="grid grid-cols-2 gap-4">
      <Field label="Telefon">
        <Input value={formData.phone || ''} onChange={(e) => updateField('phone', e.target.value)} placeholder="+49 123 456789" />
      </Field>
      <Field label="Fax">
        <Input value={formData.fax || ''} onChange={(e) => updateField('fax', e.target.value)} placeholder="+49 123 456789" />
      </Field>
    </div>
    <div className="grid grid-cols-2 gap-4">
      <Field label="E-Mail">
        <Input type="email" value={formData.email || ''} onChange={(e) => updateField('email', e.target.value)} placeholder="info@unternehmen.de" />
      </Field>
      <Field label="Website">
        <Input value={formData.website || ''} onChange={(e) => updateField('website', e.target.value)} placeholder="www.unternehmen.de" />
      </Field>
    </div>
    <Field label="E-Mail für Rechnungsrückfragen">
      <Input type="email" value={formData.invoice_email || ''} onChange={(e) => updateField('invoice_email', e.target.value)}
        placeholder={formData.email || 'rechnung@unternehmen.de'} data-testid="company-invoice-email" />
      <p className="text-xs text-gray-500 mt-1">
        Steht in der Rechnungs-Mail als Adresse für Rückfragen. Leer = E-Mail oben.
      </p>
    </Field>
  </SectionCard>
);
