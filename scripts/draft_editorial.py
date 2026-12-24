"""
Dregthorpe Town Council — Automated Editorial Writer (Gemini API).

Processes `drafted` editorial & monthly sign-off events in `sim_events`
(created by `scripts/tick.py`) by calling the Gemini REST API (zero external
Python dependencies — stdlib `urllib.request` only) grounded in:
  - `lore/TONE.md`
  - `lore/THREADS.md`
  - `lore/PEOPLE.md`
  - `lore/TIMELINE.md`
  - `lore/PLACES.md`
  - `lore/IDEAS.md` (Approved Queue ONLY — strictly never Raw Scratchpad)
  - Canonical census residents from `db/dregthorpe.db`

Supported event types:
  - `minutes_publish`      -> Full Council minutes in `db/dregthorpe.db` + `data/minutes.js`
  - `council_news`         -> Post-council *Chronicle* report + sport/briefs in `db/dregthorpe.db` + `data/news.js`
  - `annual_scuttle_run`   -> Easter Monday Scuttle Run report in `data/news.js`
  - `annual_feast_st_jude` -> October Feast of St. Jude report in `data/news.js`
  - `monthly_signoff_prep` -> Full monthly edition:
                              1) 1 Approved Queue item ticked off in `lore/IDEAS.md`
                              2) News edition (articles, bleak weather, sport, briefs) -> `data/news.js`
                              3) 2-3 fresh community noticeboard slips -> `data/noticeboard.js`
                              4) Refreshed monthly beat stats & incidents -> `data/policing.js`
                              5) 1-2 understated visitor reviews -> `data/whats-on.js`
                              6) Newsletter build (`scripts/build_newsletter.py`)

Guardrails:
  - Runs `scripts/lint_canon.py` text checks on generated output BEFORE writing
    to DB/files; retries once with error feedback if a guardrail trips.
  - Exits cleanly (code 0) if `GEMINI_API_KEY` is unset so deterministic daily
    ticks never fail.

Usage:
  python scripts/draft_editorial.py --date 2026-12-16
  python scripts/draft_editorial.py --date 2026-12-16 --dry-run
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import pathlib
import re
import sqlite3
import subprocess
import sys
import urllib.error
import urllib.request
from typing import Any
from zoneinfo import ZoneInfo

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "db"))

import census_picker  # noqa: E402
import lint_canon  # noqa: E402
import minutes as minutes_mod  # noqa: E402
import news as news_mod  # noqa: E402
import noticeboard as nb_mod  # noqa: E402
import report_it_sim  # noqa: E402
import weather_sim  # noqa: E402

DEFAULT_DB = ROOT / "db" / "dregthorpe.db"
POLICING_JS = ROOT / "data" / "policing.js"
WHATS_ON_JS = ROOT / "data" / "whats-on.js"
TRADERS_JS = ROOT / "data" / "traders.js"
IDEAS_MD = ROOT / "lore" / "IDEAS.md"
TIMELINE_MD = ROOT / "lore" / "TIMELINE.md"
PEOPLE_MD = ROOT / "lore" / "PEOPLE.md"
PENDING_DIR = ROOT / "sim" / "pending"

DEFAULT_MODEL = "gemini-2.5-flash"

MONTH_NAMES = [
    "", "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]


def uk_today() -> datetime.date:
    try:
        return datetime.datetime.now(ZoneInfo("Europe/London")).date()
    except Exception:
        return datetime.date.today()


def get_conn(db_path: pathlib.Path = DEFAULT_DB) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def load_lore_context() -> str:
    """Assemble core canon files for the Gemini system instruction."""
    parts: list[str] = []
    for rel in ("lore/TONE.md", "lore/THREADS.md", "lore/PEOPLE.md", "lore/TIMELINE.md", "lore/PLACES.md"):
        p = ROOT / rel
        if p.exists():
            parts.append(f"=== {rel} ===\n{p.read_text(encoding='utf-8').strip()}")
    return "\n\n".join(parts)


def get_approved_queue_items() -> list[dict[str, Any]]:
    """Return unchecked `- [ ]` items ONLY from the Approved Queue section of lore/IDEAS.md."""
    if not IDEAS_MD.exists():
        return []
    lines = IDEAS_MD.read_text(encoding="utf-8").splitlines()
    in_approved = False
    items: list[dict[str, Any]] = []
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("## Approved Queue"):
            in_approved = True
            continue
        if in_approved and stripped.startswith("## "):
            # Reached Future Traders or Raw Scratchpad — stop immediately
            break
        if in_approved and stripped.startswith("- [ ] "):
            items.append({"line_index": idx, "raw": line, "text": stripped[6:].strip()})
    return items


def tick_off_idea(line_index: int) -> bool:
    """Mark a specific Approved Queue line `- [ ]` -> `- [x]` in lore/IDEAS.md."""
    if not IDEAS_MD.exists():
        return False
    lines = IDEAS_MD.read_text(encoding="utf-8").splitlines(keepends=True)
    if 0 <= line_index < len(lines) and "- [ ] " in lines[line_index]:
        lines[line_index] = lines[line_index].replace("- [ ] ", "- [x] ", 1)
        IDEAS_MD.write_text("".join(lines), encoding="utf-8")
        return True
    return False


def eligible_threads(conn: sqlite3.Connection, as_of: datetime.date, limit: int = 3) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT slug, title, category, last_touched_date, cooldown_days, never_explain, notes
        FROM sim_threads
        WHERE status = 'active'
        ORDER BY COALESCE(last_touched_date, '2000-01-01') ASC
        """
    ).fetchall()
    ready: list[dict[str, Any]] = []
    for r in rows:
        if r["last_touched_date"]:
            last_d = datetime.date.fromisoformat(r["last_touched_date"])
            if (as_of - last_d).days < int(r["cooldown_days"]):
                continue
        ready.append(dict(r))
        if len(ready) >= limit:
            break
    return ready


def check_text_guardrails(payload: Any) -> list[str]:
    """Validate generated JSON content against lint_canon rules before persisting."""
    blob = json.dumps(payload, ensure_ascii=False)
    issues: list[str] = []
    for m in lint_canon.FORBIDDEN_WEATHER_RE.finditer(blob):
        issues.append(f"Forbidden sunny/pleasant weather term: '{m.group(0)}'")
    for m in lint_canon.UK_PHONE_RE.finditer(blob):
        prefix, sub = m.group(1), m.group(2)
        if not lint_canon.is_ofcom_drama_number(prefix, sub):
            issues.append(f"Non-Ofcom UK phone number: '{m.group(0)}' (must be 01632 960xxx or 07700 900xxx)")
    for m in lint_canon.FORBIDDEN_SPY_VOCAB_RE.finditer(blob):
        issues.append(f"Forbidden overt spy/thriller term: '{m.group(0)}'")
    for m in lint_canon.NEVER_EXPLAIN_RE.finditer(blob):
        issues.append(f"Possible explanation near never-explain motif: '{m.group(0)[:80]}'")
    return issues


def call_gemini_json(
    api_key: str,
    model: str,
    system_instruction: str,
    user_prompt: str,
    temperature: float = 0.75,
) -> dict[str, Any]:
    """Call Gemini generateContent REST endpoint and return parsed JSON."""
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    body = {
        "system_instruction": {"parts": [{"text": system_instruction}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "temperature": temperature,
        },
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Gemini API HTTP {exc.code}: {err_body[:400]}") from exc

    candidates = raw.get("candidates") or []
    if not candidates:
        raise RuntimeError(f"Gemini API returned no candidates: {json.dumps(raw)[:400]}")
    text = candidates[0]["content"]["parts"][0]["text"].strip()
    # Strip markdown code fences if present
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return json.loads(text)


def call_gemini_validated(
    api_key: str,
    model: str,
    system_instruction: str,
    user_prompt: str,
) -> dict[str, Any]:
    """Call Gemini and retry once if canon guardrails flag an issue."""
    data = call_gemini_json(api_key, model, system_instruction, user_prompt)
    issues = check_text_guardrails(data)
    if not issues:
        return data
    retry_prompt = (
        user_prompt
        + "\n\nCRITICAL CORRECTION REQUIRED — your previous draft violated Dregthorpe canon guardrails:\n"
        + "\n".join(f"- {i}" for i in issues)
        + "\nRewrite the JSON completely fixing every listed violation while keeping the exact same schema."
    )
    data = call_gemini_json(api_key, model, system_instruction, retry_prompt, temperature=0.6)
    issues2 = check_text_guardrails(data)
    if issues2:
        raise RuntimeError("Generated content failed canon guardrails after retry: " + "; ".join(issues2))
    return data


# ---------------------------------------------------------------------------
# JS File Parsers / Updaters (policing.js & whats-on.js)
# ---------------------------------------------------------------------------

def parse_js_assignment(path: pathlib.Path, var_name: str) -> Any:
    text = path.read_text(encoding="utf-8")
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    text = re.sub(r"^\s*//.*$", "", text, flags=re.MULTILINE)
    m = re.search(rf"window\.{re.escape(var_name)}\s*=\s*([{{\[].*[}}\]])\s*;", text, flags=re.DOTALL)
    if not m:
        raise ValueError(f"Could not locate window.{var_name} in {path}")
    raw = m.group(1)

    # Quote unquoted JS object keys while leaving double-quoted strings untouched
    def _quote_key(match: re.Match[str]) -> str:
        if match.group(1) is not None:
            return match.group(1)
        return f'"{match.group(2)}":'

    jsonish = re.sub(r'("(?:\\.|[^"\\])*")|(?<=[{,\s])([A-Za-z_][A-Za-z0-9_]*)\s*:', _quote_key, raw)
    jsonish = re.sub(r",\s*([}\]])", r"\1", jsonish)
    return json.loads(jsonish)


def update_policing_js(ym: str, patch: dict[str, Any]) -> None:
    if not POLICING_JS.exists() or not patch:
        return
    data = parse_js_assignment(POLICING_JS, "DREGTHORPE_POLICING")
    d = datetime.date.fromisoformat(f"{ym}-01")
    data["monthKey"] = ym
    data["monthLabel"] = f"{MONTH_NAMES[d.month]} {d.year}"
    if patch.get("monthlyStats"):
        data["monthlyStats"] = patch["monthlyStats"]
    new_incidents = patch.get("newIncidents") or []
    if new_incidents:
        existing_refs = {inc.get("ref") for inc in data.get("incidents", [])}
        fresh = [inc for inc in new_incidents if inc.get("ref") not in existing_refs]
        data["incidents"] = (fresh + data.get("incidents", []))[:12]

    header = (
        "/*\n"
        " * DREGTHORPE TOWN COUNCIL — NEIGHBOURHOOD POLICING & BEAT LOG DATA\n"
        " *\n"
        " * Monthly beat summary, local crime log, priorities, and drop-in schedule\n"
        " * for the Dregthorpe Neighbourhood Policing Team.\n"
        " *\n"
        " * Phone rule: Ofcom-reserved drama numbers only (01632 960xxx / 07700 900xxx),\n"
        " * alongside standard UK emergency/non-emergency shortcodes (999 / 101).\n"
        " */\n\n"
    )
    POLICING_JS.write_text(
        header + "window.DREGTHORPE_POLICING = " + json.dumps(data, indent=2, ensure_ascii=False) + ";\n",
        encoding="utf-8",
    )


def update_whats_on_js(new_reviews: list[dict[str, Any]]) -> None:
    if not WHATS_ON_JS.exists() or not new_reviews:
        return
    places = parse_js_assignment(WHATS_ON_JS, "DREGTHORPE_PLACES")
    by_id = {p.get("id"): p for p in places}
    changed = False
    for rev in new_reviews:
        pid = rev.get("placeId")
        if pid not in by_id:
            continue
        review_obj = {
            "reviewer": rev["reviewer"],
            "location": rev["location"],
            "contributions": int(rev.get("contributions", 11)),
            "helpfulVotes": int(rev.get("helpfulVotes", 4)),
            "rating": max(1, min(3, int(rev.get("rating", 2)))),
            "title": rev["title"],
            "dateOfVisit": rev["dateOfVisit"],
            "tripType": rev.get("tripType", "Solo"),
            "body": rev["body"],
        }
        existing_titles = {r.get("title") for r in by_id[pid].get("reviews", [])}
        if review_obj["title"] not in existing_titles:
            by_id[pid].setdefault("reviews", []).insert(0, review_obj)
            changed = True

    if changed:
        header = (
            "/*\n"
            " * DREGTHORPE TOWN COUNCIL — WHAT'S ON & VISITOR REVIEWS DATA\n"
            " * Overall rating, review count, and rating bars are calculated automatically.\n"
            " */\n\n"
        )
        WHATS_ON_JS.write_text(
            header + "window.DREGTHORPE_PLACES = " + json.dumps(places, indent=2, ensure_ascii=False) + ";\n",
            encoding="utf-8",
        )


def update_traders_edition(as_of: datetime.date) -> bool:
    """Keep the seasonal edition stamp in data/traders.js current."""
    if not TRADERS_JS.exists():
        return False
    m, y = as_of.month, as_of.year
    if m == 12:
        season = f"Winter {y}\u2013{str(y + 1)[2:]}"
    elif m in (1, 2):
        season = f"Winter {y - 1}\u2013{str(y)[2:]}"
    elif m in (3, 4, 5):
        season = f"Spring {y}"
    elif m in (6, 7, 8):
        season = f"Summer {y}"
    else:
        season = f"Autumn {y}"
    text = TRADERS_JS.read_text(encoding="utf-8")
    new_text, n = re.subn(r'(edition\s*:\s*")([^"]+)(")', rf'\g<1>{season}\g<3>', text, count=1)
    if n and new_text != text:
        TRADERS_JS.write_text(new_text, encoding="utf-8")
        return True
    return False


def append_timeline_entry(date_label: str, entry: str) -> bool:
    """Append a concise one-line canon record to lore/TIMELINE.md (idempotent)."""
    clean = (entry or "").strip().lstrip("-").strip()
    if not clean or not TIMELINE_MD.exists():
        return False
    existing = TIMELINE_MD.read_text(encoding="utf-8")
    bullet = f"- **{date_label}** \u2014 {clean}"
    if clean[:45].lower() in existing.lower():
        return False
    sep = "" if existing.endswith("\n") else "\n"
    TIMELINE_MD.write_text(existing + sep + bullet + "\n", encoding="utf-8")
    return True


def promote_featured_residents(
    conn: sqlite3.Connection,
    candidates: list[dict[str, Any]],
    generated_payload: dict[str, Any],
    date_iso: str,
    context_label: str,
    max_promote: int = 1,
) -> list[str]:
    """
    Resident Memory ("Rising Locals"):
    Detects which offered census residents were actually featured in generated
    prose, bumps their `notoriety_score` in `db/dregthorpe.db` (capped at 80 so
    ordinary locals never collide with >=81 councillors), and logs a concise
    entry in `lore/PEOPLE.md` so future Gemini runs remember them.
    """
    if not candidates or not generated_payload:
        return []
    blob = json.dumps(generated_payload, ensure_ascii=False).lower()

    # Extract a short summary hook from the generated article or letter
    hook = ""
    arts = generated_payload.get("articles") or (generated_payload.get("news") or {}).get("articles") or []
    brs = generated_payload.get("briefs") or []
    if arts:
        hook = arts[0].get("headline", "")
    elif brs:
        hook = brs[0].get("title", "")

    promoted: list[str] = []
    people_text = PEOPLE_MD.read_text(encoding="utf-8") if PEOPLE_MD.exists() else ""

    for p in candidates:
        if len(promoted) >= max_promote:
            break
        full_name = (p.get("full_name") or "").strip()
        if not full_name:
            continue
        parts = full_name.split()
        initial_name = f"{parts[0][0]}. {parts[-1]}" if len(parts) >= 2 else full_name
        if full_name.lower() not in blob and initial_name.lower() not in blob:
            continue

        pid = p.get("id")
        if pid is not None:
            conn.execute(
                """
                UPDATE people
                SET notoriety_score = MIN(80, COALESCE(notoriety_score, 0) + 12)
                WHERE id = ? AND civic_role IS NULL
                """,
                (pid,),
            )

        if PEOPLE_MD.exists() and f"### {full_name}" not in people_text:
            occ = p.get("occupation") or "Resident"
            addr = p.get("address") or "Dregthorpe"
            age = p.get("age")
            age_txt = f"Age {age} " if age else ""
            id_txt = f"(`id={pid}` in `db/dregthorpe.db`). " if pid is not None else ""
            entry = (
                f"\n### {full_name} ({occ}, {addr})\n"
                f"- **Thread:** {age_txt}{id_txt}Featured in *{context_label}*: \"{hook}\".\n"
                f"- **First mentioned:** {date_iso[:7]} ({context_label})\n"
                f"- **Status:** Active\n"
            )
            marker = "<!--"
            if marker in people_text:
                people_text = people_text.replace(marker, entry.lstrip("\n") + "\n" + marker, 1)
            else:
                sep = "" if people_text.endswith("\n") else "\n"
                people_text = people_text + sep + entry
            PEOPLE_MD.write_text(people_text, encoding="utf-8")

        promoted.append(full_name)

    return promoted


# ---------------------------------------------------------------------------
# DB Persistence Helpers (News, Minutes, Noticeboard)
# ---------------------------------------------------------------------------

def _norm_section(val: str | None) -> str:
    s = (val or "").strip().lower()
    if s in ("local", "council", "sport", "community", "letters"):
        return s
    if "council" in s or "civic" in s:
        return "council"
    if "sport" in s or "football" in s or "cricket" in s:
        return "sport"
    if "letter" in s:
        return "letters"
    if "communit" in s or "parish" in s:
        return "community"
    return "local"


def _norm_sport(val: str | None) -> str:
    s = (val or "").strip().lower()
    if s in ("football", "cricket", "bowls", "darts", "other"):
        return s
    for k in ("football", "cricket", "bowls", "darts"):
        if k in s:
            return k
    return "other"


def _norm_brief_cat(val: str | None) -> str:
    s = (val or "").strip().lower()
    if s in ("police", "travel", "community", "letters"):
        return s
    if "polic" in s:
        return "police"
    if "travel" in s or "highway" in s or "road" in s or "bus" in s:
        return "travel"
    if "letter" in s:
        return "letters"
    return "community"


def _norm_slip_format(val: str | None) -> str:
    s = (val or "").strip().lower()
    if s in ("postcard", "typed", "flyer", "trade", "official"):
        return s
    if "formal" in s or "official" in s:
        return "official"
    if "card" in s:
        return "postcard"
    if "flyer" in s:
        return "flyer"
    if "trade" in s:
        return "trade"
    return "typed"


def insert_news_bundle(conn: sqlite3.Connection, edition_month: str, bundle: dict[str, Any]) -> None:
    news_mod.ensure_tables(conn)
    articles = bundle.get("articles") or []
    if any(a.get("is_lead") for a in articles):
        conn.execute("UPDATE news_articles SET is_lead = 0 WHERE edition_month = ?", (edition_month,))
    for a in articles:
        author_id = news_mod.find_person_id(conn, a.get("author_name"))
        conn.execute(
            """
            INSERT OR REPLACE INTO news_articles (
                slug, section, headline, standfirst, body_json,
                author_person_id, byline, published_date, edition_month,
                image_path, image_caption, is_lead
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                a["slug"],
                _norm_section(a.get("section")),
                a["headline"],
                a["standfirst"],
                json.dumps(a["body"], ensure_ascii=False),
                author_id,
                a.get("byline", "Dregthorpe Chronicle Staff"),
                a["published_date"],
                edition_month,
                a.get("image_path"),
                a.get("image_caption"),
                1 if a.get("is_lead") else 0,
            ),
        )

    w = bundle.get("weather")
    if w:
        conn.execute("DELETE FROM news_weather WHERE edition_month = ?", (edition_month,))
        conn.execute(
            """
            INSERT INTO news_weather (edition_month, issued_date, summary, outlook_json, notes)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                edition_month,
                w["issued_date"],
                w["summary"],
                json.dumps(w["outlook"], ensure_ascii=False),
                w.get("notes"),
            ),
        )

    for sp in bundle.get("sport_results") or []:
        exists = conn.execute(
            "SELECT 1 FROM news_sport_results WHERE edition_month = ? AND fixture = ?",
            (edition_month, sp["fixture"]),
        ).fetchone()
        if not exists:
            conn.execute(
                """
                INSERT INTO news_sport_results (
                    edition_month, sport, team, competition, match_date,
                    fixture, result_note, next_fixture
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    edition_month,
                    _norm_sport(sp.get("sport")),
                    sp["team"],
                    sp["competition"],
                    sp["match_date"],
                    sp["fixture"],
                    sp.get("result_note"),
                    sp.get("next_fixture"),
                ),
            )

    for br in bundle.get("briefs") or []:
        exists = conn.execute(
            "SELECT 1 FROM news_briefs WHERE edition_month = ? AND title = ?",
            (edition_month, br["title"]),
        ).fetchone()
        if not exists:
            conn.execute(
                """
                INSERT INTO news_briefs (edition_month, category, title, body, source)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    edition_month,
                    _norm_brief_cat(br.get("category")),
                    br["title"],
                    br["body"],
                    br.get("source", "Dregthorpe Town Hall"),
                ),
            )

    news_mod.export_js(conn)


def insert_minutes_meeting(conn: sqlite3.Connection, meeting: dict[str, Any]) -> None:
    minutes_mod.ensure_tables(conn)
    ref = meeting["ref"]
    existing = conn.execute("SELECT id FROM council_meetings WHERE ref = ?", (ref,)).fetchone()
    if existing:
        conn.execute("DELETE FROM minute_items WHERE meeting_id = ?", (existing["id"],))
        conn.execute("DELETE FROM council_meetings WHERE id = ?", (existing["id"],))

    # Auto-approve prior draft Full Council meetings (as confirmed at this meeting)
    conn.execute(
        """
        UPDATE council_meetings
        SET status = 'approved'
        WHERE committee_id = 'full-council'
          AND status = 'draft'
          AND meeting_date < ?
        """,
        (meeting["meeting_date"],),
    )

    defaults = minutes_mod.COMMITTEE_DEFAULTS["full-council"]
    chair_label = meeting.get("chair_label") or defaults["chair_label"]
    chair_id = minutes_mod.find_chair_id_from_label(conn, chair_label)
    clerk_id = minutes_mod.find_person_id(conn, "Philip Bramhall")

    c_rows = conn.execute(
        """
        SELECT first_name, last_name FROM people
        WHERE notoriety_score >= 81 AND civic_role IS NOT NULL
        ORDER BY last_name ASC
        """
    ).fetchall()
    present = meeting.get("present") or [f"Cllr. {r['first_name'][0]}. {r['last_name']}" for r in c_rows]
    apologies = meeting.get("apologies") or ["None received."]
    in_attendance = meeting.get("in_attendance") or ["P. Bramhall (Town Clerk)", "2 members of the public"]

    cur = conn.execute(
        """
        INSERT INTO council_meetings (
            ref, committee_id, committee, title, meeting_date, time_range, venue,
            status, chair_person_id, chair_label, clerk_person_id, clerk_label,
            present_json, apologies_json, in_attendance_json, next_meeting
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            ref,
            "full-council",
            defaults["committee"],
            meeting.get("title", "Ordinary Meeting of Dregthorpe Town Council"),
            meeting["meeting_date"],
            meeting.get("time_range", "19:00 – 21:00"),
            defaults["venue"],
            "draft",
            chair_id,
            chair_label,
            clerk_id,
            "P. Bramhall (Town Clerk)",
            json.dumps(present, ensure_ascii=False),
            json.dumps(apologies, ensure_ascii=False),
            json.dumps(in_attendance, ensure_ascii=False),
            meeting.get("next_meeting", "Second Tuesday of next month, 19:00"),
        ),
    )
    meeting_id = cur.lastrowid

    for idx, it in enumerate(meeting.get("items") or [], start=1):
        vote = it.get("vote") or {}
        conn.execute(
            """
            INSERT INTO minute_items (
                meeting_id, sort_order, item_number, heading, body, outcome, resolution,
                votes_for, votes_against, votes_abstain
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                meeting_id,
                idx,
                it.get("number", f"{idx}."),
                it["heading"],
                it["body"],
                it.get("outcome", "NOTED"),
                it.get("resolution", "Noted by the Council."),
                vote.get("for"),
                vote.get("against"),
                vote.get("abstain"),
            ),
        )
    minutes_mod.export_js(conn)


def insert_noticeboard_slips(
    conn: sqlite3.Connection,
    as_of: datetime.date,
    slips: list[dict[str, Any]],
) -> None:
    if not slips:
        return
    nb_mod.ensure_schema(conn)
    ym_tag = as_of.strftime("%Y%m")
    valid_sections = {"small-ads", "lost-found", "clubs-events", "services-trades"}
    for idx, s in enumerate(slips, start=1):
        sec = s.get("section_id", "clubs-events")
        if sec not in valid_sections:
            sec = "clubs-events"
        days = max(7, min(60, int(s.get("duration_days", 28))))
        exp = as_of + datetime.timedelta(days=days)
        ref = s.get("ref") or f"ED-{ym_tag}-{idx:02d}"
        body = s["body"].strip()
        contact = (s.get("contact") or "").strip()
        if contact and contact not in body:
            body = f"{body} Contact: {contact}"
        conn.execute(
            """
            INSERT OR IGNORE INTO noticeboard_slips (
                ref, section_id, format, kicker, title, body, posted_by,
                posted_date, expires_label, expires_on, status, sort_order
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', 15)
            """,
            (
                ref,
                sec,
                _norm_slip_format(s.get("format")),
                s.get("kicker") or None,
                s["title"],
                body,
                s.get("posted_by", "Town Hall Notice Slot"),
                as_of.isoformat(),
                f"{exp.day} {MONTH_NAMES[exp.month][:3]} {exp.year}",
                exp.isoformat(),
            ),
        )
    nb_mod.export_noticeboard_js(conn, as_of=as_of.isoformat())


# ---------------------------------------------------------------------------
# Event Handlers
# ---------------------------------------------------------------------------

def handle_minutes_publish(
    conn: sqlite3.Connection,
    ev: dict[str, Any],
    as_of: datetime.date,
    api_key: str,
    model: str,
    lore_ctx: str,
) -> list[str]:
    payload = ev["payload"]
    meeting_ref = payload.get("meeting_ref", f"DTC/{str(as_of.year)[2:]}/{as_of.month:02d}")
    meeting_date = payload.get("meeting_date", as_of.isoformat())
    threads = eligible_threads(conn, as_of, limit=2)
    annual_hook = payload.get("annual_hook")

    prompt = f"""
Draft the official draft minutes for Dregthorpe Town Council Full Council meeting `{meeting_ref}` held on `{meeting_date}`.

Cooled-down threads available to advance (pick at most 1; respect NEVER EXPLAIN rules strictly):
{json.dumps(threads, indent=2)}

Annual hook (if any): {json.dumps(annual_hook)}

Return ONLY valid JSON matching this exact schema:
{{
  "ref": "{meeting_ref}",
  "meeting_date": "{meeting_date}",
  "title": "Ordinary Meeting of Dregthorpe Town Council",
  "time_range": "19:00 – 21:00",
  "apologies": ["None received."],
  "next_meeting": "Second Tuesday of next month, 19:00",
  "advanced_thread_slugs": ["optional-slug-if-advanced"],
  "items": [
    {{
      "number": "1.",
      "heading": "Short civic agenda heading",
      "body": "2-4 deadpan sentences of municipal minutes prose referencing canonical councillors.",
      "outcome": "RESOLVED | DEFERRED | NOTED | REJECTED",
      "resolution": "One crisp formal resolution sentence.",
      "vote": {{"for": 8, "against": 3, "abstain": 1}}
    }}
  ]
}}
Include 4 to 5 agenda items. Keep tone dry, understated Yorkshire municipal realism. No sunny weather, no real UK phone numbers, no overt spy vocabulary.
"""
    data = call_gemini_validated(api_key, model, lore_ctx, prompt)
    insert_minutes_meeting(conn, data)
    return data.get("advanced_thread_slugs") or []


def handle_council_news(
    conn: sqlite3.Connection,
    ev: dict[str, Any],
    as_of: datetime.date,
    api_key: str,
    model: str,
    lore_ctx: str,
) -> list[str]:
    payload = ev["payload"]
    ym = payload.get("month", as_of.strftime("%Y-%m"))
    meeting_ref = payload.get("meeting_ref")

    # Fetch the actual council minutes just published so the report stays grounded
    meeting_summary = "No minutes found."
    if meeting_ref:
        m_row = conn.execute("SELECT id, title, meeting_date FROM council_meetings WHERE ref = ?", (meeting_ref,)).fetchone()
        if m_row:
            items = conn.execute(
                "SELECT item_number, heading, body, outcome, resolution FROM minute_items WHERE meeting_id = ? ORDER BY sort_order",
                (m_row["id"],),
            ).fetchall()
            meeting_summary = json.dumps([dict(i) for i in items], indent=2)

    residents = census_picker.pick_residents(conn, "letter_writer", as_of, count=2, seed_key=ev["event_key"])
    sport_picks = census_picker.pick_residents(conn, "albion_player", as_of, count=2, seed_key=ev["event_key"] + ":sp")

    prompt = f"""
Draft a post-Full-Council local news update for the *Dregthorpe Chronicle* published on `{as_of.isoformat()}` (edition `{ym}`).

Minutes from meeting `{meeting_ref}` to report on:
{meeting_summary}

Real census residents you may quote or credit if natural:
{json.dumps(residents + sport_picks, indent=2)}

Return ONLY valid JSON matching this schema:
{{
  "advanced_thread_slugs": [],
  "articles": [
    {{
      "slug": "{ym}-council-report-short-slug",
      "section": "Council & Civic",
      "headline": "Dry local newspaper headline",
      "standfirst": "One-sentence understated summary.",
      "body": ["Paragraph 1.", "Paragraph 2.", "Paragraph 3."],
      "byline": "Dregthorpe Chronicle Staff",
      "published_date": "{as_of.isoformat()}",
      "is_lead": true
    }}
  ],
  "sport_results": [
    {{
      "sport": "Football",
      "team": "Dregthorpe Albion FC",
      "competition": "Northern Counties Amateur League Div. 2",
      "match_date": "{as_of.isoformat()}",
      "fixture": "Dregthorpe Albion 1–2 Away Team",
      "result_note": "One dry sentence on mud, wind, or the leaning pitch.",
      "next_fixture": "Next Saturday, 14:00 (away minibus 12:30 sharp from The Pithead Arms)"
    }}
  ],
  "briefs": [
    {{
      "category": "Parish Brief",
      "title": "Short mundane brief title",
      "body": "2 dry sentences.",
      "source": "Dregthorpe Town Hall"
    }}
  ]
}}
Rules: Weather is NEVER good. Use only 01632 960xxx / 07700 900xxx phones if any. Never explain mysteries or use overt spy words.
"""
    data = call_gemini_validated(api_key, model, lore_ctx, prompt)
    insert_news_bundle(conn, ym, data)
    promote_featured_residents(conn, residents + sport_picks, data, as_of.isoformat(), "Dregthorpe Chronicle")
    return data.get("advanced_thread_slugs") or []


def handle_annual_fixture(
    conn: sqlite3.Connection,
    ev: dict[str, Any],
    as_of: datetime.date,
    api_key: str,
    model: str,
    lore_ctx: str,
) -> list[str]:
    etype = ev["event_type"]
    ym = ev["payload"].get("month", as_of.strftime("%Y-%m"))
    preset = "scuttle_runner" if etype == "annual_scuttle_run" else "letter_writer"
    picks = census_picker.pick_residents(conn, preset, as_of, count=3, seed_key=ev["event_key"])

    prompt = f"""
Draft a *Dregthorpe Chronicle* feature article for annual parish fixture `{etype}` on `{as_of.isoformat()}` (edition `{ym}`).
Event details: {json.dumps(ev['payload'])}
Eligible real residents from `db/dregthorpe.db` (pick winner/participants ONLY from this list):
{json.dumps(picks, indent=2)}

Return ONLY valid JSON:
{{
  "timeline_entry": "One concise factual sentence recording the winner/outcome for lore/TIMELINE.md.",
  "articles": [
    {{
      "slug": "{ym}-{etype.replace('_', '-')}",
      "section": "community",
      "headline": "Understated Yorkshire headline",
      "standfirst": "One dry sentence.",
      "body": ["Paragraph 1.", "Paragraph 2.", "Paragraph 3.", "Paragraph 4."],
      "byline": "Dregthorpe Chronicle Staff",
      "published_date": "{as_of.isoformat()}",
      "is_lead": true
    }}
  ]
}}
Rules: Dreary/wet/windy weather only. Never invent non-Ofcom phone numbers.
"""
    data = call_gemini_validated(api_key, model, lore_ctx, prompt)
    insert_news_bundle(conn, ym, data)
    promote_featured_residents(conn, picks, data, as_of.isoformat(), ev["payload"].get("event_name", "Annual Fixture"))
    if data.get("timeline_entry"):
        append_timeline_entry(f"{MONTH_NAMES[as_of.month]} {as_of.year}", data["timeline_entry"])
    return []


def handle_monthly_signoff(
    conn: sqlite3.Connection,
    ev: dict[str, Any],
    as_of: datetime.date,
    api_key: str,
    model: str,
    lore_ctx: str,
) -> list[str]:
    ym = ev["payload"].get("month", as_of.strftime("%Y-%m"))
    d = datetime.date.fromisoformat(f"{ym}-01")
    month_label = f"{MONTH_NAMES[d.month]} {d.year}"

    approved_items = get_approved_queue_items()
    chosen_idea = approved_items[0] if approved_items else None
    threads = eligible_threads(conn, as_of, limit=3)
    residents = census_picker.pick_residents(conn, "letter_writer", as_of, count=3, seed_key=ev["event_key"])
    live_weather = weather_sim.format_weather_for_prompt(weather_sim.load_weather_state(conn))

    prompt = f"""
Generate the complete monthly parish edition for Dregthorpe for **{month_label}** (`{ym}`, date `{as_of.isoformat()}`).

{live_weather}

Approved Queue storyline to weave in naturally (if provided; treat as 1 subtle story/notice/policing thread — NEVER over-explain):
{json.dumps(chosen_idea['text'] if chosen_idea else 'None — keep strictly mundane parish life')}

Cooled-down threads available to touch lightly (respect [NEVER EXPLAIN] rules):
{json.dumps(threads, indent=2)}

Real census residents you may reference:
{json.dumps(residents, indent=2)}

Return ONLY valid JSON matching this exact schema:
{{
  "advanced_thread_slugs": ["optional-slug"],
  "timeline_entry": "One concise factual sentence summarising this month's key parish development for lore/TIMELINE.md.",
  "news": {{
    "articles": [
      {{
        "slug": "{ym}-lead-story-slug",
        "section": "Local News",
        "headline": "Dry local headline",
        "standfirst": "One understated sentence.",
        "body": ["Paragraph 1.", "Paragraph 2.", "Paragraph 3."],
        "byline": "Dregthorpe Chronicle Staff",
        "published_date": "{as_of.isoformat()}",
        "is_lead": true
      }},
      {{
        "slug": "{ym}-second-story-slug",
        "section": "Parish Life",
        "headline": "Second understated headline",
        "standfirst": "One dry sentence.",
        "body": ["Paragraph 1.", "Paragraph 2."],
        "byline": "Dregthorpe Chronicle Staff",
        "published_date": "{as_of.isoformat()}",
        "is_lead": false
      }}
    ],
    "weather": {{
      "issued_date": "{as_of.isoformat()}",
      "summary": "Dreary, overcast, damp, or windy Yorkshire forecast — NEVER sunny/pleasant.",
      "outlook": [
        {{"day": "Early Month", "cond": "Overcast & drizzle", "temp": "5°C / 1°C"}},
        {{"day": "Mid Month", "cond": "Low hill mist", "temp": "6°C / 2°C"}},
        {{"day": "Late Month", "cond": "Windy with rain", "temp": "4°C / 0°C"}}
      ],
      "notes": "One dry practical note (e.g. grit bins or puddles)."
    }},
    "briefs": [
      {{
        "category": "Travel & Works",
        "title": "Short mundane brief",
        "body": "Two flat sentences.",
        "source": "Dregthorpe Town Hall"
      }}
    ]
  }},
  "noticeboard_slips": [
    {{
      "section_id": "lost-found | clubs-events | services-trades | small-ads",
      "format": "typed | postcard | formal",
      "title": "Short parish slip title",
      "body": "2-3 flat, realistic local sentences.",
      "posted_by": "Name or organisation",
      "contact": "Optional Ofcom 01632 960xxx or blank",
      "duration_days": 28
    }}
  ],
  "policing": {{
    "monthlyStats": [
      {{"label": "Anti-Social Behaviour", "count": 5, "note": "Short dry note"}},
      {{"label": "Shed / Outbuilding Theft", "count": 1, "note": "Short dry note"}},
      {{"label": "Fly-Tipping Referrals", "count": 3, "note": "Passed to Environmental Enforcement"}},
      {{"label": "Vehicle / Parking", "count": 4, "note": "Short dry note"}}
    ],
    "newIncidents": [
      {{
        "ref": "NDC/DG/{str(d.year)[2:]}/{d.month:02d}1",
        "date": "2 {month_label}",
        "area": "Canonical Dregthorpe street/area",
        "category": "Non-Criminal Referral | Fly-Tipping | Anti-Social Behaviour | Advice Given",
        "summary": "2-3 deadpan beat-log sentences."
      }}
    ]
  }},
  "whats_on_reviews": [
    {{
      "placeId": "dregthorpe-leisure-centre | dregthorpe-mince-museum",
      "reviewer": "Ordinary Yorkshire first name + initial (e.g. Colin H.)",
      "location": "Barnsley | Wakefield | Dregthorpe | Rotherham",
      "contributions": 14,
      "helpfulVotes": 6,
      "rating": 2,
      "title": "Short dry review title",
      "dateOfVisit": "{month_label}",
      "tripType": "Solo | Couples | Family | Friends",
      "body": "3-4 understated, realistic Yorkshire review sentences."
    }}
  ]
}}
Provide 2-3 noticeboard_slips, 3 newIncidents, and 1-2 whats_on_reviews.
STRICT RULES: Weather is NEVER good. Phone numbers ONLY 01632 960xxx or 07700 900xxx. NEVER explain mysteries or use overt spy vocabulary (Soviet, KGB, sleeper cell, mind control, etc.).
"""
    data = call_gemini_validated(api_key, model, lore_ctx, prompt)

    if data.get("news"):
        insert_news_bundle(conn, ym, data["news"])
        promote_featured_residents(conn, residents, data, as_of.isoformat(), f"{month_label} Chronicle")
    if data.get("noticeboard_slips"):
        insert_noticeboard_slips(conn, as_of, data["noticeboard_slips"])
    if data.get("policing"):
        update_policing_js(ym, data["policing"])
    if data.get("whats_on_reviews"):
        update_whats_on_js(data["whats_on_reviews"])

    if chosen_idea:
        tick_off_idea(chosen_idea["line_index"])
    if data.get("timeline_entry"):
        append_timeline_entry(month_label, data["timeline_entry"])

    # Keep seasonal Traders Directory edition stamp current
    update_traders_edition(as_of)

    # Re-export Parish Map data (pure Python, zero external deps)
    export_map = ROOT / "gis" / "export_map.py"
    gpkg = ROOT / "gis" / "dregthorpe.gpkg"
    if export_map.exists() and gpkg.exists():
        subprocess.run([sys.executable, str(export_map)], check=False)

    # Rebuild monthly newsletter HTML/TXT
    build_script = ROOT / "scripts" / "build_newsletter.py"
    if build_script.exists():
        subprocess.run([sys.executable, str(build_script), "--month", ym], check=False)

    return data.get("advanced_thread_slugs") or []


DAILY_NEWS_BEATS = [
    "Highways, potholes, temporary traffic lights, or bus route No. 47 delays",
    "Ordinary town-centre trade, shopfront shutters, or Market Place footfall",
    "Allotments, prize vegetables, shed disputes, or canal towpath maintenance",
    "Local clubs, darts/dominoes/bingo, library trolley, or Miners' Welfare tea urn",
    "Local amateur sport (Dregthorpe Albion FC, Cricket Club, bowling green)",
    "Dry resident complaint, lost property, or petty municipal bureaucracy",
]


def handle_daily_news(
    conn: sqlite3.Connection,
    ev: dict[str, Any],
    as_of: datetime.date,
    api_key: str,
    model: str,
    lore_ctx: str,
) -> list[str]:
    pub_date = ev["payload"].get("date", ev["scheduled_date"])
    ym = ev["payload"].get("month", pub_date[:7])
    pub_d = datetime.date.fromisoformat(pub_date)

    # Avoid double-publishing if another event (e.g. council_news) already published today
    already = conn.execute(
        "SELECT 1 FROM news_articles WHERE published_date = ? LIMIT 1",
        (pub_date,),
    ).fetchone()
    if already:
        print(f"[draft_editorial] Article already exists for {pub_date}; skipping duplicate daily_news.")
        return []

    recent_rows = conn.execute(
        "SELECT published_date, headline FROM news_articles ORDER BY published_date DESC, id DESC LIMIT 12"
    ).fetchall()
    recent_headlines = [f"{r['published_date']}: {r['headline']}" for r in recent_rows]

    threads = eligible_threads(conn, pub_d, limit=2)
    # Deterministic mix: ~40% lore-linked (when cooled-down threads exist), ~60% random mundane parish story
    day_hash = sum(ord(c) for c in pub_date) % 5
    use_lore = bool(threads) and day_hash in (1, 3)
    beat = DAILY_NEWS_BEATS[pub_d.toordinal() % len(DAILY_NEWS_BEATS)]

    residents = census_picker.pick_residents(conn, "letter_writer", pub_d, count=3, seed_key=f"daily-news:{pub_date}")
    live_weather = weather_sim.format_weather_for_prompt(weather_sim.load_weather_state(conn))
    recent_faults = report_it_sim.format_recent_faults_for_prompt(conn, limit=4)

    if use_lore:
        angle_block = (
            "STORY MODE: **LORE-LINKED** — Lightly touch ONE of these cooled-down canonical threads "
            "(advance it by one tiny, deadpan inch without resolving or explaining it; strictly obey [NEVER EXPLAIN] rules):\n"
            + json.dumps(threads, indent=2)
        )
    else:
        angle_block = (
            f"STORY MODE: **RANDOM MUNDANE PARISH STORY** — Invent a fresh, completely grounded everyday "
            f"Dregthorpe local-paper story in this beat: **{beat}**. "
            "Anchor it in 1–2 of the real census residents below and canonical streets from `lore/PLACES.md`."
        )

    prompt = f"""
Draft ONE fresh daily news article for the *Dregthorpe Chronicle* published on `{pub_date}` (edition `{ym}`).

{angle_block}

{live_weather}
(Weave today's actual weather, canal/pitch state, frost closure, or hill mist naturally where relevant—never contradict it.)

{recent_faults}

Real living census residents from `db/dregthorpe.db` you may quote or feature:
{json.dumps(residents, indent=2)}

Recent headlines (DO NOT repeat these topics, headlines, or angles):
{json.dumps(recent_headlines, indent=2)}

Return ONLY valid JSON matching this exact schema:
{{
  "advanced_thread_slugs": ["slug-only-if-you-touched-a-cooled-down-thread"],
  "articles": [
    {{
      "slug": "{pub_date}-short-unique-slug",
      "section": "Local News | Parish Life | Highways & Works | Community | Sport",
      "headline": "Dry, realistic Yorkshire local-paper headline",
      "standfirst": "One understated sentence.",
      "body": ["Paragraph 1 (2-3 sentences).", "Paragraph 2 (2-3 sentences).", "Paragraph 3 (2-3 sentences)."],
      "byline": "Dregthorpe Chronicle Staff",
      "published_date": "{pub_date}",
      "is_lead": true
    }}
  ],
  "briefs": []
}}
STRICT RULES:
- Weather is NEVER sunny, bright, or pleasant (only dull, overcast, drizzle, rain, mist, damp, sleet, or windy).
- Any phone number MUST be Ofcom drama range (`01632 960xxx` or `07700 900xxx`).
- NEVER explain mysteries or use overt spy/thriller words (Soviet, KGB, sleeper cell, mind control, etc.).
- Keep it dry, mundane, deadpan Northern English parish realism — never cartoonish.
"""
    data = call_gemini_validated(api_key, model, lore_ctx, prompt)
    insert_news_bundle(conn, ym, data)
    promote_featured_residents(conn, residents, data, pub_date, "Dregthorpe Chronicle")
    return data.get("advanced_thread_slugs") or []


def handle_letters_publish(
    conn: sqlite3.Connection,
    ev: dict[str, Any],
    as_of: datetime.date,
    api_key: str,
    model: str,
    lore_ctx: str,
) -> list[str]:
    pub_date = ev["payload"].get("date", ev["scheduled_date"])
    ym = ev["payload"].get("month", pub_date[:7])
    pub_d = datetime.date.fromisoformat(pub_date)
    date_tag = f"{pub_d.day} {MONTH_NAMES[pub_d.month][:3]} {pub_d.year}"

    # Avoid duplicate letter for the same date
    already = conn.execute(
        "SELECT 1 FROM news_briefs WHERE edition_month = ? AND category = 'letters' AND source LIKE ? LIMIT 1",
        (ym, f"%({date_tag})%"),
    ).fetchone()
    if already:
        print(f"[draft_editorial] Letter already exists for {pub_date}; skipping.")
        return []

    recent_articles = [
        dict(r)
        for r in conn.execute(
            "SELECT published_date, headline, standfirst FROM news_articles ORDER BY published_date DESC, id DESC LIMIT 4"
        ).fetchall()
    ]
    existing_letters = [
        r["title"]
        for r in conn.execute(
            "SELECT title FROM news_briefs WHERE category = 'letters' ORDER BY id DESC LIMIT 10"
        ).fetchall()
    ]
    recent_faults = report_it_sim.format_recent_faults_for_prompt(conn, limit=4)
    live_weather = weather_sim.format_weather_for_prompt(weather_sim.load_weather_state(conn))
    residents = census_picker.pick_residents(conn, "letter_writer", pub_d, count=2, seed_key=f"letter:{pub_date}")

    prompt = f"""
Draft ONE short, testy, deadpan **Letter to the Editor** for the *Dregthorpe Chronicle* on `{pub_date}` (edition `{ym}`).

Pick ONE of these real living census residents from `db/dregthorpe.db` as the letter writer (use their real initial + surname and their real street):
{json.dumps(residents, indent=2)}

The letter MUST react directly to ONE real recent *Chronicle* story OR ONE open Report-It fault below (referencing the real detail, street, or 12-digit ref naturally):

Recent *Chronicle* articles:
{json.dumps(recent_articles, indent=2)}

{recent_faults}

{live_weather}

Existing letter headlines (DO NOT repeat):
{json.dumps(existing_letters, indent=2)}

Return ONLY valid JSON matching this exact schema:
{{
  "briefs": [
    {{
      "category": "letters",
      "title": "Short dry letter heading (e.g. 'Regarding the Canal-End Grit')",
      "body": "3 to 4 crisp, slightly exasperated Yorkshire parish sentences without opening 'Dear Sir' or closing signature (the page adds quotes and attribution automatically).",
      "source": "Initial. Surname, Street Name ({date_tag})"
    }}
  ]
}}
STRICT RULES:
- Weather is NEVER sunny/bright/pleasant.
- Any phone number MUST be Ofcom drama range (`01632 960xxx` or `07700 900xxx`).
- NEVER explain mysteries or use overt spy/thriller words (Soviet, KGB, sleeper cell, mind control, etc.).
- Keep `source` ending with `({date_tag})`.
"""
    data = call_gemini_validated(api_key, model, lore_ctx, prompt)
    # Enforce date_tag in source so daily digest can reliably display today's letters
    for br in data.get("briefs") or []:
        br["category"] = "letters"
        src = (br.get("source") or "Parish Resident").strip()
        if f"({date_tag})" not in src:
            br["source"] = f"{src} ({date_tag})"
    insert_news_bundle(conn, ym, data)
    promote_featured_residents(conn, residents, data, pub_date, "Letters to the Editor")
    return []


def cleanup_fulfilled_briefs(conn: sqlite3.Connection) -> None:
    """Remove sim/pending/*.md briefs once all their events are marked done."""
    if not PENDING_DIR.exists():
        return
    for p in PENDING_DIR.glob("*.md"):
        text = p.read_text(encoding="utf-8", errors="replace")
        ids = [int(m) for m in re.findall(r"--complete\s+(\d+)", text)]
        if not ids:
            continue
        placeholders = ",".join("?" for _ in ids)
        remaining = conn.execute(
            f"SELECT COUNT(*) FROM sim_events WHERE id IN ({placeholders}) AND status != 'done'",
            ids,
        ).fetchone()[0]
        if remaining == 0:
            p.unlink(missing_ok=True)


def run_editorial(as_of: datetime.date, db_path: pathlib.Path, dry_run: bool, model: str) -> int:
    conn = get_conn(db_path)
    try:
        rows = conn.execute(
            """
            SELECT id, event_key, scheduled_date, event_type, tier, payload_json
            FROM sim_events
            WHERE status = 'drafted'
              AND tier IN ('editorial', 'signoff')
              AND scheduled_date <= ?
            ORDER BY scheduled_date ASC, id ASC
            """,
            (as_of.isoformat(),),
        ).fetchall()

        if not rows:
            print(f"[draft_editorial] No drafted editorial/signoff events due as of {as_of.isoformat()}.")
            return 0

        events = []
        for r in rows:
            d = dict(r)
            d["payload"] = json.loads(d.pop("payload_json") or "{}")
            events.append(d)

        if dry_run:
            print(f"[draft_editorial] DRY RUN ({as_of.isoformat()}): would draft {len(events)} event(s):")
            for ev in events:
                print(f"  - #{ev['id']} [{ev['tier']}] {ev['event_type']} ({ev['scheduled_date']})")
            return 0

        api_key = os.environ.get("GEMINI_API_KEY", "").strip()
        if not api_key:
            print(
                f"[draft_editorial] GEMINI_API_KEY not set — skipping {len(events)} drafted event(s). "
                "Add GEMINI_API_KEY to GitHub Secrets to enable hands-off editorial writing."
            )
            return 0

        lore_ctx = load_lore_context()
        processed = 0

        for ev in events:
            etype = ev["event_type"]
            print(f"[draft_editorial] Drafting #{ev['id']} {etype} ({ev['scheduled_date']}) via {model}...")
            try:
                if etype == "minutes_publish":
                    touched = handle_minutes_publish(conn, ev, as_of, api_key, model, lore_ctx)
                elif etype == "council_news":
                    touched = handle_council_news(conn, ev, as_of, api_key, model, lore_ctx)
                elif etype == "daily_news":
                    touched = handle_daily_news(conn, ev, as_of, api_key, model, lore_ctx)
                elif etype == "letters_publish":
                    touched = handle_letters_publish(conn, ev, as_of, api_key, model, lore_ctx)
                elif etype in ("annual_scuttle_run", "annual_feast_st_jude"):
                    touched = handle_annual_fixture(conn, ev, as_of, api_key, model, lore_ctx)
                elif etype == "monthly_signoff_prep":
                    touched = handle_monthly_signoff(conn, ev, as_of, api_key, model, lore_ctx)
                else:
                    print(f"[draft_editorial] Skipping unsupported editorial event type: {etype}")
                    continue

                conn.execute(
                    """
                    UPDATE sim_events
                    SET status = 'done',
                        result_note = ?,
                        processed_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
                    WHERE id = ?
                    """,
                    (f"Auto-drafted & published via {model}", ev["id"]),
                )
                for slug in touched:
                    conn.execute(
                        "UPDATE sim_threads SET last_touched_date = ? WHERE slug = ?",
                        (as_of.isoformat(), slug),
                    )
                conn.commit()
                processed += 1
                print(f"[draft_editorial] Completed #{ev['id']} ({etype}).")
            except Exception as exc:
                conn.rollback()
                print(f"[draft_editorial] ERROR drafting #{ev['id']} ({etype}): {exc}", file=sys.stderr)

        cleanup_fulfilled_briefs(conn)
        print(f"[draft_editorial] Finished: {processed}/{len(events)} event(s) drafted.")
        return 0
    finally:
        conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Dregthorpe Automated Editorial Writer (Gemini API)")
    parser.add_argument("--date", default=None, help="Simulation date YYYY-MM-DD (defaults to UK today)")
    parser.add_argument("--db", default=str(DEFAULT_DB), help="Path to SQLite database")
    parser.add_argument("--model", default=os.environ.get("GEMINI_MODEL", DEFAULT_MODEL), help="Gemini model ID")
    parser.add_argument("--dry-run", action="store_true", help="List due drafted events without calling Gemini")
    args = parser.parse_args()

    as_of = datetime.date.fromisoformat(args.date) if args.date else uk_today()
    sys.exit(run_editorial(as_of, pathlib.Path(args.db), args.dry_run, args.model))


if __name__ == "__main__":
    main()
