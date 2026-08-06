import React from 'react';
import { Link } from 'react-router-dom';
import { Button } from '../../ui/button';
import { ArrowLeft, Trash2, FileText, Edit, ChevronDown, Send, FileOutput, ExternalLink, GitBranch } from 'lucide-react';

const SalesInquiryHeader = ({
  inquiry,
  linkedPurchaseInquiry,
  showForwardMenu,
  setShowForwardMenu,
  forwardMenuRef,
  onNavigateBack,
  onEdit,
  onDelete,
  onConvertToPurchase,
  onConvertToQuote,
  onOpenProjectModal,
}) => (
  <div className="flex items-center justify-between">
    <div className="flex items-center space-x-4">
      <Button variant="ghost" size="sm" onClick={onNavigateBack} data-testid="back-btn">
        <ArrowLeft className="h-4 w-4 mr-2" />
        Zur&uuml;ck
      </Button>
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Anfrage {inquiry.inquiry_number}</h1>
        <p className="text-sm text-gray-500">
          Kunde: {inquiry.customer_name}
          {linkedPurchaseInquiry && (
            <>
              {' | '}
              <Link
                to={`/purchase/inquiries/${linkedPurchaseInquiry.id}`}
                className="text-primary hover:underline"
                data-testid="purchase-inquiry-link"
              >
                Einkaufsanfrage {linkedPurchaseInquiry.inquiry_number}
                <ExternalLink className="h-3 w-3 inline ml-1" />
              </Link>
            </>
          )}
        </p>
        {inquiry.project_number && (
          <button onClick={onOpenProjectModal} className="inline-flex items-center gap-1 text-xs font-medium text-[#86154B] bg-[#86154B]/10 px-2 py-0.5 rounded-full hover:bg-[#86154B]/20 transition-colors mt-1" data-testid="project-number-badge">
            <GitBranch className="h-3 w-3" />{inquiry.project_number}
          </button>
        )}
      </div>
    </div>

    <div className="flex items-center space-x-2">
      {/* Weiterschicken */}
      {inquiry.status !== 'in_purchase' && (
        <div className="relative" ref={forwardMenuRef}>
          <Button variant="default" onClick={() => setShowForwardMenu(!showForwardMenu)} data-testid="forward-btn">
            <Send className="h-4 w-4 mr-2" />
            Weiterschicken
            <ChevronDown className={`h-4 w-4 ml-2 transition-transform ${showForwardMenu ? 'rotate-180' : ''}`} />
          </Button>
          {showForwardMenu && (
            <div className="absolute right-0 mt-2 w-56 bg-white rounded-lg shadow-lg border border-gray-200 z-50">
              <div className="py-1">
                <button onClick={() => { setShowForwardMenu(false); onConvertToPurchase(); }} className="w-full px-4 py-2.5 text-left text-sm hover:bg-gray-100 flex items-center gap-3" data-testid="forward-to-purchase-btn">
                  <FileOutput className="h-4 w-4 text-[#86154B]" />
                  <div><div className="font-medium">Einkaufsanfrage</div><div className="text-xs text-gray-500">An Einkauf weiterleiten</div></div>
                </button>
                <button onClick={() => { setShowForwardMenu(false); onConvertToQuote(); }} className="w-full px-4 py-2.5 text-left text-sm hover:bg-gray-100 flex items-center gap-3" data-testid="forward-to-quote-btn">
                  <FileText className="h-4 w-4 text-green-600" />
                  <div><div className="font-medium">Verkaufsangebot</div><div className="text-xs text-gray-500">Angebot erstellen</div></div>
                </button>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Bearbeiten */}
      <Button variant="outline" onClick={onEdit} data-testid="edit-btn">
        <Edit className="h-4 w-4 mr-2" />
        Bearbeiten
      </Button>

      {/* L&ouml;schen */}
      <Button variant="outline" onClick={onDelete} className="text-red-600 hover:text-red-700 hover:bg-red-50" data-testid="delete-btn">
        <Trash2 className="h-4 w-4 mr-2" />
        L&ouml;schen
      </Button>
    </div>
  </div>
);

export default SalesInquiryHeader;
