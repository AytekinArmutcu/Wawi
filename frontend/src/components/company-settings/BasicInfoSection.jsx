import React from 'react';
import { Building2 } from 'lucide-react';
import { Input } from '../ui/input';
import { SectionCard, Field } from './SectionCard';

export const BasicInfoSection = ({ formData, updateField }) => (
  <SectionCard icon={Building2} title="Grunddaten">
    <div className="grid grid-cols-2 gap-4">
      <Field label="Firmenname *">
        <Input value={formData.company_name} onChange={(e) => updateField('company_name', e.target.value)} placeholder="Mein Unternehmen GmbH" />
      </Field>
      <Field label="Rechtsform">
        <Input value={formData.legal_form || ''} onChange={(e) => updateField('legal_form', e.target.value)} placeholder="z.B. GmbH, AG, KG" />
      </Field>
    </div>
    <Field label="Geschäftsführer">
      <Input value={formData.managing_director || ''} onChange={(e) => updateField('managing_director', e.target.value)} placeholder="Max Mustermann" />
    </Field>
    <Field label="Markenname">
      <Input value={formData.brand_name || ''} onChange={(e) => updateField('brand_name', e.target.value)}
        placeholder={formData.company_name || 'Markenname'} data-testid="company-brand-name" />
      <p className="text-xs text-gray-500 mt-1">
        Steht in der Rechnungs-Mail („Bestellung bei …“). Leer = Firmenname.
      </p>
    </Field>
  </SectionCard>
);
