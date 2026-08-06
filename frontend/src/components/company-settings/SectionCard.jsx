import React from 'react';

/**
 * Shared section card wrapper used by all CompanySettings section components.
 */
export const SectionCard = ({ icon: Icon, title, children }) => (
  <div className="card">
    <div className="card-header">
      <div className="flex items-center">
        {Icon ? <Icon className="h-5 w-5 mr-2 text-primary" /> : null}
        <h3 className="card-title">{title}</h3>
      </div>
    </div>
    <div className="card-body space-y-4">{children}</div>
  </div>
);

export const Field = ({ label, children }) => (
  <div>
    <label className="form-label">{label}</label>
    {children}
  </div>
);
