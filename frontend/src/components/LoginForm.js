import React, { useState } from 'react';
import { AlertCircle, Lock, Mail } from 'lucide-react';
import { Firmenlogo, useFirmenauftritt } from './shared/firmenauftritt';

/**
 * Anmeldung.
 *
 * Hier stand bis 2026-09-09 zusätzlich eine **Selbstregistrierung** mit einem
 * Auswahlfeld „Rolle: Mitarbeiter / Administrator". Das Backend übernahm die
 * Rolle ungeprüft (`POST /auth/register` ohne Auth) — auf einem Server unter
 * öffentlicher Domain genügte damit ein einziger Aufruf für Vollzugriff.
 *
 * Zugänge legt jetzt ein Admin unter Einstellungen → Mitarbeiter an; den
 * allerersten erzeugt `backend/scripts/create_admin.py` auf dem Server.
 */
const LoginForm = ({ onLogin, apiClient }) => {
  const [formData, setFormData] = useState({ email: '', password: '' });
  const [error, setError] = useState('');
  const { name: firmenname, logo: firmenlogo } = useFirmenauftritt();

  // Der Response-Interceptor meldet bei einem abgelaufenen Token ab und
  // schickt hierher zurueck (AUDIT.md #36). Ohne diesen Hinweis staende der
  // Nutzer wortlos wieder vor der Anmeldung und hielte es fuer einen Fehler.
  const sitzungAbgelaufen =
    typeof window !== 'undefined' &&
    new URLSearchParams(window.location.search).get('sitzung') === 'abgelaufen';
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError('');

    try {
      const response = await apiClient.post('/auth/login', formData);
      onLogin(response.data.access_token, response.data.user);
    } catch (err) {
      setError(err.response?.data?.detail || 'Ein Fehler ist aufgetreten');
    } finally {
      setLoading(false);
    }
  };

  const handleChange = (e) => {
    setFormData({
      ...formData,
      [e.target.name]: e.target.value
    });
  };

  return (
    <div className="min-h-screen bg-gray-50 flex items-center justify-center py-12 px-4 sm:px-6 lg:px-8">
      <div className="max-w-md w-full space-y-8">
        <div className="text-center">
          <Firmenlogo
            logo={firmenlogo}
            alt={firmenname || 'Firmenlogo'}
            className="mx-auto h-16 max-w-[240px]"
            fallbackClassName="mx-auto h-16 w-16"
          />
          {/* Mit Firmenlogo steht kein Produktname daneben (Entscheidung 2026-11-27). */}
          {!firmenlogo && (
            <h2 className="mt-6 text-3xl font-bold text-gray-900">
              Business Central
            </h2>
          )}
          <p className={`${firmenlogo ? 'mt-6' : 'mt-2'} text-sm text-gray-600`}>
            Warenwirtschaftssystem für deutsche Unternehmen
          </p>
        </div>

        <div className="card">
          <div className="card-body">
            <h3 className="text-lg font-semibold text-gray-900 mb-6 text-center">
              Anmelden
            </h3>

            {sitzungAbgelaufen && !error && (
              <div className="mb-4 p-3 bg-amber-50 border border-amber-200 rounded-md flex items-center text-amber-800"
                   data-testid="session-expired-hint">
                <AlertCircle className="h-4 w-4 mr-2" />
                Ihre Sitzung ist abgelaufen. Bitte melden Sie sich erneut an.
              </div>
            )}

            {error && (
              <div className="mb-4 p-3 bg-red-50 border border-red-200 rounded-md flex items-center text-red-700">
                <AlertCircle className="h-4 w-4 mr-2" />
                {error}
              </div>
            )}

            <form onSubmit={handleSubmit} className="space-y-4">
              <div className="form-group">
                <label htmlFor="email" className="form-label">
                  <Mail className="inline h-4 w-4 mr-1" />
                  E-Mail-Adresse
                </label>
                <input
                  id="email"
                  name="email"
                  type="email"
                  required
                  autoComplete="username"
                  className="form-input"
                  placeholder="ihre@email.de"
                  value={formData.email}
                  onChange={handleChange}
                />
              </div>

              <div className="form-group">
                <label htmlFor="password" className="form-label">
                  <Lock className="inline h-4 w-4 mr-1" />
                  Passwort
                </label>
                <input
                  id="password"
                  name="password"
                  type="password"
                  required
                  autoComplete="current-password"
                  className="form-input"
                  placeholder="••••••••"
                  value={formData.password}
                  onChange={handleChange}
                />
              </div>

              <button
                type="submit"
                className="btn btn-primary btn-lg w-full"
                disabled={loading}
              >
                {loading && <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-white mr-2"></div>}
                Anmelden
              </button>
            </form>

            <p className="mt-6 text-center text-sm text-gray-500">
              Sie haben noch keinen Zugang? Ihr Administrator legt ihn unter
              {' '}Einstellungen → Mitarbeiter an.
            </p>
          </div>
        </div>

        <div className="text-center text-sm text-gray-500">
          <p>Professionelle Warenwirtschaft • Sicher • DSGVO-konform</p>
        </div>
      </div>
    </div>
  );
};

export default LoginForm;
