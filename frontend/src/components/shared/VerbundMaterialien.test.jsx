import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import VerbundMaterialien from './VerbundMaterialien';
import { PositionSpecifications } from '../sales/salesinquiry/PositionSpecifications';
import InquiryPositionCard from '../purchase/purchase-inquiries/InquiryPositionCard';

vi.mock('./TemplateFieldsSection', () => ({ default: () => null }));
vi.mock('./AttachmentUploader', () => ({ default: () => null }));
vi.mock('./StaffelmengenFeld', () => ({ default: () => null }));

// Verbundmaterialien (seit 2026-11-25 eine gemeinsame Komponente): dieselbe
// Eingabe in der Verkaufsanfrage, der Direktanlage der Einkaufsanfrage und auf
// deren Detailseite.

const TYPEN = [
  { value: 'ldpe', label: 'LDPE', is_active: true },
  { value: 'pet', label: 'PET', is_active: true },
  { value: 'alu', label: 'Aluminium', is_active: true },
  { value: 'alt', label: 'Altmaterial', is_active: false },
];

describe('VerbundMaterialien', () => {
  const zeigen = (value) => {
    const onChange = vi.fn();
    render(<VerbundMaterialien value={value} materialTypes={TYPEN.filter((m) => m.is_active)}
      onChange={onChange} testIdPrefix="v" />);
    return onChange;
  };

  it('ohne Verbund: Hinweis und Knopf', () => {
    const onChange = zeigen([]);
    expect(screen.getByText('Kein Verbundmaterial – nur Hauptmaterial')).toBeInTheDocument();
    fireEvent.click(screen.getByTestId('v-add'));
    expect(onChange).toHaveBeenCalledWith([{ material: '', thickness: '' }]);
  });

  it('ändert Material und Stärke einer Schicht', () => {
    const onChange = zeigen([{ material: 'pet', thickness: 12 }, { material: '', thickness: '' }]);
    expect(screen.getByText('Material 2')).toBeInTheDocument();
    expect(screen.getByText('Material 3')).toBeInTheDocument();
    fireEvent.change(screen.getByTestId('v-material-1'), { target: { value: 'alu' } });
    expect(onChange).toHaveBeenLastCalledWith([{ material: 'pet', thickness: 12 }, { material: 'alu', thickness: '' }]);
    fireEvent.change(screen.getByTestId('v-thickness-0'), { target: { value: '15' } });
    expect(onChange).toHaveBeenLastCalledWith([{ material: 'pet', thickness: '15' }, { material: '', thickness: '' }]);
  });

  it('entfernt eine Schicht', () => {
    const onChange = zeigen([{ material: 'pet', thickness: 12 }, { material: 'alu', thickness: 9 }]);
    fireEvent.click(screen.getByTestId('v-remove-0'));
    expect(onChange).toHaveBeenCalledWith([{ material: 'alu', thickness: 9 }]);
  });

  it('höchstens drei Schichten', () => {
    zeigen([{ material: 'pet' }, { material: 'alu' }, { material: 'ldpe' }]);
    expect(screen.queryByTestId('v-add')).not.toBeInTheDocument();
  });

  it('bietet nur aktive Materialien an', () => {
    zeigen([{ material: '', thickness: '' }]);
    const optionen = [...screen.getByTestId('v-material-0').querySelectorAll('option')].map((o) => o.textContent);
    expect(optionen).toEqual(['Bitte wählen', 'LDPE', 'PET', 'Aluminium']);
  });
});

describe('Verkaufsanfrage – Verbund unverändert', () => {
  const zeigen = (article, position) => {
    const onUpdate = vi.fn();
    render(<PositionSpecifications article={article} position={{ staffed_prices: [], ...position }}
      productSettings={{ material_types: TYPEN }} weightRules={[]} onUpdate={onUpdate} />);
    return onUpdate;
  };

  it('erscheint bei Material am Produkt und meldet an compound_materials', () => {
    const onUpdate = zeigen({ id: 'a', name: 'Beutel', has_material: true },
      { compound_materials: [{ material: 'pet', thickness: 12 }] });
    expect(screen.getByText('Verbundmaterialien')).toBeInTheDocument();
    expect(screen.getByText('Material 2')).toBeInTheDocument();
    fireEvent.click(screen.getByText('Verbund hinzufügen'));
    expect(onUpdate).toHaveBeenCalledWith('compound_materials',
      [{ material: 'pet', thickness: 12 }, { material: '', thickness: '' }]);
  });

  it('fehlt ohne Material am Produkt', () => {
    zeigen({ id: 'a', name: 'Karton', has_material: false }, {});
    expect(screen.queryByText('Verbundmaterialien')).not.toBeInTheDocument();
  });
});

describe('Direktanlage der Einkaufsanfrage – Verbund', () => {
  const PRODUKT = { id: 'a', name: 'Flachbeutel', has_material: true, variants: [] };
  const zeigen = (position, produkt = PRODUKT) => {
    const updatePosition = vi.fn();
    render(
      <InquiryPositionCard
        position={{ position_number: 1, staffed_prices: [], ...position }}
        index={0} positionsCount={1}
        articles={[produkt]} suppliers={[]} productSettings={{ material_types: TYPEN }}
        articleSearchTerms={{}} setArticleSearchTerms={vi.fn()}
        variantSearchTerms={{}} setVariantSearchTerms={vi.fn()}
        showArticleDropdown={{}} setShowArticleDropdown={vi.fn()}
        showVariantDropdown={{}} setShowVariantDropdown={vi.fn()}
        updatePosition={updatePosition} updatePositionFields={vi.fn()} removePosition={vi.fn()}
        selectArticle={vi.fn()} selectVariant={vi.fn()}
        customerId="k1" apiClient={{}} toast={vi.fn()} setAttachments={vi.fn()}
      />,
    );
    return updatePosition;
  };

  it('mit gewähltem Artikel: Verbund eingeben', () => {
    const updatePosition = zeigen({ article_id: 'a', variant_id: 'v1', material: 'ldpe',
      material_thickness: 50, compound_materials: [{ material: 'pet', thickness: 12 }] });
    expect(screen.getByTestId('inquiry-verbund-0-material-0')).toHaveValue('pet');
    fireEvent.click(screen.getByTestId('inquiry-verbund-0-add'));
    expect(updatePosition).toHaveBeenCalledWith(0, 'compound_materials',
      [{ material: 'pet', thickness: 12 }, { material: '', thickness: '' }]);
  });

  it('ohne Material am Produkt kein Verbund', () => {
    zeigen({ article_id: 'a', variant_id: 'v1', material: '' },
      { ...PRODUKT, has_material: false });
    expect(screen.queryByTestId('inquiry-verbund-0-add')).not.toBeInTheDocument();
  });
});
