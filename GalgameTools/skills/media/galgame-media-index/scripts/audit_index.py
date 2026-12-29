"""Compare a media index, its offline page, site evidence and optional inventories."""
import argparse
import json
from pathlib import Path
import re
import stat
import sys

from build_index import EXCHANGE_RATES, refresh_config, render_template, validate
from index_layout import combined_index_scope, output_filename
from site_review import site_review
from _shared.scripts.collection_files import marker_kind
from _shared.scripts.collection_rules import RuleBook, SKIP


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def page_matches(data, folder):
    """Compare rendered markup without creating or reading the local refresh key file."""
    path = folder / output_filename(data)
    if not path.is_file():
        return False
    page = path.read_text(encoding="utf-8-sig")
    refresh = {}
    if data.get("refreshEnabled"):
        # Keep the secret out of comparisons and diagnostics.
        page, count = re.subn(r'(<script id="index-refresh" [^>]*>.*?"key": ")[\w-]{43}("}</script>)',
                              r'\1REDACTED\2', page, count=1)
        if not count:
            return False
        refresh = refresh_config(data, "REDACTED")
    return page == render_template(data, read_json(EXCHANGE_RATES), refresh)


def audit(data, folder, base=None, inventories=(), *, developers=None, local=None):
    book = RuleBook(local)
    profiles = {}
    skipped = {}
    issues = []
    gaps = {}
    deferred = {}
    seen = {}
    dlsite_ids = {}
    indexed = {}
    complete = 0
    required = 0

    def path_role(company, name):
        if company not in profiles:
            profiles[company] = book.for_developer(company)
        rules = profiles[company]
        if rules.excluded:
            return "excluded"
        if rules.roles and isinstance(name, str):
            path = Path(name)
            if base is not None and not path.is_absolute():
                path = base / path
            return rules.role_in_collection(company, path)
        return "default"

    def selected(entry):
        company = entry.get("company", data["company"])
        if developers is not None and company not in developers:
            return False
        role = path_role(company, entry.get("localPath"))
        if role in SKIP:
            skipped[entry["id"]] = role
            return False
        return True

    def issue(code, item, detail=""):
        issues.append({"code": code, "item": item, "detail": str(detail)})

    def canonical(path):
        # Windows may report the same SMB folder as a mapped drive or UNC.
        try:
            return path.resolve()
        except (OSError, RuntimeError):
            issue("path-unavailable", "", path)
            return path

    def check_path(name, product_id, *, section=None, require_media=False, require_marker=False):
        if not name or not isinstance(name, str) or not name.strip():
            issue("missing-path", product_id)
            return
        path = Path(name)
        if not path.is_absolute():
            if base is None or path.anchor:
                issue("relative-path-needs-base", product_id, path)
                return
            path = base / path
        try:
            info = path.stat()
        except OSError:
            issue("path-unavailable", product_id, path)
            return
        if not stat.S_ISREG(info.st_mode):
            if require_marker:
                issue("expected-marker", product_id, path)
            return
        marker = marker_kind(path, info.st_size)
        if require_marker and not marker:
            issue("expected-marker", product_id, path)
        if require_media and (not info.st_size or marker):
            issue("missing-media-payload", product_id, path)
        if marker and section:
            location = canonical(path)
            if location in indexed:
                issue("shared-marker", product_id, indexed[location][0])
            else:
                indexed[location] = (product_id, section)

    folder = folder.resolve(strict=True)
    if not folder.is_dir() or base is not None and not base.is_dir():
        raise ValueError("Expected an HTML directory and optional local path base directory")
    missing_images = []
    validate(data, folder, missing_images=missing_images, check_images=selected)
    resolved_ids = {entry["id"] for entry in data.get("resolvedEntries", [])}
    for product_id, image in missing_images:
        issue("missing-resolved-image" if product_id in resolved_ids else "missing-image", product_id, image)
    missing_list = data.get("combined") and combined_index_scope(data.get("title")) is not None
    # Rendering and validation use the full document. Limit local checks to selected developers.
    counts = {"entries": 0, "resolvedEntries": 0}
    for group in counts:
        for entry in data.get(group, []):
            if not selected(entry):
                continue
            counts[group] += 1
            key = entry["id"]
            active = group == "entries"
            state = entry.get("localState")
            if state == "unverified" or entry["section"] == "unknown" or "unknown" in entry["categories"]:
                issue("unverified-item", key)
            if active:
                if missing_list and (state == "archived" or entry.get("contentMatch") == "full"):
                    issue("resolved-still-listed", key)
                for kind, states in site_review(data, entry).items():
                    if states is None:
                        deferred.setdefault(key, []).append(kind)
                        continue
                    required += len(states)
                    for site, status in states.items():
                        if status in ("done", "none"):
                            complete += 1
                        else:
                            gaps.setdefault(key, {})[f"{kind}/{site}"] = status
            if (state in {"included", "reissued", "alternate"} or entry.get("contentMatch") == "full") and not entry.get("ownedMedia"):
                issue("unverified-relationship", key)
            if not active and state != "archived" and entry.get("contentMatch") != "full":
                issue("unconfirmed-resolution", key)
            # Catalog research can precede placement. The two missing lists track physical markers.
            expects_file = state in {"archived", "partial", "upgrade"} or entry.get("filename")
            expects_marker = active and missing_list and state != "unverified"
            if "localPath" in entry or expects_file or expects_marker:
                check_path(entry.get("localPath"), key, section=entry["section"], require_media=state == "archived",
                           require_marker=expects_marker and state in {"missing", "purchased"})
            for owner in entry.get("ownedMedia", []):
                role = path_role(entry.get("company", data["company"]), owner.get("localPath"))
                if role in SKIP:
                    skipped[key + "/ownedMedia/" + str(owner.get("localPath"))] = role
                else:
                    check_path(owner.get("localPath"), key, require_media=True)
            code = entry.get("dlsiteId")
            if code:
                if code in dlsite_ids:
                    issue("same-dlsite-id-check-contents", key, dlsite_ids[code])
                else:
                    dlsite_ids[code] = key
            identity = (entry.get("company", data["company"]), entry.get("title"))
            if identity[1] and identity in seen:
                issue("same-title-check-edition", key, seen[identity])
            seen[identity] = key

    for report in inventories:
        if report.get("scope") == "box-media":
            raise ValueError("Use the developer inventory for the index, not a BOX media inventory")
        for marker in report["markers"]:
            match = indexed.get(canonical(Path(marker["path"])))
            if not match:
                issue("marker-outside-index", "", marker["path"])
            elif marker.get("section") and marker["section"] != match[1]:
                issue("marker-section-mismatch", match[0], marker["path"])
        for item in report["issues"]:
            if item["code"] in ("unreadable", "link-skipped", "unrecognized-media-root", "unrecognized-web-category", "invalid-category-path",
                                "nonstandard-developer", "missing-game-directory", "empty-or-inaccessible"):
                issue("inventory-incomplete", "", item["paths"])
    if not page_matches(data, folder):
        issue("missing-or-stale-html", output_filename(data))
    return {"listed": counts["entries"], "resolved": counts["resolvedEntries"],
            "completeSites": complete, "requiredSites": required, "gaps": gaps, "deferred": deferred,
            "skipped": skipped, "issues": issues}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("directory", type=Path, help="HTML output directory")
    parser.add_argument("--base", type=Path, help="Base directory of relative localPath values")
    parser.add_argument("--inventory", action="append", type=Path, default=[])
    parser.add_argument("--developer", action="append", help="Check local paths and coverage for this company only (repeatable)")
    args = parser.parse_args()
    try:
        result = audit(read_json(args.data), args.directory.resolve(strict=True),
                       args.base.resolve(strict=True) if args.base else None,
                       [read_json(p) for p in args.inventory], developers=args.developer)
    except (ValueError, OSError, KeyError, TypeError, AttributeError) as error:
        parser.exit(2, f"Cannot check index: {error}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(bool(result["issues"] or result["gaps"] or result["deferred"]))


if __name__ == "__main__":
    sys.exit(main())
