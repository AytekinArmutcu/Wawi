/**
 * Checks if a document has already been converted and shows a warning dialog.
 * Returns true if the user confirms to proceed, false if cancelled.
 *
 * NOTE: `confirm` must be a React-Context `confirm` from `useConfirm()` –
 * pass it in from the calling component. This cannot use the hook directly
 * because React hooks only work inside components / custom hooks.
 */
export const checkConversionWarning = async (apiClient, sourceType, sourceId, targetLabel, confirm) => {
  try {
    const res = await apiClient.get(`/check-conversions/${sourceType}/${sourceId}`);
    const { existing, has_conversions } = res.data;

    if (!has_conversions) return true; // No existing conversions, proceed

    const lines = existing.map(e => `  • ${e.label}: ${e.number}`).join('\n');
    return await confirm({
      title: 'Bereits transformiert',
      description: `Aus diesem Dokument wurde bereits erstellt:\n\n${lines}\n\nMöchtest du trotzdem ${targetLabel} erstellen?`,
      confirmText: 'Trotzdem erstellen',
      cancelText: 'Abbrechen',
    });
  } catch {
    // If the check fails, proceed anyway.
    return true;
  }
};
