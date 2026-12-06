# Dregthorpe Town Council — Curator User Guide

This is your practical handbook for running **Dregthorpe** day-to-day, updating its lore privately, and signing off the monthly newsletter.

---

## 1. Your Routine at a Glance

| Cadence | What Happens | What You Need to Do |
| :--- | :--- | :--- |
| **Every Morning (06:00 UTC)** | GitHub Actions runs `scripts/tick.py`, checks `scripts/lint_canon.py`, auto-commits any automated changes, and emails `robgrant7@gmail.com`. | **Read your daily digest email** (no action required). |
| **Every Thursday** | Automatic Noticeboard update: retires expired slips, pins a fresh Small Ad / For Sale slip from a real census resident, refreshes **Birthdays This Week** from `db/dregthorpe.db`, and syncs **Births & Deaths**. | **Nothing** — runs automatically and shows up in Thursday's digest. |
| **2nd Tuesday / Thu / Fri** | Full Council meets Tuesday → automatically queues **Minutes** for Thursday and **Council News** for Friday. | Optional: review/expand the brief in `sim/pending/` if you want to add custom council drama. |
| **2nd Saturday → Sunday** | *Cuppa with a Copper* takes place Saturday → Sunday morning automatically advances the next drop-in date in `data/policing.js`. | **Nothing** — runs automatically. |
| **1st of Every Month** | Monthly main run prepares vitals, housing turnover, and newsletter, then opens a **Monthly Sign-Off Pull Request** (`monthly/YYYY-MM`) and emails you `ACTION REQUIRED`. | **Review & merge the PR**, then send `editions/YYYY-MM-newsletter.html` via EmailOctopus. |

---

## 2. Reading & Updating Lore (Private Lore Explorer)

Your town's voice, ongoing plots, and rules live in `lore/*.md`. You can read and edit them from any browser using the **Private Lore Explorer** (`lore-explorer/`), which is locked strictly to **`robgrant7@gmail.com`** via Google Sign-In.

### What Each Lore File Controls
- **`lore/TONE.md`** — Editorial voice, deadpan rules, bleak weather rule, Ofcom drama phone ranges (`01632 960xxx` / `07700 900xxx`).
- **`lore/THREADS.md`** — Long-running disputes, mysteries (*02:15 hum*, *No. 14 Slag Heap Lane*), and annual fixtures (*Slack Hill Scuttle Run*, *Feast of St. Jude*).
- **`lore/PEOPLE.md`** — Named residents, councillors, rivalries, and emerging resident stories.
- **`lore/TIMELINE.md`** — Canonical historical dates (keeps all future articles consistent).
- **`lore/PLACES.md`** — Streets, landmarks, and local venues.
- **`lore/IDEAS.md`** — Two sections:
  - **Raw Scratchpad:** Brainstorms (never published automatically).
  - **Approved Queue:** Ready-to-use ideas (at most 1 drawn per monthly run, then ticked off `- [x]`).

### Editing in the Lore Explorer
1. Open your deployed Lore Explorer URL and click **Sign in with Google** (`robgrant7@gmail.com`).
2. Select any `.md` file from the left sidebar.
3. Switch between **Read**, **Split**, and **Edit** views.
4. Make your edits, optionally enter a short commit message, and click **Save & Commit** (or press `Ctrl+S`).
5. Your change is committed directly to `main` on `robgrant7/dregthorpe-tc`—the next daily tick and agent session immediately pick it up.

*(First-time deploy takes 5 minutes: see [`lore-explorer/README.md`](lore-explorer/README.md).)*

---

## 3. Your Monthly Sign-Off (1st of Each Month)

On the 1st of the month, you will receive an email with subject:
> **`[Dregthorpe] ACTION REQUIRED: Monthly Sign-Off — YYYY-MM`**

1. Click the **Open Sign-Off PR** link in the email.
2. Check the checklist in the PR description (`sim/pending/YYYY-MM-monthly-signoff.md`):
   - Review the simulated births, deaths, and housing turnover.
   - If you want to draft fresh council minutes, lead local news, or draw 1 item from `lore/IDEAS.md`, check out the `monthly/YYYY-MM` branch (or ask Antigravity to polish the monthly edition on that branch).
   - Confirm the **Dregthorpe Canon & Tone Linter** check on the PR is green.
3. Click **Merge pull request** on GitHub.
4. Open `editions/YYYY-MM-newsletter.html`, copy the HTML into **EmailOctopus**, and dispatch to subscribers.

---

## 4. Guardrails & Safety Nets

Every automated daily tick and every Pull Request runs **`python scripts/lint_canon.py`**. If any check fails, the commit is blocked automatically:
- **No sunny weather:** Rejects `sunny`, `sunshine`, `glorious weather`, `blue skies`, etc.
- **Ofcom phone numbers only:** Rejects any real UK area code or mobile prefix (only `01632 960xxx` and `07700 900xxx` allowed).
- **No duplicate vitals closers:** Ensures no two birth/death notices in the same month end with the same sentence.
- **Database integrity:** Verifies SQLite foreign keys and checks that `data/stats.js` matches the live resident count in `db/dregthorpe.db`.
- **Mystery tripwires:** Warns if a draft accidentally tries to explain `No. 14 Slag Heap Lane`, `Mexborough`, or the `02:15` North Ward hum.

---

## 5. Testing & Local Commands

### Trigger a Manual Run on GitHub
Go to **Actions → Dregthorpe Daily Tick → Run workflow**:
- Leave **date** blank for today, or type any date (`YYYY-MM-DD`) to test a specific day.
- Tick **Dry run only** to preview what would happen without committing or emailing.

### Useful Local Commands
```bash
# See upcoming scheduled events in the parish calendar
python scripts/tick.py --status

# Preview any date without changing files or database
python scripts/tick.py --date 2026-12-10 --dry-run

# Manually re-export the Community Noticeboard (including Birthdays This Week & Births/Deaths)
python db/noticeboard.py export --as-of 2026-12-10

# Run the canon & tone guardrail linter
python scripts/lint_canon.py

# Pick a real resident from the census (e.g. for a letter or Scuttle Run winner)
python scripts/census_picker.py pick --preset scuttle_runner --as-of 2027-04-05

# Build the monthly EmailOctopus newsletter
python scripts/build_newsletter.py --month 2027-01
```
