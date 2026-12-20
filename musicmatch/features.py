"""Features that compare one usage line with one catalogue recording."""
from __future__ import annotations

from difflib import SequenceMatcher

from .catalogue import Recording, trigrams
from .ids import is_valid_isrc
from .normalize import Parsed

FEATURES = ["isrc_exact", "title_ratio", "title_tokens", "title_grams", "artist_ratio",
            "artist_missing", "duration_close", "duration_missing", "version_differs"]


def _jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def _ratio(a: str, b: str) -> float:
    return SequenceMatcher(None, a, b).ratio() if a and b else 0.0


def features(p: Parsed, isrc: str, duration: int | None, rec: Recording) -> list[float]:
    r = rec.parsed
    artists = [r.artist] + r.featured
    artist_ratio = max((_ratio(p.artist, a) for a in artists if a), default=0.0)
    # a performer named only as featured still counts
    for f in p.featured:
        artist_ratio = max(artist_ratio, max((_ratio(f, a) for a in artists if a), default=0.0))
    has_dur = duration is not None and rec.duration is not None
    return [
        1.0 if is_valid_isrc(isrc) and isrc == rec.isrc else 0.0,
        _ratio(p.title, r.title),
        _jaccard(set(p.title.split()), set(r.title.split())),
        _jaccard(trigrams(p.title), trigrams(r.title)),
        artist_ratio,
        0.0 if p.artist else 1.0,
        (1.0 if abs(duration - rec.duration) <= 6 else 0.0) if has_dur else 0.0,
        0.0 if has_dur else 1.0,
        1.0 if p.version != r.version else 0.0,
    ]
