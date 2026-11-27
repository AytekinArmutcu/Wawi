"""
Feste Altbeleg-Angebote fuer den Vergleich „Angebots-PDF unveraendert“
(Preis je Kombination, Schritt C, CLAUDE.md 5.4).

Altbestand: Preiszeilen ohne ``key_version`` (Optik und Druck sind Joker),
alle angeboten. Die Faelle decken ab, was das Angebots-PDF aus den Zeilen
liest: Material-Alternativen mit und ohne VK, Druck-Alternativen als Text,
Optik-Alternative, Klischee mit Faktor, mehr als vier Stueckzahlen,
Zeilen eines Materials, das nur noch in den Zeilen steht, Staffeln ohne
Zeilen, Position ohne Menge, Schmueckung.

``tests/test_angebot_pdf_druckbloecke.py`` vergleicht das HTML dieser
Angebote mit dem Stand vor dem Umbau (Hash je Sprache).
"""


def _z(material, dicke, menge, vk=None, **extra):
    zeile = {"material": material, "material_thickness": dicke, "quantity": menge,
             "selected_vk_per_1000": vk, "purchase_price_per_1000": 40.0,
             "supplier_id": "s1", "supplier_name": "Lieferant A",
             "delivery_time_min": 3, "delivery_time_max": 4}
    zeile.update(extra)
    return zeile


def _pos(nr, **felder):
    pos = {"position_number": nr, "article_id": f"a{nr}", "article_name": f"Beutel {nr}",
           "variant_number": f"59389{nr:02d}", "material": "hdpe", "material_thickness": 78,
           "print_sides": "ds1", "color_count": "fz2", "width": 89, "length": 67,
           "quantity": 10000, "price_per_1000": 19.0, "cliche_costs": 50}
    pos.update(felder)
    return pos


POSITIONEN = [
    # 1: Material-Alternative mit VK, Druck-Alternative als Text, Klischee x2.
    _pos(1, material_alternatives=[{"material": "ldpe", "material_thickness": 50}],
         print_alternatives=[{"print_sides": "ds2", "color_count": "fz1"}],
         staffed_prices=[{"quantity": 10000}, {"quantity": 20000}],
         variants=[_z("hdpe", 78, 10000, 24.5, is_base=True), _z("hdpe", 78, 20000, 21),
                   _z("ldpe", 50, 10000, 22), _z("ldpe", 50, 20000)]),
    # 2: Alternative ohne VK (Text), Optik-Alternative, fuenf Stueckzahlen.
    _pos(2, material_look="transparent",
         material_alternatives=[{"material": "ldpe", "material_thickness": 40},
                                {"material": "hdpe", "material_thickness": 78, "material_look": "weiss"}],
         staffed_prices=[{"quantity": q} for q in (5000, 10000, 20000, 30000, 50000)],
         variants=[_z("hdpe", 78, q, vk, is_base=(q == 10000))
                   for q, vk in ((5000, 30), (10000, 25), (20000, 22), (30000, None), (50000, 18))]
         + [_z("ldpe", 40, q) for q in (5000, 10000, 20000, 30000, 50000)]),
    # 3: Hauptmaterial ohne VK, nur die Alternative bepreist; Material nur in den Zeilen.
    _pos(3, material_alternatives=[{"material": "ldpe", "material_thickness": 50}],
         staffed_prices=[{"quantity": 10000, "price_per_1000": 30}, {"quantity": 20000}],
         variants=[_z("hdpe", 78, 10000), _z("hdpe", 78, 20000),
                   _z("ldpe", 50, 10000, 28), _z("pet", 12, 20000, 33)]),
    # 4: Staffeln ohne Zeilen, Schmueckung von Druck und Material, unbedruckt-Alternative.
    _pos(4, print_alternatives=[{"print_sides": "none"}, {"print_sides": "ds2", "color_count": "fz2"}],
         staffed_prices=[{"quantity": 10000, "price_per_1000": 20}, {"quantity": 25000, "price_per_1000": 17}],
         decorations={"print_sides": "Druck nach Vorlage", "material": "Recycling"}),
    # 5: ohne Menge, ohne Zeilen.
    _pos(5, quantity=0, price_per_1000=0, cliche_costs=None, staffed_prices=[]),
    # 6: Verbund und Zeilen mit Druckfeldern (Altzeilen mit Druck).
    _pos(6, compound_materials=[{"material": "pet", "thickness": 12}],
         material_alternatives=[{"material": "ldpe", "material_thickness": 60,
                                 "compound_materials": [{"material": "pet", "thickness": 12}]}],
         staffed_prices=[{"quantity": 10000}, {"quantity": 20000}],
         variants=[_z("hdpe", 78, 10000, 40, is_base=True, compound_materials=[{"material": "pet", "thickness": 12}],
                      print_sides="ds1", color_count="fz2"),
                   _z("hdpe", 78, 20000, 35, compound_materials=[{"material": "pet", "thickness": 12}]),
                   _z("ldpe", 60, 10000, 38, compound_materials=[{"material": "pet", "thickness": 12}]),
                   _z("ldpe", 60, 20000, 33.3, compound_materials=[{"material": "pet", "thickness": 12}])]),
]


def angebot() -> dict:
    return {"quote_number": "ANG-2026-00777", "created_at": "2026-10-21T10:00:00",
            "valid_until": "2026-11-20", "notes": "Preise je 1.000 Stueck.",
            "items": [dict(p) for p in POSITIONEN]}
