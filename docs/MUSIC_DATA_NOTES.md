# Notes on the data problem

## Works and recordings

A **work** is the song as written: melody and lyrics, owned by its writers and
publishers, identified by an **ISWC** (T-123.456.789-C). A **recording** is one
performance of it, owned by whoever paid for the recording, identified by an
**ISRC** (CH-X99-25-00001). One work can have many recordings: the album
version, a radio edit, a remix, a live album, a cover by another artist.

Performance royalties follow the work. So when a radio station or a festival
reports that a song was played, the first question is which work it was. The
recording matters too, for neighbouring rights, but a live performance or an
unregistered cover may have no recording in any catalogue, and the work can
still be paid correctly.

## Why reports are messy

| Source | What usually goes wrong |
|---|---|
| Radio logs | ISRC often missing or mistyped. Titles in capitals. "Artist - Title" in one field. Remaster and edit tags |
| DSP reports | Better ISRC coverage, but featured artists folded into the artist field ("X feat. Y") |
| Setlists | Typed by tour staff. No codes, no durations, short titles, "(Live)" in different forms, songs the band covered |

Exact lookups only find the clean lines. In the sample test set, a lookup by
ISRC or identical title and artist finds 63% of the songs.

## How the matcher decides

1. **Normalise.** Fold case and accents, `&` to `and`, drop apostrophes. Split
   the version off the title (live, remix, edit, acoustic) and ignore remaster
   tags, which are the same performance. Pull out featured artists. Split
   "Artist - Title" when the artist field is empty.
2. **Block.** Only compare against catalogue recordings that share a word or a
   three-letter piece of the title. A typo can break every word, so the
   three-letter pieces are the safety net. A valid ISRC found in the catalogue
   is always a candidate.
3. **Score.** Nine features per candidate (title similarity three ways, artist
   similarity, duration, ISRC match, version difference) into a logistic
   regression. Small enough that every weight can be read and explained.
4. **Decide per work.** Take the best recording of each work. Auto-accept when
   the score is high and clearly ahead of the next work. Send to review when
   two works are close (two songs called "Home" and no artist), or when the
   performer isn't one we know and there's no ISRC (probably a cover). No
   match when nothing scores well.
5. **Attach a recording only when it fits.** Same version and same performer,
   or a matching ISRC. Otherwise the line is a work-level match and says so.

## What would change with real data

- Hand-label a few hundred lines from real reports. The sample numbers come
  from generated data with the same kinds of damage the model was trained on,
  so they're an upper bound, not a promise.
- Writers and publishers as features, for cue sheets and setlists that list them.
- Language-aware normalisation (articles in German, French, Spanish titles).
- Medleys: one setlist line that covers two or three works.
- Feedback loop: reviewer decisions become new training lines.
- Store results in the tables in `sql/schema.sql`, with the model version on
  every match so a change in the model can be traced in the payouts.
