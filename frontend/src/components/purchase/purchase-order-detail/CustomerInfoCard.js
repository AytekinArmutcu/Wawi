import React from 'react';

const CustomerInfoCard = ({ order, customer }) => {
  return (
    <div className="card">
      <div className="card-header">
        <h3 className="card-title">Kunde</h3>
      </div>
      <div className="card-body space-y-3">
        <div>
          <p className="font-semibold text-lg">{order.customer_name}</p>
        </div>
        {customer && (
          <>
            {customer.company && (
              <div>
                <label className="text-xs font-medium text-gray-500">Firma</label>
                <p className="text-sm">{customer.company}</p>
              </div>
            )}
            {customer.billing_address && (
              <div>
                <label className="text-xs font-medium text-gray-500">Rechnungsadresse</label>
                <p className="text-sm">
                  {customer.billing_address.street}<br />
                  {customer.billing_address.postal_code} {customer.billing_address.city}<br />
                  {customer.billing_address.country}
                </p>
              </div>
            )}
            {customer.email_order_confirmation && (
              <div>
                <label className="text-xs font-medium text-gray-500">E-Mail</label>
                <p className="text-sm">{customer.email_order_confirmation}</p>
              </div>
            )}
            {customer.customer_number && (
              <div>
                <label className="text-xs font-medium text-gray-500">Kundennummer</label>
                <p className="text-sm">#{customer.customer_number}</p>
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
};

export default CustomerInfoCard;
