"""PikPak Web Drive cookie-only login verification."""

import time
from urllib.parse import urlsplit

from playwright.sync_api import Error

from session import LoginNotVerified, Site

PIKPAK_HOST = "mypikpak.com"
DRIVE_URL = f"https://{PIKPAK_HOST}/drive/all"
PIKPAK_DOMAINS = ("mypikpak.com", "mypikpak.net", "pikpak.me", "pikpakdrive.com", "pikpak.io")


def owns_host(host):
    return any(host == domain or host.endswith("." + domain) for domain in PIKPAK_DOMAINS)


def pikpak_files(response):
    url = urlsplit(response.url)
    return (
        response.status == 200 and url.scheme == "https" and owns_host(url.hostname or "")
        and url.path.rstrip("/") == "/drive/v1/files"
        and response.request.method == "GET"
    )


def pikpak_sign_in_url(url):
    parsed = urlsplit(url)
    return parsed.hostname == PIKPAK_HOST and parsed.path.rstrip("/") == "/drive/login"


def probe(page):
    listings = []

    def seen(response):
        if pikpak_files(response):
            listings.append(response)

    page.on("response", seen)
    try:
        try:
            page.goto(DRIVE_URL, wait_until="domcontentloaded", timeout=20000)
        except Error:
            if not pikpak_sign_in_url(page.url):
                raise
        deadline = time.monotonic() + 22
        while time.monotonic() < deadline:
            while listings:
                try:
                    body = listings.pop(0).json()
                except (Error, ValueError):
                    continue
                if isinstance(body, dict) and isinstance(body.get("files"), list):
                    return True
            page.wait_for_timeout(250)
        if pikpak_sign_in_url(page.url):
            raise LoginNotVerified("pikpak: Web Drive requires sign-in. Site cookies alone did not restore it.")
        return False
    finally:
        page.remove_listener("response", seen)


SITE = Site(
    key="pikpak",
    sign_in_url=DRIVE_URL,
    profile_name="PikPak",
    owns_host=owns_host,
    probe=probe,
)
