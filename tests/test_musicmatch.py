import contextlib
import csv
import io
import sqlite3
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from musicmatch import ids
from musicmatch.__main__ import main
from musicmatch.catalogue import Catalogue
from musicmatch.matcher import evaluate, load_usage, match_line, training_pairs
from musicmatch.model import Model
from musicmatch.normalize import fold, parse

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
CAT = Catalogue.load(DATA / "catalogue.json")
MODEL = Model.load(ROOT / "model.json")


def run_cli(*args):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        code = main(list(args))
    return code, buf.getvalue()


class IdTests(unittest.TestCase):
    def test_isrc(self):
        self.assertTrue(ids.is_valid_isrc("CH-X99-25-00001"))
        self.assertTrue(ids.is_valid_isrc("chx992500001"))
        self.assertFalse(ids.is_valid_isrc("CH-X99-25-0001"))
        self.assertFalse(ids.is_valid_isrc(""))

    def test_iswc_check_digit(self):
        self.assertEqual(ids.format_iswc("034524680"), "T-034.524.680-1")
        self.assertTrue(ids.is_valid_iswc("T-034.524.680-1"))
        self.assertFalse(ids.is_valid_iswc("T-034.524.680-2"))
        self.assertTrue(all(ids.is_valid_iswc(w) for w in CAT.works))


class NormalizeTests(unittest.TestCase):
    def test_fold(self):
        self.assertEqual(fold("Café  Lumière!"), "cafe lumiere")
        self.assertEqual(fold("Lights & Wires"), "lights and wires")
        self.assertEqual(fold("DON'T"), "dont")

    def test_versions_and_featured(self):
        p = parse("Afterglow (Club Remix) feat. DJ Kestrel", "Yuki Arai")
        self.assertEqual((p.title, p.version, p.featured), ("afterglow", "remix", ["dj kestrel"]))
        self.assertEqual(parse("Night Drive - Live", "The Linden Hours").version, "live")
        self.assertEqual(parse("Night Drive [live]", "x").version, "live")
        self.assertEqual(parse("Don't Stop the Rain - 2019 Remaster", "x").version, "")
        self.assertEqual(parse("Cafe Lumiere", "SOLENE BAPTISTE FEAT.ANA MOREAU").featured, ["ana moreau"])

    def test_artist_in_title_field(self):
        p = parse("Mara Velde - Dont Stop The Rain", "")
        self.assertEqual((p.artist, p.title), ("mara velde", "dont stop the rain"))

    def test_with_is_not_a_featured_marker(self):
        self.assertEqual(parse("Dancing with Ghosts", "x").title, "dancing with ghosts")

    def test_leading_the_dropped_from_artist(self):
        self.assertEqual(parse("x", "The Linden Hours").artist, "linden hours")


class ModelTests(unittest.TestCase):
    def test_training_is_reproducible(self):
        X, y = training_pairs(load_usage(DATA / "train.csv")[:150], CAT)
        a, b = Model().fit(X, y, epochs=60), Model().fit(X, y, epochs=60)
        self.assertEqual(a.weights, b.weights)

    def test_title_and_artist_push_scores_up(self):
        w = dict(zip(__import__("musicmatch.features", fromlist=["FEATURES"]).FEATURES, MODEL.weights))
        self.assertGreater(w["title_grams"], 0)
        self.assertGreater(w["artist_ratio"], 0)

    def test_save_and_load(self):
        with tempfile.TemporaryDirectory() as d:
            MODEL.save(Path(d) / "m.json")
            self.assertEqual(Model.load(Path(d) / "m.json").bias, round(MODEL.bias, 4))


class HardCaseTests(unittest.TestCase):
    def setUp(self):
        self.rows = {r["usage_id"]: r for r in load_usage(DATA / "hard_cases.csv")}

    def m(self, uid):
        return match_line(self.rows[uid], CAT, MODEL)

    def test_same_title_decided_by_artist(self):
        for uid in ("HC01", "HC02"):
            self.assertEqual(self.m(uid).decision, "auto")
            self.assertEqual(self.m(uid).iswc, self.rows[uid]["true_iswc"])

    def test_same_title_no_artist_goes_to_review(self):
        self.assertEqual(self.m("HC03").decision, "review")

    def test_unregistered_cover_goes_to_review_with_right_work(self):
        m = self.m("HC08")
        self.assertEqual((m.decision, m.iswc, m.isrc), ("review", self.rows["HC08"]["true_iswc"], ""))
        self.assertIn("cover", m.reason)

    def test_unknown_song_not_matched(self):
        self.assertEqual(self.m("HC09").decision, "none")

    def test_isrc_picks_the_live_recording(self):
        m = self.m("HC10")
        self.assertEqual(ids.clean_isrc(self.rows["HC10"]["isrc"]), m.isrc)

    def test_every_hard_case_is_right_or_reviewed(self):
        for uid, r in self.rows.items():
            m = self.m(uid)
            if m.decision == "auto":
                self.assertEqual(m.iswc, r["true_iswc"], uid)


class EvaluationTests(unittest.TestCase):
    def test_held_out_numbers(self):
        r = evaluate(load_usage(DATA / "test.csv"), CAT, MODEL)
        self.assertGreaterEqual(r["auto_precision"], 0.99)
        self.assertGreaterEqual(r["auto_recall"], 0.85)
        self.assertGreater(r["auto_recall"], r["baseline_recall"] + 0.2)
        self.assertEqual(r["unknown_auto_matched"], 0)
        self.assertGreaterEqual(r["recording_accuracy"], 0.95)


class SqlTests(unittest.TestCase):
    def test_schema_and_views(self):
        db = sqlite3.connect(":memory:")
        db.executescript((ROOT / "sql" / "schema.sql").read_text(encoding="utf-8"))
        db.executemany("INSERT INTO works VALUES (?, ?)", [(w.iswc, w.title) for w in CAT.works.values()])
        db.executemany("INSERT INTO recordings VALUES (?, ?, ?, ?, ?)",
                       [(r.isrc, r.iswc, r.title, r.artist, r.duration) for r in CAT.recordings])
        now = datetime.now(timezone.utc).isoformat()
        for row in load_usage(DATA / "hard_cases.csv"):
            db.execute("INSERT INTO usage_lines VALUES (?, 'hard-cases', ?, ?, ?, ?, ?)",
                       (row["usage_id"], row["source"], row["title"], row["artist"], row["isrc"],
                        int(row["duration_sec"]) if row["duration_sec"] else None))
            m = match_line(row, CAT, MODEL)
            db.execute("INSERT INTO matches VALUES (?, ?, ?, ?, ?, ?, 'test', ?)",
                       (m.usage_id, m.decision, m.iswc or None, m.isrc or None, m.score, m.reason, now))
        queue = db.execute("SELECT usage_id FROM review_queue").fetchall()
        self.assertIn(("HC08",), queue)
        # two different songs called "Home": counted separately, one play each
        homes = db.execute("SELECT plays FROM plays_per_work WHERE title = 'Home'").fetchall()
        self.assertEqual(sorted(homes), [(1,), (1,)])
        with self.assertRaises(sqlite3.IntegrityError):
            db.execute("INSERT INTO matches VALUES ('HC01', 'maybe', NULL, NULL, 0, '', 't', ?)", (now,))


class CliTests(unittest.TestCase):
    def test_match_writes_csv(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "m.csv"
            code, text = run_cli("match", str(DATA / "usage" / "festival_week_report.csv"), "--out", str(out))
            self.assertEqual(code, 0)
            self.assertIn("Review queue", text)
            with open(out, encoding="utf-8") as fh:
                self.assertEqual(len(list(csv.DictReader(fh))), 40)

    def test_check_ids_and_bad_file(self):
        code, text = run_cli("check-ids", "CH-X99-25-00001", "T-034.524.680-2")
        self.assertIn("INVALID", text)
        self.assertEqual(run_cli("match", "does-not-exist.csv")[0], 2)

    def test_evaluate_runs(self):
        code, text = run_cli("evaluate")
        self.assertEqual(code, 0)
        self.assertIn("Exact lookup", text)


if __name__ == "__main__":
    unittest.main()
