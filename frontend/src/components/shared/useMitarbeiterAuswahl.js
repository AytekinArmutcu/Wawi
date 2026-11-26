import { useEffect, useRef, useState } from 'react';
import { ladefehler } from '../../utils/ladefehler';

/**
 * Die schlanke Mitarbeiterliste (seit 2026-11-26, CLAUDE.md §5.8, §5.11).
 *
 * Lädt `GET /users/lookup` einmal beim Einbinden: je Mitarbeiter nur `id`,
 * `first_name`, `last_name`, `is_active` und das fertige `kuerzel` vom Server –
 * nie E-Mail-Adresse, Rolle oder Rechte. Jeder Angemeldete darf sie lesen.
 * Vorher luden Belegübersichten, Ersteller-Filter und das Feld „Verkäufer“
 * `GET /users`, das nur Admins bekommen: für alle anderen stand „–“ in der
 * Spalte „Vertreter“, der Filter war leer und als Verkäufer stand nur man
 * selbst zur Wahl.
 *
 * Deaktivierte (`is_active: false`) sind enthalten – sie stehen an alten
 * Belegen; als Verkäufer wählbar macht sie `VerkaeuferFeld` nicht. Ein
 * Ladefehler wird gemeldet (`utils/ladefehler`), nie verschluckt.
 *
 * Wer E-Mail, Rolle oder Rechte braucht (Mitarbeiterverwaltung, Profil),
 * bleibt bei `GET /users` bzw. `GET /users/{id}`.
 *
 * @returns {{ mitarbeiter: object[], laedt: boolean }}
 */
export function useMitarbeiterAuswahl(apiClient, toast) {
  const [mitarbeiter, setMitarbeiter] = useState([]);
  const [laedt, setLaedt] = useState(true);
  // `toast` kann je Rendern ein neues Objekt sein; geladen wird trotzdem nur
  // einmal je `apiClient`.
  const toastRef = useRef(toast);
  toastRef.current = toast;

  useEffect(() => {
    let aktiv = true;
    setLaedt(true);
    apiClient.get('/users/lookup')
      .catch(ladefehler((...args) => toastRef.current?.(...args), 'Mitarbeiter', { data: [] }))
      .then((antwort) => {
        if (!aktiv) return;
        setMitarbeiter(Array.isArray(antwort?.data) ? antwort.data : []);
        setLaedt(false);
      });
    return () => { aktiv = false; };
  }, [apiClient]);

  return { mitarbeiter, laedt };
}

export default useMitarbeiterAuswahl;
