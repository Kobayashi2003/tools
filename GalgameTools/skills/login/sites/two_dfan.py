"""2DFan account login verification."""

from urllib.parse import urlsplit

from session import Site, probe_account_page

TWO_D_FAN_HOST = "2dfmax.top"
HOME_URL = f"https://{TWO_D_FAN_HOST}/"


def owns_host(host):
    return host == TWO_D_FAN_HOST


def two_dfan_authenticated(page):
    parsed = urlsplit(page.url)
    if parsed.scheme != "https" or parsed.hostname != TWO_D_FAN_HOST or parsed.path == "/login":
        return False
    if page.locator('form[action="/login"] input[type="password"]').count():
        return False
    return (
        page.locator('a[href*="/logout"], form[action*="/logout"], button[formaction*="/logout"]').count() > 0
        or page.get_by_text("退出登录", exact=True).count() > 0
        or (
            page.locator('a[href="/settings"], a[href^="/settings/"], a[href^="/settings?"]').count() > 0
            and page.locator('a[href="/login"], a[href^="/login?"]').count() == 0
        )
    )


def probe(page):
    return probe_account_page(page, HOME_URL, two_dfan_authenticated)


SITE = Site(
    key="2dfan",
    sign_in_url=f"https://{TWO_D_FAN_HOST}/login",
    profile_name="2DFan",
    owns_host=owns_host,
    probe=probe,
)
