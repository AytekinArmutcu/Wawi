import React, { useCallback, useEffect, useState } from 'react';
import { Send, Save, Trash2, PlugZap } from 'lucide-react';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { useToast } from '../../hooks/use-toast';
import { useConfirm } from '../../hooks/useConfirm';
import { ladefehler } from '../../utils/ladefehler';

/**
 * Eigener Mailversand über das Postfach des Mitarbeiters (CLAUDE.md §5.9a,
 * „Eigenes Postfach (SMTP)“).
 *
 * Den Mailserver legt der Administrator in den Firmendaten fest; hier trägt
 * jeder seine Zugangsdaten ein. Der Server gibt nie ein Passwort heraus —
 * ist eines hinterlegt, bleibt das Feld leer, und leer heißt beim Speichern
 * „unverändert“. Das Passwort steht nur im Formularzustand dieser Karte,
 * nie in `localStorage` und nie in einer Konsolenausgabe.
 */

const formAusStand = (stand) => ({
  username: stand?.username || '',
  password: '',
  from_address: stand?.from_address || '',
  bcc_self: !!stand?.bcc_self,
});

const zeitpunkt = (wert) => {
  try {
    return new Date(wert).toLocaleString('de-DE', {
      day: '2-digit', month: '2-digit', year: 'numeric',
      hour: '2-digit', minute: '2-digit',
    });
  } catch {
    return String(wert);
  }
};

/** Statuszeile: Wort und Farbe je Stand. */
export const postfachStatus = (stand) => {
  if (!stand?.eingerichtet) {
    return { text: 'Noch kein Postfach hinterlegt', klasse: 'text-gray-600' };
  }
  if (stand.passwort_lesbar === false) {
    return {
      text: 'Das gespeicherte Passwort ist nicht mehr lesbar. Bitte neu eintragen.',
      klasse: 'text-red-700',
    };
  }
  if (stand.verified_at) {
    return {
      text: `Zuletzt erfolgreich getestet am ${zeitpunkt(stand.verified_at)}`,
      klasse: 'text-green-700',
    };
  }
  return {
    text: 'Noch nicht getestet – bitte „Verbindung testen“',
    klasse: 'text-amber-700',
  };
};

/**
 * `signatur` (optional): der Abschnitt „E-Mail-Signatur“ aus dem Profil. Er
 * steht oben in der Karte, immer – auch wenn der Postfach-Versand nicht
 * verfügbar ist oder sein Stand nicht geladen werden konnte.
 */
const EigenesPostfachKarte = ({ apiClient, signatur = null }) => {
  const { toast } = useToast();
  const confirm = useConfirm();
  const [stand, setStand] = useState(null);
  const [form, setForm] = useState(formAusStand(null));
  const [speichert, setSpeichert] = useState(false);
  const [testet, setTestet] = useState(false);

  const uebernehmen = useCallback((daten) => {
    setStand(daten || null);
    setForm(formAusStand(daten));
  }, []);

  useEffect(() => {
    let abgebrochen = false;
    apiClient.get('/auth/smtp')
      .then((res) => { if (!abgebrochen) uebernehmen(res.data); })
      .catch(ladefehler(toast, 'Postfach-Einstellungen'));
    return () => { abgebrochen = true; };
  }, [apiClient, toast, uebernehmen]);

  if (!stand && !signatur) return null;

  const fehlermeldung = (err, rueckfall) => err?.response?.data?.detail || rueckfall;

  const speichern = async (e) => {
    e.preventDefault();
    setSpeichert(true);
    try {
      const rumpf = {
        username: form.username.trim(),
        from_address: form.from_address.trim(),
        bcc_self: form.bcc_self,
      };
      // Leer heißt „unverändert“ – nur mitschicken, was eingetippt wurde.
      if (form.password) rumpf.password = form.password;
      const res = await apiClient.put('/auth/smtp', rumpf);
      uebernehmen(res.data);
      toast({ title: 'Gespeichert', description: 'Postfach gespeichert – bitte Verbindung testen' });
    } catch (err) {
      toast({
        title: 'Fehler',
        description: fehlermeldung(err, 'Postfach konnte nicht gespeichert werden'),
        variant: 'destructive',
      });
    } finally {
      setSpeichert(false);
    }
  };

  const testen = async () => {
    setTestet(true);
    try {
      const res = await apiClient.post('/auth/smtp/test');
      const { message, ...rest } = res.data || {};
      uebernehmen(rest);
      toast({ title: 'Verbindung erfolgreich', description: message || 'Testmail verschickt' });
    } catch (err) {
      toast({
        title: 'Test fehlgeschlagen',
        description: fehlermeldung(err, 'Die Verbindung konnte nicht getestet werden'),
        variant: 'destructive',
      });
      // Ein Fehlschlag leert `verified_at` am Server – Stand neu holen.
      try {
        const res = await apiClient.get('/auth/smtp');
        uebernehmen(res.data);
      } catch (ladeFehler) {
        ladefehler(toast, 'Postfach-Einstellungen')(ladeFehler);
      }
    } finally {
      setTestet(false);
    }
  };

  const entfernen = async () => {
    const ok = await confirm({
      title: 'Postfach entfernen?',
      description: 'Ihre Mails gehen danach wieder über den zentralen Versand.',
      confirmText: 'Entfernen',
      destructive: true,
    });
    if (!ok) return;
    try {
      const res = await apiClient.delete('/auth/smtp');
      uebernehmen(res.data);
      toast({ title: 'Entfernt', description: 'Postfach entfernt' });
    } catch (err) {
      toast({
        title: 'Fehler',
        description: fehlermeldung(err, 'Postfach konnte nicht entfernt werden'),
        variant: 'destructive',
      });
    }
  };

  // Abschnitt „Postfach“: der bisherige Inhalt der Karte, nur mit geladenem Stand.
  let postfach = null;
  if (stand) {
    const verfuegbar = stand.verfuegbar !== false;
    const eingerichtet = !!stand.eingerichtet;
    const geaendert = form.password !== ''
      || form.username !== (stand.username || '')
      || form.from_address !== (stand.from_address || '')
      || form.bcc_self !== !!stand.bcc_self;
    const status = postfachStatus(stand);

    const entfernenKnopf = eingerichtet && (
      <Button type="button" variant="outline" onClick={entfernen} data-testid="smtp-remove-btn">
        <Trash2 className="h-4 w-4 mr-2" />
        Entfernen
      </Button>
    );

    postfach = (
      <>
        <p className="text-sm text-gray-600">
          Hinterlegen Sie Ihr Postfach, dann gehen Ihre Angebote, Auftragsbestätigungen,
          Bestellungen, Anfragen und Rechnungen von Ihrer eigenen Adresse hinaus. Ohne
          Angaben versendet das System wie bisher.
        </p>

        {!verfuegbar ? (
          <>
            <div className="bg-gray-50 border border-gray-200 rounded-md p-3 text-sm text-gray-700"
                 data-testid="smtp-nicht-verfuegbar">
              {stand.grund || 'Der Versand über das eigene Postfach ist nicht eingerichtet.'}
            </div>
            {entfernenKnopf && <div className="flex gap-2">{entfernenKnopf}</div>}
          </>
        ) : (
          <form onSubmit={speichern} className="space-y-4">
            {stand.server && (
              <p className="text-sm text-gray-700" data-testid="smtp-server">
                Mailserver: <span className="font-medium">{stand.server.host}</span>, Port {stand.server.port}
                {stand.server.verschluesselung ? ` (${stand.server.verschluesselung})` : ''}
                <span className="text-gray-500"> – legt der Administrator fest</span>
              </p>
            )}
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="form-label" htmlFor="smtp-username">Benutzername</label>
                <Input
                  id="smtp-username"
                  value={form.username}
                  onChange={(e) => setForm({ ...form, username: e.target.value })}
                  autoComplete="off"
                  data-testid="smtp-username"
                />
              </div>
              <div>
                <label className="form-label" htmlFor="smtp-password">Passwort</label>
                <Input
                  id="smtp-password"
                  type="password"
                  value={form.password}
                  onChange={(e) => setForm({ ...form, password: e.target.value })}
                  autoComplete="new-password"
                  placeholder={eingerichtet ? '•••••••• (hinterlegt – leer lassen, um es zu behalten)' : ''}
                  data-testid="smtp-password"
                />
              </div>
            </div>
            <div>
              <label className="form-label" htmlFor="smtp-from-address">Absenderadresse</label>
              <Input
                id="smtp-from-address"
                type="email"
                value={form.from_address}
                onChange={(e) => setForm({ ...form, from_address: e.target.value })}
                placeholder={stand.from_address_vorgabe || ''}
                data-testid="smtp-from-address"
              />
              <p className="text-xs text-gray-500 mt-1">Leer = Ihre Anmeldeadresse</p>
            </div>
            <div>
              <label className="flex items-center gap-2 text-sm text-gray-700">
                <input
                  type="checkbox"
                  checked={form.bcc_self}
                  onChange={(e) => setForm({ ...form, bcc_self: e.target.checked })}
                  data-testid="smtp-bcc-self"
                />
                Kopie jeder Mail an mich (BCC)
              </label>
              <p className="text-xs text-gray-500 mt-1">
                Sinnvoll, wenn Ihr Anbieter gesendete Mails nicht von selbst im Ordner „Gesendet“ ablegt.
              </p>
            </div>

            <p className={`text-sm ${status.klasse}`} data-testid="smtp-status">{status.text}</p>
            <p className="text-xs text-gray-500">
              Bei Microsoft 365 und Gmail ist meist ein App-Passwort bzw. die Freischaltung von SMTP nötig.
            </p>

            <div className="flex flex-wrap gap-2">
              <Button type="submit" disabled={speichert || testet} data-testid="smtp-save-btn">
                <Save className="h-4 w-4 mr-2" />
                Speichern
              </Button>
              <Button
                type="button"
                variant="outline"
                onClick={testen}
                disabled={!eingerichtet || geaendert || testet || speichert}
                data-testid="smtp-test-btn"
              >
                <PlugZap className="h-4 w-4 mr-2" />
                {testet ? 'Wird getestet …' : 'Verbindung testen'}
              </Button>
              {entfernenKnopf}
            </div>
          </form>
        )}
      </>
    );
  }

  return (
    <div className="card" data-testid="smtp-card">
      <div className="card-header">
        <h3 className="card-title flex items-center">
          <Send className="h-5 w-5 mr-2" />
          Eigener Mailversand
        </h3>
      </div>
      <div className="card-body space-y-4">
        {signatur ? (
          <section className="space-y-3" data-testid="smtp-abschnitt-signatur">
            <h4 className="text-sm font-semibold text-gray-900">E-Mail-Signatur</h4>
            {signatur}
          </section>
        ) : null}
        {stand ? (
          signatur ? (
            <section className="border-t border-gray-200 pt-4 space-y-4" data-testid="smtp-abschnitt-postfach">
              <h4 className="text-sm font-semibold text-gray-900">Postfach</h4>
              {postfach}
            </section>
          ) : postfach
        ) : null}
      </div>
    </div>
  );
};

export default EigenesPostfachKarte;
