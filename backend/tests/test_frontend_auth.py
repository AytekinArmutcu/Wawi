"""
Ein abgelaufener Token meldet ab (AUDIT.md #36).

Zwei axios-Instanzen mit demselben Request-Interceptor - eine in
``utils/apiClient.js``, eine in ``App.js`` - und **keine** von beiden hatte
einen Response-Interceptor. Nach 24 Stunden lief der Token ab, und der Nutzer
blieb in einer Shell, die aussah, als waere er angemeldet: Dropdowns leer,
Speichern ohne sichtbaren Fehler (siehe #38), keine Erklaerung.

Dazu liefen die beiden Instanzen mit **verschiedenen Regeln** fuer die
Basisadresse auseinander: `App.js` nahm `REACT_APP_BACKEND_URL` immer,
`apiClient.js` nur im Entwicklungsmodus.

Reiner Quelltext-Test - die Wirkung selbst ist im Browser geprueft (siehe
`memory/PRD.md`).
"""
from pathlib import Path

import pytest

FRONTEND = Path(__file__).resolve().parents[2] / "frontend" / "src"
API_CLIENT = FRONTEND / "utils" / "apiClient.js"
APP = FRONTEND / "App.js"
LOGIN = FRONTEND / "components" / "LoginForm.js"


@pytest.fixture(scope="module")
def client_quelle() -> str:
    return API_CLIENT.read_text(encoding="utf-8")


def test_es_gibt_nur_noch_eine_axios_instanz():
    """Der Kern: zwei Instanzen heisst zwei Stellen, die man vergessen kann."""
    app = APP.read_text(encoding="utf-8")
    assert "axios.create(" not in app, "App.js baut wieder eine eigene Instanz"
    assert "from './utils/apiClient'" in app


def test_response_interceptor_existiert(client_quelle):
    assert "interceptors.response.use" in client_quelle


def test_nur_401_meldet_ab(client_quelle):
    """403 heisst „fehlende Rechte" (AUDIT.md #3) und darf niemanden abmelden."""
    abschnitt = client_quelle[client_quelle.index("interceptors.response.use"):]
    assert "401" in abschnitt
    assert "403" not in abschnitt, "ein 403 wuerde den Nutzer hinauswerfen"


def test_token_und_nutzer_werden_geraeumt(client_quelle):
    abschnitt = client_quelle[client_quelle.index("interceptors.response.use"):]
    assert "removeItem('token')" in abschnitt
    assert "removeItem('user')" in abschnitt


def test_umleitung_geht_auf_die_anmeldung(client_quelle):
    """Nicht auf `/` - dort steht die Marketing-Seite und der Hinweis waere
    versteckt."""
    abschnitt = client_quelle[client_quelle.index("interceptors.response.use"):]
    assert "/login?sitzung=abgelaufen" in abschnitt
    assert "replace(" in abschnitt, "mit `assign` fuehrt der Zurueck-Knopf in die tote Shell"


def test_keine_endlosschleife(client_quelle):
    """Auf der Anmeldeseite selbst darf der 401 nicht wieder umleiten."""
    abschnitt = client_quelle[client_quelle.index("interceptors.response.use"):]
    assert "sitzung=abgelaufen" in abschnitt.split("window.location.replace")[0]


def test_anmeldeseite_erklaert_den_rauswurf():
    login = LOGIN.read_text(encoding="utf-8")
    assert "sitzung" in login
    assert "abgelaufen" in login
    assert 'data-testid="session-expired-hint"' in login


def test_fehler_wird_weitergereicht(client_quelle):
    """Die aufrufende Stelle soll ihren `catch` trotzdem sehen."""
    abschnitt = client_quelle[client_quelle.index("interceptors.response.use"):]
    assert "Promise.reject" in abschnitt
