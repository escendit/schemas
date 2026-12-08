import json
import unittest

from helpers import BASE_URL, DIALECT, TreeMixin, schema

import build_site

V10 = "sales/order/placed/v1.0.json"
V11 = "sales/order/placed/v1.1.json"
V20 = "sales/order/placed/v2.0.json"
TRIAL = "temporary/order/placed/v1.0.json"


class BuildSiteTest(TreeMixin, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.out = self.workdir / "_site"
        for rel in (V10, V11, V20, TRIAL):
            self.write(rel)

    def build(self):
        build_site.build(self.root, self.out)

    def load(self, rel):
        return json.loads((self.out / rel).read_text())

    def test_exact_versions_are_copied_byte_for_byte(self):
        self.build()
        for rel in (V10, V11, V20, TRIAL):
            self.assertEqual((self.out / rel).read_bytes(), (self.root / rel).read_bytes())

    def test_major_alias_refs_latest_minor(self):
        self.build()
        self.assertEqual(
            self.load("sales/order/placed/v1.json"),
            {
                "$schema": DIALECT,
                "$id": BASE_URL + "sales/order/placed/v1.json",
                "$ref": BASE_URL + V11,
            },
        )
        self.assertEqual(self.load("sales/order/placed/v2.json")["$ref"], BASE_URL + V20)
        self.assertEqual(self.load("temporary/order/placed/v1.json")["$ref"], BASE_URL + TRIAL)

    def test_index_json_catalog(self):
        self.build()
        index = self.load("index.json")
        self.assertEqual(index["baseUrl"], BASE_URL)
        events = {e["path"]: e for e in index["events"]}
        self.assertEqual(sorted(events), ["sales/order/placed", "temporary/order/placed"])
        placed = events["sales/order/placed"]
        self.assertEqual(
            [m["alias"] for m in placed["majors"]],
            [BASE_URL + "sales/order/placed/v1.json", BASE_URL + "sales/order/placed/v2.json"],
        )
        self.assertEqual(placed["majors"][0]["latest"], BASE_URL + V11)
        self.assertEqual(placed["majors"][0]["versions"], [BASE_URL + V10, BASE_URL + V11])
        self.assertTrue(events["temporary/order/placed"]["temporary"])
        self.assertFalse(placed["temporary"])

    def test_index_html_links_every_schema(self):
        self.build()
        html = (self.out / "index.html").read_text()
        self.assertTrue(html.lstrip().lower().startswith("<!doctype html>"))
        for rel in (V10, V11, V20, TRIAL, "sales/order/placed/v1.json", "sales/order/placed/v2.json"):
            self.assertIn(f'href="/{rel}"', html)

    def test_nojekyll_marker(self):
        self.build()
        self.assertTrue((self.out / ".nojekyll").is_file())

    def test_rebuild_removes_stale_output(self):
        self.build()
        stale = self.out / "stale.json"
        stale.write_text("{}")
        self.build()
        self.assertFalse(stale.exists())

    def test_refuses_to_delete_unrelated_directory(self):
        self.out.mkdir()
        keep = self.out / "keep.txt"
        keep.write_text("user data")
        with self.assertRaises(build_site.BuildError):
            self.build()
        self.assertTrue(keep.is_file())

    def test_builds_into_existing_empty_directory(self):
        self.out.mkdir()
        self.build()
        self.assertTrue((self.out / ".nojekyll").is_file())

    def test_invalid_tree_is_not_built(self):
        self.write("sales/order/placed/v1.json")  # hand-written alias
        with self.assertRaises(build_site.BuildError):
            self.build()


if __name__ == "__main__":
    unittest.main()
