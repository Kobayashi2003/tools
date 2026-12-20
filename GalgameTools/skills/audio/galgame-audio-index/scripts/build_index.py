"""Build an offline audio index from verified research data."""
import argparse
import json
from datetime import date
from math import isfinite
from pathlib import Path, PureWindowsPath
import re
import secrets
import tempfile
from urllib.parse import urlsplit

from index_layout import DEFAULT_PORT, combined_index_scope, output_filename, relative_path
from offer_links import offer_targets

TEMPLATE = Path(__file__).resolve().parents[1] / "assets" / "audio-index.html"
EXCHANGE_RATES = TEMPLATE.with_name("exchange-rates.json")
CATEGORIES = TEMPLATE.with_name("categories.json")
SOURCE_STATES = {"valid", "verify", "blocked", "expired", "lead", "not_found", "unchecked"}
REVIEW_SITES = json.loads((TEMPLATE.parents[2] / "review-sites.json").read_text(encoding="utf-8"))
OFFER_STATES = {"blocked", "available", "verify", "sold", "out_of_stock", "removed", "buyback", "lead", "not_found", "unchecked", "not_applicable"}


def expect(condition, message):
    if not condition:
        raise ValueError(message)


def verify_date(value, label):
    expect(isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value), f"{label}: use YYYY-MM-DD")
    date.fromisoformat(value)


def verify_url(url, label):
    if url:
        expect(isinstance(url, str), f"{label}: expected URL text")
        parts = urlsplit(url)
        expect(parts.scheme in {"https", "http"} and parts.hostname, f"{label}: invalid web URL")


def is_amount(value):
    return type(value) in (int, float) and isfinite(value) and value >= 0


def verify_channels(entry, key, states):
    supplied = entry.get(key, {})
    expect(isinstance(supplied, dict), f"{key}: expected an object")
    expect(all(name and name == name.strip() for name in supplied), f"{key}: invalid channel name")
    for channel, records in supplied.items():
        expect(isinstance(records, list), f"{channel}: expected an array")
        for record in records:
            expect(isinstance(record, dict), f"{channel}: expected a record")
            status = record.get("status")
            if "refreshCheck" in record:
                check = record["refreshCheck"]
                expect(isinstance(check, dict) and isinstance(check.get("confirmed"), bool),
                       f"{channel}: refreshCheck requires a confirmed boolean")
                for field in ("attemptedAt", "note"):
                    expect(field not in check or isinstance(check[field], str),
                           f"{channel}: refreshCheck.{field} must be text")
            if "remaining" in record:
                expect(isinstance(record["remaining"], str) and record["remaining"].strip(),
                       f"{channel}: remaining must describe the outstanding work")
            expect(status in states, f"{channel}: invalid status")
            if "note" in record:
                expect(isinstance(record["note"], str), f"{channel}: note must be text")
            if status not in {"unchecked", "not_applicable"}:
                verify_date(record.get("checkedAt"), channel)
                expect(record.get("note", "").strip(), f"{channel}: evidence required")
            if status in {"valid", "available"}:
                expect(record.get("url"), f"{channel}: source or listing URL required")
            if status == "found":
                expect(record.get("url"), f"{channel}: evidence URL required")
            if status == "verify":
                expect(record.get("url") or record.get("postUrl"), f"{channel}: verification candidate URL required")
            if status == "available":
                expect(record.get("price") and record.get("saleType"), f"{channel}: price and listing type required")
                if key == "offers":
                    expect(record.get("shipping"), f"{channel}: shipping required")
                if "priceForTarget" in record:
                    price = record["priceForTarget"]
                    expect(isinstance(price, dict) and is_amount(price.get("amount")) and
                           isinstance(price.get("currency"), str) and re.fullmatch(r"[A-Z]{3}", price["currency"]),
                           f"{channel}: priceForTarget requires amount and ISO currency code")
            if key == "digitalOffers":
                for field in ("formats", "region"):
                    expect(field not in record or isinstance(record[field], str), f"{channel}: {field} must be a string")
            for field in ("url", "postUrl"):
                verify_url(record.get(field), channel)
            if "kfb" in record:
                expect(type(record["kfb"]) is int and record["kfb"] >= 0, f"{channel}: invalid KFB amount")
            for field in ("query", "fileName", "size", "verifiedThrough", "extractionCode", "archivePassword"):
                expect(field not in record or isinstance(record[field], str), f"{channel}: {field} must be a string")


def verify_plan(item):
    plan = item.get("sitePlan", {})
    expect(isinstance(plan, dict) and plan.keys() <= REVIEW_SITES.keys(), "sitePlan: unknown group")
    for kind, names in plan.items():
        expect(isinstance(names, list) and all(isinstance(n, str) and n.strip() == n and n for n in names)
               and len(names) == len(set(names)), f"sitePlan.{kind}: expected unique site names")


def validate(data, folder, *, missing_images=None):
    verify_plan(data)
    expect(isinstance(data.get("company"), str) and data["company"].strip(), "company is required")
    verify_date(data.get("checkedAt"), "checkedAt")
    combined = data.get("combined", False)
    expect(isinstance(combined, bool), "combined must be true or false")
    if combined or "title" in data:
        title = data.get("title", "")
        expect(isinstance(title, str) and title.strip() == title and title.strip(". ") and
               not re.search(r'[<>:"/\\|?*\x00-\x1f]', title), "title must be a safe file name")
        expect(not re.fullmatch(r"(?i)(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?", title), "reserved title")
    expect(isinstance(data.get("refreshEnabled", False), bool), "refreshEnabled must be true or false")
    port = data.get("refreshPort", DEFAULT_PORT)
    expect(type(port) is int and 1 <= port <= 65535, "refreshPort must be a valid port number")
    if data.get("refreshEnabled"):
        expect(combined and combined_index_scope(data.get("title")),
               "refreshEnabled is only supported for 完全整理 and 部分整理 combined indexes")
    expect(isinstance(data.get("entries"), list), "entries must be an array")
    resolved = data.get("resolvedEntries", [])
    expect(isinstance(resolved, list), "resolvedEntries must be an array")
    seen = set()
    for entry in [*data["entries"], *resolved]:
        expect(isinstance(entry, dict), "entries and resolvedEntries must contain objects")
        product_id = entry.get("id")
        expect(isinstance(product_id, str) and re.fullmatch(r"[A-Za-z0-9_-]+", product_id),
               f"Invalid product id: {product_id}")
        expect(product_id not in seen, f"Duplicate product id in entries or resolvedEntries: {product_id}")
        seen.add(product_id)
        if "audioMatch" in entry:
            expect(entry["audioMatch"] in {"full", "partial", "different", "unknown"},
                   f"{product_id}: invalid audioMatch")
    filters = data.get("statusFilters", [])
    expect(isinstance(filters, list), "statusFilters must be an array")
    filter_ids = set()
    for item in filters:
        filter_id = item.get("id", "")
        expect(re.fullmatch(r"special-[a-z0-9]+(?:-[a-z0-9]+)*", filter_id) and filter_id not in filter_ids,
               f"Invalid or duplicate status filter: {filter_id}")
        expect(isinstance(item.get("label"), str) and item["label"].strip(), f"{filter_id}: label is required")
        filter_ids.add(filter_id)
    for entry in data["entries"]:
        if combined:
            expect(isinstance(entry.get("company"), str) and entry["company"].strip(), "entry company is required")
        else:
            expect("company" not in entry or entry["company"] == data["company"], "entries must belong to one company")
        product_id = entry["id"]
        for key in ("title", "work", "category"):
            expect(isinstance(entry.get(key), str) and entry[key].strip(), f"{product_id}: {key} is required")
        expect(entry.get("localState") in {"archived", "missing", "partial", "upgrade", "purchased", "included", "reissued", "alternate", "unverified"},
               f"{product_id}: invalid localState")
        tags = entry.get("statusFilterIds", [])
        expect(isinstance(tags, list) and len(set(tags)) == len(tags) and set(tags) <= filter_ids,
               f"{product_id}: duplicate or undefined status filter")
        if "offerReviewScope" in entry:
            scope = entry["offerReviewScope"]
            expect(isinstance(scope, dict) and scope.keys() <= {"offers", "digitalOffers"},
                   f"{product_id}: offerReviewScope accepts offers and digitalOffers")
            for channels in scope.values():
                expect(isinstance(channels, list) and all(isinstance(name, str) and name.strip() == name and name
                                                         for name in channels) and len(set(channels)) == len(channels),
                       f"{product_id}: offerReviewScope requires unique channel names")
        verify_plan(entry)
        for field in ("edition", "medium", "bonusStore", "contents"):
            expect(field not in entry or isinstance(entry[field], str), f"{product_id}: {field} must be text")
        parts = entry.get("artChecks", {})
        expect(isinstance(parts, dict) and parts.keys() <= {"Cover", "Disc", "Back", "Obi", "BK"} and
               all(isinstance(v, str) and v.strip() for v in parts.values()), f"{product_id}: invalid artChecks")
        checks = entry.get("siteChecks", {})
        expect(isinstance(checks, dict) and checks.keys() <= {"release", "artwork"}, "invalid siteChecks")
        for kind in ("release", "artwork"):
            verify_channels(checks, kind, {"found", "not_found", "verify", "blocked", "unchecked"})
        verify_channels(entry, "sources", SOURCE_STATES)
        verify_channels(entry, "offers", OFFER_STATES)
        verify_channels(entry, "digitalOffers", OFFER_STATES)
        for reference in entry.get("references", []):
            verify_url(reference["url"], product_id)
        owned = entry.get("ownedAudio", [])
        expect(isinstance(owned, list), f"{product_id}: ownedAudio must be an array")
        for audio in owned:
            for field in ("title", "contents", "localPath"):
                expect(isinstance(audio.get(field), str) and audio[field].strip(),
                       f"{product_id}: ownedAudio needs {field}")
            expect(bool(audio.get("artwork") or audio.get("artNote")),
                   f"{product_id}: ownedAudio needs artwork or an explanation")
            verify_url(audio.get("reference"), product_id)
        for art in [*entry.get("artwork", []), *(art for audio in owned for art in audio.get("artwork", []))]:
            rel = PureWindowsPath(art["path"])
            expect(not rel.anchor and ".." not in rel.parts and ":" not in art["path"], f"{product_id}: use a relative image path")
            image = folder.joinpath(*rel.parts)
            expect(image.resolve().is_relative_to(folder), f"{product_id}: image outside target: {image}")
            if not image.is_file() or not image.stat().st_size:
                if missing_images is None:
                    raise ValueError(f"{product_id}: image missing or empty: {image}")
                missing_images.append((product_id, image))
            expect(art.get("kind") in {"Cover", "Disc", "Back", "BK", "Obi"} and art.get("label"), f"{product_id}: incomplete image entry")
            verify_url(art.get("sourceUrl"), product_id)
            expect(art.get("sourceUrl") or art.get("origin") == "local", f"{product_id}: image source required")


def script_json(value):
    return json.dumps(value, ensure_ascii=False).replace("&", r"\u0026").replace("<", r"\u003c").replace(">", r"\u003e")


def normalize_categories(data):
    aliases = json.loads(CATEGORIES.read_text(encoding="utf-8"))
    for entry in [*data.get("entries", []), *data.get("resolvedEntries", [])]:
        name = entry.get("category")
        if isinstance(name, str):
            expect(name in aliases or not re.search(r"[\u3040-\u30ffA-Za-z]", name),
                   f"{entry.get('id')}: 未登録の分類 {name!r} を categories.json に追加してください")
            entry["category"] = aliases.get(name, "分类待确认")


def refresh_key(folder):
    path = folder / relative_path("assetsRoot") / ".offer-refresh-key"
    expect(path.resolve().is_relative_to(folder.resolve()), "Refresh key outside index directory")
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("x", encoding="ascii") as file:
            file.write(secrets.token_urlsafe(32))
    except FileExistsError:
        pass
    key = path.read_text(encoding="ascii").strip()
    expect(re.fullmatch(r"[A-Za-z0-9_-]{43}", key), "Invalid offer refresh key")
    return key


def render_template(data, rates, refresh):
    template = TEMPLATE.read_text(encoding="utf-8-sig")
    replacements = {
        "__REVIEW_SITES__": script_json(REVIEW_SITES),
        "__AUDIO_INDEX_DATA__": script_json({key: value for key, value in data.items() if key != "resolvedEntries"}),
        "__AUDIO_INDEX_RATES__": script_json(rates),
        "__AUDIO_INDEX_CAPTIONS__": script_json(
            json.loads(TEMPLATE.with_name("index-captions.json").read_text(encoding="utf-8"))),
        "__AUDIO_INDEX_REFRESH__": script_json(refresh),
    }
    for marker, filename in {
        "__AUDIO_INDEX_CSS__": "audio-index.css",
        "__AUDIO_INDEX_THEME_JS__": "index-theme.js",
        "__REVIEW_JS__": "review.js",
        "__AUDIO_INDEX_JS__": "audio-index.js",
        "__OFFER_UI_JS__": "offer-ui.js",
    }.items():
        replacements[marker] = TEMPLATE.with_name(filename).read_text(encoding="utf-8-sig").rstrip()
    for marker in replacements:
        expect(template.count(marker) == 1, f"Template must contain one {marker} marker")
    tokens = re.compile("|".join(map(re.escape, replacements)))
    return tokens.sub(lambda match: replacements[match[0]], template)


def refresh_config(data, key):
    targets = {entry["id"]: list(offer_targets(entry)) for entry in data["entries"]}
    return {"targets": {item: urls for item, urls in targets.items() if urls},
            "port": data.get("refreshPort", DEFAULT_PORT), "key": key}


def build(input_path, destination):
    folder = destination.resolve(strict=True)
    expect(folder.is_dir(), "Destination must be an existing index directory")
    data = json.loads(input_path.read_text(encoding="utf-8-sig"))
    validate(data, folder)
    normalize_categories(data)
    rates = json.loads(EXCHANGE_RATES.read_text(encoding="utf-8"))
    verify_date(rates["checkedAt"], "Exchange rate date")
    verify_url(rates["sourceUrl"], "Exchange rate source")
    expect(all(re.fullmatch(r"[A-Z]{3}", currency) and is_amount(rate) and rate > 0
               for currency, rate in rates["cnyPerUnit"].items()), "Exchange rates must be positive CNY amounts")
    refresh = refresh_config(data, refresh_key(folder)) if data.get("refreshEnabled") else {}
    page = render_template(data, rates, refresh)
    output = folder / output_filename(data)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=folder, prefix=".audio-index-", delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(page)
        temporary.replace(output)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path, help="UTF-8 JSON for the index")
    parser.add_argument("destination", type=Path, help="Existing index output directory")
    args = parser.parse_args()
    try:
        output = build(args.data, args.destination)
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
        parser.exit(1, f"{error}\n")
    print(output)


if __name__ == "__main__":
    main()
