"""Command line.

    python -m musicmatch train
    python -m musicmatch evaluate
    python -m musicmatch match data/usage/festival_week_report.csv
    python -m musicmatch check-ids CH-X99-25-00001 T-127.904.006-9
"""
from __future__ import annotations

import argparse
import csv
import sys
from collections import Counter
from pathlib import Path

from . import ids
from .catalogue import Catalogue
from .matcher import evaluate, load_usage, match_file, training_pairs
from .features import FEATURES
from .model import Model

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


def cmd_train(a) -> int:
    cat = Catalogue.load(a.catalogue)
    X, y = training_pairs(load_usage(a.train), cat)
    model = Model().fit(X, y)
    model.save(a.model)
    print(f"Trained on {len(X)} candidate pairs ({sum(y)} correct) from {Path(a.train).name}. Saved to {Path(a.model).name}\n")
    for name, w in sorted(zip(FEATURES, model.weights),
                          key=lambda kv: -abs(kv[1])):
        print(f"  {name:<18} {w:+.2f}")
    print(f"  {'bias':<18} {model.bias:+.2f}")
    return 0


def cmd_evaluate(a) -> int:
    cat, model = Catalogue.load(a.catalogue), Model.load(a.model)
    r = evaluate(load_usage(a.test), cat, model)
    print(f"Evaluation on {Path(a.test).name} ({r['lines']} lines, {r['in_catalogue']} in the catalogue, {r['unknown_songs']} not)\n")
    print(f"  Exact lookup (ISRC or identical title+artist): finds {r['baseline_recall']:.0%} of songs")
    print(f"  Matcher, auto-accepted:  {r['auto']} lines, {r['auto_precision']:.1%} correct, {r['auto_recall']:.0%} of songs")
    print(f"  Sent to review:          {r['review']} lines, top suggestion right on {r['review_top_correct']}")
    print(f"  After review:            {r['recall_after_review']:.0%} of songs attributed to the right work")
    print(f"  No match:                {r['none']} lines")
    print(f"  Songs not in catalogue wrongly auto-matched: {r['unknown_auto_matched']} of {r['unknown_songs']}")
    if r["recording_checked"]:
        print(f"  Right recording on auto matches: {r['recording_accuracy']:.0%} of {r['recording_checked']}")
    if r["errors"]:
        print("\n  Wrong auto matches:")
        for uid, t, art, got, want in r["errors"]:
            print(f"    {uid} '{t}' / '{art}': matched {got}, should be {want or 'no match'}")
    return 0


def cmd_match(a) -> int:
    cat, model = Catalogue.load(a.catalogue), Model.load(a.model)
    rows = {r["usage_id"]: r for r in load_usage(a.usage)}
    matches = match_file(a.usage, cat, model)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["usage_id", "title", "artist", "decision", "iswc", "work_title", "isrc", "score", "note"])
        for m in matches:
            r = rows[m.usage_id]
            w.writerow([m.usage_id, r["title"], r.get("artist", ""), m.decision, m.iswc,
                        cat.works[m.iswc].title if m.iswc in cat.works else "", m.isrc, m.score, m.reason])
    c = Counter(m.decision for m in matches)
    print(f"{len(matches)} usage lines: {c['auto']} matched, {c['review']} for review, {c['none']} no match. Written to {out}\n")
    print("Review queue:")
    for m in (m for m in matches if m.decision == "review"):
        r = rows[m.usage_id]
        print(f"  {m.usage_id}  '{r['title']}' / '{r.get('artist', '')}'  ->  {cat.works[m.iswc].title} "
              f"({m.iswc}, score {m.score}){'  ' + m.reason if m.reason else ''}")
    return 0


def cmd_ids(a) -> int:
    for v in a.codes:
        if ids.clean_iswc(v).startswith("T"):
            print(f"  {v:<22} ISWC {'valid' if ids.is_valid_iswc(v) else 'INVALID (format or check digit)'}")
        else:
            print(f"  {v:<22} ISRC {'valid' if ids.is_valid_isrc(v) else 'INVALID (needs CC-XXX-YY-NNNNN)'}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="musicmatch")
    ap.add_argument("--catalogue", default=str(DATA / "catalogue.json"))
    ap.add_argument("--model", default=str(ROOT / "model.json"))
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("train", help="train the matcher on labelled usage lines")
    t.add_argument("--train", default=str(DATA / "train.csv"))
    e = sub.add_parser("evaluate", help="measure the matcher on held-out labelled lines")
    e.add_argument("--test", default=str(DATA / "test.csv"))
    m = sub.add_parser("match", help="match a usage report and write the results")
    m.add_argument("usage")
    m.add_argument("--out", default="out/matches.csv")
    i = sub.add_parser("check-ids", help="validate ISRC and ISWC codes")
    i.add_argument("codes", nargs="+")
    a = ap.parse_args(argv)
    try:
        return {"train": cmd_train, "evaluate": cmd_evaluate, "match": cmd_match, "check-ids": cmd_ids}[a.cmd](a)
    except (FileNotFoundError, ValueError) as err:
        print(f"Problem: {err}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
