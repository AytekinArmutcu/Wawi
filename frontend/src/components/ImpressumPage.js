import React from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeft, Package, Mail, Phone, MapPin, ExternalLink } from 'lucide-react';

const ImpressumPage = () => {
  return (
    <div className="min-h-screen bg-gray-50">
      {/* Navigation */}
      <nav className="bg-white border-b border-gray-200">
        <div className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex justify-between items-center h-16">
            <Link to="/" className="flex items-center space-x-3">
              <div className="w-10 h-10 bg-[#86154B] rounded-lg flex items-center justify-center">
                <Package className="h-6 w-6 text-white" />
              </div>
              <span className="text-xl font-bold text-gray-900">Business Central</span>
            </Link>
            <Link 
              to="/" 
              className="flex items-center text-gray-600 hover:text-gray-900 transition-colors"
            >
              <ArrowLeft className="h-4 w-4 mr-2" />
              Zurück
            </Link>
          </div>
        </div>
      </nav>

      {/* Content */}
      <main className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8 py-12">
        <div className="bg-white rounded-2xl shadow-sm border border-gray-200 p-8 sm:p-12">
          <h1 className="text-3xl sm:text-4xl font-bold text-gray-900 mb-8">Impressum</h1>

          {/* Angaben gemäß § 5 TMG */}
          <section className="mb-10">
            <h2 className="text-xl font-semibold text-gray-900 mb-4 pb-2 border-b border-gray-200">
              Angaben gemäß § 5 TMG
            </h2>
            <div className="space-y-2 text-gray-700">
              <p className="font-semibold text-lg">Aytekin Armutcu</p>
              <p>Kleingewerbetreibender</p>
              <p>Dienstleister für Webentwicklung & KI-Automatisierung</p>
              <div className="flex items-start mt-4">
                <MapPin className="h-5 w-5 text-gray-400 mr-3 mt-0.5 flex-shrink-0" />
                <div>
                  <p>Gahlensche Str. 143</p>
                  <p>44809 Bochum</p>
                  <p>Deutschland</p>
                </div>
              </div>
            </div>
          </section>

          {/* Kontakt */}
          <section className="mb-10">
            <h2 className="text-xl font-semibold text-gray-900 mb-4 pb-2 border-b border-gray-200">
              Kontakt
            </h2>
            <div className="space-y-3 text-gray-700">
              <p className="font-medium">Aytekin Armutcu</p>
              <div className="flex items-center">
                <Phone className="h-5 w-5 text-gray-400 mr-3" />
                <a href="tel:+4915906482427" className="text-[#86154B] hover:text-blue-700">
                  +49 (0) 1590 6482427
                </a>
              </div>
              <div className="flex items-center">
                <Mail className="h-5 w-5 text-gray-400 mr-3" />
                <a href="mailto:info@aytekin-armutcu.de" className="text-[#86154B] hover:text-blue-700">
                  info@aytekin-armutcu.de
                </a>
              </div>
            </div>
          </section>

          {/* Umsatzsteuer-ID */}
          <section className="mb-10">
            <h2 className="text-xl font-semibold text-gray-900 mb-4 pb-2 border-b border-gray-200">
              Umsatzsteuer-ID
            </h2>
            <p className="text-gray-700">
              Nicht vorhanden – Nutzung der Kleinunternehmerregelung gemäß § 19 UStG.
            </p>
          </section>

          {/* Verantwortlich für den Inhalt */}
          <section className="mb-10">
            <h2 className="text-xl font-semibold text-gray-900 mb-4 pb-2 border-b border-gray-200">
              Verantwortlich für den Inhalt nach § 55 Abs. 2 RStV
            </h2>
            <div className="space-y-2 text-gray-700">
              <p className="font-medium">Aytekin Armutcu</p>
              <p>Gahlensche Str. 143</p>
              <p>44809 Bochum</p>
              <div className="flex items-center mt-2">
                <Mail className="h-5 w-5 text-gray-400 mr-3" />
                <a href="mailto:info@aytekin-armutcu.de" className="text-[#86154B] hover:text-blue-700">
                  info@aytekin-armutcu.de
                </a>
              </div>
            </div>
          </section>

          {/* EU-Streitschlichtung */}
          <section className="mb-10">
            <h2 className="text-xl font-semibold text-gray-900 mb-4 pb-2 border-b border-gray-200">
              EU-Streitschlichtung
            </h2>
            <p className="text-gray-700 mb-3">
              Die Europäische Kommission stellt eine Plattform zur Online-Streitbeilegung (OS) bereit:
            </p>
            <a 
              href="https://ec.europa.eu/consumers/odr/" 
              target="_blank" 
              rel="noopener noreferrer"
              className="inline-flex items-center text-[#86154B] hover:text-blue-700"
            >
              https://ec.europa.eu/consumers/odr/
              <ExternalLink className="h-4 w-4 ml-2" />
            </a>
            <p className="text-gray-700 mt-3">
              Unsere E-Mail-Adresse finden Sie oben im Impressum.
            </p>
          </section>

          {/* Verbraucherstreitbeilegung */}
          <section className="mb-10">
            <h2 className="text-xl font-semibold text-gray-900 mb-4 pb-2 border-b border-gray-200">
              Verbraucherstreitbeilegung / Universalschlichtungsstelle
            </h2>
            <p className="text-gray-700">
              Wir sind nicht bereit oder verpflichtet, an Streitbeilegungsverfahren vor einer 
              Verbraucherschlichtungsstelle teilzunehmen.
            </p>
          </section>

          {/* Haftung für Inhalte */}
          <section className="mb-10">
            <h2 className="text-xl font-semibold text-gray-900 mb-4 pb-2 border-b border-gray-200">
              Haftung für Inhalte
            </h2>
            <p className="text-gray-700">
              Als Diensteanbieter sind wir gemäß § 7 Abs. 1 TMG für eigene Inhalte auf diesen 
              Seiten nach den allgemeinen Gesetzen verantwortlich. Nach §§ 8 bis 10 TMG sind 
              wir als Diensteanbieter jedoch nicht unter der Verpflichtung, übermittelte oder 
              gespeicherte fremde Informationen zu überwachen oder nach Umständen zu forschen, 
              die auf eine rechtswidrige Tätigkeit hinweisen.
            </p>
          </section>

          {/* Haftung für Links */}
          <section className="mb-10">
            <h2 className="text-xl font-semibold text-gray-900 mb-4 pb-2 border-b border-gray-200">
              Haftung für Links
            </h2>
            <p className="text-gray-700">
              Unser Angebot enthält Links zu externen Websites Dritter, auf deren Inhalte wir 
              keinen Einfluss haben. Deshalb können wir für diese fremden Inhalte auch keine 
              Gewähr übernehmen. Für die Inhalte der verlinkten Seiten ist stets der jeweilige 
              Anbieter oder Betreiber der Seiten verantwortlich.
            </p>
          </section>

          {/* Urheberrecht */}
          <section>
            <h2 className="text-xl font-semibold text-gray-900 mb-4 pb-2 border-b border-gray-200">
              Urheberrecht
            </h2>
            <p className="text-gray-700">
              Die durch die Seitenbetreiber erstellten Inhalte und Werke auf diesen Seiten 
              unterliegen dem deutschen Urheberrecht. Die Vervielfältigung, Bearbeitung, 
              Verbreitung und jede Art der Verwertung außerhalb der Grenzen des Urheberrechtes 
              bedürfen der schriftlichen Zustimmung des jeweiligen Autors bzw. Erstellers.
            </p>
          </section>
        </div>

        {/* Back Link */}
        <div className="mt-8 text-center">
          <Link 
            to="/" 
            className="inline-flex items-center text-[#86154B] hover:text-blue-700 font-medium"
          >
            <ArrowLeft className="h-4 w-4 mr-2" />
            Zurück zur Startseite
          </Link>
        </div>
      </main>

      {/* Footer */}
      <footer className="bg-white border-t border-gray-200 py-6 mt-12">
        <div className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8 text-center text-sm text-gray-500">
          <p>© {new Date().getFullYear()} Business Central. Alle Rechte vorbehalten.</p>
          <div className="mt-2 space-x-4">
            <Link to="/impressum" className="hover:text-gray-700">Impressum</Link>
            <Link to="/datenschutz" className="hover:text-gray-700">Datenschutz</Link>
          </div>
        </div>
      </footer>
    </div>
  );
};

export default ImpressumPage;
