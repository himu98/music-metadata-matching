"""Catalogue of works and recordings, with an index for finding candidates fast."""
from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from .ids import clean_isrc
from .normalize import Parsed, parse


@dataclass
class Recording:
    isrc: str
    iswc: str
    title: str
    artist: str
    duration: int | None
    parsed: Parsed


@dataclass
class Work:
    iswc: str
    title: str
    writers: list[str]


def trigrams(text: str) -> set[str]:
    t = f"  {text} "
    return {t[i:i + 3] for i in range(len(t) - 2)}


class Catalogue:
    def __init__(self, works: list[Work], recordings: list[Recording]):
        self.works = {w.iswc: w for w in works}
        self.recordings = recordings
        self.by_isrc = {r.isrc: r for r in recordings}
        self._token_index: dict[str, set[int]] = defaultdict(set)
        self._gram_index: dict[str, set[int]] = defaultdict(set)
        for i, r in enumerate(recordings):
            for tok in r.parsed.title.split():
                self._token_index[tok].add(i)
            for g in trigrams(r.parsed.title):
                self._gram_index[g].add(i)

    @classmethod
    def load(cls, path: str | Path) -> "Catalogue":
        d = json.loads(Path(path).read_text(encoding="utf-8"))
        works = [Work(w["iswc"], w["title"], w["writers"]) for w in d["works"]]
        recs = [Recording(clean_isrc(r["isrc"]), r["iswc"], r["title"], r["artist"], r.get("duration"),
                          parse(r["title"], r["artist"])) for r in d["recordings"]]
        return cls(works, recs)

    def candidates(self, p: Parsed, isrc: str = "", limit: int = 15) -> list[Recording]:
        """Blocking: only compare against recordings that share something with the title.

        Shared words first; if a typo breaks every word, fall back to shared
        three-letter pieces. A valid ISRC that is in the catalogue is always included.
        """
        hits: dict[int, int] = defaultdict(int)
        for tok in p.title.split():
            for i in self._token_index.get(tok, ()):
                hits[i] += 3
        for g in trigrams(p.title):
            for i in self._gram_index.get(g, ()):
                hits[i] += 1
        ranked = sorted(hits, key=lambda i: -hits[i])[:limit]
        out = [self.recordings[i] for i in ranked]
        if isrc in self.by_isrc and self.by_isrc[isrc] not in out:
            out.insert(0, self.by_isrc[isrc])
        return out
