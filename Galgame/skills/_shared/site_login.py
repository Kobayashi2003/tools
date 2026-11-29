"""Check and save site-scoped login cookies protected by Windows DPAPI."""
import argparse
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
from urllib.parse import urlsplit

from playwright.sync_api import Error, sync_playwright

SKILLS_DIR = Path(__file__).resolve().parent.parent
LEGACY_KF_STORE = SKILLS_DIR / "galgame-audio-source-review" / ".sessions" / "kf.dpapi"
FORUM_HOST = "bbs.kfpromax.com"
PIKPAK_HOST = "mypikpak.com"
TWO_D_FAN_HOST = "2dfmax.top"
START = {
    "kf": f"https://{FORUM_HOST}/index.php",
    "pikpak": f"https://{PIKPAK_HOST}/drive/all",
    "2dfan": f"https://{TWO_D_FAN_HOST}/",
}
SIGN_IN = {
    "kf": f"https://{FORUM_HOST}/login.php",
    "pikpak": START["pikpak"],
    "2dfan": f"https://{TWO_D_FAN_HOST}/login",
}
PROFILE_NAMES = {"kf": "KF", "pikpak": "PikPak", "2dfan": "2DFan"}
PIKPAK_DOMAINS = ("mypikpak.com", "mypikpak.net", "pikpak.me", "pikpakdrive.com", "pikpak.io")
COOKIE_KEYS = ("name", "value", "domain", "path", "expires", "httpOnly", "secure", "sameSite", "partitionKey")


class SessionError(Exception):
    pass


class LoginNotVerified(SessionError):
    pass


class Blob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.c_void_p)]


def protect(data, encrypt):
    """Use Windows CurrentUser protection, without showing credential dialogs."""
    if os.name != "nt":
        raise SessionError("Session storage requires Windows.")
    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    function = crypt.CryptProtectData if encrypt else crypt.CryptUnprotectData
    function.argtypes = [
        ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
        ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Blob),
    ]
    function.restype = wintypes.BOOL
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    buffer = ctypes.create_string_buffer(data)
    source = Blob(len(data), ctypes.cast(buffer, ctypes.c_void_p))
    output = Blob()
    if not function(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(output)):
        raise SessionError("Windows could not encrypt or open the session for this user.")
    try:
        return ctypes.string_at(output.data, output.size)
    finally:
        if not encrypt:
            ctypes.memset(output.data, 0, output.size)
        kernel.LocalFree(output.data)


def owns_host(site, host):
    host = (host or "").lower().lstrip(".")
    if site == "kf":
        return host in {FORUM_HOST, "kfpromax.com"}
    if site == "2dfan":
        return host == TWO_D_FAN_HOST
    return site == "pikpak" and any(host == domain or host.endswith("." + domain) for domain in PIKPAK_DOMAINS)


def scoped_cookies(site, state):
    cookies = state.get("cookies", []) if isinstance(state, dict) else state
    if not isinstance(cookies, list):
        raise SessionError(f"{site}: expected a cookie list or browser export.")
    result = [
        {key: item[key] for key in COOKIE_KEYS if key in item}
        for item in cookies
        if isinstance(item, dict) and owns_host(site, item.get("domain"))
    ]
    if not result:
        raise SessionError(f"{site}: no cookies for this site.")
    return result


def cookie_store(site):
    return SKILLS_DIR / f"login-{site}" / ".sessions" / "cookies.dpapi"


def save(site, cookies):
    path = cookie_store(site)
    path.parent.mkdir(exist_ok=True)
    encrypted = protect(json.dumps(scoped_cookies(site, cookies), ensure_ascii=False).encode("utf-8"), True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as target:
            temporary = Path(target.name)
            target.write(encrypted)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def load(site):
    path = cookie_store(site)
    if site == "kf" and not path.is_file() and LEGACY_KF_STORE.is_file():
        path = LEGACY_KF_STORE
    if not path.is_file():
        raise SessionError(f"{site}: no saved cookies. Run refresh {site}.")
    return scoped_cookies(site, json.loads(protect(path.read_bytes(), False)))


def chrome_arguments():
    return ["--disable-sync", "--disable-background-mode"]


def launch_sign_in_window(site, profile):
    """Wait for the user to close a normal Chrome window with a temporary profile."""
    chrome_paths = [
        Path(os.environ[variable]) / "Google" / "Chrome" / "Application" / "chrome.exe"
        for variable in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")
        if variable in os.environ
    ]
    chrome = next((path for path in chrome_paths if path.is_file()), None)
    if chrome is None:
        raise SessionError(f"{site}: Chrome could not be found.")
    default = profile / "Default"
    default.mkdir()
    preferences = {
        "credentials_enable_service": False,
        "credentials_enable_autosignin": False,
        "profile": {"password_manager_enabled": False},
    }
    (default / "Preferences").write_text(json.dumps(preferences), encoding="utf-8")
    print(f"{site}: sign in in the Chrome window and close it when ready.", flush=True)
    subprocess.run([
        str(chrome), f"--user-data-dir={profile}", "--no-first-run",
        *chrome_arguments(), "--new-window", SIGN_IN[site],
    ], check=True)


def forum_authenticated(page):
    parsed = urlsplit(page.url)
    return (
        parsed.scheme == "https" and parsed.hostname == FORUM_HOST and parsed.path != "/login.php"
        and page.locator('input[name="pwpwd"]').count() == 0
        and page.locator('a[href*="action=quit"], a[href*="logout"]').count() > 0
    )


def pikpak_files(response):
    url = urlsplit(response.url)
    return (
        response.status == 200 and owns_host("pikpak", url.hostname)
        and url.path.rstrip("/") == "/drive/v1/files"
        and response.request.method == "GET"
    )


def pikpak_sign_in_url(url):
    parsed = urlsplit(url)
    return parsed.hostname == PIKPAK_HOST and parsed.path.rstrip("/") == "/drive/login"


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


def probe(page, site):
    """Verify authenticated navigation or an actual PikPak Web Drive listing."""
    if site != "pikpak":
        response = page.goto(START[site], wait_until="domcontentloaded", timeout=15000)
        authenticated = forum_authenticated if site == "kf" else two_dfan_authenticated
        return response is not None and response.ok and authenticated(page)
    listings = []

    def seen(response):
        if pikpak_files(response):
            listings.append(response)
    page.on("response", seen)
    try:
        try:
            page.goto(START[site], wait_until="domcontentloaded", timeout=20000)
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


def verified_page(context, site):
    page = context.pages[0] if context.pages else context.new_page()
    if not probe(page, site):
        raise LoginNotVerified(f"{site}: login could not be verified. If signed out, run refresh {site}.")
    return page


def open_verified(browser, site, state=None):
    """Open a new browser context using the site's cookies. The caller closes the context."""
    cookies = load(site) if state is None else scoped_cookies(site, state)
    context = browser.new_context(storage_state={"cookies": cookies, "origins": []})
    try:
        return context, verified_page(context, site)
    except BaseException:
        context.close()
        raise


def open_cookie_context(chromium, site):
    """Open a disposable Chrome profile. Closing the context also closes Chrome."""
    cookies = load(site)
    context = chromium.launch_persistent_context(
        "", channel="chrome", headless=False, timeout=20000, args=chrome_arguments(),
    )
    try:
        context.add_cookies(cookies)
        return context, verified_page(context, site)
    except BaseException:
        context.close()
        raise


def open_pikpak(chromium):
    return open_cookie_context(chromium, "pikpak")


def open_2dfan(chromium):
    return open_cookie_context(chromium, "2dfan")


def capture_profile_cookies(chromium, site, profile):
    if not (profile / "Local State").is_file():
        raise SessionError(f"{site}: the login profile was not created. Run refresh {site}.")
    try:
        context = chromium.launch_persistent_context(
            profile, channel="chrome", headless=False, timeout=20000, args=chrome_arguments(),
        )
    except Error:
        raise SessionError(f"{site}: could not read the login profile. Close its Chrome window and retry.") from None
    try:
        verified_page(context, site)
        return scoped_cookies(site, context.cookies())
    finally:
        context.close()


def verify_and_save(chromium, site, cookies, captured=False):
    with chromium.launch(channel="chrome", headless=False) as browser:
        try:
            context, _ = open_verified(browser, site, cookies)
        except LoginNotVerified:
            if site != "pikpak" or not captured:
                raise
            save(site, cookies)
            raise LoginNotVerified("pikpak: site cookies saved. Cookie-only login did not restore the Web Drive file list.") from None
        try:
            save(site, context.cookies())
        finally:
            context.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["check", "refresh", "capture", "import"])
    parser.add_argument("site", choices=START)
    parser.add_argument("file", type=Path, nargs="?", help="Cookie list or browser export for this site")
    args = parser.parse_args()
    site = args.site
    if (args.action == "import") != bool(args.file):
        parser.error("Provide a file only for import.")
    try:
        with sync_playwright() as playwright:
            chromium = playwright.chromium
            if args.action == "check":
                verify_and_save(chromium, site, load(site))
            elif args.action == "import":
                cookies = scoped_cookies(site, json.loads(args.file.read_text(encoding="utf-8-sig")))
                verify_and_save(chromium, site, cookies)
            elif args.action == "capture":
                legacy = Path(os.environ["LOCALAPPDATA"]) / "Codex" / "site-profiles" / PROFILE_NAMES[site]
                cookies = capture_profile_cookies(chromium, site, legacy)
                verify_and_save(chromium, site, cookies, captured=True)
            else:
                with tempfile.TemporaryDirectory(prefix=f"galgame-login-{site}-", ignore_cleanup_errors=True) as path:
                    profile = Path(path)
                    launch_sign_in_window(site, profile)
                    cookies = capture_profile_cookies(chromium, site, profile)
                    verify_and_save(chromium, site, cookies, captured=True)
    except SessionError as error:
        parser.exit(1, f"{error}\n")
    except (Error, ValueError, OSError, TypeError, AttributeError, KeyError, subprocess.SubprocessError):
        parser.exit(1, f"{site}: could not open or validate the cookie session.\n")
    print(f"{site}: cookie-only login verified and saved.")


if __name__ == "__main__":
    main()
