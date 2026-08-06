import React from 'react';
import { Input } from '../ui/input';
import { SectionCard, Field } from './SectionCard';

export const RegisterSection = ({ formData, updateField }) => (
  <SectionCard title="Handelsregister">
    <Field label="Handelsregister">
      <Input value={formData.commercial_register || ''} onChange={(e) => updateField('commercial_register', e.target.value)} placeholder="Amtsgericht Musterstadt" />
    </Field>
    <Field label="Handelsregister-Nr.">
      <Input value={formData.commercial_register_number || ''} onChange={(e) => updateField('commercial_register_number', e.target.value)} placeholder="HRB 12345" />
    </Field>
  </SectionCard>
);
