"""Normalise titles and artist names the way they arrive in usage reports.

The same recording can come in as:
    "Dont Stop the Rain (Live at Hallenstadion)"   setlist
    "DON'T STOP THE RAIN - 2019 Remaster"          radio log
    "Mara Velde - Don't Stop the Rain"             title field holding both
Normalising separates the core title from the version (live, remix, edit,
remaster) and the featured artists, so they can be compared on their own.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

VERSION_WORDS = {
    "live": "live", "acoustic": "acoustic", "unplugged": "acoustic",
    "remix": "remix", "mix": "remix", "edit": "edit", "radio edit": "edit",
    "single version": "edit", "instrumental": "instrumental", "demo": "demo",
}
# Remasters are the same performance, so they don't count as a different version.
IGNORED_WORDS = ("remaster", "remastered", "mono", "stereo", "explicit", "clean", "bonus track")
# "with" is left out on purpose: it appears in real titles ("Dancing with Ghosts").
FEAT_RE = re.compile(r"\s*[\(\[]?\b(?:feat\.|ft\.|(?:feat|ft|featuring)\s)\s*([^\)\]]+)[\)\]]?", re.I)
BRACKET_RE = re.compile(r"[\(\[]([^\)\]]*)[\)\]]")
DASH_TAIL_RE = re.compile(r"\s+[-–]\s+([^-–]*)$")


def fold(text: str) -> str:
    """Lowercase, strip accents and punctuation, collapse spaces."""
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    text = text.replace("&", " and ").replace("'", "").replace("’", "")
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _version_of(fragment: str) -> str | None:
    f = fold(fragment)
    if any(w in f for w in IGNORED_WORDS) or re.fullmatch(r"\d{4}( remaster(ed)?)?", f):
        return ""
    for phrase, tag in sorted(VERSION_WORDS.items(), key=lambda kv: -len(kv[0])):
        if re.search(rf"\b{phrase}\b", f):
            return tag
    return None


def _only_version(fragment: str) -> bool:
    """True for tails like "Live", "2019 Remaster" or "Radio Edit" that hold no title words."""
    f = fold(fragment)
    for w in sorted(list(VERSION_WORDS) + list(IGNORED_WORDS) + ["version", "at", "in", "from"], key=len, reverse=True):
        f = re.sub(rf"\b{w}\b", " ", f)
    return not re.sub(r"[\d\s]+", "", f)


@dataclass
class Parsed:
    title: str                      # folded core title
    artist: str                     # folded main artist ("" if unknown)
    version: str = ""               # live / remix / edit / acoustic / ... ("" = original)
    featured: list[str] = field(default_factory=list)


def parse(title: str, artist: str = "") -> Parsed:
    title, artist = (title or "").strip(), (artist or "").strip()

    # "Artist - Title" crammed into the title field
    if not artist and " - " in title:
        left, right = title.split(" - ", 1)
        if not _only_version(right):
            artist, title = left, right

    featured = []
    for src in (title, artist):
        featured += [fold(m) for m in FEAT_RE.findall(src)]
    title, artist = FEAT_RE.sub("", title), FEAT_RE.sub("", artist)

    version = ""
    for frag in BRACKET_RE.findall(title):
        v = _version_of(frag)
        if v is not None:
            version = version or v
            title = title.replace(f"({frag})", "").replace(f"[{frag}]", "")
    m = DASH_TAIL_RE.search(title)
    if m and _version_of(m.group(1)) is not None:
        version = version or _version_of(m.group(1))
        title = title[: m.start()]

    artist = fold(artist)
    artist = re.sub(r"^the ", "", artist)
    return Parsed(fold(title), artist, version, featured)
