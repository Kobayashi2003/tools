"""List candidate releases, then read the site's Copy Link for all relevant IDs."""
import argparse
from datetime import datetime
import json
import re
import time
from urllib.parse import parse_qs, urlencode, urlsplit

from playwright.sync_api import Error, sync_playwright

BASE = "https://www.ggbases.com"
ROWS = """rows => rows.map(row => {
  const title = row.querySelector('a[name="title"]');
  return {
    id: title && new URL(title.href).searchParams.get("id"),
    title: title?.textContent.trim(),
    uploader: row.getAttribute("pub"),
    size: row.querySelector(".bc2.newf")?.textContent.trim(),
    posted: row.querySelector(".bc5.newf")?.textContent.trim(),
    url: title?.href
  };
})"""


def open_page(page, url):
    response = page.goto(url, wait_until="domcontentloaded", timeout=30000)
    if not response or not response.ok:
        raise ValueError(f"HTTP {response.status if response else 'unknown'}")


def search(page, query):
    result = {"query": query, "pages": [], "items": [], "complete": False}
    seen = set()
    while True:
        url = BASE + "/search.so?" + urlencode({"title": query, "p": len(result["pages"])})
        try:
            open_page(page, url)
            total = page.locator("b.navb").first.text_content(timeout=4000)
            if not page.locator("#queryForm").count() or not total:
                raise ValueError("Search page not confirmed")
            total = int(total.strip().replace(",", ""))
            rows = page.locator("tr.dtr").evaluate_all(ROWS)
            if result.setdefault("total", total) != total:
                raise ValueError("Result count changed")
            before = len(seen)
            for row in rows:
                if not row.get("id") or not row.get("title"):
                    raise ValueError("Unexpected result row")
                if row["id"] not in seen:
                    seen.add(row["id"])
                    result["items"].append(row)
            result["pages"].append(url)
            if len(seen) == total:
                result["complete"] = True
                break
            if len(seen) == before or len(seen) > total:
                raise ValueError("Pagination incomplete")
            time.sleep(1)
        except (Error, ValueError) as error:
            result.update(error=str(error).splitlines()[0], stoppedAt=url)
            break
    return result


def magnet(page, item):
    result = {"id": item, "url": f"{BASE}/view.so?id={item}"}
    try:
        if not item.isdecimal():
            raise ValueError("Expected a numeric id")
        open_page(page, f"{BASE}/magnet.so?id={item}")
        target = urlsplit(page.url)
        if (target.scheme != "https" or target.hostname not in {"www.ggbases.com", "ggb.dlgal.com"}
                or target.path != "/magnet.so" or parse_qs(target.query).get("id") != [item]):
            raise ValueError("Unexpected Magnet page")
        result["title"] = page.title()
        # Read only this page's Copy Link value. Never launch a torrent client.
        page.locator('.dbutton[bt="3"]').click(timeout=12000)
        page.wait_for_function("Boolean(window.copytext)", timeout=12000)
        value = page.evaluate("window.copytext")
        if not isinstance(value, str) or not re.fullmatch(r"(?i)magnet:\?xt=urn:btih:(?:[0-9a-f]{40}|[a-z2-7]{32})(?:&\S*)?", value):
            raise ValueError("Unconfirmed Magnet link")
        result["magnet"] = value
    except (Error, ValueError) as error:
        result["error"] = str(error).splitlines()[0]
    return result


def lookup(context, arg, operation):
    # An empty HTTP error can leave Chrome navigating to its internal error page.
    # Isolate each query/ID while retaining the session across the batch.
    page = context.new_page()
    page.on("dialog", lambda dialog: dialog.dismiss())
    try:
        return operation(page, arg)
    finally:
        page.close()


def batch(context, operation, args):
    failed = False
    for index, arg in enumerate(dict.fromkeys(args)):
        if index:
            time.sleep(1)
        result = lookup(context, arg, operation)
        failed |= "error" in result
        result["checkedAt"] = datetime.now().astimezone().isoformat(timespec="seconds")
        print(json.dumps(result, ensure_ascii=False), flush=True)
    return int(failed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--search", nargs="+", metavar="TITLE")
    mode.add_argument("--magnet", nargs="+", metavar="ID")
    args = parser.parse_args()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        try:
            with browser.new_context(accept_downloads=False) as context:
                return batch(context, search if args.search else magnet, args.search or args.magnet)
        finally:
            browser.close()


if __name__ == "__main__":
    raise SystemExit(main())
