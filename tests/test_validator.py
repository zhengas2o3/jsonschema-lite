"""Tests for the jsonschema-lite validation engine."""

import unittest

from jsonschemalite import is_valid, validate


def keywords(instance, schema):
    return {error.keyword for error in validate(instance, schema)}


def paths(instance, schema):
    return {error.path for error in validate(instance, schema)}


class TestTypeKeyword(unittest.TestCase):
    def test_string_accepts(self):
        self.assertTrue(is_valid("hello", {"type": "string"}))

    def test_string_rejects_number(self):
        self.assertEqual(keywords(1, {"type": "string"}), {"type"})

    def test_integer_rejects_float(self):
        self.assertFalse(is_valid(1.5, {"type": "integer"}))

    def test_integer_accepts_integral_float(self):
        self.assertTrue(is_valid(2.0, {"type": "integer"}))

    def test_boolean_is_not_number(self):
        self.assertFalse(is_valid(True, {"type": "number"}))
        self.assertFalse(is_valid(True, {"type": "integer"}))

    def test_null(self):
        self.assertTrue(is_valid(None, {"type": "null"}))
        self.assertFalse(is_valid(0, {"type": "null"}))

    def test_type_array(self):
        self.assertTrue(is_valid("x", {"type": ["string", "null"]}))
        self.assertTrue(is_valid(None, {"type": ["string", "null"]}))
        self.assertFalse(is_valid(3, {"type": ["string", "null"]}))

    def test_object_and_array(self):
        self.assertTrue(is_valid({}, {"type": "object"}))
        self.assertTrue(is_valid([], {"type": "array"}))
        self.assertFalse(is_valid([], {"type": "object"}))


class TestStringKeywords(unittest.TestCase):
    def test_min_length(self):
        self.assertFalse(is_valid("a", {"type": "string", "minLength": 2}))
        self.assertTrue(is_valid("ab", {"type": "string", "minLength": 2}))

    def test_max_length(self):
        self.assertFalse(is_valid("abc", {"type": "string", "maxLength": 2}))
        self.assertTrue(is_valid("ab", {"type": "string", "maxLength": 2}))

    def test_length_counts_code_points(self):
        self.assertTrue(is_valid("héllo", {"type": "string", "maxLength": 5}))
        self.assertFalse(is_valid("héllo", {"type": "string", "maxLength": 4}))

    def test_pattern_unanchored(self):
        self.assertTrue(is_valid("xxbyy", {"pattern": "b"}))

    def test_pattern_anchored(self):
        self.assertTrue(is_valid("aaa", {"pattern": "^a+$"}))
        self.assertFalse(is_valid("aab", {"pattern": "^a+$"}))

    def test_invalid_pattern_is_error_not_crash(self):
        errors = validate("x", {"pattern": "([invalid"})
        self.assertEqual(keywords("x", {"pattern": "([invalid"}), {"pattern"})


class TestNumberKeywords(unittest.TestCase):
    def test_minimum_maximum(self):
        self.assertFalse(is_valid(1, {"minimum": 2}))
        self.assertTrue(is_valid(2, {"minimum": 2}))
        self.assertFalse(is_valid(5, {"maximum": 4}))

    def test_exclusive_bounds(self):
        self.assertFalse(is_valid(2, {"exclusiveMinimum": 2}))
        self.assertTrue(is_valid(2.1, {"exclusiveMinimum": 2}))
        self.assertFalse(is_valid(4, {"exclusiveMaximum": 4}))

    def test_multiple_of_int(self):
        self.assertTrue(is_valid(10, {"multipleOf": 5}))
        self.assertFalse(is_valid(11, {"multipleOf": 5}))

    def test_multiple_of_float_trap(self):
        # 0.3 / 0.1 is 2.999... in binary floating point; must still pass.
        self.assertTrue(is_valid(0.3, {"type": "number", "multipleOf": 0.1}))
        self.assertTrue(is_valid(0.6, {"multipleOf": 0.2}))
        self.assertFalse(is_valid(0.35, {"multipleOf": 0.1}))

    def test_multiple_of_decimal(self):
        self.assertTrue(is_valid(1.5, {"multipleOf": 0.5}))
        self.assertFalse(is_valid(1.6, {"multipleOf": 0.5}))


class TestObjectKeywords(unittest.TestCase):
    def test_required_missing(self):
        schema = {"properties": {"name": {"type": "string"}},
                  "required": ["name"]}
        self.assertFalse(is_valid({}, schema))
        self.assertEqual(paths({}, schema), {"/name"})
        self.assertEqual(keywords({}, schema), {"required"})

    def test_required_wrong_type(self):
        schema = {"properties": {"name": {"type": "string"}},
                  "required": ["name"]}
        self.assertFalse(is_valid({"name": 1}, schema))
        self.assertEqual(paths({"name": 1}, schema), {"/name"})

    def test_required_present_and_valid(self):
        schema = {"properties": {"name": {"type": "string"}},
                  "required": ["name"]}
        self.assertTrue(is_valid({"name": "Ada"}, schema))

    def test_additional_properties_false(self):
        schema = {"properties": {"a": {}}, "additionalProperties": False}
        self.assertFalse(is_valid({"a": 1, "b": 2}, schema))
        self.assertEqual(paths({"a": 1, "b": 2}, schema), {"/b"})
        self.assertTrue(is_valid({"a": 1}, schema))

    def test_additional_properties_schema(self):
        schema = {"properties": {"a": {}},
                  "additionalProperties": {"type": "integer"}}
        self.assertTrue(is_valid({"a": 1, "b": 2}, schema))
        self.assertFalse(is_valid({"a": 1, "b": "x"}, schema))

    def test_min_max_properties(self):
        self.assertFalse(is_valid({"a": 1}, {"minProperties": 2}))
        self.assertFalse(is_valid({"a": 1, "b": 2}, {"maxProperties": 1}))
        self.assertTrue(is_valid({"a": 1, "b": 2}, {"minProperties": 2,
                                                    "maxProperties": 2}))

    def test_property_names(self):
        schema = {"propertyNames": {"maxLength": 2}}
        self.assertTrue(is_valid({"ab": 1}, schema))
        self.assertFalse(is_valid({"abc": 1}, schema))

    def test_nested_error_path(self):
        schema = {"properties": {"address": {"properties": {"zip": {
            "type": "string"}}, "required": ["zip"]}}}
        self.assertEqual(paths({"address": {}}, schema), {"/address/zip"})


class TestArrayKeywords(unittest.TestCase):
    def test_items(self):
        self.assertTrue(is_valid([1, 2], {"items": {"type": "integer"}}))
        self.assertFalse(is_valid([1, "x"], {"items": {"type": "integer"}}))
        self.assertEqual(paths([1, "x"], {"items": {"type": "integer"}}),
                         {"/1"})

    def test_prefix_items(self):
        schema = {"prefixItems": [{"type": "string"}, {"type": "integer"}]}
        self.assertTrue(is_valid(["a", 1, 9.5], schema))
        self.assertFalse(is_valid([1, "a"], schema))

    def test_min_max_items(self):
        self.assertFalse(is_valid([1], {"minItems": 2}))
        self.assertFalse(is_valid([1, 2, 3], {"maxItems": 2}))

    def test_unique_items(self):
        self.assertFalse(is_valid([1, 1], {"uniqueItems": True}))
        self.assertTrue(is_valid([1, 2], {"uniqueItems": True}))
        self.assertFalse(is_valid([{"a": 1}, {"a": 1}],
                                 {"uniqueItems": True}))

    def test_contains(self):
        schema = {"contains": {"type": "string"}}
        self.assertTrue(is_valid([1, "x"], schema))
        self.assertFalse(is_valid([1, 2], schema))
        self.assertEqual(keywords([1, 2], schema), {"contains"})

    def test_min_max_contains(self):
        schema = {"contains": {"type": "integer"}, "minContains": 2}
        self.assertFalse(is_valid([1, "x"], schema))
        self.assertTrue(is_valid([1, 2, "x"], schema))
        schema2 = {"contains": {"type": "integer"}, "maxContains": 1}
        self.assertFalse(is_valid([1, 2], schema2))


class TestGenericKeywords(unittest.TestCase):
    def test_enum(self):
        self.assertTrue(is_valid("b", {"enum": ["a", "b"]}))
        self.assertFalse(is_valid("c", {"enum": ["a", "b"]}))
        self.assertTrue(is_valid(1, {"enum": [1, "a"]}))
        self.assertTrue(is_valid(1.0, {"enum": [1]}))  # 1 == 1.0 in JSON

    def test_const(self):
        self.assertTrue(is_valid({"a": 1}, {"const": {"a": 1}}))
        self.assertFalse(is_valid({"a": 2}, {"const": {"a": 1}}))

    def test_all_of(self):
        schema = {"allOf": [{"type": "number"}, {"minimum": 5}]}
        self.assertTrue(is_valid(7, schema))
        self.assertFalse(is_valid(3, schema))
        self.assertFalse(is_valid("x", schema))

    def test_any_of(self):
        schema = {"anyOf": [{"type": "string"}, {"type": "number"}]}
        self.assertTrue(is_valid("x", schema))
        self.assertTrue(is_valid(3, schema))
        self.assertFalse(is_valid(True, schema))

    def test_one_of(self):
        schema = {"oneOf": [{"type": "number", "multipleOf": 5},
                            {"type": "number", "multipleOf": 3}]}
        self.assertFalse(is_valid(15, schema))  # matches both
        self.assertTrue(is_valid(10, schema))
        self.assertFalse(is_valid(7, schema))   # matches neither

    def test_not(self):
        self.assertTrue(is_valid(3, {"not": {"type": "string"}}))
        self.assertFalse(is_valid("x", {"not": {"type": "string"}}))

    def test_if_then_else(self):
        schema = {"if": {"properties": {"kind": {"const": "a"}},
                         "required": ["kind"]},
                  "then": {"required": ["x"]},
                  "else": {"required": ["y"]}}
        self.assertTrue(is_valid({"kind": "a", "x": 1}, schema))
        self.assertFalse(is_valid({"kind": "a"}, schema))
        self.assertTrue(is_valid({"kind": "b", "y": 1}, schema))
        self.assertFalse(is_valid({"kind": "b"}, schema))


class TestRef(unittest.TestCase):
    def test_ref_to_defs(self):
        schema = {"$defs": {"positive": {"type": "number",
                                         "exclusiveMinimum": 0}},
                  "properties": {"n": {"$ref": "#/$defs/positive"}}}
        self.assertTrue(is_valid({"n": 5}, schema))
        self.assertFalse(is_valid({"n": -1}, schema))
        self.assertEqual(paths({"n": -1}, schema), {"/n"})

    def test_ref_to_definitions(self):
        schema = {"definitions": {"name": {"type": "string", "minLength": 2}},
                  "properties": {"n": {"$ref": "#/definitions/name"}}}
        self.assertTrue(is_valid({"n": "ab"}, schema))
        self.assertFalse(is_valid({"n": "a"}, schema))

    def test_ref_to_property(self):
        schema = {"properties": {"a": {"type": "integer"},
                                 "b": {"$ref": "#/properties/a"}}}
        self.assertTrue(is_valid({"a": 1, "b": 2}, schema))
        self.assertFalse(is_valid({"a": 1, "b": "x"}, schema))

    def test_unknown_ref_is_error(self):
        errors = validate({"n": 1}, {"$ref": "#/$defs/missing"})
        self.assertEqual(keywords({"n": 1}, {"$ref": "#/$defs/missing"}),
                         {"$ref"})

    def test_ref_cycle_reported(self):
        schema = {"$defs": {"loop": {"$ref": "#/$defs/loop"}},
                  "$ref": "#/$defs/loop"}
        errors = validate(1, schema)
        self.assertTrue(errors)
        self.assertIn("$ref", keywords(1, schema))

    def test_recursive_schema_terminates(self):
        # A linked-list style recursive schema: valid at every depth.
        schema = {"$defs": {"node": {"type": "object",
                                     "properties": {
                                         "value": {"type": "integer"},
                                         "next": {"$ref": "#/$defs/node"}},
                                     "required": ["value"]}},
                  "$ref": "#/$defs/node"}
        self.assertTrue(is_valid(
            {"value": 1, "next": {"value": 2, "next": {"value": 3}}}, schema))
        self.assertFalse(is_valid(
            {"value": 1, "next": {"value": "oops"}}, schema))


class TestErrorCollection(unittest.TestCase):
    def test_errors_collected_not_fail_fast(self):
        schema = {"properties": {"a": {"type": "string"},
                                 "b": {"type": "integer"}},
                  "required": ["c"]}
        errors = validate({"a": 1, "b": "x"}, schema)
        self.assertGreaterEqual(len(errors), 3)

    def test_error_shape(self):
        errors = validate("a", {"type": "string", "minLength": 2})
        self.assertEqual(len(errors), 1)
        error = errors[0]
        self.assertEqual(error.path, "")
        self.assertEqual(error.keyword, "minLength")
        self.assertIn("too short", error.message)
        self.assertEqual(error.to_dict(), {
            "path": "", "keyword": "minLength",
            "message": error.message})

    def test_boolean_schema(self):
        self.assertTrue(is_valid(1, True))
        self.assertFalse(is_valid(1, False))

    def test_annotations_ignored(self):
        schema = {"type": "string", "title": "Name",
                  "description": "A name", "default": "x",
                  "examples": ["Ada"]}
        self.assertTrue(is_valid("Ada", schema))

    def test_empty_schema_accepts_anything(self):
        self.assertTrue(is_valid(None, {}))
        self.assertTrue(is_valid({"a": [1, 2]}, {}))


if __name__ == "__main__":
    unittest.main()
