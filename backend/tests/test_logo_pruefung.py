"""
Das Firmenlogo wird serverseitig geprueft, und Pillow liest es weiter
(AUDIT.md #111, #52).

#111: `logo_data` hatte serverseitig weder Groessen- noch Formatpruefung, das
2-MB-Limit gab es nur im Browser. Der Wert steht unescaped im `src="…"` des
PDF-Kopfs, und das Bild liest Pillow (ueber WeasyPrint) bei jedem Beleg.

#52: Pillow 11.3 -> 12.x (19 bekannte Luecken, u. a. Speicherfehler beim
Bildlesen). Der PDF-Teil hier rendert ein Logo je Format ueber den echten
Weg (WeasyPrint mit `restricted_url_fetcher`) und haelt fest, dass es nach dem
Update weiter im PDF landet.
"""
import base64
import io
import os
import sys
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from models.settings import (  # noqa: E402
    MAX_LOGO_BYTES, CompanySettingsCreate, pruefe_logo_data, pruefe_logo_url,
)

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
ADMIN = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}
TIMEOUT = 60
SVG = b'<?xml version="1.0"?><svg xmlns="http://www.w3.org/2000/svg" width="20" height="10">' \
      b'<rect width="20" height="10" fill="#86154B"/></svg>'


def _bild(format_):
    from PIL import Image, features

    if format_ == "AVIF" and not features.check("avif"):
        pytest.skip("Pillow ohne AVIF-Unterstuetzung")
    puffer = io.BytesIO()
    Image.new("RGB", (40, 20), (134, 21, 75)).save(puffer, format=format_)
    return puffer.getvalue()


def _data_url(typ, roh):
    return f"data:image/{typ};base64,{base64.b64encode(roh).decode()}"


FORMATE = [("png", "PNG"), ("jpeg", "JPEG"), ("gif", "GIF"), ("webp", "WEBP"),
           ("bmp", "BMP"), ("tiff", "TIFF"), ("avif", "AVIF")]


# ---------------------------------------------------------------------------
# Die Pruefung (#111)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("typ, format_", FORMATE)
def test_echte_bilder_gehen_durch(typ, format_):
    url = _data_url(typ, _bild(format_))
    assert pruefe_logo_data(url) == url


def test_svg_geht_durch():
    assert pruefe_logo_data(_data_url("svg+xml", SVG)).startswith("data:image/svg+xml;base64,")


@pytest.mark.parametrize("wert, grund", [
    ("data:text/html;base64,PGh0bWw+", "data:image"),
    ("javascript:alert(1)", "data:image"),
    ("https://example.com/logo.png", "data:image"),
    (_data_url("png", b"<html><script>x</script></html>"), "kein PNG"),
    (_data_url("svg+xml", b"<html>kein svg</html>"), "kein SVG"),
    ("data:image/png;base64,das ist kein base64!!", "data:image"),
    ("data:image/x-icon;base64,AAAA", "data:image"),
])
def test_falsches_wird_abgelehnt(wert, grund):
    with pytest.raises(ValueError) as exc:
        pruefe_logo_data(wert)
    assert grund in str(exc.value)


def test_markup_hinter_dem_logo():
    """Der Wert steht unescaped im `src="…"` - ein Anfuehrungszeichen darf nie durch."""
    url = _data_url("png", _bild("PNG"))
    with pytest.raises(ValueError):
        pruefe_logo_data(url + '" onload="x')


def test_zu_gross():
    roh = b"\x89PNG\r\n\x1a\n" + b"0" * MAX_LOGO_BYTES
    with pytest.raises(ValueError) as exc:
        pruefe_logo_data(_data_url("png", roh))
    assert "2 MB" in str(exc.value)


@pytest.mark.parametrize("url, gut", [
    ("https://firma.de/logo.png", True), ("http://x.de/a.svg", True), ("", True),
    ('https://x.de/a.png" onload="x', False), ("javascript:alert(1)", False),
    ("data:image/png;base64,AAAA", False), ("ftp://x.de/a.png", False),
])
def test_logo_adresse(url, gut):
    if gut:
        assert pruefe_logo_url(url) == url.strip()
    else:
        with pytest.raises(ValueError):
            pruefe_logo_url(url)


def test_modell_prueft_beim_speichern():
    with pytest.raises(Exception):
        CompanySettingsCreate(company_name="x", street="s", postal_code="1", city="c",
                              logo_data=_data_url("png", b"<html>"))


# ---------------------------------------------------------------------------
# Pillow liest das Logo im PDF (#52)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("typ, format_", FORMATE + [("svg+xml", None)])
def test_logo_landet_im_pdf(typ, format_):
    try:
        from weasyprint import HTML
    except OSError as exc:  # pragma: no cover
        pytest.skip(f"WeasyPrint-Bibliotheken fehlen: {exc}")
    from services.pdf_security import restricted_url_fetcher

    roh = SVG if format_ is None else _bild(format_)
    html = f'<html><body><img src="{_data_url(typ, roh)}" style="width:40px"/>Text</body></html>'
    try:
        pdf = HTML(string=html, url_fetcher=restricted_url_fetcher).write_pdf()
    except (OSError, AttributeError) as exc:  # pragma: no cover
        # Wie in test_zugferd: ohne passende Pango-Bibliothek kann WeasyPrint
        # unter Windows nicht rendern (AttributeError aus cffi). Im Container
        # laeuft dieser Test.
        pytest.skip(f"WeasyPrint kann nicht rendern: {exc}")
    assert pdf.startswith(b"%PDF")
    if format_ is not None:
        assert b"/Image" in pdf, f"{typ}: kein Bild im PDF"


# ---------------------------------------------------------------------------
# Gegen die laufende API
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def admin():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL fehlt")
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    return s


def test_firmendaten_speichern(admin):
    vorher = admin.get(f"{BASE_URL}/api/company-settings", timeout=TIMEOUT).json()
    basis = {k: vorher.get(k) for k in ("company_name", "street", "postal_code", "city")}
    try:
        r = admin.put(f"{BASE_URL}/api/company-settings", timeout=TIMEOUT,
                      json={**basis, "logo_data": _data_url("png", b"<html><script>x</script>")})
        assert r.status_code == 422, r.text
        r = admin.put(f"{BASE_URL}/api/company-settings", timeout=TIMEOUT,
                      json={**basis, "logo_data": _data_url("png", _bild("PNG"))})
        assert r.status_code == 200, r.text
    finally:
        admin.put(f"{BASE_URL}/api/company-settings", timeout=TIMEOUT,
                  json={k: v for k, v in vorher.items()
                        if k not in ("id", "created_at", "updated_at")})
