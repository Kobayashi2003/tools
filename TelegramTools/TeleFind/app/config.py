import os
import sys
import urllib.request
from ipaddress import ip_address
from pathlib import Path
from urllib.parse import unquote, urlsplit

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")


def location(setting: str, default: str) -> Path:
    return (ROOT / (os.getenv("TELEFIND_" + setting) or default)).resolve()


STATE = location("STATE", "data/state")
INDEX = location("INDEX", "data/index")
DOWNLOADS = location("DOWNLOADS", "downloads")


def windows_proxy() -> str:
    if sys.platform != "win32":
        return ""
    import winreg

    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"
        ) as key:
            if not winreg.QueryValueEx(key, "ProxyEnable")[0]:
                return ""
            raw = str(winreg.QueryValueEx(key, "ProxyServer")[0])
    except OSError:
        return ""
    if "=" not in raw:
        return raw
    settings = dict(x.split("=", 1) for x in raw.split(";") if "=" in x)
    return settings.get("https") or settings.get("http", "")


def proxy(host: str) -> tuple[str, str, int, bool, str | None, str | None] | None:
    if ip_address(host).is_private or urllib.request.proxy_bypass(host):
        return None
    if sys.platform == "win32" and getattr(
        urllib.request, "proxy_bypass_registry", lambda _: False
    )(host):
        return None
    env = urllib.request.getproxies_environment()
    raw = (
        os.getenv("TELEFIND_PROXY", "").strip()
        or env.get("https")
        or env.get("http")
        or windows_proxy()
    )
    if not raw or raw.lower() == "none":
        return None
    u = urlsplit(raw if "://" in raw else "http://" + raw)
    if u.scheme not in ("socks4", "socks5", "http") or not u.hostname:
        raise ValueError("Set TELEFIND_PROXY to an HTTP or SOCKS proxy URL, or none.")
    return (
        u.scheme,
        u.hostname,
        u.port or (80 if u.scheme == "http" else 1080),
        True,
        unquote(u.username or "") or None,
        unquote(u.password or "") or None,
    )
