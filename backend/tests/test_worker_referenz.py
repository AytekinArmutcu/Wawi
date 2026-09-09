"""
Der Hintergrund-Worker wird festgehalten (AUDIT.md #44).

``asyncio.create_task(...)`` ohne gehaltene Referenz: asyncio haelt auf
laufende Tasks nur eine **schwache** Referenz, ein Task ohne eigene Referenz
kann laut CPython-Doku jederzeit vom Garbage Collector eingesammelt werden.

Der Worker schaltet Packing-Items mit faelligem ``scheduled_send_at`` von
`offen` auf `in_verpackung` und uebergibt geplante Auslagerungen an den Kunden
(CLAUDE.md 5.5a). Stirbt er still, bleibt beides liegen - und niemand sieht,
warum die Ware nicht in der Pickliste auftaucht.

Reiner Unit-Test.
"""
import inspect
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")


def test_task_referenz_wird_gehalten():
    import server

    quelle = inspect.getsource(server.startup_event)
    zeile = next(z for z in quelle.splitlines()
                 if "create_task(_scheduled_packing_sends_worker" in z)
    assert "=" in zeile, f"Task ohne gehaltene Referenz: {zeile.strip()}"
    assert "app.state" in zeile, f"Referenz nicht am App-Zustand: {zeile.strip()}"


def test_kein_weiterer_freischwebender_task():
    """Gattung statt Einzelfall: jeder `create_task` braucht eine Referenz."""
    wurzel = Path(__file__).resolve().parents[1]
    frei = []
    for ordner in (".", "routes", "services", "utils"):
        for datei in (wurzel / ordner).glob("*.py"):
            for nr, zeile in enumerate(datei.read_text(encoding="utf-8").splitlines(), 1):
                if "create_task(" not in zeile or zeile.strip().startswith("#"):
                    continue
                vor_dem_aufruf = zeile.split("create_task(")[0]
                if "=" not in vor_dem_aufruf and "return" not in vor_dem_aufruf \
                        and "await" not in vor_dem_aufruf:
                    frei.append(f"{datei.name}:{nr}: {zeile.strip()}")
    assert not frei, "Task ohne gehaltene Referenz:\n  " + "\n  ".join(frei)
