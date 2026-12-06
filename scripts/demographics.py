"""
Dregthorpe Town Council — Quarterly Demographic Lifecycle Engine.

Keeps the ~3,000-resident census realistic across multi-year real-time runs:
  - Children turning 16 transition from 'child' -> 'student'
  - Students turning 20+ transition to 'employed' (or occasionally 'unemployed')
  - Employed residents turning 66+ transition to 'retired' (preserving councillors' civic_role)

Designed to be called automatically on Jan 1, Apr 1, Jul 1, and Oct 1 by `scripts/tick.py`.
"""

from __future__ import annotations

import datetime
import sqlite3
from typing import Any


def _age_on(dob_iso: str, as_of: datetime.date) -> int:
    dob = datetime.date.fromisoformat(dob_iso)
    return as_of.year - dob.year - ((as_of.month, as_of.day) < (dob.month, dob.day))


def run_quarterly_demographics(conn: sqlite3.Connection, as_of_iso: str) -> dict[str, Any]:
    """Advance economic_status for living residents crossing age thresholds."""
    as_of = datetime.date.fromisoformat(as_of_iso)
    counts = {
        "child_to_student": 0,
        "student_to_employed": 0,
        "employed_to_retired": 0,
    }

    rows = conn.execute(
        """
        SELECT id, date_of_birth, economic_status, occupation, civic_role
        FROM people
        WHERE status = 'alive'
          AND economic_status IN ('child', 'student', 'employed')
        """
    ).fetchall()

    for pid, dob, status, occupation, civic_role in rows:
        age = _age_on(dob, as_of)
        if status == "child" and age >= 16:
            conn.execute(
                "UPDATE people SET economic_status = 'student', occupation = 'Sixth Form / College Student' WHERE id = ?",
                (pid,),
            )
            counts["child_to_student"] += 1
        elif status == "student" and age >= 21:
            new_occ = occupation if (occupation and "student" not in occupation.lower()) else "Warehouse Operative"
            conn.execute(
                "UPDATE people SET economic_status = 'employed', occupation = ? WHERE id = ?",
                (new_occ, pid),
            )
            counts["student_to_employed"] += 1
        elif status == "employed" and age >= 66 and not civic_role:
            retired_occ = f"Retired ({occupation})" if occupation else "Retired"
            conn.execute(
                "UPDATE people SET economic_status = 'retired', occupation = ? WHERE id = ?",
                (retired_occ, pid),
            )
            counts["employed_to_retired"] += 1

    return counts
