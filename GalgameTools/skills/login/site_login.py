"""Check and save site-scoped login cookies protected by Windows DPAPI."""

import argparse
import json
from pathlib import Path
import subprocess

from playwright.sync_api import Error, sync_playwright

import session
from session import SessionError as SessionError, cookie_store as cookie_store
from sites import kf, pikpak, two_dfan

SITES = {site.key: site for site in (kf.SITE, pikpak.SITE, two_dfan.SITE)}


def open_verified(browser, site, state=None):
    """Return a verified context and page. The caller closes the context."""
    return session.open_verified(browser, SITES[site], state)


def open_cookie_context(chromium, site):
    return session.open_cookie_context(chromium, SITES[site])


def open_pikpak(chromium):
    return open_cookie_context(chromium, "pikpak")


def open_2dfan(chromium):
    return open_cookie_context(chromium, "2dfan")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["check", "refresh", "capture", "import"])
    parser.add_argument("site", choices=SITES)
    parser.add_argument("file", type=Path, nargs="?", help="Cookie list or browser export for this site")
    args = parser.parse_args()
    site = SITES[args.site]
    if (args.action == "import") != bool(args.file):
        parser.error("Provide a file only for import.")
    try:
        with sync_playwright() as playwright:
            chromium = playwright.chromium
            if args.action == "check":
                session.verify_and_save(chromium, site, session.load(site))
            elif args.action == "import":
                cookies = session.scoped_cookies(site, json.loads(args.file.read_text(encoding="utf-8-sig")))
                session.verify_and_save(chromium, site, cookies)
            elif args.action == "capture":
                session.capture_legacy_session(chromium, site)
            else:
                session.refresh_session(chromium, site)
    except SessionError as error:
        parser.exit(1, f"{error}\n")
    except (Error, ValueError, OSError, TypeError, AttributeError, KeyError, subprocess.SubprocessError):
        parser.exit(1, f"{site.key}: could not open or validate the cookie session.\n")
    print(f"{site.key}: cookie-only login verified and saved.")


if __name__ == "__main__":
    main()
