"""Validation engine for jsonschema-lite.

A small, dependency-free subset of JSON Schema (draft 2020-12 style
keywords). :func:`validate` returns a list of :class:`ValidationError`
objects; errors are collected rather than failing fast where sensible.
"""

from __future__ import annotations

import re
from fractions import Fraction
from typing import Any, Dict, List, Optional, Set, Tuple

from .formats import check_format
from .schema import resolve_ref

__all__ = ["ValidationError", "validate", "is_valid"]

_TYPE_CHECKS = {
    "string": lambda v: isinstance(v, str),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "integer": lambda v: (isinstance(v, int) and not isinstance(v, bool))
                         or (isinstance(v, float) and v.is_integer()),
    "boolean": lambda v: isinstance(v, bool),
    "object": lambda v: isinstance(v, dict),
    "array": lambda v: isinstance(v, list),
    "null": lambda v: v is None,
}


class ValidationError:
    """One validation failure: JSON-pointer path, keyword, message."""

    def __init__(self, path: str, keyword: str, message: str) -> None:
        self.path = path
        self.keyword = keyword
        self.message = message

    def __str__(self) -> str:
        location = self.path if self.path else "/"
        return f"{location}: {self.keyword} — {self.message}"

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return (f"ValidationError(path={self.path!r}, "
                f"keyword={self.keyword!r}, message={self.message!r})")

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, ValidationError):
            return NotImplemented
        return (self.path, self.keyword, self.message) == (
            other.path, other.keyword, other.message)

    def to_dict(self) -> Dict[str, str]:
        return {"path": self.path, "keyword": self.keyword,
                "message": self.message}


def _pointer_join(base: str, token: Any) -> str:
    token = str(token).replace("~", "~0").replace("/", "~1")
    return f"{base}/{token}"


def _type_name(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, str):
        return "string"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, dict):
        return "object"
    if isinstance(value, list):
        return "array"
    return type(value).__name__


def _values_equal(a: Any, b: Any) -> bool:
    """JSON equality: ``1`` equals ``1.0``; dicts/lists compare deeply."""
    if isinstance(a, bool) or isinstance(b, bool):
        return type(a) is type(b) and a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a == b
    if isinstance(a, dict) and isinstance(b, dict):
        return (a.keys() == b.keys()
                and all(_values_equal(a[k], b[k]) for k in a))
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(
            _values_equal(x, y) for x, y in zip(a, b))
    return a == b and type(a) is type(b)


def _to_fraction(value: Any) -> Fraction:
    """Exact Fraction for a JSON number, via its decimal spelling.

    ``Fraction(str(0.3))`` is exactly 3/10, so ``0.3 multipleOf 0.1``
    passes, unlike binary-float arithmetic.
    """
    if isinstance(value, int):
        return Fraction(value)
    return Fraction(str(value))


class _Validator:
    def __init__(self, root_schema: Any) -> None:
        self.root = root_schema
        # (id(schema node), instance path) pairs currently being validated.
        # Re-entering the same pair means a $ref cycle.
        self._active: Set[Tuple[int, str]] = set()

    def validate(self, instance: Any, schema: Any,
                 path: str = "") -> List[ValidationError]:
        if isinstance(schema, bool):
            if schema:
                return []
            return [ValidationError(path, "falseSchema",
                                    "instance is not allowed here")]
        if not isinstance(schema, dict):
            return [ValidationError(path, "schema",
                                    "schema must be an object or boolean")]

        errors: List[ValidationError] = []

        # $ref: resolve and validate against the target, plus any
        # sibling keywords (2020-12 semantics).
        if "$ref" in schema:
            target, error = resolve_ref(schema["$ref"], self.root)
            if error is not None:
                errors.append(ValidationError(
                    path, "$ref",
                    f"unresolvable $ref {schema['$ref']!r}: {error}"))
            else:
                key = (id(target), path)
                if key in self._active:
                    errors.append(ValidationError(
                        path, "$ref",
                        f"$ref cycle detected at {schema['$ref']!r}"))
                else:
                    self._active.add(key)
                    try:
                        errors.extend(self.validate(instance, target, path))
                    finally:
                        self._active.discard(key)
            # fall through: sibling keywords still apply

        # --- generic keywords -------------------------------------------
        if "const" in schema and not _values_equal(instance, schema["const"]):
            errors.append(ValidationError(
                path, "const",
                f"value must be equal to {schema['const']!r}"))
        if "enum" in schema:
            if not any(_values_equal(instance, choice)
                       for choice in schema["enum"]):
                errors.append(ValidationError(
                    path, "enum",
                    "value must be one of the enumerated values"))

        # --- type --------------------------------------------------------
        if "type" in schema:
            types = schema["type"]
            types = types if isinstance(types, list) else [types]
            if not any(_TYPE_CHECKS.get(t, lambda v: False)(instance)
                       for t in types):
                expected = " or ".join(types)
                errors.append(ValidationError(
                    path, "type",
                    f"expected {expected}, got {_type_name(instance)}"))
                # With a wrong type, most other keywords are meaningless;
                # still evaluate combinators, then stop.
                errors.extend(self._combinators(instance, schema, path))
                errors.extend(self._conditional(instance, schema, path))
                return errors

        # --- numbers ------------------------------------------------------
        if isinstance(instance, (int, float)) and not isinstance(instance, bool):
            errors.extend(self._numbers(instance, schema, path))

        # --- strings ------------------------------------------------------
        if isinstance(instance, str):
            errors.extend(self._strings(instance, schema, path))

        # --- arrays -------------------------------------------------------
        if isinstance(instance, list):
            errors.extend(self._arrays(instance, schema, path))

        # --- objects ------------------------------------------------------
        if isinstance(instance, dict):
            errors.extend(self._objects(instance, schema, path))

        # --- combinators & conditionals -----------------------------------
        errors.extend(self._combinators(instance, schema, path))
        errors.extend(self._conditional(instance, schema, path))

        return errors

    # -- keyword groups ----------------------------------------------------

    def _numbers(self, instance: Any, schema: Dict[str, Any],
                 path: str) -> List[ValidationError]:
        errors: List[ValidationError] = []
        if "minimum" in schema and instance < schema["minimum"]:
            errors.append(ValidationError(
                path, "minimum",
                f"{instance} is less than the minimum of {schema['minimum']}"))
        if "maximum" in schema and instance > schema["maximum"]:
            errors.append(ValidationError(
                path, "maximum",
                f"{instance} is greater than the maximum of {schema['maximum']}"))
        if "exclusiveMinimum" in schema and instance <= schema["exclusiveMinimum"]:
            errors.append(ValidationError(
                path, "exclusiveMinimum",
                f"{instance} is less than or equal to the exclusive minimum "
                f"of {schema['exclusiveMinimum']}"))
        if "exclusiveMaximum" in schema and instance >= schema["exclusiveMaximum"]:
            errors.append(ValidationError(
                path, "exclusiveMaximum",
                f"{instance} is greater than or equal to the exclusive maximum "
                f"of {schema['exclusiveMaximum']}"))
        if "multipleOf" in schema:
            divisor = schema["multipleOf"]
            try:
                quotient = _to_fraction(instance) / _to_fraction(divisor)
                if quotient.denominator != 1:
                    errors.append(ValidationError(
                        path, "multipleOf",
                        f"{instance} is not a multiple of {divisor}"))
            except (ValueError, ZeroDivisionError):
                errors.append(ValidationError(
                    path, "multipleOf",
                    f"cannot check multipleOf {divisor!r}"))
        return errors

    def _strings(self, instance: str, schema: Dict[str, Any],
                 path: str) -> List[ValidationError]:
        errors: List[ValidationError] = []
        if "minLength" in schema and len(instance) < schema["minLength"]:
            errors.append(ValidationError(
                path, "minLength",
                f"string is too short ({len(instance)} characters, "
                f"minimum {schema['minLength']})"))
        if "maxLength" in schema and len(instance) > schema["maxLength"]:
            errors.append(ValidationError(
                path, "maxLength",
                f"string is too long ({len(instance)} characters, "
                f"maximum {schema['maxLength']})"))
        if "pattern" in schema:
            try:
                if not re.search(schema["pattern"], instance):
                    errors.append(ValidationError(
                        path, "pattern",
                        f"string {instance!r} does not match pattern "
                        f"{schema['pattern']!r}"))
            except re.error as exc:
                errors.append(ValidationError(
                    path, "pattern", f"invalid regex in schema: {exc}"))
        if "format" in schema and isinstance(schema["format"], str):
            if not check_format(schema["format"], instance):
                errors.append(ValidationError(
                    path, "format",
                    f"string {instance!r} is not a valid "
                    f"{schema['format']}"))
        return errors

    def _arrays(self, instance: list, schema: Dict[str, Any],
                path: str) -> List[ValidationError]:
        errors: List[ValidationError] = []
        if "minItems" in schema and len(instance) < schema["minItems"]:
            errors.append(ValidationError(
                path, "minItems",
                f"array has {len(instance)} items, minimum "
                f"{schema['minItems']}"))
        if "maxItems" in schema and len(instance) > schema["maxItems"]:
            errors.append(ValidationError(
                path, "maxItems",
                f"array has {len(instance)} items, maximum "
                f"{schema['maxItems']}"))
        if schema.get("uniqueItems"):
            seen: List[Any] = []
            for item in instance:
                if any(_values_equal(item, other) for other in seen):
                    errors.append(ValidationError(
                        path, "uniqueItems",
                        "array items must be unique"))
                    break
                seen.append(item)
        if "prefixItems" in schema:
            for i, sub_schema in enumerate(schema["prefixItems"]):
                if i < len(instance):
                    errors.extend(self.validate(
                        instance[i], sub_schema, _pointer_join(path, i)))
        if "items" in schema:
            start = len(schema.get("prefixItems", []))
            for i in range(start, len(instance)):
                errors.extend(self.validate(
                    instance[i], schema["items"], _pointer_join(path, i)))
        if "contains" in schema:
            matches = sum(
                1 for item in instance
                if not self.validate(item, schema["contains"],
                                     _pointer_join(path, 0)))
            if "minContains" in schema and matches < schema["minContains"]:
                errors.append(ValidationError(
                    path, "minContains",
                    f"array contains {matches} matching items, minimum "
                    f"{schema['minContains']}"))
            elif "maxContains" in schema and matches > schema["maxContains"]:
                errors.append(ValidationError(
                    path, "maxContains",
                    f"array contains {matches} matching items, maximum "
                    f"{schema['maxContains']}"))
            elif "minContains" not in schema and matches == 0:
                errors.append(ValidationError(
                    path, "contains",
                    "array must contain at least one item matching the schema"))
        return errors

    def _objects(self, instance: dict, schema: Dict[str, Any],
                 path: str) -> List[ValidationError]:
        errors: List[ValidationError] = []
        if "minProperties" in schema and len(instance) < schema["minProperties"]:
            errors.append(ValidationError(
                path, "minProperties",
                f"object has {len(instance)} properties, minimum "
                f"{schema['minProperties']}"))
        if "maxProperties" in schema and len(instance) > schema["maxProperties"]:
            errors.append(ValidationError(
                path, "maxProperties",
                f"object has {len(instance)} properties, maximum "
                f"{schema['maxProperties']}"))
        for name in schema.get("required", []):
            if name not in instance:
                errors.append(ValidationError(
                    _pointer_join(path, name), "required",
                    f"missing required property {name!r}"))
        properties = schema.get("properties", {})
        for name, sub_schema in properties.items():
            if name in instance:
                errors.extend(self.validate(
                    instance[name], sub_schema, _pointer_join(path, name)))
        if "propertyNames" in schema:
            for name in instance:
                errors.extend(self.validate(
                    name, schema["propertyNames"], _pointer_join(path, name)))
        if "additionalProperties" in schema:
            extra = [name for name in instance if name not in properties]
            additional = schema["additionalProperties"]
            if additional is False:
                for name in extra:
                    errors.append(ValidationError(
                        _pointer_join(path, name), "additionalProperties",
                        f"additional property {name!r} is not allowed"))
            elif isinstance(additional, (dict, bool)):
                for name in extra:
                    errors.extend(self.validate(
                        instance[name], additional, _pointer_join(path, name)))
        return errors

    def _combinators(self, instance: Any, schema: Dict[str, Any],
                     path: str) -> List[ValidationError]:
        errors: List[ValidationError] = []
        if "allOf" in schema:
            for sub_schema in schema["allOf"]:
                errors.extend(self.validate(instance, sub_schema, path))
        if "anyOf" in schema:
            if not any(not self.validate(instance, sub_schema, path)
                       for sub_schema in schema["anyOf"]):
                errors.append(ValidationError(
                    path, "anyOf",
                    "instance must match at least one schema in anyOf"))
        if "oneOf" in schema:
            matches = sum(
                1 for sub_schema in schema["oneOf"]
                if not self.validate(instance, sub_schema, path))
            if matches != 1:
                errors.append(ValidationError(
                    path, "oneOf",
                    f"instance must match exactly one schema in oneOf "
                    f"(matched {matches})"))
        if "not" in schema:
            if not self.validate(instance, schema["not"], path):
                errors.append(ValidationError(
                    path, "not",
                    "instance must not match the schema in not"))
        return errors

    def _conditional(self, instance: Any, schema: Dict[str, Any],
                     path: str) -> List[ValidationError]:
        if "if" not in schema:
            return []
        if not self.validate(instance, schema["if"], path):
            branch = schema.get("then")
        else:
            branch = schema.get("else")
        if branch is None:
            return []
        return self.validate(instance, branch, path)


def validate(instance: Any, schema: Any) -> List[ValidationError]:
    """Validate *instance* against *schema*.

    Returns a list of :class:`ValidationError`; an empty list means the
    instance is valid.
    """
    return _Validator(schema).validate(instance, schema)


def is_valid(instance: Any, schema: Any) -> bool:
    """Return True when *instance* satisfies *schema*."""
    return not validate(instance, schema)
