"""Unit tests für allow_multiple-Feature im template_renderer."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from services.template_renderer import build_template_specs  # noqa: E402


def _tpl():
    return {
        "id": "tpl-1",
        "version": 1,
        "fields": [
            {"key": "stanzung", "label": "Stanzung", "type": "select",
             "allow_multiple": True, "order": 0,
             "options": [
                 {"value": "none", "label": "Keine"},
                 {"value": "luftloch", "label": "Luftloch"},
                 {"value": "euro", "label": "Eurolochung"},
             ]},
            {"key": "anzahl", "label": "Stückzahl", "type": "number", "order": 1,
             "condition": {"field_key": "stanzung", "values": ["luftloch", "euro"]}},
            {"key": "diam", "label": "Durchmesser", "type": "number", "order": 2,
             "condition": {"field_key": "stanzung", "values": ["luftloch"]}},
        ],
    }


def _tmap(tpl):
    return {f"{tpl['id']}:latest": tpl}


def test_multi_renders_each_instance_with_children():
    tpl = _tpl()
    item = {
        "template_id": "tpl-1",
        "template_version": 1,
        "template_values": {
            "stanzung": [
                {"stanzung": "luftloch", "children": {"anzahl": 4, "diam": 5}},
                {"stanzung": "euro", "children": {"anzahl": 2}},
            ],
        },
    }
    specs = build_template_specs(item, _tmap(tpl), language="de")
    labels = [l for l, _ in specs]
    assert "Stanzung #1" in labels
    assert "Stanzung #2" in labels
    assert any("Stückzahl" in l for l in labels)
    assert any("Durchmesser" in l for l in labels)


def test_child_hidden_when_parent_value_does_not_match():
    """Stanzung=none → weder Stückzahl noch Durchmesser dürfen erscheinen."""
    tpl = _tpl()
    item = {
        "template_id": "tpl-1",
        "template_version": 1,
        "template_values": {
            "stanzung": [
                {"stanzung": "none", "children": {"anzahl": 99, "diam": 99}},
            ],
        },
    }
    specs = build_template_specs(item, _tmap(tpl), language="de")
    label_str = "|".join(l for l, _ in specs)
    assert "Stückzahl" not in label_str
    assert "Durchmesser" not in label_str
    assert "Stanzung" in label_str  # Hauptwert erscheint


def test_per_instance_evaluation_independent():
    """Instanz 1 hat Luftloch (zeigt Durchmesser), Instanz 2 Euro (nicht)."""
    tpl = _tpl()
    item = {
        "template_id": "tpl-1",
        "template_version": 1,
        "template_values": {
            "stanzung": [
                {"stanzung": "luftloch", "children": {"diam": 5}},
                {"stanzung": "euro", "children": {"diam": 999}},
            ],
        },
    }
    specs = build_template_specs(item, _tmap(tpl), language="de")
    # Es gibt nur einen Durchmesser-Eintrag (für Instanz 1)
    diam_count = sum(1 for l, _ in specs if "Durchmesser" in l)
    assert diam_count == 1


def test_top_level_does_not_double_render_children_of_multi_parent():
    """Wenn Eltern multi ist, dürfen children NICHT zusätzlich auf Top-Level."""
    tpl = _tpl()
    # Künstlich: zusätzlich top-level-Wert für anzahl
    item = {
        "template_id": "tpl-1",
        "template_version": 1,
        "template_values": {
            "stanzung": [{"stanzung": "luftloch", "children": {"anzahl": 4}}],
            "anzahl": 999,
        },
    }
    specs = build_template_specs(item, _tmap(tpl), language="de")
    # Nur ein einziger Stückzahl-Eintrag — und der Wert kommt aus der Instanz (4), nicht 999
    anzahl_specs = [v for l, v in specs if "Stückzahl" in l]
    assert len(anzahl_specs) == 1
    assert "4" in anzahl_specs[0]
    assert "999" not in anzahl_specs[0]


def test_single_instance_renders_without_index_suffix():
    tpl = _tpl()
    item = {
        "template_id": "tpl-1",
        "template_version": 1,
        "template_values": {
            "stanzung": [{"stanzung": "luftloch", "children": {}}],
        },
    }
    specs = build_template_specs(item, _tmap(tpl), language="de")
    # Bei nur 1 Instanz kein "#1"-Suffix
    assert any(l == "Stanzung" for l, _ in specs)
    assert not any(l == "Stanzung #1" for l, _ in specs)
