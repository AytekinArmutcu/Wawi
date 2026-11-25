import { useMemo } from 'react';
import { useSearchParams } from 'react-router-dom';

import { useToast } from '../../hooks/use-toast';
import { useConfirm } from '../../hooks/useConfirm';
import { mehrfachLoeschenText } from '../../utils/produktAuswahl';
import { useArtikelSuche } from '../shared/useArtikelSuche';
import { useSeitenListe } from '../shared/useSeitenListe';
import { SEITENGROESSE } from './produktAnzeige';

/**
 * Produktliste seitenweise (seit 2026-11-25, CLAUDE.md §5.1a, §5.10).
 *
 * Vorher lud die Seite `GET /articles`: alle Produkte samt allen Artikeln
 * (bei 1.000 Produkten mit 100.000 Artikeln 68 MB, 2-3 s), und suchte im
 * Browser (`matchArticles`). Jetzt:
 *
 * - **Produkte** je Seite 50 über `GET /articles/lookup` (schlanke Zeile mit
 *   `description` und `variant_count`, ohne Artikel), nach Name A-Z, der
 *   Server sucht im Namen. Blättern, Suche, URL und Auswahl wie die
 *   Kundenliste (`shared/useSeitenListe`).
 * - **Artikel** über ihre Nummer (oder ihren Namen) über
 *   `shared/useArtikelSuche` (`GET /articles/variant-search`, ab 2 Zeichen);
 *   die Treffer stehen als eigener Block über der Tabelle.
 * - **Stillgelegte** blendet der Server aus (`aktiv=true`), solange der
 *   Schalter aus ist; dann fallen auch ihre Artikel-Treffer weg. Der Schalter
 *   steht in der URL (`?stillgelegte=1`), damit „Zurück“ aus dem Produkt
 *   dieselbe Seite zeigt - sonst stimmten Seite und Seitenzahl nicht mehr.
 */
export const useProduktliste = (apiClient) => {
  const { toast } = useToast();
  const confirm = useConfirm();
  const [searchParams] = useSearchParams();
  const stillgelegte = searchParams.get('stillgelegte') === '1';
  const params = useMemo(
    () => ({ beschreibung: true, aktiv: stillgelegte ? undefined : true }), [stillgelegte]);

  const liste = useSeitenListe(apiClient, {
    pfad: '/articles/lookup', params, bezeichnung: 'Produkte', seitengroesse: SEITENGROESSE,
  });
  const { auswahl, setAuswahl, neuLaden, setzeUrl } = liste;

  const suche = useArtikelSuche(apiClient, liste.suchtext, { toast });
  const artikelTreffer = stillgelegte
    ? suche.treffer
    : suche.treffer.filter((t) => t?.article?.is_active !== false);

  const stillgelegteZeigen = (an) => setzeUrl({ stillgelegte: an ? 1 : null, seite: 1 });

  /* Produkte mit Verweisen bleiben stehen (seit 2026-11-12); der Server
     nennt sie mit Grund in `nicht_geloescht`. */
  const loeschen = async () => {
    if (auswahl.length === 0) {
      toast({ title: 'Nichts ausgewählt', description: 'Bitte mindestens ein Produkt auswählen',
              variant: 'destructive' });
      return;
    }
    const wort = auswahl.length === 1 ? 'Produkt' : 'Produkte';
    if (!(await confirm(`${auswahl.length} ${wort} wirklich löschen? Diese Aktion kann nicht rückgängig gemacht werden.`))) {
      return;
    }
    try {
      const { data } = await apiClient.post('/articles/bulk-delete', auswahl);
      setAuswahl([]);
      neuLaden();
      const ergebnis = mehrfachLoeschenText(data);
      toast({ title: ergebnis.teilweise ? 'Teilweise gelöscht' : 'Gelöscht', description: ergebnis.text });
    } catch (error) {
      toast({ title: 'Fehler beim Löschen',
              description: error.response?.data?.detail || 'Nur Admins können Produkte löschen',
              variant: 'destructive' });
    }
  };

  return {
    produkte: liste.eintraege, gesamt: liste.gesamt, q: liste.q, seite: liste.seite,
    seiten: liste.seiten, suchtext: liste.suchtext, setSuchtext: liste.setSuchtext,
    geheZuSeite: liste.geheZuSeite,
    ersteLadung: liste.ersteLadung, laedt: liste.laedt,
    stillgelegte, stillgelegteZeigen,
    artikelTreffer, artikelGekappt: suche.gekappt,
    loeschModus: liste.loeschModus, setLoeschModus: liste.setLoeschModus,
    loeschModusBeenden: liste.loeschModusBeenden,
    auswahl, auswahlUmschalten: liste.auswahlUmschalten, alleAufSeite: liste.alleAufSeite,
    seiteUmschalten: liste.seiteUmschalten, loeschen,
  };
};

export default useProduktliste;
