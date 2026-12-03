/**
 * Die fünf Ordnerarten der Belegübersichten (seit 2026-12-02).
 *
 * Je Art: der URL-Abschnitt (`helpers/folders.ordner_routen`), wie die Belege
 * im Plural heißen, und welche **Belegstatus** eine Ordnerregel anbieten darf.
 * Die Status sind aus dem Backend abgelesen (nur gelesen, nicht gespiegelt
 * geprüft):
 *
 *   Verkaufsanfrage   `draft`, dann `in_purchase` (convert-to-purchase) und
 *                     `converted` (convert-to-quote) - `routes/sales.py`
 *   Angebot           `draft`, `sent` (Versand), `approved` (Freigabe),
 *                     `accepted`/`rejected` (Statusauswahl der Detailseite),
 *                     `ordered`, `converted`, `merged`, `cancelled`
 *                     (`sales.POSITION_NICHT_MEHR`)
 *   AB                `sales.AB_STATUS` = draft, pending, confirmed, sent, cancelled
 *   Einkaufsanfrage   `pending` (Anlage), `draft`/`sent` (Versand,
 *                     `versand.VERSAND_HEBT`), `quoted` (→ Angebot),
 *                     `ordered` (→ Bestellung), `completed`, `cancelled`
 *                     (Statusauswahl der Detailseite)
 *   Bestellung        `models/purchase.PurchaseOrderStatus`
 *
 * Ein Eintrag kann **mehrere Schlüssel** tragen: `draft` und `pending` heißen
 * beide „Entwurf" (`belegStatus.STATUS`) - zwei Häkchen mit demselben Wort
 * wären nicht zu unterscheiden. Angehakt landen beide in `regel_werte`.
 */
import { VORGANG, statusLabel, vorgangLabel } from '../belegStatus';

const eintrag = (...werte) => ({ werte, label: statusLabel(werte[0]) });

export const ORDNERARTEN = {
  'sales-folders': {
    belege: 'Verkaufsanfragen',
    status: [eintrag('draft'), eintrag('in_purchase'), eintrag('converted')],
  },
  'quote-folders': {
    belege: 'Angebote',
    status: [
      eintrag('draft'), eintrag('sent'), eintrag('approved'), eintrag('accepted'),
      eintrag('ordered'), eintrag('converted'), eintrag('merged'), eintrag('rejected'),
      eintrag('cancelled'),
    ],
  },
  'confirmation-folders': {
    belege: 'Auftragsbestätigungen',
    status: [eintrag('draft', 'pending'), eintrag('sent'), eintrag('confirmed'), eintrag('cancelled')],
  },
  'purchase-folders': {
    belege: 'Einkaufsanfragen',
    status: [
      eintrag('pending', 'draft'), eintrag('sent'), eintrag('quoted'), eintrag('ordered'),
      eintrag('completed'), eintrag('cancelled'),
    ],
  },
  'order-folders': {
    belege: 'Bestellungen',
    status: [
      eintrag('draft', 'pending'), eintrag('ordered'), eintrag('delivered'), eintrag('completed'),
      eintrag('merged'), eintrag('cancelled'),
    ],
  },
};

/**
 * Vorgangsstufen, die nur mit „Buchhaltung ansehen" zu sehen sind - gespiegelt
 * aus `routes/helpers/vorgang.NUR_BUCHHALTUNG`. Ohne das Recht liefert der
 * Server diese Stufen nie, eine Regel darauf griffe also nie.
 */
export const NUR_BUCHHALTUNG = ['berechnet', 'ueberfaellig', 'bezahlt'];

/** Die Vorgangsstufen in Treppenreihenfolge (`belegStatus.VORGANG`). */
export const VORGANG_EINTRAEGE = Object.keys(VORGANG).map((stufe) => ({
  werte: [stufe], label: vorgangLabel(stufe), nurBuchhaltung: NUR_BUCHHALTUNG.includes(stufe),
}));

/** Die Konfiguration einer Ordnerart; unbekannt wirft (Programmierfehler). */
export function ordnerArt(pfad) {
  const art = ORDNERARTEN[pfad];
  if (!art) throw new Error(`Unbekannte Ordnerart: ${pfad}`);
  return art;
}
