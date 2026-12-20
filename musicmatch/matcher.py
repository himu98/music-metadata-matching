"""Match usage lines to works and recordings, and decide what needs a person.

Royalties are paid on the work (the song), so the work is the main answer.
The recording is attached only when we're sure which one was played: a live
performance or a cover may have no recording in the catalogue at all, and
that's still a correct work-level match.
"""
from __future__ import annotations

import csv
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from .catalogue import Catalogue
from .features import FEATURES, features
from .ids import clean_isrc
from .model import Model
from .normalize import parse

AUTO = 0.85       # at or above: accepted without review
REVIEW = 0.40     # between REVIEW and AUTO: goes to the review queue
MARGIN = 1.0      # the best work must beat the runner-up by this much (in log-odds) to auto-accept.
                  # Scores near 1.0 squash together, so the gap is measured before the squashing.


@dataclass
class Match:
    usage_id: str
    decision: str                 # auto / review / none
    iswc: str = ""
    isrc: str = ""
    score: float = 0.0
    runner_up: str = ""
    reason: str = ""
    why: list = field(default_factory=list)


def _duration(v: str | None) -> int | None:
    v = (v or "").strip()
    return int(float(v)) if v else None


def match_line(row: dict, cat: Catalogue, model: Model) -> Match:
    p = parse(row.get("title", ""), row.get("artist", ""))
    isrc, dur = clean_isrc(row.get("isrc")), _duration(row.get("duration_sec"))
    uid = row.get("usage_id", "")
    if not p.title:
        return Match(uid, "none", reason="no title")

    scored = []
    for rec in cat.candidates(p, isrc):
        x = features(p, isrc, dur, rec)
        scored.append((model.logit(x), rec, x))
    if not scored:
        return Match(uid, "none", reason="no catalogue title shares anything with this one")

    best_by_work: dict[str, tuple] = {}
    for s, rec, x in scored:
        if rec.iswc not in best_by_work or s > best_by_work[rec.iswc][0]:
            best_by_work[rec.iswc] = (s, rec, x)
    ranked = sorted(best_by_work.values(), key=lambda t: -t[0])
    z, rec, x = ranked[0]
    second = ranked[1] if len(ranked) > 1 else None
    margin = z - second[0] if second else float("inf")
    s = model.score(x)
    f = dict(zip(FEATURES, x))
    # A performer we don't know, with no ISRC to back it up, is probably a cover.
    # The song may well be right, but a person should confirm it before money moves.
    unknown_performer = f["artist_missing"] == 0 and f["artist_ratio"] < 0.6 and f["isrc_exact"] == 0

    if s >= AUTO and margin >= MARGIN and not unknown_performer:
        decision = "auto"
    elif s >= REVIEW:
        decision = "review"
    else:
        return Match(uid, "none", score=round(s, 3), reason="best candidate scored too low",
                     runner_up=rec.iswc)

    # Which recording? Only when the version and performer line up (or the ISRC says so).
    same_work = [(sc, r, xx) for sc, r, xx in scored if r.iswc == rec.iswc]
    chosen_isrc, reason = "", ""
    exact = [r for _, r, xx in same_work if xx[0] == 1.0]
    if exact:
        chosen_isrc = exact[0].isrc
    else:
        fits = [(sc, r) for sc, r, xx in same_work if r.parsed.version == p.version and (xx[4] >= 0.8 or xx[5] == 1.0)]
        if fits:
            chosen_isrc = max(fits, key=lambda t: t[0])[1].isrc
        else:
            reason = "work-level only: no catalogue recording of this version by this performer"
    if decision == "review" and second and margin < MARGIN:
        reason = (reason + "; " if reason else "") + "close to another work"
    if decision == "review" and unknown_performer:
        reason = (reason + "; " if reason else "") + "performer differs from catalogue (cover?)"
    return Match(uid, decision, rec.iswc, chosen_isrc, round(s, 3),
                 second[1].iswc if second else "", reason, model.explain(x)[:3])


def load_usage(path: str | Path) -> list[dict]:
    with open(path, newline="", encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    if rows and "title" not in rows[0]:
        raise ValueError(f"{Path(path).name}: needs at least a 'title' column")
    return rows


def match_file(path: str | Path, cat: Catalogue, model: Model) -> list[Match]:
    return [match_line(r, cat, model) for r in load_usage(path)]


def training_pairs(rows: list[dict], cat: Catalogue) -> tuple[list[list[float]], list[int]]:
    """Every candidate pair from labelled lines: 1 if it's the right work, else 0."""
    X, y = [], []
    for row in rows:
        p = parse(row["title"], row.get("artist", ""))
        isrc, dur = clean_isrc(row.get("isrc")), _duration(row.get("duration_sec"))
        for rec in cat.candidates(p, isrc):
            X.append(features(p, isrc, dur, rec))
            y.append(1 if rec.iswc == row["true_iswc"] else 0)
    return X, y


def exact_baseline(row: dict, cat: Catalogue) -> str:
    """What a plain lookup finds: valid ISRC in the catalogue, or identical title and artist."""
    isrc = clean_isrc(row.get("isrc"))
    if isrc in cat.by_isrc:
        return cat.by_isrc[isrc].iswc
    t, a = row.get("title", "").strip().lower(), row.get("artist", "").strip().lower()
    for r in cat.recordings:
        if r.title.lower() == t and r.artist.lower() == a:
            return r.iswc
    return ""


def evaluate(rows: list[dict], cat: Catalogue, model: Model) -> dict:
    res = {"lines": len(rows), "auto": 0, "auto_correct": 0, "review": 0, "review_top_correct": 0,
           "none": 0, "unknown_songs": 0, "unknown_auto_matched": 0, "in_catalogue": 0,
           "recording_checked": 0, "recording_correct": 0, "baseline_found": 0, "baseline_correct": 0,
           "errors": []}
    for row in rows:
        m = match_line(row, cat, model)
        truth = row["true_iswc"]
        known = bool(truth)
        res["in_catalogue"] += known
        res["unknown_songs"] += not known
        res[m.decision] += 1
        if m.decision == "auto":
            if m.iswc == truth:
                res["auto_correct"] += 1
                if row.get("true_isrc"):
                    res["recording_checked"] += 1
                    res["recording_correct"] += m.isrc == clean_isrc(row["true_isrc"])
            else:
                res["errors"].append((row["usage_id"], row["title"], row.get("artist", ""), m.iswc, truth))
            if not known:
                res["unknown_auto_matched"] += 1
        elif m.decision == "review":
            res["review_top_correct"] += m.iswc == truth
        b = exact_baseline(row, cat)
        if b:
            res["baseline_found"] += 1
            res["baseline_correct"] += b == truth
    a = res["auto"] or 1
    k = res["in_catalogue"] or 1
    res["auto_precision"] = round(res["auto_correct"] / a, 3)
    res["auto_recall"] = round(res["auto_correct"] / k, 3)
    res["recall_after_review"] = round((res["auto_correct"] + res["review_top_correct"]) / k, 3)
    res["baseline_recall"] = round(res["baseline_correct"] / k, 3)
    res["recording_accuracy"] = round(res["recording_correct"] / (res["recording_checked"] or 1), 3)
    return res
