"""jsonschema-lite — a lightweight, dependency-free JSON Schema validator."""

from .validator import ValidationError, is_valid, validate
from .schema import check_schema

__version__ = "0.1.0"

__all__ = ["ValidationError", "check_schema", "is_valid", "validate",
           "__version__"]
