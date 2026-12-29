from pathlib import Path
import tempfile
import unittest

from _shared.scripts.collection_rules import RuleBook, SHARED, front_matter


class LocalRules(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.local = Path(tmp.name)
        self.file = self.local / "overrides/A／B.md"

    def profile(self, config, body=""):
        self.file.parent.mkdir(exist_ok=True)
        self.file.write_text(f"+++\n{config}\n+++\n{body}", "utf-8-sig")
        return RuleBook(self.local).for_developer("a/b")

    def test_default_and_body_only(self):
        self.assertIsNone(RuleBook(self.local).for_developer("Sample").source)
        self.file.parent.mkdir()
        self.file.write_text("# Series\n\nKeep [media] examples as text.", "utf8")
        rules = RuleBook(self.local).for_developer("A/B")
        self.assertEqual(rules.roles, {})
        self.assertIn("Keep", rules.instructions)
        self.assertEqual(rules.source, self.file)

    def test_exclusion_wins_without_opening_profile(self):
        self.file.parent.mkdir()
        self.file.write_text("+++\ninvalid", "utf8")
        (self.local / "exclusions.toml").write_text('developers=["a/b"]', "utf8")
        book = RuleBook(self.local)
        self.assertTrue(book.for_developer("A／B").excluded)
        self.assertFalse(book.for_developer("A/B2").excluded)

    def test_exact_skip_and_explicit_levels(self):
        rules = self.profile('preserve=["4. Notes"]\nexclude=["2. 音声/Series/Private"]\n'
                             '[media]\ngroups=["2. 音声/Series/Drama","2. 音声/Series"]\n'
                             'products=["2. 音声/Series/Drama/Special"]', "Keep this edition.")
        self.assertEqual(rules.role(Path("4. Notes/inside")), "preserved")
        self.assertEqual(rules.role(Path("4. Notes2")), "default")
        self.assertEqual(rules.role(Path("2. 音声/Series/Private/data")), "excluded")
        self.assertEqual(rules.role(Path("2. 音声/Series/Drama")), "group")
        self.assertEqual(rules.role(Path("2. 音声/Series/Drama/Special")), "product")
        self.assertEqual(rules.instructions, "Keep this edition.")
        path = self.local / "A／B/2. 音声/Series/Private/A／B/Contoso"
        self.assertEqual(rules.role_in_collection("A/B", path), "excluded")
        self.assertEqual(rules.role_in_collection("Other", path), "default")

    def test_invalid_scope_stops_instead_of_falling_back(self):
        for config in ('preserve="test"', 'preserve=["D:/"]', 'exclude=["../data"]', 'preserve=["a//b"]',
                       'exclude=["*"]', 'preserve=["CON"]', 'preserve=[2]', 'exclude=["A"]\npreserve=["A"]',
                       '[games]\ngroups=["2. 音声/Set"]', '[media]\ngroups=["2. 音声/A/B"]',
                       'preserve=["2. 音声"]\n[media]\nproducts=["2. 音声/Item"]',
                       '[media]\nproducts=["2. 音声/A"]\ngroups=["2. 音声/A"]', '[media]\ngroup=[]', 'other=[]'):
            with self.subTest(config=config), self.assertRaises(ValueError):
                self.profile(config)
        with self.assertRaises(ValueError):
            front_matter("+++\ninvalid")

    def test_documented_profile(self):
        self.file.parent.mkdir()
        sample = SHARED / "layout/collection-overrides.example.md"
        self.file.write_bytes(sample.read_bytes())
        rules = RuleBook(self.local).for_developer("A/B")
        self.assertEqual(set(rules.roles.values()), {"group", "product", "preserved", "excluded"})
        self.assertTrue(rules.instructions)
