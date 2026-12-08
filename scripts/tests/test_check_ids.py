import unittest

from helpers import TreeMixin, schema

import check_ids


class CheckIdsTest(TreeMixin, unittest.TestCase):
    def errors(self):
        return check_ids.check(self.root)

    def assertOneError(self, fragment):
        errors = self.errors()
        self.assertEqual(len(errors), 1, errors)
        self.assertIn(fragment, errors[0])

    def test_valid_tree_has_no_errors(self):
        self.write("sales/order/placed/v1.0.json")
        self.write("sales/order/placed/v1.1.json")
        self.write("sales/order/placed/v2.0.json")
        self.write("billing/invoice-line/issued/v1.0.json")
        self.assertEqual(self.errors(), [])

    def test_empty_tree_has_no_errors(self):
        self.assertEqual(self.errors(), [])

    def test_id_must_match_path(self):
        self.write(
            "sales/order/placed/v1.0.json",
            schema("sales/order/created/v1.0.json"),
        )
        self.assertOneError("$id")

    def test_missing_id_is_an_error(self):
        doc = schema("sales/order/placed/v1.0.json")
        del doc["$id"]
        self.write("sales/order/placed/v1.0.json", doc)
        self.assertOneError("$id")

    def test_file_outside_layout_is_rejected(self):
        self.write("sales/order/v1.0.json", raw="{}")
        self.assertOneError("layout")

    def test_non_json_file_is_rejected(self):
        self.write("sales/order/placed/README.md", raw="hi")
        self.assertOneError("layout")

    def test_uppercase_segment_is_rejected(self):
        self.write("Sales/order/placed/v1.0.json", schema("Sales/order/placed/v1.0.json"))
        self.assertOneError("layout")

    def test_leading_zero_version_is_rejected(self):
        self.write("sales/order/placed/v1.01.json", schema("sales/order/placed/v1.01.json"))
        self.assertOneError("layout")

    def test_hand_written_major_alias_is_rejected(self):
        self.write("sales/order/placed/v1.0.json")
        self.write("sales/order/placed/v1.json", schema("sales/order/placed/v1.json"))
        self.assertOneError("generated")

    def test_invalid_json_is_reported(self):
        self.write("sales/order/placed/v1.0.json", raw="{not json")
        self.assertOneError("invalid JSON")

    def test_minor_gap_is_rejected(self):
        self.write("sales/order/placed/v1.0.json")
        self.write("sales/order/placed/v1.2.json")
        self.assertOneError("v1.1")

    def test_minor_must_start_at_zero(self):
        self.write("sales/order/placed/v1.1.json")
        self.assertOneError("v1.0")

    def test_major_gap_is_rejected(self):
        self.write("sales/order/placed/v1.0.json")
        self.write("sales/order/placed/v3.0.json")
        self.assertOneError("v2")

    def test_major_must_start_at_one(self):
        self.write("sales/order/placed/v2.0.json")
        self.assertOneError("v1")


if __name__ == "__main__":
    unittest.main()
