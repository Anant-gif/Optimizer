"""Synthetic site output, assets, navigation and separation from private histories."""
import importlib.util
import json
import unittest
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from scripts.planner_site import PAGES, build_site


class Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.links, self.scripts, self.active, self.styles = [], [], [], []
        self.ids = []
        self.reading = False
        self.feed(path.read_text(encoding="utf-8"))
        self.close()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "id" in a:
            self.ids.append(a["id"])
        if tag == "a":
            self.links.append(a["href"])
            if a.get("aria-current") == "page":
                self.active.append(a["href"])
        if tag == "script":
            self.reading = a.get("id") == "prepared"
            if not self.reading:
                self.scripts.append(a.get("src"))
        if tag == "link" and a.get("rel") == "stylesheet":
            self.styles.append(a["href"])

    def handle_endtag(self, tag):
        if tag == "script":
            self.reading = False

    def handle_data(self, data):
        if self.reading:
            self.data = json.loads(data)


class PlannerSiteTests(unittest.TestCase):
    def test_private_workspace_is_rejected(self):
        with TemporaryDirectory() as tmp:
            target = Path(tmp) / "dist"
            with patch("scripts.planner_site._pages", return_value=[("index.html", {"synthetic": False})]):
                with self.assertRaisesRegex(ValueError, "Only synthetic"):
                    build_site(target)
            self.assertFalse(target.exists())

    @unittest.skipUnless(importlib.util.find_spec("catboost"), "Requires the optional ML package")
    def test_complete_demo(self):
        with TemporaryDirectory() as tmp:
            target = Path(tmp) / "dist"
            build_site(target)
            self.assertEqual({p.name for p in target.iterdir()}, set(PAGES) | {"business.js", "budget.js", "business.css"})
            with patch("scripts.planner_site._pages", return_value=[]):
                with self.assertRaises(FileExistsError):
                    build_site(target)
            pages = {}
            for name in PAGES:
                page = Page(target / name)
                self.assertEqual(page.active, ["./" + name])
                self.assertEqual(page.links, ["./" + p for p in PAGES])
                self.assertEqual(page.styles, ["./business.css"])
                self.assertEqual(page.scripts, ["./budget.js", "./business.js"])
                self.assertEqual(len(page.ids), len(set(page.ids)))
                self.assertIn("snapshot", page.ids)
                self.assertNotIn("sellout_quantity", json.dumps(page.data))
                self.assertNotIn("sales_mapping", json.dumps(page.data))
                pages[name] = page.data
            self.assertTrue(pages["index.html"]["synthetic"])
            self.assertEqual(len(pages["index.html"]["shared"][0]["options"]), 256)
            countries = pages["countries.html"]["countries"]
            self.assertIsNone(countries["Demo A"]["tissues"]["views"][0]["budget"])
            self.assertEqual(countries["Demo B"]["tissues"]["views"][0]["budget"], "2500")
            for category, unit in (("diapers", "piece"), ("tissues", "kg")):
                curve = pages["curves.html"]["categories"][category]["views"][0]
                self.assertEqual(curve["unit"], unit)
                self.assertEqual(curve["method"], "catboost")
                self.assertEqual(len(curve["curves"][0]), 5)
