"""
Keine Anleitung setzt Rollen direkt in der Datenbank (AUDIT.md #134).

`README-Docker.md` empfahl als Fehlersuche, allen Nutzern per `updateMany`
Adminrechte zu geben - ein Einzeiler, der das Rechtekonzept (CLAUDE.md §5.8)
aushebelt und keine Spur hinterlaesst. Dazu unter „Loeschen funktioniert
nicht" ein `updateOne` auf die Rolle eines einzelnen Nutzers.

Der Sucher geht alle Markdown-Dateien durch; ausgenommen sind der Audit
selbst und das Aenderungs-Log, die den Befund beschreiben.
"""
import re
from pathlib import Path

WURZEL = Path(__file__).resolve().parents[2]
AUSGENOMMEN = {"AUDIT.md"}
MUSTER = re.compile(r"db\.users\.update(Many|One)\([^)]*role", re.S)


def test_keine_anleitung_setzt_rollen_in_der_datenbank():
    funde, dateien = [], 0
    for datei in WURZEL.rglob("*.md"):
        teile = set(datei.relative_to(WURZEL).parts)
        if teile & {"node_modules", "memory", ".claude", ".git"} or datei.name in AUSGENOMMEN:
            continue
        dateien += 1
        if MUSTER.search(datei.read_text(encoding="utf-8", errors="replace")):
            funde.append(str(datei.relative_to(WURZEL)))
    assert dateien >= 3, "Sucher findet die Anleitungen nicht"
    assert not funde, f"Rolle per Datenbank gesetzt in: {funde}"


def test_sucher_erkennt_das_muster():
    alt = "--eval \"use business_central; db.users.updateMany({}, {\\$set: {role: 'admin'}})\""
    assert MUSTER.search(alt)
