"""
Dregthorpe Town Council — Census Resident Picker & Character Promotion Helper.

Draws believable, age- and street-appropriate residents from the ~3,000 living
rows in `db/dregthorpe.db` for letters, sport results, planning objections,
small ads, and annual fixtures (e.g. Slack Hill Scuttle Run winners), and
increments `notoriety_score` when ordinary residents appear in canon.

Usage:
  python scripts/census_picker.py pick --preset scuttle_runner --as-of 2027-04-05
  python scripts/census_picker.py pick --preset letter_writer --count 2
  python scripts/census_picker.py promote --person-id 412 --delta 5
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
DB_PATH = ROOT / "db" / "dregthorpe.db"

PRESETS: dict[str, dict[str, Any]] = {
    "scuttle_runner": {
        "min_age": 18,
        "max_age": 48,
        "economic_statuses": ["employed"],
        "exclude_civic": True,
    },
    "albion_player": {
        "min_age": 18,
        "max_age": 36,
        "economic_statuses": ["employed", "student"],
        "exclude_civic": True,
    },
    "cricket_player": {
        "min_age": 19,
        "max_age": 54,
        "economic_statuses": ["employed", "student"],
        "exclude_civic": True,
    },
    "letter_writer": {
        "min_age": 32,
        "max_age": 84,
        "economic_statuses": ["employed", "retired", "unemployed"],
        "exclude_civic": True,
    },
    "noticeboard_resident": {
        "min_age": 22,
        "max_age": 78,
        "economic_statuses": ["employed", "retired", "unemployed"],
        "exclude_civic": True,
    },
    "planning_objector": {
        "min_age": 25,
        "max_age": 82,
        "economic_statuses": ["employed", "retired"],
        "exclude_civic": True,
    },
}


def age_on(dob_iso: str, as_of: datetime.date) -> int:
    dob = datetime.date.fromisoformat(dob_iso)
    return as_of.year - dob.year - ((as_of.month, as_of.day) < (dob.month, dob.day))


def pick_residents(
    conn: sqlite3.Connection,
    preset: str = "letter_writer",
    as_of: str | datetime.date | None = None,
    count: int = 1,
    seed_key: str | None = None,
) -> list[dict[str, Any]]:
    """Select `count` plausible living residents matching `preset`."""
    ref_date = (
        datetime.date.fromisoformat(as_of)
        if isinstance(as_of, str)
        else (as_of or datetime.date.today())
    )
    cfg = PRESETS.get(preset, PRESETS["letter_writer"])
    statuses = cfg["economic_statuses"]
    placeholders = ",".join("?" for _ in statuses)

    has_buildings = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='buildings'"
    ).fetchone() is not None

    if has_buildings:
        sql = f"""
            SELECT p.id, p.first_name, p.last_name, p.date_of_birth, p.occupation,
                   p.economic_status, p.notoriety_score, p.civic_role,
                   b.full_address AS address
            FROM people p
            LEFT JOIN buildings b ON b.id = p.building_id
            WHERE p.status = 'alive'
              AND p.economic_status IN ({placeholders})
              {"AND (p.civic_role IS NULL OR p.civic_role = '')" if cfg.get("exclude_civic") else ""}
        """
    else:
        sql = f"""
            SELECT p.id, p.first_name, p.last_name, p.date_of_birth, p.occupation,
                   p.economic_status, p.notoriety_score, p.civic_role,
                   NULL AS address
            FROM people p
            WHERE p.status = 'alive'
              AND p.economic_status IN ({placeholders})
              {"AND (p.civic_role IS NULL OR p.civic_role = '')" if cfg.get("exclude_civic") else ""}
        """

    candidates: list[dict[str, Any]] = []
    for row in conn.execute(sql, statuses).fetchall():
        age = age_on(row[3], ref_date)
        if cfg["min_age"] <= age <= cfg["max_age"]:
            candidates.append(
                {
                    "id": row[0],
                    "full_name": f"{row[1]} {row[2]}",
                    "age": age,
                    "occupation": row[4] or row[5],
                    "economic_status": row[5],
                    "notoriety_score": row[6],
                    "address": row[8] or "Dregthorpe",
                }
            )

    if not candidates:
        return []

    seed_material = f"{preset}:{ref_date.isoformat()}:{seed_key or ''}"
    seed_int = int(hashlib.sha256(seed_material.encode("utf-8")).hexdigest()[:12], 16)
    rng = random.Random(seed_int)

    # Slight preference for already-promoted locals (~20% weight boost) while mostly drawing fresh faces
    chosen: list[dict[str, Any]] = []
    pool = list(candidates)
    for _ in range(min(count, len(pool))):
        weights = [1.0 + (c["notoriety_score"] / 50.0) for c in pool]
        pick = rng.choices(pool, weights=weights, k=1)[0]
        chosen.append(pick)
        pool.remove(pick)
    return chosen


def promote_resident(conn: sqlite3.Connection, person_id: int, delta: int = 5) -> int | None:
    """Increment a resident's notoriety_score (capped at 100). Returns new score."""
    row = conn.execute(
        "SELECT notoriety_score FROM people WHERE id = ?",
        (person_id,),
    ).fetchone()
    if not row:
        return None
    new_score = max(0, min(100, int(row[0]) + delta))
    conn.execute(
        "UPDATE people SET notoriety_score = ? WHERE id = ?",
        (new_score, person_id),
    )
    return new_score


def main() -> None:
    parser = argparse.ArgumentParser(description="Dregthorpe Census Picker & Promotion CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_pick = sub.add_parser("pick", help="Pick plausible resident(s) from dregthorpe.db")
    p_pick.add_argument("--preset", choices=sorted(PRESETS.keys()), default="letter_writer")
    p_pick.add_argument("--as-of", default=datetime.date.today().isoformat())
    p_pick.add_argument("--count", type=int, default=1)
    p_pick.add_argument("--seed-key", default="")

    p_prom = sub.add_parser("promote", help="Increment a resident's notoriety_score")
    p_prom.add_argument("--person-id", type=int, required=True)
    p_prom.add_argument("--delta", type=int, default=5)

    args = parser.parse_args()
    conn = sqlite3.connect(DB_PATH)
    try:
        if args.command == "pick":
            res = pick_residents(
                conn,
                preset=args.preset,
                as_of=args.as_of,
                count=args.count,
                seed_key=args.seed_key,
            )
            print(json.dumps(res, indent=2))
        elif args.command == "promote":
            score = promote_resident(conn, args.person_id, args.delta)
            conn.commit()
            print(f"person_id={args.person_id} notoriety_score={score}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
