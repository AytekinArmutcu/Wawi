import React from 'react';
import { Button } from './ui/button';
import { Save } from 'lucide-react';
import { useCompanySettings } from './company-settings/useCompanySettings';
import { BasicInfoSection } from './company-settings/BasicInfoSection';
import { AddressSection } from './company-settings/AddressSection';
import { ContactSection } from './company-settings/ContactSection';
import { BankingSection } from './company-settings/BankingSection';
import { TaxSection } from './company-settings/TaxSection';
import { RegisterSection } from './company-settings/RegisterSection';
import { LogoSection } from './company-settings/LogoSection';
import { MailServerSection } from './company-settings/MailServerSection';

const CompanySettingsPage = ({ apiClient }) => {
  const state = useCompanySettings(apiClient);
  const { loading, saving, formData, updateField, save } = state;

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary" />
      </div>
    );
  }

  return (
    <div className="space-y-6" data-testid="company-settings-page">
      <div className="flex justify-between items-center">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Unternehmenseinstellungen</h1>
          <p className="text-gray-600">Verwalten Sie Ihre Unternehmensdaten für Belege und Rechnungen</p>
        </div>
        <Button onClick={save} disabled={saving} data-testid="company-settings-save-btn">
          <Save className="h-4 w-4 mr-2" />
          Speichern
        </Button>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-6">
          <BasicInfoSection formData={formData} updateField={updateField} />
          <AddressSection formData={formData} updateField={updateField} />
          <ContactSection formData={formData} updateField={updateField} />
          <BankingSection formData={formData} updateField={updateField} />
          <MailServerSection formData={formData} updateField={updateField} />
        </div>

        <div className="space-y-6">
          <TaxSection formData={formData} updateField={updateField} />
          <RegisterSection formData={formData} updateField={updateField} />
          <LogoSection
            formData={formData}
            updateField={updateField}
            uploading={state.uploading}
            uploadLogo={state.uploadLogo}
            removeLogo={state.removeLogo}
            getLogoSrc={state.getLogoSrc}
          />
          <div className="bg-blue-50 border border-blue-200 rounded-lg p-4">
            <p className="text-sm text-blue-800">
              <strong>Hinweis:</strong> Diese Daten werden auf allen Belegen (Rechnungen, Angebote, Lieferscheine) angezeigt.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
};

export default CompanySettingsPage;
