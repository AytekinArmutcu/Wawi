"""
Unit-Tests für das Schmücken von Produkt-Template-Feldern.

„Schmücken" hängt kundenspezifischen Freitext an eine Spezifikation an, ohne den
Originalwert zu verändern. Bis dahin ging das nur für die Kernfelder `material`
und `print_sides`; jetzt auch für die dynamischen Template-Felder, die unter
`tpl:<key>` bzw. `tpl:<key>#<instanz>` in `item['decorations']` liegen.

Reine Unit-Tests gegen den Renderer – kein Server nötig.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from services.template_renderer import (  # noqa: E402
    build_template_lines,
    build_template_specs,
    decoration_key,
    split_group_specs,
)


def _tpl():
    return {
        "id": "tpl-1",
        "version": 1,
        "fields": [
            {"key": "zipper", "label": "Zipper", "type": "select", "order": 0,
             "options": [
                 {"value": "ja", "label": "Mit Zipper"},
                 {"value": "nein", "label": "Ohne Zipper"},
             ]},
            {"key": "bemerkung", "label": "Bemerkung", "type": "text", "order": 1},
            {"key": "stanzung", "label": "Stanzung", "type": "select",
             "allow_multiple": True, "order": 2,
             "options": [
                 {"value": "luftloch", "label": "Luftloch"},
                 {"value": "euro", "label": "Eurolochung"},
                 {"value": "rund", "label": "Rundloch"},
             ]},
        ],
    }


def _tmap(tpl):
    return {f"{tpl['id']}:latest": tpl}


def _item(values, decorations=None):
    item = {"template_id": "tpl-1", "template_version": 1, "template_values": values}
    if decorations is not None:
        item["decorations"] = decorations
    return item


def _as_dict(specs):
    return {label: value for label, value in specs}


# ---------------------------------------------------------------------------
# Schlüssel-Konvention
# ---------------------------------------------------------------------------

def test_decoration_key_format():
    assert decoration_key("zipper") == "tpl:zipper"
    assert decoration_key("stanzung", 2) == "tpl:stanzung#2"


# ---------------------------------------------------------------------------
# Einzelwert-Felder
# ---------------------------------------------------------------------------

def test_single_field_gets_decoration_appended():
    item = _item({"zipper": "ja"}, {"tpl:zipper": "nur oben"})
    specs = _as_dict(build_template_specs(item, _tmap(_tpl()), language="de"))
    # Zusatz hängt am aufgelösten Options-Label, nicht am Rohwert "ja"
    assert specs["Zipper"] == "Mit Zipper nur oben"


def test_without_decorations_output_is_unchanged():
    """Schutz für Bestandsbelege: ohne Schmückung exakt wie vorher."""
    values = {"zipper": "ja", "bemerkung": "Musterlauf"}
    plain = build_template_specs(_item(values), _tmap(_tpl()), language="de")
    with_empty = build_template_specs(_item(values, {}), _tmap(_tpl()), language="de")
    assert plain == with_empty
    assert _as_dict(plain)["Zipper"] == "Mit Zipper"


def test_core_field_keys_do_not_leak_into_template_fields():
    """Ein Kernfeld-Schlüssel darf ein gleichnamiges Template-Feld nicht schmücken."""
    tpl = _tpl()
    tpl["fields"].append({"key": "material", "label": "Innenmaterial", "type": "text", "order": 3})
    item = _item({"material": "PE"}, {"material": "recycelt"})
    specs = _as_dict(build_template_specs(item, _tmap(tpl), language="de"))
    assert specs["Innenmaterial"] == "PE"  # ohne Zusatz – der gehört zum Kernfeld

    item2 = _item({"material": "PE"}, {"tpl:material": "recycelt"})
    specs2 = _as_dict(build_template_specs(item2, _tmap(tpl), language="de"))
    assert specs2["Innenmaterial"] == "PE recycelt"


def test_unknown_decoration_key_is_ignored():
    """Template geändert → verwaister Schlüssel darf nichts kaputtmachen."""
    item = _item({"zipper": "ja"}, {"tpl:gibt-es-nicht": "xyz"})
    specs = _as_dict(build_template_specs(item, _tmap(_tpl()), language="de"))
    assert specs["Zipper"] == "Mit Zipper"


def test_decoration_is_html_escaped():
    item = _item({"bemerkung": "Test"}, {"tpl:bemerkung": "<b>fett</b>"})
    specs = _as_dict(build_template_specs(item, _tmap(_tpl()), language="de"))
    assert "&lt;b&gt;" in specs["Bemerkung"]
    assert "<b>fett</b>" not in specs["Bemerkung"]


# ---------------------------------------------------------------------------
# Alternativen
# ---------------------------------------------------------------------------

def test_decoration_comes_after_alternatives_block():
    item = _item(
        {"zipper": {"primary": "ja", "alternatives": ["nein"]}},
        {"tpl:zipper": "nur oben"},
    )
    specs = _as_dict(build_template_specs(item, _tmap(_tpl()), language="de"))
    assert specs["Zipper"] == "Mit Zipper <i>(Alt: Ohne Zipper)</i> nur oben"


# ---------------------------------------------------------------------------
# Mehrfachfelder – je Instanz
# ---------------------------------------------------------------------------

def test_only_the_decorated_instance_is_changed():
    item = _item(
        {"stanzung": [
            {"stanzung": "luftloch", "children": {}},
            {"stanzung": "euro", "children": {}},
            {"stanzung": "rund", "children": {}},
        ]},
        {"tpl:stanzung#2": "verstärkt"},
    )
    specs = _as_dict(build_template_specs(item, _tmap(_tpl()), language="de"))
    assert specs["Stanzung #1"] == "Luftloch"
    assert specs["Stanzung #2"] == "Eurolochung verstärkt"
    assert specs["Stanzung #3"] == "Rundloch"


def test_instance_index_counts_raw_array_positions():
    """Leere Instanz dazwischen darf den Index nicht verschieben."""
    item = _item(
        {"stanzung": [
            {"stanzung": "luftloch", "children": {}},
            {"stanzung": "", "children": {}},          # rendert nicht
            {"stanzung": "rund", "children": {}},
        ]},
        {"tpl:stanzung#3": "verstärkt"},
    )
    specs = _as_dict(build_template_specs(item, _tmap(_tpl()), language="de"))
    assert specs["Stanzung #3"] == "Rundloch verstärkt"
    assert specs["Stanzung #1"] == "Luftloch"


def test_mail_lines_decorate_per_instance_too():
    """Die Zeilen der Einkaufsanfrage-Mail (`build_template_lines`, bis
    2026-12-04 eine Zeile ohne Feldnamen) schmuecken je Instanz."""
    item = _item(
        {"stanzung": [
            {"stanzung": "luftloch", "children": {}},
            {"stanzung": "rund", "children": {}},
        ]},
        {"tpl:stanzung#2": "verstärkt"},
    )
    out = build_template_lines(
        item, _tmap(_tpl()), language="de", decorations=item["decorations"],
    )
    assert out == [("Stanzung", "Luftloch / Rundloch verstärkt")]


def test_mail_lines_unchanged_without_decorations():
    item = _item({"zipper": "ja", "bemerkung": "Musterlauf"})
    assert build_template_lines(item, _tmap(_tpl()), language="de") == \
        build_template_lines(item, _tmap(_tpl()), language="de", decorations={})


# ---------------------------------------------------------------------------
# Gruppierung in E-Mails
# ---------------------------------------------------------------------------

def test_split_group_specs_separates_differently_decorated_items():
    """Gleiche Werte, unterschiedliche Schmückung ⇒ nicht als 'gemeinsam' zeigen."""
    a = _item({"zipper": "ja"}, {"tpl:zipper": "nur oben"})
    b = _item({"zipper": "ja"}, {})
    common, per_pos = split_group_specs([a, b], _tmap(_tpl()), language="de")
    assert "Zipper" not in common
    assert per_pos[0]["Zipper"] == "Mit Zipper nur oben"
    assert per_pos[1]["Zipper"] == "Mit Zipper"


def test_split_group_specs_keeps_identical_items_common():
    a = _item({"zipper": "ja"}, {"tpl:zipper": "nur oben"})
    b = _item({"zipper": "ja"}, {"tpl:zipper": "nur oben"})
    common, per_pos = split_group_specs([a, b], _tmap(_tpl()), language="de")
    assert common["Zipper"] == "Mit Zipper nur oben"
    assert per_pos == [{}, {}]


if __name__ == "__main__":
    import pytest
    pytest.main([__file__, "-v"])
