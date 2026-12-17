# Dregthorpe — Tone, Style & House Rules

## Core Voice
- **Dry, understated Northern English parish realism.** Think a real Yorkshire town council website, a photocopied parish magazine, or a weary local paper—not a comedy sketch.
- **Dark, not overtly silly.** Bleakness, petty corruption, decline, and quiet unease should sit *between the lines*, delivered completely deadpan. Never wink at the camera, never over-explain a joke, and never make things cartoonish.
- **Specific and mundane over wacky.** A shutter that sticks in cold weather, a damp cellar warning, an unexplained date range (`1974–2011`), or an ID check introduced "since 2022" carries more weight than a loud punchline.
- **Let the reader join the dots.** Do not write long narrative backstories when a single dry parenthetical or footnote does the job.

## What to Avoid
- Over-polished marketing copy or literary prose where plain, slightly clunky local phrasing belongs (especially in trade adverts and notices).
- Explaining the joke (e.g. don't spell out *why* Albert Crump won't work at No. 14 Slag Heap Lane, or *what* happened at Mexborough in October).
- Cartoonish / fantastical escalation—keep the uncanny strictly low-key, municipal, and plausible (a 02:15 hum, a bricked-up void, a warm floor by the coal chute).

## Practical & Safety Rules
- **Ethnicity & Cultural Respect:** Demographics should roughly reflect a real former South/West Yorkshire town (ONS census proportions) with culturally coherent names and respectful funeral/family customs. **Ethnicity is never an issue, plot factor, or source of humour—it must never, ever be used in a comedy context.**
- **Weather is NEVER good.** Dregthorpe only gets *dull, very dull, overcast, low cloud, drizzle, rain, sleet, hill mist, damp, or windy*. Never sunny, bright, pleasant, or nice—even in summer.
- **Phone numbers MUST use Ofcom-reserved UK drama ranges** (never real area codes like `01226` or live mobile prefixes):
  - Landlines: `01632 960000` – `01632 960999` (Dregthorpe's fictional STD code: `01632`)
  - Mobiles: `07700 900000` – `07700 900999`
- **Privacy & Domain Rule:** NEVER include the owner's GitHub URL (`github.io` / `github.com`) or real name in any public page, newsletter, or social post without explicit confirmation. Always use **`https://dregthorpetowncouncil.org.uk`**.
- **Canon consistency:**
  - Always check `db/dregthorpe.db` (or `db/seed.py`) for existing residents, councillors, occupations, and businesses before inventing new names.
  - Check `lore/THREADS.md` and `lore/TIMELINE.md` so dates, vote counts, and ongoing disputes stay consistent.
  - Current in-universe date baseline: **December 2026**.

## Parish Trade Adverts (`directory.html` / `data/traders.js`)
- Inspired by real Yorkshire parish magazine back pages: boxy, unpretentious, slightly cramped, mixed typography, short bullet lists, occasional colour photos.
- Keep copy flat, practical, and slightly awkward—the way a local tradesperson actually types an advert.

## Births & Deaths Notices (`db/vitals.py` / `data/noticeboard.js`)
- Never let two notices in the same month share the same template, venue, or closing line.
- Keep them grounded and recognisable as real parish notices, but **not too straight or grimly real**: include one small, dry, understated touch of dark or blunt Yorkshire humour per notice (e.g. a terse family caveat, a pub buffet limit, a lychgate loudhailer mention, or a quick house-clearance aside)—never slapstick or overly cruel.

