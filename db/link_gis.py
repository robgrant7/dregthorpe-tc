"""
Import canonical buildings from gis/dregthorpe.gpkg into db/dregthorpe.db,
link every resident household (people.building_id) to a real residential UPRN & DG1/DG2 address,
and assign every canonical Dregthorpe employer/business a real Commercial, Industrial, or Civic building.

Usage:
  python db/link_gis.py
"""

from __future__ import annotations

import math
import pathlib
import random
import sqlite3
import struct

ROOT = pathlib.Path(__file__).resolve().parent.parent
GPKG_PATH = ROOT / "gis" / "dregthorpe.gpkg"
DB_PATH = ROOT / "db" / "dregthorpe.db"

# Canonical Dregthorpe businesses & institutions (aligned with db/seed.py EMP_* IDs + named traders)
BUSINESSES = [
    # (id, name, category, target_use, address_label, trader_slug)
    (1, "Dregthorpe Town Hall", "Civic", "Commercial / High Street", "Market Place, Dregthorpe", None),
    (2, "Dregthorpe Academy", "Education", "Civic (Education)", "New Mill Lane, Dregthorpe", None),
    (3, "St. Jude's C of E Primary", "Education", "Civic (Education)", "St. Jude's Lane, Dregthorpe", None),
    (4, "Pithead Primary School", "Education", "Civic (Education)", "Pithead Road, Dregthorpe", None),
    (5, "Dregthorpe Health Centre", "Medical", "Civic (Medical Care)", "Market Place, Dregthorpe", None),
    (6, "Hargreaves District Hospital", "Medical", "Civic (Medical Care)", "Engine Road, Dregthorpe", None),
    (7, "Dregthorpe Leisure Centre", "Leisure", "Commercial / High Street", "Colliery Road, Dregthorpe", None),
    (8, "Calder Logistics Depot", "Industrial", "Industrial / Warehouse", "Calder Way Trading Estate", None),
    (9, "Pennine Distribution Warehouse", "Industrial", "Industrial / Warehouse", "Calder Way Trading Estate", None),
    (10, "Dregthorpe Miners' Welfare Institute", "Club", "Commercial / High Street", "Pithead & Central", None),
    (11, "Dregthorpe Conservative Club", "Club", "Commercial / High Street", "Market Place, Dregthorpe", None),
    (12, "The Pithead Arms", "Food & Drink", "Commercial / High Street", "1 Pithead View, Dregthorpe", None),
    (13, "The Cut Side Tap", "Food & Drink", "Industrial / Warehouse", "Old Warehouse No. 2, Cut Side Wharf", None),
    (14, "The Canal Basin Inn", "Food & Drink", "Commercial / High Street", "Bank End Lock, Dregthorpe", None),
    (15, "Ex-Servicemen's Club", "Club", "Commercial / High Street", "Station Road, Dregthorpe", None),
    (16, "Lower Gasworks Bingo & Social Club", "Club", "Commercial / High Street", "Gasworks Lane, Lower Gasworks", None),
    (17, "Aldi Supermarket", "Retail", "Commercial / High Street", "Aldi Roundabout, Dregthorpe", None),
    (19, "Bank End Motors", "Trades & Motors", "Industrial / Warehouse", "Arches 2 & 3, Bank End Road", None),
    (20, "Calder Way Skips & Metals", "Trades & Motors", "Industrial / Warehouse", "Plot 3, Calder Way Trading Estate", "calder-way-skips"),
    (21, "Gallowgate Monumental Masons & Clearances", "Services", "Industrial / Warehouse", "1 Gallowgate Yard, St. Jude's", "gallowgate-masons"),
    (22, "Pennine Properties & Lettings", "Services", "Commercial / High Street", "12 New Mill Parade, Dregthorpe", None),
    (23, "Hinchliffe Taxis", "Transport", "Commercial / High Street", "Station Approach Rank", None),
    (24, "Thackray Mobility & Repairs", "Trades & Motors", "Commercial / High Street", "29 Low Moor Road, Dregthorpe", None),
    (25, "Dregthorpe Bus Depot", "Transport", "Civic (Road Transport)", "Colliery Road (adj. Leisure Centre)", None),
    (26, "Dregthorpe Neighbourhood Police Post", "Civic", "Commercial / High Street", "Market Place, Dregthorpe", None),
    (27, "St. Jude's Parish Church", "Civic", "Commercial / High Street", "St. Jude's Lane, Dregthorpe", None),
    (28, "The Dregthorpe Chronicle Office", "Services", "Commercial / High Street", "Bank End, Dregthorpe", None),
    (29, "Dregthorpe Mince Museum", "Heritage", "Industrial / Warehouse", "Old Weighbridge Annexe, Abattoir Lane", None),
    (30, "Clarence Lodge Care Home", "Medical", "Civic (Medical Care)", "Dregthorpe", None),
    # Named High Street & Local Traders (IDs 101+)
    (101, "Keith Brisps' Beef Crisps", "Food & Drink", "Industrial / Warehouse", "Unit 4, Old Foundry Yard", "keith-brisps-beef-crisps"),
    (102, "A. J. Crump — Chimney Sweep & Pest Removal", "Trades & Motors", "Industrial / Warehouse", "Bank End, Dregthorpe", "albert-crump-sweeps"),
    (103, "M. Swallow — Market Place Butchers", "Food & Drink", "Commercial / High Street", "7 Market Place, Dregthorpe", None),
    (104, "Colliery Road Fisheries", "Food & Drink", "Commercial / High Street", "42 Colliery Road, Dregthorpe", None),
    (105, "Cut Side Pie & Crust", "Food & Drink", "Commercial / High Street", "18 Low Moor Road, Dregthorpe", None),
    (106, "Wadsworth Ironmongery", "Retail", "Commercial / High Street", "14 Market Place, Dregthorpe", None),
    (107, "Calder Valley Pharmacy", "Retail", "Commercial / High Street", "11 Market Place, Dregthorpe", None),
    (108, "Kenyon & Co. Solicitors", "Services", "Commercial / High Street", "Above 11 Market Place, Dregthorpe", "kenyon-solicitors"),
    (109, "Shear Elegance Hair Salon", "Retail", "Commercial / High Street", "19 Market Place, Dregthorpe", None),
    (110, "Pithead News & Off-Licence", "Retail", "Commercial / High Street", "3 Colliery Road, Dregthorpe", None),
    (111, "Station Approach Greasy Spoon", "Food & Drink", "Commercial / High Street", "4 Station Approach, Dregthorpe", None),
    (112, "Market Place Post Office", "Services", "Commercial / High Street", "Market Place, Dregthorpe", None),
    (113, "R. Halliwell Plumbing & Heating", "Trades & Motors", "Industrial / Warehouse", "Dregthorpe", "halliwell-plumbing"),
    (114, "P. Mahmood Electrical Services", "Trades & Motors", "Industrial / Warehouse", "Dregthorpe", "mahmood-electrical"),
]


def gpkg_envelope_centroid(blob: bytes) -> tuple[float, float] | None:
    if not blob or len(blob) < 8 or blob[:2] != b"GP":
        return None
    flags = blob[3]
    endian = "<" if (flags & 1) else ">"
    env_ind = (flags >> 1) & 0x07
    env_doubles = {0: 0, 1: 4, 2: 6, 3: 6, 4: 8}.get(env_ind, 0)
    if env_doubles >= 4:
        min_x, max_x, min_y, max_y = struct.unpack_from(endian + "4d", blob, 8)
        return ((min_x + max_x) / 2.0, (min_y + max_y) / 2.0)
    return None


def main() -> None:
    gpkg = sqlite3.connect(GPKG_PATH)
    db = sqlite3.connect(DB_PATH)
    try:
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS buildings (
                id INTEGER PRIMARY KEY,
                uprn TEXT UNIQUE,
                house_num TEXT,
                street TEXT,
                postcode TEXT,
                full_address TEXT,
                building_use TEXT,
                easting REAL,
                northing REAL
            )
            """
        )
        db.execute("CREATE INDEX IF NOT EXISTS idx_buildings_postcode ON buildings (postcode)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_buildings_street ON buildings (street)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_buildings_use ON buildings (building_use)")

        db.execute(
            """
            CREATE TABLE IF NOT EXISTS employers (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                category TEXT NOT NULL,
                building_id INTEGER REFERENCES buildings (id) ON DELETE SET NULL,
                address_label TEXT,
                postcode TEXT,
                easting REAL,
                northing REAL,
                trader_slug TEXT
            )
            """
        )
        db.execute("CREATE INDEX IF NOT EXISTS idx_employers_building ON employers (building_id)")

        rows = gpkg.execute(
            """
            SELECT fid, UPRN, HOUSE_NUM, STREET, POSTCODE, FULL_ADDRESS, BUILDING_USE, geom
            FROM buildings
            ORDER BY fid
            """
        ).fetchall()

        db.execute("DELETE FROM buildings")
        to_insert = []
        by_use: dict[str, list[tuple[int, float, float]]] = {}
        postcode_pts: list[tuple[float, float, str]] = []
        residential_ids: list[int] = []

        for fid, uprn, house_num, street, postcode, full_addr, buse, geom in rows:
            centroid = gpkg_envelope_centroid(geom)
            easting = round(centroid[0], 2) if centroid else None
            northing = round(centroid[1], 2) if centroid else None
            to_insert.append(
                (
                    fid,
                    str(uprn) if uprn is not None else None,
                    str(house_num) if house_num is not None else None,
                    street,
                    postcode,
                    full_addr,
                    buse,
                    easting,
                    northing,
                )
            )
            if easting is not None and northing is not None:
                by_use.setdefault(buse or "Residential", []).append((fid, easting, northing))
                if postcode:
                    postcode_pts.append((easting, northing, postcode))
            if buse in ("Residential", "Terraced Housing") and full_addr:
                residential_ids.append(fid)

        db.executemany(
            """
            INSERT INTO buildings (
                id, uprn, house_num, street, postcode, full_address, building_use, easting, northing
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            to_insert,
        )

        # 1. Assign every resident household to a real residential building
        hh_rows = db.execute(
            "SELECT DISTINCT household_id FROM people WHERE household_id IS NOT NULL ORDER BY household_id"
        ).fetchall()
        households = [r[0] for r in hh_rows]

        rng = random.Random(20261205)
        shuffled_res = list(residential_ids)
        rng.shuffle(shuffled_res)
        db.executemany(
            "UPDATE people SET building_id = ? WHERE household_id = ?",
            [(shuffled_res[idx % len(shuffled_res)], hh_id) for idx, hh_id in enumerate(households)],
        )

        # 2. Assign every canonical business/institution to a matching non-residential GIS building
        # Deterministically spread across available Commercial / Industrial / Civic footprints
        use_pools: dict[str, list[tuple[int, float, float]]] = {}
        for use_name, pts in by_use.items():
            # Sort by easting/northing then pick evenly spaced buildings so businesses spread naturally
            pts_sorted = sorted(pts, key=lambda t: (round(t[1] / 100), round(t[2] / 100), t[0]))
            use_pools[use_name] = pts_sorted

        used_bldg_ids: set[int] = set()

        def pick_building(target_use: str, seed_idx: int) -> tuple[int, float, float]:
            pool = use_pools.get(target_use) or use_pools.get("Commercial / High Street") or []
            if not pool:
                return (0, 0.0, 0.0)
            step = max(1, len(pool) // 25)
            start = (seed_idx * step) % len(pool)
            for offset in range(len(pool)):
                cand = pool[(start + offset) % len(pool)]
                if cand[0] not in used_bldg_ids:
                    used_bldg_ids.add(cand[0])
                    return cand
            return pool[start]

        def nearest_postcode(x: float, y: float) -> str | None:
            best_pc = None
            best_d2 = float("inf")
            # Sample every 5th residential point for speed (still ~1,200 points across 7km)
            for px, py, pc in postcode_pts[::5]:
                d2 = (px - x) ** 2 + (py - y) ** 2
                if d2 < best_d2:
                    best_d2 = d2
                    best_pc = pc
            return best_pc

        db.execute("DELETE FROM employers")
        emp_rows = []
        bldg_pc_updates = []
        for idx, (eid, name, cat, target_use, addr_label, trader_slug) in enumerate(BUSINESSES):
            bid, bx, by = pick_building(target_use, idx + 3)
            pc = nearest_postcode(bx, by)
            emp_rows.append((eid, name, cat, bid, addr_label, pc, bx, by, trader_slug))
            if bid and pc:
                bldg_pc_updates.append((pc, f"{name}, {addr_label}, Dregthorpe, {pc}", bid))

        db.executemany(
            """
            INSERT INTO employers (
                id, name, category, building_id, address_label, postcode, easting, northing, trader_slug
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            emp_rows,
        )
        db.executemany(
            "UPDATE buildings SET postcode = COALESCE(postcode, ?), full_address = COALESCE(full_address, ?) WHERE id = ?",
            bldg_pc_updates,
        )

        # 3. Seed realistic parish Planning Applications anchored to real GIS UPRNs
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS planning_applications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ref TEXT NOT NULL UNIQUE,
                building_id INTEGER REFERENCES buildings (id) ON DELETE SET NULL,
                address TEXT NOT NULL,
                proposal TEXT NOT NULL,
                status TEXT NOT NULL,
                decision_note TEXT NOT NULL,
                easting REAL,
                northing REAL
            )
            """
        )
        db.execute("DELETE FROM planning_applications")

        sample_res = db.execute(
            """
            SELECT id, full_address, easting, northing
            FROM buildings
            WHERE building_use IN ('Residential', 'Terraced Housing')
              AND full_address IS NOT NULL AND easting IS NOT NULL
            ORDER BY id
            """
        ).fetchall()

        def pick_res(idx: int) -> tuple[int, str, float, float]:
            return sample_res[(idx * 733) % len(sample_res)]

        cut_side_emp = db.execute(
            "SELECT building_id, address_label, postcode, easting, northing FROM employers WHERE id = 13"
        ).fetchone()
        leisure_emp = db.execute(
            "SELECT building_id, address_label, postcode, easting, northing FROM employers WHERE id = 7"
        ).fetchone()

        r1 = pick_res(1)
        r2 = pick_res(2)
        r3 = pick_res(3)
        r4 = pick_res(4)

        planning_rows = [
            (
                "26/0184/FUL",
                r1[0],
                r1[1],
                "Retrospective permission for 8ft timber pigeon loft and galvanised roof overhang in rear yard.",
                "Refused",
                "Refused on grounds of overbearing massing and loss of neighbour's coal-bunker light.",
                r1[2],
                r1[3],
            ),
            (
                "26/0191/HMO",
                r2[0],
                r2[1],
                "Change of use from 3-bed terraced dwelling to 6-bed House in Multiple Occupation (HMO).",
                "Pending",
                "Referred to Planning & Highways Committee; 14 neighbour objections logged regarding bin storage.",
                r2[2],
                r2[3],
            ),
            (
                "26/0198/HOU",
                r3[0],
                r3[1],
                "Replacement of timber sash frames with brown woodgrain uPVC double glazing to front elevation.",
                "Approved",
                "Approved with condition that trickle vents remain matte dark brown.",
                r3[2],
                r3[3],
            ),
            (
                "26/0203/FUL",
                r4[0],
                r4[1],
                "Erection of single-storey brick lean-to and concrete hardstanding for three-wheel mobility scooter.",
                "Approved",
                "Approved; standard surface-water drainage note attached.",
                r4[2],
                r4[3],
            ),
        ]

        if cut_side_emp:
            planning_rows.append(
                (
                    "26/0176/VAR",
                    cut_side_emp[0],
                    f"The Cut Side Tap, {cut_side_emp[1]} ({cut_side_emp[2]})",
                    "Placement of six stained-oak benches on canal wharf and Saturday acoustic music.",
                    "Deferred",
                    "Deferred until May 2027 pending decibel readings and confirmation benches are chained indoors by 18:30.",
                    cut_side_emp[3],
                    cut_side_emp[4],
                )
            )
        if leisure_emp:
            planning_rows.append(
                (
                    "26/0210/LBC",
                    leisure_emp[0],
                    f"Dregthorpe Leisure Centre, {leisure_emp[1]} ({leisure_emp[2]})",
                    "Roof slate replacement and structural ridge repair above 25m shallow end.",
                    "Deferred",
                    "Deferred pending Feasibility Review Stage IV (Full Council resolution 26/11.2).",
                    leisure_emp[3],
                    leisure_emp[4],
                )
            )

        db.executemany(
            """
            INSERT INTO planning_applications (
                ref, building_id, address, proposal, status, decision_note, easting, northing
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            planning_rows,
        )
        db.commit()

        linked_people = db.execute(
            "SELECT COUNT(*) FROM people p JOIN buildings b ON p.building_id = b.id"
        ).fetchone()[0]
        print(
            f"Imported {len(to_insert)} GIS buildings; linked {len(households)} households ({linked_people} residents) "
            f"and {len(emp_rows)} businesses/institutions to real GIS buildings & DG1/DG2 postcodes."
        )
    finally:
        gpkg.close()
        db.close()


if __name__ == "__main__":
    main()
