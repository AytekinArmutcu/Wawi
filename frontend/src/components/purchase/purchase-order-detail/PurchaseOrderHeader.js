import React from 'react';
import { ArrowLeft, Edit, Save, X, Mail, FileText, Trash2, GitBranch, ShoppingCart } from 'lucide-react';
import { Button } from '../../ui/button';

/** Ab diesen Status ist die Bestellung beim Lieferanten raus. */
const BESTELLT_STATUS = ['ordered', 'delivered', 'completed'];

const PurchaseOrderHeader = ({
  order,
  editing,
  markingOrdered,
  onNavigateBack,
  onEdit,
  onCancelEdit,
  onSave,
  onOpenEmailModal,
  onDownloadPDF,
  onMarkOrdered,
  onDelete,
  onShowProjectModal,
}) => {
  // Das PDF ist der Beleg der **abgeschickten** Bestellung. Solange sie nur ein
  // Entwurf ist, gibt es stattdessen „Bestellt" — sonst kursiert ein Dokument,
  // zu dem im System noch gar keine Bestellung gehört.
  const bereitsBestellt = BESTELLT_STATUS.includes(order.status);
  // „merged" ist in einer Sammelbestellung aufgegangen, „cancelled" storniert:
  // beide lassen sich nicht mehr bestellen.
  const bestellbar = !bereitsBestellt && !['merged', 'cancelled'].includes(order.status);

  return (
    <div className="flex items-center justify-between">
      <div className="flex items-center gap-4">
        <Button variant="ghost" onClick={onNavigateBack}>
          <ArrowLeft className="h-4 w-4 mr-2" />
          Zurück
        </Button>
        <div>
          <h1 className="text-2xl font-bold text-gray-900">
            Bestellung {order.order_number}
          </h1>
          <div className="flex items-center gap-2 flex-wrap">
            <p className="text-gray-600">Von Angebot: {order.quote_number}</p>
            {order.project_number && (
              <button onClick={onShowProjectModal} className="inline-flex items-center gap-1 text-xs font-medium text-[#86154B] bg-[#86154B]/10 px-2 py-0.5 rounded-full hover:bg-[#86154B]/20 transition-colors" data-testid="project-number-badge">
                <GitBranch className="h-3 w-3" />{order.project_number}
              </button>
            )}
            {order.merged_into && (
              <span className="text-xs px-2 py-0.5 bg-orange-100 text-orange-700 rounded-full font-medium" data-testid="merged-into-badge">
                Zusammengeführt in {order.merged_into}
              </span>
            )}
            {order.merged_from?.length > 0 && (
              <span className="text-xs px-2 py-0.5 bg-green-100 text-green-700 rounded-full font-medium" data-testid="merged-from-badge">
                Sammelbestellung aus {order.merged_from.join(', ')}
              </span>
            )}
            {/* Bestellung zu einer Angebotskopie: nur intern, nicht auf PDF und Mail. */}
            {order.copied_from_quote_number && (
              <span className="text-xs px-2 py-0.5 bg-amber-100 text-amber-800 rounded-full font-medium" data-testid="kopie-herkunft-badge"
                title="Interner Hinweis - steht nicht auf PDF und Mail an den Lieferanten">
                Aus Kopie {order.quote_number} von {order.copied_from_quote_number}
                {order.vorherige_bestellungen?.length > 0 && ` · vorherige Bestellung ${order.vorherige_bestellungen.join(', ')}`}
              </span>
            )}
          </div>
        </div>
      </div>

      <div className="flex gap-2">
        {!editing ? (
          <>
            <Button variant="outline" onClick={onEdit}>
              <Edit className="h-4 w-4 mr-2" />
              Bearbeiten
            </Button>
            <Button variant="outline" onClick={onOpenEmailModal} data-testid="send-email-btn">
              <Mail className="h-4 w-4 mr-2" />
              Per E-Mail senden
            </Button>
            {bestellbar && (
              <Button onClick={onMarkOrdered} disabled={markingOrdered} data-testid="mark-ordered-btn">
                {markingOrdered ? (
                  <>
                    <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-white mr-2"></div>
                    Wird gesetzt...
                  </>
                ) : (
                  <>
                    <ShoppingCart className="h-4 w-4 mr-2" />
                    Bestellt
                  </>
                )}
              </Button>
            )}
            {bereitsBestellt && (
              <Button onClick={onDownloadPDF} data-testid="download-pdf-btn">
                <FileText className="h-4 w-4 mr-2" />
                Bestellung PDF
              </Button>
            )}
            <Button variant="outline" onClick={onDelete} data-testid="delete-order-btn" className="text-red-600 border-red-200 hover:bg-red-50">
              <Trash2 className="h-4 w-4 mr-2" />
              Löschen
            </Button>
          </>
        ) : (
          <>
            <Button variant="ghost" onClick={onCancelEdit}>
              <X className="h-4 w-4 mr-2" />
              Abbrechen
            </Button>
            <Button onClick={onSave}>
              <Save className="h-4 w-4 mr-2" />
              Speichern
            </Button>
          </>
        )}
      </div>
    </div>
  );
};

export default PurchaseOrderHeader;
