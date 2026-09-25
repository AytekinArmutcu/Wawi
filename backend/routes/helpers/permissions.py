"""
Serverseitige Rechtepruefung (AUDIT.md #3).

Bis 2026-09-09 war `UserPermissions` (`models/user.py`, 28 Flags) reine
Dekoration: **kein einziger Endpunkt** hat je eines dieser Flags gelesen. Die
Rechte wirkten nur im Frontend, und auch dort nur als Routenfilter - wer die
Adresse eines Endpunkts kannte, kam an allem vorbei. Ein "eingeschraenkter"
Mitarbeiter konnte Rechnungen stornieren, Lagerbestand loeschen und
Geschaeftsregeln aendern.

**Warum am Router und nicht an jeder Route.** Die Alternative waere gewesen,
306 Endpunkte einzeln zu dekorieren. Ein Waechter je Router ist nicht nur ein
kleinerer Eingriff, er ist auch der belastbarere: **eine neue Route ist
automatisch geschuetzt**, statt darauf zu bauen, dass jemand die Dekoration
nicht vergisst. Wo es strenger sein muss, steht weiterhin eine
Admin-Pruefung im Endpunkt selbst - die laeuft zusaetzlich.

Zuordnung Methode -> Handlung:

    GET, HEAD, OPTIONS          -> view
    POST auf eine Sammlung      -> create      (z. B. POST /sales-quotes)
    POST auf eine Ressource     -> edit        (z. B. POST /sales-quotes/{id}/approve)
    PUT, PATCH                  -> edit
    DELETE                      -> delete

Der Unterschied bei POST haengt daran, ob nach dem letzten Pfadparameter noch
ein Segment folgt: `/sales-quotes/{id}/approve` veraendert einen bestehenden
Beleg, `/sales-quotes` legt einen neuen an. Module ohne die feineren Flags
(`stock`, `settings` kennen nur view und edit) fallen auf `edit` zurueck.
"""
from __future__ import annotations

import re
from typing import Optional

from fastapi import Depends, HTTPException, Request

from models import User, UserRole

from .auth import get_current_user

#: Welche Handlungen ein Modul ueberhaupt unterscheidet. `stock` und `settings`
#: kennen laut `models/user.py` nur view und edit - alles Schreibende faellt
#: dort auf edit zusammen.
MODULE_ACTIONS = {
    "sales": {"view", "create", "edit", "delete"},
    "purchase": {"view", "create", "edit", "delete"},
    "master_data": {"view", "create", "edit", "delete"},
    "logistics": {"view", "create", "edit", "delete"},
    "accounting": {"view", "create", "edit", "delete"},
    "commissions": {"view", "create", "edit", "delete"},
    "stock": {"view", "edit"},
    "settings": {"view", "edit"},
}

_READ_METHODS = {"GET", "HEAD", "OPTIONS"}
_LAST_PATH_PARAM = re.compile(r"\{[^}]*\}(?!.*\{)")


def action_for(method: str, path: str) -> str:
    """Welche Handlung eine Anfrage darstellt."""
    method = method.upper()
    if method in _READ_METHODS:
        return "view"
    if method == "DELETE":
        return "delete"
    if method in ("PUT", "PATCH"):
        return "edit"
    if method == "POST":
        # Eine Sammelloeschung (`/customers/bulk-delete`) loescht, auch wenn sie
        # als POST auf die Sammlung kommt - sonst liefe sie unter „Anlegen"
        # (AUDIT.md #100).
        letztes = path.rstrip("/").rsplit("/", 1)[-1]
        if letztes == "delete" or letztes.endswith("-delete"):
            return "delete"
        # Steht hinter dem letzten {parameter} noch ein Segment, ist es eine
        # Aktion auf einem bestehenden Datensatz - also Bearbeiten.
        match = _LAST_PATH_PARAM.search(path)
        if match and path[match.end():].strip("/"):
            return "edit"
        return "create"
    return "edit"  # unbekannte Methode: die strengere Annahme


def permission_flag(module: str, action: str) -> str:
    """Flagname, auf den geprueft wird - mit Rueckfall fuer schmale Module."""
    erlaubt = MODULE_ACTIONS.get(module, {"view", "create", "edit", "delete"})
    if action not in erlaubt:
        action = "edit" if action != "view" else "view"
    return f"can_{action}_{module}"


def user_has_permission(user: User, flag: str) -> bool:
    """Darf dieser Nutzer das?

    Admins duerfen alles. Fehlt das Rechteobjekt ganz (Altbestand), gilt
    dieselbe Regel wie im Frontend (`App.js::hasPermission`): lesen ja,
    schreiben nein. `backend/scripts/migrate_user_permissions.py` raeumt
    diesen Fall ab.
    """
    if user.role == UserRole.ADMIN:
        return True
    if user.permissions is None:
        return flag.startswith("can_view_")
    return getattr(user.permissions, flag, False) is True


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    """Dependency: nur Administratoren."""
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")
    return current_user


def require_permission(flag: str):
    """Dependency-Fabrik fuer ein einzelnes Recht, z. B. ``can_delete_sales``."""

    async def _dep(current_user: User = Depends(get_current_user)) -> User:
        if not user_has_permission(current_user, flag):
            raise HTTPException(status_code=403, detail=f"Berechtigung fehlt: {flag}")
        return current_user

    return _dep


def module_guard(module: str, resolver=None):
    """Dependency fuer einen ganzen Router.

    `resolver` erlaubt einem Router, je nach Pfad ein anderes Modul zu waehlen -
    `invoices.py` bedient sowohl die Buchhaltung als auch die Provisionen.
    """

    async def _dep(request: Request, current_user: User = Depends(get_current_user)) -> User:
        ziel = module
        if resolver is not None:
            ziel = resolver(request.scope.get("path", "")) or module
        action = action_for(request.method, _template_path(request))
        flag = permission_flag(ziel, action)
        if not user_has_permission(current_user, flag):
            raise HTTPException(status_code=403, detail=f"Berechtigung fehlt: {flag}")
        return current_user

    return _dep


def _template_path(request: Request) -> str:
    """Der Pfad **mit** Platzhaltern (``/sales-quotes/{quote_id}/approve``).

    Ohne den waere `/sales-quotes/abc-123/approve` nicht von einer Neuanlage zu
    unterscheiden - die Zuordnung POST->create/edit haengt genau daran.
    """
    route = request.scope.get("route")
    return getattr(route, "path", None) or request.scope.get("path", "")


def commission_resolver(path: str) -> Optional[str]:
    """`invoices.py` fuehrt zwei Module unter einem Router."""
    if "/commission" in path:
        return "commissions"
    return None
