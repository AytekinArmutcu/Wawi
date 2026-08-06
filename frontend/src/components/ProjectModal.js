import React, { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { X, FileText, ShoppingCart, Package, ClipboardCheck, GitBranch } from 'lucide-react';
import { Button } from './ui/button';
import apiClient from '../utils/apiClient';

const typeConfig = {
  sales_inquiry: { icon: FileText, color: 'text-blue-600', bg: 'bg-blue-50', border: 'border-blue-200' },
  purchase_inquiry: { icon: ShoppingCart, color: 'text-orange-600', bg: 'bg-orange-50', border: 'border-orange-200' },
  sales_quote: { icon: FileText, color: 'text-green-600', bg: 'bg-green-50', border: 'border-green-200' },
  purchase_order: { icon: Package, color: 'text-purple-600', bg: 'bg-purple-50', border: 'border-purple-200' },
  order_confirmation: { icon: ClipboardCheck, color: 'text-emerald-600', bg: 'bg-emerald-50', border: 'border-emerald-200' }
};

const typeOrder = ['sales_inquiry', 'purchase_inquiry', 'sales_quote', 'purchase_order', 'order_confirmation'];

const statusLabels = {
  draft: 'Entwurf',
  pending: 'Ausstehend',
  sent: 'Gesendet',
  quoted: 'Angeboten',
  ordered: 'Bestellt',
  delivered: 'Geliefert',
  completed: 'Abgeschlossen',
  cancelled: 'Storniert',
  merged: 'Zusammengeführt',
  in_purchase: 'Im Einkauf',
  in_review: 'In Prüfung',
  approved: 'Genehmigt',
  rejected: 'Abgelehnt',
  confirmed: 'Bestätigt',
  partially_delivered: 'Teilgeliefert',
};

const ProjectModal = ({ projectNumber, onClose }) => {
  const [documents, setDocuments] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!projectNumber) return;
    const load = async () => {
      try {
        const res = await apiClient.get(`/project/${encodeURIComponent(projectNumber)}/documents`);
        setDocuments(res.data.documents || []);
      } catch { setDocuments([]); }
      setLoading(false);
    };
    load();
  }, [projectNumber]);

  if (!projectNumber) return null;

  const grouped = {};
  documents.forEach(doc => {
    if (!grouped[doc.type]) grouped[doc.type] = [];
    grouped[doc.type].push(doc);
  });

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
      <div className="bg-white rounded-lg shadow-xl w-full max-w-lg mx-4">
        <div className="flex items-center justify-between p-4 border-b">
          <div className="flex items-center gap-2">
            <GitBranch className="h-5 w-5 text-[#86154B]" />
            <h2 className="text-lg font-semibold">Vorgang {projectNumber}</h2>
          </div>
          <Button variant="ghost" size="sm" onClick={onClose}><X className="h-4 w-4" /></Button>
        </div>
        <div className="p-4 max-h-[60vh] overflow-y-auto">
          {loading && <div className="text-sm text-gray-500 text-center py-4">Lade Vorgang...</div>}
          {!loading && documents.length === 0 && (
            <div className="text-sm text-gray-500 text-center py-4">Keine Dokumente gefunden</div>
          )}
          {!loading && typeOrder.map(type => {
            const docs = grouped[type];
            if (!docs || docs.length === 0) return null;
            const config = typeConfig[type] || {};
            const Icon = config.icon || FileText;
            return (
              <div key={type} className="mb-3 last:mb-0">
                <div className={`text-xs font-semibold uppercase tracking-wide ${config.color} mb-1.5`}>
                  {docs[0].label}
                </div>
                {docs.map(doc => (
                  <Link key={doc.id} to={doc.link} onClick={onClose}
                    className={`flex items-center gap-3 px-3 py-2.5 rounded-lg border ${config.border} ${config.bg} hover:opacity-80 transition-opacity mb-1.5`}
                    data-testid={`project-doc-${doc.type}-${doc.id}`}>
                    <Icon className={`h-4 w-4 ${config.color}`} />
                    <div className="flex-1">
                      <span className="text-sm font-medium">{doc.number}</span>
                      {doc.customer_name && <span className="text-xs text-gray-500 ml-2">{doc.customer_name}</span>}
                    </div>
                    <span className="text-xs px-2 py-0.5 bg-white rounded-full border text-gray-600">{statusLabels[doc.status] || doc.status}</span>
                  </Link>
                ))}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
};

export default ProjectModal;
