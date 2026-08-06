// Shared constants for the freight/logistics tab

export const EURO_PALLET_HEIGHT = 14.4;

export const STATUS_COLORS = {
  angemeldet: 'bg-amber-100 text-amber-800',
  abgeholt: 'bg-blue-100 text-blue-800',
  zugestellt: 'bg-green-100 text-green-800',
};

// Map German/English country names/codes to transport-calculator country codes.
export const COUNTRY_MAP = {
  deutschland: 'de', germany: 'de', de: 'de',
  'österreich': 'au', austria: 'au', at: 'au',
  schweiz: 'ch', switzerland: 'ch', ch: 'ch',
  niederlande: 'nl', netherlands: 'nl', nl: 'nl',
  belgien: 'be', belgium: 'be', be: 'be',
  frankreich: 'fr', france: 'fr', fr: 'fr',
  'dänemark': 'dk', denmark: 'dk', dk: 'dk',
  schweden: 'swe', sweden: 'swe', swe: 'swe',
  tschechien: 'cze', czech: 'cze', cze: 'cze',
};

export const CARRIER_MAP = [
  { keys: ['raben'], value: 'Raben' },
  { keys: ['hellmann'], value: 'Hellmann' },
  { keys: ['pm log', 'pm_log', 'pm logistics'], value: 'PM Logistics' },
  { keys: ['paul weidlich', 'paul_weidlich'], value: 'Paul Weidlich' },
  { keys: ['dpd'], value: 'DPD' },
  { keys: ['ups'], value: 'UPS' },
];

export const PROVIDER_NAME_MAP = {
  raben: 'Raben', hellmann: 'Hellmann', pm_logitics: 'PM Logistics',
  paul_weidlich: 'Paul Weidlich', dpd_1paket: 'DPD', ups_1paket: 'UPS',
};

export const mapCarrierFromProvider = (providerStr) => {
  const s = (providerStr || '').toLowerCase();
  for (const cm of CARRIER_MAP) {
    if (cm.keys.some((k) => s.includes(k))) return cm.value;
  }
  return '';
};

export const mapCountry = (countryStr) => COUNTRY_MAP[(countryStr || 'Deutschland').toLowerCase()] || 'de';

export const INITIAL_FREIGHT_FORM = {
  carrier: '', pickup_date: '', delivery_address: '', delivery_city: '',
  delivery_zip: '', delivery_country: 'Deutschland', content_description: '',
  pack_type: 'palette', palette_width: '', palette_length: '', palette_height: '',
  weight_kg: '', freight_number: '', price: '', transport_costs: '', customer_name: '',
  customer_id: '', order_number: '', order_confirmation_id: '', status: 'angemeldet',
  anonymize_delivery_note: false, anonymous_sender_name: '', anonymous_sender_address: '',
  anonymous_sender_zip: '', anonymous_sender_city: '', anonymous_sender_country: '',
};
