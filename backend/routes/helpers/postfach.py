"""Das eigene Postfach eines Mitarbeiters (SMTP, seit 2026-12-01, CLAUDE.md 5.9a).

Drei Teile muessen zusammenkommen, bevor eine Mail ueber das Postfach geht:

1. **der Schluessel** ``SMTP_SECRET_KEY`` (`utils/geheimnis`) - ohne ihn ist
   die Funktion aus;
2. **der Mailserver** in den Firmendaten (``smtp_host``, ``smtp_port``), den
   der Admin einmal festlegt;
3. **die Zugangsdaten des Mitarbeiters** am Nutzersatz unter ``smtp``:
   ``{username, password_enc, from_address, bcc_self, updated_at,
   verified_at}``.

Fehlt etwas, gilt der bisherige Weg (Resend, Weg A/B). ``smtp`` steht in
keinem Modell (`User`, `UserUpdate`): kein ``response_model`` gibt es aus,
``PUT /users/{id}`` kann es nicht setzen. Gelesen und geschrieben wird es
nur hier und in den Endpunkten ``/auth/smtp`` (`routes/auth.py`).
"""
from __future__ import annotations

from services.absender import SmtpZugang, gueltige_adresse
from services.smtp_versand import PORTS, PORT_STARTTLS
from utils import geheimnis

#: Feld am Nutzersatz.
FELD = "smtp"


def server_aus(firma: dict | None) -> dict | None:
    """``{host, port, verschluesselung}`` aus den Firmendaten, ``None`` ohne Host."""
    host = str((firma or {}).get("smtp_host") or "").strip()
    if not host:
        return None
    port = (firma or {}).get("smtp_port") or PORT_STARTTLS
    if port not in PORTS:
        return None
    return {"host": host, "port": port, "verschluesselung": PORTS[port]}


async def server_der_firma(db) -> dict | None:
    firma = await db.company_settings.find_one({}, {"_id": 0, "smtp_host": 1, "smtp_port": 1})
    return server_aus(firma)


def verfuegbarkeit(server: dict | None) -> tuple:
    """``(verfuegbar, grund)``: kann ein Mitarbeiter sein Postfach nutzen?"""
    fehler = geheimnis.grund()
    if fehler:
        return False, fehler
    if server is None:
        return False, ("Der Administrator hat noch keinen Mailserver hinterlegt "
                       "(Einstellungen → E-Mail → Mailserver).")
    return True, None


def zugang_aus(server: dict | None, daten: dict | None) -> SmtpZugang | None:
    """Der Zugang, wenn Server und Zugangsdaten vollstaendig sind."""
    if server is None or not isinstance(daten, dict):
        return None
    username = daten.get("username")
    password_enc = daten.get("password_enc")
    if not (isinstance(username, str) and username and isinstance(password_enc, str) and password_enc):
        return None
    return SmtpZugang(host=server["host"], port=server["port"], username=username,
                      password_enc=password_enc, bcc_self=bool(daten.get("bcc_self")))


def absenderadresse(daten: dict | None, nutzer_email) -> str | None:
    """Die Absenderadresse des Postfachs, sonst die Adresse des Zugangs."""
    return gueltige_adresse((daten or {}).get("from_address") or nutzer_email or "")


async def zugang_des_nutzers(db, nutzer_id, server: dict | None = None) -> tuple:
    """``(zugang, absenderadresse)`` oder ``(None, None)``.

    Fragt die Datenbank nur, wenn der Schluessel eingerichtet ist und der
    Nutzer eine ID hat.
    """
    if not nutzer_id or not geheimnis.eingerichtet():
        return None, None
    if server is None:
        server = await server_der_firma(db)
    if server is None:
        return None, None
    satz = await db.users.find_one({"id": nutzer_id}, {"_id": 0, "email": 1, FELD: 1})
    daten = (satz or {}).get(FELD)
    zugang = zugang_aus(server, daten)
    adresse = absenderadresse(daten, (satz or {}).get("email"))
    if zugang is None or adresse is None:
        return None, None
    return zugang, adresse
