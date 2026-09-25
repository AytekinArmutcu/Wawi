import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { Package, Users, AlertTriangle, TrendingUp, UserCheck, FileText, Calculator, CheckCircle, Warehouse, RefreshCw } from 'lucide-react';
import { useToast } from '../hooks/use-toast';
import { ladefehler } from '../utils/ladefehler';

const Dashboard = ({ apiClient }) => {
  const navigate = useNavigate();
  /* Jede Kennzahl kommt nur mit ihrem Leserecht (AUDIT.md #131); was fehlt,
     ist nicht 0, sondern nicht sichtbar – die Kachel entfällt. */
  const [stats, setStats] = useState({});
  const [loading, setLoading] = useState(true);
  /* Scheitert das Laden, sagt das Dashboard es - vorher stand nur eine Zeile
     in der Browser-Konsole, und die Seite zeigte gar keine Kacheln, genau wie
     bei einem Nutzer ohne Leserechte. */
  const [ladeFehler, setLadeFehler] = useState(false);
  const { toast } = useToast();

  useEffect(() => {
    fetchDashboardStats();
  }, []);

  const fetchDashboardStats = async () => {
    setLoading(true);
    try {
      const response = await apiClient.get('/dashboard');
      setStats(response.data);
      setLadeFehler(false);
    } catch (error) {
      setLadeFehler(true);
      ladefehler(toast, 'Die Kennzahlen')(error);
    } finally {
      setLoading(false);
    }
  };

  const statCards = [
    {
      title: 'Produkte gesamt',
      feld: 'total_articles',
      value: stats.total_articles,
      icon: Package,
      color: 'text-[#86154B]',
      bgColor: 'bg-blue-50'
    },
    {
      title: 'Lieferanten',
      feld: 'total_suppliers',
      value: stats.total_suppliers,
      icon: Users,
      color: 'text-green-600',
      bgColor: 'bg-green-50'
    },
    {
      title: 'Kunden',
      feld: 'total_customers',
      value: stats.total_customers,
      icon: UserCheck,
      color: 'text-purple-600',
      bgColor: 'bg-purple-50'
    },
    {
      title: 'Rechnungen',
      feld: 'total_invoices',
      value: stats.total_invoices,
      icon: FileText,
      color: 'text-indigo-600',
      bgColor: 'bg-indigo-50'
    },
    {
      title: 'Offene Rechnungen',
      feld: 'pending_invoices',
      value: stats.pending_invoices,
      icon: Calculator,
      color: 'text-orange-600',
      bgColor: 'bg-orange-50'
    },
    {
      title: 'Überfällige Rechnungen', 
      feld: 'overdue_invoices',
      value: stats.overdue_invoices,
      icon: AlertTriangle,
      color: 'text-red-600',
      bgColor: 'bg-red-50'
    },
    {
      title: 'Gutschriften',
      feld: 'total_credit_notes',
      value: stats.total_credit_notes,
      icon: CheckCircle,
      color: 'text-teal-600',
      bgColor: 'bg-teal-50'
    },
    {
      title: 'Provisionen (Monat)',
      feld: 'total_commissions',
      value: `€${(stats.total_commissions || 0).toFixed(0)}`,
      icon: TrendingUp,
      color: 'text-green-600',
      bgColor: 'bg-green-50'
    },
    {
      // Eingelagerte Lagerware (Status „offen" beim Lager-Kunden) – gleiche
      // Zählweise wie Logistik → Lagerbestand.
      title: 'Lagerbestand',
      feld: 'warehouse_stock_quantity',
      value: `${(stats.warehouse_stock_quantity || 0).toLocaleString('de-DE')} Stk.`,
      icon: Warehouse,
      color: 'text-orange-600',
      bgColor: 'bg-orange-50',
      onClick: () => navigate('/logistik?tab=lagerbestand')
    },
    {
      // Lagerwaren, die leer sind oder unter ihrem Mindestbestand liegen.
      // Die Einstufung kommt vom Server (`logistics_service.stock_level`) –
      // hier wird nur angezeigt, nie nachgerechnet.
      title: 'Lagerware kritisch',
      feld: 'critical_stock_articles',
      value: stats.critical_stock_articles || 0,
      icon: AlertTriangle,
      color: stats.critical_stock_articles ? 'text-red-600' : 'text-gray-400',
      bgColor: stats.critical_stock_articles ? 'bg-red-50' : 'bg-gray-50',
      onClick: () => navigate('/logistik?tab=lagerbestand&critical=1')
    }
  ]
    // Der Index bleibt der ursprüngliche: `dashboard-card-<n>` ist Vertrag
    // mit den E2E-Tests und darf durch ausgeblendete Kacheln nicht verrutschen.
    .map((stat, index) => ({ ...stat, index }))
    .filter((stat) => stats[stat.feld] !== undefined);

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary"></div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Dashboard</h1>
        <p className="text-gray-600">Überblick über Ihr Warenwirtschaftssystem</p>
      </div>

      {ladeFehler && (
        <div className="card border border-red-200 bg-red-50" data-testid="dashboard-ladefehler">
          <div className="card-body flex items-center justify-between gap-4">
            <div className="flex items-center gap-3 text-red-800">
              <AlertTriangle className="h-5 w-5 flex-shrink-0" />
              <span>Die Kennzahlen konnten nicht geladen werden.</span>
            </div>
            <button className="btn btn-secondary" onClick={fetchDashboardStats}>
              <RefreshCw className="h-4 w-4" />
              Erneut laden
            </button>
          </div>
        </div>
      )}
      {!ladeFehler && statCards.length === 0 && (
        <p className="text-sm text-gray-500" data-testid="dashboard-ohne-kennzahlen">
          Für Ihre Berechtigungen gibt es hier keine Kennzahlen.
        </p>
      )}

      {/* Stats Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 xl:grid-cols-5 gap-4">
        {statCards.map((stat) => {
          const Icon = stat.icon;
          return (
            <div
              key={stat.feld}
              className={`card ${stat.onClick ? 'cursor-pointer hover:shadow-md transition-shadow' : ''}`}
              onClick={stat.onClick}
              data-testid={stat.onClick ? `dashboard-card-${stat.index}` : undefined}
            >
              <div className="card-body">
                <div className="flex items-center">
                  <div className={`p-3 rounded-lg ${stat.bgColor}`}>
                    <Icon className={`h-6 w-6 ${stat.color}`} />
                  </div>
                  <div className="ml-4">
                    <p className="text-sm font-medium text-gray-600">{stat.title}</p>
                    <p className="text-2xl font-bold text-gray-900">{stat.value}</p>
                  </div>
                </div>
              </div>
            </div>
          );
        })}
      </div>

      {/* Quick Actions */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="card">
          <div className="card-header">
            <h3 className="card-title">Schnellaktionen</h3>
            <p className="card-subtitle">Häufig verwendete Funktionen</p>
          </div>
          <div className="card-body space-y-3">
            <button 
              className="btn btn-primary w-full justify-start"
              onClick={() => navigate('/articles')}
            >
              <Package className="h-4 w-4" />
              Neues Produkt hinzufügen
            </button>
            <button 
              className="btn btn-secondary w-full justify-start"
              onClick={() => navigate('/customers')}
            >
              <UserCheck className="h-4 w-4" />
              Neuen Kunden hinzufügen
            </button>
            <button 
              className="btn btn-secondary w-full justify-start"
              onClick={() => navigate('/sales/inquiries')}
            >
              <FileText className="h-4 w-4" />
              Neue Verkaufsanfrage erstellen
            </button>
          </div>
        </div>

        <div className="card">
          <div className="card-header">
            <h3 className="card-title">Systemhinweise</h3>
            <p className="card-subtitle">Wichtige Informationen</p>
          </div>
          <div className="card-body space-y-3">
            <div className="p-3 bg-blue-50 border border-blue-200 rounded-md">
              <p className="text-sm text-blue-800">
                System läuft stabil • Alle Services verfügbar
              </p>
            </div>
            <div className="p-3 bg-green-50 border border-green-200 rounded-md">
              <p className="text-sm text-green-800">
                DSGVO-konform • Daten werden sicher verarbeitet
              </p>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

export default Dashboard;