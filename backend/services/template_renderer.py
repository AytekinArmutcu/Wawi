"""
Shared renderer for dynamic Product-Template values.

Used by both pdf_service (PDF generation) and email_service (email previews
and outgoing mails) so that translations, alternatives handling and option
label-resolution behave identically in all outputs.

Pure module – no DB access. Caller must pre-load the templates_map via
``load_templates_for_items`` (see backend/routes/helpers.py) and pass it in.
"""
from __future__ import annotations

import math
from datetime import datetime
from typing import Optional, List, Tuple


# Language-aware Ja/Nein Labels für Toggle-Felder
YES_NO_MAP = {
    "de": ("Ja", "Nein"),
    "en": ("Yes", "No"),
    "tr": ("Evet", "Hayır"),
}

# ---------------------------------------------------------------------------
# Schmückungen ("Decorations")
# ---------------------------------------------------------------------------
# Schmückungen liegen flach in ``item['decorations']`` als {key: zusatztext}.
# Kernfelder nutzen ihren blanken Feldnamen ("material", "print_sides"),
# Template-Felder das Präfix unten – sonst könnte ein Template-Feld mit dem
# Schlüssel "material" die Kernfeld-Schmückung überschreiben.
#
# Spiegelbild im Frontend: frontend/src/components/shared/decorationFields.js
DECORATION_PREFIX = "tpl:"


def decoration_key(field_key: str, instance_idx: Optional[int] = None) -> str:
    """Schlüssel einer Template-Schmückung.

    ``instance_idx`` ist 1-basiert und wird nur bei ``allow_multiple``-Feldern
    gesetzt – dort wird jede Instanz einzeln geschmückt.
    """
    base = f"{DECORATION_PREFIX}{field_key}"
    return f"{base}#{instance_idx}" if instance_idx is not None else base


def apply_decoration(rendered: str, decorations: Optional[dict], key: str) -> str:
    """Zusatztext an einen fertig gerenderten Wert anhängen.

    Gleiche Semantik wie ``pdf_service._decorate``: das Original bleibt stehen,
    der Zusatz kommt dahinter. Wird bewusst *nach* dem kompletten Wert
    angehängt, also auch hinter einem ``(Alt: …)``-Block.
    """
    if not rendered or not decorations:
        return rendered
    extra = decorations.get(key)
    return f"{rendered} {_escape(extra)}" if extra else rendered


def _escape(text) -> str:
    """HTML-escape to avoid breaking markup."""
    if text is None:
        return ""
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def resolve_template_schema(templates_map: dict, template_id, template_version) -> Optional[dict]:
    """Find the template schema for an item.

    Renderer priority: ``latest`` current schema first (so option translation
    updates are applied to historic inquiries), then the version-snapshot.
    The snapshot is only used if the current template was deleted.
    """
    if not template_id or not templates_map:
        return None
    latest = templates_map.get(f"{template_id}:latest")
    if latest:
        return latest
    if template_version is not None:
        key = f"{template_id}:{template_version}"
        if key in templates_map:
            return templates_map[key]
    return None


def is_field_visible(field: Optional[dict], template_values: dict) -> bool:
    """Evaluates whether a template field should be rendered/considered.

    A field with no ``condition`` is always visible. With a condition, the
    parent field's current value (in ``template_values``) must match one of
    the trigger values:
      - select / text / number / date: direct string equality
      - multiselect: any of the selected values matches
      - toggle: bool stringified ('true'/'false') matches a trigger value
    Alternatives-wrapped values are unwrapped to their ``primary`` first.
    """
    if not field:
        return True
    cond = field.get("condition")
    if not cond:
        return True
    parent_key = cond.get("field_key")
    triggers = cond.get("values") or []
    if not parent_key or not triggers:
        return True

    parent_val = (template_values or {}).get(parent_key)
    if isinstance(parent_val, dict) and "primary" in parent_val:
        parent_val = parent_val.get("primary")

    if parent_val is None or parent_val == "":
        return False
    # Beide Seiten als Text in derselben Schreibweise (AUDIT.md #124) - auch die
    # Ausloeser: in Altbestand und Versionen stehen sie mitunter als Zahl.
    texte = [bedingungs_text(t) for t in triggers]
    if isinstance(parent_val, list):
        return any(bedingungs_text(v) in texte for v in parent_val)
    if isinstance(parent_val, bool):
        return bedingungs_text(parent_val) in [t.lower() for t in texte]
    return bedingungs_text(parent_val) in texte


def bedingungs_text(wert) -> str:
    """Ein Wert als Text, **genau** wie `String()` im Browser ihn schreibt.

    Spiegel von `conditionText` in
    `frontend/src/components/shared/templateValueFormat.js`. Vorher verglich
    das Backend `str(wert)` gegen die rohen Ausloeser, das Frontend
    `String(wert)` gegen die Ausloeser als Text (AUDIT.md #124). Die Maske
    zeigte dann ein Feld, das im PDF fehlte: `str(2.0)` ist `"2.0"`,
    `String(2.0)` ist `"2"`; ein als Zahl gespeicherter Ausloeser traf nur im
    Browser; `True` als Ausloeser nur im Backend.
    """
    if wert is None:
        return ""
    if isinstance(wert, bool):
        return "true" if wert else "false"
    if isinstance(wert, float) and math.isfinite(wert) and wert.is_integer():
        return str(int(wert))
    return str(wert)


def format_template_value(field: Optional[dict], value, language: str, show_alternatives: bool = True,
                          alternativen: Optional[str] = None) -> str:
    """Format a single template value with HTML output.

    Handles:
      - Alternativen-Struktur {primary, alternatives: [...]}
      - select / multiselect: resolve option label, fallback translation per language
      - toggle: Ja/Nein (DE/EN/TR)
      - date: DD.MM.YYYY
      - text/number: raw

    ``alternativen`` waehlt die Schreibweise der Alternativen: ohne Angabe wie
    bisher ``Wert <i>(Alt: a, b)</i>``, mit einem Wort (das Angebots-PDF,
    CLAUDE.md 5.5i: "alternativ") ``Wert <span class="alt">alternativ a, b</span>``.
    """
    if value is None or value == "":
        return ""
    if isinstance(value, list) and len(value) == 0:
        return ""

    # Alternativen-Struktur: {primary, alternatives}
    if isinstance(value, dict) and 'primary' in value and 'alternatives' in value:
        primary = value.get('primary')
        alts = value.get('alternatives') or []
        primary_str = format_template_value(field, primary, language, show_alternatives=show_alternatives)
        if not primary_str:
            return ""
        if not show_alternatives or not alts:
            return primary_str
        alt_strs = [
            s for s in (format_template_value(field, a, language, show_alternatives=show_alternatives) for a in alts)
            if s
        ]
        if not alt_strs:
            return primary_str
        if alternativen:
            return (f'{primary_str} <span class="alt">{_escape(alternativen)} '
                    f'{", ".join(alt_strs)}</span>')
        return f"{primary_str} <i>(Alt: {', '.join(alt_strs)})</i>"

    ftype = (field or {}).get('type') if field else None

    if ftype == 'toggle':
        yes_no = YES_NO_MAP.get(language, YES_NO_MAP['de'])
        return yes_no[0] if value else yes_no[1]

    if ftype == 'select':
        for opt in (field.get('options') or []):
            if str(opt.get('value')) == str(value):
                lbl = (opt.get('translations') or {}).get(language) if language != 'de' else None
                if not lbl:
                    lbl = opt.get('label') or value
                return _escape(str(lbl))
        return _escape(str(value))

    if ftype == 'multiselect' and isinstance(value, list):
        labels = []
        opts = (field or {}).get('options') or []
        for v in value:
            match_opt = next((o for o in opts if str(o.get('value')) == str(v)), None)
            if match_opt:
                lbl = (match_opt.get('translations') or {}).get(language) if language != 'de' else None
                if not lbl:
                    lbl = match_opt.get('label') or v
            else:
                lbl = v
            labels.append(_escape(str(lbl)))
        return ', '.join(labels)

    if ftype == 'date':
        try:
            if isinstance(value, datetime):
                return value.strftime('%d.%m.%Y')
            if isinstance(value, str):
                return datetime.fromisoformat(value.replace('Z', '+00:00')).strftime('%d.%m.%Y')
        except (ValueError, TypeError):
            pass
        return _escape(str(value))

    # text / number / fallback
    return _escape(str(value))


def build_template_specs(
    item: dict,
    templates_map: dict,
    language: str,
    show_alternatives: bool = True,
    decorations: Optional[dict] = None,
    alternativen: Optional[str] = None,
) -> List[Tuple[str, str]]:
    """Return a list of ``(label, html_value)`` tuples for an item.

    Caller decides how to render (inline with ``<b>``, table rows, etc.).
    ``alternativen``: Schreibweise der Alternativen, siehe
    :func:`format_template_value` (ohne Angabe unveraendert).

    ``decorations`` sind die Schmückungen der Position; Template-Felder werden
    darin unter ``tpl:<key>`` bzw. ``tpl:<key>#<instanz>`` geführt. Ohne Angabe
    werden sie aus ``item['decorations']`` gelesen – sie gehören zur Position,
    kein Aufrufer soll sie vergessen können. Ohne Schmückungen ist die Ausgabe
    unverändert.
    """
    template_id = item.get('template_id')
    template_values = item.get('template_values') or {}
    if not template_id or not template_values:
        return []
    if decorations is None:
        decorations = item.get('decorations')

    schema = resolve_template_schema(templates_map or {}, template_id, item.get('template_version'))
    if not schema:
        # Schema nicht mehr verfügbar -> rohe key:value Paare
        out: List[Tuple[str, str]] = []
        for k, v in template_values.items():
            rendered = format_template_value(None, v, language, show_alternatives=show_alternatives,
                                             alternativen=alternativen)
            if rendered:
                out.append((_escape(k), apply_decoration(rendered, decorations, decoration_key(k))))
        return out

    fields = sorted(schema.get('fields') or [], key=lambda f: f.get('order') or 0)
    # Eltern-Keys, die "Mehrere Einträge" erlauben – ihre conditional children
    # dürfen NICHT auf Top-Level erscheinen, da sie pro Instanz gerendert werden.
    multi_parent_keys = {f.get('key') for f in fields if f.get('allow_multiple')}

    out = []
    for f in fields:
        key = f.get('key')
        if key not in template_values:
            continue
        # Kinder eines Multi-Parents werden zusammen mit den Instanzen gerendert.
        cond = f.get('condition')
        if cond and cond.get('field_key') in multi_parent_keys:
            continue
        if not is_field_visible(f, template_values):
            continue

        # Multi-Allowed: pro Instanz Hauptwert + sichtbare Kinder rendern.
        if f.get('allow_multiple'):
            instances = template_values.get(key) or []
            if not isinstance(instances, list):
                continue
            child_fields = [
                cf for cf in fields
                if (cf.get('condition') or {}).get('field_key') == key
            ]
            for idx, inst in enumerate(instances, start=1):
                if not isinstance(inst, dict):
                    continue
                main_val = inst.get(key)
                main_rendered = format_template_value(f, main_val, language, show_alternatives=show_alternatives,
                                                      alternativen=alternativen)
                if not main_rendered:
                    continue
                inst_label = f"{f.get('label') or key} #{idx}" if len(instances) > 1 else (f.get('label') or key)
                # Jede Instanz wird einzeln geschmückt (tpl:<key>#<idx>)
                main_rendered = apply_decoration(main_rendered, decorations, decoration_key(key, idx))
                out.append((_escape(inst_label), main_rendered))
                # Kinder gegen die Instanz-Werte (children-dict) auswerten
                children = inst.get('children') or {}
                for cf in child_fields:
                    ck = cf.get('key')
                    if ck not in children:
                        continue
                    if not is_field_visible(cf, {key: main_val, **children}):
                        continue
                    crendered = format_template_value(cf, children[ck], language, show_alternatives=show_alternatives,
                                                      alternativen=alternativen)
                    if not crendered:
                        continue
                    out.append((_escape(f"  ↳ {cf.get('label') or ck}"), crendered))
            continue

        rendered = format_template_value(f, template_values[key], language, show_alternatives=show_alternatives,
                                         alternativen=alternativen)
        if not rendered:
            continue
        rendered = apply_decoration(rendered, decorations, decoration_key(key))
        out.append((_escape(f.get('label') or key), rendered))
    return out


def _format_value_no_label(field: Optional[dict], value, language: str) -> str:
    """Like format_template_value but for the compact label-less view.
    Alternatives are RETURNED SEPARATELY (caller decides separator).
    Returns (primary, [alternatives]).
    """
    return format_template_value(field, value, language, show_alternatives=False)


def build_template_values_compact(
    item: dict,
    templates_map: dict,
    language: str,
    alternative_word: str = "alternativ",
    decorations: Optional[dict] = None,
) -> str:
    """Compact, label-free joined template values.

    Conventions:
      • Conditional sub-fields are appended to their parent value with a space:
        ``Luftloch 5 mm``
      • Multi-instance fields are joined per instance with `` / ``:
        ``Luftloch 5 mm / Stern 3 mm``
      • Alternatives (``{primary, alternatives}``) at field level are connected
        with `` <b>alternativ</b> ``.
    Output is HTML-safe (uses _escape in format_template_value).
    """
    template_id = item.get('template_id')
    template_values = item.get('template_values') or {}
    if not template_id or not template_values:
        return ""
    if decorations is None:
        decorations = item.get('decorations')

    schema = resolve_template_schema(templates_map or {}, template_id, item.get('template_version'))
    if not schema:
        return ""

    fields = sorted(schema.get('fields') or [], key=lambda f: f.get('order') or 0)
    # Keys of fields that are conditional children of any field
    # → must be skipped from the top-level iteration because we render them inline.
    child_keys = {
        f.get('key') for f in fields
        if (f.get('condition') or {}).get('field_key')
    }
    sep_alt = f' <b>{_escape(alternative_word)}</b> '

    def render_field_alt_aware(f, value, extra_suffix: str = "") -> str:
        """Returns 'primary[ alternativ alt1 alternativ alt2]' with optional suffix
        appended to BOTH primary and each alternative (used for conditional sub-fields)."""
        if isinstance(value, dict) and 'primary' in value and 'alternatives' in value:
            primary_val = value.get('primary')
            alts_val = value.get('alternatives') or []
            primary = _format_value_no_label(f, primary_val, language)
            if not primary:
                return ""
            alt_strs = [s for s in (_format_value_no_label(f, a, language) for a in alts_val) if s]
            suffix = (" " + extra_suffix) if extra_suffix else ""
            primary_with = primary + suffix
            alts_with = [a + suffix for a in alt_strs]
            return primary_with + (sep_alt + sep_alt.join(alts_with) if alts_with else "")
        rendered = _format_value_no_label(f, value, language)
        if not rendered:
            return ""
        return rendered + (" " + extra_suffix if extra_suffix else "")

    out_lines: List[str] = []
    for f in fields:
        key = f.get('key')
        if key not in template_values:
            continue
        # Children of any parent are rendered inline – skip at top level
        if key in child_keys:
            continue
        if not is_field_visible(f, template_values):
            continue

        # Multi-instance: one line, joined with ' / '
        if f.get('allow_multiple'):
            instances = template_values.get(key) or []
            if not isinstance(instances, list):
                continue
            child_fields = [
                cf for cf in fields
                if (cf.get('condition') or {}).get('field_key') == key
            ]
            instance_parts = []
            # 1-basierter Index über das ROHE Array – muss zu build_template_specs
            # und zum Frontend passen, sonst zeigt eine Schmückung auf die falsche
            # Instanz, sobald eine davon leer ist.
            for inst_idx, inst in enumerate(instances, start=1):
                if not isinstance(inst, dict):
                    continue
                main_val = inst.get(key)
                if main_val is None or main_val == "":
                    continue
                children = inst.get('children') or {}
                # build child suffix (visible children, space-joined)
                child_strs = []
                for cf in child_fields:
                    ck = cf.get('key')
                    if ck not in children:
                        continue
                    if not is_field_visible(cf, {key: main_val, **children}):
                        continue
                    crendered = render_field_alt_aware(cf, children[ck])
                    if crendered:
                        child_strs.append(crendered)
                suffix = " ".join(child_strs)
                rendered = render_field_alt_aware(f, main_val, extra_suffix=suffix)
                rendered = apply_decoration(rendered, decorations, decoration_key(key, inst_idx))
                if rendered:
                    instance_parts.append(rendered)
            if instance_parts:
                out_lines.append(" / ".join(instance_parts))
            continue

        # Plain field – conditional sub-fields are not nested (handled via own iteration);
        # we now also collect direct child fields of this NON-multi field into the same line.
        child_fields = [
            cf for cf in fields
            if (cf.get('condition') or {}).get('field_key') == key
        ]
        main_val = template_values.get(key)
        # Resolve sub-field values (must be visible)
        suffix_parts = []
        for cf in child_fields:
            ck = cf.get('key')
            if ck not in template_values:
                continue
            if not is_field_visible(cf, template_values):
                continue
            crendered = render_field_alt_aware(cf, template_values[ck])
            if crendered:
                suffix_parts.append(crendered)
        suffix = " ".join(suffix_parts)
        rendered = render_field_alt_aware(f, main_val, extra_suffix=suffix)
        rendered = apply_decoration(rendered, decorations, decoration_key(key))
        if rendered:
            out_lines.append(rendered)

    return " / ".join(out_lines)


def build_template_specs_html(
    item: dict,
    templates_map: dict,
    language: str,
    show_alternatives: bool = True,
    decorations: Optional[dict] = None,
    alternativen: Optional[str] = None,
) -> List[str]:
    """Return pre-rendered HTML spec lines: ``<b>Label:</b> value``."""
    return [
        f"<b>{label}:</b> {value}"
        for label, value in build_template_specs(
            item, templates_map, language, show_alternatives, decorations=decorations,
            alternativen=alternativen,
        )
    ]


def split_group_specs(
    items: List[dict],
    templates_map: dict,
    language: str,
    show_alternatives: bool = False,
) -> Tuple[dict, List[dict]]:
    """For a group of items sharing the same product line: split their template
    specs into ``common`` (identical across all items, shown once on top) and
    ``per_pos_diff`` (differing values, rendered per position).

    Returns:
        (common_dict, per_pos_diff_list)
          common_dict: {label: value} – specs that are identical in every item
          per_pos_diff_list: [{label: value}, ...] – per-item differing specs
    """
    group_specs: List[dict] = []
    for it in items:
        # Schmückungen je Position: zwei Positionen mit gleichen Template-Werten,
        # aber unterschiedlicher Schmückung dürfen nicht als "common" gelten.
        spec_pairs = build_template_specs(
            it, templates_map, language, show_alternatives=show_alternatives,
            decorations=it.get('decorations'),
        )
        group_specs.append({label: value for label, value in spec_pairs})

    all_labels: List[str] = []
    seen_labels = set()
    for spec in group_specs:
        for lbl in spec.keys():
            if lbl not in seen_labels:
                seen_labels.add(lbl)
                all_labels.append(lbl)

    common: dict = {}
    per_pos_diff: List[dict] = [dict() for _ in group_specs]
    for lbl in all_labels:
        values = [s.get(lbl, '') for s in group_specs]
        if all(v == values[0] and v != '' for v in values):
            common[lbl] = values[0]
        else:
            for i, v in enumerate(values):
                if v:
                    per_pos_diff[i][lbl] = v
    return common, per_pos_diff
