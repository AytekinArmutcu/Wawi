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


def _uebersetzt(texte, language: str) -> str:
    """Der Eintrag einer Uebersetzungstabelle fuer ``language``; Deutsch und
    alles ohne Eintrag ergeben ``""`` - dann gilt der deutsche Text."""
    if language == "de" or not isinstance(texte, dict):
        return ""
    text = texte.get(language)
    return text.strip() if isinstance(text, str) else ""


def field_label(field: Optional[dict], language: str) -> str:
    """Der Feldname in der Sprache des Belegs (roh, nicht escaped).

    Uebersetzt ueber ``field["translations"]`` (EN/TR, gepflegt im
    Template-Editor); fehlt die Sprache, gilt der deutsche Name, zuletzt der
    Schluessel. Die einzige Stelle, die einen Feldnamen fuer Mail und PDF
    bildet - bis 2026-12-04 stand er ueberall deutsch da.
    """
    if not field:
        return ""
    return _uebersetzt(field.get("translations"), language) or field.get("label") or field.get("key") or ""


def field_unit(field: Optional[dict], language: str) -> str:
    """Die Einheit eines Zahlenfelds in der Sprache des Belegs ("Stück",
    "pcs"), sonst ``""`` (roh, nicht escaped). Nur Zahlenfelder haben eine."""
    if not field or field.get("type") != "number":
        return ""
    einheit = field.get("unit")
    if not isinstance(einheit, str) or not einheit.strip():
        return ""
    return _uebersetzt(field.get("unit_translations"), language) or einheit.strip()


def name_zeigen(field: Optional[dict]) -> bool:
    """Steht der Feldname vor dem Wert - in der Mail der Einkaufsanfrage
    **und auf allen Beleg-PDFs**?

    Je Feld im Template-Editor waehlbar („Bezeichnung zeigen“, Vorgabe an).
    Ein Schalter-Feld zeigt ihn immer: "Ja" allein sagt nichts.

    Gespeichert als ``show_label_in_mail``: so hiess das Feld, als der
    Schalter nur fuer die Mail galt (2026-12-04 bis 2026-12-09). Der Kunde
    wollte ihn „komplett“ - ein abgeschalteter Name stand im PDF weiter da.
    Der Feldname bleibt, damit bestehende Templates ihre Einstellung behalten.
    Die App selbst zeigt den Namen immer (Formular und Anzeige).
    """
    if not field or field.get("type") == "toggle":
        return True
    return field.get("show_label_in_mail") is not False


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
    einheit = field_unit(field, language)
    if einheit:
        return f"{_escape(str(value))} {_escape(einheit)}"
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

    Seit 2026-12-09 wie in der Einkaufsanfrage-Mail (`build_template_lines`):
      • Zeigt ein Feld seinen Namen nicht (`name_zeigen`), ist ``label``
        ``""`` - die Zeile traegt nur den Wert (`build_template_specs_html`).
      • Ein **ausgeschalteter Schalter** faellt weg, ausser an ihm haengt ein
        sichtbares Unterfeld. Vorher stand er als "Nein" im PDF.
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

    def name(feld, schluessel) -> str:
        return field_label(feld, language) or schluessel or ""

    def sichtbares_unterfeld(schluessel) -> bool:
        """Haengt an diesem Feld ein Unterfeld, das im Beleg steht?"""
        for cf in fields:
            if (cf.get('condition') or {}).get('field_key') != schluessel:
                continue
            wert = template_values.get(cf.get('key'))
            if wert is None or wert == "" or wert == []:
                continue
            if _ist_aus(cf, wert) or not is_field_visible(cf, template_values):
                continue
            return True
        return False

    out = []
    for f in fields:
        key = f.get('key')
        if key not in template_values:
            continue
        # Ein ausgeschalteter Schalter sagt nichts - ausser sein Unterfeld
        # steht im Beleg, dann waere es ohne ihn nicht zu verstehen.
        if _ist_aus(f, template_values[key]) and not sichtbares_unterfeld(key):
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
                if not name_zeigen(f):
                    inst_label = ""
                elif len(instances) > 1:
                    inst_label = f"{name(f, key)} #{idx}"
                else:
                    inst_label = name(f, key)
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
                    if not crendered or _ist_aus(cf, children[ck]):
                        continue
                    if name_zeigen(cf):
                        out.append((_escape(f"  ↳ {name(cf, ck)}"), crendered))
                    else:
                        out.append(("", f"↳ {crendered}"))
            continue

        rendered = format_template_value(f, template_values[key], language, show_alternatives=show_alternatives,
                                         alternativen=alternativen)
        if not rendered:
            continue
        rendered = apply_decoration(rendered, decorations, decoration_key(key))
        out.append((_escape(name(f, key)) if name_zeigen(f) else "", rendered))
    return out


def _format_value_no_label(field: Optional[dict], value, language: str) -> str:
    """Like format_template_value but for the compact label-less view.
    Alternatives are RETURNED SEPARATELY (caller decides separator).
    Returns (primary, [alternatives]).
    """
    return format_template_value(field, value, language, show_alternatives=False)


def _ist_aus(field: Optional[dict], value) -> bool:
    """Ein Schalter, der ausgeschaltet gespeichert ist (nicht: nie angefasst -
    dann steht gar kein Wert am Beleg)."""
    return bool(field) and field.get('type') == 'toggle' and value is not None and value != "" and not value


def build_template_lines(
    item: dict,
    templates_map: dict,
    language: str,
    alternative_word: str = "alternativ",
    decorations: Optional[dict] = None,
    schalter_aus_zeigen: bool = False,
) -> List[Tuple[str, str]]:
    """Je Feld eine Zeile ``(Feldname, Wert)``; ohne Namen in der Mail
    (`name_zeigen`) ist der Feldname ``""``. Siehe
    :func:`build_template_lines_keyed`."""
    return [(name, wert) for _key, name, wert in build_template_lines_keyed(
        item, templates_map, language, alternative_word=alternative_word,
        decorations=decorations, schalter_aus_zeigen=schalter_aus_zeigen)]


def build_template_lines_keyed(
    item: dict,
    templates_map: dict,
    language: str,
    alternative_word: str = "alternativ",
    decorations: Optional[dict] = None,
    schalter_aus_zeigen: bool = False,
) -> List[Tuple[str, str, str]]:
    """Je Feld **eine Zeile** ``(Schluessel, Feldname, Wert)`` - die
    Darstellung der Einkaufsanfrage-Mail (seit 2026-12-04).

    Der Schluessel ist der des Felds: zwei Felder ohne Namen in der Mail
    haetten sonst denselben leeren Namen, und eine Gruppe „Weitere Maße“
    koennte sie nicht auseinanderhalten.

    Vorher standen dort alle Werte ohne Feldnamen in einer Zeile
    (``Luftloch 5 / 500 / Ja``); eine Zahl, ein Schalter oder ein Datum sagte
    dem Lieferanten so nichts. Jetzt::

        Stanzung: Luftloch, Durchmesser 5 mm
        Karton: 500 Stück

    Regeln:
      • Feldname und Einheit in der Sprache der Mail (`field_label`,
        `field_unit`), Optionen wie bisher.
      • Der Feldname steht nur da, wenn das Feld ihn in der Mail zeigt
        (`name_zeigen`, je Feld im Editor); sonst ist er ``""`` und die
        Zeile traegt nur den Wert. Unterfelder entscheiden fuer sich.
      • Bedingte Unterfelder stehen in der Zeile ihres Elternfelds, mit Komma
        und eigenem Namen: ``Luftloch, Durchmesser 5 mm``.
      • Mehrere Eintraege (``allow_multiple``) in einer Zeile, mit `` / ``.
      • Alternativen mit `` <b>alternativ</b> ``; die Unterfelder haengen an
        jeder Alternative.
      • Ein **ausgeschalteter Schalter** faellt weg (``schalter_aus_zeigen``),
        ausser an ihm haengen sichtbare Unterfelder. Nie angefasst stand er
        schon immer nicht da - "Nein" kam nur nach An- und Ausschalten.
    Beide Teile sind HTML-sicher. Ohne Schema (Template geloescht) die rohen
    Schluessel, wie `build_template_specs`.
    """
    template_id = item.get('template_id')
    template_values = item.get('template_values') or {}
    if not template_id or not template_values:
        return []
    if decorations is None:
        decorations = item.get('decorations')

    schema = resolve_template_schema(templates_map or {}, template_id, item.get('template_version'))
    if not schema:
        roh: List[Tuple[str, str, str]] = []
        for k, v in template_values.items():
            rendered = format_template_value(None, v, language, show_alternatives=False)
            if rendered:
                roh.append((k, _escape(k), apply_decoration(rendered, decorations, decoration_key(k))))
        return roh

    fields = sorted(schema.get('fields') or [], key=lambda f: f.get('order') or 0)
    # Keys of fields that are conditional children of any field
    # → must be skipped from the top-level iteration because we render them inline.
    child_keys = {
        f.get('key') for f in fields
        if (f.get('condition') or {}).get('field_key')
    }
    sep_alt = f' <b>{_escape(alternative_word)}</b> '

    def render_field_alt_aware(f, value, extra_suffix: str = "", trenner: str = " ") -> str:
        """Returns 'primary[ alternativ alt1 alternativ alt2]' with optional suffix
        appended to BOTH primary and each alternative (used for conditional sub-fields)."""
        if isinstance(value, dict) and 'primary' in value and 'alternatives' in value:
            primary_val = value.get('primary')
            alts_val = value.get('alternatives') or []
            primary = _format_value_no_label(f, primary_val, language)
            if not primary:
                return ""
            alt_strs = [s for s in (_format_value_no_label(f, a, language) for a in alts_val) if s]
            suffix = (trenner + extra_suffix) if extra_suffix else ""
            primary_with = primary + suffix
            alts_with = [a + suffix for a in alt_strs]
            return primary_with + (sep_alt + sep_alt.join(alts_with) if alts_with else "")
        rendered = _format_value_no_label(f, value, language)
        if not rendered:
            return ""
        return rendered + (trenner + extra_suffix if extra_suffix else "")

    def unterfeld(cf, value) -> str:
        """``Name Wert`` eines Unterfelds; ein Schalter als ``Name: Ja``."""
        if _ist_aus(cf, value) and not schalter_aus_zeigen:
            return ""
        wert = render_field_alt_aware(cf, value)
        if not wert:
            return ""
        if not name_zeigen(cf):
            return wert
        name = _escape(field_label(cf, language) or cf.get('key') or "")
        trenner = ": " if cf.get('type') == 'toggle' else " "
        return f"{name}{trenner}{wert}" if name else wert

    def zeilenname(f, key) -> str:
        return _escape(field_label(f, language) or key) if name_zeigen(f) else ""

    def mit_unterfeldern(f, value, unterfelder: List[str]) -> str:
        """Der Wert, dahinter mit Komma seine Unterfelder."""
        return render_field_alt_aware(f, value, extra_suffix=", ".join(unterfelder), trenner=", ")

    out_lines: List[Tuple[str, str, str]] = []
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
                    crendered = unterfeld(cf, children[ck])
                    if crendered:
                        child_strs.append(crendered)
                rendered = mit_unterfeldern(f, main_val, child_strs)
                rendered = apply_decoration(rendered, decorations, decoration_key(key, inst_idx))
                if rendered:
                    instance_parts.append(rendered)
            if instance_parts:
                out_lines.append((key, zeilenname(f, key), " / ".join(instance_parts)))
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
            crendered = unterfeld(cf, template_values[ck])
            if crendered:
                suffix_parts.append(crendered)
        if _ist_aus(f, main_val) and not schalter_aus_zeigen and not suffix_parts:
            continue
        rendered = mit_unterfeldern(f, main_val, suffix_parts)
        rendered = apply_decoration(rendered, decorations, decoration_key(key))
        if rendered:
            out_lines.append((key, zeilenname(f, key), rendered))

    return out_lines


def build_template_specs_html(
    item: dict,
    templates_map: dict,
    language: str,
    show_alternatives: bool = True,
    decorations: Optional[dict] = None,
    alternativen: Optional[str] = None,
) -> List[str]:
    """Return pre-rendered HTML spec lines: ``<b>Label:</b> value`` - oder
    nur ``value``, wenn das Feld seinen Namen nicht zeigt (`name_zeigen`)."""
    return [
        f"<b>{label}:</b> {value}" if label else value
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
    zeilen=None,
) -> Tuple[dict, List[dict]]:
    """For a group of items sharing the same product line: split their template
    specs into ``common`` (identical across all items, shown once on top) and
    ``per_pos_diff`` (differing values, rendered per position).

    Returns:
        (common_dict, per_pos_diff_list)
          common_dict: {label: value} – specs that are identical in every item
          per_pos_diff_list: [{label: value}, ...] – per-item differing specs

    ``zeilen(item)`` liefert die ``(label, value)``-Paare einer Position; ohne
    Angabe `build_template_specs`. Die Einkaufsanfrage-Mail uebergibt
    `build_template_lines` (je Feld eine Zeile, Unterfelder darin).
    """
    group_specs: List[dict] = []
    for it in items:
        # Schmückungen je Position: zwei Positionen mit gleichen Template-Werten,
        # aber unterschiedlicher Schmückung dürfen nicht als "common" gelten.
        spec_pairs = zeilen(it) if zeilen else build_template_specs(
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
