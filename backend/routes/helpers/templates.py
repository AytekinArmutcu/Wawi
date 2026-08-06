"""
Product-Template loader used during PDF rendering.
"""
from ._state import get_db


async def load_templates_for_items(items: list) -> dict:
    """Pre-load Product-Templates for a list of document-items.

    Returns a map::

        {
          "<tpl_id>:<version>": {schema},   # exact version snapshot
          "<tpl_id>:latest":    {schema},   # fallback (current template)
        }

    Safe against missing/deleted templates – returns empty map on errors.
    """
    db = get_db()
    if db is None or not items:
        return {}

    wanted_versions = set()
    wanted_latest = set()
    for it in items:
        tid = it.get('template_id') if isinstance(it, dict) else None
        if not tid:
            continue
        tv = it.get('template_version')
        if tv is not None:
            wanted_versions.add((tid, int(tv)))
        wanted_latest.add(tid)

    result = {}

    # Version-Snapshots
    if wanted_versions:
        try:
            or_clauses = [
                {"template_id": tid, "version": tv}
                for (tid, tv) in wanted_versions
            ]
            snaps = await db.product_template_versions.find(
                {"$or": or_clauses}, {"_id": 0}
            ).to_list(500)
            for s in snaps:
                key = f"{s.get('template_id')}:{s.get('version')}"
                result[key] = s
        except Exception:
            pass

    # Current templates (latest fallback)
    if wanted_latest:
        try:
            tpls = await db.product_templates.find(
                {"id": {"$in": list(wanted_latest)}}, {"_id": 0}
            ).to_list(500)
            for t in tpls:
                result[f"{t.get('id')}:latest"] = t
        except Exception:
            pass

    return result
