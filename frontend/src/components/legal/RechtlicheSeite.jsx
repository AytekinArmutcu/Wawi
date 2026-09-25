import React from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeft, Package, Mail, Phone, Globe } from 'lucide-react';
import { firmierung } from './useBetreiber';

// Gemeinsamer Rahmen für Impressum und Datenschutzerklärung (AUDIT.md #121).

export const Abschnitt = ({ titel, children }) => (
  <section className="mb-10">
    <h2 className="text-xl font-semibold text-gray-900 mb-4 pb-2 border-b border-gray-200">
      {titel}
    </h2>
    <div className="space-y-3 text-gray-700">{children}</div>
  </section>
);

// Anschrift und Kontakt des Betreibers, so wie sie in den Firmendaten stehen.
export const BetreiberAngaben = ({ betreiber, mitKontakt = true }) => (
  <div className="bg-gray-50 rounded-lg p-4" data-testid="betreiber-angaben">
    <p className="font-semibold">{firmierung(betreiber)}</p>
    <p>{betreiber.street}</p>
    <p>{[betreiber.postal_code, betreiber.city].filter(Boolean).join(' ')}</p>
    {betreiber.country && <p>{betreiber.country}</p>}
    {mitKontakt && (
      <div className="mt-3 space-y-1">
        {betreiber.phone && (
          <p className="flex items-center">
            <Phone className="h-4 w-4 text-gray-400 mr-2" />
            <a href={`tel:${betreiber.phone.replace(/[^\d+]/g, '')}`} className="text-[#86154B] hover:underline">
              {betreiber.phone}
            </a>
          </p>
        )}
        {betreiber.email && (
          <p className="flex items-center">
            <Mail className="h-4 w-4 text-gray-400 mr-2" />
            <a href={`mailto:${betreiber.email}`} className="text-[#86154B] hover:underline">
              {betreiber.email}
            </a>
          </p>
        )}
        {betreiber.website && (
          <p className="flex items-center">
            <Globe className="h-4 w-4 text-gray-400 mr-2" />
            {betreiber.website}
          </p>
        )}
      </div>
    )}
  </div>
);

// Solange keine Firmendaten hinterlegt sind, sagt die Seite das - statt eine
// fremde Adresse als Verantwortlichen zu nennen.
export const BetreiberFehlt = ({ fehler }) => (
  <div className="bg-amber-50 border border-amber-200 rounded-lg p-4 text-amber-900" data-testid="betreiber-fehlt">
    {fehler
      ? 'Die Angaben des Betreibers konnten nicht geladen werden. Bitte später erneut versuchen.'
      : 'Die Angaben des Betreibers sind noch nicht hinterlegt. Ein Administrator trägt sie unter Einstellungen → Unternehmen ein.'}
  </div>
);

const RechtlicheSeite = ({ titel, untertitel, children }) => (
  <div className="min-h-screen bg-gray-50">
    <nav className="bg-white border-b border-gray-200">
      <div className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="flex justify-between items-center h-16">
          <Link to="/" className="flex items-center space-x-3">
            <div className="w-10 h-10 bg-[#86154B] rounded-lg flex items-center justify-center">
              <Package className="h-6 w-6 text-white" />
            </div>
            <span className="text-xl font-bold text-gray-900">Business Central</span>
          </Link>
          <Link to="/" className="flex items-center text-gray-600 hover:text-gray-900 transition-colors">
            <ArrowLeft className="h-4 w-4 mr-2" />
            Zurück
          </Link>
        </div>
      </div>
    </nav>

    <main className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8 py-12">
      <div className="bg-white rounded-2xl shadow-sm border border-gray-200 p-8 sm:p-12">
        <h1 className="text-3xl sm:text-4xl font-bold text-gray-900 mb-2">{titel}</h1>
        {untertitel && <p className="text-gray-600 mb-8">{untertitel}</p>}
        {!untertitel && <div className="mb-8" />}
        {children}
      </div>
    </main>

    <footer className="bg-white border-t border-gray-200 py-6 mt-12">
      <div className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8 text-center text-sm text-gray-500">
        <div className="space-x-4">
          <Link to="/impressum" className="hover:text-gray-700">Impressum</Link>
          <Link to="/datenschutz" className="hover:text-gray-700">Datenschutz</Link>
        </div>
      </div>
    </footer>
  </div>
);

export default RechtlicheSeite;
