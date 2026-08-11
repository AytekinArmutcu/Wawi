/**
 * Resolves a raw DB property value (e.g. "ldpe") to its German label
 * (e.g. "LDPE") using product settings.
 *
 * Only the three remaining global product settings are handled here.
 * Any other dynamic properties are resolved via the Product-Template renderer.
 */
/**
 * Altdaten aus der Enum-Zeit, bevor die Optionen aus Einstellungen → Produkt
 * kamen. In der DB stehen weiterhin Positionen mit diesen Werten (Artikel-
 * Varianten, ältere Auftragsbestätigungen); ohne den Fallback stünde dort der
 * rohe Bezeichner. Spiegel von `SIDES_MAP` in `routes/invoices.py` und
 * `SIDES_MAPS['de']` in `services/pdf_service.py`.
 */
const LEGACY_LABELS = {
  print_sides: { one_sided: '1-seitig', two_sided: '2-seitig' },
};

export const createPropertyResolver = (productSettings) => {
  const legacy = (value, fieldName) => LEGACY_LABELS[fieldName]?.[value] || value;
  if (!productSettings) return legacy;

  const lookups = {};
  const settingsKeys = ['material_types', 'material_look_options', 'print_sides_options', 'color_count_options', 'print_motif_options'];

  settingsKeys.forEach(key => {
    const options = productSettings[key];
    if (Array.isArray(options)) {
      const map = {};
      options.forEach(opt => {
        if (opt.value) {
          map[opt.value] = opt.label || opt.value;
        }
      });
      lookups[key] = map;
    }
  });

  // Map from item field name to settings key
  const fieldToKey = {
    material: 'material_types',
    material_look: 'material_look_options',
    print_sides: 'print_sides_options',
    color_count: 'color_count_options',
    print_motif: 'print_motif_options',
  };

  return (value, fieldName) => {
    if (!value || value === 'none') return value;
    const key = fieldToKey[fieldName];
    if (key && lookups[key] && lookups[key][value]) {
      return lookups[key][value];
    }
    return legacy(value, fieldName);
  };
};
