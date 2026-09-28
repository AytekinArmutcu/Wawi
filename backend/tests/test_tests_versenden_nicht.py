"""Kein Test ruft `send-email` mit einem Empfaenger auf (CLAUDE.md §5.9).

Resend verschickt mit gueltigem Schluessel echte Post. Die CI laeuft ohne
Schluessel (503), ein lokaler Lauf gegen ein nativ gestartetes Backend liest
`backend/.env` aber direkt - und dort steht er. Bis 2026-09-28 schickten drei
Tests aus der Emergent-Zeit trotzdem an `test@example.com`, einer davon an
die erstbeste Auftragsbestaetigung der Datenbank.

Erlaubt bleibt der Aufruf **ohne** Empfaenger: der Endpunkt lehnt ihn mit 400
ab, bevor irgendetwas gerendert oder verschickt wird - so pruefen Tests, dass
es den Endpunkt gibt und er seine Parameter annimmt.
"""
import ast
from pathlib import Path

TESTS = Path(__file__).resolve().parent
EMPFAENGER = {"recipient_email", "recipient_emails"}


def _pfad_text(knoten) -> str:
    """Den (f-)String-Anteil des ersten Arguments einsammeln."""
    if isinstance(knoten, ast.Constant) and isinstance(knoten.value, str):
        return knoten.value
    if isinstance(knoten, ast.JoinedStr):
        return "".join(_pfad_text(teil) for teil in knoten.values)
    if isinstance(knoten, ast.BinOp):
        return _pfad_text(knoten.left) + _pfad_text(knoten.right)
    return ""


def _versandaufrufe(baum):
    for knoten in ast.walk(baum):
        if (isinstance(knoten, ast.Call) and isinstance(knoten.func, ast.Attribute)
                and knoten.func.attr in ("post", "put") and knoten.args
                and "send-email" in _pfad_text(knoten.args[0])):
            yield knoten


def _mit_empfaenger(aufruf) -> bool:
    rumpf = next((k.value for k in aufruf.keywords if k.arg == "json"), None)
    if rumpf is None:
        return False
    if isinstance(rumpf, ast.Dict):
        return any(isinstance(s, ast.Constant) and s.value in EMPFAENGER for s in rumpf.keys)
    # Eine Variable als Rumpf laesst sich hier nicht pruefen - also nicht erlaubt.
    return True


def test_kein_test_verschickt_post():
    funde = []
    for datei in sorted(TESTS.glob("test_*.py")):
        baum = ast.parse(datei.read_text(encoding="utf-8"))
        for aufruf in _versandaufrufe(baum):
            if _mit_empfaenger(aufruf):
                funde.append(f"{datei.name}:{aufruf.lineno}")
    assert not funde, ("send-email mit Empfaenger (oder nicht pruefbarem Rumpf) in: "
                       + ", ".join(funde))


def test_selbstprobe():
    """Der Sucher erkennt beide Formen und laesst den Aufruf ohne Empfaenger durch."""
    code = '''
s.post(f"{BASE}/api/x/{i}/send-email", json={"recipient_email": "a@b.de"})
s.post(BASE + "/api/x/send-email", json=daten)
s.post(f"{BASE}/api/x/{i}/send-email", json={})
s.post(f"{BASE}/api/x/{i}/email-preview", json={"recipient_email": "a@b.de"})
'''
    ergebnis = [_mit_empfaenger(a) for a in _versandaufrufe(ast.parse(code))]
    assert ergebnis == [True, True, False]
