"""
Dregthorpe Town Council — SQLite Community Noticeboard Manager & Static Exporter.

Manages community noticeboard slips in `noticeboard_slips` (with optional
ISO expiry dates so `scripts/tick.py` can automatically retire expired slips)
and exports `data/noticeboard.js` (including the date-gated Births & Deaths
section from `vital_events`).

Usage:
  python db/noticeboard.py import-js
  python db/noticeboard.py list
  python db/noticeboard.py expire --as-of 2026-12-20
  python db/noticeboard.py export --as-of 2026-12-06
"""

from __future__ import annotations

import argparse
import datetime
import json
import pathlib
import re
import sqlite3
import sys
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))
import thursday_notices  # noqa: E402
DB_PATH = ROOT / "db" / "dregthorpe.db"
SCHEMA_PATH = ROOT / "db" / "schema.sql"
NOTICEBOARD_JS_PATH = ROOT / "data" / "noticeboard.js"

SECTIONS: list[tuple[str, str]] = [
    ("small-ads", "Small Ads & Items For Sale"),
    ("lost-found", "Lost, Found & Sightings"),
    ("clubs-events", "Clubs, Societies & Local Events"),
    ("services-trades", "Services & Trades"),
]

MONTH_NAMES = [
    "", "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]

MONTH_ABBR = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}


def get_conn(db_path: pathlib.Path = DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def ensure_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    conn.execute("PRAGMA foreign_keys = ON")


def parse_expiry_date(label: str, posted_date: str = "2026-12-01") -> str | None:
    """Best-effort parser for parish notice expiry strings -> ISO YYYY-MM-DD."""
    s = (label or "").strip()
    if not s:
        return None
    # e.g. "13 Dec 2026" or "18 Jan 2027"
    m = re.match(r"^(\d{1,2})\s+([A-Za-z]{3,9})\s+(\d{4})$", s)
    if m:
        day = int(m.group(1))
        mon = MONTH_ABBR.get(m.group(2)[:3].lower())
        yr = int(m.group(3))
        if mon:
            try:
                return datetime.date(yr, mon, day).isoformat()
            except ValueError:
                return None
    # e.g. "14 days", "28 days"
    m2 = re.match(r"^(\d+)\s+days?$", s, re.IGNORECASE)
    if m2:
        base = datetime.date.fromisoformat(posted_date)
        return (base + datetime.timedelta(days=int(m2.group(1)))).isoformat()
    return None


def parse_existing_noticeboard_js(js_path: pathlib.Path = NOTICEBOARD_JS_PATH) -> list[dict[str, Any]]:
    """Parse existing window.DREGTHORPE_NOTICEBOARD JS array into Python dicts."""
    text = js_path.read_text(encoding="utf-8")
    # Strip block and line comments outside strings
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    text = re.sub(r"^\s*//.*$", "", text, flags=re.MULTILINE)
    m = re.search(r"window\.DREGTHORPE_NOTICEBOARD\s*=\s*(\[.*\])\s*;", text, flags=re.DOTALL)
    if not m:
        raise ValueError("Could not locate window.DREGTHORPE_NOTICEBOARD array.")
    raw = m.group(1)
    # Quote unquoted JS object keys (e.g. id:, title:, postedBy:)
    jsonish = re.sub(r'(?m)^(\s*)([A-Za-z_][A-Za-z0-9_]*)\s*:', r'\1"\2":', raw)
    # Remove trailing commas before ] or }
    jsonish = re.sub(r",\s*([}\]])", r"\1", jsonish)
    return json.loads(jsonish)


def import_from_js(conn: sqlite3.Connection, posted_date: str = "2026-12-01") -> int:
    """Import non-vitals slips from data/noticeboard.js into noticeboard_slips."""
    sections = parse_existing_noticeboard_js()
    inserted = 0
    for sec in sections:
        sec_id = sec.get("id")
        if sec_id == "births-deaths":
            continue
        for idx, n in enumerate(sec.get("notices", []), start=1):
            expires_label = n.get("expires") or "Indefinite"
            expires_on = parse_expiry_date(expires_label, posted_date=posted_date)
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO noticeboard_slips
                    (ref, section_id, format, kicker, title, body, posted_by,
                     expires_label, expires_on, posted_date, status, sort_order)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', ?)
                """,
                (
                    n["ref"],
                    sec_id,
                    n.get("format", "typed"),
                    n.get("kicker"),
                    n["title"],
                    n["body"],
                    n.get("postedBy", "Clerk"),
                    expires_label,
                    expires_on,
                    posted_date,
                    idx * 10,
                ),
            )
            inserted += cur.rowcount
    return inserted


def expire_slips(conn: sqlite3.Connection, as_of: str) -> list[str]:
    """Mark active slips whose expires_on < as_of as expired. Returns expired refs."""
    rows = conn.execute(
        """
        SELECT ref, title, expires_on
        FROM noticeboard_slips
        WHERE status = 'active' AND expires_on IS NOT NULL AND expires_on < ?
        ORDER BY expires_on, ref
        """,
        (as_of,),
    ).fetchall()
    if not rows:
        return []
    conn.execute(
        """
        UPDATE noticeboard_slips
        SET status = 'expired'
        WHERE status = 'active' AND expires_on IS NOT NULL AND expires_on < ?
        """,
        (as_of,),
    )
    return [f"{r['ref']} ({r['title']}, expired {r['expires_on']})" for r in rows]


def _format_notice_js(n: dict[str, Any], indent: str = "      ") -> list[str]:
    fields = [
        ("ref", n["ref"]),
        ("format", n["format"]),
    ]
    if n.get("kicker"):
        fields.append(("kicker", n["kicker"]))
    fields.extend(
        [
            ("title", n["title"]),
            ("body", n["body"]),
            ("postedBy", n["postedBy"]),
            ("expires", n["expires"]),
        ]
    )
    lines = [f"{indent}{{"]
    for i, (k, v) in enumerate(fields):
        comma = "," if i < len(fields) - 1 else ""
        lines.append(f"{indent}  {k}: {json.dumps(v, ensure_ascii=False)}{comma}")
    lines.append(f"{indent}}}")
    return lines


def export_noticeboard_js(
    conn: sqlite3.Connection,
    as_of: str | None = None,
    month: str | None = None,
    out_path: pathlib.Path = NOTICEBOARD_JS_PATH,
) -> int:
    """Export active noticeboard_slips + date-gated Births & Deaths to data/noticeboard.js."""
    if not month:
        row = conn.execute("SELECT MAX(event_month) FROM vital_events").fetchone()
        month = row[0] if row and row[0] else (as_of[:7] if as_of else "2026-12")

    year, mon = int(month[:4]), int(month[5:7])
    month_label = f"{MONTH_NAMES[mon]} {year}"

    lines = [
        "/*",
        " * DREGTHORPE TOWN COUNCIL — COMMUNITY NOTICEBOARD DATA",
        " * Auto-exported from db/dregthorpe.db via db/noticeboard.py",
        " */",
        "",
        "window.DREGTHORPE_NOTICEBOARD = [",
    ]

    total_slips = 0
    for sec_id, sec_title in SECTIONS:
        rows = conn.execute(
            """
            SELECT ref, format, kicker, title, body, posted_by, expires_label
            FROM noticeboard_slips
            WHERE section_id = ? AND status = 'active'
            ORDER BY sort_order ASC, id DESC
            """,
            (sec_id,),
        ).fetchall()

        lines.extend(
            [
                "  {",
                f'    id: {json.dumps(sec_id)},',
                f'    title: {json.dumps(sec_title)},',
                "    notices: [",
            ]
        )
        for idx, r in enumerate(rows):
            n_dict = {
                "ref": r["ref"],
                "format": r["format"],
                "kicker": r["kicker"],
                "title": r["title"],
                "body": r["body"],
                "postedBy": r["posted_by"],
                "expires": r["expires_label"],
            }
            block = _format_notice_js(n_dict)
            if idx < len(rows) - 1:
                block[-1] += ","
            lines.extend(block)
            total_slips += 1
        lines.extend(["    ]", "  },"])

    # Birthdays This Week section (anchored to most recent Thursday <= as_of)
    ref_date = datetime.date.fromisoformat(as_of) if as_of else datetime.date.today()
    days_since_thu = (ref_date.weekday() - 3) % 7
    week_thu = ref_date - datetime.timedelta(days=days_since_thu)
    bday_notices = thursday_notices.get_birthdays_this_week(conn, week_thu, max_notices=4)
    if bday_notices:
        lines.extend(
            [
                "  // BEGIN_BIRTHDAYS_SECTION (auto-updated Thursdays from db/dregthorpe.db)",
                "  {",
                '    id: "birthdays",',
                '    title: "Birthdays This Week",',
                "    notices: [",
            ]
        )
        for idx, n_dict in enumerate(bday_notices):
            block = _format_notice_js(n_dict)
            if idx < len(bday_notices) - 1:
                block[-1] += ","
            lines.extend(block)
            total_slips += 1
        lines.extend(
            [
                "    ]",
                "  },",
                "  // END_BIRTHDAYS_SECTION",
            ]
        )

    # Births & Deaths section (date-gated when as_of is set)
    if as_of:
        vrows = conn.execute(
            """
            SELECT event_type, notice_ref, notice_title, notice_body, posted_by
            FROM vital_events
            WHERE event_month = ? AND event_date <= ?
            ORDER BY CASE event_type WHEN 'birth' THEN 0 ELSE 1 END, event_date DESC, id ASC
            """,
            (month, as_of),
        ).fetchall()
    else:
        vrows = conn.execute(
            """
            SELECT event_type, notice_ref, notice_title, notice_body, posted_by
            FROM vital_events
            WHERE event_month = ?
            ORDER BY CASE event_type WHEN 'birth' THEN 0 ELSE 1 END, event_date DESC, id ASC
            """,
            (month,),
        ).fetchall()

    lines.extend(
        [
            "  // BEGIN_VITALS_SECTION (auto-managed by db/vitals.py & db/noticeboard.py)",
            "  {",
            '    id: "births-deaths",',
            '    title: "Births & Deaths",',
            "    notices: [",
        ]
    )
    for idx, r in enumerate(vrows):
        n_dict = {
            "ref": r["notice_ref"],
            "format": "official" if r["event_type"] == "death" else "typed",
            "kicker": "BEREAVEMENT" if r["event_type"] == "death" else "BIRTH ANNOUNCEMENT",
            "title": r["notice_title"],
            "body": r["notice_body"],
            "postedBy": r["posted_by"],
            "expires": f"End of {month_label}",
        }
        block = _format_notice_js(n_dict)
        if idx < len(vrows) - 1:
            block[-1] += ","
        lines.extend(block)
        total_slips += 1

    lines.extend(
        [
            "    ]",
            "  }",
            "  // END_VITALS_SECTION",
            "];",
            "",
        ]
    )

    out_path.write_text("\n".join(lines), encoding="utf-8")
    return total_slips


def main() -> None:
    parser = argparse.ArgumentParser(description="Dregthorpe SQLite Community Noticeboard CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_imp = sub.add_parser("import-js", help="Import existing data/noticeboard.js slips into SQLite")
    p_imp.add_argument("--posted-date", default="2026-12-01")

    p_exp = sub.add_parser("expire", help="Expire slips whose expires_on < as-of date")
    p_exp.add_argument("--as-of", required=True, help="ISO date YYYY-MM-DD")

    p_out = sub.add_parser("export", help="Export active slips + vitals to data/noticeboard.js")
    p_out.add_argument("--as-of", default=None, help="Optional ISO date gate for Births & Deaths")
    p_out.add_argument("--month", default=None, help="Target vitals month (YYYY-MM)")

    p_list = sub.add_parser("list", help="List noticeboard slips in SQLite")
    p_list.add_argument("--all", action="store_true", help="Include expired/archived slips")

    args = parser.parse_args()
    conn = get_conn()
    try:
        ensure_schema(conn)
        if args.command == "import-js":
            n = import_from_js(conn, posted_date=args.posted_date)
            conn.commit()
            print(f"Imported {n} noticeboard slips into db/dregthorpe.db.")
        elif args.command == "expire":
            expired = expire_slips(conn, args.as_of)
            conn.commit()
            print(f"Expired {len(expired)} slips as of {args.as_of}.")
            for item in expired:
                print(f"  - {item}")
        elif args.command == "export":
            total = export_noticeboard_js(conn, as_of=args.as_of, month=args.month)
            print(f"Exported {total} total notices to data/noticeboard.js.")
        elif args.command == "list":
            q = "SELECT ref, section_id, status, expires_on, title FROM noticeboard_slips"
            if not args.all:
                q += " WHERE status = 'active'"
            q += " ORDER BY section_id, sort_order, id"
            for r in conn.execute(q):
                print(f"{r['ref']} | {r['section_id']:15s} | {r['status']:7s} | {str(r['expires_on'] or 'none'):10s} | {r['title']}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
