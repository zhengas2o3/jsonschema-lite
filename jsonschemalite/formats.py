"""Format checkers for jsonschema-lite.

Basic (regex-based) checks for the ``format`` keyword. Unknown formats are
ignored by the validator, never treated as errors.
"""

from __future__ import annotations

import re

__all__ = ["check_format", "KNOWN_FORMATS"]

_EMAIL_RE = re.compile(
    r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+$"
)
_URI_RE = re.compile(
    r"^[A-Za-z][A-Za-z0-9+.-]*:"  # scheme
    r"(?://[^\s/?#]*)?"           # optional authority
    r"[^\s]*$"
)
_DATE_RE = re.compile(
    r"^\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$"
)
_DATE_TIME_RE = re.compile(
    r"^\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])"
    r"[Tt ]"
    r"([01]\d|2[0-3]):[0-5]\d:[0-5]\d(\.\d+)?"
    r"([Zz]|[+-]([01]\d|2[0-3]):[0-5]\d)$"
)
_IPV4_RE = re.compile(r"^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$")


def _is_ipv4(value: str) -> bool:
    match = _IPV4_RE.match(value)
    if not match:
        return False
    return all(0 <= int(part) <= 255 for part in match.groups())


def _is_date(value: str) -> bool:
    if not _DATE_RE.match(value):
        return False
    year, month, day = (int(part) for part in value.split("-"))
    days_in_month = [31, 29 if _is_leap(year) else 28, 31, 30, 31, 30,
                     31, 31, 30, 31, 30, 31]
    return 1 <= day <= days_in_month[month - 1]


def _is_leap(year: int) -> bool:
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


_FORMAT_CHECKERS = {
    "email": lambda v: bool(_EMAIL_RE.match(v)),
    "uri": lambda v: bool(_URI_RE.match(v)),
    "date": _is_date,
    "date-time": lambda v: bool(_DATE_TIME_RE.match(v)),
    "ipv4": _is_ipv4,
}

KNOWN_FORMATS = frozenset(_FORMAT_CHECKERS)


def check_format(format_name: str, value: str) -> bool:
    """Return True if *value* satisfies the named format.

    Unknown formats return True (ignored, per the JSON Schema spec's
    default annotation-only behaviour).
    """
    checker = _FORMAT_CHECKERS.get(format_name)
    if checker is None:
        return True
    return checker(value)
