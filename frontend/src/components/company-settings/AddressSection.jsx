import React from 'react';
import { Input } from '../ui/input';
import { SectionCard, Field } from './SectionCard';

export const AddressSection = ({ formData, updateField }) => (
  <SectionCard title="Adresse">
    <Field label="Straße und Hausnummer *">
      <Input value={formData.street} onChange={(e) => updateField('street', e.target.value)} placeholder="Musterstraße 123" />
    </Field>
    <div className="grid grid-cols-3 gap-4">
      <Field label="PLZ *">
        <Input value={formData.postal_code} onChange={(e) => updateField('postal_code', e.target.value)} placeholder="12345" />
      </Field>
      <div className="col-span-2">
        <Field label="Stadt *">
          <Input value={formData.city} onChange={(e) => updateField('city', e.target.value)} placeholder="Musterstadt" />
        </Field>
      </div>
    </div>
    <Field label="Land">
      <Input value={formData.country} onChange={(e) => updateField('country', e.target.value)} />
    </Field>
  </SectionCard>
);
