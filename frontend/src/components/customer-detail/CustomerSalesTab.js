import React from 'react';

const formatCurrency = (amount) => new Intl.NumberFormat('de-DE', { style: 'currency', currency: 'EUR' }).format(amount);
const formatDate = (dateString) => new Date(dateString).toLocaleDateString('de-DE');

const CustomerSalesTab = ({ salesData, productsData }) => (
  <div className="bg-white shadow rounded-lg p-6">
    <h3 className="text-lg font-medium mb-6">Umsatzübersicht</h3>
    {salesData ? (
      <div className="space-y-6">
        {/* Summary Cards */}
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
          <div className="bg-blue-50 rounded-lg p-4">
            <h4 className="text-sm font-medium text-[#86154B]">Gesamtumsatz</h4>
            <p className="text-2xl font-bold text-blue-900">{formatCurrency(salesData.total_revenue)}</p>
          </div>
          <div className="bg-green-50 rounded-lg p-4">
            <h4 className="text-sm font-medium text-green-600">Anzahl Rechnungen</h4>
            <p className="text-2xl font-bold text-green-900">{salesData.invoice_count}</p>
          </div>
          <div className="bg-purple-50 rounded-lg p-4">
            <h4 className="text-sm font-medium text-purple-600">Ø Auftragswert</h4>
            <p className="text-2xl font-bold text-purple-900">{formatCurrency(salesData.average_order_value)}</p>
          </div>
          <div className="bg-orange-50 rounded-lg p-4">
            <h4 className="text-sm font-medium text-orange-600">Letzte Bestellung</h4>
            <p className="text-sm font-bold text-orange-900">{salesData.last_order_date ? formatDate(salesData.last_order_date) : '-'}</p>
          </div>
        </div>

        {/* Gekaufte Produkte */}
        <div>
          <h4 className="text-md font-medium mb-4">Gekaufte Produkte</h4>
          {productsData ? (
            productsData.products.length > 0 ? (
              <div className="overflow-x-auto">
                <table className="min-w-full table-auto">
                  <thead>
                    <tr className="bg-gray-50">
                      <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Produkt</th>
                      <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Gesamtmenge</th>
                      <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Gesamtwert</th>
                      <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Bestellungen</th>
                      <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Ø Preis</th>
                      <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Letzte Bestellung</th>
                    </tr>
                  </thead>
                  <tbody className="bg-white divide-y divide-gray-200">
                    {productsData.products.map((product, index) => (
                      <tr key={index}>
                        <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-900">{product.description}</td>
                        <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-900">{product.total_quantity}</td>
                        <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-900">{formatCurrency(product.total_value)}</td>
                        <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-900">{product.order_count}</td>
                        <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-900">{formatCurrency(product.average_price)}</td>
                        <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-900">{product.last_ordered ? formatDate(product.last_ordered) : '-'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="text-gray-500">Keine Produkte gekauft</p>
            )
          ) : (
            <div className="text-center py-4">Laden...</div>
          )}
        </div>

        {/* Monthly Sales */}
        {Object.keys(salesData.monthly_sales).length > 0 && (
          <div>
            <h4 className="text-md font-medium mb-4">Monatliche Umsätze</h4>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              {Object.entries(salesData.monthly_sales)
                .sort(([a], [b]) => b.localeCompare(a))
                .slice(0, 12)
                .map(([month, amount]) => (
                  <div key={month} className="border border-gray-200 rounded-lg p-3">
                    <p className="text-sm text-gray-600">{month}</p>
                    <p className="text-lg font-semibold">{formatCurrency(amount)}</p>
                  </div>
                ))}
            </div>
          </div>
        )}
      </div>
    ) : (
      <div className="text-center py-4">Laden...</div>
    )}
  </div>
);

export default CustomerSalesTab;
