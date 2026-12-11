"""Schema structural checking and local ``$ref`` resolution.

``check_schema`` validates a schema document itself (structural problems
only — it does not validate any instance). ``resolve_ref`` resolves a
local JSON-pointer ``$ref`` (``#/$defs/<name>`` etc.) against the root
schema document.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

__all__ = ["check_schema", "resolve_ref", "SchemaProblem"]

#: Keywords whose values must be JSON Schemas (or arrays/objects of them).
_SCHEMA_KEYWORDS = (
    "properties", "additionalProperties", "items", "prefixItems",
    "contains", "propertyNames", "not", "if", "then", "else",
    "allOf", "anyOf", "oneOf",
)

_KNOWN_TYPES = {
    "string", "number", "integer", "boolean", "object", "array", "null",
}

# Keywords that are accepted and ignored (annotations / metadata).
_ANNOTATION_KEYWORDS = {
    "title", "description", "default", "examples", "$comment",
    "$id", "$schema", "readOnly", "writeOnly", "deprecated",
}


class SchemaProblem:
    """One structural problem found in a schema document."""

    def __init__(self, path: str, message: str) -> None:
        self.path = path
        self.message = message

    def __str__(self) -> str:
        return f"{self.path}: {self.message}" if self.path else self.message

    def to_dict(self) -> Dict[str, str]:
        return {"path": self.path, "message": self.message}


def _unescape(token: str) -> str:
    return token.replace("~1", "/").replace("~0", "~")


def resolve_ref(ref: str, root: Any) -> Tuple[Optional[Any], Optional[str]]:
    """Resolve a local ``$ref`` against *root*.

    Returns ``(target, None)`` on success or ``(None, reason)`` when the
    reference cannot be resolved. Only same-document references
    (``#/...``) are supported.
    """
    if not isinstance(ref, str):
        return None, "$ref must be a string"
    if not ref.startswith("#"):
        return None, f"only local $ref values are supported, got {ref!r}"
    if ref in ("#", ""):
        return root, None
    if not ref.startswith("#/"):
        return None, f"malformed $ref {ref!r}"
    node: Any = root
    for raw_token in ref[2:].split("/"):
        token = _unescape(raw_token)
        if isinstance(node, dict):
            if token not in node:
                return None, f"$ref target {ref!r} does not exist"
            node = node[token]
        elif isinstance(node, list):
            try:
                node = node[int(token)]
            except (ValueError, IndexError):
                return None, f"$ref target {ref!r} does not exist"
        else:
            return None, f"$ref target {ref!r} does not exist"
    return node, None


def check_schema(schema: Any, root: Any = None,
                 path: str = "") -> List[SchemaProblem]:
    """Check a schema document structurally.

    Returns a (possibly empty) list of :class:`SchemaProblem`. An empty
    list means the schema is structurally sound.
    """
    if root is None:
        root = schema
    problems: List[SchemaProblem] = []

    if isinstance(schema, bool):
        return problems  # boolean schemas are always valid
    if not isinstance(schema, dict):
        problems.append(SchemaProblem(
            path, f"schema must be an object or boolean, got {type(schema).__name__}"))
        return problems

    for keyword, value in schema.items():
        sub = f"{path}/{keyword}" if path else f"/{keyword}"
        if keyword == "type":
            types = value if isinstance(value, list) else [value]
            if isinstance(value, list) and not value:
                problems.append(SchemaProblem(sub, "type array must not be empty"))
            for t in types:
                if t not in _KNOWN_TYPES:
                    problems.append(SchemaProblem(
                        sub, f"unknown type {t!r}"))
        elif keyword == "required":
            if not isinstance(value, list) or not all(
                    isinstance(item, str) for item in value):
                problems.append(SchemaProblem(
                    sub, "required must be an array of strings"))
            elif len(set(value)) != len(value):
                problems.append(SchemaProblem(
                    sub, "required must not contain duplicate entries"))
        elif keyword == "properties":
            if not isinstance(value, dict):
                problems.append(SchemaProblem(
                    sub, "properties must be an object of schemas"))
            else:
                for name, sub_schema in value.items():
                    problems.extend(check_schema(
                        sub_schema, root, f"{sub}/{name}"))
        elif keyword in ("$defs", "definitions"):
            if not isinstance(value, dict):
                problems.append(SchemaProblem(
                    sub, f"{keyword} must be an object of schemas"))
            else:
                for name, sub_schema in value.items():
                    problems.extend(check_schema(
                        sub_schema, root, f"{sub}/{name}"))
        elif keyword in ("additionalProperties", "items", "contains",
                         "propertyNames", "not", "if", "then", "else"):
            if isinstance(value, (dict, bool)):
                problems.extend(check_schema(value, root, sub))
            else:
                problems.append(SchemaProblem(
                    sub, f"{keyword} must be a schema"))
        elif keyword in ("prefixItems", "allOf", "anyOf", "oneOf"):
            if not isinstance(value, list) or not value:
                problems.append(SchemaProblem(
                    sub, f"{keyword} must be a non-empty array of schemas"))
            else:
                for i, sub_schema in enumerate(value):
                    problems.extend(check_schema(
                        sub_schema, root, f"{sub}/{i}"))
        elif keyword in ("minLength", "maxLength", "minItems", "maxItems",
                         "minProperties", "maxProperties",
                         "minContains", "maxContains"):
            if (not isinstance(value, int) or isinstance(value, bool)
                    or value < 0):
                problems.append(SchemaProblem(
                    sub, f"{keyword} must be a non-negative integer"))
        elif keyword in ("minimum", "maximum", "exclusiveMinimum",
                         "exclusiveMaximum", "multipleOf"):
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                problems.append(SchemaProblem(
                    sub, f"{keyword} must be a number"))
            elif keyword == "multipleOf" and value <= 0:
                problems.append(SchemaProblem(
                    sub, "multipleOf must be greater than 0"))
        elif keyword == "enum":
            if not isinstance(value, list) or not value:
                problems.append(SchemaProblem(
                    sub, "enum must be a non-empty array"))
        elif keyword == "const":
            pass  # any JSON value is a valid const
        elif keyword == "uniqueItems":
            if not isinstance(value, bool):
                problems.append(SchemaProblem(
                    sub, "uniqueItems must be a boolean"))
        elif keyword == "pattern":
            if not isinstance(value, str):
                problems.append(SchemaProblem(
                    sub, "pattern must be a string"))
            else:
                import re
                try:
                    re.compile(value)
                except re.error as exc:
                    problems.append(SchemaProblem(
                        sub, f"invalid regex: {exc}"))
        elif keyword == "format":
            if not isinstance(value, str):
                problems.append(SchemaProblem(
                    sub, "format must be a string"))
        elif keyword == "$ref":
            if not isinstance(value, str):
                problems.append(SchemaProblem(
                    sub, "$ref must be a string"))
            else:
                _, error = resolve_ref(value, root)
                if error is not None:
                    problems.append(SchemaProblem(sub, error))
        elif keyword in _ANNOTATION_KEYWORDS:
            pass
        else:
            # Unknown keywords are ignored (JSON Schema allows extensions).
            pass

    # Cross-keyword sanity checks.
    for bound in (("minLength", "maxLength"), ("minItems", "maxItems"),
                  ("minProperties", "maxProperties"),
                  ("minContains", "maxContains"),
                  ("minimum", "maximum")):
        low, high = bound
        if (isinstance(schema.get(low), (int, float))
                and isinstance(schema.get(high), (int, float))
                and not isinstance(schema.get(low), bool)
                and not isinstance(schema.get(high), bool)
                and schema[low] > schema[high]):
            problems.append(SchemaProblem(
                path or "/", f"{low} ({schema[low]}) must not exceed "
                            f"{high} ({schema[high]})"))

    return problems
