"""
Dregthorpe Town Council — Live "Report-It" Municipal Fault Ledger Simulator.

Manages the canonical 12-digit Report-It fault ledger (`report_it_faults` in
`db/dregthorpe.db`), exports `data/report-it.js` for `report-it.html`, and
runs daily inside `scripts/tick.py`:
  - Back-populates canonical parish faults & realistic Sep–Dec 2026 backlog
    (idempotent via `ref`).
  - Logs 2–3 fresh everyday or weather-triggered parish faults per week
    (anchored in real streets & living census residents).
  - Slowly shuffles older fault statuses (mostly sideways into bureaucratic
    limbo — `Triaged`, `Referred to Wakefield Contractor`, `Deferred` — with
    occasional temporary patches or dry `Closed — No Action Required`).

Zero external dependencies, zero API cost.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import pathlib
import random
import sqlite3
import sys
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parent.parent
REPORT_IT_JS = ROOT / "data" / "report-it.js"

# Canonical faults grounded in lore/THREADS.md, lore/PLACES.md & site pages
CANONICAL_BACKLOG: list[dict[str, Any]] = [
    {
        "ref": "261212-004192",
        "logged_date": "2026-12-12",
        "updated_date": "2026-12-15",
        "ward": "Pithead & Central",
        "location": "Market Place (Town Hall Annexe Feeder Cabinet)",
        "category": "Street Lighting & Festive Power",
        "summary": "Three-phase festive feeder cabinet tripped during ceremonial switch-on, extinguishing 18ft spruce, all 14 lamp-post motifs, and Annexe porch light.",
        "status": "Referred to Wakefield Contractor",
        "priority": "Priority B (Seasonal)",
        "assigned_to": "Wakefield Electrical Services Ltd.",
        "clerk_note": "Warranty seal intact; local electrician barred from opening cabinet. Temporary 110V halogen floodlight & Cllr. Thackray's rear bicycle lamp operating 16:00–21:00.",
    },
    {
        "ref": "261210-004178",
        "logged_date": "2026-12-10",
        "updated_date": "2026-12-14",
        "ward": "St. Jude's (North Ward)",
        "location": "Winding House Row (Nos. 4–18)",
        "category": "Unclassified Acoustic Nuisance",
        "summary": "Low, steady vibration reported through cellar floors between 02:15 and 04:00; bedside glasses rippling and downstairs radiator pipes ticking.",
        "status": "Under Review",
        "priority": "Priority B",
        "assigned_to": "Environmental Health / Utilities Liaison",
        "clerk_note": "Northern Powergrid, Yorkshire Water, and Coal Authority all deny active plant on this alignment. 19 households now grouped under this reference.",
    },
    {
        "ref": "261207-004155",
        "logged_date": "2026-12-07",
        "updated_date": "2026-12-11",
        "ward": "Bank End & Canal Side",
        "location": "Bank End Lock (South Parapet Wall)",
        "category": "Highways & Footways",
        "summary": "Single coping brick on canal towpath parapet cleanly chiselled free of fresh mortar for second time since autumn. No masonry stolen or damaged.",
        "status": "Triaged",
        "priority": "Priority C",
        "assigned_to": "North Daleshire Highways",
        "clerk_note": "Highways confirmed mortar had cured properly prior to removal by persons unknown. Added to spring pointing schedule.",
    },
    {
        "ref": "261204-004139",
        "logged_date": "2026-12-04",
        "updated_date": "2026-12-09",
        "ward": "St. Jude's (North Ward)",
        "location": "B6680 Slack Hill Verge (Adj. Old Spoil Tip)",
        "category": "Unverified Asset / Verge",
        "summary": "Unmarked battleship-grey steel inspection hatch set into verge; ownership query raised for parish public-liability register. Brambles around hatch found freshly strimmed.",
        "status": "Under Review",
        "priority": "Priority C",
        "assigned_to": "Town Clerk / Asset Register",
        "clerk_note": "BT, Northern Powergrid, Yorkshire Water, and Coal Authority all disclaimed asset in writing. Padlock noted as lightly oiled.",
    },
    {
        "ref": "261202-004114",
        "logged_date": "2026-12-02",
        "updated_date": "2026-12-05",
        "ward": "Pithead & Central",
        "location": "Station Approach (No. 47 Bus Shelter)",
        "category": "Street Furniture & Cleansing",
        "summary": "Resident reports damp woodpigeon permanently occupying timetable ledge and repeated 2cm vertical chalk mark appearing on underside of timetable frame.",
        "status": "Closed — No Action Required",
        "priority": "Priority C",
        "assigned_to": "Parish Lengthsman",
        "clerk_note": "Chalk wiped clean on 4 Dec; woodpigeon confirmed non-statutory wildlife and not Mr. Sutcliffe's racing bird 'Norman'.",
    },
    {
        "ref": "261128-004088",
        "logged_date": "2026-11-28",
        "updated_date": "2026-12-03",
        "ward": "Pithead & Central",
        "location": "Colliery Road (Dregthorpe Leisure Centre Pool Hall)",
        "category": "Civic Buildings",
        "summary": "Shallow-end ceiling damp patch widened by 4 inches since October; slow drip into shallow-end walkway during lane swimming.",
        "status": "Deferred",
        "priority": "Priority B",
        "assigned_to": "Leisure & Amenities Committee",
        "clerk_note": "Deferred pending Feasibility Review Stage IV (Full Council 7–4–1). Duty Manager authorised two galvanised buckets from Wadsworth Ironmongery (max £14).",
    },
    {
        "ref": "261124-004061",
        "logged_date": "2026-11-24",
        "updated_date": "2026-12-01",
        "ward": "St. Jude's (North Ward)",
        "location": "Inkwell Terrace & Slag Heap Lane",
        "category": "Unclassified Acoustic Nuisance",
        "summary": "Further overnight low-frequency cellar hum reported 02:15–03:50; warm floor flagstones noted adjacent to unused coal chutes.",
        "status": "Under Review",
        "priority": "Priority B",
        "assigned_to": "Environmental Health / Utilities Liaison",
        "clerk_note": "Cross-referenced with 261210-004178. No. 3 Shaft plugged with 12ft concrete in 1968; no further inspection feasible.",
    },
    {
        "ref": "261118-004033",
        "logged_date": "2026-11-18",
        "updated_date": "2026-11-26",
        "ward": "Pithead & Central",
        "location": "Market Place (Lamp Column No. 3)",
        "category": "Street Lighting & Festive Power",
        "summary": "Sodium lantern cycling on and off at 40-second intervals outside Calder Valley Pharmacy.",
        "status": "Awaiting Parts",
        "priority": "Priority C",
        "assigned_to": "Wakefield Electrical Services Ltd.",
        "clerk_note": "Obsolete ballast unit back-ordered; currently extinguished altogether due to 12 Dec feeder cabinet fault.",
    },
    {
        "ref": "261114-004012",
        "logged_date": "2026-11-14",
        "updated_date": "2026-11-20",
        "ward": "Pithead & Central",
        "location": "Colliery Road (Leisure Centre Car Park Bay 4)",
        "category": "Drainage & Flooding",
        "summary": "Persistent 3-inch puddle forms directly beside driver-side door area after moderate drizzle.",
        "status": "Triaged",
        "priority": "Priority C",
        "assigned_to": "North Daleshire Highways",
        "clerk_note": "Logged for gully jetting when regional tanker next visits North Daleshire.",
    },
    {
        "ref": "261108-003981",
        "logged_date": "2026-11-08",
        "updated_date": "2026-11-15",
        "ward": "St. Jude's (North Ward)",
        "location": "St. Jude's Parish Church Lychgate",
        "category": "Noise & Public Amenities",
        "summary": "Complaint regarding volume of recorded Sunday bell chimes broadcast through lychgate loudhailer.",
        "status": "Closed — No Action Required",
        "priority": "Priority C",
        "assigned_to": "Town Clerk",
        "clerk_note": "Rev. Pemberton reduced playback unit from setting 8 to 6; deemed within diocesan tolerance while belfry dispute continues.",
    },
    {
        "ref": "261029-003940",
        "logged_date": "2026-10-29",
        "updated_date": "2026-11-12",
        "ward": "St. Jude's (North Ward)",
        "location": "St. Jude's Allotments (Plot 11B)",
        "category": "Allotments & Boundaries",
        "summary": "Timber shed eave height measured at 7ft 4in, exceeding maximum 7ft 2in allotment covenant by two inches.",
        "status": "Under Review",
        "priority": "Priority C",
        "assigned_to": "Allotment Sub-Committee",
        "clerk_note": "Formal correspondence ongoing between Cllr. Nigel Craddock and Mr. Dennis Ibbotson.",
    },
    {
        "ref": "261019-003904",
        "logged_date": "2026-10-19",
        "updated_date": "2026-11-04",
        "ward": "Lower Gasworks",
        "location": "Aldi Roundabout (Textile Heritage Sculpture)",
        "category": "Street Furniture & Cleansing",
        "summary": "Heavy diesel film and pigeon fouling across £9,500 stainless-steel heritage sculpture.",
        "status": "Resolved",
        "priority": "Priority C",
        "assigned_to": "Specialist Cleansing Contractor",
        "clerk_note": "Specialist degreasing completed Nov 2026 at cost of £420; already showing fresh road spray.",
    },
]

# Templates for realistic back-populated & ongoing daily/weekly parish faults
FAULT_TEMPLATES: list[dict[str, Any]] = [
    {
        "category": "Highways & Footways",
        "locations": [
            ("Pithead & Central", "A6716 Bridge Street (northbound kerb)"),
            ("Low Moor & Cut Side", "Low Moor Road (outside Cut Side Pie & Crust)"),
            ("Bank End & Canal Side", "Bank End Road (beneath railway arches)"),
            ("New Mill", "New Mill Parade (service lay-by)"),
            ("Lower Gasworks", "Gasworks Lane (junction with Cinder Road)"),
            ("St. Jude's (North Ward)", "B6680 Engine Lane (near quarry bend)"),
        ],
        "summaries": [
            "Sunken tarmac trench approx. 18 inches wide holding muddy standing water; splashes pedestrians when No. 47 bus passes.",
            "Loose gritstone paving flag rocking underfoot; reported twice previously without yellow paint mark.",
            "Cracked kerbstone dislodged by delivery lorry; protruding two inches into carriageway.",
            "Faded give-way road markings completely illegible in wet dusk conditions.",
        ],
        "assigned_to": "North Daleshire Highways",
    },
    {
        "category": "Drainage & Flooding",
        "locations": [
            ("Pithead & Central", "Colliery Road (lower entrance near Albion pitch)"),
            ("Bank End & Canal Side", "Wharf Street (adjacent to Cut Side Wharf)"),
            ("Low Moor & Cut Side", "A6903 Mire Road (southbound dip)"),
            ("Lower Gasworks", "Siding Road (footpath culvert)"),
        ],
        "summaries": [
            "Roadside gully completely silted with wet sycamore leaves and coal grit; kerb flooded to depth of four inches.",
            "Surface water running steadily off banking onto pavement and freezing on shaded flags overnight.",
            "Blocked storm grate backing up across pedestrian crossing point.",
        ],
        "assigned_to": "North Daleshire Drainage Team",
    },
    {
        "category": "Street Lighting & Festive Power",
        "locations": [
            ("St. Jude's (North Ward)", "St. Jude's Lane (column No. 7)"),
            ("New Mill", "Sidings Drive (footpath link)"),
            ("Lower Gasworks", "Gasworks Lane (outside Bingo & Social Club)"),
            ("Low Moor & Cut Side", "Quarry Hill (top bend column)"),
        ],
        "summaries": [
            "Streetlamp remains lit continuously through overcast daylight hours while extinguishing at dusk.",
            "Column lantern out completely since windy Tuesday night; footpath pitch black after 16:15.",
            "Inspection door at base of lamp-post held shut only with faded blue insulation tape.",
        ],
        "assigned_to": "Wakefield Electrical Services Ltd.",
    },
    {
        "category": "Street Furniture & Cleansing",
        "locations": [
            ("St. Jude's (North Ward)", "B6680 Slack Hill (yellow grit bin No. 4)"),
            ("Pithead & Central", "Market Place (bench outside Post Office)"),
            ("Bank End & Canal Side", "Bank End Lock (towpath litter bin)"),
            ("Low Moor & Cut Side", "Wagonway Road (public footpath stile)"),
        ],
        "summaries": [
            "Yellow grit bin found three-quarters full of solid rain-crust and one empty crisp box; salt unusable.",
            "Cast-iron bench slat split lengthways; catches coat hems.",
            "Litter bin door latch bent; gulls scattering chip papers across towpath in gusts.",
            "Wooden footpath stile step rotted through; barbed wire sagging across narrow gap.",
        ],
        "assigned_to": "Parish Lengthsman",
    },
    {
        "category": "Fly-Tipping & Waste",
        "locations": [
            ("Bank End & Canal Side", "Calder Way Trading Estate (verge past Plot 3)"),
            ("St. Jude's (North Ward)", "Old Spoil Tip (lower track gate)"),
            ("Lower Gasworks", "Slag Close (rear ginnel)"),
        ],
        "summaries": [
            "Three bald car tyres, a rusted microwave, and half a roll of damp underlay left beside hedge overnight.",
            "Black bin liners containing plasterboard offcuts stacked neatly against padlocked field gate.",
            "Dismantled sofa frame blocking rear access ginnel; no identifying address labels found.",
        ],
        "assigned_to": "Environmental Enforcement",
    },
]

LATERAL_STATUS_CHAIN = [
    ("Submitted", "Triaged", "Logged on North Daleshire cloud portal; assigned 12-digit reference slip."),
    ("Triaged", "Referred to Wakefield Contractor", "Passed to external regional contractor for routine scheduling."),
    ("Referred to Wakefield Contractor", "Under Review", "Contractor requested clarification of parish boundary responsibility."),
    ("Under Review", "Deferred", "Deferred to next quarterly highways & amenities allocation."),
    ("Awaiting Parts", "Referred to Wakefield Contractor", "Replacement unit still on supplier back-order; chased by Clerk."),
]


def _rng_for(seed_str: str) -> random.Random:
    h = int(hashlib.sha256(seed_str.encode("utf-8")).hexdigest()[:16], 16)
    return random.Random(h)


def ensure_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS report_it_faults (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ref TEXT NOT NULL UNIQUE,
            logged_date TEXT NOT NULL CHECK (
                logged_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
            ),
            updated_date TEXT NOT NULL CHECK (
                updated_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
            ),
            ward TEXT NOT NULL,
            location TEXT NOT NULL,
            category TEXT NOT NULL,
            summary TEXT NOT NULL,
            status TEXT NOT NULL,
            priority TEXT NOT NULL DEFAULT 'Priority C',
            assigned_to TEXT NOT NULL DEFAULT 'North Daleshire Highways',
            clerk_note TEXT,
            reporter_person_id INTEGER REFERENCES people (id) ON DELETE SET NULL,
            is_canonical INTEGER NOT NULL DEFAULT 0 CHECK (is_canonical IN (0, 1)),
            created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
        )
        """
    )


def _pick_random_resident_id(conn: sqlite3.Connection, rng: random.Random) -> int | None:
    rows = conn.execute(
        "SELECT id FROM people WHERE status = 'alive' AND date_of_birth <= '2005-12-31' ORDER BY id"
    ).fetchall()
    if not rows:
        return None
    r = rng.choice(rows)
    return int(r[0] if isinstance(r, tuple) else r["id"])


def _make_ref(d: datetime.date, seq: int) -> str:
    return f"{d.strftime('%y%m%d')}-{seq:06d}"


def seed_back_population(conn: sqlite3.Connection, as_of: datetime.date) -> int:
    """Idempotently back-populate canonical + realistic Sep–Dec 2026 faults."""
    ensure_table(conn)
    inserted = 0

    # 1. Canonical lore faults
    for f in CANONICAL_BACKLOG:
        if f["logged_date"] > as_of.isoformat():
            continue
        cur = conn.execute(
            """
            INSERT OR IGNORE INTO report_it_faults (
                ref, logged_date, updated_date, ward, location, category,
                summary, status, priority, assigned_to, clerk_note, is_canonical
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
            """,
            (
                f["ref"],
                f["logged_date"],
                f["updated_date"],
                f["ward"],
                f["location"],
                f["category"],
                f["summary"],
                f["status"],
                f["priority"],
                f["assigned_to"],
                f["clerk_note"],
            ),
        )
        inserted += cur.rowcount

    # 2. Realistic everyday backlog across Sep–Dec 2026 (14 historical faults)
    back_dates = [
        "2026-09-14", "2026-09-21", "2026-09-29",
        "2026-10-06", "2026-10-13", "2026-10-24",
        "2026-11-02", "2026-11-11", "2026-11-16", "2026-11-22",
        "2026-12-01", "2026-12-05", "2026-12-09", "2026-12-14",
    ]
    statuses = [
        "Deferred",
        "Referred to Wakefield Contractor",
        "Triaged",
        "Under Review",
        "Awaiting Parts",
        "Closed — No Action Required",
        "Resolved — Temporary Patch",
    ]
    notes = [
        "12-digit reference slip issued; resident advised Post Office cannot check cloud status.",
        "Marked with faded yellow spray paint during drive-by inspection; no repair date confirmed.",
        "Referred to North Daleshire Highways regional depot.",
        "Queued behind higher-priority A-road works; reviewed at next parish walkaround.",
        "Temporary cold-lay tarmac patch applied in drizzle; monitoring for further sinkage.",
        "Assessed as below statutory intervention depth (38mm vs. 40mm threshold).",
    ]

    for idx, iso in enumerate(back_dates, start=1):
        if iso > as_of.isoformat():
            continue
        d = datetime.date.fromisoformat(iso)
        rng = _rng_for(f"report-it-back:{iso}")
        ref = _make_ref(d, 3800 + idx * 23)
        tpl = FAULT_TEMPLATES[idx % len(FAULT_TEMPLATES)]
        ward, loc = rng.choice(tpl["locations"])
        summary = rng.choice(tpl["summaries"])
        status = statuses[idx % len(statuses)]
        upd = min(as_of, d + datetime.timedelta(days=rng.randint(2, 12)))
        person_id = _pick_random_resident_id(conn, rng)
        cur = conn.execute(
            """
            INSERT OR IGNORE INTO report_it_faults (
                ref, logged_date, updated_date, ward, location, category,
                summary, status, priority, assigned_to, clerk_note, reporter_person_id, is_canonical
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
            """,
            (
                ref,
                iso,
                upd.isoformat(),
                ward,
                loc,
                tpl["category"],
                summary,
                status,
                "Priority B" if idx % 4 == 0 else "Priority C",
                tpl["assigned_to"],
                rng.choice(notes),
                person_id,
            ),
        )
        inserted += cur.rowcount

    return inserted


def advance_report_it(
    conn: sqlite3.Connection,
    as_of: datetime.date,
    weather_state: dict[str, Any] | None = None,
    dry_run: bool = False,
    export_files: bool = True,
) -> list[str]:
    """
    Daily Report-It ledger progression:
      - Ensures back-population exists.
      - Logs a fresh fault on Mon/Wed/Fri (or during heavy rain / frost streaks).
      - Shuffles 1 older open fault's status on Tue/Thu.
      - Exports `data/report-it.js`.
    """
    ensure_table(conn)
    changes: list[str] = []

    count = conn.execute("SELECT COUNT(*) FROM report_it_faults").fetchone()[0]
    if count == 0:
        seeded = seed_back_population(conn, as_of)
        if seeded:
            changes.append(f"Back-populated {seeded} Report-It fault ledger entries")

    rng = _rng_for(f"report-it-daily:{as_of.isoformat()}")
    already_today = conn.execute(
        "SELECT COUNT(*) FROM report_it_faults WHERE logged_date = ? AND is_canonical = 0",
        (as_of.isoformat(),),
    ).fetchone()[0]

    # Log 1 new fault on Mon (0), Wed (2), Fri (4) or weather triggers
    rain_7d = float((weather_state or {}).get("rain7dMm", 0))
    frost_days = int((weather_state or {}).get("frost_streak_days", 0))
    weather_trigger = (rain_7d >= 44 and as_of.weekday() == 5) or (frost_days >= 2 and as_of.weekday() == 1)

    if not already_today and (as_of.weekday() in (0, 2, 4) or weather_trigger):
        if rain_7d >= 40 and rng.random() < 0.55:
            tpl = FAULT_TEMPLATES[1]  # Drainage & Flooding
        elif frost_days >= 2 and rng.random() < 0.55:
            tpl = FAULT_TEMPLATES[3]  # Grit bin / Street Furniture
        else:
            tpl = rng.choice(FAULT_TEMPLATES)

        ward, loc = rng.choice(tpl["locations"])
        summary = rng.choice(tpl["summaries"])
        seq = 4200 + (as_of - datetime.date(2026, 12, 1)).days * 7 + rng.randint(1, 5)
        ref = _make_ref(as_of, seq)
        person_id = _pick_random_resident_id(conn, rng)

        if not dry_run:
            conn.execute(
                """
                INSERT OR IGNORE INTO report_it_faults (
                    ref, logged_date, updated_date, ward, location, category,
                    summary, status, priority, assigned_to, clerk_note, reporter_person_id, is_canonical
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, 'Submitted', ?, ?, ?, ?, 0)
                """,
                (
                    ref,
                    as_of.isoformat(),
                    as_of.isoformat(),
                    ward,
                    loc,
                    tpl["category"],
                    summary,
                    "Priority B" if weather_trigger else "Priority C",
                    tpl["assigned_to"],
                    "12-digit reference slip issued; queued for initial triage.",
                    person_id,
                ),
            )
        changes.append(f"Logged Report-It {ref} ({tpl['category']} — {loc})")

    # On Tue (1) / Thu (3), shuffle one older non-canonical fault along the bureaucratic chain
    if as_of.weekday() in (1, 3):
        old_rows = conn.execute(
            """
            SELECT id, ref, status FROM report_it_faults
            WHERE is_canonical = 0
              AND updated_date < ?
              AND status IN ('Submitted', 'Triaged', 'Referred to Wakefield Contractor', 'Under Review', 'Awaiting Parts')
            ORDER BY updated_date ASC, id ASC
            LIMIT 4
            """,
            ((as_of - datetime.timedelta(days=3)).isoformat(),),
        ).fetchall()
        if old_rows:
            pick = rng.choice(old_rows)
            cur_status = pick[2] if isinstance(pick, tuple) else pick["status"]
            ref_str = pick[1] if isinstance(pick, tuple) else pick["ref"]
            row_id = pick[0] if isinstance(pick, tuple) else pick["id"]

            # 18% chance of mundane resolution/closure, 82% sideways bureaucratic shuffle
            if rng.random() < 0.18 and cur_status != "Submitted":
                new_status = rng.choice(["Resolved — Temporary Patch", "Closed — No Action Required"])
                new_note = (
                    "Temporary cold-lay patch applied between showers; case marked closed."
                    if "Patch" in new_status
                    else "Assessed as below statutory intervention threshold; closed without works."
                )
            else:
                next_map = {a: (b, n) for a, b, n in LATERAL_STATUS_CHAIN}
                new_status, new_note = next_map.get(cur_status, ("Deferred", "Deferred pending regional budget confirmation."))

            if not dry_run:
                conn.execute(
                    """
                    UPDATE report_it_faults
                    SET status = ?, updated_date = ?, clerk_note = ?
                    WHERE id = ?
                    """,
                    (new_status, as_of.isoformat(), new_note, row_id),
                )
            changes.append(f"Report-It {ref_str} moved to '{new_status}'")

    if export_files and not dry_run and (changes or not REPORT_IT_JS.exists()):
        export_report_it_js(conn, as_of)

    return changes


def export_report_it_js(conn: sqlite3.Connection, as_of: datetime.date, out_path: pathlib.Path = REPORT_IT_JS) -> int:
    ensure_table(conn)
    rows = conn.execute(
        """
        SELECT f.ref, f.logged_date, f.updated_date, f.ward, f.location, f.category,
               f.summary, f.status, f.priority, f.assigned_to, f.clerk_note, f.is_canonical,
               p.first_name, p.last_name
        FROM report_it_faults f
        LEFT JOIN people p ON p.id = f.reporter_person_id
        ORDER BY f.logged_date DESC, f.id DESC
        LIMIT 80
        """
    ).fetchall()

    faults: list[dict[str, Any]] = []
    open_cnt = 0
    closed_cnt = 0
    for r in rows:
        st = r[7] if isinstance(r, tuple) else r["status"]
        is_closed = st.startswith("Closed") or st.startswith("Resolved")
        if is_closed:
            closed_cnt += 1
        else:
            open_cnt += 1
        fn = r[12] if isinstance(r, tuple) else r["first_name"]
        ln = r[13] if isinstance(r, tuple) else r["last_name"]
        reporter = f"{fn[0]}. {ln}" if (fn and ln) else "Parish Resident (Portal)"
        faults.append(
            {
                "ref": r[0] if isinstance(r, tuple) else r["ref"],
                "loggedDate": r[1] if isinstance(r, tuple) else r["logged_date"],
                "updatedDate": r[2] if isinstance(r, tuple) else r["updated_date"],
                "ward": r[3] if isinstance(r, tuple) else r["ward"],
                "location": r[4] if isinstance(r, tuple) else r["location"],
                "category": r[5] if isinstance(r, tuple) else r["category"],
                "summary": r[6] if isinstance(r, tuple) else r["summary"],
                "status": st,
                "priority": r[8] if isinstance(r, tuple) else r["priority"],
                "assignedTo": r[9] if isinstance(r, tuple) else r["assigned_to"],
                "clerkNote": r[10] if isinstance(r, tuple) else r["clerk_note"],
                "reportedBy": reporter,
            }
        )

    payload = {
        "updatedDate": as_of.isoformat(),
        "openCount": open_cnt,
        "closedCount": closed_cnt,
        "totalCount": len(faults),
        "faults": faults,
    }
    header = (
        "/*\n"
        " * DREGTHORPE TOWN COUNCIL — LIVE REPORT-IT MUNICIPAL FAULT LEDGER\n"
        " * Auto-generated from db/dregthorpe.db via `scripts/report_it_sim.py`.\n"
        " */\n\n"
    )
    out_path.write_text(
        header + "window.DREGTHORPE_REPORT_IT = " + json.dumps(payload, indent=2, ensure_ascii=False) + ";\n",
        encoding="utf-8",
    )
    return len(faults)


def format_recent_faults_for_prompt(conn: sqlite3.Connection, limit: int = 4) -> str:
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='report_it_faults'").fetchone():
        return ""
    rows = conn.execute(
        """
        SELECT ref, logged_date, location, category, status, summary
        FROM report_it_faults
        WHERE status NOT LIKE 'Closed%' AND status NOT LIKE 'Resolved%'
        ORDER BY logged_date DESC, id DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    if not rows:
        return ""
    lines = ["Recent Open Report-It Parish Faults (you may reference if natural):"]
    for r in rows:
        ref = r[0] if isinstance(r, tuple) else r["ref"]
        dt = r[1] if isinstance(r, tuple) else r["logged_date"]
        loc = r[2] if isinstance(r, tuple) else r["location"]
        cat = r[3] if isinstance(r, tuple) else r["category"]
        st = r[4] if isinstance(r, tuple) else r["status"]
        summ = r[5] if isinstance(r, tuple) else r["summary"]
        lines.append(f"- [{ref}] ({dt}) {loc} — {cat} [{st}]: {summ}")
    return "\n".join(lines)
