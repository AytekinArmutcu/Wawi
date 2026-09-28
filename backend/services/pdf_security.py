"""
Absicherung der PDF-Erzeugung (AUDIT.md #5).

Zwei Dinge, die zusammengehoeren:

**1. WeasyPrint darf keine Ressourcen mehr holen.** Aufgerufen wurde bisher
``weasyprint.HTML(string=...)`` ohne ``url_fetcher``. Der Standard-Fetcher
oeffnet ``file://`` und ``http(s)://``, und ``<a rel="attachment" href="...">``
haengt die Zieldatei sogar als Anhang ins PDF. Ein Kunde mit dem Firmennamen

    Musterfirma<a rel="attachment" href="file:///proc/self/environ">.</a>

haette damit in **jedem** Angebot an diesen Kunden die Umgebungsvariablen des
Servers mitgeliefert - also ``MONGO_URL`` samt Passwort, ``JWT_SECRET`` und
``RESEND_API_KEY``. ``<img src="http://mongodb:27017/">`` erreicht das interne
Docker-Netz, und mehrere Bilder mit dem 10-Sekunden-Timeout blockieren den
einzigen uvicorn-Prozess.

Erlaubt bleiben nur ``data:``-URIs. Das genuegt: das Firmenlogo liegt bereits
als Base64 in den Einstellungen, andere externe Ressourcen benutzt kein Beleg.

**2. Nutzertexte werden escaped.** Die Belege entstehen aus f-Strings; ohne
Escaping schliesst ein ``<`` im Firmennamen oder Artikeltext das umgebende
Element und alles Weitere ist Markup. Selbst ohne Fetcher bleibt damit
``<style>body{display:none}</style>`` - eine leere Rechnung - moeglich.
"""
from __future__ import annotations

import html as _html
import logging

from weasyprint.urls import URLFetcher

logger = logging.getLogger(__name__)


class BlockedResourceError(Exception):
    """Eine im PDF angeforderte Ressource wurde abgelehnt."""


class NurDatenAbrufer(URLFetcher):
    """Nur eingebettete Daten zulassen.

    Bewusst kein Durchreichen von ``file://`` oder ``http(s)://``: die Belege
    brauchen es nicht, und beides ist ein Weg nach draussen bzw. auf die
    Festplatte des Servers.

    Laedt nur `data:`-Adressen und folgt keiner Weiterleitung (AUDIT.md #51);
    `default_url_fetcher` war der Weg der SSRF ueber Weiterleitungen
    (CVE-2025-68616). Die Pruefung hier ist die zweite, unabhaengige Sperre
    neben `allowed_protocols`.

    **Eine Unterklasse, keine Funktion** (seit 2026-09-28): WeasyPrint 70 liest
    nach jeder Ablehnung `url_fetcher._fail_on_errors`. Die fruehere Funktion
    hatte das Attribut nicht, und jedes Beleg-PDF mit einem Firmenlogo als
    Web-Adresse endete in einem 500. `fail_on_errors` bleibt aus: ein
    blockiertes Bild fehlt im PDF, der Beleg entsteht trotzdem.
    """

    def fetch(self, url, headers=None):
        if not url.startswith("data:"):
            logger.warning("PDF: externe Ressource blockiert: %s", url[:120])
            raise BlockedResourceError(f"Externe Ressource im PDF blockiert: {url[:80]}")
        return super().fetch(url, headers)


restricted_url_fetcher = NurDatenAbrufer(allowed_protocols={"data"}, allow_redirects=False)


def esc(value) -> str:
    """Nutzertext fuer die Einbettung in HTML.

    ``None`` wird zu "", damit im Beleg nicht "None" steht. Anfuehrungszeichen
    werden mitescaped, weil Werte auch in Attributen landen (``src``, ``alt``).
    """
    if value is None:
        return ""
    return _html.escape(str(value), quote=True)


def esc_multiline(value) -> str:
    """Wie :func:`esc`, aber Zeilenumbrueche bleiben als ``<br>`` sichtbar.

    Fuer Freitextfelder (Bemerkungen, Lieferbedingungen), die im Formular
    mehrzeilig erfasst werden.
    """
    return esc(value).replace("\r\n", "\n").replace("\r", "\n").replace("\n", "<br>")


def esc_deep(value):
    """Kopie einer Struktur, in der **alle Zeichenketten** escaped sind.

    Fuer Vorlagen, die ihre Werte an zwei Dutzend Stellen direkt aus dem
    Belegdokument ziehen (Laufzettel, Pickliste). Dort einzeln zu escapen
    waere fehleranfaellig; hier wird der Beleg einmal am Eingang entschaerft.

    Zahlen bleiben Zahlen - die Vorlagen rechnen mit ihnen (`float(...)`).
    Fertig aufgebautes HTML wird den Vorlagen getrennt uebergeben
    (``items_html``, ``articles_html``) und laeuft hier bewusst nicht durch.
    """
    if isinstance(value, str):
        return esc(value)
    if isinstance(value, dict):
        return {k: esc_deep(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return type(value)(esc_deep(v) for v in value)
    return value


# ============================================================================
# DATEINAMEN AUS BELEGNUMMERN (AUDIT.md #28)
# ============================================================================
#
# Der Dateiname eines erzeugten PDFs entsteht aus der Belegnummer
# (``quote_{quote_number}.pdf``) und die aus dem Nummernkreis-Praefix der
# Geschaeftsregeln. Bis 2026-09-09 konnte das **jeder angemeldete Mitarbeiter**
# setzen (das ist AUDIT.md #11), und ein Praefix wie ``../../app/routes/x``
# schrieb das PDF damit ausserhalb des Zielordners - unter ``/app`` gehoert
# alles ``appuser``, der Prozess darf dort also schreiben.
#
# Codeausfuehrung folgt daraus nicht (uvicorn laedt ohne Reload keine neuen
# Dateien), wohl aber das Ueberschreiben fremder Dateien.

import re as _re
from pathlib import Path as _Path

#: Alles, was kein Dateiname sein soll - inklusive Pfadtrennern.
_UNERWUENSCHT = _re.compile(r"[^A-Za-z0-9._-]")


def sicherer_dateiname(name: str) -> str:
    """Aus einem beliebigen Namen einen reinen Dateinamen machen.

    Fuehrende Punkte fallen weg: ``..`` waere sonst der Weg nach oben, und
    eine Datei, die mit einem Punkt beginnt, ist unter Linux versteckt.
    """
    sauber = _UNERWUENSCHT.sub("_", name or "")
    sauber = sauber.lstrip(".")
    return sauber or "dokument.pdf"


def sicherer_ausgabepfad(output_dir: str, filename: str) -> _Path:
    """Zielpfad im Ausgabeordner - garantiert **in** diesem Ordner.

    Zwei Sperren, weil die erste allein sich leicht ueberlisten laesst und die
    zweite allein schwer zu lesen ist: erst wird der Name bereinigt, dann wird
    das Ergebnis aufgeloest und mit dem Zielordner verglichen.
    """
    ordner = _Path(output_dir).resolve()
    ziel = (ordner / sicherer_dateiname(filename)).resolve()
    if ziel.parent != ordner:
        raise ValueError(f"Ungueltiger Dateiname: {filename!r}")
    return ziel
