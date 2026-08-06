import React from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeft, Package, Mail } from 'lucide-react';

const DatenschutzPage = () => {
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
          <h1 className="text-3xl sm:text-4xl font-bold text-gray-900 mb-4">Datenschutzerklärung</h1>
          <p className="text-gray-600 mb-8">Stand: Januar 2026</p>

          {/* 1. Verantwortlicher */}
          <section className="mb-10">
            <h2 className="text-xl font-semibold text-gray-900 mb-4 pb-2 border-b border-gray-200">
              1. Verantwortlicher
            </h2>
            <div className="space-y-2 text-gray-700">
              <p>Verantwortlich für die Datenverarbeitung auf dieser Website:</p>
              <div className="bg-gray-50 rounded-lg p-4 mt-3">
                <p className="font-semibold">Aytekin Armutcu</p>
                <p>Gahlensche Str. 143</p>
                <p>44809 Bochum</p>
                <p>Deutschland</p>
                <div className="flex items-center mt-3">
                  <Mail className="h-4 w-4 text-gray-400 mr-2" />
                  <a href="mailto:info@aytekin-armutcu.de" className="text-[#86154B] hover:text-blue-700">
                    info@aytekin-armutcu.de
                  </a>
                </div>
              </div>
            </div>
          </section>

          {/* 2. Übersicht der Verarbeitungen */}
          <section className="mb-10">
            <h2 className="text-xl font-semibold text-gray-900 mb-4 pb-2 border-b border-gray-200">
              2. Übersicht der Verarbeitungen
            </h2>
            <p className="text-gray-700 mb-4">
              Die nachfolgende Übersicht fasst die Arten der verarbeiteten Daten und die Zwecke 
              ihrer Verarbeitung zusammen:
            </p>
            <ul className="list-disc list-inside text-gray-700 space-y-2 ml-4">
              <li>Bestandsdaten (z.B. Namen, Adressen)</li>
              <li>Kontaktdaten (z.B. E-Mail, Telefonnummern)</li>
              <li>Inhaltsdaten (z.B. Eingaben in Formularen)</li>
              <li>Nutzungsdaten (z.B. besuchte Seiten, Zugriffszeiten)</li>
              <li>Meta-/Kommunikationsdaten (z.B. IP-Adressen)</li>
            </ul>
          </section>

          {/* 3. Rechtsgrundlagen */}
          <section className="mb-10">
            <h2 className="text-xl font-semibold text-gray-900 mb-4 pb-2 border-b border-gray-200">
              3. Rechtsgrundlagen
            </h2>
            <p className="text-gray-700 mb-4">
              Im Folgenden teilen wir die Rechtsgrundlagen der Datenschutzgrundverordnung (DSGVO) 
              mit, auf deren Basis wir personenbezogene Daten verarbeiten:
            </p>
            <ul className="list-disc list-inside text-gray-700 space-y-2 ml-4">
              <li><strong>Einwilligung (Art. 6 Abs. 1 lit. a DSGVO)</strong> – Die betroffene Person hat ihre Einwilligung erteilt.</li>
              <li><strong>Vertragserfüllung (Art. 6 Abs. 1 lit. b DSGVO)</strong> – Die Verarbeitung ist für die Erfüllung eines Vertrags erforderlich.</li>
              <li><strong>Rechtliche Verpflichtung (Art. 6 Abs. 1 lit. c DSGVO)</strong> – Die Verarbeitung ist zur Erfüllung einer rechtlichen Verpflichtung erforderlich.</li>
              <li><strong>Berechtigte Interessen (Art. 6 Abs. 1 lit. f DSGVO)</strong> – Die Verarbeitung ist zur Wahrung berechtigter Interessen erforderlich.</li>
            </ul>
          </section>

          {/* 4. Sicherheitsmaßnahmen */}
          <section className="mb-10">
            <h2 className="text-xl font-semibold text-gray-900 mb-4 pb-2 border-b border-gray-200">
              4. Sicherheitsmaßnahmen
            </h2>
            <p className="text-gray-700 mb-4">
              Wir treffen nach Maßgabe der gesetzlichen Vorgaben unter Berücksichtigung des Stands 
              der Technik geeignete technische und organisatorische Maßnahmen, um ein dem Risiko 
              angemessenes Schutzniveau zu gewährleisten.
            </p>
            <p className="text-gray-700">
              Zu den Maßnahmen gehören insbesondere die Sicherung der Vertraulichkeit, Integrität 
              und Verfügbarkeit von Daten durch Kontrolle des physischen und elektronischen Zugangs 
              zu den Daten sowie des sie betreffenden Zugriffs, der Eingabe, der Weitergabe, der 
              Sicherung der Verfügbarkeit und ihrer Trennung. Die Übertragung von Daten erfolgt 
              ausschließlich über SSL/TLS-verschlüsselte Verbindungen.
            </p>
          </section>

          {/* 5. Datenverarbeitung bei Nutzung der Anwendung */}
          <section className="mb-10">
            <h2 className="text-xl font-semibold text-gray-900 mb-4 pb-2 border-b border-gray-200">
              5. Datenverarbeitung bei Nutzung der Anwendung
            </h2>
            
            <h3 className="text-lg font-medium text-gray-900 mt-6 mb-3">5.1 Registrierung und Anmeldung</h3>
            <p className="text-gray-700 mb-4">
              Für die Nutzung unserer Warenwirtschafts-Anwendung ist eine Registrierung erforderlich. 
              Dabei werden folgende Daten erhoben:
            </p>
            <ul className="list-disc list-inside text-gray-700 space-y-1 ml-4 mb-4">
              <li>E-Mail-Adresse</li>
              <li>Passwort (verschlüsselt gespeichert)</li>
              <li>Name</li>
              <li>Unternehmensdaten (optional)</li>
            </ul>
            <p className="text-gray-700">
              <strong>Rechtsgrundlage:</strong> Art. 6 Abs. 1 lit. b DSGVO (Vertragserfüllung)
            </p>

            <h3 className="text-lg font-medium text-gray-900 mt-6 mb-3">5.2 Geschäftsdaten</h3>
            <p className="text-gray-700 mb-4">
              Im Rahmen der Nutzung der Anwendung werden von Ihnen eingegebene Geschäftsdaten 
              verarbeitet, darunter:
            </p>
            <ul className="list-disc list-inside text-gray-700 space-y-1 ml-4 mb-4">
              <li>Kundendaten und Lieferantendaten</li>
              <li>Produktinformationen</li>
              <li>Bestellungen, Angebote und Rechnungen</li>
              <li>Korrespondenz und Dokumente</li>
            </ul>
            <p className="text-gray-700">
              <strong>Rechtsgrundlage:</strong> Art. 6 Abs. 1 lit. b DSGVO (Vertragserfüllung)
            </p>
          </section>

          {/* 6. Cookies */}
          <section className="mb-10">
            <h2 className="text-xl font-semibold text-gray-900 mb-4 pb-2 border-b border-gray-200">
              6. Cookies und Session-Speicherung
            </h2>
            <p className="text-gray-700 mb-4">
              Wir verwenden technisch notwendige Cookies und lokale Speicherung (Local Storage), um:
            </p>
            <ul className="list-disc list-inside text-gray-700 space-y-1 ml-4 mb-4">
              <li>Die Anmeldung und Sitzungsverwaltung zu ermöglichen</li>
              <li>Ihre Einstellungen zu speichern</li>
              <li>Die Sicherheit der Anwendung zu gewährleisten</li>
            </ul>
            <p className="text-gray-700">
              <strong>Rechtsgrundlage:</strong> Art. 6 Abs. 1 lit. f DSGVO (berechtigtes Interesse an 
              der technischen Funktionsfähigkeit)
            </p>
          </section>

          {/* 7. Datenweitergabe */}
          <section className="mb-10">
            <h2 className="text-xl font-semibold text-gray-900 mb-4 pb-2 border-b border-gray-200">
              7. Datenweitergabe an Dritte
            </h2>
            <p className="text-gray-700 mb-4">
              Eine Übermittlung von personenbezogenen Daten an Dritte findet nur statt, wenn:
            </p>
            <ul className="list-disc list-inside text-gray-700 space-y-2 ml-4">
              <li>Sie Ihre ausdrückliche Einwilligung erteilt haben</li>
              <li>Die Weitergabe zur Vertragserfüllung erforderlich ist</li>
              <li>Eine rechtliche Verpflichtung besteht</li>
              <li>Die Weitergabe zur Wahrung berechtigter Interessen erforderlich ist</li>
            </ul>
          </section>

          {/* 8. Hosting */}
          <section className="mb-10">
            <h2 className="text-xl font-semibold text-gray-900 mb-4 pb-2 border-b border-gray-200">
              8. Hosting und Speicherung
            </h2>
            <p className="text-gray-700">
              Die Daten werden auf Servern in Deutschland bzw. der Europäischen Union gespeichert. 
              Wir setzen auf Hosting-Anbieter, die die Anforderungen der DSGVO erfüllen und 
              angemessene technische und organisatorische Maßnahmen zum Schutz Ihrer Daten 
              implementiert haben.
            </p>
          </section>

          {/* 9. Betroffenenrechte */}
          <section className="mb-10">
            <h2 className="text-xl font-semibold text-gray-900 mb-4 pb-2 border-b border-gray-200">
              9. Ihre Rechte als betroffene Person
            </h2>
            <p className="text-gray-700 mb-4">
              Sie haben gegenüber uns folgende Rechte hinsichtlich Ihrer personenbezogenen Daten:
            </p>
            <ul className="list-disc list-inside text-gray-700 space-y-2 ml-4">
              <li><strong>Auskunftsrecht (Art. 15 DSGVO)</strong> – Sie haben das Recht, Auskunft über Ihre bei uns gespeicherten Daten zu erhalten.</li>
              <li><strong>Berichtigungsrecht (Art. 16 DSGVO)</strong> – Sie haben das Recht, unrichtige Daten berichtigen zu lassen.</li>
              <li><strong>Löschungsrecht (Art. 17 DSGVO)</strong> – Sie haben das Recht, die Löschung Ihrer Daten zu verlangen.</li>
              <li><strong>Einschränkung der Verarbeitung (Art. 18 DSGVO)</strong> – Sie haben das Recht, die Einschränkung der Verarbeitung zu verlangen.</li>
              <li><strong>Datenübertragbarkeit (Art. 20 DSGVO)</strong> – Sie haben das Recht, Ihre Daten in einem übertragbaren Format zu erhalten.</li>
              <li><strong>Widerspruchsrecht (Art. 21 DSGVO)</strong> – Sie haben das Recht, der Verarbeitung Ihrer Daten zu widersprechen.</li>
              <li><strong>Widerruf der Einwilligung (Art. 7 Abs. 3 DSGVO)</strong> – Sie haben das Recht, eine erteilte Einwilligung jederzeit zu widerrufen.</li>
              <li><strong>Beschwerderecht (Art. 77 DSGVO)</strong> – Sie haben das Recht, sich bei einer Aufsichtsbehörde zu beschweren.</li>
            </ul>
          </section>

          {/* 10. Aufbewahrungsfristen */}
          <section className="mb-10">
            <h2 className="text-xl font-semibold text-gray-900 mb-4 pb-2 border-b border-gray-200">
              10. Aufbewahrungsfristen
            </h2>
            <p className="text-gray-700">
              Wir speichern Ihre personenbezogenen Daten nur so lange, wie dies für die 
              Erfüllung der Zwecke erforderlich ist, für die sie erhoben wurden, oder soweit 
              gesetzliche Aufbewahrungspflichten bestehen (z.B. handels- und steuerrechtliche 
              Aufbewahrungspflichten von 6 bis 10 Jahren).
            </p>
          </section>

          {/* 11. Änderungen */}
          <section>
            <h2 className="text-xl font-semibold text-gray-900 mb-4 pb-2 border-b border-gray-200">
              11. Änderungen dieser Datenschutzerklärung
            </h2>
            <p className="text-gray-700">
              Wir behalten uns vor, diese Datenschutzerklärung bei Bedarf anzupassen, um sie 
              an geänderte Rechtslagen oder bei Änderungen des Dienstes sowie der Datenverarbeitung 
              anzupassen. Die aktuelle Version ist stets auf dieser Website einsehbar.
            </p>
          </section>

          {/* Kontakt Box */}
          <div className="mt-10 bg-blue-50 rounded-xl p-6 border border-blue-100">
            <h3 className="text-lg font-semibold text-gray-900 mb-3">Fragen zum Datenschutz?</h3>
            <p className="text-gray-700 mb-4">
              Bei Fragen zur Verarbeitung Ihrer personenbezogenen Daten oder zur Ausübung Ihrer 
              Betroffenenrechte können Sie sich jederzeit an uns wenden:
            </p>
            <a 
              href="mailto:info@aytekin-armutcu.de" 
              className="inline-flex items-center text-[#86154B] hover:text-blue-700 font-medium"
            >
              <Mail className="h-4 w-4 mr-2" />
              info@aytekin-armutcu.de
            </a>
          </div>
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

export default DatenschutzPage;
