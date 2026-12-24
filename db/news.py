"""
Dregthorpe Town Council — SQLite Local News Manager & Static Exporter.

Stores local news articles, weather forecasts, sport results (Dregthorpe Albion FC,
Dregthorpe Cricket Club, darts, bowls), and policing/travel/letters briefs in
db/dregthorpe.db (linked to people) and exports data/news.js for news.html.

Usage examples:
  python db/news.py init
  python db/news.py list
  python db/news.py import-json path/to/edition.json
  python db/news.py export
"""

from __future__ import annotations

import argparse
import datetime
import json
import pathlib
import sqlite3
import sys
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "db" / "dregthorpe.db"
SCHEMA_PATH = ROOT / "db" / "schema.sql"
EXPORT_PATH = ROOT / "data" / "news.js"


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def ensure_tables(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    conn.execute("PRAGMA foreign_keys = ON")


def find_person_id(conn: sqlite3.Connection, full_name: str | None) -> int | None:
    if not full_name:
        return None
    parts = full_name.strip().split()
    if len(parts) < 2:
        return None
    row = conn.execute(
        "SELECT id FROM people WHERE lower(first_name) = lower(?) AND lower(last_name) = lower(?) LIMIT 1",
        (parts[0], parts[-1]),
    ).fetchone()
    return int(row["id"]) if row else None


def format_uk_date(iso_date: str) -> str:
    d = datetime.date.fromisoformat(iso_date)
    return f"{d.day} {d.strftime('%B %Y')}"


def format_month_label(month_key: str) -> str:
    d = datetime.date.fromisoformat(f"{month_key}-01")
    return d.strftime("%B %Y")


def export_js(conn: sqlite3.Connection) -> int:
    month_rows = conn.execute(
        """
        SELECT edition_month FROM news_articles
        UNION
        SELECT edition_month FROM news_weather
        UNION
        SELECT edition_month FROM news_sport_results
        UNION
        SELECT edition_month FROM news_briefs
        ORDER BY edition_month DESC
        """
    ).fetchall()

    editions: list[dict[str, Any]] = []
    for mr in month_rows:
        mkey = mr["edition_month"]

        art_rows = conn.execute(
            """
            SELECT * FROM news_articles
            WHERE edition_month = ?
            ORDER BY is_lead DESC, published_date DESC, id ASC
            """,
            (mkey,),
        ).fetchall()
        articles = [
            {
                "slug": r["slug"],
                "section": r["section"],
                "headline": r["headline"],
                "standfirst": r["standfirst"],
                "body": json.loads(r["body_json"]),
                "byline": r["byline"],
                "date": format_uk_date(r["published_date"]),
                "isoDate": r["published_date"],
                "image": r["image_path"],
                "imageCaption": r["image_caption"],
                "isLead": bool(r["is_lead"]),
            }
            for r in art_rows
        ]

        w_row = conn.execute(
            "SELECT * FROM news_weather WHERE edition_month = ?", (mkey,)
        ).fetchone()
        weather = None
        if w_row:
            weather = {
                "issuedDate": format_uk_date(w_row["issued_date"]),
                "isoIssuedDate": w_row["issued_date"],
                "summary": w_row["summary"],
                "outlook": json.loads(w_row["outlook_json"]),
                "notes": w_row["notes"],
            }

        sp_rows = conn.execute(
            """
            SELECT * FROM news_sport_results
            WHERE edition_month = ?
            ORDER BY match_date DESC, id ASC
            """,
            (mkey,),
        ).fetchall()
        sport_results = [
            {
                "sport": r["sport"],
                "team": r["team"],
                "competition": r["competition"],
                "date": format_uk_date(r["match_date"]),
                "isoDate": r["match_date"],
                "fixture": r["fixture"],
                "resultNote": r["result_note"],
                "nextFixture": r["next_fixture"],
            }
            for r in sp_rows
        ]

        br_rows = conn.execute(
            """
            SELECT * FROM news_briefs
            WHERE edition_month = ?
            ORDER BY id DESC
            """,
            (mkey,),
        ).fetchall()
        briefs = [
            {
                "category": r["category"],
                "title": r["title"],
                "body": r["body"],
                "source": r["source"],
            }
            for r in br_rows
        ]

        editions.append(
            {
                "monthKey": mkey,
                "monthLabel": format_month_label(mkey),
                "articles": articles,
                "weather": weather,
                "sportResults": sport_results,
                "briefs": briefs,
            }
        )

    header = (
        "/*\n"
        " * DREGTHORPE TOWN COUNCIL — LOCAL NEWS, WEATHER & SPORT DATA\n"
        " *\n"
        " * GENERATED FROM db/dregthorpe.db via `python db/news.py export`.\n"
        " * To add or update an edition, run:\n"
        " *   python db/news.py import-json <edition.json>\n"
        " */\n\n"
    )
    js_body = "window.DREGTHORPE_NEWS = " + json.dumps(editions, indent=2, ensure_ascii=False) + ";\n"
    EXPORT_PATH.write_text(header + js_body, encoding="utf-8")
    try:
        sys.path.insert(0, str(ROOT / "scripts"))
        import build_rss  # type: ignore

        build_rss.build_rss(conn=conn)
    except Exception:
        pass
    return len(editions)


def cmd_init(_args: argparse.Namespace) -> None:
    conn = get_conn()
    ensure_tables(conn)
    conn.commit()
    conn.close()
    print("News tables initialized in db/dregthorpe.db.")


def cmd_import_json(args: argparse.Namespace) -> None:
    src = pathlib.Path(args.file)
    data = json.loads(src.read_text(encoding="utf-8"))
    editions = data if isinstance(data, list) else [data]

    conn = get_conn()
    ensure_tables(conn)

    for ed in editions:
        mkey = ed["edition_month"]
        # Replace existing edition data cleanly for idempotent updates
        conn.execute("DELETE FROM news_articles WHERE edition_month = ?", (mkey,))
        conn.execute("DELETE FROM news_weather WHERE edition_month = ?", (mkey,))
        conn.execute("DELETE FROM news_sport_results WHERE edition_month = ?", (mkey,))
        conn.execute("DELETE FROM news_briefs WHERE edition_month = ?", (mkey,))

        for a in ed.get("articles", []):
            author_id = find_person_id(conn, a.get("author_name"))
            conn.execute(
                """
                INSERT INTO news_articles (
                    slug, section, headline, standfirst, body_json,
                    author_person_id, byline, published_date, edition_month,
                    image_path, image_caption, is_lead
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    a["slug"],
                    a["section"],
                    a["headline"],
                    a["standfirst"],
                    json.dumps(a["body"], ensure_ascii=False),
                    author_id,
                    a["byline"],
                    a["published_date"],
                    mkey,
                    a.get("image_path"),
                    a.get("image_caption"),
                    1 if a.get("is_lead") else 0,
                ),
            )

        w = ed.get("weather")
        if w:
            conn.execute(
                """
                INSERT INTO news_weather (edition_month, issued_date, summary, outlook_json, notes)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    mkey,
                    w["issued_date"],
                    w["summary"],
                    json.dumps(w["outlook"], ensure_ascii=False),
                    w.get("notes"),
                ),
            )

        for sp in ed.get("sport_results", []):
            conn.execute(
                """
                INSERT INTO news_sport_results (
                    edition_month, sport, team, competition, match_date,
                    fixture, result_note, next_fixture
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    mkey,
                    sp["sport"],
                    sp["team"],
                    sp["competition"],
                    sp["match_date"],
                    sp["fixture"],
                    sp.get("result_note"),
                    sp.get("next_fixture"),
                ),
            )

        for br in ed.get("briefs", []):
            conn.execute(
                """
                INSERT INTO news_briefs (edition_month, category, title, body, source)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    mkey,
                    br["category"],
                    br["title"],
                    br["body"],
                    br.get("source"),
                ),
            )

    conn.commit()
    total = export_js(conn)
    conn.close()
    print(f"Imported {len(editions)} edition(s) from {src} and exported {total} total to data/news.js.")


def cmd_list(_args: argparse.Namespace) -> None:
    conn = get_conn()
    ensure_tables(conn)
    rows = conn.execute(
        """
        SELECT m.edition_month,
               (SELECT COUNT(*) FROM news_articles a WHERE a.edition_month = m.edition_month) AS articles,
               (SELECT COUNT(*) FROM news_sport_results s WHERE s.edition_month = m.edition_month) AS sport,
               (SELECT COUNT(*) FROM news_briefs b WHERE b.edition_month = m.edition_month) AS briefs,
               (SELECT COUNT(*) FROM news_weather w WHERE w.edition_month = m.edition_month) AS weather
        FROM (
            SELECT edition_month FROM news_articles
            UNION SELECT edition_month FROM news_weather
            UNION SELECT edition_month FROM news_sport_results
            UNION SELECT edition_month FROM news_briefs
        ) m
        ORDER BY m.edition_month DESC
        """
    ).fetchall()
    conn.close()
    if not rows:
        print("No news editions found.")
        return
    print(f"{'EDITION':<10} {'ARTICLES':<10} {'SPORT':<8} {'BRIEFS':<8} {'WEATHER'}")
    print("-" * 46)
    for r in rows:
        print(f"{r['edition_month']:<10} {r['articles']:<10} {r['sport']:<8} {r['briefs']:<8} {'yes' if r['weather'] else 'no'}")


def cmd_export(_args: argparse.Namespace) -> None:
    conn = get_conn()
    ensure_tables(conn)
    total = export_js(conn)
    conn.close()
    print(f"Exported {total} edition(s) from db/dregthorpe.db to data/news.js.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Manage Dregthorpe Local News in SQLite.")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init", help="Ensure news tables exist in db/dregthorpe.db")
    sub.add_parser("list", help="List all news editions in db/dregthorpe.db")
    sub.add_parser("export", help="Export news editions from SQLite to data/news.js")
    p_imp = sub.add_parser("import-json", help="Import one or more monthly news editions from JSON")
    p_imp.add_argument("file", help="Path to JSON file")

    args = parser.parse_args()
    handlers = {
        "init": cmd_init,
        "list": cmd_list,
        "export": cmd_export,
        "import-json": cmd_import_json,
    }
    handlers[args.command](args)


if __name__ == "__main__":
    main()
