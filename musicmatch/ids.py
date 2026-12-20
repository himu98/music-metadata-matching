"""ISRC and ISWC checks.

ISRC identifies a recording: 2-letter country, 3-character registrant,
2-digit year, 5-digit designation, 12 characters in all once the hyphens
are removed (CH-X99-25-00001 -> CHX992500001).

ISWC identifies a musical work: "T", nine digits and a check digit
(T-123.456.789-C). One work can have many recordings, so a usage line that
only names the song can still be attributed to the right work.
"""
from __future__ import annotations

import re

ISRC_RE = re.compile(r"^[A-Z]{2}[A-Z0-9]{3}\d{7}$")
ISWC_RE = re.compile(r"^T\d{10}$")


def clean_isrc(value: str | None) -> str:
    return re.sub(r"[\s\-]", "", (value or "")).upper()


def is_valid_isrc(value: str | None) -> bool:
    return bool(ISRC_RE.match(clean_isrc(value)))


def clean_iswc(value: str | None) -> str:
    return re.sub(r"[\s\-.]", "", (value or "")).upper()


def iswc_check_digit(nine_digits: str) -> int:
    total = 1 + sum(i * int(d) for i, d in enumerate(nine_digits, start=1))
    return (10 - total % 10) % 10


def is_valid_iswc(value: str | None) -> bool:
    v = clean_iswc(value)
    return bool(ISWC_RE.match(v)) and iswc_check_digit(v[1:10]) == int(v[10])


def format_iswc(nine_digits: str) -> str:
    d = nine_digits
    return f"T-{d[0:3]}.{d[3:6]}.{d[6:9]}-{iswc_check_digit(d)}"
