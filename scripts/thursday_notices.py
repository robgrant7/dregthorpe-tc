"""
Dregthorpe Town Council — Weekly Thursday Noticeboard & Birthdays Generator.

Runs automatically every Thursday via `scripts/tick.py`:
  1. Generates 1-2 fresh, understated Yorkshire Small Ads / For Sale slips
     drawn from real living census residents & streets in `db/dregthorpe.db`
     (with 14-day ISO expiry dates so they retire automatically).
  2. Queries `db/dregthorpe.db` for living residents celebrating birthdays
     during the upcoming week (Thursday..Wednesday), prioritising milestone
     ages (18, 21, 30, 40, 50, 60, 65, 70, 75, 80, 85, 90, 95, 100+) and
     returning 3-5 understated parish birthday notices.
"""

from __future__ import annotations

import datetime
import hashlib
import random
import sqlite3
from typing import Any

MONTH_NAMES = [
    "", "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]

MILESTONE_AGES = {18, 21, 30, 40, 50, 60, 65, 70, 75, 80, 85, 90, 95, 100, 101, 102}

# Understated, dry Yorkshire small-ad templates (no sunny weather, no real phone numbers)
SMALL_AD_TEMPLATES: list[dict[str, str]] = [
    {
        "format": "postcard",
        "title": "Flymo Hover Mower (Corded, Spares or Repair)",
        "body": "Starts fine when dry, sulks in damp grass which is most of the year. Blade replaced in 2023. £12 cash, buyer collects from {street}. No timewasters.",
    },
    {
        "format": "typed",
        "title": "Sixteen Concrete Paving Flags (2ft x 2ft, Weathered)",
        "body": "Lifted from rear yard on {street} after drain work. Heavy—bring a barrow and someone with a good back. £25 the lot or £2 each if you only want a few.",
    },
    {
        "format": "postcard",
        "title": "Burco Catering Tea Urn (20 Litre, Stainless)",
        "body": "Surplus after church hall clear-out. Boils briskly; tap drips slightly unless turned firmly off. Ideal for allotment hut or club room. £20 ONO, enquire at {street}.",
    },
    {
        "format": "typed",
        "title": "Half-Pallet of Reclaimed Yorkshire Stone Coping",
        "body": "Left over from garden wall repair on {street}. Proper thickness, none of your cast-concrete imitation. £40 the lot, stacked by the back gate.",
    },
    {
        "format": "postcard",
        "title": "Three-Speed Raleigh Shopper Bicycle (Bottle Green)",
        "body": "Front basket slightly bent, Sturmey-Archer gears still click cleanly into second and third. Tyres hold air for about four days. £28, viewings after 17:00 on {street}.",
    },
    {
        "format": "typed",
        "title": "Galvanised Coal Bunker (5 Cwt Capacity, Lid Intact)",
        "body": "No longer needed following boiler swap. Sound bottom, minor rust on hinge. Would also serve for grit salt or allotment tools. £15, collect from {street}.",
    },
    {
        "format": "postcard",
        "title": "Assorted Glass Jam Jars & Kilner Clips (Approx. 40)",
        "body": "Washed and boxed, mostly 1lb size. Free to a good home or £3 donation to St. Jude's Belfry Repair Fund. Leave a note through the door on {street}.",
    },
    {
        "format": "typed",
        "title": "Dimplex Oil-Filled Radiator (2kW, On Castors)",
        "body": "Clicks loudly when heating up but warms a front room well enough. Plug recently checked. £14 cash, collect from {street}.",
    },
    {
        "format": "postcard",
        "title": "Pair of Heavy Velvet Curtains (Burgundy, Lined)",
        "body": "66in x 72in drop. Keep out most of the draught off the front bay. Faint smell of cedarwood from the loft. £15 the pair, {street}.",
    },
    {
        "format": "typed",
        "title": "Aladdin Paraffin Greenhouse Heater & Half-Tin of Fuel",
        "body": "Wick trimmed last autumn. Kept frost off the geraniums through two hard winters. £10, collect from {street} or leave message at Wadsworth's.",
    },
    {
        "format": "postcard",
        "title": "Folding Trestle Table (6ft, Wipe-Clean Top)",
        "body": "Used once for a car boot at Barnsley that got rained off by 08:30. Legs lock solidly. £18 ONO, collect from {street}.",
    },
    {
        "format": "typed",
        "title": "Cast-Iron Fire Grate & Matching Fret (16-Inch)",
        "body": "Removed from front parlour on {street}. Good heavy casting, needs a brush of blacking. £22 cash.",
    },
]

BIRTHDAY_NOTES_ELDERLY = [
    "Quiet tea and Battenberg planned with family.",
    "Still insists on walking down to Market Place for the paper.",
    "Cards welcome; no surprise parties by strict request.",
    "Refreshments at the Miners' Welfare on Saturday afternoon.",
    "Warmest wishes from all the neighbours on {street}.",
]

BIRTHDAY_NOTES_ADULT = [
    "Best wishes from family and friends on {street}.",
    "A pint waiting behind the bar at The Pithead Arms.",
    "Many happy returns from everyone at {street}.",
    "Quiet celebrations planned—weather permitting, indoors.",
]

BIRTHDAY_NOTES_YOUNG = [
    "Congratulations on reaching {age} from all the family on {street}.",
    "Best wishes for the year ahead from everyone on {street}.",
    "Many happy returns from family and friends in Dregthorpe.",
]


def _seed_rng(salt: str) -> random.Random:
    h = int(hashlib.sha256(salt.encode("utf-8")).hexdigest()[:12], 16)
    return random.Random(h)


def _next_nb_ref(conn: sqlite3.Connection, year: int) -> str:
    yy = str(year)[2:]
    prefix = f"NB/{yy}/"
    rows = conn.execute(
        "SELECT ref FROM noticeboard_slips WHERE ref LIKE ?",
        (f"{prefix}%",),
    ).fetchall()
    max_num = 68
    for (ref,) in rows:
        try:
            n = int(str(ref).split("/")[-1])
            if n > max_num:
                max_num = n
        except ValueError:
            pass
    return f"{prefix}{max_num + 1:03d}"


def _street_only(full_address: str | None) -> str:
    if not full_address:
        return "Dregthorpe"
    # e.g. "23 Beck Road, Dregthorpe, DG2 4WS" -> "Beck Road"
    first_part = full_address.split(",")[0].strip()
    tokens = first_part.split(" ", 1)
    if len(tokens) == 2 and any(ch.isdigit() for ch in tokens[0]):
        return tokens[1].strip()
    return first_part or "Dregthorpe"


def rotate_thursday_small_ads(
    conn: sqlite3.Connection,
    as_of: datetime.date,
    count: int = 1,
) -> list[str]:
    """
    Pin `count` fresh Small Ad slip(s) into `noticeboard_slips` with a 14-day expiry.
    Idempotent per Thursday date (skips if slips were already posted on `as_of`).
    """
    iso = as_of.isoformat()
    existing_today = conn.execute(
        "SELECT COUNT(*) FROM noticeboard_slips WHERE posted_date = ? AND section_id = 'small-ads'",
        (iso,),
    ).fetchone()[0]
    if existing_today > 0:
        return []

    # Avoid duplicating currently active titles
    active_titles = {
        r[0]
        for r in conn.execute(
            "SELECT title FROM noticeboard_slips WHERE status = 'active' AND section_id = 'small-ads'"
        ).fetchall()
    }
    pool = [t for t in SMALL_AD_TEMPLATES if t["title"] not in active_titles]
    if not pool:
        return []

    # Pull adult living residents with real building addresses
    residents = conn.execute(
        """
        SELECT p.id, p.first_name, p.last_name, b.full_address
        FROM people p
        JOIN buildings b ON b.id = p.building_id
        WHERE p.status = 'alive'
          AND p.economic_status IN ('employed', 'retired', 'unemployed')
          AND (p.civic_role IS NULL OR p.civic_role = '')
        ORDER BY p.id
        """
    ).fetchall()
    if not residents:
        return []

    rng = _seed_rng(f"thursday-small-ads:{iso}")
    chosen_templates = rng.sample(pool, k=min(count, len(pool)))
    expires_d = as_of + datetime.timedelta(days=14)
    expires_label = f"{expires_d.day} {MONTH_NAMES[expires_d.month][:3]} {expires_d.year}"

    added: list[str] = []
    for tmpl in chosen_templates:
        pid, fn, ln, full_addr = rng.choice(residents)
        street = _street_only(full_addr)
        ref = _next_nb_ref(conn, as_of.year)
        posted_by = f"{fn[0]}. {ln}"
        body = tmpl["body"].format(street=street)
        conn.execute(
            """
            INSERT INTO noticeboard_slips
                (ref, section_id, format, kicker, title, body, posted_by,
                 expires_label, expires_on, posted_date, person_id, status, sort_order)
            VALUES (?, 'small-ads', ?, 'FOR SALE', ?, ?, ?, ?, ?, ?, ?, 'active', 50)
            """,
            (
                ref,
                tmpl["format"],
                tmpl["title"],
                body,
                posted_by,
                expires_label,
                expires_d.isoformat(),
                iso,
                pid,
            ),
        )
        added.append(f"{ref}: {tmpl['title']} ({posted_by}, {street})")

    return added


def get_birthdays_this_week(
    conn: sqlite3.Connection,
    as_of: datetime.date,
    max_notices: int = 4,
) -> list[dict[str, Any]]:
    """
    Find living residents celebrating birthdays in [as_of, as_of + 6 days],
    prioritising milestone ages (18, 21, 30, 40, 50, 60, 65, 70, 75, 80, 85, 90+).
    Returns formatted notice dicts ready for data/noticeboard.js.
    """
    week_dates = [as_of + datetime.timedelta(days=i) for i in range(7)]
    mm_dd_map = {d.strftime("%m-%d"): d for d in week_dates}
    placeholders = ",".join("?" for _ in mm_dd_map)

    has_buildings = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='buildings'"
    ).fetchone() is not None

    if has_buildings:
        sql = f"""
            SELECT p.id, p.first_name, p.last_name, p.date_of_birth,
                   p.gender, p.notoriety_score, b.full_address
            FROM people p
            LEFT JOIN buildings b ON b.id = p.building_id
            WHERE p.status = 'alive'
              AND substr(p.date_of_birth, 6, 5) IN ({placeholders})
            ORDER BY p.id
        """
    else:
        sql = f"""
            SELECT p.id, p.first_name, p.last_name, p.date_of_birth,
                   p.gender, p.notoriety_score, NULL AS full_address
            FROM people p
            WHERE p.status = 'alive'
              AND substr(p.date_of_birth, 6, 5) IN ({placeholders})
            ORDER BY p.id
        """

    candidates: list[dict[str, Any]] = []
    for pid, fn, ln, dob, gender, notoriety, full_addr in conn.execute(sql, list(mm_dd_map.keys())).fetchall():
        mm_dd = dob[5:10]
        bday = mm_dd_map[mm_dd]
        birth_year = int(dob[:4])
        turning_age = bday.year - birth_year
        if turning_age < 18:
            continue  # Keep children's full names/addresses off public parish board
        candidates.append(
            {
                "id": pid,
                "first_name": fn,
                "last_name": ln,
                "gender": (gender or "").lower(),
                "bday": bday,
                "age": turning_age,
                "is_milestone": turning_age in MILESTONE_AGES or turning_age >= 85,
                "notoriety": notoriety or 0,
                "street": _street_only(full_addr),
            }
        )

    if not candidates:
        return []

    rng = _seed_rng(f"weekly-birthdays:{as_of.isoformat()}")
    milestones = [c for c in candidates if c["is_milestone"]]
    others = [c for c in candidates if not c["is_milestone"]]

    # Sort milestones oldest/highest-notoriety first, with deterministic shuffle within ties
    rng.shuffle(milestones)
    milestones.sort(key=lambda c: (c["age"] >= 80, c["notoriety"]), reverse=True)
    rng.shuffle(others)

    selected = milestones[:max_notices]
    if len(selected) < max_notices and others:
        selected.extend(others[: max_notices - len(selected)])
    selected.sort(key=lambda c: (c["bday"], c["last_name"]))

    week_end = as_of + datetime.timedelta(days=6)
    expires_label = f"{week_end.day} {MONTH_NAMES[week_end.month][:3]} {week_end.year}"

    notices: list[dict[str, Any]] = []
    used_notes: set[str] = set()
    for idx, c in enumerate(selected, start=1):
        bday = c["bday"]
        age = c["age"]
        street = c["street"]
        day_str = f"{bday.day} {MONTH_NAMES[bday.month]}"

        if age >= 70:
            pool_notes = [n for n in BIRTHDAY_NOTES_ELDERLY if n not in used_notes] or BIRTHDAY_NOTES_ELDERLY
            raw_note = rng.choice(pool_notes)
            used_notes.add(raw_note)
            note = raw_note.format(street=street, age=age)
            kicker = f"{_ordinal(age).upper()} BIRTHDAY"
        elif age in (18, 21):
            pool_notes = [n for n in BIRTHDAY_NOTES_YOUNG if n not in used_notes] or BIRTHDAY_NOTES_YOUNG
            raw_note = rng.choice(pool_notes)
            used_notes.add(raw_note)
            note = raw_note.format(street=street, age=age)
            kicker = f"{_ordinal(age).upper()} BIRTHDAY"
        else:
            pool_notes = [n for n in BIRTHDAY_NOTES_ADULT if n not in used_notes] or BIRTHDAY_NOTES_ADULT
            raw_note = rng.choice(pool_notes)
            used_notes.add(raw_note)
            note = raw_note.format(street=street, age=age)
            kicker = "PARISH BIRTHDAY"

        poss = "his" if c["gender"] == "male" else ("her" if c["gender"] == "female" else "their")
        notices.append(
            {
                "ref": f"BD/{str(as_of.year)[2:]}/{as_of.isocalendar().week:02d}{idx}",
                "format": "postcard",
                "kicker": kicker,
                "title": f"{c['first_name']} {c['last_name']} — {age} on {day_str}",
                "body": f"Of {street}, celebrating {poss} {_ordinal(age)} birthday on {day_str}. {note}",
                "postedBy": "Family & Friends",
                "expires": expires_label,
            }
        )

    return notices


def _ordinal(n: int) -> str:
    if 11 <= (n % 100) <= 13:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"
