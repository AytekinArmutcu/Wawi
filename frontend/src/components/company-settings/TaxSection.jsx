import React from 'react';
import { FileText } from 'lucide-react';
import { Input } from '../ui/input';
import { SectionCard, Field } from './SectionCard';

export const TaxSection = ({ formData, updateField }) => (
  <SectionCard icon={FileText} title="Steuerdaten">
    <Field label="Steuernummer">
      <Input value={formData.tax_number || ''} onChange={(e) => updateField('tax_number', e.target.value)} placeholder="123/456/78901" />
    </Field>
    <Field label="UmsatzSt.-ID">
      <Input value={formData.vat_id || ''} onChange={(e) => updateField('vat_id', e.target.value)} placeholder="DE123456789" />
    </Field>
    <Field label="Finanzamt">
      <Input value={formData.tax_office || ''} onChange={(e) => updateField('tax_office', e.target.value)} placeholder="Finanzamt Musterstadt" />
    </Field>
  </SectionCard>
);
