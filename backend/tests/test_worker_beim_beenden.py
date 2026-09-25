"""
Der Hintergrund-Worker endet mit dem Dienst (AUDIT.md #125).

`shutdown_event` schloss nur den Mongo-Client; der Worker aus
`app.state.scheduler_task` lief weiter und schrieb mitten in einem Durchgang
auf eine geschlossene Verbindung. Jetzt wird er abgebrochen und abgewartet,
**bevor** der Client zugeht.

Ohne Datenbank: der Client wird ersetzt, der Worker ist ein echter Task.
"""
import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

import server  # noqa: E402


class _Client:
    def __init__(self, task):
        self.task, self.geschlossen_nach_ende = task, None

    def close(self):
        self.geschlossen_nach_ende = self.task.done()


def test_worker_wird_vor_dem_client_beendet(monkeypatch):
    async def ablauf():
        async def worker():
            while True:           # wie `_scheduled_packing_sends_worker`
                await asyncio.sleep(60)

        task = asyncio.create_task(worker())
        await asyncio.sleep(0)
        fake = _Client(task)
        monkeypatch.setattr(server, "client", fake)
        monkeypatch.setattr(server.app.state, "scheduler_task", task, raising=False)
        await asyncio.wait_for(server.shutdown_event(), timeout=5)
        return task, fake

    task, fake = asyncio.run(ablauf())
    assert task.cancelled(), "der Worker laeuft nach dem Herunterfahren weiter"
    assert fake.geschlossen_nach_ende is True, "der Client ging zu, waehrend der Worker noch lief"


def test_ohne_worker_geht_es_auch(monkeypatch):
    """Ein Start, der vor dem Worker abbrach, darf das Beenden nicht stoeren."""
    class _Leer:
        closed = False

        def close(self):
            self.closed = True

    leer = _Leer()
    monkeypatch.setattr(server, "client", leer)
    monkeypatch.setattr(server.app.state, "scheduler_task", None, raising=False)
    asyncio.run(server.shutdown_event())
    assert leer.closed
