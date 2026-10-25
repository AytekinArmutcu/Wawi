"""Die umrandeten Kaesten unter dem Belegtitel - Lieferschein
(CLAUDE.md 5.15) und Gutschrift (5.6d) nach den Mustern der Betreiberin, wie
AB, Storno und Rechnung. Meist drei; die Bestellung (5.5g) hat zwei
(``<table class="kaesten zwei">``), die sich die Breite teilen.

Einmal hier, damit beide Belege gleich aussehen: das CSS und der Aufbau
eines Kastens (je Zeile Beschriftung, Doppelpunkt, Wert). Die Werte kommen
escaped vom Aufrufer.
"""

#: CSS der Kastenreihe (`<table class="kaesten">` mit drei `td.kasten`, mit
#: Klasse ``zwei`` zwei je halbe Breite).
KAESTEN_CSS = """
                .kaesten { width: 100%; border-collapse: separate; border-spacing: 6px 0; margin-left: -6px; }
                .kasten { border: 1px solid #111827; padding: 6px 8px; vertical-align: top; height: 52px; width: 33.3%; }
                .kaesten.zwei .kasten { width: 50%; }
                .kasten-innen { border-collapse: collapse; }
                .kasten-innen td { padding: 0 2px; vertical-align: top; }
                .kl { font-size: 8.5px; font-weight: 700; white-space: nowrap; padding-right: 6px !important; }
                .kd { font-size: 10px; }
                .kw { font-size: 11px; }
"""


def kasten(zeilen) -> str:
    """Ein umrandeter Kasten: je Zeile Beschriftung, Doppelpunkt, Wert.
    Leere Werte bleiben leer, die Zeile bleibt stehen."""
    rows = "".join(
        f'<tr><td class="kl">{label}</td><td class="kd">:</td><td class="kw">{wert}</td></tr>'
        for label, wert in zeilen
    )
    return f'<table class="kasten-innen">{rows}</table>'
