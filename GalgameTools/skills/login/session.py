"""Shared Chrome session lifecycle and Windows-protected cookie storage."""

import ctypes
from collections.abc import Callable
from ctypes import wintypes
from dataclasses import dataclass
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from playwright.sync_api import Error, Page

SITE_LOGINS_DIR = Path(__file__).resolve().parent
COOKIE_KEYS = ("name", "value", "domain", "path", "expires", "httpOnly", "secure", "sameSite", "partitionKey")


@dataclass(frozen=True)
class Site:
    key: str
    sign_in_url: str
    profile_name: str
    owns_host: Callable[[str], bool]
    probe: Callable[[Page], bool]
    legacy_store: Path | None = None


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


def scoped_cookies(site, state):
    cookies = state.get("cookies", []) if isinstance(state, dict) else state
    if not isinstance(cookies, list):
        raise SessionError(f"{site.key}: expected a cookie list or browser export.")
    result = [
        {key: item[key] for key in COOKIE_KEYS if key in item}
        for item in cookies
        if isinstance(item, dict) and isinstance(item.get("domain"), str)
        and site.owns_host(item["domain"].lower().lstrip("."))
    ]
    if not result:
        raise SessionError(f"{site.key}: no cookies for this site.")
    return result


def cookie_store(site):
    return SITE_LOGINS_DIR / f"login-{site}" / ".sessions" / "cookies.dpapi"


def save(site, cookies):
    path = cookie_store(site.key)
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
    path = cookie_store(site.key)
    if not path.is_file() and site.legacy_store and site.legacy_store.is_file():
        path = site.legacy_store
    if not path.is_file():
        raise SessionError(f"{site.key}: no saved cookies. Run refresh {site.key}.")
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
        raise SessionError(f"{site.key}: Chrome could not be found.")
    default = profile / "Default"
    default.mkdir()
    preferences = {
        "credentials_enable_service": False,
        "credentials_enable_autosignin": False,
        "profile": {"password_manager_enabled": False},
    }
    (default / "Preferences").write_text(json.dumps(preferences), encoding="utf-8")
    print(f"{site.key}: sign in in the Chrome window and close it when ready.", flush=True)
    subprocess.run([
        str(chrome), f"--user-data-dir={profile}", "--no-first-run",
        *chrome_arguments(), "--new-window", site.sign_in_url,
    ], check=True)


def probe_account_page(page, url, authenticated):
    response = page.goto(url, wait_until="domcontentloaded", timeout=15000)
    return response is not None and response.ok and authenticated(page)


def verified_page(context, site):
    page = context.pages[0] if context.pages else context.new_page()
    if not site.probe(page):
        raise LoginNotVerified(f"{site.key}: login could not be verified. If signed out, run refresh {site.key}.")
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


def capture_profile_cookies(chromium, site, profile):
    if not (profile / "Local State").is_file():
        raise SessionError(f"{site.key}: the login profile was not created. Run refresh {site.key}.")
    try:
        context = chromium.launch_persistent_context(
            profile, channel="chrome", headless=False, timeout=20000, args=chrome_arguments(),
        )
    except Error:
        raise SessionError(f"{site.key}: could not read the login profile. Close its Chrome window and retry.") from None
    try:
        verified_page(context, site)
        return scoped_cookies(site, context.cookies())
    finally:
        context.close()


def verify_and_save(chromium, site, cookies):
    with chromium.launch(channel="chrome", headless=False) as browser:
        context, _ = open_verified(browser, site, cookies)
        try:
            save(site, context.cookies())
        finally:
            context.close()


def capture_legacy_session(chromium, site):
    profile = Path(os.environ["LOCALAPPDATA"]) / "Codex" / "site-profiles" / site.profile_name
    cookies = capture_profile_cookies(chromium, site, profile)
    verify_and_save(chromium, site, cookies)


def refresh_session(chromium, site):
    temporary = tempfile.TemporaryDirectory(prefix=f"galgame-login-{site.key}-")
    profile = Path(temporary.name)
    try:
        launch_sign_in_window(site, profile)
        cookies = capture_profile_cookies(chromium, site, profile)
        verify_and_save(chromium, site, cookies)
    finally:
        try:
            temporary.cleanup()
        except OSError:
            print(f"{site.key}: could not remove temporary Chrome profile: {profile}", file=sys.stderr)
