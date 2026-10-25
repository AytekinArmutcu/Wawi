"""Der Kopfblock rechts neben der Anschrift - Angebot (CLAUDE.md 5.5i),
Bestellung (5.5g) und Rechnung (5.6f).

Links die Anschrift des Empfaengers (58 %), rechts mit senkrechter Linie
Bearbeiter, Belegnummer (Markenfarbe, fett), Belegdatum, dann mit Abstand
Telefon, Fax und E-Mail (42 %). Das Logo steht weiter als Running Element
rechts oben, die Absenderzeile darueber bleibt Sache der Vorlage.

Einmal hier, damit die drei Belege gleich aussehen: das CSS, der Aufbau und
die Werte samt Rueckfall auf die Firmendaten (`kopfwerte`). Den Zugang des
Anlegers laedt der Router (`routes/helpers/bearbeiter.bearbeiter_des_belegs`).
"""
from services.pdf_security import esc


def kopfblock_css(primary: str) -> str:
    """CSS der Anschriftenzeile; die Nummer in der Markenfarbe ``primary``."""
    return f"""
                .anschriften {{ width: 100%; border-collapse: collapse; }}
                .anschriften td {{ vertical-align: top; padding: 0; }}
                .empfaenger {{ font-size: 11px; line-height: 1.5; width: 58%; height: 80px; }}
                .info {{ width: 42%; border-left: 1px solid #111827; padding-left: 12px !important; font-size: 9px; }}
                .info table {{ border-collapse: collapse; }}
                .info td {{ padding: 1px 10px 1px 0; vertical-align: top; }}
                .info .nr {{ color: {primary}; font-weight: 700; }}
                .info .kontakt td {{ padding-top: 8px; }}
"""


def bearbeiter_name(bearbeiter: dict | None) -> str:
    """Vor- und Nachname des Bearbeiters, roh (escaped wird beim Einsetzen)."""
    bearbeiter = bearbeiter or {}
    return " ".join(filter(None, (str(bearbeiter.get(feld) or "").strip()
                                  for feld in ("first_name", "last_name"))))


def kopfwerte(bearbeiter: dict | None, firma: dict) -> dict:
    """Die Werte des Kopfblocks, escaped.

    ``bearbeiter``: der Zugang des Anlegers (roh, ``None`` ohne Treffer oder
    bei einem pseudonymisierten Zugang). ``firma``: die Anzeige der
    Firmendaten aus `PDFService._extract_company_display` (schon escaped).

    * ``bearbeiter``: Vor- und Nachname, sonst leer;
    * ``tel``: die Durchwahl des Bearbeiters (Profilfeld ``phone``), sonst das
      Firmentelefon;
    * ``fax``: das Fax der Firma (ein Zugang hat keins);
    * ``email``: die Adresse des Bearbeiters, sonst die der Firma.
    """
    bearbeiter = bearbeiter or {}
    return {
        "bearbeiter": esc(bearbeiter_name(bearbeiter)),
        "tel": esc(str(bearbeiter.get("phone") or "").strip()) or firma.get("company_phone", ""),
        "fax": firma.get("company_fax", ""),
        "email": esc(str(bearbeiter.get("email") or "").strip()) or firma.get("company_email", ""),
    }


def anschriften(empfaenger_html: str, *, beschriftungen: dict, nummer: str, datum: str,
                kopf: dict) -> str:
    """Die Zeile aus Anschrift und Kopfblock.

    ``beschriftungen``: ``bearbeiter``, ``nummer``, ``datum``, ``tel``,
    ``fax``, ``email`` in der Belegsprache (mit Doppelpunkt). ``kopf`` aus
    `kopfwerte`; ``empfaenger_html``, ``nummer`` und ``datum`` kommen schon
    escaped.
    """
    b = beschriftungen
    return f"""<table class="anschriften">
                <tr>
                    <td class="empfaenger">{empfaenger_html}</td>
                    <td class="info"><table>
                        <tr><td>{b['bearbeiter']}</td><td>{kopf.get('bearbeiter', '')}</td></tr>
                        <tr><td>{b['nummer']}</td><td class="nr">{nummer}</td></tr>
                        <tr><td>{b['datum']}</td><td>{datum}</td></tr>
                        <tr class="kontakt"><td>{b['tel']}</td><td>{kopf.get('tel', '')}</td></tr>
                        <tr><td>{b['fax']}</td><td>{kopf.get('fax', '')}</td></tr>
                        <tr><td>{b['email']}</td><td>{kopf.get('email', '')}</td></tr>
                    </table></td>
                </tr>
            </table>"""
