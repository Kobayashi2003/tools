"""Run the two lookup modes against local responses in isolated Chrome pages."""
from pathlib import Path
from unittest.mock import patch
import sys
import unittest
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ggbases


def respond(route):
    url = urlsplit(route.request.url)
    args = parse_qs(url.query)
    if url.path == "/magnet.so":
        value = "magnet:?xt=urn:btih:" + "a" * 40 if args["id"] == ["1"] else "invalid"
        return route.fulfill(content_type="text/html", body=f"""
            <button class="dbutton" bt="3" onclick="window.copytext='{value}'">Copy</button>
        """)
    if url.path != "/search.so":
        return route.abort()
    query = args["title"][0]
    if query == "blocked":
        return route.fulfill(status=403)
    total = 0 if query == "empty" else 2
    item = 1 if query == "repeated" else int(args["p"][0]) + 1
    results = f"""
        <table><tr class="dtr" pub="Uploader"><td>
          <a name="title" href="/view.so?id={item}">Test {item}</a>
        </td></tr></table>
    """ if total else ""
    route.fulfill(content_type="text/html", body=f"""
        <form id="queryForm"></form><b class="navb">{total}</b>{results}
    """)


class LookupTests(unittest.TestCase):
    def setUp(self):
        pw = sync_playwright().start()
        self.addCleanup(pw.stop)
        browser = pw.chromium.launch(channel="chrome")
        self.addCleanup(browser.close)
        self.context = browser.new_context(accept_downloads=False)
        self.addCleanup(self.context.close)
        self.context.route("**/*", respond)

    def test_batch_reports_incomplete_after_processing_distinct_queries(self):
        with patch("builtins.print") as output, patch("ggbases.time.sleep"):
            result = ggbases.batch(self.context, ggbases.search, ["blocked", "empty", "empty"])
            self.assertEqual(result, 1)
            self.assertEqual(output.call_count, 2)
            self.assertIn('"complete": true', output.call_args.args[0])
            self.assertEqual(ggbases.batch(self.context, ggbases.search, ["empty"]), 0)

    def test_pages_and_missing_results(self):
        lookup = ggbases.lookup
        result = lookup(self.context, "two pages", ggbases.search)
        self.assertTrue(result["complete"])
        self.assertEqual([row["id"] for row in result["items"]], ["1", "2"])
        result = lookup(self.context, "empty", ggbases.search)
        self.assertTrue(result["complete"])
        self.assertEqual(result["items"], [])
        result = lookup(self.context, "repeated", ggbases.search)
        self.assertFalse(result["complete"])
        self.assertIn("stoppedAt", result)

    def test_empty_http_error_does_not_interrupt_next_lookup(self):
        result = ggbases.lookup(self.context, "blocked", ggbases.search)
        self.assertFalse(result["complete"])
        self.assertIn("error", result)
        self.assertEqual(self.context.pages, [])
        result = ggbases.lookup(self.context, "1", ggbases.magnet)
        self.assertEqual(result["magnet"], "magnet:?xt=urn:btih:" + "a" * 40)
        self.assertNotIn("magnet", ggbases.lookup(self.context, "2", ggbases.magnet))
        self.assertEqual(self.context.pages, [])
