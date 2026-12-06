# Dregthorpe Town Council (`dregthorpe-tc`)

**Dregthorpe** (North Daleshire) is a fictional, former-industrial Yorkshire market town presented as a deadpan, real-time parish council website—and operated underneath as a **data-driven discrete-event simulation**.

Rather than a static lore wiki or a hand-written comedy blog, Dregthorpe models the day-to-day operations of a small Northern English town as structured data: a spatial GIS map, a ~3,000-resident relational census, a real-time event queue, automated demographic metabolism, and editorial guardrails.

---

## The Core Idea: Treating a Fictional Town as Data

Most fictional worlds are written top-down as prose. Dregthorpe works **bottom-up from municipal records**:

| Layer | Source of Truth | What It Models |
| :--- | :--- | :--- |
| **Geography & Built Environment** | `gis/dregthorpe.gpkg`, `gis/dregthorpe.qgz` | 7,815 buildings with UPRNs and `DG1`/`DG2` addresses, roads (`A6903`, `B6680 Slack Hill`, etc.), wards, employers, and planning applications—exported to `data/map-data.js`. |
| **Population & Social Graph** | `db/dregthorpe.db` (`people`, `relationships`, `employers`) | ~2,999 living residents across ~1,238 households, 5,774 family/work/social relationships, occupations, notoriety scores, and 43 local employers. |
| **Civic & Editorial Record** | `db/dregthorpe.db` (`council_meetings`, `minute_items`, `news_*`, `noticeboard_slips`, `vital_events`, `housing_events`) | Full Council & committee minutes, local news, sport results, community noticeboard slips with expiry dates, and monthly births, deaths, and house vacancies. |
| **Narrative Memory & Rules** | `lore/TONE.md`, `THREADS.md`, `PEOPLE.md`, `TIMELINE.md`, `PLACES.md`, `IDEAS.md` | Long-running civic disputes, quiet mysteries, character rivalries, historical canon dates, and editorial voice rules. |
| **Public Website & Newsletter** | `*.html`, `data/*.js`, `editions/` | Static parish council website and monthly EmailOctopus newsletter—pure projections of the underlying database. |

Because the website is a **projection of the database**, events ripple naturally across pages the way they do in a real town: a deferred council licensing vote turns up on the noticeboard as six unused oak benches for sale; a bereavement ticks the live population counter down, posts a parish notice, and frees up a terraced house for probate clearance; acoustic complaints from the North Ward surface simultaneously in news, policing stats, and late-night traffic logs.

---

## How It Works: The Hybrid Discrete-Event Simulator (DES)

Dregthorpe runs at **real-time pace** (1 day in real life = 1 day in Dregthorpe). Nothing about the simulator is visible on the public website—it operates quietly behind the scenes via a daily clock.

```mermaid
flowchart LR
    Cron["GitHub Actions\n(Daily 06:00 UTC)"] --> Tick["scripts/tick.py"]
    Tick --> DB[("db/dregthorpe.db\nsim_events · sim_state\nsim_threads · census")]
    DB -->|Automated daily events| Auto["Expire slips · Publish vitals\nAdvance policing · Age census\nQueue causal follow-ups"]
    DB -->|1st of month| Signoff["Monthly Main Run Prep\n(Vitals + Newsletter + PR)"]
    Auto --> Lint["scripts/lint_canon.py\n(Tone & DB Guardrails)"]
    Signoff --> Lint
    Lint -->|Daily pass| Main["Auto-commit to main"]
    Lint -->|1st of month| PR["Monthly Sign-Off PR\n(Human review & merge)"]
    Main --> Email["Daily Parish Digest Email"]
    PR --> Email
```

### 1. The Hidden Event Queue (`sim_events`)
Every scheduled occurrence in the town lives as a row in `sim_events` (`scheduled_date`, `event_type`, `tier`, `status`, `parent_event_id`, `payload_json`), seeded automatically by `scripts/sim_calendar.py`:

- **1st of each month (`signoff`):** Rolls monthly births, deaths, and housing turnover (`db/vitals.py`), builds the monthly newsletter (`scripts/build_newsletter.py`), and opens a **Monthly Sign-Off Pull Request** for manual review before dispatch.
- **2nd Tuesday (`auto`):** Full Council meets at 19:00 and **causally queues** `minutes_publish` for **+2 days (2nd Thursday)** and `council_news` for **+3 days (Friday)**.
- **2nd Saturday (`auto`):** *Cuppa with a Copper* takes place outside the Post Office; on Sunday morning `data/policing.js` automatically advances to next month's 2nd Saturday.
- **Daily housekeeping (`auto`):** Retires community noticeboard slips whose `expires_on < today` (`db/noticeboard.py`) and publishes date-gated births/deaths on their actual `event_date`.
- **Quarterly (`auto`):** `scripts/demographics.py` ages children into students, students into workers, and employed residents into retirement.
- **Annual Parish Fixtures:** Computes Easter Monday (via Computus) for the **Slack Hill Scuttle Run**, the last weekend of October for the **Feast of St. Jude**, and November's annual **Bandstand Restoration Motion**.

### 2. Organic Census Promotion & Thread Cooldowns
- **`scripts/census_picker.py`** draws realistic, age- and street-appropriate residents from the ~3,000 census rows whenever a letter writer, football scorer, planning objector, or Scuttle Run winner is needed—and increments their `notoriety_score` so ordinary residents gradually become recurring townspeople.
- **`sim_threads`** mirrors `lore/THREADS.md` with `last_touched_date`, `cooldown_days`, and `never_explain` flags so storylines neither vanish nor get overused.

### 3. Live Client-Side Clock (`data/traffic.js`)
In addition to the daily backend tick, `data/traffic.js` runs in the visitor's browser on `Europe/London` time—generating perpetually bleak weather, weekday peak-hour road congestion, No. 47 bus delays, Friday chippy parking, Saturday matchday traffic, and an unmarked utility van parked near Winding House Row between `02:00` and `04:15`.

### 4. Automated Guardrails (`scripts/lint_canon.py`)
Every daily tick and every Pull Request must pass `scripts/lint_canon.py` before anything is committed or merged:
- **Weather rule:** Blocks any sunny, bright, or pleasant weather wording (Dregthorpe is always dull, overcast, damp, drizzly, sleety, or windy).
- **Ofcom drama phone ranges:** Ensures every UK phone number uses reserved drama ranges (`01632 960000–960999` or `07700 900000–900999`).
- **Vitals variety:** Prevents duplicate closing lines in the same month's birth/death notices.
- **Database integrity:** Runs `PRAGMA foreign_key_check` and verifies `data/stats.js` matches the live resident count in `db/dregthorpe.db`.
- **Mystery tripwires:** Warns if a draft attempts to explain intentionally unresolved lore (e.g., No. 14 Slag Heap Lane, the 02:15 hum, or the October Mexborough incident).

### 5. Hybrid Curation & Daily Digest
- **Day-to-day:** Fully automated via `.github/workflows/daily-tick.yml`. A daily plain-text + HTML digest email (`scripts/send_daily_digest.py`) is sent each morning summarising what happened, live parish stats, and the next 7 days on the calendar.
- **Once a month (1st):** The workflow opens a `monthly/YYYY-MM` Pull Request with a sign-off checklist (`sim/pending/YYYY-MM-monthly-signoff.md`) so the curator reviews and merges the main edition before sending the newsletter.

---

## Repository Layout

```text
dregthorpe-tc/
├── *.html                      # Static parish council pages (Home, News, Minutes, Noticeboard, Map, Policing, etc.)
├── data/                       # Exported JS data snapshots & clock-driven traffic/weather feed
├── db/
│   ├── dregthorpe.db           # Canonical SQLite database (residents, buildings, meetings, news, sim queue)
│   ├── schema.sql              # Full relational schema
│   ├── vitals.py               # Monthly births, deaths & housing turnover simulator
│   ├── noticeboard.py          # SQLite noticeboard manager, expiry runner & JS exporter
│   ├── minutes.py / news.py    # Council minutes & local news managers / JS exporters
│   └── seed.py / link_gis.py   # Census seeder & GIS-to-SQLite linker
├── gis/                        # QGIS project, GeoPackage spatial layers & map exporter
├── lore/                       # Editorial voice (TONE.md), THREADS.md, PEOPLE.md, TIMELINE.md, PLACES.md, IDEAS.md
├── scripts/
│   ├── tick.py                 # Daily discrete-event simulation runner
│   ├── sim_calendar.py         # Recurring parish calendar & annual fixture ruleset
│   ├── census_picker.py        # Census resident selector & notoriety promotion helper
│   ├── demographics.py         # Quarterly demographic ageing lifecycle
│   ├── lint_canon.py           # Automated canon, tone & DB integrity guardrail
│   ├── build_newsletter.py     # Monthly EmailOctopus HTML/TXT newsletter generator
│   └── send_daily_digest.py    # Daily SMTP parish digest emailer
├── editions/                   # Generated monthly newsletters (YYYY-MM-newsletter.html / .txt)
└── .github/workflows/
    ├── daily-tick.yml          # Daily 06:00 UTC simulation tick, auto-commit, monthly PR & digest email
    └── canon-lint.yml          # PR guardrail check
```

---

## Common Commands

```bash
# Inspect upcoming scheduled simulation events
python scripts/tick.py --status

# Preview a daily tick without changing files or database
python scripts/tick.py --date 2026-12-08 --dry-run

# Run canon & tone guardrails
python scripts/lint_canon.py

# Draw plausible residents from the census
python scripts/census_picker.py pick --preset scuttle_runner --as-of 2027-04-05

# Export noticeboard, minutes, news, or monthly newsletter
python db/noticeboard.py export --as-of 2026-12-06
python db/minutes.py export
python db/news.py export
python scripts/build_newsletter.py --month 2026-12
```

---

*Disclaimer: Dregthorpe, North Daleshire, Dregthorpe Town Council, and all residents, councillors, businesses, notices, and events in this repository are works of fiction and satire. All telephone numbers use Ofcom-reserved UK drama ranges.*
