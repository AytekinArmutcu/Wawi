"""
Weight calculation based on business rules (Geschäftsregeln/Gewichtsberechnung).
Calculates weight_per_1000 from article variant dimensions, material thickness and density.
Used as fallback when weight_per_1000 is not explicitly set on the variant.
"""
import ast
import operator
import re


# Mapping formula variable names → variant field keys.
# Keys MUST be lowercase. Both umlaut ("länge") and ASCII ("laenge") variants
# are listed because formulas are stored with German umlauts in the UI.
_VAR_MAP = {
    "breite unten": "bottom_width",  # MUST be matched before "breite"
    "breite": "width",
    "länge": "length",
    "laenge": "length",
    "seitentasche": "side_pocket",
    "falten": "folds",
    "header": "header_size",
    "bodenfalte": "bottom_fold",
    "klappe": "flap",
}

# Die Formel kommt aus den Geschaeftsregeln und ist damit Eingabe, keine
# Konstante. Die Whitelist unten laesst weder Namen noch Aufrufe zu - was
# fehlte, war eine Grenze fuer die **Groesse** des Ergebnisses (AUDIT.md #29).
#
# `breite**9**9**9` beschaeftigt den Prozess praktisch endlos, und der Server
# hat **einen** uvicorn-Worker (CLAUDE.md 5.8): eine einzige Gewichtsberechnung
# legt damit alle Nutzer still. `10.0**400` wirft `OverflowError`, der bisher
# nicht gefangen war und als 500 aus jeder Gewichtsberechnung kam.
#: Hoechster erlaubter Exponent. Flaechenformeln brauchen Quadrat und Kubik;
#: alles darueber ist kein Rechenweg mehr, sondern ein Fehler oder ein Angriff.
MAX_EXPONENT = 16

#: Laenger ist keine Formel mehr. Begrenzt schon das Parsen.
MAX_FORMEL_LAENGE = 200


def _safe_pow(basis, exponent):
    if abs(exponent) > MAX_EXPONENT:
        raise ValueError(f"Exponent groesser als {MAX_EXPONENT} ist nicht erlaubt")
    return operator.pow(basis, exponent)


# Allowed AST node types for safe math evaluation
_ALLOWED_BINOPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: _safe_pow,
    ast.Mod: operator.mod,
}
_ALLOWED_UNARYOPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}


def _safe_eval_math(expr: str) -> float:
    """Safely evaluate a pure arithmetic expression (no names/calls/attrs).
    Raises ValueError if the expression contains anything else.
    """
    if len(expr) > MAX_FORMEL_LAENGE:
        raise ValueError(f"Formel laenger als {MAX_FORMEL_LAENGE} Zeichen")
    tree = ast.parse(expr, mode="eval")

    def _eval(node):
        if isinstance(node, ast.Expression):
            return _eval(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        # py<3.8 fallback (Num) — harmless on 3.8+
        if isinstance(node, ast.Num):  # pragma: no cover
            return node.n
        if isinstance(node, ast.BinOp) and type(node.op) in _ALLOWED_BINOPS:
            return _ALLOWED_BINOPS[type(node.op)](_eval(node.left), _eval(node.right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in _ALLOWED_UNARYOPS:
            return _ALLOWED_UNARYOPS[type(node.op)](_eval(node.operand))
        raise ValueError(f"Unsupported expression element: {ast.dump(node)}")

    return float(_eval(tree))


def formel_ausdruck(formula_str: str, variant: dict) -> str:
    """Die Formel mit eingesetzten Werten - der reine Rechenausdruck.

    Eigene Funktion, damit die Pruefung beim Speichern der Geschaeftsregeln
    (AUDIT.md #29) genau denselben Weg nimmt wie die spaetere Auswertung.
    """
    expr = formula_str
    # Normalize: remove whitespace around operators, lowercase
    expr = expr.lower()
    # Replace textual 'x' multiplication with '*'
    expr = re.sub(r'\)\s*x\s*\(', ')*(', expr)
    expr = re.sub(r'\)\s*x\s*', ')*', expr)
    expr = re.sub(r'\s*x\s*\(', '*(', expr)

    # Replace known variable names (longest first to avoid partial matches)
    sorted_vars = sorted(_VAR_MAP.keys(), key=len, reverse=True)
    for var_name in sorted_vars:
        field_key = _VAR_MAP[var_name]
        val = variant.get(field_key)
        if val is not None:
            expr = expr.replace(var_name, str(float(val)))
        else:
            # If variable is in the expression but missing from variant → treat as 0
            if var_name in expr:
                expr = expr.replace(var_name, "0")

    # Replace remaining 'x' with '*'
    expr = expr.replace(" x ", "*").replace(" + ", "+")
    # Replace literal thousands separator: "1.000" → "1000"
    expr = re.sub(r'(\d)\.(\d{3})\b', r'\1\2', expr)

    return expr


def pruefe_formel(formula_str: str, variant: dict) -> float:
    """Wie `_parse_formula`, aber **wirft** statt `None` zurueckzugeben.

    `_parse_formula` schluckt bewusst alles: eine kaputte Formel soll die
    Angebotsanlage nicht abbrechen, sondern nur kein Gewicht liefern. Beim
    **Speichern** ist das genau falsch herum - dort will man den Fehler sehen.
    """
    return _safe_eval_math(formel_ausdruck(formula_str, variant))


def _parse_formula(formula_str: str, variant: dict) -> float | None:
    """Evaluate a business-rule area formula with variant dimensions.
    Returns area in mm², or None if required dimensions are missing.
    """
    if not formula_str:
        return None

    # Evaluate safely via AST whitelist (no builtins, no names, no calls)
    try:
        expr = formel_ausdruck(formula_str, variant)
        result = _safe_eval_math(expr)
        return result if result and result > 0 else None
    except (ValueError, SyntaxError, ZeroDivisionError, OverflowError,
            RecursionError, MemoryError, TypeError):
        # `OverflowError` kam bisher als 500 aus jeder Gewichtsberechnung.
        return None


def calculate_weight_per_1000(
    variant: dict,
    article_name: str,
    formulas: list,
    material_densities: list,
    length_adjustments: list | None = None,
) -> float | None:
    """Calculate weight_per_1000 (in kg) using business rules.

    Parameters:
        variant: dict with width, length, material, material_thickness, etc.
        article_name: the article name (used to match product_type)
        formulas: list of {product_types, formula} from business rules
        material_densities: list of {material, density} from business rules
        length_adjustments: optional list of length adjustments

    Returns:
        weight_per_1000 in kg, or None if calculation is not possible.
    """
    material = (variant.get("material") or "").lower().strip()
    thickness_um = variant.get("material_thickness")
    if not material or not thickness_um:
        return None

    # Find density for this material
    density = None
    for md in material_densities:
        if md.get("material", "").lower() == material:
            density = float(md["density"])
            break
    if not density:
        return None

    # Apply length adjustments before formula evaluation
    adjusted_variant = dict(variant)
    if length_adjustments:
        article_lower = article_name.lower()
        for adj in length_adjustments:
            adj_materials = [m.lower() for m in (adj.get("materials") or [])]
            adj_types = [t.lower() for t in (adj.get("product_types") or [])]
            if material in adj_materials and any(t in article_lower for t in adj_types):
                current_length = float(adjusted_variant.get("length") or 0)
                adjusted_variant["length"] = current_length + float(adj.get("add_mm", 0))

    # Find matching formula by product type
    article_lower = article_name.lower()
    matched_formula = None
    for f in formulas:
        ptypes = [t.lower() for t in (f.get("product_types") or [])]
        if any(t in article_lower for t in ptypes):
            matched_formula = f.get("formula")
            break

    if not matched_formula:
        # No formula matched → cannot calculate
        return None

    area_mm2 = _parse_formula(matched_formula, adjusted_variant)
    if not area_mm2:
        return None

    # Weight calculation:
    # area (mm²) × thickness (µm→mm = /1000) × density (g/cm³)
    # mm² × mm = mm³; mm³ / 1000 = cm³; cm³ × g/cm³ = g per piece
    thickness_mm = float(thickness_um) / 1000
    volume_mm3 = area_mm2 * thickness_mm
    volume_cm3 = volume_mm3 / 1000
    weight_g_per_piece = volume_cm3 * density
    weight_per_1000_kg = weight_g_per_piece  # 1000 pieces × g / 1000 g/kg = same number

    return round(weight_per_1000_kg, 3) if weight_per_1000_kg > 0 else None
