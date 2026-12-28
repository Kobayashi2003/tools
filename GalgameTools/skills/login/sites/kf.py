"""ScarletMoon forum login verification."""

from urllib.parse import urlsplit

from session import Site, probe_account_page

FORUM_HOST = "bbs.kfpromax.com"
FORUM_URL = f"https://{FORUM_HOST}/index.php"


def owns_host(host):
    return host in {FORUM_HOST, "kfpromax.com"}


def forum_authenticated(page):
    parsed = urlsplit(page.url)
    return (
        parsed.scheme == "https" and parsed.hostname == FORUM_HOST and parsed.path != "/login.php"
        and page.locator('input[name="pwpwd"]').count() == 0
        and page.locator('a[href*="action=quit"], a[href*="logout"]').count() > 0
    )


def probe(page):
    return probe_account_page(page, FORUM_URL, forum_authenticated)


SITE = Site(
    key="kf",
    sign_in_url=f"https://{FORUM_HOST}/login.php",
    owns_host=owns_host,
    probe=probe,
)
