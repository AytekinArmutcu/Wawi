import React, { useRef } from 'react';
import { Image as ImageIcon, Upload, X } from 'lucide-react';
import { Input } from '../ui/input';
import { Button } from '../ui/button';
import { SectionCard, Field } from './SectionCard';

export const LogoSection = ({ formData, updateField, uploading, uploadLogo, removeLogo, getLogoSrc }) => {
  const fileInputRef = useRef(null);
  const logoSrc = getLogoSrc();

  return (
    <SectionCard icon={ImageIcon} title="Logo">
      {logoSrc && (
        <div className="relative inline-block">
          <img
            src={logoSrc}
            alt="Company Logo"
            className="max-h-24 object-contain border border-gray-200 rounded p-2 bg-white"
            onError={(e) => { e.target.style.display = 'none'; }}
          />
          <button
            type="button"
            onClick={removeLogo}
            className="absolute -top-2 -right-2 bg-red-500 text-white rounded-full p-1 hover:bg-red-600"
            title="Logo entfernen"
            data-testid="remove-logo-btn"
          >
            <X className="h-3 w-3" />
          </button>
        </div>
      )}

      <div>
        <input
          ref={fileInputRef}
          type="file"
          accept="image/*"
          onChange={(e) => uploadLogo(e.target.files?.[0])}
          className="hidden"
          data-testid="logo-upload-input"
        />
        <Button
          type="button"
          variant="outline"
          onClick={() => fileInputRef.current?.click()}
          disabled={uploading}
          className="w-full"
          data-testid="logo-upload-btn"
        >
          <Upload className="h-4 w-4 mr-2" />
          {uploading ? 'Wird hochgeladen...' : 'Logo hochladen'}
        </Button>
        <p className="text-xs text-gray-500 mt-1">PNG, JPG, max. 2MB</p>
      </div>

      <div className="relative">
        <div className="absolute inset-0 flex items-center">
          <span className="w-full border-t" />
        </div>
        <div className="relative flex justify-center text-xs uppercase">
          <span className="bg-white px-2 text-gray-500">oder</span>
        </div>
      </div>

      <Field label="Logo-URL (extern)">
        <Input
          value={formData.logo_url || ''}
          onChange={(e) => {
            updateField('logo_url', e.target.value);
            if (e.target.value) updateField('logo_data', '');
          }}
          placeholder="https://beispiel.de/logo.png"
        />
      </Field>
    </SectionCard>
  );
};
