"""Offline login checks using artificial cookies and a simulated browser."""
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import session
from site_login import SITES, open_session
from sites.pikpak import pikpak_files


class SessionChecks(unittest.TestCase):
    def test_saved_fields_and_domains_are_site_specific(self):
        cookies = [dict(name=site.key, value="sample", domain="." + urlsplit(site.sign_in_url).hostname,
                        ignored="not a cookie field") for site in SITES.values()]
        for site in SITES.values():
            with self.subTest(site=site.key):
                state = dict(cookies=[*cookies, dict(domain=42), dict(domain="mypikpak.com.example.org")],
                             origins=[dict(origin="https://example.org")])
                scoped = session.scoped_cookies(site, state)
                self.assertEqual([c["name"] for c in scoped], [site.key])
                self.assertEqual(set(scoped[0]), {"name", "value", "domain"})
                with self.assertRaises(session.SessionError):
                    session.scoped_cookies(site, [dict(domain="example.org")])

    def test_all_sites_use_their_own_cookie_store_and_probe(self):
        for name, site in SITES.items():
            chromium = MagicMock()
            context = chromium.launch_persistent_context.return_value
            cookies = [dict(name="fixture")]
            with self.subTest(site=name), patch("session.load", return_value=cookies) as load, \
                    patch("session.verified_page") as verify:
                opened, page = open_session(chromium, name)
                self.assertIs(opened, context)
                self.assertIs(page, verify.return_value)
                load.assert_called_once_with(site)
                context.add_cookies.assert_called_once_with(cookies)
                verify.assert_called_once_with(context, site)
                context.close.assert_not_called()

    def test_failed_probe_never_persists_session(self):
        chromium = MagicMock()
        context = chromium.launch_persistent_context.return_value
        site = SITES["pikpak"]
        cookie = dict(name="example", value="sample", domain="mypikpak.com")
        with patch("session.save") as save, patch("session.verified_page", side_effect=session.LoginNotVerified):
            with self.assertRaises(session.LoginNotVerified):
                session.verify_and_save(chromium, site, [cookie])
            context.close.assert_called_once()
            save.assert_not_called()

    def test_pikpak_requires_successful_file_list_request(self):
        def matches(url, status=200, method="GET"):
            return pikpak_files(SimpleNamespace(url=url, status=status, request=SimpleNamespace(method=method)))
        url = "https://api.mypikpak.com/drive/v1/files"
        self.assertTrue(matches(url + "?limit=5"))
        self.assertFalse(matches(url, status=403))
        self.assertFalse(matches(url, method="POST"))
        self.assertFalse(matches(url.replace("https:", "http:")))
        self.assertFalse(matches(url.replace(".com/", ".com.example.org/")))
        self.assertFalse(matches(url + "/123"))
