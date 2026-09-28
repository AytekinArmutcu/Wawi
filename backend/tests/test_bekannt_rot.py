"""
Die Liste der bekannten Altlasten bleibt ehrlich (seit 2026-09-25).

`bekannt_rot.txt` waehlt in der CI Tests ab, die unter CI-Bedingungen rot
sind (siehe `conftest.py`). Eine solche Liste verrottet leise: ein Test wird
umbenannt oder geloescht, und der Eintrag steht weiter da - oder jemand traegt
einen neuen, eigenen Test ein, statt ihn zu reparieren.

Geprueft wird ohne Import der Testdateien (das wuerde jede Datei samt ihrer
Abhaengigkeiten laden):

* jeder Eintrag zeigt auf eine vorhandene Datei und eine vorhandene
  Testfunktion (bei Klassen auch auf die Klasse),
* die Liste schrumpft nur - ihre Hoechstzahl steht hier.
"""
import re
from pathlib import Path

from conftest import LISTE, bekannt_rot

BACKEND = Path(__file__).resolve().parents[1]

#: Stand bei Einfuehrung der CI. Wer Eintraege entfernt, darf die Zahl senken;
#: erhoehen heisst, eine Altlast neu zu schaffen.
HOECHSTENS = 129


def test_die_liste_waechst_nicht():
    assert len(bekannt_rot()) <= HOECHSTENS, (
        f"bekannt_rot.txt hat {len(bekannt_rot())} Eintraege, erlaubt sind {HOECHSTENS}. "
        "Neue rote Tests reparieren, nicht eintragen.")


def test_jeder_eintrag_zeigt_auf_einen_test():
    fehlt = []
    for knoten in sorted(bekannt_rot()):
        datei, *teile = knoten.split("::")
        pfad = BACKEND / datei
        if not pfad.exists():
            fehlt.append(f"{knoten}: Datei fehlt")
            continue
        quelle = pfad.read_text(encoding="utf-8")
        funktion = re.sub(r"\[.*\]$", "", teile[-1]) if teile else ""
        if not re.search(rf"^\s*(async\s+)?def {re.escape(funktion)}\(", quelle, re.M):
            fehlt.append(f"{knoten}: Testfunktion fehlt")
        for klasse in teile[:-1]:
            if not re.search(rf"^class {re.escape(klasse)}\b", quelle, re.M):
                fehlt.append(f"{knoten}: Klasse {klasse} fehlt")
    assert not fehlt, "veraltete Eintraege in bekannt_rot.txt:\n  " + "\n  ".join(fehlt)


def test_die_liste_ist_lesbar():
    text = LISTE.read_text(encoding="utf-8")
    assert "soll schrumpfen" in text, "der Kopf der Liste erklaert ihren Zweck"
