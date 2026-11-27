import React from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { 
  BarChart3, 
  Package, 
  Users, 
  FileText, 
  ShoppingCart, 
  Truck,
  Shield,
  Zap,
  CheckCircle,
  ArrowRight
} from 'lucide-react';
import useBetreiber, { firmierung } from './legal/useBetreiber';
import { Firmenlogo, useFirmenauftritt } from './shared/firmenauftritt';

const LandingPage = () => {
  const navigate = useNavigate();
  // Kontakt ist der Betreiber, nicht der Entwickler (AUDIT.md #121).
  const { betreiber } = useBetreiber();
  const { name: firmenname, logo: firmenlogo } = useFirmenauftritt();

  const features = [
    {
      icon: ShoppingCart,
      title: 'Einkauf & Verkauf',
      description: 'Verwalten Sie Anfragen, Angebote und Bestellungen in einem integrierten System.'
    },
    {
      icon: Package,
      title: 'Produktverwaltung',
      description: 'Produkte mit Artikeln, Eigenschaften und automatischer Preiskalkulation.'
    },
    {
      icon: Users,
      title: 'Kunden & Lieferanten',
      description: 'Zentrale Verwaltung aller Geschäftspartner mit vollständiger Historie.'
    },
    {
      icon: FileText,
      title: 'Dokumentengenerierung',
      description: 'Automatische PDF-Erstellung für Angebote, Bestellungen und mehr.'
    },
    {
      icon: Truck,
      title: 'Logistik',
      description: 'Liefertermine, Versandplanung und Bestandsüberwachung.'
    },
    {
      icon: BarChart3,
      title: 'Buchhaltung',
      description: 'Übersichtliche Finanzauswertungen und Provisionsberechnung.'
    }
  ];

  const benefits = [
    'Alle Geschäftsprozesse in einer Anwendung',
    'Automatisierte Workflows sparen Zeit',
    'Übersichtliche Dashboards für schnelle Entscheidungen',
    'Sichere Datenverwaltung nach DSGVO',
    'Anpassbar an Ihre Unternehmensprozesse',
    'Professionelle Dokumentenvorlagen'
  ];

  return (
    <div className="min-h-screen bg-white">
      {/* Navigation */}
      <nav className="fixed top-0 left-0 right-0 bg-white/95 backdrop-blur-sm z-50 border-b border-gray-100">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex justify-between items-center h-16">
            <div className="flex items-center space-x-3">
              <Firmenlogo
                logo={firmenlogo}
                alt={firmenname || 'Firmenlogo'}
                className="h-10 max-w-[160px]"
                fallbackClassName="h-10 w-10"
              />
              {/* Mit Firmenlogo steht es allein, wie in der Seitenleiste. */}
              {!firmenlogo && (
                <div>
                  <span className="text-xl font-bold text-gray-900">Business Central</span>
                  <span className="hidden sm:inline text-sm text-gray-500 ml-2">Warenwirtschaft</span>
                </div>
              )}
            </div>
            <div className="flex items-center space-x-4">
              <Link to="/impressum" className="text-sm text-gray-600 hover:text-gray-900 hidden sm:block">
                Impressum
              </Link>
              <Link to="/datenschutz" className="text-sm text-gray-600 hover:text-gray-900 hidden sm:block">
                Datenschutz
              </Link>
              <button
                onClick={() => navigate('/login')}
                className="px-5 py-2.5 bg-[#86154B] text-white rounded-lg font-medium hover:bg-[#6e1140] transition-colors flex items-center"
              >
                Anmelden
                <ArrowRight className="ml-2 h-4 w-4" />
              </button>
            </div>
          </div>
        </div>
      </nav>

      {/* Hero Section */}
      <section className="pt-32 pb-20 px-4 sm:px-6 lg:px-8 bg-gradient-to-br from-blue-50 via-white to-indigo-50">
        <div className="max-w-7xl mx-auto">
          <div className="text-center max-w-4xl mx-auto">
            <div className="inline-flex items-center px-4 py-2 bg-blue-100 text-blue-700 rounded-full text-sm font-medium mb-6">
              <Zap className="h-4 w-4 mr-2" />
              Effiziente Warenwirtschaft für Ihr Unternehmen
            </div>
            <h1 className="text-4xl sm:text-5xl lg:text-6xl font-bold text-gray-900 mb-6 leading-tight">
              Ihre Geschäftsprozesse.
              <span className="text-[#86154B]"> Intelligent verwaltet.</span>
            </h1>
            <p className="text-lg sm:text-xl text-gray-600 mb-10 max-w-2xl mx-auto">
              Business Central vereint Einkauf, Verkauf, Lagerverwaltung und Buchhaltung 
              in einer leistungsstarken Plattform. Steigern Sie Ihre Effizienz und behalten Sie 
              den Überblick über alle Geschäftsprozesse.
            </p>
            <div className="flex flex-col sm:flex-row items-center justify-center gap-4">
              <button
                onClick={() => navigate('/login')}
                className="w-full sm:w-auto px-8 py-4 bg-[#86154B] text-white rounded-xl font-semibold text-lg hover:bg-[#6e1140] transition-all shadow-lg shadow-blue-600/30 hover:shadow-xl hover:shadow-blue-600/40 flex items-center justify-center"
              >
                Jetzt starten
                <ArrowRight className="ml-2 h-5 w-5" />
              </button>
              <a
                href="#features"
                className="w-full sm:w-auto px-8 py-4 bg-white text-gray-700 rounded-xl font-semibold text-lg hover:bg-gray-50 transition-all border border-gray-200 flex items-center justify-center"
              >
                Funktionen entdecken
              </a>
            </div>
          </div>

          {/* Stats */}
          <div className="mt-20 grid grid-cols-2 md:grid-cols-4 gap-8 max-w-4xl mx-auto">
            {[
              { value: '100%', label: 'Daten in Deutschland' },
              { value: '24/7', label: 'Verfügbarkeit' },
              { value: 'DSGVO', label: 'Konform' },
              { value: '∞', label: 'Skalierbar' }
            ].map((stat, index) => (
              <div key={index} className="text-center">
                <div className="text-3xl sm:text-4xl font-bold text-[#86154B]">{stat.value}</div>
                <div className="text-sm text-gray-600 mt-1">{stat.label}</div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Features Section */}
      <section id="features" className="py-20 px-4 sm:px-6 lg:px-8 bg-white">
        <div className="max-w-7xl mx-auto">
          <div className="text-center mb-16">
            <h2 className="text-3xl sm:text-4xl font-bold text-gray-900 mb-4">
              Alles was Sie brauchen
            </h2>
            <p className="text-lg text-gray-600 max-w-2xl mx-auto">
              Eine umfassende Lösung für alle Bereiche Ihrer Warenwirtschaft
            </p>
          </div>

          <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-8">
            {features.map((feature, index) => {
              const Icon = feature.icon;
              return (
                <div 
                  key={index}
                  className="p-6 bg-gray-50 rounded-2xl hover:bg-blue-50 transition-colors group"
                >
                  <div className="w-12 h-12 bg-blue-100 rounded-xl flex items-center justify-center mb-4 group-hover:bg-blue-200 transition-colors">
                    <Icon className="h-6 w-6 text-[#86154B]" />
                  </div>
                  <h3 className="text-xl font-semibold text-gray-900 mb-2">
                    {feature.title}
                  </h3>
                  <p className="text-gray-600">
                    {feature.description}
                  </p>
                </div>
              );
            })}
          </div>
        </div>
      </section>

      {/* Benefits Section */}
      <section className="py-20 px-4 sm:px-6 lg:px-8 bg-gradient-to-br from-blue-600 to-indigo-700">
        <div className="max-w-7xl mx-auto">
          <div className="grid lg:grid-cols-2 gap-12 items-center">
            <div>
              <h2 className="text-3xl sm:text-4xl font-bold text-white mb-6">
                Warum Business Central?
              </h2>
              <p className="text-lg text-blue-100 mb-8">
                Unsere Plattform wurde speziell für mittelständische Unternehmen entwickelt, 
                die ihre Prozesse digitalisieren und optimieren möchten.
              </p>
              <ul className="space-y-4">
                {benefits.map((benefit, index) => (
                  <li key={index} className="flex items-start">
                    <CheckCircle className="h-6 w-6 text-green-400 mr-3 flex-shrink-0 mt-0.5" />
                    <span className="text-white">{benefit}</span>
                  </li>
                ))}
              </ul>
            </div>
            <div className="bg-white/10 backdrop-blur-sm rounded-2xl p-8 border border-white/20">
              <div className="flex items-center mb-6">
                <Shield className="h-8 w-8 text-green-400 mr-3" />
                <span className="text-xl font-semibold text-white">Sicherheit garantiert</span>
              </div>
              <p className="text-blue-100 mb-6">
                Ihre Daten werden ausschließlich auf deutschen Servern gespeichert 
                und nach höchsten Sicherheitsstandards verschlüsselt.
              </p>
              <div className="grid grid-cols-2 gap-4 text-center">
                <div className="bg-white/10 rounded-lg p-4">
                  <div className="text-2xl font-bold text-white">SSL</div>
                  <div className="text-sm text-blue-200">Verschlüsselung</div>
                </div>
                <div className="bg-white/10 rounded-lg p-4">
                  <div className="text-2xl font-bold text-white">2FA</div>
                  <div className="text-sm text-blue-200">Optional</div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* CTA Section */}
      <section className="py-20 px-4 sm:px-6 lg:px-8 bg-gray-50">
        <div className="max-w-4xl mx-auto text-center">
          <h2 className="text-3xl sm:text-4xl font-bold text-gray-900 mb-4">
            Bereit durchzustarten?
          </h2>
          <p className="text-lg text-gray-600 mb-8">
            Melden Sie sich an und entdecken Sie, wie Business Central 
            Ihre Geschäftsprozesse revolutionieren kann.
          </p>
          <button
            onClick={() => navigate('/login')}
            className="px-10 py-4 bg-[#86154B] text-white rounded-xl font-semibold text-lg hover:bg-[#6e1140] transition-all shadow-lg shadow-blue-600/30 hover:shadow-xl hover:shadow-blue-600/40 inline-flex items-center"
          >
            Zur Anmeldung
            <ArrowRight className="ml-2 h-5 w-5" />
          </button>
        </div>
      </section>

      {/* Footer */}
      <footer className="bg-gray-900 text-gray-400 py-12 px-4 sm:px-6 lg:px-8">
        <div className="max-w-7xl mx-auto">
          <div className="grid md:grid-cols-3 gap-8 mb-8">
            <div>
              <div className="flex items-center space-x-3 mb-4">
                <Firmenlogo
                  logo={firmenlogo}
                  alt={firmenname || 'Firmenlogo'}
                  className="h-10 max-w-[160px]"
                  fallbackClassName="h-10 w-10"
                />
                {!firmenlogo && <span className="text-xl font-bold text-white">Business Central</span>}
              </div>
              <p className="text-sm">
                Moderne Warenwirtschaft für den deutschen Mittelstand.
              </p>
            </div>
            <div>
              <h4 className="text-white font-semibold mb-4">Rechtliches</h4>
              <ul className="space-y-2 text-sm">
                <li>
                  <Link to="/impressum" className="hover:text-white transition-colors">
                    Impressum
                  </Link>
                </li>
                <li>
                  <Link to="/datenschutz" className="hover:text-white transition-colors">
                    Datenschutzerklärung
                  </Link>
                </li>
              </ul>
            </div>
            {betreiber && (
              <div>
                <h4 className="text-white font-semibold mb-4">Kontakt</h4>
                <ul className="space-y-2 text-sm" data-testid="landing-kontakt">
                  <li>{firmierung(betreiber)}</li>
                  {betreiber.email && <li>{betreiber.email}</li>}
                  {betreiber.phone && <li>{betreiber.phone}</li>}
                </ul>
              </div>
            )}
          </div>
          <div className="border-t border-gray-800 pt-8 text-sm text-center">
            <p>© {new Date().getFullYear()} Business Central. Alle Rechte vorbehalten.</p>
            <p className="mt-2">
              Entwickelt von{' '}
              <a 
                href="mailto:info@aytekin-armutcu.de" 
                className="text-blue-400 hover:text-blue-300 transition-colors"
              >
                Aytekin Armutcu
              </a>
            </p>
          </div>
        </div>
      </footer>
    </div>
  );
};

export default LandingPage;
