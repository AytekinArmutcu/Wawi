"""Lange Domainnamen halten den Arbeitsprozess nicht auf (idna, PYSEC-2026-215).

`EmailStr` (email-validator) wandelt den Domainteil ueber `idna` um - beim
Login, bei jedem Formular mit E-Mail-Adresse, vor jeder Anmeldung. Bis idna
3.14 lief das bei Eingaben wie "\\u0660" * n quadratisch: 16.000 Zeichen
brauchten 10 s. Pydantic begrenzt eine E-Mail-Adresse auf 2.048 Zeichen, das
waren dann noch 0,1 bis 0,17 s je Anfrage - im einzigen uvicorn-Prozess
(`--workers 1`, CLAUDE.md §5.8), und ein 422 zaehlt nicht zur Login-Bremse.
Seit 3.15 sind es wenige Millisekunden.
"""
import time

import idna
from pydantic import BaseModel, EmailStr, ValidationError

LANGSAM = (
    "٠" * 16000,
    "・" * 16000 + "漢",
)


def _schnellste(aufruf, mal=3) -> float:
    zeiten = []
    for _ in range(mal):
        start = time.perf_counter()
        aufruf()
        zeiten.append(time.perf_counter() - start)
    return min(zeiten)


def test_idna_lehnt_lange_eingaben_sofort_ab():
    for eingabe in LANGSAM:
        def umwandeln():
            try:
                idna.encode(eingabe)
            except idna.IDNAError:
                pass
        # idna 3.10: 6 bis 10 s
        assert _schnellste(umwandeln) < 1.0


def test_emailstr_an_der_laengengrenze_bleibt_schnell():
    class Anmeldung(BaseModel):
        email: EmailStr

    for domain in ("٠" * 2040, "・" * 2039 + "漢"):
        def pruefen():
            try:
                Anmeldung(email="a@" + domain)
            except ValidationError:
                pass
        # idna 3.10: 0,10 bis 0,17 s, idna 3.15: unter 0,005 s
        assert _schnellste(pruefen) < 0.04


def test_umlautdomains_bleiben_gueltig():
    assert idna.encode("bücher.de") == b"xn--bcher-kva.de"
    assert idna.decode("xn--bcher-kva.de") == "bücher.de"
