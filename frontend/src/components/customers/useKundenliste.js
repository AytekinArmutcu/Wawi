import { useToast } from '../../hooks/use-toast';
import { useConfirm } from '../../hooks/useConfirm';
import { useSeitenListe } from '../shared/useSeitenListe';
import { SEITENGROESSE } from './kundenAnzeige';

/** Wartezeit nach der letzten Eingabe, bevor die Suche den Server fragt. */
export { SUCHVERZOEGERUNG_MS } from '../shared/useSeitenListe';

/** Nach Anzeigename A-Z (`GET /customers?sortierung=name`). */
const PARAMS = { sortierung: 'name' };

/**
 * Kundenliste seitenweise (seit 2026-11-24, CLAUDE.md §5.10).
 *
 * Vorher lud die Seite `GET /customers` ganz - hoechstens 2.000, neueste
 * zuerst - und suchte im Browser. Mit ueber 2.200 Kunden aus dem Altsystem
 * fehlten die aeltesten. Jetzt holt sie je Seite 50 Kunden nach Name A-Z, und
 * der Server sucht.
 *
 * Blättern, Suche, URL (`?seite=3&q=…`), veraltete Antworten und die Auswahl
 * nur für die sichtbare Seite stehen seit 2026-11-25 in
 * `shared/useSeitenListe`, gemeinsam mit der Produktliste. Hier bleibt, was
 * nur die Kunden betrifft: Pfad, Sortierung und das Löschen.
 */
export const useKundenliste = (apiClient) => {
  const { toast } = useToast();
  const confirm = useConfirm();
  const liste = useSeitenListe(apiClient, {
    pfad: '/customers', params: PARAMS, bezeichnung: 'Kunden', seitengroesse: SEITENGROESSE,
  });
  const { auswahl, setAuswahl, neuLaden } = liste;

  /* Was tatsächlich passiert, entscheidet der Server (AUDIT.md #18): ohne
     Beleg wird der Kunde gelöscht, sonst gesperrt und von persönlichen
     Angaben befreit. Deshalb steht hier seine Meldung, nicht unsere.
     Ein Kunde geht über `DELETE /customers/{id}`, mehrere über
     `POST /customers/bulk-delete`. */
  const loeschen = async () => {
    if (auswahl.length === 0) {
      toast({ title: 'Keine Auswahl', description: 'Bitte wählen Sie mindestens einen Kunden aus' });
      return;
    }
    const einer = auswahl.length === 1;
    const frage = einer
      ? 'Kunde wirklich löschen? Hängen Belege daran, bleibt der Datensatz gesperrt und ohne persönliche Angaben bestehen — die Belege müssen aufbewahrt werden.'
      : `${auswahl.length} Kunde(n) wirklich löschen? Wo Belege dranhängen, bleibt der Datensatz gesperrt bestehen.`;
    if (!(await confirm(frage))) return;
    try {
      if (einer) {
        const res = await apiClient.delete(`/customers/${auswahl[0]}`);
        toast({ title: res.data?.art === 'geloescht' ? 'Kunde gelöscht' : 'Kunde gesperrt',
                description: res.data?.meldung });
      } else {
        const res = await apiClient.post('/customers/bulk-delete', auswahl);
        toast({ title: 'Erledigt', description: res.data?.message });
      }
      setAuswahl([]);
      neuLaden();
    } catch (error) {
      toast({ title: 'Fehler beim Löschen',
              description: error.response?.data?.detail || 'Nur Admins können Kunden löschen',
              variant: 'destructive' });
    }
  };

  return {
    kunden: liste.eintraege, gesamt: liste.gesamt, q: liste.q, seite: liste.seite,
    seiten: liste.seiten, suchtext: liste.suchtext, setSuchtext: liste.setSuchtext,
    geheZuSeite: liste.geheZuSeite,
    ersteLadung: liste.ersteLadung, laedt: liste.laedt,
    loeschModus: liste.loeschModus, setLoeschModus: liste.setLoeschModus,
    loeschModusBeenden: liste.loeschModusBeenden,
    auswahl, auswahlUmschalten: liste.auswahlUmschalten, alleAufSeite: liste.alleAufSeite,
    seiteUmschalten: liste.seiteUmschalten, loeschen,
  };
};

export default useKundenliste;
