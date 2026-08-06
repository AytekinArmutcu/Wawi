"""
Shared module-level state for the helpers package.

The database handle is set once at startup by ``main_router`` via
``set_database`` and is then read at call time by helper functions through
``get_db()``. Using an accessor avoids the classic Python pitfall where
``from ._state import db`` would capture ``None`` permanently.
"""
from typing import Any, Optional

db: Optional[Any] = None


def set_database(database: Any) -> None:
    global db
    db = database


def get_db() -> Any:
    return db
