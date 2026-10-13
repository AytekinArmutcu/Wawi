import React, { useRef } from 'react';
import { ArrowLeft, Save, Edit, Trash2, Calculator, Send, ChevronDown, FileText, Mail, GitBranch, ShoppingCart } from 'lucide-react';
import { Link } from 'react-router-dom';
import { Button } from '../../ui/button';

const PurchaseInquiryHeader = ({
  purchaseInquiry,
  editing,
  showForwardMenu,
  setShowForwardMenu,
  forwardMenuRef,
  onNavigateBack,
  onEdit,
  onCancelEdit,
  onSave,
  onDelete,
  onCreateQuote,
  onCreateOrder,
  isWarehouseInquiry = false,
  onOpenEmailModal,
  onOpenAllCalcReview,
  onOpenProjectModal,
}) => (
  <div className="flex items-center justify-between">
    <div className="flex items-center space-x-4">
      <Button variant="ghost" size="sm" onClick={onNavigateBack} data-testid="back-btn">
        <ArrowLeft className="h-4 w-4 mr-2" />
        Zur&uuml;ck
      </Button>
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Einkaufsanfrage {purchaseInquiry.inquiry_number}</h1>
        <p className="text-sm text-gray-500">
          Kunde: {purchaseInquiry.customer_name}
          {/* Eine Einkaufsanfrage ohne Verkaufsanfrage (Nachbestellung,
              Direktanlage) hat keinen Vorbeleg - der Link führte sonst auf
              `/sales/inquiries/null`. */}
          {purchaseInquiry.sales_inquiry_id && (
            <>
              {' | '}
              <Link
                to={`/sales/inquiries/${purchaseInquiry.sales_inquiry_id}`}
                className="text-primary hover:underline ml-1"
                data-testid="sales-inquiry-link"
              >
                Verkaufsanfrage {purchaseInquiry.sales_inquiry_number}
                <span className="inline-block ml-1"><svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/><polyline points="15 3 21 3 21 9"/><line x1="10" y1="14" x2="21" y2="3"/></svg></span>
              </Link>
            </>
          )}
        </p>
        {purchaseInquiry.project_number && (
          <button onClick={onOpenProjectModal} className="inline-flex items-center gap-1 text-xs font-medium text-[#86154B] bg-[#86154B]/10 px-2 py-0.5 rounded-full hover:bg-[#86154B]/20 transition-colors mt-1" data-testid="project-number-badge">
            <GitBranch className="h-3 w-3" />{purchaseInquiry.project_number}
          </button>
        )}
      </div>
    </div>
    
    <div className="flex items-center space-x-2">
      {editing ? (
        <>
          <Button variant="ghost" onClick={onCancelEdit} data-testid="cancel-btn">
            Abbrechen
          </Button>
          <Button onClick={onSave} data-testid="save-btn">
            <Save className="h-4 w-4 mr-2" />
            Speichern
          </Button>
        </>
      ) : (
        <>
          <Button 
            variant="outline" 
            onClick={onOpenAllCalcReview}
            className="bg-green-50 border-green-300 text-green-700 hover:bg-green-100 relative group"
            data-testid="calc-all-btn"
            title="Alle kalkulieren"
          >
            <Calculator className="h-4 w-4" />
            <span className="absolute -bottom-9 left-1/2 -translate-x-1/2 px-2 py-1 bg-gray-800 text-white text-xs rounded whitespace-nowrap opacity-0 group-hover:opacity-100 transition-opacity pointer-events-none z-50">Alle kalkulieren</span>
          </Button>
          <div className="relative" ref={forwardMenuRef}>
            <Button variant="default" onClick={() => setShowForwardMenu(!showForwardMenu)} data-testid="forward-btn">
              <Send className="h-4 w-4 mr-2" />
              Weiterschicken
              <ChevronDown className={`h-4 w-4 ml-2 transition-transform ${showForwardMenu ? 'rotate-180' : ''}`} />
            </Button>
            {showForwardMenu && (
              <div className="absolute right-0 mt-2 w-56 bg-white rounded-lg shadow-lg border border-gray-200 z-50">
                <div className="py-1">
                  {/* Nachbestellung ins eigene Lager: dort gibt es keinen
                      Kunden, dem man etwas anbietet — der Weg übers Angebot
                      wäre eine Zusage an sich selbst. Deshalb steht die
                      Bestellung hier oben und nur in diesem Fall. */}
                  {isWarehouseInquiry && (
                    <button
                      onClick={() => { setShowForwardMenu(false); onCreateOrder(); }}
                      className="w-full px-4 py-2.5 text-left text-sm hover:bg-gray-100 flex items-center gap-3 border-b"
                      data-testid="forward-to-order-btn"
                    >
                      <ShoppingCart className="h-4 w-4 text-[#86154B]" />
                      <div>
                        <div className="font-medium">Bestellung</div>
                        <div className="text-xs text-gray-500">Direkt beim Lieferanten bestellen</div>
                      </div>
                    </button>
                  )}
                  <button
                    onClick={() => { setShowForwardMenu(false); onCreateQuote(); }}
                    className="w-full px-4 py-2.5 text-left text-sm hover:bg-gray-100 flex items-center gap-3"
                    data-testid="forward-to-quote-btn"
                  >
                    <FileText className="h-4 w-4 text-green-600" />
                    <div>
                      <div className="font-medium">Verkaufsangebot</div>
                      <div className="text-xs text-gray-500">Angebot erstellen</div>
                    </div>
                  </button>
                  <button
                    onClick={() => { setShowForwardMenu(false); onOpenEmailModal(); }}
                    className="w-full px-4 py-2.5 text-left text-sm hover:bg-gray-100 flex items-center gap-3"
                    data-testid="forward-email-btn"
                  >
                    <Mail className="h-4 w-4 text-[#86154B]" />
                    <div>
                      <div className="font-medium">Per E-Mail senden</div>
                      <div className="text-xs text-gray-500">Anfrage per Mail verschicken</div>
                    </div>
                  </button>
                </div>
              </div>
            )}
          </div>
          <Button variant="outline" onClick={onEdit} data-testid="edit-btn" className="relative group" title="Bearbeiten">
            <Edit className="h-4 w-4" />
            <span className="absolute -bottom-9 left-1/2 -translate-x-1/2 px-2 py-1 bg-gray-800 text-white text-xs rounded whitespace-nowrap opacity-0 group-hover:opacity-100 transition-opacity pointer-events-none z-50">Bearbeiten</span>
          </Button>
          <Button 
            variant="outline" 
            onClick={onDelete} 
            data-testid="delete-btn"
            className="text-red-600 hover:text-red-700 hover:bg-red-50 relative group"
            title="L&ouml;schen"
          >
            <Trash2 className="h-4 w-4" />
            <span className="absolute -bottom-9 left-1/2 -translate-x-1/2 px-2 py-1 bg-gray-800 text-white text-xs rounded whitespace-nowrap opacity-0 group-hover:opacity-100 transition-opacity pointer-events-none z-50">L&ouml;schen</span>
          </Button>
        </>
      )}
    </div>
  </div>
);

export default PurchaseInquiryHeader;
