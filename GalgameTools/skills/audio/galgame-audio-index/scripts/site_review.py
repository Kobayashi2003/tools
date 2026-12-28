"""Derive site status for the audit, rendered pages and live offer refreshes."""
import json

from index_layout import SKILL

REVIEW_SITES = json.loads((SKILL.parent / "review-sites.json").read_text(encoding="utf-8"))


def review_state(rows):
    if any(r["status"] == "blocked" or r.get("refreshCheck", {}).get("confirmed") is False for r in rows):
        return "blocked"
    if any(r["status"] == "verify" or (r["status"] != "unchecked" and (r.get("remaining") or "").strip()) for r in rows):
        return "verify"
    if not rows or any(r["status"] == "unchecked" or not r.get("checkedAt") or not r.get("note", "").strip()
                       for r in rows):
        return "unchecked"
    return "none" if all(r["status"] == "not_found" for r in rows) else "done"


def group_review(data, entry, kind):
    """Return site states, an empty mapping for excluded groups, or None for deferred research."""
    default = [] if entry.get("localState") == "archived" else REVIEW_SITES[kind]
    sites = entry.get("sitePlan", {}).get(kind, data.get("sitePlan", {}).get(kind, default))
    if sites is None:
        return None
    source = entry.get("siteChecks", {}) if kind in ("release", "artwork") else entry
    records = source.get(kind, {})
    return {name: review_state([r for r in records.get(name, []) if r["status"] != "not_applicable"])
            for name in sites}


def site_review(data, entry):
    return {kind: group_review(data, entry, kind) for kind in REVIEW_SITES}
