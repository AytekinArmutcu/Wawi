"""Briefaufbau nach DIN 5008 (Form B) fuer alle Belege, die verschickt werden.

Seit 2026-12-09 (Rueckmeldung des Kunden): gefaltet und in einen
Fensterumschlag gesteckt, stand die Anschrift nicht im Fenster - sie begann
15 mm vom linken Rand (das Fenster bei 20 mm) und je nach Vorlage auf einer
anderen Hoehe. Falzmarken gab es keine.

Jetzt gilt fuer Angebot, Auftragsbestaetigung, Bestellung, Rechnung, Storno,
Gutschrift, Mahnung und Lieferschein dieselbe Geometrie (alle Angaben in mm ab
der oberen bzw. linken Papierkante):

* **Fenster** des Umschlags (DIN lang, Fenster links): 20 bis 110 mm von
  links, 45 bis 90 mm von oben.
* **Absenderzeile** ab 46 mm, darunter die **Anschrift**; beide beginnen bei
  25 mm von links (5 mm Luft zum Fensterrand) und sind hoechstens 80 mm breit.
  Bis 90 mm bleibt der Platz frei, damit im Fenster nichts anderes erscheint.
* **Linker Seitenrand 25 mm** fuer den ganzen Beleg (Heftrand) - die Anschrift
  steht buendig mit dem uebrigen Text.
* **Falzmarken** bei 105 und 210 mm am linken Papierrand, nur auf Seite 1.

Jede Vorlage behaelt ihren eigenen Kopf (Logo als Running Element im oberen
Rand oder als Block im Fluss). Sie nennt hier nur, wie viel ueber der
Absenderzeile schon steht: ``rand_oben`` (oberer Seitenrand) und ``davor``
(Hoehe dessen, was im Fluss davor kommt). `tests/test_briefaufbau.py` misst
die Lage im fertigen PDF nach.

Laufzettel und Pickliste sind interne Blaetter und folgen dem nicht.
"""

#: Das Fenster eines Umschlags DIN lang mit Fenster links.
FENSTER_LINKS = 20.0
FENSTER_OBEN = 45.0
FENSTER_BREITE = 90.0
FENSTER_HOEHE = 45.0

#: Linker Seitenrand der Briefvorlagen = Beginn von Absenderzeile und Anschrift.
RAND_LINKS = 25.0
#: Oberkante der Absenderzeile.
ABSENDER_OBEN = 46.0
#: Platz fuer die Anschrift unter der Absenderzeile (reicht bis 90 mm).
ANSCHRIFT_HOEHE = 40.0
#: Breite von Absenderzeile und Anschrift (endet 5 mm vor dem Fensterrand).
ANSCHRIFT_BREITE = 80.0
#: Falzmarken ab der oberen Papierkante (Form B).
FALZMARKEN = (105.0, 210.0)

#: Die beiden Falzmarken; gehoert an den Anfang von ``<body>``.
FALZMARKEN_HTML = '<div class="falz falz1"></div><div class="falz falz2"></div>'


def px(pixel: float) -> float:
    """CSS-Pixel in mm (96 px = 1 Zoll) - fuer ``davor``."""
    return pixel * 25.4 / 96


def brief_css(*, rand_oben: float, davor: float = 0.0, rand_links: float = RAND_LINKS) -> str:
    """Die CSS-Regeln des Briefaufbaus fuer eine Vorlage.

    ``rand_oben``/``rand_links``: die Seitenraender der Vorlage (mm).
    ``davor``: Hoehe dessen, was im Fluss ueber der Absenderzeile steht (mm) -
    0, wenn das Logo ein Running Element im Seitenrand ist.

    Steht **nach** den eigenen Regeln der Vorlage fuer ``.absender`` und
    ``.empfaenger``: es ueberschreibt deren Abstand und Hoehe. Die Anschrift
    selbst traegt die Klasse ``fenster``.
    """
    abstand = ABSENDER_OBEN - rand_oben - davor
    falz_links = -(rand_links - 5.0)
    return f"""
                .absender {{ margin-top: {abstand:.2f}mm; max-width: {ANSCHRIFT_BREITE:.0f}mm; }}
                td.empfaenger {{ height: {ANSCHRIFT_HOEHE:.0f}mm; }}
                div.empfaenger {{ min-height: {ANSCHRIFT_HOEHE:.0f}mm; }}
                .fenster {{ max-width: {ANSCHRIFT_BREITE:.0f}mm; overflow-wrap: break-word; }}
                .falz {{ position: absolute; left: {falz_links:.1f}mm; width: 4mm; height: 0; border-top: 0.25mm solid #777; }}
                .falz1 {{ top: {FALZMARKEN[0] - rand_oben:.1f}mm; }}
                .falz2 {{ top: {FALZMARKEN[1] - rand_oben:.1f}mm; }}
"""
