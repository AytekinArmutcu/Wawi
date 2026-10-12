import React, { useEffect, useMemo, useState } from 'react';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { Trash2, Package, Pencil, Check, X, ChevronDown, ChevronRight } from 'lucide-react';
import { createPropertyResolver } from '../../utils/propertyResolver';
import SearchField from '../shared/SearchField';
import TemplateValuesDisplay from '../shared/TemplateValuesDisplay';
import { loadTemplateSchema } from '../shared/templateSchema';
import { ZUSATZMASSE, hatDruck, hatMaterial } from '../shared/articleFields';
import {
  druckText, filterArtikel, gesetzt, masseText, materialText, merkmaleKurz, schemaSchluessel, zahl,
} from './artikelSuche';

/** Frei wählbar, höchstens 40 Zeichen (seit 2026-10-12, vorher genau 7 Ziffern).
 *  Hier nur Leer und Länge als Hilfe beim Tippen; was sonst nicht geht
 *  (Tab, unsichtbare Zeichen) und ob die Nummer frei ist, sagt der Server
 *  (helpers/artikelnummer) - die Meldung erscheint als Toast. */
const MAX_LAENGE = 40;

/** Die Artikelnummer mit Stift zum Ändern. Ob sie frei ist, weiß nur der
 *  Server: er antwortet mit 409 und nennt das Produkt, das sie schon trägt. */
const Artikelnummer = ({ variant, onChangeNumber }) => {
  const nummer = variant.article_number_7 || '';
  const [bearbeiten, setBearbeiten] = useState(false);
  const [wert, setWert] = useState(nummer);
  const [speichert, setSpeichert] = useState(false);
  const zeichen = [...wert.trim()].length;
  const gueltig = zeichen > 0 && zeichen <= MAX_LAENGE;

  if (!bearbeiten) {
    return (
      <div className="flex items-center gap-2">
        <span className="font-semibold text-gray-900" data-testid={`variant-number-${variant.id}`}>{nummer || variant.name}</span>
        {onChangeNumber && (
          <button type="button" onClick={() => { setWert(nummer); setBearbeiten(true); }}
            className="text-gray-400 hover:text-[#86154B]" title="Artikelnummer ändern"
            data-testid={`variant-number-edit-${variant.id}`}>
            <Pencil className="h-3.5 w-3.5" />
          </button>
        )}
      </div>
    );
  }
  const speichern = async () => {
    if (!gueltig || speichert) return;
    setSpeichert(true);
    const ok = await onChangeNumber(variant.id, wert.trim());
    setSpeichert(false);
    if (ok) setBearbeiten(false);
  };
  return (
    <div>
      <div className="flex items-center gap-2">
        <Input value={wert} onChange={(e) => setWert(e.target.value)} maxLength={MAX_LAENGE}
          className="w-64 font-semibold" autoFocus
          onKeyDown={(e) => { if (e.key === 'Enter') speichern(); if (e.key === 'Escape') setBearbeiten(false); }}
          data-testid={`variant-number-input-${variant.id}`} />
        <Button size="sm" onClick={speichern} disabled={!gueltig || speichert} data-testid={`variant-number-save-${variant.id}`}>
          <Check className="h-4 w-4" />
        </Button>
        <Button size="sm" variant="ghost" onClick={() => setBearbeiten(false)}>
          <X className="h-4 w-4" />
        </Button>
      </div>
      <p className={`text-xs mt-1 max-w-md whitespace-normal ${gueltig || !wert ? 'text-gray-500' : 'text-red-600'}`}>
        Frei wählbar, höchstens {MAX_LAENGE} Zeichen, nicht doppelt (auch nicht in anderer Groß-/Kleinschreibung).
        Offene Anfragen und Angebote übernehmen die neue Nummer, bestellte und berechnete Belege behalten die alte.
      </p>
    </div>
  );
};

/** Ein Abschnitt im aufgeklappten Bereich; leere Angaben fallen weg, ein
 *  ganz leerer Abschnitt zeigt „—“ statt einer einsamen Überschrift. */
const Abschnitt = ({ titel, zeilen }) => {
  const gefuellt = zeilen.filter(([, wert]) => wert);
  return (
    <div>
      <h5 className="text-xs font-semibold uppercase tracking-wide text-gray-500 mb-2">{titel}</h5>
      {gefuellt.length ? (
        <dl className="space-y-1">
          {gefuellt.map(([label, wert]) => (
            <div key={label} className="flex gap-3 text-sm">
              <dt className="w-28 shrink-0 text-gray-500">{label}</dt>
              <dd className="text-gray-900">{wert}</dd>
            </div>
          ))}
        </dl>
      ) : <p className="text-sm text-gray-400">—</p>}
    </div>
  );
};

const mit = (wert, einheit) => (wert ? `${wert}\u00a0${einheit}` : '');

/** Aufgeklappt: alle Maße, Material, Druck und die Template-Werte. */
const ArtikelDetails = ({ variant, resolveProperty, apiClient }) => {
  const werte = variant.template_values;
  const hatWerte = Boolean(variant.template_id && werte && Object.keys(werte).length);
  const aufgeloest = (feld) => (variant[feld] ? resolveProperty(variant[feld], feld) : '');
  return (
    <div className="space-y-4 py-2" data-testid={`variant-details-${variant.id}`}>
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        <Abschnitt titel="Maße & Gewicht" zeilen={[
          ['Breite', mit(zahl(variant.width), 'mm')],
          ['Länge', mit(zahl(variant.length), 'mm')],
          ...ZUSATZMASSE.map((m) => [m.label.replace(' (mm)', ''), mit(zahl(variant[m.key]), 'mm')]),
          ['Gewicht/1000', mit(zahl(variant.weight_per_1000), 'kg')],
          ['Preis', gesetzt(variant.unit_price) ? `${Number(variant.unit_price).toFixed(2).replace('.', ',')}\u00a0€` : ''],
        ]} />
        <Abschnitt titel="Material" zeilen={[
          ['Typ', aufgeloest('material')],
          ['Stärke', mit(zahl(variant.material_thickness), 'µ')],
          ['Optik', aufgeloest('material_look')],
          ['Verbund', materialText({ compound_materials: variant.compound_materials }, resolveProperty)],
        ]} />
        <Abschnitt titel="Druck" zeilen={[
          ['Seiten', variant.print_sides !== 'none' ? aufgeloest('print_sides') : ''],
          ['Farben', String(variant.color_count) !== '0' ? aufgeloest('color_count') : ''],
          ['Motiv', aufgeloest('print_motif')],
        ]} />
      </div>
      {hatWerte ? (
        <TemplateValuesDisplay templateId={variant.template_id} templateVersion={variant.template_version}
          templateValues={werte} apiClient={apiClient} />
      ) : (
        <p className="text-sm text-gray-500">Keine Template-Werte an diesem Artikel.</p>
      )}
    </div>
  );
};

const zeilenSchluessel = ({ variant, index }) => variant.id || `stelle-${index}`;

/**
 * Artikel (Varianten) eines Produkts. Angelegt werden sie nicht hier, sondern
 * automatisch aus Anfragen und Angeboten (`_auto_link_articles`); den Knopf
 * „Neuen Artikel erstellen“ samt Dialog gibt es seit 2026-10-12 nicht mehr.
 *
 * Seit 2026-10-12 eine Tabelle mit einer Zeile je Artikel, aufklappbar, und
 * einer Suche darüber (`artikelSuche.js`). Die Spalte „Merkmale“ zeigt die
 * Template-Werte im Klartext - meist der einzige Unterschied zwischen zwei
 * Artikeln mit gleichen Maßen.
 */
const ArticleVariantsTab = ({
  article, productSettings, apiClient, initialSearch = '', onDeleteVariant, onChangeNumber,
}) => {
  // Druckseiten und Farbanzahl sind Options-Slugs aus Einstellungen → Produkt
  // (z. B. `ds1`, `fz2`). Ohne Auflösung stand hier jeder Wert außer `one_sided`
  // als „Beidseitig" und die Farbanzahl als roher Slug.
  const resolveProperty = useMemo(() => createPropertyResolver(productSettings), [productSettings]);
  const variants = useMemo(() => article.variants || [], [article.variants]);
  const [suche, setSuche] = useState(initialSearch);
  // Aus der Produktliste über eine Artikelnummer gekommen: genau ein Treffer
  // ist der gesuchte Artikel, er steht gleich aufgeklappt da.
  const [offen, setOffen] = useState(() => {
    const erste = initialSearch ? filterArtikel(variants, initialSearch) : [];
    return new Set(erste.length === 1 ? [zeilenSchluessel(erste[0])] : []);
  });
  // Template-Schemata je Template und Version, für Klartext in Spalte und Suche.
  // `loadTemplateSchema` cached; `TemplateValuesDisplay` greift auf denselben Cache.
  const [schemata, setSchemata] = useState({});

  useEffect(() => {
    let aktiv = true;
    const schluessel = [...new Set(variants.map(schemaSchluessel).filter(Boolean))];
    Promise.all(schluessel.map(async (k) => {
      const [id, version] = k.split(':');
      return [k, await loadTemplateSchema(apiClient, id, version === 'latest' ? null : version)];
    })).then((paare) => { if (aktiv) setSchemata(Object.fromEntries(paare)); });
    return () => { aktiv = false; };
  }, [variants, apiClient]);

  const schemaFuer = (variant) => schemata[schemaSchluessel(variant)] || null;
  const treffer = filterArtikel(variants, suche, { schemaFuer, resolveProperty });
  const mitMaterial = hatMaterial(article);
  const mitDruck = hatDruck(article);
  const spalten = 6 + (mitMaterial ? 1 : 0) + (mitDruck ? 1 : 0);
  const alleOffen = treffer.length > 0 && treffer.every((t) => offen.has(zeilenSchluessel(t)));

  const umschalten = (schluessel) => setOffen((vorher) => {
    const neu = new Set(vorher);
    if (neu.has(schluessel)) neu.delete(schluessel); else neu.add(schluessel);
    return neu;
  });
  const alleUmschalten = () => setOffen(alleOffen ? new Set() : new Set(treffer.map(zeilenSchluessel)));

  if (!variants.length) {
    return (
      <div className="space-y-6">
        <h3 className="text-lg font-semibold">Artikel</h3>
        <div className="card">
          <div className="card-body text-center py-12">
            <Package className="h-16 w-16 mx-auto mb-4 text-gray-300" />
            <h3 className="text-lg font-medium text-gray-900 mb-2">Keine Artikel</h3>
            <p className="text-gray-500">Artikel entstehen automatisch, sobald das Produkt in einer Anfrage oder einem Angebot verwendet wird.</p>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <h3 className="text-lg font-semibold">Artikel</h3>
        <Button variant="outline" size="sm" onClick={alleUmschalten} disabled={!treffer.length}
          data-testid="artikel-alle-umschalten">
          {alleOffen ? 'Alle zuklappen' : 'Alle aufklappen'}
        </Button>
      </div>
      <SearchField value={suche} onChange={setSuche} testId="artikel-suche"
        placeholder="Nummer, Maß, Material, Druck oder Merkmal, z. B. „200x300 ldpe“"
        resultCount={treffer.length} totalCount={variants.length} entityLabel="Artikeln"
        emptyText="Kein Artikel passt zu dieser Suche" />

      <div className="card overflow-x-auto">
        <table className="table" data-testid="artikel-tabelle">
          <thead>
            <tr className="whitespace-nowrap">
              <th className="w-8" aria-label="Aufklappen" />
              <th>Artikelnummer</th>
              <th>Maße (mm)</th>
              {mitMaterial && <th>Material</th>}
              {mitDruck && <th>Druck</th>}
              <th>Merkmale</th>
              <th className="text-right">Gewicht/1000</th>
              <th className="w-10" aria-label="Aktionen" />
            </tr>
          </thead>
          <tbody>
            {treffer.map((t) => {
              const { variant, index } = t;
              const schluessel = zeilenSchluessel(t);
              const istOffen = offen.has(schluessel);
              const kurz = merkmaleKurz(variant, schemaFuer(variant));
              const gewicht = zahl(variant.weight_per_1000);
              return (
                <React.Fragment key={schluessel}>
                  <tr className="cursor-pointer align-top" onClick={() => umschalten(schluessel)}
                    data-testid={`artikel-zeile-${variant.id}`}>
                    <td>
                      <button type="button" aria-expanded={istOffen}
                        aria-label={istOffen ? 'Details zuklappen' : 'Details aufklappen'}
                        onClick={(e) => { e.stopPropagation(); umschalten(schluessel); }}
                        className="text-gray-500 hover:text-[#86154B]">
                        {istOffen ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
                      </button>
                    </td>
                    <td onClick={(e) => e.stopPropagation()} className="cursor-auto whitespace-nowrap">
                      <Artikelnummer variant={variant} onChangeNumber={onChangeNumber} />
                    </td>
                    <td className="whitespace-nowrap tabular-nums">{masseText(variant) || '—'}</td>
                    {mitMaterial && <td>{materialText(variant, resolveProperty) || '—'}</td>}
                    {mitDruck && <td>{druckText(variant, resolveProperty) || '—'}</td>}
                    <td className="max-w-xs">
                      <span className="block truncate text-gray-700" title={kurz}
                        data-testid={`artikel-merkmale-${variant.id}`}>{kurz || '—'}</span>
                    </td>
                    <td className="text-right whitespace-nowrap tabular-nums">{gewicht ? `${gewicht} kg` : '—'}</td>
                    <td onClick={(e) => e.stopPropagation()} className="cursor-auto">
                      <Button size="sm" variant="ghost" onClick={() => onDeleteVariant(index)}
                        title="Artikel löschen" data-testid={`artikel-loeschen-${variant.id}`}>
                        <Trash2 className="h-4 w-4 text-red-500" />
                      </Button>
                    </td>
                  </tr>
                  {istOffen && (
                    <tr className="bg-gray-50 hover:bg-gray-50">
                      <td />
                      <td colSpan={spalten - 1}>
                        <ArtikelDetails variant={variant} resolveProperty={resolveProperty} apiClient={apiClient} />
                      </td>
                    </tr>
                  )}
                </React.Fragment>
              );
            })}
            {!treffer.length && (
              <tr>
                <td colSpan={spalten} className="py-8 text-center text-gray-500">
                  Kein Artikel passt zu „{suche.trim()}“.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
};

export default ArticleVariantsTab;
