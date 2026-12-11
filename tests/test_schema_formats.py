"""Tests for format checkers and schema structural checking."""

import unittest

from jsonschemalite.formats import check_format
from jsonschemalite.schema import check_schema, resolve_ref


class TestFormats(unittest.TestCase):
    def test_email(self):
        self.assertTrue(check_format("email", "ada@example.com"))
        self.assertFalse(check_format("email", "not-an-email"))
        self.assertFalse(check_format("email", "a@b"))

    def test_uri(self):
        self.assertTrue(check_format("uri", "https://example.com/x?q=1"))
        self.assertFalse(check_format("uri", "not a uri"))

    def test_date(self):
        self.assertTrue(check_format("date", "2026-12-11"))
        self.assertFalse(check_format("date", "2026-13-01"))
        self.assertFalse(check_format("date", "2026-02-30"))
        self.assertTrue(check_format("date", "2024-02-29"))  # leap year

    def test_date_time(self):
        self.assertTrue(check_format("date-time", "2026-12-11T10:52:46Z"))
        self.assertTrue(check_format("date-time", "2026-12-11 10:52:46+08:00"))
        self.assertFalse(check_format("date-time", "2026-12-11"))
        self.assertFalse(check_format("date-time", "2026-12-11T25:00:00Z"))

    def test_ipv4(self):
        self.assertTrue(check_format("ipv4", "192.168.0.1"))
        self.assertFalse(check_format("ipv4", "256.1.1.1"))
        self.assertFalse(check_format("ipv4", "1.2.3"))

    def test_unknown_format_ignored(self):
        self.assertTrue(check_format("uuid", "anything-goes"))
        self.assertTrue(check_format("totally-made-up", "x"))

    def test_format_in_validation(self):
        from jsonschemalite import is_valid
        self.assertFalse(is_valid("bad", {"format": "email"}))
        self.assertTrue(is_valid("a@b.co", {"format": "email"}))
        self.assertTrue(is_valid("x", {"format": "unknown-format"}))


class TestResolveRef(unittest.TestCase):
    def test_resolve_defs(self):
        root = {"$defs": {"x": {"type": "string"}}}
        target, error = resolve_ref("#/$defs/x", root)
        self.assertIsNone(error)
        self.assertEqual(target, {"type": "string"})

    def test_resolve_missing(self):
        _, error = resolve_ref("#/$defs/nope", {"$defs": {}})
        self.assertIsNotNone(error)

    def test_resolve_external_rejected(self):
        _, error = resolve_ref("other.json#/x", {})
        self.assertIsNotNone(error)

    def test_resolve_escaped_pointer(self):
        root = {"a/b": {"type": "integer"}}
        target, error = resolve_ref("#/a~1b", root)
        self.assertIsNone(error)
        self.assertEqual(target, {"type": "integer"})


class TestCheckSchema(unittest.TestCase):
    def test_valid_schema(self):
        schema = {"type": "object",
                  "properties": {"n": {"type": "integer", "minimum": 0}},
                  "required": ["n"]}
        self.assertEqual(check_schema(schema), [])

    def test_unknown_type(self):
        problems = check_schema({"type": "str"})
        self.assertEqual(len(problems), 1)
        self.assertIn("str", problems[0].message)

    def test_required_not_strings(self):
        self.assertTrue(check_schema({"required": "name"}))
        self.assertTrue(check_schema({"required": [1, 2]}))

    def test_properties_not_object(self):
        self.assertTrue(check_schema({"properties": []}))

    def test_negative_min_length(self):
        self.assertTrue(check_schema({"minLength": -1}))

    def test_empty_enum(self):
        self.assertTrue(check_schema({"enum": []}))

    def test_invalid_pattern(self):
        problems = check_schema({"pattern": "([bad"})
        self.assertEqual(len(problems), 1)
        self.assertIn("regex", problems[0].message)

    def test_unresolvable_ref(self):
        self.assertTrue(check_schema({"$ref": "#/$defs/missing"}))

    def test_resolvable_ref(self):
        schema = {"$defs": {"x": {"type": "string"}},
                  "$ref": "#/$defs/x"}
        self.assertEqual(check_schema(schema), [])

    def test_multiple_of_zero(self):
        self.assertTrue(check_schema({"multipleOf": 0}))

    def test_min_exceeds_max(self):
        self.assertTrue(check_schema({"minLength": 5, "maxLength": 2}))

    def test_boolean_schema_ok(self):
        self.assertEqual(check_schema(True), [])
        self.assertEqual(check_schema(False), [])

    def test_nested_problem_path(self):
        problems = check_schema({"properties": {"a": {"type": "nope"}}})
        self.assertEqual(len(problems), 1)
        self.assertIn("/properties/a/type", problems[0].path)

    def test_non_schema_value(self):
        self.assertTrue(check_schema("not a schema"))


if __name__ == "__main__":
    unittest.main()
