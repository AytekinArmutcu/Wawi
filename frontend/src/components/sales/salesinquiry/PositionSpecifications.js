/**
 * Kern-Produkteigenschaften für Verkaufsanfragen nach dem Template-Refactor:
 *  - Material (inkl. Stärke + Material-Alternativen, ohne Finish)
 *  - Verbundmaterialien
 *  - Maße & Gewicht (inkl. Zusatzmaße)
 *  - Druck-Hauptauswahl (Seiten + Farbanzahl)
 *  - Staffelmengen
 *
 * Alles was früher hier war (Bündelung, Karton, Verpackung, Stanzung,
 * Klebestreifen, Zip, Füllung, Rollen, Inlay, Druck-Motiv, Material-Finish)
 * wird jetzt über Produkt-Templates (Form Builder) erfasst.
 */
import React from 'react';
import { Plus, Trash2, X, Info } from 'lucide-react';
import { Button } from '../../ui/button';
import { Input } from '../../ui/input';
import { describeWeightCalculation } from './InquiryFormHelpers';

export const PositionSpecifications = ({
  article, position, productSettings, weightRules, onUpdate, onDuplicateForDimensions, groupPositions
}) => {
  if (!article) return null;

  const materialTypes = (productSettings?.material_types || []).filter((m) => m.is_active);
  const materialLookOptions = (productSettings?.material_look_options || []).filter((m) => m.is_active);
  const printMotifOptions = (productSettings?.print_motif_options || []).filter((m) => m.is_active);
  const weightTooltip = describeWeightCalculation(position, article?.name || '', weightRules);

  return (
    <div className="border-t pt-4">
      <h4 className="font-semibold text-gray-900 mb-4">Produkteigenschaften</h4>

      {/* Material */}
      {article.has_material && (
        <div className="mb-4">
          <div className="flex justify-between items-center mb-2">
            <h5 className="text-sm font-medium text-gray-700">Material (Hauptauswahl)</h5>
            <Button
              type="button" size="sm" variant="outline"
              onClick={() => {
                const alternatives = position.material_alternatives || [];
                onUpdate('material_alternatives', [
                  ...alternatives,
                  { id: Date.now().toString(), material: '', material_thickness: '', compound_materials: [] }
                ]);
              }}
            >
              <Plus className="h-3 w-3 mr-1" />
              Alternative hinzufügen
            </Button>
          </div>
          <div className="grid grid-cols-3 gap-4">
            <div>
              <label className="form-label text-xs">Material</label>
              <select className="form-input" value={position.material || ''} onChange={(e) => onUpdate('material', e.target.value)}>
                <option value="">Bitte wählen</option>
                {materialTypes.map((m) => (<option key={m.value} value={m.value}>{m.label}</option>))}
              </select>
            </div>
            <div>
              <label className="form-label text-xs">Stärke (µ)</label>
              <Input type="number" step="0.1" value={position.material_thickness || ''} onChange={(e) => onUpdate('material_thickness', e.target.value)} />
            </div>
            <div>
              <label className="form-label text-xs">Material-Optik</label>
              <select
                className="form-input"
                value={position.material_look || ''}
                onChange={(e) => onUpdate('material_look', e.target.value)}
                data-testid="position-material-look"
              >
                <option value="">Bitte wählen</option>
                {materialLookOptions.map((m) => (
                  <option key={m.value} value={m.value}>{m.label}</option>
                ))}
              </select>
            </div>
          </div>

          {position.material_alternatives && position.material_alternatives.length > 0 && (
            <div className="mt-3 space-y-2">
              <h6 className="text-xs font-semibold text-gray-600">Material-Alternativen:</h6>
              {position.material_alternatives.map((alt, altIndex) => (
                <div key={alt.id || altIndex} className="bg-gray-50 border border-gray-200 rounded p-2">
                  <div className="flex justify-between items-center mb-1">
                    <span className="text-xs font-medium text-gray-700">Alternative {altIndex + 1}</span>
                    <button
                      type="button"
                      className="text-red-400 hover:text-red-600"
                      onClick={() => {
                        const next = position.material_alternatives.filter((_, i) => i !== altIndex);
                        onUpdate('material_alternatives', next);
                      }}
                    >
                      <X className="h-3 w-3" />
                    </button>
                  </div>
                  <div className="grid grid-cols-3 gap-2">
                    <select
                      className="form-input text-sm"
                      value={alt.material || ''}
                      onChange={(e) => {
                        const alts = [...position.material_alternatives];
                        alts[altIndex] = { ...alts[altIndex], material: e.target.value };
                        onUpdate('material_alternatives', alts);
                      }}
                    >
                      <option value="">Material wählen</option>
                      {materialTypes.map((m) => (<option key={m.value} value={m.value}>{m.label}</option>))}
                    </select>
                    <Input
                      type="number" step="0.1" placeholder="Stärke µ" className="text-sm"
                      value={alt.material_thickness || ''}
                      onChange={(e) => {
                        const alts = [...position.material_alternatives];
                        alts[altIndex] = { ...alts[altIndex], material_thickness: e.target.value };
                        onUpdate('material_alternatives', alts);
                      }}
                    />
                    <select
                      className="form-input text-sm"
                      value={alt.material_look || ''}
                      onChange={(e) => {
                        const alts = [...position.material_alternatives];
                        alts[altIndex] = { ...alts[altIndex], material_look: e.target.value };
                        onUpdate('material_alternatives', alts);
                      }}
                      data-testid={`material-alt-look-${altIndex}`}
                    >
                      <option value="">Optik wählen</option>
                      {materialLookOptions.map((m) => (
                        <option key={m.value} value={m.value}>{m.label}</option>
                      ))}
                    </select>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Verbundmaterialien */}
      {article.has_material && (
        <div className="mb-4">
          <div className="flex justify-between items-center mb-2">
            <h5 className="text-sm font-medium text-gray-700">Verbundmaterialien</h5>
            {(position.compound_materials || []).length < 3 && (
              <Button type="button" size="sm" variant="outline" onClick={() => {
                const cm = [...(position.compound_materials || []), { material: '', thickness: '' }];
                onUpdate('compound_materials', cm);
              }}>
                <Plus className="h-3 w-3 mr-1" />Verbund hinzufügen
              </Button>
            )}
          </div>
          {(position.compound_materials || []).length > 0 ? (
            <div className="space-y-2">
              {position.compound_materials.map((cm, cmIdx) => (
                <div key={cmIdx} className="grid grid-cols-3 gap-3 items-end bg-gray-50 rounded p-2">
                  <div>
                    <label className="form-label text-xs">Material {cmIdx + 2}</label>
                    <select className="form-input text-sm" value={cm.material || ''} onChange={(e) => {
                      const updated = [...position.compound_materials];
                      updated[cmIdx] = { ...cm, material: e.target.value };
                      onUpdate('compound_materials', updated);
                    }}>
                      <option value="">Bitte wählen</option>
                      {materialTypes.map((m) => (<option key={m.value} value={m.value}>{m.label}</option>))}
                    </select>
                  </div>
                  <div>
                    <label className="form-label text-xs">Stärke (µ)</label>
                    <Input type="number" step="0.1" className="text-sm" value={cm.thickness || ''} onChange={(e) => {
                      const updated = [...position.compound_materials];
                      updated[cmIdx] = { ...cm, thickness: e.target.value };
                      onUpdate('compound_materials', updated);
                    }} />
                  </div>
                  <Button type="button" size="sm" variant="ghost" onClick={() => {
                    const updated = position.compound_materials.filter((_, i) => i !== cmIdx);
                    onUpdate('compound_materials', updated);
                  }}>
                    <Trash2 className="h-3 w-3 text-red-500" />
                  </Button>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-xs text-gray-400">Kein Verbundmaterial – nur Hauptmaterial</p>
          )}
        </div>
      )}

      {/* Maße & Gewicht */}
      <div className="mb-4">
        <div className="flex justify-between items-center mb-2">
          <h5 className="text-sm font-medium text-gray-700">Maße & Gewicht</h5>
          {onDuplicateForDimensions && (
            <Button type="button" size="sm" variant="outline" onClick={onDuplicateForDimensions} data-testid="add-dimension-variant-btn">
              <Plus className="h-3 w-3 mr-1" />Weitere Maße hinzufügen
            </Button>
          )}
        </div>
        {position.group_id && groupPositions && groupPositions.length > 0 && (
          <div className="bg-amber-50 border border-amber-200 rounded px-2.5 py-1.5 mb-2 text-xs text-amber-700">
            Gruppiert mit {groupPositions.length} weiteren Position(en) für Mail-Zusammenfassung (Pos. {groupPositions.map(p => p.position_number).join(', ')})
          </div>
        )}
        <div className="grid grid-cols-3 gap-4">
          <div>
            <label className="form-label text-xs">Breite (mm)</label>
            <Input type="number" step="0.1" value={position.width || ''} onChange={(e) => onUpdate('width', e.target.value)} />
          </div>
          <div>
            <label className="form-label text-xs">Länge (mm)</label>
            <Input type="number" step="0.1" value={position.length || ''} onChange={(e) => onUpdate('length', e.target.value)} />
          </div>
          <div>
            <label className="form-label text-xs flex items-center gap-1">
              <span>Gewicht/1000 {weightRules ? '(auto)' : '(kg)'}</span>
              {weightTooltip && (
                <span
                  title={weightTooltip}
                  className="text-gray-400 hover:text-[#86154B] cursor-help"
                  data-testid="weight-info-tooltip"
                  aria-label="Berechnungsdetails"
                >
                  <Info className="h-3 w-3" />
                </span>
              )}
            </label>
            <Input type="number" step="0.01" value={position.weight_per_1000 || ''} onChange={(e) => onUpdate('weight_per_1000', e.target.value)} className={weightRules && position.weight_per_1000 ? 'bg-green-50' : ''} />
          </div>
        </div>

        {(article.has_bottom_width || article.has_bottom_fold || article.has_header || article.has_side_pocket || article.has_folds || article.has_flap) && (
          <div className="mt-3">
            <h6 className="text-xs font-medium text-gray-500 mb-2">Zusätzliche Maße</h6>
            <div className="grid grid-cols-3 gap-4">
              {article.has_bottom_width && (
                <div>
                  <label className="form-label text-xs">Breite unten (mm)</label>
                  <Input type="number" step="0.1" value={position.bottom_width || ''} onChange={(e) => onUpdate('bottom_width', e.target.value)} />
                </div>
              )}
              {article.has_bottom_fold && (
                <div>
                  <label className="form-label text-xs">Bodenfalte (mm)</label>
                  <Input type="number" step="0.1" value={position.bottom_fold || ''} onChange={(e) => onUpdate('bottom_fold', e.target.value)} />
                </div>
              )}
              {article.has_header && (
                <div>
                  <label className="form-label text-xs">Header (mm)</label>
                  <Input type="number" step="0.1" value={position.header_size || ''} onChange={(e) => onUpdate('header_size', e.target.value)} />
                </div>
              )}
              {article.has_side_pocket && (
                <div>
                  <label className="form-label text-xs">Seitentasche (mm)</label>
                  <Input type="number" step="0.1" value={position.side_pocket || ''} onChange={(e) => onUpdate('side_pocket', e.target.value)} />
                </div>
              )}
              {article.has_folds && (
                <div>
                  <label className="form-label text-xs">Falten (mm)</label>
                  <Input type="number" step="0.1" value={position.folds || ''} onChange={(e) => onUpdate('folds', e.target.value)} />
                </div>
              )}
              {article.has_flap && (
                <div>
                  <label className="form-label text-xs">Klappe (mm)</label>
                  <Input type="number" step="0.1" value={position.flap || ''} onChange={(e) => onUpdate('flap', e.target.value)} />
                </div>
              )}
            </div>
          </div>
        )}
      </div>

      {/* Druck */}
      {article.has_printing && (
        <div className="mb-4">
          <div className="flex justify-between items-center mb-2">
            <h5 className="text-sm font-medium text-gray-700">Druck (Hauptauswahl)</h5>
            <Button
              type="button" size="sm" variant="outline"
              onClick={() => {
                const alts = position.print_alternatives || [];
                onUpdate('print_alternatives', [
                  ...alts,
                  { id: Date.now().toString(), print_sides: '', color_count: '', print_motif: '' },
                ]);
              }}
              data-testid="add-print-alternative"
            >
              <Plus className="h-3 w-3 mr-1" />
              Alternative hinzufügen
            </Button>
          </div>
          <div className="grid grid-cols-3 gap-4">
            <div>
              <label className="form-label text-xs">Druckseiten</label>
              <select className="form-input" value={position.print_sides || 'none'} onChange={(e) => onUpdate('print_sides', e.target.value)}>
                <option value="none">Kein Druck</option>
                {productSettings?.print_sides_options?.filter(p => p.is_active).map(option => (
                  <option key={option.value} value={option.value}>{option.label}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="form-label text-xs">Farbanzahl</label>
              <select className="form-input" value={position.color_count || '0'} onChange={(e) => onUpdate('color_count', e.target.value)}>
                <option value="0">0</option>
                {productSettings?.color_count_options?.filter(c => c.is_active).map(option => (
                  <option key={option.value} value={option.value}>{option.label}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="form-label text-xs">Druckmotiv</label>
              <select
                className="form-input"
                value={position.print_motif || ''}
                onChange={(e) => onUpdate('print_motif', e.target.value)}
                data-testid="position-print-motif"
              >
                <option value="">Bitte wählen</option>
                {printMotifOptions.map((m) => (
                  <option key={m.value} value={m.value}>{m.label}</option>
                ))}
              </select>
            </div>
          </div>

          {position.print_alternatives && position.print_alternatives.length > 0 && (
            <div className="mt-3 space-y-2">
              <h6 className="text-xs font-semibold text-gray-600">Druck-Alternativen:</h6>
              {position.print_alternatives.map((alt, altIndex) => (
                <div key={alt.id || altIndex} className="bg-gray-50 border border-gray-200 rounded p-2">
                  <div className="flex justify-between items-center mb-1">
                    <span className="text-xs font-medium text-gray-700">Alternative {altIndex + 1}</span>
                    <button
                      type="button"
                      className="text-red-400 hover:text-red-600"
                      onClick={() => {
                        const next = position.print_alternatives.filter((_, i) => i !== altIndex);
                        onUpdate('print_alternatives', next);
                      }}
                      data-testid={`del-print-alt-${altIndex}`}
                    >
                      <X className="h-3 w-3" />
                    </button>
                  </div>
                  <div className="grid grid-cols-3 gap-2">
                    <select
                      className="form-input text-sm"
                      value={alt.print_sides || ''}
                      onChange={(e) => {
                        const alts = [...position.print_alternatives];
                        alts[altIndex] = { ...alts[altIndex], print_sides: e.target.value };
                        onUpdate('print_alternatives', alts);
                      }}
                      data-testid={`print-alt-sides-${altIndex}`}
                    >
                      <option value="">Druckseiten wählen</option>
                      {productSettings?.print_sides_options?.filter(p => p.is_active).map((o) => (
                        <option key={o.value} value={o.value}>{o.label}</option>
                      ))}
                    </select>
                    <select
                      className="form-input text-sm"
                      value={alt.color_count || ''}
                      onChange={(e) => {
                        const alts = [...position.print_alternatives];
                        alts[altIndex] = { ...alts[altIndex], color_count: e.target.value };
                        onUpdate('print_alternatives', alts);
                      }}
                      data-testid={`print-alt-color-${altIndex}`}
                    >
                      <option value="">Farbanzahl wählen</option>
                      {productSettings?.color_count_options?.filter(c => c.is_active).map((o) => (
                        <option key={o.value} value={o.value}>{o.label}</option>
                      ))}
                    </select>
                    <select
                      className="form-input text-sm"
                      value={alt.print_motif || ''}
                      onChange={(e) => {
                        const alts = [...position.print_alternatives];
                        alts[altIndex] = { ...alts[altIndex], print_motif: e.target.value };
                        onUpdate('print_alternatives', alts);
                      }}
                      data-testid={`print-alt-motif-${altIndex}`}
                    >
                      <option value="">Motiv wählen</option>
                      {printMotifOptions.map((m) => (
                        <option key={m.value} value={m.value}>{m.label}</option>
                      ))}
                    </select>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Staffelmengen wurden in InquiryPositionForm verschoben (nach Template). */}
    </div>
  );
};
