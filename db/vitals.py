"""
Dregthorpe Town Council — Monthly Parish Vitals (Births & Deaths) CLI.

Simulates realistic monthly births and deaths directly against db/dregthorpe.db,
records them in the `vital_events` table, and syncs a "Births & Deaths" section
into data/noticeboard.js so it can run as part of the monthly town update.

Usage:
  python db/vitals.py simulate --month 2026-12
  python db/vitals.py sync-noticeboard --month 2026-12
  python db/vitals.py list --month 2026-12
"""

from __future__ import annotations

import argparse
import calendar
import datetime
import json
import pathlib
import random
import re
import sqlite3
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "db" / "dregthorpe.db"
NOTICEBOARD_JS_PATH = ROOT / "data" / "noticeboard.js"

BOY_NAMES = [
    "Arthur", "George", "Oliver", "Harry", "Jack", "Alfie", "Freddie", "Charlie",
    "Thomas", "Edward", "Henry", "Albert", "Stanley", "William", "Joseph", "Samuel",
    "Isaac", "Benjamin", "Daniel", "Callum", "Lewis", "Owen", "Max", "Archie",
]

GIRL_NAMES = [
    "Evelyn", "Florence", "Ivy", "Elsie", "Ruby", "Grace", "Freya", "Millie",
    "Phoebe", "Charlotte", "Amelia", "Poppy", "Daisy", "Clara", "Hannah", "Emily",
    "Martha", "Beatrice", "Alice", "Mabel", "Eleanor", "Sophie", "Maisie", "Nora",
]

BABY_NAMES_BY_ETHNICITY = {
    "White British": {
        "male": BOY_NAMES,
        "female": GIRL_NAMES,
    },
    "Asian / British Asian": {
        "male": ["Zain", "Ayaan", "Ibrahim", "Yusuf", "Hamza", "Rohan", "Aarav", "Adam", "Sami", "Rayyan"],
        "female": ["Aisha", "Amira", "Zara", "Maya", "Inaya", "Anaya", "Hana", "Layla", "Sana", "Diya"],
    },
    "White Other": {
        "male": ["Jakub", "Kacper", "Filip", "Oskar", "Antoni", "Jan", "Adam", "Mateusz", "Leo", "Tymon"],
        "female": ["Zofia", "Maja", "Hanna", "Lena", "Julia", "Alicja", "Amelia", "Natalia", "Klara"],
    },
    "Black / Black British": {
        "male": ["Micah", "Elijah", "Caleb", "Noah", "Joshua", "Zion", "Ethan", "Isaiah", "Samuel"],
        "female": ["Amara", "Naomi", "Chloe", "Zara", "Maya", "Aria", "Grace", "Lydia", "Hannah"],
    },
    "Mixed / Multiple Ethnic Groups": {
        "male": ["Noah", "Leo", "Kai", "Theo", "Lucas", "Isaac", "Owen", "Ethan", "Daniel", "Adam"],
        "female": ["Maya", "Sienna", "Amara", "Layla", "Chloe", "Freya", "Zara", "Mia", "Grace"],
    },
}

NEUTRAL_FUNERAL_ARRANGEMENTS = [
    "Private family funeral on {date} at {time}.",
    "Cremation at Barnsley Crematorium on {date} at {time}, followed by refreshments afterwards.",
    "Brief service on {date} at {time}—strictly no eulogies, as requested.",
]

DEATH_PLACES_ELDERLY = [
    "at Hargreaves District Hospital",
    "at home",
    "at Clarence Lodge Care Home",
    "at Bramley Park Nursing Home",
]

DEATH_PLACES_YOUNGER = [
    "at Hargreaves District Hospital",
    "at home",
]

FUNERAL_ARRANGEMENTS = [
    "Short service at St. Jude's Parish Church on {date} at {time} (recorded chimes from the lychgate, weather permitting).",
    "Cremation at Barnsley Crematorium on {date} at {time}, followed by tea and sandwiches at The Canal Basin Inn until the trays clear.",
    "Interment at St. Jude's churchyard on {date} at {time}. Refreshments afterwards at the Miners' Welfare (bring a coat, boiler still awaiting part).",
    "Private committal on {date} at {time}; friends welcome afterwards at The Pithead Arms (first round on the estate, after that you are on your own).",
    "Brief service at Barnsley Crematorium on {date} at {time}—strictly no eulogies, as requested.",
]

DEATH_CLOSERS = [
    "Family flowers only; no lilies by request. Enquiries to Gallowgate's.",
    "No flowers, no black ties, and no speeches from the Barnsley side of the family.",
    "Donations in lieu of flowers to St. Jude's Belfry Repair Fund. House clearance provisionally booked with Gallowgate's for Tuesday.",
    "Family flowers only; donations if desired to Dregthorpe Miners' Welfare Institute. Will be missed by most of the street.",
    "No flowers by request. Any queries regarding the allotment shed to be directed to the family, not the committee.",
    "Donations to Hargreaves District Hospital League of Friends. Funeral tea strictly 13:00–14:30.",
]

BIRTH_CLOSERS = [
    "Both mother and baby doing well despite the radiators on Ward 4.",
    "Both doing well; father recovered after a sit-down and a mug of sweet tea.",
    "Home now and already keeping the neighbours awake.",
    "Mother and baby both well. Another name down for St. Jude's Primary.",
]

MONTH_NAMES = [
    "", "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]


def ensure_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS vital_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_month TEXT NOT NULL CHECK (
                event_month GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]'
            ),
            event_type TEXT NOT NULL CHECK (
                event_type IN ('birth', 'death')
            ),
            person_id INTEGER NOT NULL REFERENCES people (id) ON DELETE CASCADE,
            event_date TEXT NOT NULL CHECK (
                event_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
            ),
            notice_ref TEXT NOT NULL UNIQUE,
            notice_title TEXT NOT NULL,
            notice_body TEXT NOT NULL,
            posted_by TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
        )
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_vital_events_month ON vital_events (event_month)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_vital_events_type ON vital_events (event_type)")


def parse_month(month_str: str) -> tuple[int, int]:
    if not re.fullmatch(r"\d{4}-\d{2}", month_str):
        raise ValueError(f"Month must be YYYY-MM, got: {month_str}")
    year, month = int(month_str[:4]), int(month_str[5:7])
    if not (1 <= month <= 12):
        raise ValueError(f"Invalid month: {month_str}")
    return year, month


def age_on(dob_iso: str, ref: datetime.date) -> int:
    dob = datetime.date.fromisoformat(dob_iso)
    years = ref.year - dob.year
    if (ref.month, ref.day) < (dob.month, dob.day):
        years -= 1
    return years


def format_uk_date(iso_date: str) -> str:
    d = datetime.date.fromisoformat(iso_date)
    return f"{d.day} {MONTH_NAMES[d.month]}"


def prev_month_window(year: int, month: int) -> tuple[datetime.date, datetime.date]:
    """Notices published in YYYY-MM typically cover events from the prior ~3 weeks."""
    if month == 1:
        py, pm = year - 1, 12
    else:
        py, pm = year, month - 1
    last_day = calendar.monthrange(py, pm)[1]
    start = datetime.date(py, pm, max(1, last_day - 24))
    end = datetime.date(py, pm, last_day)
    return start, end


def next_notice_seq(conn: sqlite3.Connection, yy: str) -> int:
    rows = conn.execute(
        "SELECT notice_ref FROM vital_events WHERE notice_ref LIKE ?",
        (f"BM/{yy}/%",),
    ).fetchall()
    highest = 0
    for (ref,) in rows:
        m = re.search(r"/(\d+)$", ref)
        if m:
            highest = max(highest, int(m.group(1)))
    return highest + 1


def simulate_deaths(
    conn: sqlite3.Connection,
    rng: random.Random,
    month_str: str,
    count: int,
    start_seq: int,
) -> tuple[list[dict[str, Any]], int]:
    year, month = parse_month(month_str)
    win_start, win_end = prev_month_window(year, month)
    ref_date = win_end

    # Only select non-key living residents (notoriety < 60 protects councillors & town figures)
    has_buildings = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='buildings'"
    ).fetchone()
    if has_buildings:
        rows = conn.execute(
            """
            SELECT p.id, p.first_name, p.last_name, p.date_of_birth, p.gender, p.occupation, p.household_id,
                   b.street, b.postcode, p.ethnicity
            FROM people p
            LEFT JOIN buildings b ON p.building_id = b.id
            WHERE p.status = 'alive' AND p.notoriety_score < 60
            ORDER BY p.id
            """
        ).fetchall()
    else:
        rows = [
            (*r, None, None, "White British")
            for r in conn.execute(
                """
                SELECT id, first_name, last_name, date_of_birth, gender, occupation, household_id
                FROM people
                WHERE status = 'alive' AND notoriety_score < 60
                ORDER BY id
                """
            ).fetchall()
        ]

    candidates: list[tuple[dict[str, Any], float]] = []
    for r in rows:
        person = {
            "id": r[0],
            "first_name": r[1],
            "last_name": r[2],
            "date_of_birth": r[3],
            "gender": r[4],
            "occupation": r[5],
            "household_id": r[6],
            "street": r[7],
            "postcode": r[8],
            "ethnicity": r[9] or "White British",
        }
        age = age_on(person["date_of_birth"], ref_date)
        if age >= 85:
            weight = 14.0
        elif age >= 78:
            weight = 7.0
        elif age >= 70:
            weight = 2.5
        elif age >= 60:
            weight = 0.6
        else:
            continue
        person["age"] = age
        candidates.append((person, weight))

    chosen: list[dict[str, Any]] = []
    pool = list(candidates)
    for _ in range(min(count, len(pool))):
        weights = [w for _, w in pool]
        pick = rng.choices(pool, weights=weights, k=1)[0]
        chosen.append(pick[0])
        pool = [item for item in pool if item[0]["id"] != pick[0]["id"]]

    # Sample distinct places, arrangements, and closers so no two notices read alike
    arrangements_pool = list(FUNERAL_ARRANGEMENTS)
    rng.shuffle(arrangements_pool)
    closers_pool = list(DEATH_CLOSERS)
    rng.shuffle(closers_pool)
    places_pool = list(DEATH_PLACES_ELDERLY)
    rng.shuffle(places_pool)
    times_pool = ["10:30", "11:00", "11:30", "13:30", "14:00"]
    rng.shuffle(times_pool)

    events: list[dict[str, Any]] = []
    yy = str(year)[2:]
    seq = start_seq

    for idx, p in enumerate(chosen):
        span = (win_end - win_start).days
        event_dt = win_start + datetime.timedelta(days=rng.randint(0, max(0, span)))
        event_iso = event_dt.isoformat()

        spouse_row = conn.execute(
            """
            SELECT p.first_name, p.last_name, p.status
            FROM relationships r
            JOIN people p ON (
                (r.person_a_id = ? AND p.id = r.person_b_id) OR
                (r.person_b_id = ? AND p.id = r.person_a_id)
            )
            WHERE r.relationship_type = 'spouse'
            LIMIT 1
            """,
            (p["id"], p["id"]),
        ).fetchone()

        children_rows = conn.execute(
            """
            SELECT p.first_name
            FROM relationships r
            JOIN people p ON p.id = r.person_b_id
            WHERE r.person_a_id = ? AND r.relationship_type = 'parent' AND p.status = 'alive'
            ORDER BY p.date_of_birth
            """,
            (p["id"],),
        ).fetchall()

        if p["age"] >= 76:
            place_phrase = places_pool[idx % len(places_pool)]
        else:
            place_phrase = DEATH_PLACES_YOUNGER[idx % len(DEATH_PLACES_YOUNGER)]

        occ = (p["occupation"] or "").strip()
        street = (p.get("street") or "").strip()
        pc = (p.get("postcode") or "").strip()
        addr_part = f"of {street} ({pc})" if (street and pc) else (f"of {street}" if street else "in Dregthorpe")
        occ_clause = ""
        if occ and occ.lower().startswith("retired "):
            former = occ[8:].strip().lower()
            occ_clause = f" Formerly a {former}, {addr_part}."
        elif street:
            occ_clause = f" Formerly {addr_part}."

        kin_parts: list[str] = []
        if spouse_row:
            sp_first, _, sp_status = spouse_row
            role = "husband" if p["gender"] == "male" else "wife"
            if sp_status == "alive":
                kin_parts.append(f"Husband of {sp_first}" if role == "husband" else f"Wife of {sp_first}")
            else:
                kin_parts.append(f"Late {role} of {sp_first}")

        child_names = [c[0] for c in children_rows[:3]]
        if child_names:
            parent_word = "father" if p["gender"] == "male" else "mother"
            if len(child_names) == 1:
                c_str = child_names[0]
            elif len(child_names) == 2:
                c_str = f"{child_names[0]} and {child_names[1]}"
            else:
                c_str = f"{child_names[0]}, {child_names[1]}, and {child_names[2]}"
            if kin_parts:
                kin_parts.append(f"and {parent_word} of {c_str}.")
            else:
                kin_parts.append(f"{parent_word.capitalize()} of {c_str}.")
        elif kin_parts:
            kin_parts[-1] += "."

        kin_sentence = (" " + " ".join(kin_parts)) if kin_parts else ""

        funeral_dt = event_dt + datetime.timedelta(days=rng.randint(10, 17))
        funeral_time = times_pool[idx % len(times_pool)]
        if p.get("ethnicity") == "Asian / British Asian":
            arr_template = NEUTRAL_FUNERAL_ARRANGEMENTS[idx % len(NEUTRAL_FUNERAL_ARRANGEMENTS)]
        else:
            arr_template = arrangements_pool[idx % len(arrangements_pool)]
        arrangement = arr_template.format(
            date=format_uk_date(funeral_dt.isoformat()),
            time=funeral_time,
        )
        closer = closers_pool[idx % len(closers_pool)]

        openers = [
            f"Died {place_phrase} on {format_uk_date(event_iso)}, aged {p['age']}.",
            f"Passed away on {format_uk_date(event_iso)} {place_phrase}, aged {p['age']}.",
            f"On {format_uk_date(event_iso)}, {place_phrase}, aged {p['age']}.",
        ]
        opener = openers[idx % len(openers)]

        notice_ref = f"BM/{yy}/{seq:03d}"
        seq += 1
        notice_title = f"DEATH: {p['last_name'].upper()}, {p['first_name']}"
        notice_body = f"{opener}{occ_clause}{kin_sentence} {arrangement} {closer}"

        conn.execute("UPDATE people SET status = 'deceased' WHERE id = ?", (p["id"],))
        conn.execute(
            """
            INSERT INTO vital_events (
                event_month, event_type, person_id, event_date,
                notice_ref, notice_title, notice_body, posted_by
            ) VALUES (?, 'death', ?, ?, ?, ?, ?, 'Parish Register')
            """,
            (month_str, p["id"], event_iso, notice_ref, notice_title, notice_body),
        )
        events.append({"type": "death", "ref": notice_ref, "title": notice_title})

    return events, seq


def simulate_births(
    conn: sqlite3.Connection,
    rng: random.Random,
    month_str: str,
    count: int,
    start_seq: int,
) -> tuple[list[dict[str, Any]], int]:
    year, month = parse_month(month_str)
    win_start, win_end = prev_month_window(year, month)
    ref_date = win_end

    couples = conn.execute(
        """
        SELECT
            p1.id, p1.first_name, p1.last_name, p1.date_of_birth, p1.gender, p1.household_id, p1.building_id, p1.ethnicity,
            p2.id, p2.first_name, p2.last_name, p2.date_of_birth, p2.gender, p2.ethnicity
        FROM relationships r
        JOIN people p1 ON r.person_a_id = p1.id
        JOIN people p2 ON r.person_b_id = p2.id
        WHERE r.relationship_type = 'spouse'
          AND p1.status = 'alive'
          AND p2.status = 'alive'
          AND p1.notoriety_score < 60
          AND p2.notoriety_score < 60
        ORDER BY r.id
        """
    ).fetchall()

    eligible: list[dict[str, Any]] = []
    for row in couples:
        a = {"id": row[0], "first": row[1], "last": row[2], "dob": row[3], "gender": row[4], "hh": row[5], "bldg": row[6], "eth": row[7] or "White British"}
        b = {"id": row[8], "first": row[9], "last": row[10], "dob": row[11], "gender": row[12], "hh": row[5], "bldg": row[6], "eth": row[13] or "White British"}
        if a["gender"] == b["gender"]:
            continue
        mother = a if a["gender"] == "female" else b
        father = b if a["gender"] == "female" else a
        m_age = age_on(mother["dob"], ref_date)
        if not (22 <= m_age <= 39):
            continue

        recent_cutoff = (ref_date - datetime.timedelta(days=420)).isoformat()
        has_infant = conn.execute(
            """
            SELECT 1 FROM people
            WHERE household_id = ? AND date_of_birth >= ?
            LIMIT 1
            """,
            (mother["hh"], recent_cutoff),
        ).fetchone()
        if has_infant:
            continue

        eligible.append({"mother": mother, "father": father, "household_id": mother["hh"], "building_id": mother["bldg"]})

    chosen = rng.sample(eligible, k=min(count, len(eligible)))
    birth_closers = list(BIRTH_CLOSERS)
    rng.shuffle(birth_closers)

    events: list[dict[str, Any]] = []
    yy = str(year)[2:]
    seq = start_seq

    for idx, c in enumerate(chosen):
        mother = c["mother"]
        father = c["father"]
        span = (win_end - win_start).days
        birth_dt = win_start + datetime.timedelta(days=rng.randint(0, max(0, span)))
        birth_iso = birth_dt.isoformat()

        baby_gender = rng.choice(["male", "female"])
        baby_eth = mother["eth"] if mother["eth"] == father["eth"] else "Mixed / Multiple Ethnic Groups"
        eth_pool = BABY_NAMES_BY_ETHNICITY.get(baby_eth, BABY_NAMES_BY_ETHNICITY["White British"])
        base_names = eth_pool["male"] if baby_gender == "male" else eth_pool["female"]
        existing_names = {
            r[0]
            for r in conn.execute(
                "SELECT first_name FROM people WHERE household_id = ?",
                (c["household_id"],),
            ).fetchall()
        }
        name_pool = [n for n in base_names if n not in existing_names]
        baby_first = rng.choice(name_pool or base_names)
        baby_last = father["last"]

        cur = conn.execute(
            """
            INSERT INTO people (
                first_name, last_name, date_of_birth, gender, ethnicity, origin,
                household_id, building_id, employer_id, occupation,
                economic_status, civic_role, personality_traits, bio,
                notoriety_score, status
            ) VALUES (?, ?, ?, ?, ?, 'Born in Dregthorpe', ?, ?, NULL, 'Pre-school', 'child', NULL, '[]', ?, 0, 'alive')
            """,
            (
                baby_first,
                baby_last,
                birth_iso,
                baby_gender,
                baby_eth,
                c["household_id"],
                c["building_id"],
                f"Born at Hargreaves District Hospital in {MONTH_NAMES[birth_dt.month]} {birth_dt.year}.",
            ),
        )
        baby_id = cur.lastrowid

        for parent_id in (mother["id"], father["id"]):
            conn.execute(
                """
                INSERT INTO relationships (
                    person_a_id, person_b_id, relationship_type, category, strength, notes, started_at
                ) VALUES (?, ?, 'parent', 'family', 95, 'Recorded via parish vitals', ?)
                """,
                (parent_id, baby_id, birth_iso),
            )

        older_sibs = conn.execute(
            """
            SELECT p.id, p.first_name
            FROM relationships r
            JOIN people p ON p.id = r.person_b_id
            WHERE r.person_a_id = ? AND r.relationship_type = 'parent' AND p.id != ? AND p.status = 'alive'
            ORDER BY p.date_of_birth
            """,
            (mother["id"], baby_id),
        ).fetchall()

        for sib_id, _ in older_sibs:
            conn.execute(
                """
                INSERT INTO relationships (
                    person_a_id, person_b_id, relationship_type, category, strength, notes, started_at
                ) VALUES (?, ?, 'sibling', 'family', 80, 'Recorded via parish vitals', ?)
                """,
                (sib_id, baby_id, birth_iso),
            )

        lbs = rng.randint(6, 9)
        oz = rng.randint(1, 15)
        child_word = "son" if baby_gender == "male" else "daughter"
        sib_word = "brother" if baby_gender == "male" else "sister"

        sib_clause = ""
        if older_sibs:
            sib_names = [s[1] for s in older_sibs[:2]]
            s_str = sib_names[0] if len(sib_names) == 1 else f"{sib_names[0]} and {sib_names[1]}"
            sib_clause = f" A little {sib_word} for {s_str}."

        closer = birth_closers[idx % len(birth_closers)]
        notice_ref = f"BM/{yy}/{seq:03d}"
        seq += 1
        notice_title = f"BIRTH: {baby_last.upper()}"
        notice_body = (
            f"To {mother['first']} and {father['first']}, on {format_uk_date(birth_iso)} at Hargreaves District Hospital, "
            f"a {child_word}, {baby_first} ({lbs}lb {oz}oz).{sib_clause} {closer}"
        )

        conn.execute(
            """
            INSERT INTO vital_events (
                event_month, event_type, person_id, event_date,
                notice_ref, notice_title, notice_body, posted_by
            ) VALUES (?, 'birth', ?, ?, ?, ?, ?, 'Family Notice')
            """,
            (month_str, baby_id, birth_iso, notice_ref, notice_title, notice_body),
        )
        events.append({"type": "birth", "ref": notice_ref, "title": notice_title})

    return events, seq


def cmd_simulate(args: argparse.Namespace) -> None:
    year, month = parse_month(args.month)
    conn = sqlite3.connect(DB_PATH)
    try:
        ensure_schema(conn)
        existing = conn.execute(
            "SELECT COUNT(*) FROM vital_events WHERE event_month = ?",
            (args.month,),
        ).fetchone()[0]

        if existing and not args.force:
            print(f"Vitals for {args.month} already exist ({existing} records). Pass --force to regenerate.")
            return

        if existing and args.force:
            prev = conn.execute(
                "SELECT event_type, person_id FROM vital_events WHERE event_month = ?",
                (args.month,),
            ).fetchall()
            for etype, pid in prev:
                if etype == "death":
                    conn.execute("UPDATE people SET status = 'alive' WHERE id = ?", (pid,))
                elif etype == "birth":
                    conn.execute("DELETE FROM people WHERE id = ?", (pid,))
            conn.execute("DELETE FROM vital_events WHERE event_month = ?", (args.month,))

        seed = args.seed if args.seed is not None else int(f"{year}{month:02d}17")
        rng = random.Random(seed)
        yy = str(year)[2:]
        seq = next_notice_seq(conn, yy)

        births, seq = simulate_births(conn, rng, args.month, args.births, seq)
        deaths, seq = simulate_deaths(conn, rng, args.month, args.deaths, seq)
        conn.commit()

        print(f"Simulated {args.month}: {len(births)} birth(s), {len(deaths)} death(s).")
        for ev in births + deaths:
            print(f"  [{ev['ref']}] {ev['title']}")
    finally:
        conn.close()


def cmd_sync_noticeboard(args: argparse.Namespace) -> None:
    conn = sqlite3.connect(DB_PATH)
    try:
        ensure_schema(conn)
        if args.month:
            target_month = args.month
        else:
            row = conn.execute("SELECT MAX(event_month) FROM vital_events").fetchone()
            if not row or not row[0]:
                raise SystemExit("No vital_events found in database. Run `simulate` first.")
            target_month = row[0]

        year, month = parse_month(target_month)
        month_label = f"{MONTH_NAMES[month]} {year}"

        rows = conn.execute(
            """
            SELECT event_type, notice_ref, notice_title, notice_body, posted_by
            FROM vital_events
            WHERE event_month = ?
            ORDER BY CASE event_type WHEN 'birth' THEN 0 ELSE 1 END, event_date DESC, id ASC
            """,
            (target_month,),
        ).fetchall()

        if not rows:
            raise SystemExit(f"No vital events recorded for {target_month}.")

        notices = []
        for etype, ref, title, body, posted_by in rows:
            notices.append(
                {
                    "ref": ref,
                    "format": "official" if etype == "death" else "typed",
                    "kicker": "BEREAVEMENT" if etype == "death" else "BIRTH ANNOUNCEMENT",
                    "title": title,
                    "body": body,
                    "postedBy": posted_by,
                    "expires": f"End of {month_label}",
                }
            )

        section_obj = {
            "id": "births-deaths",
            "title": "Births & Deaths",
            "notices": notices,
        }

        js_text = NOTICEBOARD_JS_PATH.read_text(encoding="utf-8")
        lines = [
            "  // BEGIN_VITALS_SECTION (auto-managed by db/vitals.py)",
            "  {",
            f'    id: "{section_obj["id"]}",',
            f'    title: "{section_obj["title"]}",',
            "    notices: [",
        ]
        for idx, n in enumerate(notices):
            comma = "," if idx < len(notices) - 1 else ""
            lines.extend(
                [
                    "      {",
                    f'        ref: {json.dumps(n["ref"])},',
                    f'        format: {json.dumps(n["format"])},',
                    f'        kicker: {json.dumps(n["kicker"])},',
                    f'        title: {json.dumps(n["title"])},',
                    f'        body: {json.dumps(n["body"])},',
                    f'        postedBy: {json.dumps(n["postedBy"])},',
                    f'        expires: {json.dumps(n["expires"])}',
                    f"      }}{comma}",
                ]
            )
        lines.extend(
            [
                "    ]",
                "  }",
                "  // END_VITALS_SECTION",
            ]
        )
        section_block = "\n".join(lines)

        marker_re = re.compile(
            r"  // BEGIN_VITALS_SECTION.*?// END_VITALS_SECTION",
            re.DOTALL,
        )
        if marker_re.search(js_text):
            updated = marker_re.sub(lambda _: section_block, js_text)
        else:
            closing_idx = js_text.rfind("];")
            if closing_idx == -1:
                raise SystemExit("Could not locate closing `];` in data/noticeboard.js")
            before = js_text[:closing_idx].rstrip()
            if not before.endswith(","):
                before += ","
            updated = before + "\n" + section_block + "\n];\n"

        NOTICEBOARD_JS_PATH.write_text(updated, encoding="utf-8")
        print(f"Synced {len(notices)} Births & Deaths notices ({target_month}) to data/noticeboard.js.")
    finally:
        conn.close()


def cmd_list(args: argparse.Namespace) -> None:
    conn = sqlite3.connect(DB_PATH)
    try:
        ensure_schema(conn)
        if args.month:
            rows = conn.execute(
                "SELECT event_month, event_type, event_date, notice_ref, notice_title FROM vital_events WHERE event_month = ? ORDER BY id",
                (args.month,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT event_month, event_type, event_date, notice_ref, notice_title FROM vital_events ORDER BY event_month DESC, id",
            ).fetchall()
        for r in rows:
            print(f"{r[0]} | {r[1]:5s} | {r[2]} | {r[3]} | {r[4]}")
    finally:
        conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Dregthorpe monthly births & deaths simulator")
    sub = parser.add_subparsers(dest="command", required=True)

    p_sim = sub.add_parser("simulate", help="Simulate monthly births & deaths in dregthorpe.db")
    p_sim.add_argument("--month", required=True, help="Target month (YYYY-MM)")
    p_sim.add_argument("--births", type=int, default=2, help="Number of births (default: 2)")
    p_sim.add_argument("--deaths", type=int, default=3, help="Number of deaths (default: 3)")
    p_sim.add_argument("--seed", type=int, default=None, help="Optional RNG seed")
    p_sim.add_argument("--force", action="store_true", help="Regenerate if month already exists")
    p_sim.set_defaults(func=cmd_simulate)

    p_sync = sub.add_parser("sync-noticeboard", help="Sync Births & Deaths section into data/noticeboard.js")
    p_sync.add_argument("--month", default=None, help="Target month (defaults to latest in DB)")
    p_sync.set_defaults(func=cmd_sync_noticeboard)

    p_list = sub.add_parser("list", help="List recorded vital events")
    p_list.add_argument("--month", default=None, help="Filter by month (YYYY-MM)")
    p_list.set_defaults(func=cmd_list)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
