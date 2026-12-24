"""
Dregthorpe Town Council — Daily Discrete-Event Simulation Tick Runner.

Runs once per day (locally or via GitHub Actions at 06:00 UK):
  1. Ensures schema, threads, and current/next month calendar events are seeded.
  2. Expires any community noticeboard slips whose `expires_on < today`.
  3. Processes all `pending` rows in `sim_events` where `scheduled_date <= today`:
       - `tier = 'auto'`      -> executed deterministically, exported to `data/*.js`, marked `done`.
       - `tier = 'editorial'` -> generates a pre-researched brief in `sim/pending/`, marked `drafted`.
       - `tier = 'signoff'`   -> 1st-of-month main run prep (vitals, calendar, newsletter check,
                                 monthly sign-off brief), marked `drafted` for manual PR sign-off.

Usage:
  python scripts/tick.py --init-baseline 2026-12-06
  python scripts/tick.py --date 2026-12-08 --dry-run
  python scripts/tick.py --status
  python scripts/tick.py --complete 12 --thread leisure-centre-roof
"""

from __future__ import annotations

import argparse
import datetime
import json
import pathlib
import re
import sqlite3
import subprocess
import sys
from typing import Any
from zoneinfo import ZoneInfo

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "db"))

import albion_sim  # noqa: E402
import census_picker  # noqa: E402
import demographics  # noqa: E402
import noticeboard as nb_mod  # noqa: E402
import report_it_sim  # noqa: E402
import sim_calendar  # noqa: E402
import thursday_notices  # noqa: E402
import weather_sim  # noqa: E402

DEFAULT_DB = ROOT / "db" / "dregthorpe.db"
SCHEMA_PATH = ROOT / "db" / "schema.sql"
POLICING_JS = ROOT / "data" / "policing.js"
STATS_JS = ROOT / "data" / "stats.js"
PENDING_DIR = ROOT / "sim" / "pending"

MONTH_NAMES = [
    "", "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]


def uk_today() -> datetime.date:
    try:
        return datetime.datetime.now(ZoneInfo("Europe/London")).date()
    except Exception:
        return datetime.date.today()


def get_conn(db_path: pathlib.Path) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def ensure_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    conn.execute("PRAGMA foreign_keys = ON")


def export_stats_js(conn: sqlite3.Connection, updated_month: str, out_path: pathlib.Path = STATS_JS) -> dict[str, Any]:
    living = conn.execute("SELECT COUNT(*) FROM people WHERE status = 'alive'").fetchone()[0]
    households = conn.execute(
        "SELECT COUNT(DISTINCT household_id) FROM people WHERE status = 'alive' AND household_id IS NOT NULL"
    ).fetchone()[0]
    has_bldg = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='buildings'").fetchone()
    bldg_cnt = conn.execute("SELECT COUNT(*) FROM buildings").fetchone()[0] if has_bldg else 0
    payload = {
        "livingResidents": living,
        "households": households,
        "buildings": bldg_cnt,
        "updatedMonth": updated_month,
    }
    out_path.write_text(
        "/* Auto-generated from db/dregthorpe.db via scripts/tick.py */\n"
        "window.DREGTHORPE_STATS = " + json.dumps(payload) + ";\n",
        encoding="utf-8",
    )
    return payload


def update_policing_next_dropin(next_date_iso: str, policing_path: pathlib.Path = POLICING_JS) -> bool:
    """Update nextDropIn.when in data/policing.js to the next 2nd Saturday."""
    if not policing_path.exists():
        return False
    d = datetime.date.fromisoformat(next_date_iso)
    formatted = f"Saturday {d.day} {MONTH_NAMES[d.month]} {d.year}, 10:00\u201311:30"
    text = policing_path.read_text(encoding="utf-8")
    pattern = re.compile(r'(nextDropIn\s*:\s*\{[^}]*?when\s*:\s*")([^"]+)(")', re.DOTALL)
    new_text, n = pattern.subn(rf"\g<1>{formatted}\g<3>", text, count=1)
    if n and new_text != text:
        policing_path.write_text(new_text, encoding="utf-8")
        return True
    return False


def eligible_threads(conn: sqlite3.Connection, as_of: datetime.date, limit: int = 3) -> list[dict[str, Any]]:
    """Return active threads past their cooldown_days as of `as_of`."""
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


def queue_month_vitals_events(conn: sqlite3.Connection, month: str) -> int:
    """Ensure every vital_event for `month` has a scheduled `vital_publish` event in sim_events."""
    rows = conn.execute(
        "SELECT id, event_date, event_type, notice_ref, notice_title FROM vital_events WHERE event_month = ?",
        (month,),
    ).fetchall()
    added = 0
    for r in rows:
        key = f"vital_publish:{r['notice_ref']}"
        res = sim_calendar.queue_event(
            conn,
            event_key=key,
            scheduled_date=r["event_date"],
            event_type="vital_publish",
            tier="auto",
            payload={
                "month": month,
                "vital_id": r["id"],
                "event_type": r["event_type"],
                "notice_ref": r["notice_ref"],
                "notice_title": r["notice_title"],
            },
        )
        if res:
            added += 1
    return added


def write_editorial_brief(
    conn: sqlite3.Connection,
    as_of: datetime.date,
    events: list[dict[str, Any]],
    out_dir: pathlib.Path,
    is_monthly_signoff: bool = False,
) -> pathlib.Path:
    """Write a structured curator/agent brief with pre-picked census residents & cooled-down threads."""
    out_dir.mkdir(parents=True, exist_ok=True)
    if is_monthly_signoff:
        ym = as_of.strftime("%Y-%m")
        path = out_dir / f"{ym}-monthly-signoff.md"
        heading = f"# Dregthorpe Monthly Main Run & Newsletter Sign-Off — {MONTH_NAMES[as_of.month]} {as_of.year}"
    else:
        path = out_dir / f"{as_of.isoformat()}-brief.md"
        heading = f"# Dregthorpe Editorial Brief — {as_of.isoformat()}"

    lines = [
        heading,
        "",
        f"Generated by `scripts/tick.py` on `{as_of.isoformat()}`.",
        "",
        "## Due Events",
    ]
    for ev in events:
        lines.append(f"- **#{ev['id']}** `{ev['event_type']}` ({ev['scheduled_date']}, tier: `{ev['tier']}`)")
        if ev["payload"]:
            lines.append(f"  - Payload: `{json.dumps(ev['payload'])}`")

        # Attach pre-picked census residents relevant to the event type
        etype = ev["event_type"]
        if etype == "annual_scuttle_run":
            picks = census_picker.pick_residents(conn, "scuttle_runner", as_of, count=2, seed_key=ev["event_key"])
            lines.append("  - **Suggested Scuttle Run Winner Candidates (from `dregthorpe.db`):**")
            for p in picks:
                lines.append(f"    - `{p['full_name']}` (id `{p['id']}`, age {p['age']}, {p['occupation']}, {p['address']})")
        elif etype == "sport_result":
            preset = "cricket_player" if ev["payload"].get("sport") == "cricket" else "albion_player"
            picks = census_picker.pick_residents(conn, preset, as_of, count=2, seed_key=ev["event_key"])
            lines.append("  - **Suggested Local Players / Scorers (from `dregthorpe.db`):**")
            for p in picks:
                lines.append(f"    - `{p['full_name']}` (id `{p['id']}`, age {p['age']}, {p['occupation']})")
        elif etype in ("noticeboard_rotate", "council_news", "monthly_signoff_prep"):
            picks = census_picker.pick_residents(conn, "letter_writer", as_of, count=2, seed_key=ev["event_key"])
            lines.append("  - **Suggested Census Residents for Letters / Notices:**")
            for p in picks:
                lines.append(f"    - `{p['full_name']}` (id `{p['id']}`, age {p['age']}, {p['occupation']}, {p['address']})")

    threads = eligible_threads(conn, as_of, limit=4)
    lines.extend(["", "## Cooled-Down Threads Ready to Advance"])
    if threads:
        for t in threads:
            guard = " **[NEVER EXPLAIN]**" if t["never_explain"] else ""
            lines.append(f"- **{t['title']}** (`{t['slug']}`, last touched `{t['last_touched_date']}`){guard}: {t['notes']}")
    else:
        lines.append("- All active threads are currently inside cooldown windows; keep updates quiet and mundane.")

    if is_monthly_signoff:
        ym = as_of.strftime("%Y-%m")
        lines.extend(
            [
                "",
                "## Monthly Sign-Off Checklist (Before Merging & Sending Newsletter)",
                f"- [ ] Confirm `db/vitals.py` births, deaths, and housing turnover for `{ym}`",
                "- [ ] Review `data/news.js`, `data/minutes.js`, `data/noticeboard.js`, and `data/policing.js`",
                f"- [ ] Check `editions/{ym}-newsletter.html` and `editions/{ym}-newsletter.txt`",
                "- [ ] Verify `python scripts/lint_canon.py` passes with 0 errors",
                "- [ ] Merge PR, then dispatch newsletter via EmailOctopus",
            ]
        )

    lines.extend(
        [
            "",
            "## Mark Complete",
            "After publishing, run:",
            "```bash",
        ]
    )
    for ev in events:
        lines.append(f"python scripts/tick.py --complete {ev['id']}")
    lines.append("```")
    lines.append("")

    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def run_tick(
    db_path: pathlib.Path,
    as_of: datetime.date,
    dry_run: bool = False,
    export_files: bool = True,
    pending_dir: pathlib.Path = PENDING_DIR,
) -> dict[str, Any]:
    """Execute one idempotent daily tick for `as_of`."""
    conn = get_conn(db_path)
    summary: dict[str, Any] = {
        "date": as_of.isoformat(),
        "dry_run": dry_run,
        "seeded_events": [],
        "auto_changes": [],
        "editorial_due": [],
        "signoff_due": [],
        "brief_paths": [],
    }
    try:
        ensure_schema(conn)
        sim_calendar.seed_threads(conn)

        # Ensure current month (and next month once past the 24th) is seeded
        ym = as_of.strftime("%Y-%m")
        summary["seeded_events"].extend(
            sim_calendar.seed_month_events(conn, as_of.year, as_of.month, daily_news_from=as_of)
        )
        if as_of.day >= 25:
            ny, nm = sim_calendar.next_month_ym(as_of.year, as_of.month)
            summary["seeded_events"].extend(
                sim_calendar.seed_month_events(conn, ny, nm, daily_news_from=datetime.date(ny, nm, 1))
            )

        # 1. Daily housekeeping: advance stateful weather, Report-It ledger & expire noticeboard slips
        weather_state = weather_sim.advance_daily_weather(
            conn, as_of, dry_run=dry_run, export_files=export_files
        )
        summary["weather"] = weather_state
        report_changes = report_it_sim.advance_report_it(
            conn, as_of, weather_state=weather_state, dry_run=dry_run, export_files=export_files
        )
        for rc in report_changes:
            summary["auto_changes"].append(f"[{as_of.isoformat()}] report_it: {rc}")
        albion_changes = albion_sim.advance_albion(
            conn, as_of, weather_state=weather_state, dry_run=dry_run, export_files=export_files
        )
        for ac in albion_changes:
            summary["auto_changes"].append(f"[{as_of.isoformat()}] albion: {ac}")
        expired_slips = nb_mod.expire_slips(conn, as_of.isoformat())
        need_noticeboard_export = False
        need_stats_export = False
        if expired_slips:
            summary["auto_changes"].append(f"Expired {len(expired_slips)} noticeboard slip(s): {', '.join(expired_slips)}")
            need_noticeboard_export = True

        # 2. Fetch all due pending events
        rows = conn.execute(
            """
            SELECT id, event_key, scheduled_date, event_type, tier, payload_json
            FROM sim_events
            WHERE status = 'pending' AND scheduled_date <= ?
            ORDER BY scheduled_date ASC, id ASC
            """,
            (as_of.isoformat(),),
        ).fetchall()

        editorial_batch: list[dict[str, Any]] = []
        signoff_batch: list[dict[str, Any]] = []

        for r in rows:
            ev = {
                "id": r["id"],
                "event_key": r["event_key"],
                "scheduled_date": r["scheduled_date"],
                "event_type": r["event_type"],
                "tier": r["tier"],
                "payload": json.loads(r["payload_json"] or "{}"),
            }
            etype = ev["event_type"]
            tier = ev["tier"]

            if tier == "auto":
                note = ""
                if etype == "council_meeting":
                    # Causally schedule +2d minutes_publish & +3d council_news
                    meet_d = datetime.date.fromisoformat(ev["scheduled_date"])
                    min_d = meet_d + datetime.timedelta(days=2)
                    news_d = meet_d + datetime.timedelta(days=3)
                    m_ym = ev["payload"].get("month", ym)
                    sim_calendar.queue_event(
                        conn,
                        event_key=f"{m_ym}:minutes_publish",
                        scheduled_date=min_d,
                        event_type="minutes_publish",
                        tier="editorial",
                        payload={
                            "month": m_ym,
                            "meeting_ref": ev["payload"].get("meeting_ref"),
                            "meeting_date": ev["scheduled_date"],
                            "annual_hook": ev["payload"].get("annual_hook"),
                        },
                        parent_event_id=ev["id"],
                    )
                    sim_calendar.queue_event(
                        conn,
                        event_key=f"{m_ym}:council_news",
                        scheduled_date=news_d,
                        event_type="council_news",
                        tier="editorial",
                        payload={
                            "month": m_ym,
                            "meeting_ref": ev["payload"].get("meeting_ref"),
                        },
                        parent_event_id=ev["id"],
                    )
                    note = f"Full Council held ({ev['payload'].get('meeting_ref')}); queued minutes for {min_d.isoformat()} and news for {news_d.isoformat()}."

                elif etype == "policing_dropin_advance":
                    next_d = ev["payload"].get("next_date")
                    if next_d and export_files and not dry_run:
                        updated = update_policing_next_dropin(next_d)
                        note = f"Advanced Cuppa with a Copper to {next_d} (policing.js updated={updated})."
                    else:
                        note = f"Would advance Cuppa with a Copper to {next_d}."

                elif etype == "demographics_quarterly":
                    counts = demographics.run_quarterly_demographics(conn, as_of.isoformat())
                    need_stats_export = True
                    note = f"Quarterly demographics updated: {counts}"

                elif etype == "vital_publish":
                    need_noticeboard_export = True
                    need_stats_export = True
                    note = f"Published vital event {ev['payload'].get('notice_ref')} ({ev['payload'].get('notice_title')})."

                elif etype == "thursday_noticeboard":
                    thu_date = datetime.date.fromisoformat(ev["scheduled_date"])
                    added_ads = thursday_notices.rotate_thursday_small_ads(
                        conn, thu_date, count=int(ev["payload"].get("new_small_ads", 1))
                    )
                    bdays = thursday_notices.get_birthdays_this_week(conn, thu_date, max_notices=4)
                    need_noticeboard_export = True
                    need_stats_export = True
                    ads_txt = "; ".join(added_ads) if added_ads else "no new small ads needed"
                    note = f"Thursday noticeboard refresh ({ads_txt}; {len(bdays)} weekly birthdays; Births & Deaths synced)."

                else:
                    note = f"Processed auto event {etype}."

                summary["auto_changes"].append(f"[{ev['scheduled_date']}] {etype}: {note}")
                if not dry_run:
                    conn.execute(
                        """
                        UPDATE sim_events
                        SET status = 'done', result_note = ?, processed_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
                        WHERE id = ?
                        """,
                        (note, ev["id"]),
                    )

            elif tier == "signoff":
                # 1st-of-month main run prep: simulate vitals if not yet present for this month
                target_ym = ev["payload"].get("month", ym)
                has_vitals = conn.execute(
                    "SELECT COUNT(*) FROM vital_events WHERE event_month = ?",
                    (target_ym,),
                ).fetchone()[0]
                if not has_vitals and not dry_run and db_path == DEFAULT_DB:
                    subprocess.run(
                        [sys.executable, str(ROOT / "db" / "vitals.py"), "simulate", "--month", target_ym],
                        check=False,
                    )
                added_v = queue_month_vitals_events(conn, target_ym)
                need_noticeboard_export = True
                need_stats_export = True
                note = f"Prepared monthly sign-off for {target_ym} (queued {added_v} date-gated vital events)."
                summary["signoff_due"].append(ev)
                signoff_batch.append(ev)
                if not dry_run:
                    conn.execute(
                        """
                        UPDATE sim_events
                        SET status = 'drafted', result_note = ?, processed_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
                        WHERE id = ?
                        """,
                        (note, ev["id"]),
                    )

            elif tier == "editorial":
                summary["editorial_due"].append(ev)
                editorial_batch.append(ev)
                if not dry_run:
                    conn.execute(
                        """
                        UPDATE sim_events
                        SET status = 'drafted', result_note = 'Brief generated in sim/pending/', processed_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
                        WHERE id = ?
                        """,
                        (ev["id"],),
                    )

        # 3. Export updated static JS files if anything changed
        if not dry_run:
            if export_files:
                if need_noticeboard_export:
                    nb_mod.export_noticeboard_js(conn, as_of=as_of.isoformat())
                if need_stats_export or need_noticeboard_export:
                    export_stats_js(conn, updated_month=ym)

                if signoff_batch:
                    p = write_editorial_brief(conn, as_of, signoff_batch, pending_dir, is_monthly_signoff=True)
                    summary["brief_paths"].append(str(p.relative_to(ROOT)))
                if editorial_batch:
                    p = write_editorial_brief(conn, as_of, editorial_batch, pending_dir, is_monthly_signoff=False)
                    summary["brief_paths"].append(str(p.relative_to(ROOT)))

            conn.execute(
                """
                INSERT INTO sim_state (key, value, updated_at)
                VALUES ('last_tick_date', ?, strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                (as_of.isoformat(),),
            )
            conn.commit()
        else:
            conn.rollback()

    finally:
        conn.close()

    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Dregthorpe Daily Discrete-Event Simulation Runner")
    parser.add_argument("--date", default=None, help="Override simulation date (YYYY-MM-DD, defaults to UK today)")
    parser.add_argument("--db", default=str(DEFAULT_DB), help="Path to SQLite database")
    parser.add_argument("--dry-run", action="store_true", help="Preview due events without mutating DB or files")
    parser.add_argument("--init-baseline", default=None, help="Initialize DES tables & seed current month as of YYYY-MM-DD")
    parser.add_argument("--status", action="store_true", help="List upcoming pending/drafted simulation events")
    parser.add_argument("--complete", type=int, default=None, help="Mark a sim_events row ID as done")
    parser.add_argument("--thread", default=None, help="Optional sim_threads slug to update last_touched_date when completing")
    parser.add_argument("--json-out", default=None, help="Write machine-readable tick summary JSON to path")
    args = parser.parse_args()

    db_path = pathlib.Path(args.db)
    as_of = datetime.date.fromisoformat(args.date) if args.date else uk_today()

    if args.init_baseline:
        base_d = datetime.date.fromisoformat(args.init_baseline)
        conn = get_conn(db_path)
        try:
            ensure_schema(conn)
            t_cnt = sim_calendar.seed_threads(conn)
            # Import noticeboard slips if table is empty
            slip_cnt = conn.execute("SELECT COUNT(*) FROM noticeboard_slips").fetchone()[0]
            if slip_cnt == 0:
                slip_cnt = nb_mod.import_from_js(conn, posted_date=base_d.replace(day=1).isoformat())
            created = sim_calendar.seed_month_events(conn, base_d.year, base_d.month, as_of=base_d)
            conn.execute(
                """
                INSERT INTO sim_state (key, value, updated_at)
                VALUES ('last_tick_date', ?, strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                (base_d.isoformat(),),
            )
            conn.commit()
            print(f"Initialized Dregthorpe DES baseline as of {base_d.isoformat()}.")
            print(f"  Threads seeded: {t_cnt} | Noticeboard slips: {slip_cnt} | Month events created: {len(created)}")
            for c in created:
                print(f"  - {c}")
        finally:
            conn.close()
        return

    if args.status:
        conn = get_conn(db_path)
        try:
            ensure_schema(conn)
            rows = conn.execute(
                """
                SELECT id, scheduled_date, tier, status, event_type, event_key
                FROM sim_events
                WHERE status IN ('pending', 'drafted')
                ORDER BY scheduled_date ASC, id ASC
                LIMIT 30
                """
            ).fetchall()
            if not rows:
                print("No pending or drafted simulation events.")
            for r in rows:
                print(f"#{r['id']:3d} | {r['scheduled_date']} | {r['tier']:9s} | {r['status']:7s} | {r['event_type']:24s} | {r['event_key']}")
        finally:
            conn.close()
        return

    if args.complete is not None:
        conn = get_conn(db_path)
        try:
            ensure_schema(conn)
            conn.execute(
                """
                UPDATE sim_events
                SET status = 'done', processed_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
                WHERE id = ?
                """,
                (args.complete,),
            )
            if args.thread:
                conn.execute(
                    "UPDATE sim_threads SET last_touched_date = ? WHERE slug = ?",
                    (as_of.isoformat(), args.thread),
                )
            conn.commit()
            print(f"Marked sim_event #{args.complete} as done.")
        finally:
            conn.close()
        return

    summary = run_tick(db_path=db_path, as_of=as_of, dry_run=args.dry_run)
    if args.json_out:
        pathlib.Path(args.json_out).write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print(f"Dregthorpe DES tick ({summary['date']}, dry_run={summary['dry_run']}):")
    print(f"  Auto changes:  {len(summary['auto_changes'])}")
    for c in summary["auto_changes"]:
        print(f"    - {c}")
    print(f"  Editorial due: {len(summary['editorial_due'])}")
    for e in summary["editorial_due"]:
        print(f"    - #{e['id']} {e['event_type']} ({e['scheduled_date']})")
    print(f"  Sign-off due:  {len(summary['signoff_due'])}")
    for s in summary["signoff_due"]:
        print(f"    - #{s['id']} {s['event_type']} ({s['scheduled_date']})")
    if summary["brief_paths"]:
        print("  Briefs written:")
        for bp in summary["brief_paths"]:
            print(f"    - {bp}")


if __name__ == "__main__":
    main()
