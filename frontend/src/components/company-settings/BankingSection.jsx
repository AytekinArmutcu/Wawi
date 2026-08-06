import React from 'react';
import { Landmark } from 'lucide-react';
import { Input } from '../ui/input';
import { SectionCard, Field } from './SectionCard';

export const BankingSection = ({ formData, updateField }) => (
  <SectionCard icon={Landmark} title="Bankverbindung">
    <Field label="Bankname">
      <Input value={formData.bank_name || ''} onChange={(e) => updateField('bank_name', e.target.value)} placeholder="Sparkasse Musterstadt" />
    </Field>
    <div className="grid grid-cols-2 gap-4">
      <Field label="IBAN">
        <Input value={formData.iban || ''} onChange={(e) => updateField('iban', e.target.value)} placeholder="DE89 3704 0044 0532 0130 00" />
      </Field>
      <Field label="BIC">
        <Input value={formData.bic || ''} onChange={(e) => updateField('bic', e.target.value)} placeholder="COBADEFFXXX" />
      </Field>
    </div>
  </SectionCard>
);
