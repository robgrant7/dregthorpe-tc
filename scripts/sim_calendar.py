"""
Dregthorpe Town Council — Parish Calendar & Recurring Event Seeder.

Computes canonical parish dates (2nd Tuesday Full Council, +2 day minutes,
2nd Saturday Cuppa with a Copper, 1st-of-month newsletter sign-off, seasonal
sport, and annual fixtures like the Easter Monday Slack Hill Scuttle Run
and October Feast of St. Jude) and inserts them idempotently into `sim_events`.
"""

from __future__ import annotations

import calendar
import datetime
import json
import sqlite3
from typing import Any

# Canonical threads mirrored from lore/THREADS.md for cooldown & guardrail tracking
CANONICAL_THREADS: list[dict[str, Any]] = [
    {
        "slug": "north-ward-hum",
        "title": "The 02:15 North Ward Hum",
        "category": "uncanny",
        "status": "active",
        "last_touched_date": "2026-12-01",
        "cooldown_days": 35,
        "never_explain": 1,
        "notes": "Low vibration 02:15-04:00 along Winding House Row, Inkwell Terrace, Slag Heap Lane. NEVER reveal cause.",
    },
    {
        "slug": "no-14-slag-heap-lane",
        "title": "No. 14 Slag Heap Lane",
        "category": "uncanny",
        "status": "active",
        "last_touched_date": "2026-12-01",
        "cooldown_days": 60,
        "never_explain": 1,
        "notes": "Albert Crump refuses all work at No. 14 Slag Heap Lane. NEVER explain what he saw or heard.",
    },
    {
        "slug": "unverified-parish-infrastructure",
        "title": "Unverified Parish Infrastructure & 'Persons Unknown'",
        "category": "uncanny",
        "status": "active",
        "last_touched_date": "2026-12-01",
        "cooldown_days": 60,
        "never_explain": 1,
        "notes": "Unclaimed Slack Hill hatch (strimmed/oiled), self-paying Locker 6 (£18.50 cash since 1983), Bank End Lock loose brick, quarterly AA Book small ad, lychgate tone bleed. NEVER confirm Cold War/hum link or use spy vocabulary.",
    },
    {
        "slug": "leisure-centre-roof",
        "title": "Leisure Centre Roof — Feasibility Review Stage IV",
        "category": "civic",
        "status": "active",
        "last_touched_date": "2026-11-19",
        "cooldown_days": 28,
        "never_explain": 0,
        "notes": "Shallow-end damp patch widening; Cllr. Pendlebury stalling repairs; Stuart Peacock using galvanised buckets.",
    },
    {
        "slug": "st-judes-belfry",
        "title": "St. Jude's Church Belfry & Recorded Bells",
        "category": "civic",
        "status": "active",
        "last_touched_date": "2026-12-01",
        "cooldown_days": 40,
        "never_explain": 0,
        "notes": "Diocesan belfry dispute; Rev. Pemberton plays recorded chimes via loudhailer from lychgate (setting 6).",
    },
    {
        "slug": "bandstand-motion",
        "title": "Bandstand Rebuilding Motion",
        "category": "annual",
        "status": "active",
        "last_touched_date": "2026-11-19",
        "cooldown_days": 300,
        "never_explain": 0,
        "notes": "Cllr. Roy Thackray tables this every November (demolished 1998; plinth holds BT junction box).",
    },
    {
        "slug": "post-office-report-it",
        "title": "Post Office Cash Access & Report-It Portal",
        "category": "civic",
        "status": "active",
        "last_touched_date": "2026-12-01",
        "cooldown_days": 25,
        "never_explain": 0,
        "notes": "Pamela Sutcliffe cash-access petition (400+ signatures); Tuesday queues with 12-digit Report-It slips.",
    },
    {
        "slug": "cut-side-wharf-seating",
        "title": "Cut Side Wharf Outdoor Seating vs. The Pithead Arms",
        "category": "civic",
        "status": "active",
        "last_touched_date": "2026-12-01",
        "cooldown_days": 35,
        "never_explain": 0,
        "notes": "Chloe Naylor's 6 oak benches deferred until May 2027 over sourdough-related litter; Pithead Arms 23:00 bell.",
    },
    {
        "slug": "warm-bank-vs-trolley",
        "title": "Warm Welcomes Paperback Trolley vs. Miners' Welfare Warm Bank",
        "category": "civic",
        "status": "active",
        "last_touched_date": "2026-12-01",
        "cooldown_days": 30,
        "never_explain": 0,
        "notes": "Miners' Welfare £1,200 heating bid deferred to April 2027; Cllr. Butterfield's Agatha Christie trolley.",
    },
    {
        "slug": "mince-museum-glass-eye",
        "title": "Dregthorpe Mince Museum — Missing Wax Butcher Eye",
        "category": "civic",
        "status": "active",
        "last_touched_date": "2026-12-01",
        "cooldown_days": 35,
        "never_explain": 0,
        "notes": "Curator Eunice Wainwright searching for missing left hazel glass eye from 1934 Wax Butcher in Room 2.",
    },
    {
        "slug": "missing-pigeon-norman",
        "title": "Missing Pigeon 'Norman'",
        "category": "character",
        "status": "active",
        "last_touched_date": "2026-12-01",
        "cooldown_days": 35,
        "never_explain": 0,
        "notes": "B. Sutcliffe's blue chequer cock (NEHU-24-8819) missing; neighbours keep returning damp Station Approach woodpigeon.",
    },
    {
        "slug": "mexborough-incident",
        "title": "Dregthorpe Albion & The October Mexborough Incident",
        "category": "uncanny",
        "status": "active",
        "last_touched_date": "2026-12-01",
        "cooldown_days": 45,
        "never_explain": 1,
        "notes": "Away minibus leaves Pithead Arms 12:30 sharp and will not wait. NEVER explain what happened at Mexborough.",
    },
    {
        "slug": "allotment-shed-heights",
        "title": "St. Jude's Allotment Shed Eave Heights",
        "category": "character",
        "status": "active",
        "last_touched_date": "2026-12-01",
        "cooldown_days": 40,
        "never_explain": 0,
        "notes": "Dennis Ibbotson vs. Cllr. Nigel Craddock over strict 7ft 2in shed eave heights and greenhouse glazing.",
    },
    {
        "slug": "hepworth-cawthorne",
        "title": "Cllr. Barry Hepworth & Calder Way Skips",
        "category": "civic",
        "status": "active",
        "last_touched_date": "2026-11-19",
        "cooldown_days": 45,
        "never_explain": 0,
        "notes": "Hepworth's 'informal acquaintance' with Vince Cawthorne; prompt Calder Way resurfacing; Pendlebury's sighs.",
    },
]


def nth_weekday_of_month(year: int, month: int, weekday: int, n: int) -> datetime.date:
    """Return the n-th occurrence (1-indexed) of weekday (Mon=0..Sun=6) in year/month."""
    first_wd, _ = calendar.monthrange(year, month)
    offset = (weekday - first_wd) % 7
    day = 1 + offset + (n - 1) * 7
    return datetime.date(year, month, day)


def last_weekday_of_month(year: int, month: int, weekday: int) -> datetime.date:
    """Return the last occurrence of weekday (Mon=0..Sun=6) in year/month."""
    _, days_in_month = calendar.monthrange(year, month)
    last_day = datetime.date(year, month, days_in_month)
    back = (last_day.weekday() - weekday) % 7
    return last_day - datetime.timedelta(days=back)


def easter_sunday(year: int) -> datetime.date:
    """Anonymous Gregorian algorithm (Computus) for Easter Sunday."""
    a = year % 19
    b = year // 100
    c = year % 100
    d = b // 4
    e = b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i = c // 4
    k = c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = ((h + l - 7 * m + 114) % 31) + 1
    return datetime.date(year, month, day)


def easter_monday(year: int) -> datetime.date:
    return easter_sunday(year) + datetime.timedelta(days=1)


def next_month_ym(year: int, month: int) -> tuple[int, int]:
    return (year + 1, 1) if month == 12 else (year, month + 1)


def queue_event(
    conn: sqlite3.Connection,
    event_key: str,
    scheduled_date: datetime.date | str,
    event_type: str,
    tier: str = "auto",
    payload: dict[str, Any] | None = None,
    parent_event_id: int | None = None,
    status: str = "pending",
) -> int | None:
    """Idempotently insert an event by unique event_key. Returns row id or None if already present."""
    date_str = (
        scheduled_date.isoformat()
        if isinstance(scheduled_date, datetime.date)
        else scheduled_date
    )
    payload_str = json.dumps(payload or {}, sort_keys=True)
    cur = conn.execute(
        """
        INSERT OR IGNORE INTO sim_events
            (event_key, scheduled_date, event_type, tier, status, parent_event_id, payload_json)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (event_key, date_str, event_type, tier, status, parent_event_id, payload_str),
    )
    return cur.lastrowid if cur.rowcount else None


def seed_threads(conn: sqlite3.Connection) -> int:
    """Ensure all canonical lore/THREADS.md entries exist in sim_threads."""
    inserted = 0
    for t in CANONICAL_THREADS:
        cur = conn.execute(
            """
            INSERT OR IGNORE INTO sim_threads
                (slug, title, category, status, last_touched_date, cooldown_days, never_explain, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                t["slug"],
                t["title"],
                t["category"],
                t["status"],
                t["last_touched_date"],
                t["cooldown_days"],
                t["never_explain"],
                t["notes"],
            ),
        )
        inserted += cur.rowcount
    return inserted


def seed_month_events(
    conn: sqlite3.Connection,
    year: int,
    month: int,
    as_of: datetime.date | None = None,
    daily_news_from: datetime.date | None = None,
) -> list[str]:
    """
    Seed all canonical parish events for (year, month).
    If `as_of` is given, events strictly before `as_of` are seeded as 'skipped'
    only when initializing a mid-month baseline (e.g. 2026-12-06).
    """
    ym = f"{year:04d}-{month:02d}"
    created: list[str] = []

    def add(key: str, d: datetime.date, etype: str, tier: str, payload: dict[str, Any]) -> None:
        st = "done" if (as_of is not None and d < as_of and etype == "monthly_signoff_prep") else "pending"
        if as_of is not None and d < as_of and st != "done":
            st = "skipped"
        if queue_event(conn, key, d, etype, tier=tier, payload=payload, status=st):
            created.append(f"{d.isoformat()} [{tier}] {etype} ({key})")

    # 1. 1st of month — Monthly main run & newsletter sign-off PR
    first_day = datetime.date(year, month, 1)
    add(
        f"{ym}:monthly_signoff_prep",
        first_day,
        "monthly_signoff_prep",
        "signoff",
        {"month": ym, "note": "Monthly vitals roll, newsletter build & manual sign-off PR"},
    )

    # 2. Quarterly demographic lifecycle (Jan, Apr, Jul, Oct)
    if month in (1, 4, 7, 10):
        add(
            f"{ym}:demographics_quarterly",
            first_day,
            "demographics_quarterly",
            "auto",
            {"month": ym, "quarter": (month - 1) // 3 + 1},
        )

    # 3. 2nd Tuesday — Full Council meeting (causally queues +2d minutes & +3d news)
    council_day = nth_weekday_of_month(year, month, calendar.TUESDAY, 2)
    council_payload: dict[str, Any] = {
        "month": ym,
        "meeting_ref": f"DTC/{str(year)[2:]}/{month:02d}",
        "committee_id": "full-council",
        "venue": "Council Chamber, Dregthorpe Town Hall",
        "time_range": "19:00 – 21:00",
    }
    if month == 11:
        council_payload["annual_hook"] = "bandstand_motion"
        council_payload["bandstand_year"] = year - 2009  # 2010 = Year 1 -> 2026 = Year 17
    add(f"{ym}:council_meeting", council_day, "council_meeting", "auto", council_payload)

    # 4. 2nd Saturday — Cuppa with a Copper (advances policing.js nextDropIn after it occurs)
    cuppa_day = nth_weekday_of_month(year, month, calendar.SATURDAY, 2)
    next_y, next_m = next_month_ym(year, month)
    next_cuppa = nth_weekday_of_month(next_y, next_m, calendar.SATURDAY, 2)
    add(
        f"{ym}:cuppa_advance",
        cuppa_day + datetime.timedelta(days=1),  # Sunday morning after drop-in
        "policing_dropin_advance",
        "auto",
        {
            "completed_date": cuppa_day.isoformat(),
            "next_date": next_cuppa.isoformat(),
        },
    )

    # 5. Weekly Thursday Noticeboard update (Small Ads rotation + Birthdays This Week + Births & Deaths sync)
    _, days_in_month = calendar.monthrange(year, month)
    em = easter_monday(year)
    st_jude_sat = last_weekday_of_month(year, 10, calendar.SATURDAY) if month == 10 else None
    council_news_day = council_day + datetime.timedelta(days=3)
    min_daily = daily_news_from or as_of or datetime.date(year, month, 1)

    for day_num in range(1, days_in_month + 1):
        d = datetime.date(year, month, day_num)
        if d.weekday() == calendar.THURSDAY:
            add(
                f"{d.isoformat()}:thursday_noticeboard",
                d,
                "thursday_noticeboard",
                "auto",
                {"month": ym, "new_small_ads": 1},
            )
        # 6. Daily Dregthorpe Chronicle news story (random mundane parish life or lore-linked)
        # Skip 1st of month (covered by monthly_signoff_prep), council_news day, and annual fixtures
        if (
            d >= min_daily
            and day_num != 1
            and d != council_news_day
            and d != em
            and d != st_jude_sat
        ):
            add(
                f"{d.isoformat()}:daily_news",
                d,
                "daily_news",
                "editorial",
                {"month": ym, "date": d.isoformat()},
            )

        # 6b. Twice-weekly Letters to the Editor (Wednesdays & Sundays) reacting to recent news & Report-It faults
        if d >= min_daily and d.weekday() in (calendar.WEDNESDAY, calendar.SUNDAY):
            add(
                f"{d.isoformat()}:letters_publish",
                d,
                "letters_publish",
                "editorial",
                {"month": ym, "date": d.isoformat()},
            )

    # 7. Annual Parish Calendar fixtures
    if em.month == month:
        add(
            f"{year}:annual_scuttle_run",
            em,
            "annual_scuttle_run",
            "editorial",
            {
                "year": year,
                "month": ym,
                "event_name": "The Slack Hill Scuttle Run",
                "rule": "Pick physically plausible adult resident (age 18-50) from dregthorpe.db",
            },
        )

    if month == 10 and st_jude_sat is not None:
        add(
            f"{year}:annual_feast_st_jude",
            st_jude_sat,
            "annual_feast_st_jude",
            "editorial",
            {
                "year": year,
                "month": ym,
                "event_name": "The Feast of St. Jude",
                "patron": "Patron saint of lost causes",
            },
        )

    conn.execute(
        """
        INSERT INTO sim_state (key, value, updated_at)
        VALUES ('last_seeded_month', ?, strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
        ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
        """,
        (ym,),
    )
    return created
