# jsonschema-lite

[![Python](https://img.shields.io/badge/python-%3E%3D3.9-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Tests](https://img.shields.io/badge/tests-84%20passing-brightgreen.svg)](#testing)
[![Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen.svg)](#installation)

A lightweight, dependency-free JSON Schema validator — pure Python
standard library, no third-party packages. It implements a practical
subset of JSON Schema (draft 2020-12 style keywords) for validating
JSON documents, aimed at config files, API payloads, and test fixtures
where pulling in a full validator would be overkill.

## Features

- **Zero dependencies** — standard library only; works on Python 3.9+.
- **Collected errors** — validation reports *all* problems it finds, each
  with a JSON-pointer path (e.g. `/address/zip`), the failing keyword,
  and a human-readable message.
- **Wide keyword coverage** — `type`, `required`, `properties`,
  `additionalProperties`, `items` / `prefixItems`, `contains`,
  `minLength` / `maxLength`, `pattern`, `format`, numeric bounds,
  `multipleOf` (exact decimal arithmetic — `0.3` really is a multiple
  of `0.1`), `enum`, `const`, `allOf` / `anyOf` / `oneOf` / `not`,
  `if` / `then` / `else`, and local `$ref` (`#/$defs/...`,
  `#/definitions/...`, `#/properties/...`).
- **Safe on bad schemas** — invalid regexes, unknown `$ref` targets,
  and `$ref` cycles are reported as errors, never crashes.
- **CLI and library** — `jsonschema-lite validate` for the terminal,
  `jsonschemalite.validate()` for your code.
- **Schema self-check** — `jsonschema-lite check-schema` validates a
  schema document itself before you use it.

## Installation

```bash
pip install .
```

Or, isolated from your other tools:

```bash
pipx install .
```

Requires Python 3.9 or newer. There is nothing else to install.

## Quickstart

`examples/user-schema.json`:

```json
{
  "type": "object",
  "properties": {
    "name": {"type": "string", "minLength": 2},
    "age": {"type": "integer", "minimum": 0},
    "email": {"type": "string", "format": "email"}
  },
  "required": ["name", "email"],
  "additionalProperties": false
}
```

```bash
$ jsonschema-lite validate examples/user-schema.json examples/user-valid.json
Valid

$ jsonschema-lite validate examples/user-schema.json examples/user-invalid.json
/name: minLength — string is too short (1 characters, minimum 2)
/age: minimum — -1 is less than the minimum of 0
/email: format — string 'not-an-email' is not a valid email
/extra: additionalProperties — additional property 'extra' is not allowed
```

As a library:

```python
from jsonschemalite import validate

errors = validate({"name": "A"}, {"type": "object",
                                  "properties": {"name": {"minLength": 2}},
                                  "required": ["name"]})
for error in errors:
    print(error)  # /name: minLength — string is too short (1 characters, minimum 2)
```

## Usage

### `validate`

Validate an instance document against a schema. Exit code `0` when
valid, `1` when invalid, `2` on file/parse errors.

```bash
jsonschema-lite validate <schema.json> <instance.json> [--json]
```

- Without `--json`: prints `Valid`, or one error per line in the form
  `/path: keyword — message`.
- With `--json`: prints a machine-readable report:

```json
{
  "valid": false,
  "errors": [
    {
      "path": "/name",
      "keyword": "minLength",
      "message": "string is too short (1 characters, minimum 2)"
    }
  ]
}
```

### `check-schema`

Check a schema document itself for structural problems (unknown
`type` values, `required` not being an array of strings, numeric
bounds that are not numbers, empty `enum`, invalid regexes in
`pattern`, unresolvable `$ref` targets, …). Exit code `0` when the
schema is sound, `1` when problems are found.

```bash
$ jsonschema-lite check-schema examples/user-schema.json
Schema is valid
```

## Supported keywords

| Area | Keywords |
| --- | --- |
| Type | `type` (single type or array of types) |
| Object | `required`, `properties`, `additionalProperties`, `minProperties`, `maxProperties`, `propertyNames` |
| Array | `items`, `prefixItems`, `minItems`, `maxItems`, `uniqueItems`, `contains`, `minContains`, `maxContains` |
| String | `minLength`, `maxLength` (Unicode code points), `pattern` (unanchored, per spec), `format` |
| Number | `minimum`, `maximum`, `exclusiveMinimum`, `exclusiveMaximum`, `multipleOf` |
| Generic | `enum`, `const`, `allOf`, `anyOf`, `oneOf`, `not`, `if` / `then` / `else` |
| References | `$ref` (local JSON pointers), `$defs`, `definitions` |
| Annotations | `title`, `description`, `default`, `examples` (accepted, ignored) |

Supported `format` values: `email`, `uri`, `date-time`, `ipv4`, `date`.
Unknown formats are ignored, never treated as errors — matching the
spec's default behaviour.

Deliberately **not** supported: remote `$ref`s (only same-document
references), `$dynamicRef`, and the full `format` assertion set of
draft 2020-12. See the Roadmap.

## Project structure

```
jsonschema-lite/
├── jsonschemalite/
│   ├── __init__.py      # public API: validate, is_valid, check_schema
│   ├── __main__.py      # python -m jsonschemalite
│   ├── validator.py     # validation engine, error collection, $ref cycles
│   ├── schema.py        # schema structural checks, $ref resolution
│   ├── formats.py       # format checkers (email, uri, date, ...)
│   └── cli.py           # argparse CLI (validate, check-schema)
├── tests/
│   ├── test_validator.py
│   ├── test_schema_formats.py
│   └── test_cli.py
├── examples/
│   ├── user-schema.json
│   ├── user-valid.json
│   └── user-invalid.json
├── pyproject.toml
└── README.md
```

## Testing

```bash
python3 -m unittest discover -s tests
```

84 tests covering every supported keyword (accept and reject cases),
error paths, `$ref` resolution and cycle detection, the `multipleOf`
float trap (`0.3` vs `0.1`), format checks, `check-schema` cases, and
CLI smoke tests (valid/invalid files, exit codes, `--json` output).

## Roadmap

- Remote `$ref` support (HTTP(S) fetching with a local cache).
- More `format` checkers (`uuid`, `hostname`, `ipv6`, `duration`,
  `regex`, `json-pointer`, …).
- `unevaluatedProperties` / `unevaluatedItems`.
- Optional strict mode: unknown keywords reported as warnings.
- A `format` assertion mode (currently formats are checked; unknown
  formats are ignored).

## License

MIT — see [LICENSE](LICENSE).
