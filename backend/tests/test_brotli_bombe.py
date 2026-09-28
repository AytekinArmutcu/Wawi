"""Brotli-Antworten werden nur bis zur verlangten Groesse entpackt (brotli 1.2).

brotli kommt ueber `fonttools[woff]` (WeasyPrint) ins Image. Sobald es
installiert ist, bietet urllib3 - und damit `requests`, ueber das `resend`
versendet - `Accept-Encoding: br` an und entpackt solche Antworten. Die Grenze
gegen Dekomprimierungsbomben (`output_buffer_limit`) gibt es erst ab brotli
1.2.0; davor packt urllib3 alles auf einmal aus und warnt nur
("Brotli >= 1.2.0 is required to prevent decompression bombs").
"""
import warnings

import brotli
import pytest
from urllib3.exceptions import DependencyWarning
from urllib3.response import BrotliDecoder

GRENZE = 64 * 1024


def test_decoder_haelt_die_grenze_ein():
    bombe = brotli.compress(b"\0" * (50 * 1024 * 1024), quality=5)
    assert len(bombe) < 100 * 1024

    with warnings.catch_warnings():
        warnings.simplefilter("error", DependencyWarning)
        teil = BrotliDecoder().decompress(bombe, max_length=GRENZE)
    # brotli haelt die Grenze nur auf Puffergroesse genau ein (gemessen 96 KB
    # bei 64 KB), aber nie die 50 MB am Stueck wie vor 1.2.
    assert len(teil) < 1024 * 1024


def test_normale_antwort_kommt_vollstaendig_an():
    inhalt = b'{"id": "abc", "status": "ok"}' * 100
    assert BrotliDecoder().decompress(brotli.compress(inhalt)) == inhalt


@pytest.mark.parametrize("stufe", [0, 11])
def test_rundreise(stufe):
    daten = bytes(range(256)) * 50
    assert brotli.decompress(brotli.compress(daten, quality=stufe)) == daten
