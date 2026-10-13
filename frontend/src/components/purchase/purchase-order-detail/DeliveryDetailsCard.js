import React, { useEffect, useState } from 'react';
import { Input } from '../../ui/input';
import { liefertermin } from '../../../utils/liefertermine';

const HINWEIS_AUTO = 'automatisch aus der Lieferzeit berechnet';
const HINWEIS_HAND = 'von Hand gesetzt';

const datumsteil = (wert) => (wert ? String(wert).split('T')[0] : '');

/** Kleiner grauer Hinweis, woher ein Termin stammt (CLAUDE.md §5.5f). */
const Herkunft = ({ auto, testId }) => (
  <p className="text-xs text-gray-400 mt-1" data-testid={testId}>
    {auto ? HINWEIS_AUTO : HINWEIS_HAND}
  </p>
);

const DeliveryDetailsCard = ({ order, editing, editForm, setEditForm }) => {
  // Hat der Nutzer den Liefertermin in dieser Bearbeitung selbst angefasst,
  // schlägt ein neues Versanddatum keinen mehr vor.
  const [lieferterminAngefasst, setLieferterminAngefasst] = useState(false);
  useEffect(() => { setLieferterminAngefasst(false); }, [editing]);

  // Versanddatum und Liefertermin rechnet der Server aus der Lieferzeit
  // (`shipping_date_auto`/`delivery_date_auto`). Im Formular wird der
  // Liefertermin zum neuen Versanddatum nur vorgeschlagen, solange er noch
  // automatisch ist – gespiegelt mit dem Server (`utils/liefertermine`).
  const versanddatumAendern = (wert) => {
    const neu = { ...editForm, shipping_date: wert };
    if (order.delivery_date_auto && !lieferterminAngefasst) {
      const vorschlag = liefertermin(wert);
      if (vorschlag) neu.delivery_date = vorschlag;
    }
    setEditForm(neu);
  };

  const versandAuto = Boolean(order.shipping_date_auto)
    && !(editing && datumsteil(editForm.shipping_date) !== datumsteil(order.shipping_date));
  const lieferAuto = Boolean(order.delivery_date_auto) && !(editing && lieferterminAngefasst);
  const lieferWert = editing ? editForm.delivery_date : order.delivery_date;
  const versandWert = editing ? editForm.shipping_date : order.shipping_date;

  return (
    <div className="card">
      <div className="card-header">
        <h3 className="card-title">Lieferdetails</h3>
      </div>
      <div className="card-body space-y-3">
        {/* Lieferart */}
        <div>
          <label className="text-xs font-medium text-gray-500">Lieferart</label>
          {editing ? (
            <select
              className="form-input w-full mt-1"
              value={editForm.delivery_method || ''}
              onChange={(e) => setEditForm({ ...editForm, delivery_method: e.target.value })}
              data-testid="delivery-method-select"
            >
              <option value="">Standard</option>
              <option value="Abholung">Abholung</option>
              <option value="Spedition">Spedition</option>
              <option value="Paketdienst">Paketdienst</option>
              <option value="Express">Express</option>
              <option value="Selbstlieferung">Selbstlieferung</option>
            </select>
          ) : (
            <p className="text-sm mt-1">{order.delivery_method || 'Standard'}</p>
          )}
        </div>

        {/* Liefertermin */}
        <div>
          <label className="text-xs font-medium text-gray-500">Liefertermin</label>
          {editing ? (
            <Input
              type="date"
              className="w-full mt-1"
              value={editForm.delivery_date ? editForm.delivery_date.split('T')[0] : ''}
              onChange={(e) => {
                setLieferterminAngefasst(true);
                setEditForm({ ...editForm, delivery_date: e.target.value });
              }}
              data-testid="delivery-date-input"
            />
          ) : (
            <p className="text-sm mt-1">
              {order.delivery_date
                ? new Date(order.delivery_date).toLocaleDateString('de-DE')
                : 'Nach Vereinbarung'}
            </p>
          )}
          {lieferWert && <Herkunft auto={lieferAuto} testId="delivery-date-source" />}
        </div>

        {/* Versanddatum */}
        <div>
          <label className="text-xs font-medium text-gray-500">Versanddatum</label>
          {editing ? (
            <Input
              type="date"
              className="w-full mt-1"
              value={editForm.shipping_date ? editForm.shipping_date.split('T')[0] : ''}
              onChange={(e) => versanddatumAendern(e.target.value)}
              data-testid="shipping-date-input"
            />
          ) : (
            <p className="text-sm mt-1">
              {order.shipping_date
                ? new Date(order.shipping_date).toLocaleDateString('de-DE')
                : '-'}
            </p>
          )}
          {versandWert && <Herkunft auto={versandAuto} testId="shipping-date-source" />}
        </div>

        {/* Zahlungsfrist */}
        <div>
          <label className="text-xs font-medium text-gray-500">Zahlungsfrist</label>
          {editing ? (
            <select
              className="form-input w-full mt-1"
              value={editForm.payment_terms || ''}
              onChange={(e) => setEditForm({ ...editForm, payment_terms: e.target.value })}
              data-testid="payment-terms-select"
            >
              <option value="">30 Tage netto</option>
              <option value="Sofort">Sofort</option>
              <option value="7 Tage netto">7 Tage netto</option>
              <option value="14 Tage netto">14 Tage netto</option>
              <option value="30 Tage netto">30 Tage netto</option>
              <option value="60 Tage netto">60 Tage netto</option>
              <option value="Vorkasse">Vorkasse</option>
              <option value="Bei Lieferung">Bei Lieferung</option>
            </select>
          ) : (
            <p className="text-sm mt-1">{order.payment_terms || '30 Tage netto'}</p>
          )}
        </div>
      </div>
    </div>
  );
};

export default DeliveryDetailsCard;
