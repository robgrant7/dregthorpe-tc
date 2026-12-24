"""
Dregthorpe Town Council — Static RSS 2.0 Feed Builder.

Reads published articles from `news_articles` and meetings from `council_meetings`
in `db/dregthorpe.db` and writes a standards-compliant RSS 2.0 feed to `rss.xml`
at the repository root (served at https://dregthorpetowncouncil.org.uk/rss.xml).

Usage:
  python scripts/build_rss.py
  python scripts/build_rss.py --out rss.xml --limit 40
"""

from __future__ import annotations

import argparse
import datetime
import email.utils
import html
import json
import pathlib
import re
import sqlite3
from typing import Any
from xml.sax.saxutils import escape

ROOT = pathlib.Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "db" / "dregthorpe.db"
DEFAULT_OUT = ROOT / "rss.xml"
DEFAULT_SITE_URL = "https://dregthorpetowncouncil.org.uk"


def parse_pub_datetime(iso_date: str, hour: int = 7, minute: int = 0) -> datetime.datetime:
    d = datetime.date.fromisoformat(iso_date[:10])
    return datetime.datetime(d.year, d.month, d.day, hour, minute, 0, tzinfo=datetime.timezone.utc)


def slugify_ref(ref: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", ref.lower()).strip("-")


def build_article_html(row: sqlite3.Row, site_url: str) -> str:
    parts: list[str] = []
    if row["image_path"]:
        img_url = f"{site_url.rstrip('/')}/{row['image_path'].lstrip('/')}"
        alt = html.escape(row["image_caption"] or row["headline"])
        parts.append(f'<p><img src="{html.escape(img_url)}" alt="{alt}" /></p>')
    if row["standfirst"]:
        parts.append(f"<p><em>{html.escape(row['standfirst'])}</em></p>")
    try:
        paragraphs = json.loads(row["body_json"])
    except Exception:
        paragraphs = []
    for p in paragraphs:
        parts.append(f"<p>{html.escape(str(p))}</p>")
    if row["byline"]:
        parts.append(f"<p><small>{html.escape(row['byline'])}</small></p>")
    return "\n".join(parts)


def build_meeting_html(meeting: sqlite3.Row, items: list[sqlite3.Row]) -> str:
    parts: list[str] = [
        f"<p><strong>{html.escape(meeting['committee'])}</strong> &middot; "
        f"{html.escape(meeting['venue'])} ({html.escape(meeting['time_range'] or '')})</p>"
    ]
    if items:
        li_html: list[str] = []
        for it in items:
            outcome = f" <em>({html.escape(it['outcome'])})</em>" if it["outcome"] else ""
            res = f" &mdash; {html.escape(it['resolution'])}" if it["resolution"] else ""
            li_html.append(f"<li><strong>{html.escape(it['heading'])}</strong>{outcome}{res}</li>")
        parts.append("<ul>" + "".join(li_html) + "</ul>")
    return "\n".join(parts)


def build_rss(
    conn: sqlite3.Connection | None = None,
    out_path: pathlib.Path = DEFAULT_OUT,
    site_url: str = DEFAULT_SITE_URL,
    limit: int = 40,
) -> tuple[pathlib.Path, int]:
    own_conn = conn is None
    if conn is None:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row

    site_url = site_url.rstrip("/")
    feed_url = f"{site_url}/rss.xml"
    entries: list[dict[str, Any]] = []

    try:
        # 1. Local news articles from The Dregthorpe Chronicle
        has_news = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='news_articles'"
        ).fetchone()
        if has_news:
            art_rows = conn.execute(
                """
                SELECT id, slug, section, headline, standfirst, body_json, byline,
                       published_date, image_path, image_caption
                FROM news_articles
                ORDER BY published_date DESC, id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            for r in art_rows:
                pub_dt = parse_pub_datetime(r["published_date"], hour=7, minute=0)
                entries.append(
                    {
                        "sort_key": (pub_dt, 1, int(r["id"])),
                        "title": r["headline"],
                        "link": f"{site_url}/news.html#{r['slug']}",
                        "guid": f"dregthorpe-news-{r['slug']}",
                        "pub_date": email.utils.format_datetime(pub_dt),
                        "category": r["section"] or "Local News",
                        "description": build_article_html(r, site_url),
                    }
                )

        # 2. Council meeting minutes summaries
        has_minutes = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='council_meetings'"
        ).fetchone()
        if has_minutes:
            meeting_rows = conn.execute(
                """
                SELECT id, ref, committee, title, meeting_date, time_range, venue
                FROM council_meetings
                ORDER BY meeting_date DESC, id DESC
                LIMIT 12
                """
            ).fetchall()
            for m in meeting_rows:
                mitems = conn.execute(
                    """
                    SELECT heading, outcome, resolution
                    FROM minute_items
                    WHERE meeting_id = ?
                    ORDER BY sort_order ASC, id ASC
                    """,
                    (m["id"],),
                ).fetchall()
                pub_dt = parse_pub_datetime(m["meeting_date"], hour=9, minute=0)
                entries.append(
                    {
                        "sort_key": (pub_dt, 0, int(m["id"])),
                        "title": f"Council Minutes: {m['title']} ({m['ref']})",
                        "link": f"{site_url}/minutes.html#{slugify_ref(m['ref'])}",
                        "guid": f"dregthorpe-minutes-{m['ref']}",
                        "pub_date": email.utils.format_datetime(pub_dt),
                        "category": "Council Minutes",
                        "description": build_meeting_html(m, mitems),
                    }
                )
    finally:
        if own_conn:
            conn.close()

    entries.sort(key=lambda e: e["sort_key"], reverse=True)
    entries = entries[:limit]

    last_build = (
        entries[0]["pub_date"]
        if entries
        else email.utils.format_datetime(datetime.datetime.now(datetime.timezone.utc))
    )

    lines: list[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">',
        "  <channel>",
        "    <title>Dregthorpe Town Council &amp; The Dregthorpe Chronicle</title>",
        f"    <link>{escape(site_url)}/</link>",
        "    <description>Official local news, parish notices, and council minutes from Dregthorpe Town Council, North Daleshire.</description>",
        "    <language>en-gb</language>",
        f"    <lastBuildDate>{escape(last_build)}</lastBuildDate>",
        f'    <atom:link href="{escape(feed_url)}" rel="self" type="application/rss+xml" />',
    ]

    for e in entries:
        lines.extend(
            [
                "    <item>",
                f"      <title>{escape(e['title'])}</title>",
                f"      <link>{escape(e['link'])}</link>",
                f'      <guid isPermaLink="false">{escape(e["guid"])}</guid>',
                f"      <pubDate>{escape(e['pub_date'])}</pubDate>",
                f"      <category>{escape(e['category'])}</category>",
                f"      <description>{escape(e['description'])}</description>",
                "    </item>",
            ]
        )

    lines.extend(["  </channel>", "</rss>", ""])
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_path, len(entries)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build static RSS 2.0 feed (rss.xml) from db/dregthorpe.db")
    parser.add_argument("--out", default=str(DEFAULT_OUT), help="Output XML path (default: rss.xml)")
    parser.add_argument("--site-url", default=DEFAULT_SITE_URL, help="Canonical site URL")
    parser.add_argument("--limit", type=int, default=40, help="Maximum number of items in feed")
    args = parser.parse_args()
    out_path, count = build_rss(out_path=pathlib.Path(args.out), site_url=args.site_url, limit=args.limit)
    print(f"Exported {count} item(s) to {out_path.name}.")


if __name__ == "__main__":
    main()
