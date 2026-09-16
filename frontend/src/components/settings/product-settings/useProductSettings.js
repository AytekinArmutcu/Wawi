import { useState, useEffect } from 'react';

import { useConfirm } from '../../../hooks/useConfirm';
// All property categories with their settings key and display config.
// All other product properties are now managed via dynamic Product-Templates.
export const PROPERTY_CATEGORIES = [
  { title: 'Material-Typen', key: 'material_types', placeholder: 'Bezeichnung (z.B. PLA Biokunststoff)', showDensity: true, group: 'material' },
  { title: 'Material-Optik', key: 'material_look_options', placeholder: 'Bezeichnung (z.B. Glänzend)', group: 'material' },
  { title: 'Druckseiten', key: 'print_sides_options', placeholder: 'Bezeichnung (z.B. Einseitig)', group: 'print' },
  // Klischee-Faktor: ein Klischee je Farbe – multipliziert die Klischeekosten am Beleg
  { title: 'Farbanzahl', key: 'color_count_options', placeholder: 'Bezeichnung (z.B. 4 Farben)', showClicheMultiplier: true, group: 'print' },
  { title: 'Druckmotiv', key: 'print_motif_options', placeholder: 'Bezeichnung (z.B. Logo)', group: 'print' }
];

const generateValueFromLabel = (label) =>
  label.toLowerCase()
    .replace(/ä/g, 'ae').replace(/ö/g, 'oe').replace(/ü/g, 'ue').replace(/ß/g, 'ss')
    .replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '').replace(/_+/g, '_');

export default function useProductSettings({ apiClient, toast }) {
  const [loading, setLoading] = useState(true);
  const confirm = useConfirm();
  const [settings, setSettings] = useState(null);
  const [openSections, setOpenSections] = useState({ 'Material-Typen': true, 'Farbanzahl': true });
  const [expandedTranslations, setExpandedTranslations] = useState({});

  // Generic new-item forms keyed by settings key
  const [newItems, setNewItems] = useState(() => {
    const init = {};
    PROPERTY_CATEGORIES.forEach(c => { init[c.key] = { label: '', label_en: '', label_tr: '' }; });
    return init;
  });

  useEffect(() => {
    loadSettings();
  }, []);

  const loadSettings = async () => {
    try {
      const r = await apiClient.get('/product-settings');
      setSettings(r.data);
    } catch {
      toast({ title: 'Fehler', description: 'Laden fehlgeschlagen', variant: 'destructive' });
    } finally { setLoading(false); }
  };

  const saveSettings = async (updates) => {
    try {
      await apiClient.put('/product-settings', { ...settings, ...updates });
      toast({ title: 'Erfolg', description: 'Einstellungen gespeichert' });
      loadSettings();
    } catch {
      toast({ title: 'Fehler', description: 'Speichern fehlgeschlagen', variant: 'destructive' });
    }
  };

  // Generic CRUD for any property category
  const getItems = (key) => settings?.[key] || [];

  const addItem = async (key) => {
    const newItem = newItems[key];
    if (!newItem?.label) {
      toast({ title: 'Bezeichnung fehlt', description: 'Bitte eine Bezeichnung eingeben', variant: 'destructive' });
      return;
    }
    const value = generateValueFromLabel(newItem.label);
    const updated = [...getItems(key), {
      value, label: newItem.label,
      translations: { en: newItem.label_en || '', tr: newItem.label_tr || '' },
      is_active: true, created_at: new Date().toISOString()
    }];
    setSettings(prev => ({ ...prev, [key]: updated }));
    setNewItems(prev => ({ ...prev, [key]: { label: '', label_en: '', label_tr: '' } }));
    await saveSettings({ [key]: updated });
  };

  const toggleItem = async (key, index) => {
    const updated = [...getItems(key)];
    updated[index] = { ...updated[index], is_active: !updated[index].is_active };
    setSettings(prev => ({ ...prev, [key]: updated }));
    await saveSettings({ [key]: updated });
  };

  const removeItem = async (key, index) => {
    const items = getItems(key);
    if (!(await confirm(`"${items[index].label}" wirklich entfernen?`))) return;
    const updated = items.filter((_, i) => i !== index);
    setSettings(prev => ({ ...prev, [key]: updated }));
    await saveSettings({ [key]: updated });
  };

  const updateItemInline = (key, index, updatedItem) => {
    const updated = [...getItems(key)];
    updated[index] = updatedItem;
    setSettings(prev => ({ ...prev, [key]: updated }));
  };

  const setNewItem = (key, value) => setNewItems(prev => ({ ...prev, [key]: value }));

  return {
    loading, settings,
    openSections, setOpenSections, expandedTranslations, setExpandedTranslations,
    newItems, setNewItem, getItems,
    addItem, toggleItem, removeItem, updateItemInline, saveSettings,
  };
}
