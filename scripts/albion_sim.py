"""
Dregthorpe Albion F.C. ("The Mincemen") — League, Squad & Matchday Simulation.

Manages the 16-team North Daleshire Senior League Division Two table, 2026-27
fixtures, canonical squad/committee linked to `people` in `db/dregthorpe.db`,
and exports `data/albion.js` for `albion.html`.

Called automatically by `scripts/tick.py` on every daily tick, or run directly:
  python scripts/albion_sim.py --date 2026-12-24
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import pathlib
import random
import sqlite3
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parent.parent
DEFAULT_DB = ROOT / "db" / "dregthorpe.db"
SCHEMA_PATH = ROOT / "db" / "schema.sql"
ALBION_JS = ROOT / "data" / "albion.js"

SEASON = "2026-27"
COMPETITION = "North Daleshire Senior League Div 2"

# 16 teams in North Daleshire Senior League Division Two
LEAGUE_TEAMS: list[tuple[str, str, str, int, int]] = [
    ("dregthorpe-albion", "Dregthorpe Albion", "Colliery Road Ground", 46, 1),
    ("wold-lane-athletic", "Wold Lane Athletic", "Wold Lane Recreation Ground", 54, 0),
    ("kettlewick-athletic", "Kettlewick Athletic", "Station Meadow", 68, 0),
    ("grimston-rovers", "Grimston Rovers", "Grimston Miners Welfare", 58, 0),
    ("mexborough-town", "Mexborough Town", "Hampden Road", 55, 0),
    ("staincross-miners", "Staincross Miners", "Blacker Road", 64, 0),
    ("cudworth-colliery", "Cudworth Colliery", "Snydale Road", 61, 0),
    ("brierley-welfare", "Brierley Welfare", "Church Street Ground", 52, 0),
    ("royston-rangers", "Royston Rangers", "Midland Road", 56, 0),
    ("hemsworth-athletic", "Hemsworth Athletic", "Fitzwilliam Park", 66, 0),
    ("monk-bretton-united", "Monk Bretton United", "Rotherham Road", 49, 0),
    ("shafton-rovers", "Shafton Rovers", "Two Gates Field", 44, 0),
    ("grimethorpe-town", "Grimethorpe Town", "Acorn Way", 50, 0),
    ("athersley-recreation", "Athersley Recreation Res", "Sheerien Park", 41, 0),
    ("darfield-albion", "Darfield Albion", "School Street", 38, 0),
    ("worsbrough-villa", "Worsbrough Villa", "Park Road", 36, 0),
]

# Canonical committee & officials (person_id linked to db/dregthorpe.db)
COMMITTEE_SEED: list[dict[str, Any]] = [
    {
        "person_id": 8,
        "full_name": "Raymond Gaskell",
        "position": "Chairman",
        "occupation_note": "Retired Steelworker",
        "notes": "Served on the committee since 1984 and as chairman since 2009. Former reserve-team full-back.",
        "sort_order": 1,
    },
    {
        "person_id": 20,
        "full_name": "Harold Butterfield",
        "position": "Club Secretary",
        "occupation_note": "Council Admin Officer",
        "notes": "Handles league registrations, fixture correspondence, and matchday programme production.",
        "sort_order": 2,
    },
    {
        "person_id": 23,
        "full_name": "Brian Pickles",
        "position": "First-Team Manager",
        "occupation_note": "Plasterer",
        "notes": "Appointed in May 2023 after four seasons managing Albion Reserves. Played over 250 games for the club in the 1990s.",
        "sort_order": 3,
    },
    {
        "person_id": 2611,
        "full_name": "Robert Firth",
        "position": "Groundsman & Committee",
        "occupation_note": "Bus Driver",
        "notes": "Looks after the Colliery Road playing surface, line marking, and canal-end drainage culvert.",
        "sort_order": 4,
    },
    {
        "person_id": 825,
        "full_name": "Andrew Marshall",
        "position": "Club Linesman & Maintenance",
        "occupation_note": "NHS Staff Nurse",
        "notes": "Qualified club assistant referee; also coordinates general dugout and perimeter repairs.",
        "sort_order": 5,
    },
    {
        "person_id": 28,
        "full_name": "Maureen Firth",
        "position": "Tea Hut Steward",
        "occupation_note": "Bar Staff",
        "notes": "Runs the matchday tea hut, refreshment stock, and club badge and scarf stall.",
        "sort_order": 6,
    },
    {
        "person_id": 12,
        "full_name": "Maureen Hinchliffe",
        "position": "Treasurer & Gatehouse",
        "occupation_note": "Retired Postal Worker",
        "notes": "Oversees club accounts, matchday cash turnstile, and annual league affiliation.",
        "sort_order": 7,
    },
]

# Canonical first-team squad (linked to db/dregthorpe.db; Callum Briggs commutes from Worsbrough)
SQUAD_SEED: list[dict[str, Any]] = [
    {"person_id": 227, "full_name": "Gary Riley", "shirt_number": 1, "position": "GK", "occupation_note": "Warehouse Operative", "notes": "Signed 2019 from Cudworth Colliery. Experienced shot-stopper and vocal organiser at set pieces."},
    {"person_id": 31, "full_name": "Sam Naylor", "shirt_number": 2, "position": "DEF", "occupation_note": "Plumber", "notes": "Joined 2021. Steady right-back comfortable stepping into midfield when required."},
    {"person_id": 147, "full_name": "Daniel Hirst", "shirt_number": 3, "position": "DEF", "occupation_note": "Plumber", "notes": "Longest-serving player in the squad (debut 2013). Left-back who featured in the 2014 District Cup semi-final."},
    {"person_id": 185, "full_name": "James Armitage", "shirt_number": 4, "position": "DEF", "occupation_note": "Refuse Collector", "notes": "Club captain since 2022. Came through Albion Reserves and rarely misses a Saturday fixture."},
    {"person_id": None, "full_name": "Callum Briggs", "shirt_number": 5, "position": "DEF", "occupation_note": "Worsbrough", "notes": "Strong aerial centre-half signed from Worsbrough Villa in 2024. Scored the late equaliser against Kettlewick Athletic."},
    {"person_id": 209, "full_name": "James Shaw", "shirt_number": 6, "position": "DEF", "occupation_note": "Skip Lorry Driver", "notes": "Versatile veteran defender able to cover centre-half or holding midfield."},
    {"person_id": 193, "full_name": "Luke Birkett", "shirt_number": 7, "position": "MID", "occupation_note": "Civil Service Admin Officer", "notes": "Right-sided midfielder with good delivery from wide areas. Joined from Grimston Rovers in 2023."},
    {"person_id": 124, "full_name": "Faisal Raza", "shirt_number": 8, "position": "MID", "occupation_note": "Primary School Teacher", "notes": "Composed central midfielder and regular taker of corners and free kicks. Signed 2022."},
    {"person_id": 140, "full_name": "Shaun Newsome", "shirt_number": 9, "position": "FWD", "occupation_note": "Taxi Driver", "notes": "First-choice centre-forward and top scorer in 2025–26 with 14 league goals."},
    {"person_id": 79, "full_name": "Thomas Osei", "shirt_number": 10, "position": "MID", "occupation_note": "Bar & Kitchen Staff", "notes": "Hard-working attacking midfielder signed from Barnsley Sunday League in 2024."},
    {"person_id": 196, "full_name": "Gary North", "shirt_number": 11, "position": "MID", "occupation_note": "Delivery Van Driver", "notes": "Direct left winger entering his fourth season at Colliery Road."},
    {"person_id": 139, "full_name": "Thomas Craddock", "shirt_number": 12, "position": "DEF", "occupation_note": "Leisure Centre Attendant", "notes": "Young full-back who can operate on either flank. Promoted from the Reserves in 2024."},
    {"person_id": 218, "full_name": "Steven Noble", "shirt_number": 13, "position": "GK", "occupation_note": "Supermarket Assistant", "notes": "Reserve goalkeeper who also turns out regularly for Albion Reserves at Pithead Recreation Ground."},
    {"person_id": 206, "full_name": "Michal Mazur", "shirt_number": 14, "position": "MID", "occupation_note": "Bus Driver", "notes": "Disciplined holding midfielder signed in 2025. Strong in the tackle on heavy winter pitches."},
    {"person_id": 231, "full_name": "Anthony Thackray", "shirt_number": 15, "position": "MID", "occupation_note": "Council Admin Officer", "notes": "Reliable squad midfielder with over 90 first-team appearances since 2020."},
    {"person_id": 222, "full_name": "Jonathan Thornton", "shirt_number": 16, "position": "FWD", "occupation_note": "Delivery Van Driver", "notes": "Physical centre-forward signed from Shafton Rovers in summer 2025."},
    {"person_id": 257, "full_name": "Craig Pilling", "shirt_number": 17, "position": "FWD", "occupation_note": "Factory Machine Operator", "notes": "Quick wide forward who came up through Dregthorpe youth football."},
    {"person_id": 38, "full_name": "Finley Mellor", "shirt_number": 18, "position": "MID", "occupation_note": "Council Admin Officer", "notes": "20-year-old academy and Reserves graduate promoted to the senior squad in September 2026."},
]

# Canonical match overrides so history aligns exactly with data/news.js & lore/THREADS.md
CANONICAL_ALBION_RESULTS: dict[str, dict[str, Any]] = {
    # October away trip to Mexborough (never explain what happened)
    "2026-10-17": {
        "opponent_slug": "mexborough-town",
        "albion_home": False,
        "home_goals": 2,
        "away_goals": 0,
        "attendance": 71,
        "scorers": [],
        "match_note": "Away minibus departed late; committee subsequently instituted strict 12:30 departure policy.",
    },
    # 28 Nov 2026: Kettlewick Athletic 1-1 draw (canonical in data/news.js)
    "2026-11-28": {
        "opponent_slug": "kettlewick-athletic",
        "albion_home": True,
        "home_goals": 1,
        "away_goals": 1,
        "attendance": 64,
        "scorers": [{"name": "C. Briggs", "minute": 81}],
        "match_note": "Att: 64 (two sheltered from drizzle). Tea hut out of Bovril on 65 mins.",
    },
    # 5 Dec 2026: Grimston Rovers (A) (canonical nextFixture in data/news.js)
    "2026-12-05": {
        "opponent_slug": "grimston-rovers",
        "albion_home": False,
        "home_goals": 2,
        "away_goals": 1,
        "attendance": 59,
        "scorers": [{"name": "S. Newsome", "minute": 38}],
        "match_note": "Minibus departed The Pithead Arms at 12:30 sharp; no latecomers admitted.",
    },
    # 26 Dec 2026: Boxing Day derby vs Wold Lane Athletic (scheduled, canonical in Dec 16 news)
    "2026-12-26": {
        "opponent_slug": "wold-lane-athletic",
        "albion_home": True,
        "scheduled_only": True,
        "match_note": "Annual Boxing Day Derby. 09:00 referee inspection following nine tonnes of limestone grit to canal-end sump.",
    },
}

HOME_MATCH_NOTES = [
    "Tea hut ran out of Bovril on 68 minutes; Keith Brisps' Beef Crisps remained in stock.",
    "Standing water at the canal-end goalmouth; both keepers spent half-time scraping studs.",
    "Visitors' car park required wellies throughout. Programme photocopier jammed on page 3.",
    "Played beneath low hill mist; touchline visibility down to 60 yards by full-time.",
    "Two spectators admitted they had only stepped through the gate to get out of the drizzle.",
    "Canal-end corner flag replaced at half-time after gust snapped the bamboo pole.",
    "Substitutes' dugout tarpaulin held firm despite brisk WSW gusts.",
    "Bottled gas changed in the tea hut at 14:40; lukewarm tea resumed for the final twenty minutes.",
]

AWAY_MATCH_NOTES = [
    "Minibus departed The Pithead Arms at 12:30 sharp.",
    "Heavy pitch throughout; Albion played uphill in a stiff second-half breeze.",
    "Delayed ten minutes for a missing corner flag; no refreshments available at half-time.",
    "Solid travelling support of nine regulars from The Pithead Arms.",
    "Away dressing room hot tap remained tepid; team returned to Dregthorpe by 17:45.",
]

HONOURS_LIST = [
    {"title": "North Daleshire Senior League Div 2 Runners-Up", "years": "1963–64, 1991–92"},
    {"title": "North Daleshire District Charity Cup Winners", "years": "1978"},
    {"title": "Barnsley & District Colliery Shield Winners", "years": "1954, 1969"},
    {"title": "Senior League Sportsmanship & Fair Play Plaque", "years": "2004 (shared)"},
    {"title": "District Combination League (Reserves) Third Place", "years": "2018–19"},
]

CLUB_HISTORY = [
    {
        "era": "1889–1904",
        "heading": "Formation & The Mincemen",
        "body": "Dregthorpe Albion F.C. was founded in October 1889 at a meeting in the back room of The Canal Basin Inn by surface workers from Dregthorpe Colliery alongside apprentices from the town's pork and slaughterhouse yards off Abattoir Lane. The local press quickly dubbed the side 'The Mincemen'—a nickname that outlived the old abattoir by decades. Albion played their first fifteen seasons on rough pasture off Engine Lane, changing in a hired cart shed.",
    },
    {
        "era": "1904–1945",
        "heading": "Move to Colliery Road & The Black and Yellow Hoops",
        "body": "In 1904 the club secured a long-term tenancy on colliery-owned land along Colliery Road, backing onto the canal boundary. Efforts to level the pitch left a permanent three-foot fall toward the southern goalmouth that has shaped home matches ever since. Albion originally wore plain white cotton shirts before switching to black-and-yellow hoops in 1912 after coal dust proved impossible to launder out. Senior football was suspended during both World Wars, with the club reforming in 1919 and again in 1946.",
    },
    {
        "era": "1946–1983",
        "heading": "Post-War Heyday & Silverware",
        "body": "Backed by the National Coal Board welfare levy, the post-war decades marked Albion's strongest period. The club lifted the Barnsley & District Colliery Shield in 1954 and 1969 and finished runners-up in North Daleshire Senior League Division Two in 1963–64. The high-water mark arrived in April 1978, when Albion beat Staincross Miners 2–1 in the North Daleshire District Charity Cup final before a recorded gate of 310—still the club's post-war attendance record. After high winds removed the roof of the 1923 timber pavilion in 1961, brick dressing rooms were erected using salvaged foundry stock.",
    },
    {
        "era": "1984–Present",
        "heading": "Pit Closure, Volunteers & Staying Afloat",
        "body": "The loss of local colliery employment in the 1980s hit gate receipts and playing numbers hard, though Albion rallied to finish Division Two runners-up in 1991–92 and shared the league's Fair Play Plaque in 2004. While several neighbouring pit-village sides folded or merged over the past thirty years, Dregthorpe Albion has stayed independent through volunteer fundraising, a cash turnstile, and local shirt sponsorship from Calder Way Skips & Metals—still turning out at Colliery Road every other Saturday, Through Thick & Thin.",
    },
]

CLUB_INFO = {
    "name": "Dregthorpe Albion F.C.",
    "nickname": "The Mincemen",
    "founded": 1889,
    "motto": "Through Thick & Thin",
    "colours": "Black & Yellow (Hoops)",
    "awayKit": "Faded Burgundy (2021 clearance batch)",
    "shirtSponsor": "Calder Way Skips & Metals",
    "ground": "Colliery Road Ground",
    "address": "Colliery Road, Dregthorpe, DG1 (adjacent to the canal boundary, past the Leisure Centre)",
    "league": COMPETITION,
    "reservesLeague": "District Combination League (Pithead Recreation Ground)",
    "clubhouse": "The Pithead Arms, Pithead View",
    "awayTravel": "Minibus departs The Pithead Arms at 12:30 sharp for away fixtures. Will not wait for latecomers following October's incident at Mexborough.",
    "admission": {
        "adults": "£4.00 (cash only)",
        "concessions": "£2.00 (over-65s & under-16s)",
        "programme": "£1.00 (subject to photocopier)",
        "parking": "Free (wellies advised on visitors' shale apron)",
    },
    "teaHut": [
        {"item": "Mug of Tea (lukewarm by 60 mins)", "price": "£1.20"},
        {"item": "Bovril (subject to bottled gas & stock)", "price": "£1.50"},
        {"item": "Keith Brisps' Beef Crisps (Beef / Extra Beef / Plain)", "price": "£1.00"},
        {"item": "Meat & Potato Pie (Cut Side Pie & Crust, limited tray)", "price": "£2.80"},
    ],
    "teaHutPhoto": "images/albion/tea-hut.jpg",
    "teaHutCaption": "Matchday tea hut beside the home dugout on the dry side of the clinker path. Open from 13:15 on home Saturdays.",
    "clubShop": [
        {
            "name": "2026–27 Replica Home Shirt",
            "price": "£28.00",
            "image": "images/albion/shop-replica-shirt.jpg",
            "details": "Black-and-yellow hooped polyester shirt with embroidered crest and Calder Way Skips & Metals sponsor. Adult sizes M, L, XL, XXL.",
            "availability": "Order via Secretary Harold Butterfield (2–3 week turnaround)",
        },
        {
            "name": "Knitted Black & Yellow Bar Scarf",
            "price": "£9.00",
            "image": "images/albion/shop-scarf.jpg",
            "details": "Traditional heavyweight striped bar scarf with black fringed ends.",
            "availability": "In stock at the matchday cabin (cash only)",
        },
        {
            "name": "Embroidered Cloth Club Badge",
            "price": "£4.00",
            "image": "images/albion/crest-embroidered.jpg",
            "details": "Official 85mm satin-stitch sew-on badge featuring the 1889 crest and 'Through Thick & Thin' scroll.",
            "availability": "In stock at the gatehouse",
        },
        {
            "name": "Club Winter Bobble Hat",
            "price": "£10.00",
            "image": "images/albion/shop-bobble-hat.jpg",
            "details": "Black-and-yellow turn-up knitted winter hat with woven club badge. One size.",
            "availability": "Limited winter batch (6 remaining)",
        },
    ],
    "contactPhone": "01632 960418",
    "crestFlat": "images/albion/crest-flat.png",
    "crestEmbroidered": "images/albion/crest-embroidered.jpg",
    "matchPhoto": "images/albion/match-colliery-road.jpg",
    "matchPhotoCaption": "Colliery Road Ground, 28 November 2026: Albion (black & yellow hoops) defending the canal-end goalmouth against Kettlewick Athletic on heavy mud with little remaining turf.",
}


def _det_rng(seed_key: str) -> random.Random:
    digest = hashlib.sha256(seed_key.encode("utf-8")).hexdigest()
    return random.Random(int(digest[:16], 16))


def ensure_tables(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    conn.execute("PRAGMA foreign_keys = ON")


def _round_robin_schedule(team_ids: list[int]) -> list[list[tuple[int, int]]]:
    """Generate a 30-matchweek double round-robin schedule for 16 teams."""
    n = len(team_ids)
    assert n % 2 == 0
    order = list(team_ids)
    first_half: list[list[tuple[int, int]]] = []
    for r in range(n - 1):
        pairs: list[tuple[int, int]] = []
        for i in range(n // 2):
            t1, t2 = order[i], order[n - 1 - i]
            if (r + i) % 2 == 0:
                pairs.append((t1, t2))
            else:
                pairs.append((t2, t1))
        first_half.append(pairs)
        order = [order[0]] + [order[-1]] + order[1:-1]
    second_half = [[(b, a) for (a, b) in week] for week in first_half]
    return first_half + second_half


def _season_match_dates() -> list[datetime.date]:
    """Return 30 realistic Saturday matchdates for the 2026-27 season."""
    # Starts Sat 22 Aug 2026; 19th week falls on Boxing Day Sat 26 Dec 2026!
    start = datetime.date(2026, 8, 22)
    dates: list[datetime.date] = []
    cur = start
    while len(dates) < 30:
        dates.append(cur)
        cur += datetime.timedelta(days=7)
    return dates


def _rearrange_week_for_canonical(
    week_pairs: list[tuple[int, int]],
    albion_id: int,
    opp_id: int,
    albion_home: bool,
) -> list[tuple[int, int]]:
    """Swap opponents within a matchweek so Albion plays `opp_id` with exact home/away."""
    target_pair = (albion_id, opp_id) if albion_home else (opp_id, albion_id)
    albion_idx = None
    opp_idx = None
    for idx, (h, a) in enumerate(week_pairs):
        if albion_id in (h, a):
            albion_idx = idx
        if opp_id in (h, a):
            opp_idx = idx
    if albion_idx is None or opp_idx is None:
        return week_pairs
    if albion_idx == opp_idx:
        week_pairs[albion_idx] = target_pair
        return week_pairs
    # Extract the other two teams and pair them together
    ah, aa = week_pairs[albion_idx]
    oh, oa = week_pairs[opp_idx]
    other_a = aa if ah == albion_id else ah
    other_o = oa if oh == opp_id else oh
    week_pairs[albion_idx] = target_pair
    week_pairs[opp_idx] = (other_a, other_o)
    return week_pairs


def seed_albion_if_needed(conn: sqlite3.Connection) -> bool:
    """Idempotently seed teams, committee, squad, and 2026-27 fixtures."""
    ensure_tables(conn)
    team_count = conn.execute("SELECT COUNT(*) FROM albion_league_teams").fetchone()[0]
    if team_count == 0:
        conn.executemany(
            """
            INSERT INTO albion_league_teams (slug, name, ground, strength, is_albion)
            VALUES (?, ?, ?, ?, ?)
            """,
            LEAGUE_TEAMS,
        )

    squad_count = conn.execute("SELECT COUNT(*) FROM albion_squad").fetchone()[0]
    if squad_count == 0:
        for c in COMMITTEE_SEED:
            conn.execute(
                """
                INSERT INTO albion_squad
                    (person_id, full_name, role_type, shirt_number, position, occupation_note, notes, sort_order)
                VALUES (?, ?, 'committee', NULL, ?, ?, ?, ?)
                """,
                (c["person_id"], c["full_name"], c["position"], c["occupation_note"], c["notes"], c["sort_order"]),
            )
        for idx, p in enumerate(SQUAD_SEED, start=1):
            conn.execute(
                """
                INSERT INTO albion_squad
                    (person_id, full_name, role_type, shirt_number, position, occupation_note, notes, sort_order)
                VALUES (?, ?, 'player', ?, ?, ?, ?, ?)
                """,
                (p["person_id"], p["full_name"], p["shirt_number"], p["position"], p["occupation_note"], p["notes"], idx),
            )

    fix_count = conn.execute("SELECT COUNT(*) FROM albion_fixtures WHERE season = ?", (SEASON,)).fetchone()[0]
    if fix_count == 0:
        teams = conn.execute("SELECT id, slug FROM albion_league_teams ORDER BY id ASC").fetchall()
        slug_to_id = {r["slug"]: r["id"] for r in teams}
        albion_id = slug_to_id["dregthorpe-albion"]
        team_ids = [r["id"] for r in teams]
        schedule = _round_robin_schedule(team_ids)
        dates = _season_match_dates()

        # Apply canonical opponent placements on specific dates
        for week_idx, d in enumerate(dates):
            iso = d.isoformat()
            if iso in CANONICAL_ALBION_RESULTS:
                spec = CANONICAL_ALBION_RESULTS[iso]
                opp_id = slug_to_id[spec["opponent_slug"]]
                schedule[week_idx] = _rearrange_week_for_canonical(
                    list(schedule[week_idx]), albion_id, opp_id, spec["albion_home"]
                )

        for week_idx, (d, pairs) in enumerate(zip(dates, schedule), start=1):
            iso = d.isoformat()
            for h_id, a_id in pairs:
                note = None
                if iso in CANONICAL_ALBION_RESULTS and albion_id in (h_id, a_id):
                    note = CANONICAL_ALBION_RESULTS[iso].get("match_note")
                conn.execute(
                    """
                    INSERT INTO albion_fixtures
                        (season, matchweek, match_date, kickoff, competition, home_team_id, away_team_id, status, match_note)
                    VALUES (?, ?, ?, '14:00', ?, ?, ?, 'scheduled', ?)
                    """,
                    (SEASON, week_idx, iso, COMPETITION, h_id, a_id, note),
                )
        return True
    return False


def _format_short_name(full_name: str) -> str:
    parts = full_name.strip().split()
    if len(parts) < 2:
        return full_name
    return f"{parts[0][0]}. {' '.join(parts[1:])}"


def _simulate_goals(home_str: int, away_str: int, rng: random.Random) -> tuple[int, int]:
    diff = (home_str + 4 - away_str) / 25.0
    home_lam = max(0.45, min(2.6, 1.35 + diff * 0.45))
    away_lam = max(0.35, min(2.4, 1.08 - diff * 0.35))

    def sample(lam: float) -> int:
        # Lightweight Poisson-like draw
        g = 0
        p = rng.random()
        acc = 0.0
        import math
        for k in range(6):
            acc += (math.exp(-lam) * (lam ** k)) / math.factorial(k)
            if p <= acc:
                return k
        return 4

    return sample(home_lam), sample(away_lam)


def _pick_albion_scorers(
    conn: sqlite3.Connection, goals: int, rng: random.Random
) -> list[dict[str, Any]]:
    if goals <= 0:
        return []
    players = conn.execute(
        """
        SELECT id, full_name, position
        FROM albion_squad
        WHERE role_type = 'player' AND active = 1 AND position != 'GK'
        ORDER BY sort_order ASC
        """
    ).fetchall()
    weights = []
    for p in players:
        if p["position"] == "FWD":
            weights.append(5.0)
        elif p["position"] == "MID":
            weights.append(2.6)
        else:
            weights.append(0.9)

    scorers: list[dict[str, Any]] = []
    used_minutes: set[int] = set()
    for _ in range(goals):
        chosen = rng.choices(players, weights=weights, k=1)[0]
        minute = rng.randint(6, 89)
        while minute in used_minutes:
            minute = rng.randint(6, 90)
        used_minutes.add(minute)
        scorers.append({"player_id": chosen["id"], "name": _format_short_name(chosen["full_name"]), "minute": minute})
    scorers.sort(key=lambda x: x["minute"])
    return scorers


def _update_squad_stats_for_match(
    conn: sqlite3.Connection, scorers: list[dict[str, Any]], rng: random.Random
) -> None:
    players = conn.execute(
        """
        SELECT id, full_name, position, shirt_number
        FROM albion_squad
        WHERE role_type = 'player' AND active = 1
        ORDER BY sort_order ASC
        """
    ).fetchall()
    # Pick 11 starters + 3 subs (always include first-choice GK most weeks)
    gks = [p for p in players if p["position"] == "GK"]
    outfield = [p for p in players if p["position"] != "GK"]
    chosen_ids: set[int] = set()
    if gks:
        gk = gks[0] if rng.random() < 0.85 or len(gks) == 1 else gks[1]
        chosen_ids.add(gk["id"])
    # Ensure scorers are marked as having appeared
    for sc in scorers:
        pid = sc.get("player_id")
        if pid:
            chosen_ids.add(pid)
        else:
            # Match by short name
            for p in players:
                if _format_short_name(p["full_name"]) == sc.get("name"):
                    chosen_ids.add(p["id"])
                    break
    remaining = [p for p in outfield if p["id"] not in chosen_ids]
    rng.shuffle(remaining)
    for p in remaining[: max(0, 14 - len(chosen_ids))]:
        chosen_ids.add(p["id"])

    for pid in chosen_ids:
        conn.execute("UPDATE albion_squad SET appearances = appearances + 1 WHERE id = ?", (pid,))

    for sc in scorers:
        pid = sc.get("player_id")
        if not pid:
            for p in players:
                if _format_short_name(p["full_name"]) == sc.get("name"):
                    pid = p["id"]
                    break
        if pid:
            conn.execute("UPDATE albion_squad SET goals = goals + 1 WHERE id = ?", (pid,))


def advance_albion(
    conn: sqlite3.Connection,
    as_of: datetime.date,
    weather_state: dict[str, Any] | None = None,
    dry_run: bool = False,
    export_files: bool = True,
) -> list[str]:
    """Simulate any due North Daleshire Senior League Div 2 fixtures up to `as_of`."""
    changes: list[str] = []
    seeded = seed_albion_if_needed(conn)
    if seeded:
        changes.append("Seeded Dregthorpe Albion 2026-27 league, squad, and committee.")

    teams = {
        r["id"]: dict(r)
        for r in conn.execute("SELECT id, slug, name, ground, strength, is_albion FROM albion_league_teams").fetchall()
    }
    albion_id = next(tid for tid, t in teams.items() if t["is_albion"])

    due_rows = conn.execute(
        """
        SELECT id, matchweek, match_date, home_team_id, away_team_id, match_note
        FROM albion_fixtures
        WHERE season = ? AND status = 'scheduled' AND match_date <= ?
        ORDER BY match_date ASC, id ASC
        """,
        (SEASON, as_of.isoformat()),
    ).fetchall()

    for r in due_rows:
        m_date = r["match_date"]
        h_team = teams[r["home_team_id"]]
        a_team = teams[r["away_team_id"]]
        is_albion_match = albion_id in (r["home_team_id"], r["away_team_id"])
        rng = _det_rng(f"albion:{SEASON}:{r['id']}:{m_date}")

        # Check canonical override first
        canonical = CANONICAL_ALBION_RESULTS.get(m_date) if is_albion_match else None
        if canonical and not canonical.get("scheduled_only"):
            hg = int(canonical["home_goals"])
            ag = int(canonical["away_goals"])
            att = int(canonical["attendance"])
            scorers = list(canonical.get("scorers", []))
            note = canonical.get("match_note")
            if not dry_run:
                conn.execute(
                    """
                    UPDATE albion_fixtures
                    SET home_goals = ?, away_goals = ?, status = 'played',
                        attendance = ?, scorers_json = ?, match_note = ?
                    WHERE id = ?
                    """,
                    (hg, ag, att, json.dumps(scorers), note, r["id"]),
                )
                _update_squad_stats_for_match(conn, scorers, rng)
            changes.append(f"{m_date}: {h_team['name']} {hg}–{ag} {a_team['name']}")
            continue

        # Check for waterlogged canal-end postponement on live home matchdays
        if (
            is_albion_match
            and r["home_team_id"] == albion_id
            and m_date == as_of.isoformat()
            and weather_state
            and float(weather_state.get("rain7dMm", 0)) >= 28.0
            and float(weather_state.get("rainfallMm", 0)) >= 8.0
        ):
            note = "Postponed at 09:00 referee inspection — canal-end sump overwhelmed after persistent rain."
            if not dry_run:
                conn.execute(
                    "UPDATE albion_fixtures SET status = 'postponed', match_note = ? WHERE id = ?",
                    (note, r["id"]),
                )
            changes.append(f"{m_date}: {h_team['name']} vs {a_team['name']} POSTPONED (waterlogged pitch)")
            continue

        hg, ag = _simulate_goals(h_team["strength"], a_team["strength"], rng)
        att = rng.randint(46, 84) if is_albion_match else rng.randint(32, 95)
        scorers_out: list[dict[str, Any]] = []
        note = r["match_note"]

        if is_albion_match:
            albion_goals = hg if r["home_team_id"] == albion_id else ag
            scorers_raw = _pick_albion_scorers(conn, albion_goals, rng)
            scorers_out = [{"name": s["name"], "minute": s["minute"]} for s in scorers_raw]
            if not note:
                note = rng.choice(HOME_MATCH_NOTES if r["home_team_id"] == albion_id else AWAY_MATCH_NOTES)
            if not dry_run:
                _update_squad_stats_for_match(conn, scorers_raw, rng)
            changes.append(f"{m_date}: {h_team['name']} {hg}–{ag} {a_team['name']}")

        if not dry_run:
            conn.execute(
                """
                UPDATE albion_fixtures
                SET home_goals = ?, away_goals = ?, status = 'played',
                    attendance = ?, scorers_json = ?, match_note = ?
                WHERE id = ?
                """,
                (hg, ag, att, json.dumps(scorers_out), note, r["id"]),
            )

    if export_files and not dry_run:
        export_albion_js(conn, as_of=as_of)

    return changes


def build_league_table(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    teams = conn.execute(
        "SELECT id, slug, name, ground, is_albion FROM albion_league_teams ORDER BY name ASC"
    ).fetchall()
    stats: dict[int, dict[str, Any]] = {}
    for t in teams:
        stats[t["id"]] = {
            "id": t["id"],
            "slug": t["slug"],
            "name": t["name"],
            "ground": t["ground"],
            "isAlbion": bool(t["is_albion"]),
            "played": 0,
            "won": 0,
            "drawn": 0,
            "lost": 0,
            "gf": 0,
            "ga": 0,
            "gd": 0,
            "points": 0,
            "form": [],
        }

    played_rows = conn.execute(
        """
        SELECT home_team_id, away_team_id, home_goals, away_goals
        FROM albion_fixtures
        WHERE season = ? AND status = 'played'
        ORDER BY match_date ASC, id ASC
        """,
        (SEASON,),
    ).fetchall()

    for r in played_rows:
        h = stats[r["home_team_id"]]
        a = stats[r["away_team_id"]]
        hg, ag = int(r["home_goals"]), int(r["away_goals"])
        h["played"] += 1
        a["played"] += 1
        h["gf"] += hg
        h["ga"] += ag
        a["gf"] += ag
        a["ga"] += hg
        if hg > ag:
            h["won"] += 1
            h["points"] += 3
            h["form"].append("W")
            a["lost"] += 1
            a["form"].append("L")
        elif hg < ag:
            a["won"] += 1
            a["points"] += 3
            a["form"].append("W")
            h["lost"] += 1
            h["form"].append("L")
        else:
            h["drawn"] += 1
            h["points"] += 1
            h["form"].append("D")
            a["drawn"] += 1
            a["points"] += 1
            a["form"].append("D")

    table = list(stats.values())
    for row in table:
        row["gd"] = row["gf"] - row["ga"]
        row["form"] = row["form"][-5:]

    table.sort(key=lambda r: (-r["points"], -r["gd"], -r["gf"], r["name"]))
    for pos, row in enumerate(table, start=1):
        row["pos"] = pos
    return table


def export_albion_js(
    conn: sqlite3.Connection,
    as_of: datetime.date,
    out_path: pathlib.Path = ALBION_JS,
) -> dict[str, Any]:
    teams = {
        r["id"]: dict(r)
        for r in conn.execute("SELECT id, slug, name, ground, is_albion FROM albion_league_teams").fetchall()
    }
    albion_id = next(tid for tid, t in teams.items() if t["is_albion"])
    table = build_league_table(conn)
    albion_row = next(r for r in table if r["isAlbion"])

    # Recent Albion results (last 6 played/postponed)
    recent_rows = conn.execute(
        """
        SELECT matchweek, match_date, kickoff, home_team_id, away_team_id,
               home_goals, away_goals, status, attendance, scorers_json, match_note
        FROM albion_fixtures
        WHERE season = ? AND (home_team_id = ? OR away_team_id = ?)
          AND status IN ('played', 'postponed')
        ORDER BY match_date DESC
        LIMIT 8
        """,
        (SEASON, albion_id, albion_id),
    ).fetchall()

    upcoming_rows = conn.execute(
        """
        SELECT matchweek, match_date, kickoff, home_team_id, away_team_id, match_note
        FROM albion_fixtures
        WHERE season = ? AND (home_team_id = ? OR away_team_id = ?)
          AND status = 'scheduled'
        ORDER BY match_date ASC
        LIMIT 6
        """,
        (SEASON, albion_id, albion_id),
    ).fetchall()

    def fmt_fixture(r: sqlite3.Row, include_result: bool) -> dict[str, Any]:
        h = teams[r["home_team_id"]]
        a = teams[r["away_team_id"]]
        is_home = r["home_team_id"] == albion_id
        d = datetime.date.fromisoformat(r["match_date"])
        out: dict[str, Any] = {
            "matchweek": r["matchweek"],
            "isoDate": r["match_date"],
            "dateLabel": d.strftime("%a %d %b %Y").replace(" 0", " "),
            "kickoff": r["kickoff"],
            "homeTeam": h["name"],
            "awayTeam": a["name"],
            "venue": h["ground"],
            "isHome": is_home,
            "note": r["match_note"] or "",
        }
        if include_result:
            out["status"] = r["status"]
            out["homeGoals"] = r["home_goals"]
            out["awayGoals"] = r["away_goals"]
            out["attendance"] = r["attendance"]
            out["scorers"] = json.loads(r["scorers_json"] or "[]")
            if r["status"] == "played":
                ag = r["home_goals"] if is_home else r["away_goals"]
                og = r["away_goals"] if is_home else r["home_goals"]
                out["outcome"] = "W" if ag > og else ("L" if ag < og else "D")
            else:
                out["outcome"] = "P"
        return out

    committee = [
        {
            "name": r["full_name"],
            "role": r["position"],
            "dayJob": r["occupation_note"] or "",
            "notes": r["notes"] or "",
        }
        for r in conn.execute(
            """
            SELECT full_name, position, occupation_note, notes
            FROM albion_squad
            WHERE role_type = 'committee' AND active = 1
            ORDER BY sort_order ASC
            """
        ).fetchall()
    ]

    def _player_photo(num: int | None, full_name: str) -> str | None:
        slug = "-".join(full_name.lower().split())
        prefix = f"{int(num):02d}" if num is not None else "00"
        rel = f"images/albion/players/{prefix}-{slug}.jpg"
        return rel if (ROOT / rel).exists() else None

    squad = [
        {
            "number": r["shirt_number"],
            "name": r["full_name"],
            "position": r["position"],
            "dayJob": r["occupation_note"] or "",
            "apps": r["appearances"],
            "goals": r["goals"],
            "notes": r["notes"] or "",
            "photo": _player_photo(r["shirt_number"], r["full_name"]),
        }
        for r in conn.execute(
            """
            SELECT shirt_number, full_name, position, occupation_note, appearances, goals, notes
            FROM albion_squad
            WHERE role_type = 'player' AND active = 1
            ORDER BY shirt_number ASC, sort_order ASC
            """
        ).fetchall()
    ]

    payload = {
        "updatedDate": as_of.isoformat(),
        "season": SEASON,
        "club": CLUB_INFO,
        "summary": {
            "position": albion_row["pos"],
            "totalTeams": len(table),
            "played": albion_row["played"],
            "won": albion_row["won"],
            "drawn": albion_row["drawn"],
            "lost": albion_row["lost"],
            "points": albion_row["points"],
            "gd": albion_row["gd"],
            "form": albion_row["form"],
        },
        "table": table,
        "recentResults": [fmt_fixture(r, include_result=True) for r in recent_rows],
        "upcomingFixtures": [fmt_fixture(r, include_result=False) for r in upcoming_rows],
        "squad": squad,
        "committee": committee,
        "honours": HONOURS_LIST,
        "history": CLUB_HISTORY,
    }

    out_path.write_text(
        "/*\n"
        " * DREGTHORPE ALBION F.C. (THE MINCEMEN) — LEAGUE, FIXTURES & SQUAD DATA\n"
        " * Auto-generated from db/dregthorpe.db via scripts/albion_sim.py.\n"
        " */\n\n"
        "window.DREGTHORPE_ALBION = " + json.dumps(payload, indent=2, ensure_ascii=False) + ";\n",
        encoding="utf-8",
    )
    return payload


def sync_squad_bios(conn: sqlite3.Connection) -> int:
    """Update notes/occupation_note for existing squad & committee rows from canonical seeds."""
    updated = 0
    for c in COMMITTEE_SEED:
        cur = conn.execute(
            """
            UPDATE albion_squad
            SET position = ?, occupation_note = ?, notes = ?
            WHERE role_type = 'committee' AND full_name = ?
            """,
            (c["position"], c["occupation_note"], c["notes"], c["full_name"]),
        )
        updated += cur.rowcount
    for p in SQUAD_SEED:
        cur = conn.execute(
            """
            UPDATE albion_squad
            SET position = ?, occupation_note = ?, notes = ?
            WHERE role_type = 'player' AND full_name = ?
            """,
            (p["position"], p["occupation_note"], p["notes"], p["full_name"]),
        )
        updated += cur.rowcount
    return updated


def main() -> None:
    parser = argparse.ArgumentParser(description="Dregthorpe Albion F.C. League & Squad Simulator")
    parser.add_argument("--date", default="2026-12-24", help="Simulation date YYYY-MM-DD")
    parser.add_argument("--db", default=str(DEFAULT_DB), help="Path to SQLite database")
    parser.add_argument("--dry-run", action="store_true", help="Preview without committing")
    parser.add_argument("--sync-bios", action="store_true", help="Refresh squad/committee bios in DB and re-export")
    args = parser.parse_args()

    as_of = datetime.date.fromisoformat(args.date)
    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row
    try:
        if args.sync_bios:
            n = sync_squad_bios(conn)
            print(f"Synced {n} squad/committee bio(s).")
        changes = advance_albion(conn, as_of=as_of, dry_run=args.dry_run, export_files=True)
        if not args.dry_run:
            conn.commit()
        else:
            conn.rollback()
        print(f"Albion simulation ({as_of.isoformat()}): {len(changes)} update(s)")
        for c in changes:
            print(f"  - {c}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
