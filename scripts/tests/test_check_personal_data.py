import unittest

from helpers import TreeMixin, schema

import check_personal_data

REL = "sales/order/placed/v1.0.json"
NAMES = ["email", "*email", "name", "firstname", "*address", "birthdate"]


def with_properties(properties, **extra):
    return schema(REL, properties=properties, **extra)


class MatchesTest(unittest.TestCase):
    def setUp(self):
        self.patterns = check_personal_data.parse_names(NAMES)

    def test_exact_term_matches_only_the_whole_name(self):
        self.assertTrue(check_personal_data.matches("name", self.patterns))
        self.assertFalse(check_personal_data.matches("productName", self.patterns))

    def test_suffix_term_matches_the_end_of_a_name(self):
        self.assertTrue(check_personal_data.matches("customerEmail", self.patterns))
        self.assertTrue(check_personal_data.matches("billingAddress", self.patterns))

    def test_matching_ignores_case_and_separators(self):
        self.assertTrue(check_personal_data.matches("first_name", self.patterns))
        self.assertTrue(check_personal_data.matches("Birth-Date", self.patterns))

    def test_unrelated_name_does_not_match(self):
        self.assertFalse(check_personal_data.matches("customerId", self.patterns))


class ParseNamesTest(unittest.TestCase):
    def test_comments_and_blank_lines_are_ignored(self):
        patterns = check_personal_data.parse_names(["# comment", "", "  email  "])
        self.assertEqual(patterns, [("exact", "email")])

    def test_terms_are_normalised(self):
        patterns = check_personal_data.parse_names(["*IP_Address"])
        self.assertEqual(patterns, [("suffix", "ipaddress")])


class CheckTest(TreeMixin, unittest.TestCase):
    def errors(self):
        return check_personal_data.check(self.root, check_personal_data.parse_names(NAMES))

    def assertOneError(self, *fragments):
        errors = self.errors()
        self.assertEqual(len(errors), 1, errors)
        for fragment in fragments:
            self.assertIn(fragment, errors[0])

    def test_schema_without_suspicious_names_has_no_errors(self):
        self.write(REL, with_properties({"customerId": {"type": "string"}}))
        self.assertEqual(self.errors(), [])

    def test_empty_tree_has_no_errors(self):
        self.assertEqual(self.errors(), [])

    def test_unmarked_suspicious_property_is_reported(self):
        self.write(REL, with_properties({"email": {"type": "string"}}))
        self.assertOneError(f"public/{REL}", "/properties/email", "x-personal-data")

    def test_marked_reference_property_passes(self):
        prop = {"type": "string", "format": "uuid", "x-personal-data": "reference"}
        self.write(REL, with_properties({"email": prop}))
        self.assertEqual(self.errors(), [])

    def test_marked_encrypted_property_passes(self):
        prop = {"$ref": "https://schemas.escendit.com/x", "x-personal-data": "encrypted"}
        self.write(REL, with_properties({"customerEmail": prop}))
        self.assertEqual(self.errors(), [])

    def test_nested_property_is_reported(self):
        customer = {"type": "object", "properties": {"firstName": {"type": "string"}}}
        self.write(REL, with_properties({"customer": customer}))
        self.assertOneError("/properties/customer/properties/firstName")

    def test_property_in_array_items_is_reported(self):
        items = {"type": "object", "properties": {"email": {"type": "string"}}}
        self.write(REL, with_properties({"contacts": {"type": "array", "items": items}}))
        self.assertOneError("/properties/contacts/items/properties/email")

    def test_property_in_defs_is_reported(self):
        defs = {"party": {"type": "object", "properties": {"shippingAddress": {"type": "string"}}}}
        self.write(REL, with_properties({}, **{"$defs": defs}))
        self.assertOneError("/$defs/party/properties/shippingAddress")

    def test_property_in_composition_is_reported(self):
        branch = {"properties": {"birthDate": {"type": "string"}}}
        self.write(REL, with_properties({}, anyOf=[{}, branch]))
        self.assertOneError("/anyOf/1/properties/birthDate")

    def test_examples_are_not_treated_as_schemas(self):
        self.write(REL, with_properties({}, examples=[{"properties": {"email": "a@example.com"}}]))
        self.assertEqual(self.errors(), [])

    def test_def_named_like_a_keyword_is_still_a_schema(self):
        defs = {"properties": {"type": "object", "properties": {"email": {"type": "string"}}}}
        self.write(REL, with_properties({}, **{"$defs": defs}))
        self.assertOneError("/$defs/properties/properties/email")

    def test_property_named_properties_is_walked_as_a_schema(self):
        inner = {"type": "object", "properties": {"email": {"type": "string"}}}
        self.write(REL, with_properties({"properties": inner}))
        self.assertOneError("/properties/properties/properties/email")

    def test_pointer_tokens_are_escaped(self):
        self.write(REL, with_properties({"a/email": {"type": "string"}}))
        self.assertOneError("/properties/a~1email")

    def test_every_finding_is_reported(self):
        self.write(REL, with_properties({"email": {}, "name": {}}))
        self.assertEqual(len(self.errors()), 2)

    def test_files_outside_the_layout_are_ignored(self):
        self.write("sales/order/README.md", raw="email")
        self.assertEqual(self.errors(), [])

    def test_invalid_json_is_reported(self):
        self.write(REL, raw="{not json")
        self.assertOneError("invalid JSON")


class NamesFileTest(unittest.TestCase):
    def test_shipped_names_file_parses_and_covers_the_documented_examples(self):
        patterns = check_personal_data.load_names(check_personal_data.NAMES_FILE)
        for name in ["email", "phone", "name", "address", "birthDate", "ipAddress"]:
            with self.subTest(name=name):
                self.assertTrue(check_personal_data.matches(name, patterns))


class ParseAllowlistTest(unittest.TestCase):
    def parse(self, *lines):
        return check_personal_data.parse_allowlist(lines)

    def test_entry_with_reason_is_parsed(self):
        entries, errors = self.parse(f"{REL}#/properties/displayName -- a product name")
        self.assertEqual(entries, {f"{REL}#/properties/displayName"})
        self.assertEqual(errors, [])

    def test_comments_and_blank_lines_are_ignored(self):
        entries, errors = self.parse("# comment", "", "   ")
        self.assertEqual((entries, errors), (set(), []))

    def test_entry_without_reason_is_rejected(self):
        entries, errors = self.parse(f"{REL}#/properties/displayName")
        self.assertEqual(entries, set())
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("line 1", errors[0])
        self.assertIn("reason", errors[0])

    def test_entry_with_blank_reason_is_rejected(self):
        _, errors = self.parse(f"{REL}#/properties/displayName --   ")
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("reason", errors[0])

    def test_entry_without_pointer_is_rejected(self):
        _, errors = self.parse(f"{REL} -- whole schema")
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("line 1", errors[0])

    def test_entry_outside_the_layout_is_rejected(self):
        _, errors = self.parse("sales/order/placed.json#/properties/name -- reason")
        self.assertEqual(len(errors), 1, errors)

    def test_duplicate_entry_is_rejected(self):
        line = f"{REL}#/properties/name -- reason"
        _, errors = self.parse(line, line)
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("line 2", errors[0])
        self.assertIn("duplicate", errors[0])


class AllowlistCheckTest(TreeMixin, unittest.TestCase):
    def errors(self, *entries):
        return check_personal_data.check(
            self.root, check_personal_data.parse_names(NAMES), allowed=set(entries)
        )

    def test_allowlisted_property_passes(self):
        self.write(REL, with_properties({"name": {"type": "string"}}))
        self.assertEqual(self.errors(f"{REL}#/properties/name"), [])

    def test_allowlist_entry_covers_only_its_own_pointer(self):
        self.write(REL, with_properties({"name": {}, "email": {}}))
        errors = self.errors(f"{REL}#/properties/name")
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("/properties/email", errors[0])

    def test_allowlist_entry_covers_only_its_own_version(self):
        v11 = "sales/order/placed/v1.1.json"
        self.write(REL, with_properties({"name": {}}))
        self.write(v11, schema(v11, properties={"name": {}}))
        errors = self.errors(f"{REL}#/properties/name")
        self.assertEqual(len(errors), 1, errors)
        self.assertIn(f"public/{v11}", errors[0])

    def test_entry_for_a_missing_property_is_stale(self):
        self.write(REL, with_properties({"customerId": {}}))
        errors = self.errors(f"{REL}#/properties/name")
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("stale", errors[0])
        self.assertIn(f"{REL}#/properties/name", errors[0])

    def test_entry_for_a_marked_property_is_stale(self):
        prop = {"type": "string", "format": "uuid", "x-personal-data": "reference"}
        self.write(REL, with_properties({"name": prop}))
        errors = self.errors(f"{REL}#/properties/name")
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("stale", errors[0])

    def test_entry_for_a_missing_schema_is_stale(self):
        errors = self.errors(f"{REL}#/properties/name")
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("stale", errors[0])


class AllowlistFileTest(unittest.TestCase):
    def test_shipped_allowlist_parses_without_errors(self):
        with open(check_personal_data.ALLOWLIST_FILE, encoding="utf-8") as fh:
            _, errors = check_personal_data.parse_allowlist(fh)
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
