# Dregthorpe Town Council — Agent Instructions

This repository is the fictional parish website and worldbuilding project for **Dregthorpe** (North Daleshire).

## Before Writing Any In-Universe Content
Before drafting or editing news articles, council minutes, community notices, trader adverts, or reviews:
1. Read `lore/TONE.md` for editorial voice, visual style, and phone-number rules.
2. Read `lore/THREADS.md`, `lore/PEOPLE.md`, and `lore/TIMELINE.md` to stay consistent with ongoing stories, character arcs, and dates.
3. Check `db/dregthorpe.db` (or `db/seed.py`) for canonical residents, councillors, occupations, and local businesses rather than inventing conflicting names.
4. In `lore/IDEAS.md`, **Raw Scratchpad** items are strictly non-canon (never publish unless asked); **Approved Queue** items may be drawn at most **1 per monthly run**, then ticked off (`- [x]`) and logged in `lore/THREADS.md` / `lore/PEOPLE.md`.

## Keeping Lore Up to Date
- Whenever a new recurring motif, character arc, unexplained incident, historical date, or notable place detail is added to the site, log a brief entry in `lore/THREADS.md`, `lore/PEOPLE.md`, `lore/TIMELINE.md`, or `lore/PLACES.md`.
- Always use **Ofcom-reserved UK drama phone ranges** (`01632 960000`–`01632 960999` for landlines, `07700 900000`–`07700 900999` for mobiles). Never use real UK area codes or mobile prefixes.
- Keep demographics roughly realistic for Yorkshire and culturally respectful; **never** make ethnicity an issue, plot factor, or comedy element.

## Monthly Main Update Process
When running a monthly edition update (`YYYY-MM`):
1. Run `python db/vitals.py simulate --month YYYY-MM` and `python db/vitals.py sync-noticeboard --month YYYY-MM` to record random monthly births and deaths in `db/dregthorpe.db` and refresh the **Births & Deaths** section in `data/noticeboard.js`.
2. Export updated council minutes (`python db/minutes.py export`) and local news (`python db/news.py export`).
3. Build the EmailOctopus-ready monthly dispatch (`python scripts/build_newsletter.py --month YYYY-MM`) into `editions/YYYY-MM-newsletter.html`.
4. Log any new recurring threads or dates in `lore/THREADS.md` and `lore/TIMELINE.md`.
