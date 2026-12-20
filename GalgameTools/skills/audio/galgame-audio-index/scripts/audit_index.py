"""Compare an audio index, its offline page, site evidence and optional inventories."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

from build_index import (EXCHANGE_RATES, REVIEW_SITES, normalize_categories,
                         refresh_config, render_template, validate)
from index_layout import combined_index_scope, output_filename

ALIASES = {"绯月": "緋月", "Mercari": "メルカリ", "Surugaya": "駿河屋",
           "ero-voice": "Seesaa Wiki", "煤炉": "メルカリ", "骏河屋": "駿河屋", "Sofmap": "ソフマップ"}
YAHOO = {"auctions.yahoo.co.jp": "Yahoo!オークション", "paypayfleamarket.yahoo.co.jp": "Yahoo!フリマ"}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def review_state(rows):
    if any(r["status"] == "blocked" or r.get("refreshCheck", {}).get("confirmed") is False for r in rows):
        return "blocked"
    if any(r["status"] == "verify" or (r["status"] != "unchecked" and r.get("remaining")) for r in rows):
        return "verify"
    if not rows or any(r["status"] == "unchecked" or not r.get("checkedAt") or not r.get("note", "").strip()
                       for r in rows):
        return "unchecked"
    return "none" if all(r["status"] == "not_found" for r in rows) else "done"


def coverage(data, entry):
    """Match assets/review.js, including legacy per-product plans."""
    for kind, defaults in REVIEW_SITES.items():
        sites = entry.get("sitePlan", {}).get(kind, data.get("sitePlan", {}).get(kind))
        if sites is None and kind in ("offers", "digitalOffers") and "offerReviewScope" in entry:
            sites = entry["offerReviewScope"].get(kind, [])
        if sites is None:
            deferred = kind == "sources" and data.get("sourceReviewDeferred") is True and entry.get("sourceReviewActive") is not True
            sites = [] if deferred or entry["localState"] == "archived" else defaults
        records = defaultdict(list)
        inputs = entry.get("siteChecks", {}) if kind in ("release", "artwork") else entry
        for name, rows in inputs.get(kind, {}).items():
            for row in rows:
                if row["status"] == "not_applicable":
                    continue
                key = ALIASES.get(name, name)
                if name == "Yahoo!" and row.get("url"):
                    key = YAHOO.get(urlsplit(row["url"]).hostname, name)
                records[key].append(row)
        required = {}
        for name in sites:
            if name == "Yahoo!" and kind == "offers":
                required.update(dict.fromkeys(YAHOO.values()))
            else:
                required[ALIASES.get(name, name)] = None
        for site in required:
            yield f"{kind}/{site}", review_state(records[site])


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


def audit(data, folder, base=None, inventories=()):
    issues = []
    gaps = {}
    seen = {}
    indexed = set()
    complete = 0
    required = 0

    def issue(code, item, detail=""):
        issues.append({"code": code, "item": item, "detail": str(detail)})

    def canonical(path):
        # Windows may report the same SMB folder as a mapped drive or UNC.
        try:
            return path.resolve()
        except (OSError, RuntimeError):
            issue("path-unavailable", "", path)
            return path

    def check_path(name, product_id, marker=False):
        if not name or not isinstance(name, str) or not name.strip():
            issue("missing-path", product_id)
            return
        path = Path(name)
        if not path.is_absolute():
            if base is None or path.anchor:
                issue("relative-path-needs-base", product_id, path)
                return
            path = base / path
        if marker:
            indexed.add(canonical(path))
        try:
            if not path.exists():
                issue("path-unavailable", product_id, path)
        except OSError:
            issue("path-unavailable", product_id, path)

    folder = folder.resolve(strict=True)
    if not folder.is_dir() or base is not None and not base.is_dir():
        raise ValueError("Expected an HTML directory and optional local path base directory")
    missing_images = []
    validate(data, folder, missing_images=missing_images)
    for product_id, image in missing_images:
        issue("missing-image", product_id, image)
    normalize_categories(data)
    missing_list = data.get("combined") and combined_index_scope(data.get("title")) is not None
    for group in ("entries", "resolvedEntries"):
        for entry in data.get(group, []):
            key = entry["id"]
            active = group == "entries"
            state = entry.get("localState")
            if active:
                if missing_list and (state == "archived" or entry.get("audioMatch") == "full"):
                    issue("resolved-still-listed", key)
                if state == "unverified" or entry["category"] == "分类待确认":
                    issue("unverified-item", key)
                for site, status in coverage(data, entry):
                    required += 1
                    if status in ("done", "none"):
                        complete += 1
                    else:
                        gaps.setdefault(key, {})[site] = status
            if (state in {"included", "reissued", "alternate"} or entry.get("audioMatch") == "full") and not entry.get("ownedAudio"):
                issue("unverified-relationship", key)
            if not active and state != "archived" and entry.get("audioMatch") != "full":
                issue("unconfirmed-resolution", key)
            # Catalog research can precede placement. The two missing lists track physical markers.
            expects_file = state in {"archived", "partial", "upgrade"} or entry.get("filename")
            expects_marker = active and missing_list and state != "unverified"
            if "localPath" in entry or expects_file or expects_marker:
                check_path(entry.get("localPath"), key, True)
            for owner in entry.get("ownedAudio", []):
                check_path(owner.get("localPath"), key)
            if not active:
                for owner in [entry, *entry.get("ownedAudio", [])]:
                    for art in owner.get("artwork", []):
                        image = (folder / art["path"]).resolve()
                        if not image.is_relative_to(folder) or not image.is_file() or not image.stat().st_size:
                            issue("missing-resolved-image", key, art["path"])
            identity = (entry.get("company", data["company"]), entry.get("title"))
            if identity[1] and identity in seen:
                issue("same-title-check-edition", key, seen[identity])
            seen[identity] = key

    for report in inventories:
        for marker in report["markers"]:
            if canonical(Path(marker["path"])) not in indexed:
                issue("marker-outside-index", "", marker["path"])
        for item in report["issues"]:
            if item["code"] in ("unreadable", "link-skipped", "nonstandard-publisher", "missing-game-directory", "empty-or-inaccessible"):
                issue("inventory-incomplete", "", item["paths"])
    if not page_matches(data, folder):
        issue("missing-or-stale-html", output_filename(data))
    return {"listed": len(data["entries"]), "resolved": len(data.get("resolvedEntries", [])),
            "completeSites": complete, "requiredSites": required, "gaps": gaps, "issues": issues}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("directory", type=Path, help="HTML output directory")
    parser.add_argument("--base", type=Path, help="Base directory of relative localPath values")
    parser.add_argument("--inventory", action="append", type=Path, default=[])
    args = parser.parse_args()
    try:
        result = audit(read_json(args.data), args.directory.resolve(strict=True),
                       args.base.resolve(strict=True) if args.base else None,
                       [read_json(p) for p in args.inventory])
    except (ValueError, OSError, KeyError, TypeError, AttributeError) as error:
        parser.exit(2, f"Cannot check index: {error}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(bool(result["issues"] or result["gaps"]))


if __name__ == "__main__":
    sys.exit(main())
