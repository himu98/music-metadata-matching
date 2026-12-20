"""Build the sample catalogue and labelled usage files.

Everything is invented: artists, songs, writers and codes. Usage lines are
generated from the catalogue with the kinds of damage seen in real reports
(typos, missing ISRCs, "Artist - Title" in one field, live and remix tags,
featured artists, stripped accents), and each line keeps its true answer
so the matcher can be measured. A seed makes the files reproducible.

    python scripts/make_data.py
"""
from __future__ import annotations

import csv
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from musicmatch.ids import format_iswc  # noqa: E402

# (title, main artist, writers, duration, extra recordings)
# extra: ("live"|"edit"|"remix"|"remaster"|"acoustic"|"cover:<artist>"), duration
SONGS = [
    ("Don't Stop the Rain", "Mara Velde", ["M. Velde", "J. Ott"], 224, [("live", 251), ("remaster", 224)]),
    ("Home", "Mara Velde", ["M. Velde"], 198, [("acoustic", 205)]),
    ("Home", "North Lantern", ["P. Aalto", "S. Brandt"], 241, []),
    ("Night Drive", "The Linden Hours", ["L. Weber"], 263, [("edit", 212), ("live", 290)]),
    ("Night Drive Home", "Ivo Rasmussen", ["I. Rasmussen"], 187, []),
    ("Café Lumière", "Solène Baptiste", ["S. Baptiste", "A. Roux"], 201, [("remix", 233)]),
    ("Lights & Wires", "Kofi Mensah-Berg", ["K. Mensah-Berg"], 219, [("edit", 189)]),
    ("Paper Moon Avenue", "Danae Kotsis", ["D. Kotsis"], 245, []),
    ("Glass Harbour", "North Lantern", ["P. Aalto"], 276, [("live", 301)]),
    ("Zürich in July", "The Linden Hours", ["L. Weber", "M. Graf"], 232, [("cover:Yuki Arai", 214)]),
    ("Slow Fire", "Los Faroles", ["R. Ibáñez"], 208, []),
    ("Slow Fire Burning", "Brass Orchard", ["T. Hale"], 315, []),
    ("Afterglow", "Yuki Arai", ["Y. Arai"], 199, [("remix", 251), ("acoustic", 210)]),
    ("Afterglow Parade", "Danae Kotsis", ["D. Kotsis", "E. Moor"], 238, []),
    ("Two Rivers", "Ivo Rasmussen", ["I. Rasmussen", "H. Lind"], 254, []),
    ("Ninety Nine Bridges", "Brass Orchard", ["T. Hale"], 222, [("live", 260)]),
    ("Señorita Lluvia", "Los Faroles", ["R. Ibáñez", "C. Mora"], 196, []),
    ("Static Hearts", "Kofi Mensah-Berg", ["K. Mensah-Berg", "J. Ott"], 207, [("remix", 245)]),
    ("Static", "Mara Velde", ["M. Velde"], 181, []),
    ("The Last Tram", "Solène Baptiste", ["S. Baptiste"], 267, []),
    ("Last Tram to Oerlikon", "The Linden Hours", ["L. Weber"], 239, []),
    ("Copper Sky", "North Lantern", ["S. Brandt"], 228, [("edit", 199)]),
    ("Hold On, Hold Still", "Yuki Arai", ["Y. Arai", "K. Mori"], 213, []),
    ("Hold On", "Brass Orchard", ["T. Hale", "B. Kerr"], 245, []),
    ("Morgenrot", "Ivo Rasmussen", ["I. Rasmussen"], 205, [("live", 238)]),
    ("Little Avalanche", "Danae Kotsis", ["D. Kotsis"], 186, []),
    ("Salt & Silver", "Los Faroles", ["C. Mora"], 233, [("cover:Mara Velde", 221)]),
    ("Echo Valley", "Kofi Mensah-Berg", ["K. Mensah-Berg"], 248, []),
]
FEATURED = ["Ana Moreau", "DJ Kestrel", "Lio Brandt", "Sami Okoye"]
UNKNOWN = [("Home Sweet Harbour", "Pia Novak"), ("Midnight Static", "The Vaults"), ("Rain Dance", "Oskar Lind"),
           ("Golden Avenue", "Nadia Fell"), ("Echoes of July", "Rue Marlo"), ("Bright Tram", "Kai Ferro"),
           ("Silver Lining", "Juno Park"), ("River Song", "The Pines"), ("Copper Kettle", "Ida Holm"),
           ("Last Dance", "Mo Ahmed")]
VERSION_TAG = {"live": " (Live)", "edit": " (Radio Edit)", "remix": " (Club Remix)", "acoustic": " (Acoustic)"}


def build_catalogue(rng: random.Random) -> dict:
    works, recs, n = [], [], 0
    used = set()
    for title, artist, writers, dur, extras in SONGS:
        while True:
            digits = f"{rng.randrange(10**9):09d}"
            if digits not in used:
                used.add(digits)
                break
        iswc = format_iswc(digits)
        works.append({"iswc": iswc, "title": title, "writers": writers})

        def add(t, a, d):
            nonlocal n
            n += 1
            recs.append({"isrc": f"CH-X99-25-{n:05d}", "iswc": iswc, "title": t, "artist": a, "duration": d})
        add(title, artist, dur)
        for kind, d in extras:
            if kind == "remaster":
                add(f"{title} - 2019 Remaster", artist, d)
            elif kind.startswith("cover:"):
                add(title, kind.split(":", 1)[1], d)
            elif kind == "remix":
                add(f"{title} (Club Remix)", f"{artist} feat. {rng.choice(FEATURED)}", d)
            else:
                add(title + VERSION_TAG[kind], artist, d)
    return {"works": works, "recordings": recs}


def typo(s: str, rng: random.Random) -> str:
    if len(s) < 4:
        return s
    i = rng.randrange(1, len(s) - 1)
    op = rng.choice(["drop", "swap", "double"])
    if op == "drop":
        return s[:i] + s[i + 1:]
    if op == "swap":
        return s[:i] + s[i + 1] + s[i] + s[i + 2:]
    return s[:i] + s[i] + s[i:]


def strip_accents(s: str) -> str:
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def damage_title(t: str, rng: random.Random) -> str:
    if rng.random() < 0.35:
        t = rng.choice([t.upper(), t.lower(), t.title()])
    if rng.random() < 0.3:
        t = t.replace("'", "").replace(",", "")
    if rng.random() < 0.3:
        t = strip_accents(t)
    if rng.random() < 0.2:
        t = t.replace("&", "and") if "&" in t else t
    if rng.random() < 0.18:
        t = typo(t, rng)
    return t


def damage_artist(a: str, rng: random.Random) -> str:
    if rng.random() < 0.3:
        a = a.upper()
    if rng.random() < 0.25:
        a = strip_accents(a)
    if a.startswith("The ") and rng.random() < 0.5:
        a = a[4:]
    if rng.random() < 0.1:
        a = typo(a, rng)
    return a


def make_usage(cat: dict, n: int, rng: random.Random, prefix: str) -> list[dict]:
    rows = []
    recs = cat["recordings"]
    works = {w["iswc"]: w for w in cat["works"]}
    for i in range(n):
        source = rng.choice(["radio", "radio", "dsp", "setlist"])
        uid = f"{prefix}{i + 1:04d}"
        roll = rng.random()
        if roll < 0.1:  # song not in the catalogue
            t, a = rng.choice(UNKNOWN)
            rows.append({"usage_id": uid, "source": source, "title": damage_title(t, rng), "artist": damage_artist(a, rng),
                         "isrc": "", "duration_sec": str(rng.randint(170, 300)), "true_iswc": "", "true_isrc": ""})
            continue
        r = rng.choice(recs)
        title, artist, true_isrc = r["title"], r["artist"], r["isrc"]
        if source == "setlist" and rng.random() < 0.5:
            # performed live, no recording in the catalogue for this performance
            base = works[r["iswc"]]["title"]
            title, true_isrc = base + rng.choice([" (Live)", " - Live", " [live]"]), ""
            orig = next(x for x in recs if x["iswc"] == r["iswc"])
            artist = orig["artist"]
            if any(x["iswc"] == r["iswc"] and "(Live)" in x["title"] for x in recs):
                true_isrc = next(x["isrc"] for x in recs if x["iswc"] == r["iswc"] and "(Live)" in x["title"])
        if source == "setlist" and rng.random() < 0.08:
            # a cover nobody registered: right song, different performer
            artist, true_isrc = rng.choice(["Pia Novak", "The Vaults", "Kai Ferro"]), ""
        title = damage_title(title, rng)
        artist = damage_artist(artist, rng)
        if rng.random() < 0.12 and source != "setlist":
            title, artist = f"{artist} - {title}", ""
        isrc = ""
        if source in ("radio", "dsp") and true_isrc and rng.random() < (0.55 if source == "dsp" else 0.3):
            isrc = true_isrc.replace("-", "") if rng.random() < 0.5 else true_isrc
            if rng.random() < 0.08:
                isrc = typo(isrc, rng)  # mistyped code that no longer matches
        dur = r["duration"] + rng.randint(-3, 3)
        rows.append({"usage_id": uid, "source": source, "title": title, "artist": artist, "isrc": isrc,
                     "duration_sec": "" if source == "setlist" or rng.random() < 0.15 else str(dur),
                     "true_iswc": r["iswc"], "true_isrc": true_isrc})
    return rows


def write_csv(path: Path, rows: list[dict], labelled: bool = True) -> None:
    cols = ["usage_id", "source", "title", "artist", "isrc", "duration_sec"] + (["true_iswc", "true_isrc"] if labelled else [])
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def main() -> None:
    cat = build_catalogue(random.Random(2026))
    (ROOT / "data").mkdir(exist_ok=True)
    (ROOT / "data" / "catalogue.json").write_text(json.dumps(cat, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    write_csv(ROOT / "data" / "train.csv", make_usage(cat, 600, random.Random(1), "TR"))
    write_csv(ROOT / "data" / "test.csv", make_usage(cat, 300, random.Random(2), "TE"))
    (ROOT / "data" / "usage").mkdir(exist_ok=True)
    write_csv(ROOT / "data" / "usage" / "festival_week_report.csv", make_usage(cat, 40, random.Random(3), "FW"), labelled=False)
    print(f"{len(cat['works'])} works, {len(cat['recordings'])} recordings, 600 train, 300 test, 40 demo lines")


if __name__ == "__main__":
    main()
