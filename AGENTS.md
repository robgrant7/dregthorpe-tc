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
- **Strict Privacy & Anonymity Rule:** NEVER publish, post, or include the repository owner's GitHub URL (`*.github.io` / `github.com/...`) or actual real name anywhere in public site pages, newsletters, X/social posts, or in-universe copy without explicit user confirmation. Always use the canonical public domain **`https://dregthorpetowncouncil.org.uk`**.
- Keep demographics roughly realistic for Yorkshire and culturally respectful; **never** make ethnicity an issue, plot factor, or comedy element.

## Monthly Main Update Process
When running a monthly edition update (`YYYY-MM`):
1. **Vitals, Housing & Live Stats:** Run `python db/vitals.py simulate --month YYYY-MM` and `python db/vitals.py sync-noticeboard --month YYYY-MM` to record monthly births, deaths, and housing turnover (vacancies, re-occupations, occasional HMO applications) in `db/dregthorpe.db`, refresh **Births & Deaths** in `data/noticeboard.js`, and update `data/stats.js`.
2. **Parish Map Sync:** If `planning_applications` or `employers` changed, run `python gis/export_map.py` to refresh `data/map-data.js`.
3. **Council Minutes & Local News:** Check `lore/THREADS.md` (including Annual Parish Calendar fixtures: Easter Scuttle Run, October Feast of St. Jude) and draw at most **1 item** from `lore/IDEAS.md` Approved Queue; update and export `python db/minutes.py export` and `python db/news.py export`.
4. **Community Noticeboard:** Rotate out expired slips and add 3–5 fresh notices across Small Ads, Lost & Found, Clubs & Events, and Services & Trades in `data/noticeboard.js`.
5. **Neighbourhood Policing:** Refresh `data/policing.js` with the new month's occurrence log, beat figures, and next *Cuppa with a Copper* date.
6. **What's On Reviews:** Add 1–2 understated new visitor reviews in `data/whats-on.js` (e.g. Dregthorpe Leisure Centre or Dregthorpe Mince Museum), keeping the dry, realistic tone.
7. **Local Traders (Quarterly / As Needed):** Update the `edition` stamp in `data/traders.js` each quarter and add any newly promoted local business advert (linked via `db/link_gis.py`).
8. **EmailOctopus Dispatch:** Run `python scripts/build_newsletter.py --month YYYY-MM` to generate `editions/YYYY-MM-newsletter.html` and `.txt`.
9. **Update Lore Memory:** Log new threads, character developments, annual winners, or dates in `lore/THREADS.md`, `lore/PEOPLE.md`, and `lore/TIMELINE.md`, and tick off (`- [x]`) any used item in `lore/IDEAS.md`.

## Daily Discrete-Event Simulation (DES) & Guardrails
Dregthorpe runs in real time via a hidden discrete-event queue (`sim_events`, `sim_state`, `sim_threads`, `noticeboard_slips`) in `db/dregthorpe.db`, driven daily at 06:00 UTC by `.github/workflows/daily-tick.yml`:
- **Daily runner:** `python scripts/tick.py` (supports `--date YYYY-MM-DD`, `--dry-run`, `--status`, `--complete ID --thread SLUG`).
- **Automated daily updates:** Expires noticeboard slips (`db/noticeboard.py`), publishes date-gated births/deaths (`db/vitals.py --as-of`), advances *Cuppa with a Copper* after the 2nd Saturday, runs quarterly demographics (`scripts/demographics.py`), and records 2nd Tuesday Full Council meetings (causally queuing +2 day minutes and +3 day council news).
- **Manual sign-off gate:** On the 1st of each month (`monthly_signoff_prep`), the GitHub Action opens a **Pull Request** (`monthly/YYYY-MM`) with the checklist in `sim/pending/YYYY-MM-monthly-signoff.md` so the monthly main run and newsletter are manually signed off before merge/dispatch.
- **Canon & tone guardrails:** Always run `python scripts/lint_canon.py` before committing. It enforces the weather rule, Ofcom drama phone ranges, vitals closing-line uniqueness, DB foreign-key/stats integrity, and mystery tripwires.
- **Census promotion:** Use `python scripts/census_picker.py pick --preset <preset>` to draw plausible residents from `db/dregthorpe.db` and `promote --person-id ID` when ordinary residents enter canon.
