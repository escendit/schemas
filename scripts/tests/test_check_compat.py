import copy
import unittest

from helpers import TreeMixin, schema

import check_compat

V10 = "sales/order/placed/v1.0.json"
V11 = "sales/order/placed/v1.1.json"
V12 = "sales/order/placed/v1.2.json"


def base():
    return {
        "type": "object",
        "title": "Order",
        "properties": {
            "id": {"type": "string"},
            "customer": {
                "type": "object",
                "properties": {"name": {"type": "string"}},
                "required": ["name"],
            },
            "lines": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {"sku": {"type": "string"}},
                    "required": ["sku"],
                },
            },
        },
        "required": ["id"],
    }


class DiffTest(unittest.TestCase):
    def diff(self, mutate):
        old = base()
        new = copy.deepcopy(old)
        mutate(new)
        return check_compat.diff(old, new)

    def test_identical_schemas_are_compatible(self):
        self.assertEqual(self.diff(lambda s: None), [])

    def test_annotation_changes_are_ignored(self):
        def mutate(s):
            s["title"] = "Renamed"
            s["description"] = "New docs"
            s["$id"] = "https://example.com/other"
            s["$comment"] = "note"
            s["examples"] = [{"id": "x"}]
            s["properties"]["id"]["deprecated"] = True

        self.assertEqual(self.diff(mutate), [])

    def test_adding_optional_top_level_property_is_compatible(self):
        self.assertEqual(
            self.diff(lambda s: s["properties"].update(note={"type": "string"})), []
        )

    def test_adding_optional_nested_property_is_compatible(self):
        def mutate(s):
            s["properties"]["customer"]["properties"]["email"] = {"type": "string"}

        self.assertEqual(self.diff(mutate), [])

    def test_adding_optional_property_in_array_items_is_compatible(self):
        def mutate(s):
            s["properties"]["lines"]["items"]["properties"]["qty"] = {"type": "integer"}

        self.assertEqual(self.diff(mutate), [])

    def test_adding_property_covered_by_additional_properties_is_incompatible(self):
        old = {"type": "object", "additionalProperties": {"type": "string"}}
        new = dict(old, properties={"note": {"type": "integer"}})
        errors = check_compat.diff(old, new)
        self.assertEqual(len(errors), 1)
        self.assertIn("/properties/note", errors[0])
        self.assertIn("additionalProperties", errors[0])

    def test_adding_property_matching_pattern_properties_is_incompatible(self):
        old = {"type": "object", "patternProperties": {"^x-": {"type": "string"}}}
        new = dict(old, properties={"x-note": {"type": "string"}, "other": {}})
        errors = check_compat.diff(old, new)
        self.assertEqual(len(errors), 1)
        self.assertIn("/properties/x-note", errors[0])

    def test_adding_property_next_to_open_additional_properties_is_compatible(self):
        old = {"type": "object", "additionalProperties": True}
        new = dict(old, properties={"note": {"type": "string"}})
        self.assertEqual(check_compat.diff(old, new), [])

    def test_adding_required_property_is_incompatible(self):
        def mutate(s):
            s["properties"]["note"] = {"type": "string"}
            s["required"].append("note")

        errors = self.diff(mutate)
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("/required", errors[0])

    def test_making_existing_property_required_is_incompatible(self):
        def mutate(s):
            s["properties"]["customer"]["required"] = []

        errors = self.diff(mutate)
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("/properties/customer/required", errors[0])

    def test_removing_property_is_incompatible(self):
        errors = self.diff(lambda s: s["properties"].pop("customer"))
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("/properties/customer", errors[0])
        self.assertIn("removed", errors[0])

    def test_changing_type_is_incompatible(self):
        def mutate(s):
            s["properties"]["id"]["type"] = "integer"

        errors = self.diff(mutate)
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("/properties/id/type", errors[0])

    def test_loosening_is_still_incompatible(self):
        def mutate(s):
            s["properties"]["id"]["type"] = ["string", "integer"]

        self.assertEqual(len(self.diff(mutate)), 1)

    def test_adding_constraint_keyword_is_incompatible(self):
        def mutate(s):
            s["properties"]["id"]["minLength"] = 1

        errors = self.diff(mutate)
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("/properties/id/minLength", errors[0])

    def test_removing_constraint_keyword_is_incompatible(self):
        old = base()
        old["properties"]["id"]["minLength"] = 1
        errors = check_compat.diff(old, base())
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("/properties/id/minLength", errors[0])

    def test_changes_under_not_are_compared_exactly(self):
        old = base()
        old["not"] = {"properties": {"a": {"type": "string"}}}
        new = copy.deepcopy(old)
        new["not"]["properties"]["b"] = {"type": "string"}
        errors = check_compat.diff(old, new)
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("/not", errors[0])

    def test_defs_may_gain_optional_properties(self):
        old = base()
        old["$defs"] = {"money": {"type": "object", "properties": {"amount": {"type": "number"}}}}
        new = copy.deepcopy(old)
        new["$defs"]["money"]["properties"]["currency"] = {"type": "string"}
        self.assertEqual(check_compat.diff(old, new), [])

    def test_removing_def_is_incompatible(self):
        old = base()
        old["$defs"] = {"money": {"type": "number"}}
        errors = check_compat.diff(old, base())
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("/$defs", errors[0])

    def test_property_names_are_escaped_in_pointers(self):
        old = {"properties": {"a/b": {"type": "string"}}}
        new = {"properties": {"a/b": {"type": "number"}}}
        self.assertIn("/properties/a~1b/type", check_compat.diff(old, new)[0])


class CheckTreeTest(TreeMixin, unittest.TestCase):
    def test_compatible_minor_chain_passes(self):
        self.write(V10, schema(V10))
        self.write(V11, schema(V11, properties={"id": {"type": "string"}, "x": {"type": "string"}}))
        self.assertEqual(check_compat.check(self.root), [])

    def test_each_minor_is_compared_with_its_predecessor(self):
        self.write(V10, schema(V10))
        self.write(V11, schema(V11, properties={"id": {"type": "string"}, "x": {"type": "string"}}))
        self.write(V12, schema(V12, properties={"id": {"type": "string"}}))
        errors = check_compat.check(self.root)
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("public/" + V12, errors[0])
        self.assertIn("/properties/x", errors[0])

    def test_new_major_may_break(self):
        v2 = "sales/order/placed/v2.0.json"
        self.write(V10, schema(V10))
        self.write(v2, schema(v2, properties={"other": {"type": "integer"}}, required=["other"]))
        self.assertEqual(check_compat.check(self.root), [])


class PersonalDataMarkerDiffTest(unittest.TestCase):
    """Adding, removing or changing `x-personal-data` changes what a value means,
    so it needs a new major version."""

    def marked(self, value):
        prop = {"type": "string", "format": "uuid"}
        if value is not None:
            prop["x-personal-data"] = value
        return {"type": "object", "properties": {"email": prop}}

    def test_adding_the_marker_in_a_minor_is_rejected(self):
        errors = check_compat.diff(self.marked(None), self.marked("reference"))
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("/properties/email/x-personal-data added", errors[0])

    def test_removing_the_marker_in_a_minor_is_rejected(self):
        errors = check_compat.diff(self.marked("reference"), self.marked(None))
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("/properties/email/x-personal-data removed", errors[0])

    def test_changing_the_marker_in_a_minor_is_rejected(self):
        errors = check_compat.diff(self.marked("reference"), self.marked("encrypted"))
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("/properties/email/x-personal-data changed", errors[0])


if __name__ == "__main__":
    unittest.main()
