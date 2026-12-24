"""
Dregthorpe Town Council — SQLite Minutes Manager & Static Exporter.

Stores council meetings and agenda items in db/dregthorpe.db (linked to people)
and exports data/minutes.js for minutes.html.

Usage examples:
  python db/minutes.py init
  python db/minutes.py list
  python db/minutes.py add-meeting --ref DTC/26/12 --committee full-council \
      --title "Ordinary Meeting of Dregthorpe Town Council" --date 2026-12-17 \
      --time "19:00 – 21:00"
  python db/minutes.py add-item --meeting DTC/26/12 \
      --heading "Winter Grit Bins" --body "..." --outcome RESOLVED \
      --resolution "Two bins refilled on Colliery Road." --votes 8,3,1
  python db/minutes.py approve --ref DTC/26/11
  python db/minutes.py export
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

ROOT = pathlib.Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "db" / "dregthorpe.db"
SCHEMA_PATH = ROOT / "db" / "schema.sql"
EXPORT_PATH = ROOT / "data" / "minutes.js"

COMMITTEE_DEFAULTS: dict[str, dict[str, str]] = {
    "full-council": {
        "committee": "Full Council",
        "venue": "Council Chamber, Dregthorpe Town Hall",
        "chair_name": "Barry Hepworth",
        "chair_label": "Cllr. Barry Hepworth (Leader of the Council)",
    },
    "licensing": {
        "committee": "Licensing Committee",
        "venue": "Committee Room B, Dregthorpe Town Hall",
        "chair_name": "Brenda Gaskell",
        "chair_label": "Cllr. Brenda Gaskell (Chair of Licensing)",
    },
    "planning-highways": {
        "committee": "Planning & Highways",
        "venue": "Council Chamber, Dregthorpe Town Hall",
        "chair_name": "Barry Hepworth",
        "chair_label": "Cllr. Barry Hepworth (Chair, Planning & Regeneration)",
    },
    "environment": {
        "committee": "Environment & Amenities",
        "venue": "St. Jude's Parochial Hall (note: no pram access)",
        "chair_name": "Maureen Baines",
        "chair_label": "Cllr. Maureen Baines (Chair)",
    },
    "children-safeguarding": {
        "committee": "Children & Safeguarding",
        "venue": "Town Hall Annexe (Room 2)",
        "chair_name": "Sandra Pilling",
        "chair_label": "Cllr. Sandra Pilling (Chair)",
    },
}


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def ensure_tables(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    conn.execute("PRAGMA foreign_keys = ON")


def find_person_id(conn: sqlite3.Connection, full_name: str) -> int | None:
    parts = full_name.strip().split()
    if len(parts) < 2:
        return None
    row = conn.execute(
        "SELECT id FROM people WHERE lower(first_name) = lower(?) AND lower(last_name) = lower(?) LIMIT 1",
        (parts[0], parts[-1]),
    ).fetchone()
    return int(row["id"]) if row else None


def find_chair_id_from_label(conn: sqlite3.Connection, chair_label: str) -> int | None:
    cleaned = re.sub(r"^Cllr\.\s*", "", chair_label).split("(")[0].strip()
    return find_person_id(conn, cleaned)


def format_uk_date(iso_date: str) -> str:
    d = datetime.date.fromisoformat(iso_date)
    return f"{d.day} {d.strftime('%B %Y')}"


def format_month_label(iso_date: str) -> str:
    d = datetime.date.fromisoformat(iso_date)
    return d.strftime("%B %Y")


def status_display(status: str) -> str:
    return "Approved" if status == "approved" else "Draft — Pending Confirmation"


def export_js(conn: sqlite3.Connection) -> int:
    meetings = conn.execute(
        """
        SELECT * FROM council_meetings
        ORDER BY meeting_date DESC, id DESC
        """
    ).fetchall()

    payload: list[dict[str, Any]] = []
    for m in meetings:
        items_rows = conn.execute(
            """
            SELECT * FROM minute_items
            WHERE meeting_id = ?
            ORDER BY sort_order ASC, id ASC
            """,
            (m["id"],),
        ).fetchall()

        items: list[dict[str, Any]] = []
        for it in items_rows:
            entry: dict[str, Any] = {
                "number": it["item_number"],
                "heading": it["heading"],
                "body": it["body"],
                "outcome": it["outcome"],
                "resolution": it["resolution"],
            }
            if it["votes_for"] is not None:
                entry["vote"] = {
                    "for": it["votes_for"],
                    "against": it["votes_against"] or 0,
                    "abstain": it["votes_abstain"] or 0,
                }
            items.append(entry)

        payload.append(
            {
                "ref": m["ref"],
                "committeeId": m["committee_id"],
                "committee": m["committee"],
                "title": m["title"],
                "date": format_uk_date(m["meeting_date"]),
                "isoDate": m["meeting_date"],
                "monthKey": m["meeting_date"][:7],
                "monthLabel": format_month_label(m["meeting_date"]),
                "time": m["time_range"],
                "venue": m["venue"],
                "status": status_display(m["status"]),
                "chair": m["chair_label"],
                "clerk": m["clerk_label"],
                "present": json.loads(m["present_json"]),
                "apologies": json.loads(m["apologies_json"]),
                "inAttendance": json.loads(m["in_attendance_json"]),
                "items": items,
                "nextMeeting": m["next_meeting"] or "To be confirmed by the Town Clerk.",
            }
        )

    header = (
        "/*\n"
        " * DREGTHORPE TOWN COUNCIL — OFFICIAL MEETING MINUTES DATA\n"
        " *\n"
        " * GENERATED FROM db/dregthorpe.db via `python db/minutes.py export`.\n"
        " * To add or update minutes, use:\n"
        " *   python db/minutes.py add-meeting ...\n"
        " *   python db/minutes.py add-item ...\n"
        " *   python db/minutes.py approve --ref <REF>\n"
        " */\n\n"
    )
    js_body = "window.DREGTHORPE_MINUTES = " + json.dumps(payload, indent=2, ensure_ascii=False) + ";\n"
    EXPORT_PATH.write_text(header + js_body, encoding="utf-8")
    try:
        sys.path.insert(0, str(ROOT / "scripts"))
        import build_rss  # type: ignore

        build_rss.build_rss(conn=conn)
    except Exception:
        pass
    return len(payload)


def cmd_init(_args: argparse.Namespace) -> None:
    conn = get_conn()
    ensure_tables(conn)

    existing = conn.execute("SELECT COUNT(*) FROM council_meetings").fetchone()[0]
    if existing > 0:
        print(f"council_meetings already has {existing} meeting(s). Skipping import.")
        conn.close()
        return

    if not EXPORT_PATH.exists():
        print("Tables created (no existing data/minutes.js found to import).")
        conn.close()
        return

    # Load existing data/minutes.js via node for 100% accurate JS parsing
    proc = subprocess.run(
        ["node", "-e", "global.window={}; require('./data/minutes.js'); console.log(JSON.stringify(window.DREGTHORPE_MINUTES));"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    meetings = json.loads(proc.stdout)
    clerk_id = find_person_id(conn, "Philip Bramhall")

    for m in meetings:
        chair_id = find_chair_id_from_label(conn, m["chair"])
        st = "draft" if "draft" in m.get("status", "").lower() else "approved"
        cur = conn.execute(
            """
            INSERT INTO council_meetings (
                ref, committee_id, committee, title, meeting_date, time_range, venue,
                status, chair_person_id, chair_label, clerk_person_id, clerk_label,
                present_json, apologies_json, in_attendance_json, next_meeting
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                m["ref"],
                m["committeeId"],
                m["committee"],
                m["title"],
                m["isoDate"],
                m["time"],
                m["venue"],
                st,
                chair_id,
                m["chair"],
                clerk_id,
                m.get("clerk", "P. Bramhall (Town Clerk)"),
                json.dumps(m.get("present", []), ensure_ascii=False),
                json.dumps(m.get("apologies", []), ensure_ascii=False),
                json.dumps(m.get("inAttendance", []), ensure_ascii=False),
                m.get("nextMeeting"),
            ),
        )
        meeting_id = cur.lastrowid

        for idx, it in enumerate(m.get("items", []), start=1):
            vote = it.get("vote") or {}
            conn.execute(
                """
                INSERT INTO minute_items (
                    meeting_id, sort_order, item_number, heading, body, outcome, resolution,
                    votes_for, votes_against, votes_abstain
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    meeting_id,
                    idx,
                    it["number"],
                    it["heading"],
                    it["body"],
                    it["outcome"],
                    it["resolution"],
                    vote.get("for"),
                    vote.get("against"),
                    vote.get("abstain"),
                ),
            )

    conn.commit()
    exported = export_js(conn)
    conn.close()
    print(f"Initialized minutes tables, imported {len(meetings)} meetings, and exported {exported} to data/minutes.js.")


def cmd_list(_args: argparse.Namespace) -> None:
    conn = get_conn()
    ensure_tables(conn)
    rows = conn.execute(
        """
        SELECT m.ref, m.meeting_date, m.committee, m.status, m.title,
               COUNT(i.id) AS item_count
        FROM council_meetings m
        LEFT JOIN minute_items i ON i.meeting_id = m.id
        GROUP BY m.id
        ORDER BY m.meeting_date DESC, m.id DESC
        """
    ).fetchall()
    conn.close()
    if not rows:
        print("No council meetings found.")
        return
    print(f"{'REF':<12} {'DATE':<12} {'STATUS':<10} {'ITEMS':<6} {'COMMITTEE':<24} TITLE")
    print("-" * 96)
    for r in rows:
        print(f"{r['ref']:<12} {r['meeting_date']:<12} {r['status']:<10} {r['item_count']:<6} {r['committee']:<24} {r['title']}")


def cmd_add_meeting(args: argparse.Namespace) -> None:
    conn = get_conn()
    ensure_tables(conn)

    defaults = COMMITTEE_DEFAULTS.get(args.committee, {})
    committee_name = args.committee_name or defaults.get("committee", args.committee.replace("-", " ").title())
    venue = args.venue or defaults.get("venue", "Council Chamber, Dregthorpe Town Hall")
    chair_label = args.chair or defaults.get("chair_label", "Cllr. Barry Hepworth (Leader of the Council)")
    chair_id = find_chair_id_from_label(conn, chair_label)
    clerk_id = find_person_id(conn, "Philip Bramhall")

    if args.present:
        present = [x.strip() for x in args.present.split(";") if x.strip()]
    elif args.committee == "full-council":
        # Auto-populate all 12 councillors from people table
        c_rows = conn.execute(
            """
            SELECT first_name, last_name FROM people
            WHERE notoriety_score >= 81 AND civic_role IS NOT NULL
            ORDER BY last_name ASC
            """
        ).fetchall()
        present = [f"Cllr. {r['first_name'][0]}. {r['last_name']}" for r in c_rows]
    else:
        present = [chair_label.split("(")[0].strip() + " (Chair)"]

    apologies = [x.strip() for x in args.apologies.split(";") if x.strip()] if args.apologies else ["None received."]
    in_attendance = (
        [x.strip() for x in args.in_attendance.split(";") if x.strip()]
        if args.in_attendance
        else ["P. Bramhall (Town Clerk)"]
    )

    conn.execute(
        """
        INSERT INTO council_meetings (
            ref, committee_id, committee, title, meeting_date, time_range, venue,
            status, chair_person_id, chair_label, clerk_person_id, clerk_label,
            present_json, apologies_json, in_attendance_json, next_meeting
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            args.ref,
            args.committee,
            committee_name,
            args.title,
            args.date,
            args.time,
            venue,
            args.status,
            chair_id,
            chair_label,
            clerk_id,
            args.clerk,
            json.dumps(present, ensure_ascii=False),
            json.dumps(apologies, ensure_ascii=False),
            json.dumps(in_attendance, ensure_ascii=False),
            args.next_meeting,
        ),
    )
    conn.commit()
    exported = export_js(conn)
    conn.close()
    print(f"Added meeting {args.ref} ({args.date}) and exported {exported} meetings to data/minutes.js.")


def cmd_add_item(args: argparse.Namespace) -> None:
    conn = get_conn()
    ensure_tables(conn)

    meeting = conn.execute("SELECT id, ref FROM council_meetings WHERE ref = ?", (args.meeting,)).fetchone()
    if not meeting:
        conn.close()
        sys.exit(f"Error: meeting ref '{args.meeting}' not found.")

    next_order = conn.execute(
        "SELECT COALESCE(MAX(sort_order), 0) + 1 FROM minute_items WHERE meeting_id = ?",
        (meeting["id"],),
    ).fetchone()[0]

    if args.number:
        item_num = args.number
    else:
        prefix = meeting["ref"].split("/", 1)[1] if meeting["ref"].startswith("DTC/") else meeting["ref"]
        item_num = f"{prefix}.{next_order}"

    v_for = v_against = v_abstain = None
    if args.votes:
        parts = [int(x.strip()) for x in args.votes.split(",")]
        if len(parts) != 3:
            conn.close()
            sys.exit("Error: --votes must be 'for,against,abstain' (e.g. 7,4,1).")
        v_for, v_against, v_abstain = parts

    conn.execute(
        """
        INSERT INTO minute_items (
            meeting_id, sort_order, item_number, heading, body, outcome, resolution,
            votes_for, votes_against, votes_abstain
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            meeting["id"],
            next_order,
            item_num,
            args.heading,
            args.body,
            args.outcome.upper(),
            args.resolution,
            v_for,
            v_against,
            v_abstain,
        ),
    )
    conn.commit()
    exported = export_js(conn)
    conn.close()
    print(f"Added item {item_num} to {args.meeting} and exported {exported} meetings to data/minutes.js.")


def cmd_approve(args: argparse.Namespace) -> None:
    conn = get_conn()
    ensure_tables(conn)
    cur = conn.execute("UPDATE council_meetings SET status = 'approved' WHERE ref = ?", (args.ref,))
    if cur.rowcount == 0:
        conn.close()
        sys.exit(f"Error: meeting ref '{args.ref}' not found.")
    conn.commit()
    exported = export_js(conn)
    conn.close()
    print(f"Approved {args.ref} and exported {exported} meetings to data/minutes.js.")


def cmd_export(_args: argparse.Namespace) -> None:
    conn = get_conn()
    ensure_tables(conn)
    exported = export_js(conn)
    conn.close()
    print(f"Exported {exported} meetings from db/dregthorpe.db to data/minutes.js.")


def cmd_import_json(args: argparse.Namespace) -> None:
    src = pathlib.Path(args.file)
    meetings = json.loads(src.read_text(encoding="utf-8"))
    if not isinstance(meetings, list):
        sys.exit("Error: JSON file must contain a list of meeting objects.")

    conn = get_conn()
    ensure_tables(conn)
    clerk_id = find_person_id(conn, "Philip Bramhall")
    imported_months: set[str] = set()

    for m in meetings:
        ref = m["ref"]
        iso_date = m["isoDate"]
        imported_months.add(iso_date[:7])
        chair_id = find_chair_id_from_label(conn, m["chair"])
        st = "draft" if "draft" in m.get("status", "approved").lower() else "approved"

        # Replace existing meeting with the same ref if re-importing
        conn.execute("DELETE FROM council_meetings WHERE ref = ?", (ref,))
        cur = conn.execute(
            """
            INSERT INTO council_meetings (
                ref, committee_id, committee, title, meeting_date, time_range, venue,
                status, chair_person_id, chair_label, clerk_person_id, clerk_label,
                present_json, apologies_json, in_attendance_json, next_meeting
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ref,
                m["committeeId"],
                m["committee"],
                m["title"],
                iso_date,
                m["time"],
                m["venue"],
                st,
                chair_id,
                m["chair"],
                clerk_id,
                m.get("clerk", "P. Bramhall (Town Clerk)"),
                json.dumps(m.get("present", []), ensure_ascii=False),
                json.dumps(m.get("apologies", ["None received."]), ensure_ascii=False),
                json.dumps(m.get("inAttendance", ["P. Bramhall (Town Clerk)"]), ensure_ascii=False),
                m.get("nextMeeting"),
            ),
        )
        meeting_id = cur.lastrowid

        for idx, it in enumerate(m.get("items", []), start=1):
            vote = it.get("vote") or {}
            conn.execute(
                """
                INSERT INTO minute_items (
                    meeting_id, sort_order, item_number, heading, body, outcome, resolution,
                    votes_for, votes_against, votes_abstain
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    meeting_id,
                    idx,
                    it["number"],
                    it["heading"],
                    it["body"],
                    it["outcome"],
                    it["resolution"],
                    vote.get("for"),
                    vote.get("against"),
                    vote.get("abstain"),
                ),
            )

    if args.approve_prior and imported_months:
        min_month = min(imported_months)
        conn.execute(
            "UPDATE council_meetings SET status = 'approved' WHERE substr(meeting_date, 1, 7) < ? AND status = 'draft'",
            (min_month,),
        )

    conn.commit()
    exported = export_js(conn)
    conn.close()
    print(f"Imported {len(meetings)} meeting(s) from {src} and exported {exported} total to data/minutes.js.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Manage Dregthorpe Town Council minutes in SQLite.")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("init", help="Create minutes tables and import existing data/minutes.js")
    sub.add_parser("list", help="List all council meetings in the database")
    sub.add_parser("export", help="Export all minutes from SQLite to data/minutes.js")

    p_imp = sub.add_parser("import-json", help="Bulk import a JSON list of meetings (e.g. a full monthly cycle)")
    p_imp.add_argument("file", help="Path to JSON file containing meeting objects")
    p_imp.add_argument("--approve-prior", action="store_true", help="Mark draft meetings from earlier months as approved")

    p_add_m = sub.add_parser("add-meeting", help="Add a new council meeting and re-export")
    p_add_m.add_argument("--ref", required=True, help="Meeting reference, e.g. DTC/26/12")
    p_add_m.add_argument("--committee", required=True, help="Committee ID, e.g. full-council, licensing, planning-highways, environment, children-safeguarding")
    p_add_m.add_argument("--committee-name", help="Custom committee display name")
    p_add_m.add_argument("--title", required=True, help="Meeting title")
    p_add_m.add_argument("--date", required=True, help="ISO meeting date YYYY-MM-DD")
    p_add_m.add_argument("--time", default="19:00 – 21:00", help="Meeting time range")
    p_add_m.add_argument("--venue", help="Meeting venue")
    p_add_m.add_argument("--status", choices=["draft", "approved"], default="approved")
    p_add_m.add_argument("--chair", help="Chair label")
    p_add_m.add_argument("--clerk", default="P. Bramhall (Town Clerk)")
    p_add_m.add_argument("--present", help="Semicolon-separated attendee list")
    p_add_m.add_argument("--apologies", help="Semicolon-separated apologies list")
    p_add_m.add_argument("--in-attendance", help="Semicolon-separated in-attendance list")
    p_add_m.add_argument("--next-meeting", help="Next sitting note")

    p_add_i = sub.add_parser("add-item", help="Add an agenda item to an existing meeting and re-export")
    p_add_i.add_argument("--meeting", required=True, help="Parent meeting ref, e.g. DTC/26/12")
    p_add_i.add_argument("--number", help="Item number (auto-generated if omitted)")
    p_add_i.add_argument("--heading", required=True, help="Agenda item heading")
    p_add_i.add_argument("--body", required=True, help="Discussion summary")
    p_add_i.add_argument("--outcome", required=True, help="Outcome pill: RESOLVED, APPROVED, DEFERRED, REFUSED, NOTED, FELL (NO SECONDER)")
    p_add_i.add_argument("--resolution", required=True, help="Formal resolution text")
    p_add_i.add_argument("--votes", help="Optional recorded vote as for,against,abstain (e.g. 7,4,1)")

    p_app = sub.add_parser("approve", help="Mark a draft meeting as approved and re-export")
    p_app.add_argument("--ref", required=True, help="Meeting ref to approve")

    args = parser.parse_args()
    handlers = {
        "init": cmd_init,
        "list": cmd_list,
        "add-meeting": cmd_add_meeting,
        "add-item": cmd_add_item,
        "approve": cmd_approve,
        "export": cmd_export,
        "import-json": cmd_import_json,
    }
    handlers[args.command](args)


if __name__ == "__main__":
    main()
