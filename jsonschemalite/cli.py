"""Command-line interface for jsonschema-lite."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional

from .schema import check_schema
from .validator import validate

__all__ = ["main"]


def _load_json(path: str) -> object:
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def _cmd_validate(args: argparse.Namespace) -> int:
    try:
        schema = _load_json(args.schema)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"error: cannot read schema {args.schema!r}: {exc}",
              file=sys.stderr)
        return 2
    try:
        instance = _load_json(args.instance)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"error: cannot read instance {args.instance!r}: {exc}",
              file=sys.stderr)
        return 2

    errors = validate(instance, schema)
    if args.json:
        report = {
            "valid": not errors,
            "errors": [error.to_dict() for error in errors],
        }
        print(json.dumps(report, indent=2, ensure_ascii=False))
    elif errors:
        for error in errors:
            print(str(error))
    else:
        print("Valid")
    return 0 if not errors else 1


def _cmd_check_schema(args: argparse.Namespace) -> int:
    try:
        schema = _load_json(args.schema)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"error: cannot read schema {args.schema!r}: {exc}",
              file=sys.stderr)
        return 2

    problems = check_schema(schema)
    if problems:
        for problem in problems:
            print(str(problem))
        return 1
    print("Schema is valid")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="jsonschema-lite",
        description="Lightweight JSON Schema validator "
                    "(pure Python standard library).")
    subparsers = parser.add_subparsers(dest="command", required=True)

    p_validate = subparsers.add_parser(
        "validate", help="validate an instance against a schema")
    p_validate.add_argument("schema", help="path to the schema JSON file")
    p_validate.add_argument("instance", help="path to the instance JSON file")
    p_validate.add_argument(
        "--json", action="store_true",
        help="print a JSON report instead of human-readable lines")
    p_validate.set_defaults(func=_cmd_validate)

    p_check = subparsers.add_parser(
        "check-schema", help="check a schema document for structural problems")
    p_check.add_argument("schema", help="path to the schema JSON file")
    p_check.set_defaults(func=_cmd_check_schema)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """Entry point for the ``jsonschema-lite`` console script."""
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
