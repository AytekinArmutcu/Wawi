"""Laufzettel-PDF nach der Word-Vorlage des Betreibers (CLAUDE.md 5.13).

"Laufzettel Kundenauftrag": A4 hoch, schwarz-weiss, ohne Logo und ohne
Fusszeile. Raster, Reihenfolge, Linien und Grautoene wie die Vorlage
(`Laufzettel_Ansicht.pdf`), Masse in Millimetern von der linken Kante der
Tabellen (8 mm vom Blattrand). Die grauen Stempelfelder (Produktionsplan,
Verkaufsliste, Druckfreigabe, Bezahlt) bleiben leer - sie werden auf Papier
abgehakt.

Alle Werte kommen fertig escaped aus `PDFService.generate_running_sheet_html`;
hier wird nur gesetzt, nichts gerechnet.
"""

#: Die Artikeltabelle hat immer mindestens so viele Zeilen wie die Vorlage.
MIN_ZEILEN = 6

#: Spalten des Kopfrasters (mm): Kunde/Referenz, Angebots-Nr, SIP/Charge,
#: drei Kaestchen unter "Datum", drei unter "Kunden-Nr".
KOPF_SPALTEN = (64.2, 35.7, 44.3, 9.4, 9.4, 9.5, 7.7, 7.6, 7.7)

#: Artikeltabelle: Artikel, Info, Material, Menge, Preis.
ARTIKEL_SPALTEN = (64.2, 35.8, 44.2, 26.9, 24.4)

#: Klischeekosten: sechs Kaestchen "Klischee-AB", Druckfreigabe in zwei
#: Haelften, sechs Kaestchen "Klischee-RG".
KLISCHEE_SPALTEN = (7.28,) * 6 + (56.1, 44.4) + (8.55,) * 6

VERSAND_SPALTEN = (99.8, 95.7)
FAKTURA_SPALTEN = (144.7, 50.8)

#: Leere Ankreuzzeile im Feld "SIP/Charge", solange es keine Bestellung gibt.
LEERE_SIP_ZEILE = "( ) _________"

CSS = """
@page { size: A4 portrait; margin: 4mm 6mm 8mm 8mm; }
* { box-sizing: border-box; }
body { font-family: Arial, Helvetica, 'Liberation Sans', 'DejaVu Sans', sans-serif;
       font-size: 10pt; line-height: 1.15; color: #000; margin: 0; padding: 0; }
.kopf { position: relative; height: 9.1mm; }
.titel { position: absolute; left: 2mm; bottom: 0; font-size: 20pt; font-weight: bold; }
.betreuer { position: absolute; left: 139.4mm; bottom: 0.4mm; font-size: 14pt; font-weight: bold; }
table { border-collapse: collapse; table-layout: fixed; width: 195.5mm; }
td { border: 0.5pt solid #000; padding: 0.2mm 1.8mm; vertical-align: top; overflow: hidden; }
tr.dick td { border-bottom: 2.25pt solid #000; }
.grau { background: #f2f2f2; }
.lbl { font-weight: bold; font-size: 10pt; }
.mitte { text-align: center; }
.rechts { text-align: right; }
.gross { font-size: 13pt; font-weight: bold; }
.wert12 { font-size: 12pt; }
.wert13 { font-size: 13pt; }
.kunde-name { min-height: 8.2mm; }
.kopfraster td.eng { padding-left: 0.4mm; padding-right: 0.4mm; }
.kunden-nr-lbl { font-size: 9.5pt; white-space: nowrap; }
.nummer { font-size: 11pt; }
.kopfraster td.angebot { padding-left: 1.2mm; padding-right: 1.2mm; }
.angebots-nr { font-size: 9.5pt; font-weight: bold; overflow-wrap: anywhere; }
.sip-lbl { float: right; font-weight: bold; font-size: 10pt; margin-left: 1mm; }
.sip { font-size: 7.5pt; line-height: 1.2; }
.zwischen td { border: none; padding: 0; vertical-align: bottom; }
.zwischen td.ueberschrift { font-size: 14pt; font-weight: bold; padding: 0 0 1.2mm 2mm; }
.zwischen td.stempel { border-left: 0.5pt solid #b0b0b0; border-right: 0.5pt solid #b0b0b0;
       border-bottom: 0.5pt solid #b0b0b0; color: #8c8c8c; font-size: 7.5pt; line-height: 1.2;
       text-align: center; vertical-align: middle; }
.artikel th { border: 0.5pt solid #000; font-size: 10pt; font-weight: bold; text-align: center;
       padding: 0.2mm 1.8mm; height: 4.3mm; }
.artikel td.zeile { height: 9.1mm; }
.artikel .name { font-size: 11pt; }
.artikel .masse { font-size: 10pt; }
.artikel .info { font-size: 8pt; }
.artikel .euro { font-size: 12pt; }
.lieferzeit td { height: 9.9mm; }
.lieferzeit td.kw { font-size: 12pt; font-weight: bold; text-align: center; vertical-align: middle; }
.klischee td.kopfzeile { height: 4.2mm; }
.klischee td.feld { height: 9.2mm; }
.versand td.oben { height: 25.1mm; }
.versand td.unten { height: 37.9mm; }
.zeilen div { min-height: 4.9mm; }
.lieferbed { font-size: 12pt; }
.lieferbed div { min-height: 4.9mm; }
.euro-zeichen { font-size: 10pt; font-weight: bold; }
.faktura td { height: 11.6mm; }
.sonstiges td { height: 9.9mm; font-size: 11pt; font-weight: bold; }
"""


def _cols(breiten) -> str:
    return "<colgroup>" + "".join(f'<col style="width: {b}mm">' for b in breiten) + "</colgroup>"


def _leer(anzahl: int, klasse: str = "") -> str:
    attr = f' class="{klasse}"' if klasse else ""
    return f"<td{attr}></td>" * anzahl


def _zwischen(spalten, ueberschrift: str, ueberschrift_spalten: int, stempel=(),
              hoehe: float = 9.7) -> str:
    """Abstand zwischen zwei Tabellen: links die Ueberschrift, rechts die
    grauen Stempelfelder der Vorlage im Raster der Tabelle darueber.

    ``hoehe`` ist der Abstand der Vorlage; nach einer dicken Linie 0,4 mm mehr,
    weil die Linie hier auf der Tabellenkante sitzt statt darunter."""
    zellen = [f'<td class="ueberschrift" colspan="{ueberschrift_spalten}" '
              f'style="height: {hoehe}mm">{ueberschrift}</td>']
    for text, breite in stempel:
        zellen.append(f'<td class="stempel" colspan="{breite}">{text}</td>')
    return f'<table class="zwischen">{_cols(spalten)}<tr>{"".join(zellen)}</tr></table>'


def _artikelzeile(zeile) -> str:
    if not zeile:
        return ('<tr><td class="zeile"></td><td class="zeile"></td><td class="zeile"></td>'
                '<td class="zeile rechts">T Stk</td>'
                '<td class="zeile"><span class="euro">€</span></td></tr>')
    info = ""
    if zeile["artnr"]:
        info += f'<div>Art.nr. {zeile["artnr"]}</div>'
    if zeile["info"]:
        info += f'<div class="info">{zeile["info"]}</div>'
    menge = f'{zeile["menge"]} T Stk' if zeile["menge"] else "T Stk"
    preis = f' {zeile["preis"]}' if zeile["preis"] else ""
    return (
        "<tr>"
        f'<td class="zeile"><div class="name">{zeile["artikel"]}</div>'
        f'<div class="masse">{zeile["masse"]}</div></td>'
        f'<td class="zeile mitte">{info}</td>'
        f'<td class="zeile mitte">{zeile["material"]}</td>'
        f'<td class="zeile rechts">{menge}</td>'
        f'<td class="zeile"><span class="euro">€{preis}</span></td>'
        "</tr>"
    )


def _zeilen(texte, mindestens: int) -> str:
    """Untereinander stehende Zeilen, mit leeren aufgefuellt."""
    texte = list(texte) + [""] * max(0, mindestens - len(texte))
    return '<div class="zeilen">' + "".join(f"<div>{t}</div>" for t in texte) + "</div>"


def render(*, titel_nr, betreuer, kunde, land, ansprechpartner, datum, kunden_nr,
           neukunde, referenz, angebots_nr, sip_zeilen, zeilen, lieferzeit, kw,
           druckfreigabe, klischee_anzahl, klischee_kosten, lieferadresse, lieferland,
           etiketten, versand_zeilen, lieferbedingung, frei_haus, fracht, ab_mail,
           rg_mail, zahlungsbedingungen, sonstiges):
    zeilen = list(zeilen) + [None] * max(0, MIN_ZEILEN - len(zeilen))
    sip = "".join(f"<div>{z}</div>" for z in (sip_zeilen or [LEERE_SIP_ZEILE] * 3))
    anzahl = f"Anzahl Klischees: {klischee_anzahl}" if klischee_anzahl else "Anzahl Klischees:"
    kosten = f"Klischeekosten: € {klischee_kosten}" if klischee_kosten else "Klischeekosten:"
    fracht_text = "Frei Haus" if frei_haus else "Unfrei/ Frachtdifferenz:"
    sonstiges = list(sonstiges or []) + ["", ""]

    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="UTF-8">
<title>Laufzettel {titel_nr}</title>
<style>{CSS}</style>
</head>
<body>
<div class="kopf">
  <div class="titel">Laufzettel Kundenauftrag</div>
  <div class="betreuer">Betreuer: {betreuer}</div>
</div>

<table class="kopfraster">{_cols(KOPF_SPALTEN)}
  <tr>
    <td class="grau" style="height: 16.6mm">
      <div class="lbl">Kunde:</div>
      <div class="gross kunde-name">{kunde}</div>
      <div class="lbl">{land}</div>
    </td>
    <td colspan="2"><div class="lbl">Ansprechpartner:</div><div class="gross">{ansprechpartner}</div></td>
    <td colspan="3" class="mitte eng"><div class="lbl">Datum:</div><div class="wert12">{datum}</div></td>
    <td colspan="3" class="mitte eng"><div class="lbl kunden-nr-lbl">Kunden-Nr:</div>
      <div class="nummer">{kunden_nr}</div><div>{"NK" if neukunde else ""}</div></td>
  </tr>
  <tr class="dick">
    <td class="grau" style="height: 10.5mm"><div class="lbl">Referenz Kunde:</div>
      <div class="wert13">{referenz}</div></td>
    <td class="angebot"><div class="lbl">Angebots-Nr /</div><div class="angebots-nr">{angebots_nr}</div></td>
    <td><div class="sip-lbl">SIP/Charge</div><div class="sip">{sip}</div></td>
    {_leer(6)}
  </tr>
</table>

{_zwischen(KOPF_SPALTEN, "- Artikel -", 3, (("PRODUKTIONS-<br>PLAN", 3), ("VERKAUFS-<br>LISTE", 3)), hoehe=10.1)}

<table class="artikel">{_cols(ARTIKEL_SPALTEN)}
  <tr><th>Artikel</th><th>Info</th><th>Material</th><th>Menge</th><th>Preis</th></tr>
  {"".join(_artikelzeile(z) for z in zeilen)}
  <tr class="dick lieferzeit">
    <td class="grau" colspan="2"><div class="lbl">Lieferzeit</div><div class="wert12">{lieferzeit}</div></td>
    <td class="grau mitte"><div class="lbl">KW-Wunsch</div></td>
    <td class="grau kw" colspan="2">{kw}</td>
  </tr>
</table>

{_zwischen(ARTIKEL_SPALTEN, "- Klischeekosten -", 4, (("DRUCK-<br>FREIGABE", 1),), hoehe=10.2)}

<table class="klischee">{_cols(KLISCHEE_SPALTEN)}
  <tr>
    <td class="kopfzeile mitte lbl" colspan="6">Klischee-AB:</td>
    <td class="kopfzeile" colspan="2"><span class="lbl">Druckfreigabe:</span> {druckfreigabe}</td>
    <td class="kopfzeile mitte lbl" colspan="6">Klischee-RG:</td>
  </tr>
  <tr class="dick">
    {_leer(6, "feld")}
    <td class="feld"><div>{anzahl}</div><div>{kosten}</div></td>
    <td class="feld"></td>
    {_leer(6, "feld")}
  </tr>
</table>

{_zwischen(VERSAND_SPALTEN, "- Versand &amp; Lager -", 2, hoehe=8.9)}

<table class="versand">{_cols(VERSAND_SPALTEN)}
  <tr>
    <td class="oben"><div class="lbl">Lieferadresse:</div>
      <div style="min-height: 16.8mm">{lieferadresse}</div><div>{lieferland}</div></td>
    <td class="oben"><div class="lbl">Etiketten:</div>{_zeilen([etiketten] if etiketten else [], 2)}</td>
  </tr>
  <tr>
    <td class="unten"><div class="lbl">Versandbedingungen:</div>{_zeilen(versand_zeilen, 6)}</td>
    <td class="unten"><div class="lbl">Lieferbedingungen:</div>
      <div class="lieferbed"><div>{f"{lieferbedingung} //" if lieferbedingung else ""}</div><div>{fracht_text}</div><div></div>
      <div>{fracht} <span class="euro-zeichen">€</span></div></div></td>
  </tr>
</table>

{_zwischen(FAKTURA_SPALTEN, "- Faktura -", 1, (("BEZAHLT!", 1),), hoehe=9.8)}

<table class="faktura">{_cols(FAKTURA_SPALTEN)}
  <tr class="dick">
    <td><div>AB per Mail an: {ab_mail}</div><div>RG per Mail an: {rg_mail}</div></td>
    <td class="grau"><div class="lbl">Zahlungsbedingungen:</div><div class="wert12">{zahlungsbedingungen}</div></td>
  </tr>
</table>

{_zwischen((195.5,), "- Sonstiges -", 1, hoehe=9.0)}

<table class="sonstiges">{_cols((195.5,))}
  <tr><td>{sonstiges[0]}</td></tr>
  <tr class="dick"><td>{sonstiges[1]}</td></tr>
</table>
</body>
</html>
"""
