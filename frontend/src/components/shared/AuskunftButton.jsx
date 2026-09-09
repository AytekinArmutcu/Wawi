import React, { useState } from 'react';
import { FileDown } from 'lucide-react';
import { Button } from '../ui/button';
import { downloadViaServerUrl } from '../../utils/downloadFile';

/**
 * „Auskunft (DSGVO)" — laedt die Art.-15-Auskunft zu einer Person als
 * JSON-Datei (AUDIT.md #39).
 *
 * Der Knopf ist nur fuer Administratoren sichtbar; serverseitig prueft der
 * Endpunkt dasselbe noch einmal (`export_customer` und Geschwister). Die
 * Sichtbarkeit ist Bequemlichkeit, nicht der Schutz — die Regel steht im
 * Backend.
 *
 * `nurAdmin={false}` fuer die Selbstauskunft auf der eigenen Profilseite:
 * Art. 15 ist das Recht *dieser* Person, dafuer braucht sie keine
 * Administratorrolle.
 */
const istAdmin = () => {
  try {
    return JSON.parse(localStorage.getItem('user') || '{}').role === 'admin';
  } catch {
    return false;
  }
};

const AuskunftButton = ({ pfad, nurAdmin = true, beschriftung = 'Auskunft (DSGVO)',
                         variant = 'outline', className = '' }) => {
  const [laeuft, setLaeuft] = useState(false);

  if (nurAdmin && !istAdmin()) return null;

  const holen = async () => {
    setLaeuft(true);
    try {
      await downloadViaServerUrl(pfad);
    } finally {
      // Der Download laeuft ueber eine Top-Level-Navigation; wann er fertig
      // ist, erfaehrt die Seite nicht. Kurz sperren reicht gegen Doppelklicks.
      setTimeout(() => setLaeuft(false), 2000);
    }
  };

  return (
    <Button onClick={holen} variant={variant} disabled={laeuft} className={className}
            title="Alle zu dieser Person gespeicherten Daten als JSON-Datei">
      <FileDown className="h-4 w-4 mr-2" />
      {laeuft ? 'Wird erstellt …' : beschriftung}
    </Button>
  );
};

export default AuskunftButton;
