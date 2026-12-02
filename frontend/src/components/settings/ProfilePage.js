import React, { useEffect, useState } from 'react';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { useToast } from '../../hooks/use-toast';
import { User, Mail, Lock, Save } from 'lucide-react';
import AuskunftButton from '../shared/AuskunftButton';
import EigenesPostfachKarte from './EigenesPostfachKarte';
import { ProfilSignaturAbschnitt } from './ProfilSignatur';
import { SALUTATIONS } from '../shared/contactLabels';
import { vertreterKuerzel } from '../../utils/vertreterKuerzel';

const ProfilePage = ({ apiClient, user, onUserUpdate }) => {
  const { toast } = useToast();
  const [loading, setLoading] = useState(false);
  const [profileForm, setProfileForm] = useState({
    first_name: user?.first_name || '',
    last_name: user?.last_name || ''
  });
  const [passwordForm, setPasswordForm] = useState({
    current_password: '',
    new_password: '',
    confirm_password: ''
  });

  // Die E-Mail-Adresse liegt seit AUDIT.md #35 nicht mehr im `localStorage`.
  // Auf dieser einen Seite wird sie gebraucht — sie ist die Anmeldekennung —,
  // also wird sie hier geholt. `GET /users/{id}` ist fuer den eigenen Zugang
  // erlaubt.
  const [email, setEmail] = useState('');
  // Die E-Mail-Signatur (CLAUDE.md §5.9c) kommt aus demselben Abruf. Die
  // Antwort geht unverändert an den Abschnitt in der Karte „Eigener
  // Mailversand“, der eigenen Zustand führt und selbst speichert
  // (`ProfilSignatur.jsx`) – kein zweiter Abruf, kein geteilter Zustand.
  const [signaturDaten, setSignaturDaten] = useState(null);
  // Die Anrede steht in der Unterschrift des Mahnbriefs (CLAUDE.md §5.6c).
  const [anrede, setAnrede] = useState('');
  // Durchwahl und Funktion stehen im Kopf und in der Unterschrift des
  // Angebots-PDFs (CLAUDE.md §5.5i).
  const [durchwahl, setDurchwahl] = useState('');
  const [funktion, setFunktion] = useState('');
  useEffect(() => {
    if (!user?.id) return;
    let abgebrochen = false;
    apiClient.get(`/users/${user.id}`)
      .then((res) => {
        if (abgebrochen) return;
        setEmail(res.data?.email || '');
        setSignaturDaten(res.data || {});
        setAnrede(res.data?.salutation || '');
        setDurchwahl(res.data?.phone || '');
        setFunktion(res.data?.job_title || '');
      })
      .catch(() => { /* Ohne Adresse bleibt das Feld leer - kein Grund fuer einen Fehler. */ });
    return () => { abgebrochen = true; };
  }, [apiClient, user?.id]);

  const handleProfileSave = async (e) => {
    e.preventDefault();
    setLoading(true);
    try {
      // `PUT /users/{id}` ist Admin-only — für einen Mitarbeiter endete das
      // Speichern hier immer in einem 403 (AUDIT.md #22). Der eigene Name
      // läuft über `PATCH /users/me`, Rolle und Rechte bleiben dort außen vor.
      // Die Signatur geht hier bewusst nicht mit: sie speichert in der Karte
      // „Eigener Mailversand“ selbst, und der beim Laden gelesene Stand
      // überschriebe sonst eine inzwischen gespeicherte.
      const res = await apiClient.patch('/users/me', {
        first_name: profileForm.first_name,
        last_name: profileForm.last_name,
        salutation: anrede || null,
        phone: durchwahl.trim() || null,
        job_title: funktion.trim() || null
      });
      setAnrede(res.data?.salutation || '');
      setDurchwahl(res.data?.phone || '');
      setFunktion(res.data?.job_title || '');
      if (onUserUpdate) onUserUpdate({ first_name: profileForm.first_name, last_name: profileForm.last_name });
      toast({ title: "Erfolg", description: "Profil gespeichert" });
    } catch (error) {
      toast({ title: "Fehler", description: error.response?.data?.detail || "Profil konnte nicht gespeichert werden", variant: "destructive" });
    } finally {
      setLoading(false);
    }
  };

  const handlePasswordChange = async (e) => {
    e.preventDefault();
    if (passwordForm.new_password !== passwordForm.confirm_password) {
      toast({ title: "Fehler", description: "Passwörter stimmen nicht überein", variant: "destructive" });
      return;
    }
    // Muss zu backend/routes/auth.py::MIN_PASSWORD_LENGTH passen.
    if (passwordForm.new_password.length < 12) {
      toast({ title: "Fehler", description: "Passwort muss mindestens 12 Zeichen lang sein", variant: "destructive" });
      return;
    }
    setLoading(true);
    try {
      // Bis 2026-09-09 stand hier nur der Erfolgs-Toast: das Formular hat nie
      // etwas gesendet, es gab gar keinen Endpunkt dafuer. Wer sein Passwort
      // fuer geaendert hielt, benutzte weiter das alte.
      const res = await apiClient.post('/auth/change-password', {
        current_password: passwordForm.current_password,
        new_password: passwordForm.new_password
      });
      // Der Wechsel beendet alle bisherigen Sitzungen (AUDIT.md #80), auch
      // diese. Der Server schickt dafür ein neues Token mit - ohne es flöge
      // man beim nächsten Klick auf die Anmeldeseite.
      if (res.data?.access_token) {
        localStorage.setItem('token', res.data.access_token);
      }
      toast({ title: "Erfolg", description: "Passwort erfolgreich geändert. Andere angemeldete Geräte sind abgemeldet." });
      setPasswordForm({ current_password: '', new_password: '', confirm_password: '' });
    } catch (error) {
      toast({ title: "Fehler", description: error.response?.data?.detail || "Passwort konnte nicht geändert werden", variant: "destructive" });
    } finally {
      setLoading(false);
    }
  };

  // Dasselbe Kürzel wie in der Spalte „Vertreter“ der Übersichten, aus dem
  // Formular (also schon beim Tippen) und der geladenen Adresse.
  // Die Server-Vorschau einer Signatur ist ein POST im Modul `settings`
  // (CLAUDE.md §5.8: bearbeiten) – ohne dieses Recht nur der Hinweis.
  const darfSignaturVorschau = user?.role === 'admin' || user?.permissions?.can_edit_settings === true;

  const shortName = vertreterKuerzel({ ...profileForm, email }) || '–';

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Mein Profil</h1>
        <p className="text-gray-600">Verwalten Sie Ihre persönlichen Einstellungen</p>
      </div>

      <div className="card">
        <div className="card-header">
          <h3 className="card-title flex items-center">
            <User className="h-5 w-5 mr-2" />
            Benutzer-Informationen
          </h3>
        </div>
        <div className="card-body">
          <form onSubmit={handleProfileSave} className="space-y-4">
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="form-label">E-Mail</label>
                <div className="flex items-center space-x-2 text-gray-900 mt-1">
                  <Mail className="h-4 w-4 text-gray-400" />
                  <span>{email || '—'}</span>
                </div>
              </div>
              <div>
                <label className="form-label">Rolle</label>
                <div className="mt-1">
                  <span className={`inline-block px-3 py-1 rounded-full text-sm font-medium ${
                    user?.role === 'admin' ? 'bg-purple-100 text-purple-800' : 'bg-blue-100 text-blue-800'
                  }`}>
                    {user?.role === 'admin' ? 'Administrator' : 'Mitarbeiter'}
                  </span>
                </div>
              </div>
              <div>
                <label className="form-label">Vorname</label>
                <Input
                  value={profileForm.first_name}
                  onChange={(e) => setProfileForm({ ...profileForm, first_name: e.target.value })}
                  placeholder="Vorname eingeben"
                  data-testid="profile-first-name"
                />
              </div>
              <div>
                <label className="form-label">Nachname</label>
                <Input
                  value={profileForm.last_name}
                  onChange={(e) => setProfileForm({ ...profileForm, last_name: e.target.value })}
                  placeholder="Nachname eingeben"
                  data-testid="profile-last-name"
                />
              </div>
            </div>
            <div className="grid grid-cols-3 gap-4">
              <div>
                <label className="form-label" htmlFor="profile-salutation">Anrede</label>
                <select
                  id="profile-salutation"
                  value={anrede}
                  onChange={(e) => setAnrede(e.target.value)}
                  className="w-full border border-gray-300 rounded-md px-3 py-2"
                  data-testid="profile-salutation"
                >
                  <option value="">–</option>
                  {SALUTATIONS.map((s) => <option key={s.value} value={s.value}>{s.label}</option>)}
                </select>
                <p className="text-xs text-gray-500 mt-1">
                  Steht in der Unterschrift des Mahnbriefs („Frau N. Muster“); ohne Anrede Vor- und Nachname.
                </p>
              </div>
              <div>
                <label className="form-label" htmlFor="profile-phone">Telefon (Durchwahl)</label>
                <Input
                  id="profile-phone"
                  value={durchwahl}
                  onChange={(e) => setDurchwahl(e.target.value)}
                  maxLength={40}
                  placeholder="+49 451 880523-14"
                  data-testid="profile-phone"
                />
                <p className="text-xs text-gray-500 mt-1">
                  Steht im Kopf des Angebots-PDFs; leer = Telefon aus den Firmendaten.
                </p>
              </div>
              <div>
                <label className="form-label" htmlFor="profile-job-title">Funktion</label>
                <Input
                  id="profile-job-title"
                  value={funktion}
                  onChange={(e) => setFunktion(e.target.value)}
                  maxLength={60}
                  placeholder="Verkauf / Sales"
                  data-testid="profile-job-title"
                />
                <p className="text-xs text-gray-500 mt-1">
                  Steht in der Unterschrift des Angebots-PDFs hinter dem Namen.
                </p>
              </div>
            </div>
            <div className="flex items-center gap-4">
              <Button type="submit" disabled={loading} data-testid="save-profile-btn">
                <Save className="h-4 w-4 mr-2" />
                Profil speichern
              </Button>
              <span className="text-sm text-gray-500">
                Vertreter-Kürzel: 
                <span className="inline-flex items-center justify-center w-7 h-7 rounded-full bg-primary/10 text-primary text-xs font-bold">{shortName}</span>
              </span>
            </div>
          </form>
        </div>
      </div>

      {/* Versand über das eigene Postfach (CLAUDE.md §5.9a) – lädt und
          speichert selbst, die Profilseite bleibt schlank. Oben darin die
          E-Mail-Signatur mit eigenem Knopf „Signatur speichern“. */}
      <EigenesPostfachKarte
        apiClient={apiClient}
        signatur={signaturDaten ? (
          <ProfilSignaturAbschnitt
            apiClient={apiClient}
            daten={signaturDaten}
            darfVorschau={darfSignaturVorschau}
          />
        ) : null}
      />

      <div className="card">
        <div className="card-header">
          <h3 className="card-title flex items-center">
            <Lock className="h-5 w-5 mr-2" />
            Passwort ändern
          </h3>
        </div>
        <div className="card-body">
          <form onSubmit={handlePasswordChange} className="space-y-4">
            <div>
              <label className="form-label">Aktuelles Passwort</label>
              <Input type="password" value={passwordForm.current_password} onChange={(e) => setPasswordForm({ ...passwordForm, current_password: e.target.value })} required />
            </div>
            <div>
              <label className="form-label">Neues Passwort</label>
              <Input type="password" value={passwordForm.new_password} onChange={(e) => setPasswordForm({ ...passwordForm, new_password: e.target.value })} required />
            </div>
            <div>
              <label className="form-label">Passwort bestätigen</label>
              <Input type="password" value={passwordForm.confirm_password} onChange={(e) => setPasswordForm({ ...passwordForm, confirm_password: e.target.value })} required />
            </div>
            <Button type="submit" disabled={loading}>
              <Save className="h-4 w-4 mr-2" />
              Passwort ändern
            </Button>
          </form>
        </div>
      </div>

      {/* Selbstauskunft nach Art. 15 DSGVO (AUDIT.md #39). `nurAdmin={false}`:
          das ist das Recht dieser Person auf ihre eigenen Daten, dafuer
          braucht sie keine Administratorrolle. */}
      {user?.id && (
        <div className="card">
          <div className="card-body space-y-3">
            <h2 className="text-lg font-semibold">Meine Daten</h2>
            <p className="text-sm text-gray-600">
              Alles, was diese Anwendung zu Ihnen gespeichert hat, als
              JSON-Datei — Zugang, Rechte und die Belege, die Sie angelegt oder
              bearbeitet haben. Enthalten sind auch die Angaben nach Art. 15
              DSGVO (Empfänger, Speicherdauer) und eine Liste dessen, was die
              Auskunft nicht erfassen kann.
            </p>
            <AuskunftButton
              pfad={`/users/${user.id}/export`}
              nurAdmin={false}
              beschriftung="Meine Daten herunterladen"
            />
          </div>
        </div>
      )}
    </div>
  );
};

export default ProfilePage;
