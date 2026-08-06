// Country labels
export const KL = {
  de: 'DE', au: 'AT', ch: 'CH', nl: 'NL', be: 'BE', bel: 'BE',
  fr: 'FR', dk: 'DK', cze: 'CZ', swe: 'SE',
  dk_1palette: 'DK(1P)', dk_2palette: 'DK(2P)',
  swe_1palette: 'SE(1P)', swe_2palette: 'SE(2P)'
};

// Provider labels
export const PL = {
  raben: 'Raben', hellmann: 'Hellmann', pm_logitics: 'PM Logistics',
  paul_weidlich: 'Paul Weidlich', differenzabzug: 'Differenzabzug',
  dpd_1paket: 'DPD', ups_1paket: 'UPS'
};

// Valid country keys
export const CK = new Set([
  'de', 'au', 'ch', 'nl', 'be', 'bel', 'fr', 'dk', 'cze', 'swe',
  'dk_1palette', 'dk_2palette', 'swe_1palette', 'swe_2palette'
]);

// Country → matching keys mapping
export const CA = {
  de: ['de'], au: ['au'], ch: ['ch'], nl: ['nl'],
  be: ['be', 'bel'], fr: ['fr'], dk: ['dk', 'dk_1palette'],
  swe: ['swe', 'swe_1palette'], cze: ['cze']
};

// Parse a price string (handles comma decimals)
export const pp = (v) => {
  if (!v) return NaN;
  return parseFloat(String(v).replace(/[^\d.,]/g, '').replace(',', '.'));
};

// Default parcel shipping rules fallback
export const DEFAULT_PARCEL_RULES = {
  enabled: true,
  max_total_weight: 100,
  free_shipping_threshold: 900,
  transport_min_threshold: 0,
  providers: [
    { name: 'DPD', key: 'dpd_1paket', max_per_parcel: 25 },
    { name: 'UPS', key: 'ups_1paket', max_per_parcel: 25 }
  ]
};

// Country name → code mapping
export const COUNTRY_MAP = {
  deutschland: 'de', germany: 'de',
  'österreich': 'au', austria: 'au',
  schweiz: 'ch', switzerland: 'ch',
  niederlande: 'nl', netherlands: 'nl',
  belgien: 'be', belgium: 'be',
  frankreich: 'fr', france: 'fr',
  'dänemark': 'dk', denmark: 'dk',
  schweden: 'swe', sweden: 'swe',
  tschechien: 'cze', czech: 'cze',
  'türkei': 'tr', turkey: 'tr'
};
