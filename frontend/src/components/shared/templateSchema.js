/**
 * Laden und Cachen von Produkt-Template-Schemata.
 *
 * Herausgezogen aus TemplateValuesDisplay, damit Anzeige und Schmück-Modal
 * denselben Cache nutzen statt jeweils eigene Requests zu feuern.
 */

const cache = new Map();

const cacheKeyFor = (templateId, templateVersion) =>
  `${templateId}:${templateVersion || 'latest'}`;

/**
 * Schema eines Templates holen – versioniert, wenn eine Version am Beleg hängt,
 * sonst das aktuelle. Liefert `null`, wenn das Template gelöscht wurde.
 */
export async function loadTemplateSchema(apiClient, templateId, templateVersion) {
  if (!templateId || !apiClient) return null;

  const key = cacheKeyFor(templateId, templateVersion);
  if (cache.has(key)) return cache.get(key);

  try {
    const url = templateVersion
      ? `/product-templates/${templateId}/versions/${templateVersion}`
      : `/product-templates/${templateId}`;
    const res = await apiClient.get(url);
    cache.set(key, res.data);
    return res.data;
  } catch {
    // Template gelöscht o. ä. – die Aufrufer zeigen dann nichts an
    return null;
  }
}

export default loadTemplateSchema;
