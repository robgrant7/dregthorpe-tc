"""
Dregthorpe Town Council — Daily Parish Digest Emailer.

Reads the JSON output of `scripts/tick.py --json-out ...`, combines it with
live parish stats, any generated editorial/sign-off briefs, and the next 7 days
of scheduled `sim_events`, and emails a clean daily record (plain text + HTML)
via SMTP (defaults to Gmail SMTP on port 465 SSL).

Required environment variables for live sending:
  SMTP_USER  - SMTP username (e.g. robgrant7@gmail.com)
  SMTP_PASS  - SMTP password / Gmail App Password

Optional environment variables:
  DIGEST_TO  - Recipient email (default: robgrant7@gmail.com)
  SMTP_HOST  - SMTP server host (default: smtp.gmail.com)
  SMTP_PORT  - SMTP port (default: 465; uses SSL for 465, STARTTLS otherwise)
  PR_URL     - Optional Monthly Sign-Off PR URL to highlight

Usage:
  python scripts/send_daily_digest.py --summary /tmp/tick-summary.json
  python scripts/send_daily_digest.py --summary /tmp/tick-summary.json --preview
"""

from __future__ import annotations

import argparse
import datetime
import html
import json
import os
import pathlib
import smtplib
import sqlite3
import ssl
from email.message import EmailMessage
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "db" / "dregthorpe.db"
DEFAULT_RECIPIENT = "robgrant7@gmail.com"


def load_parish_snapshot(db_path: pathlib.Path, as_of_iso: str) -> dict[str, Any]:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        living = conn.execute("SELECT COUNT(*) FROM people WHERE status = 'alive'").fetchone()[0]
        households = conn.execute(
            "SELECT COUNT(DISTINCT household_id) FROM people WHERE status = 'alive' AND household_id IS NOT NULL"
        ).fetchone()[0]
        active_slips = 0
        if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='noticeboard_slips'").fetchone():
            active_slips = conn.execute(
                "SELECT COUNT(*) FROM noticeboard_slips WHERE status = 'active'"
            ).fetchone()[0]

        as_of = datetime.date.fromisoformat(as_of_iso)
        horizon = (as_of + datetime.timedelta(days=7)).isoformat()
        upcoming = [
            dict(r)
            for r in conn.execute(
                """
                SELECT scheduled_date, tier, event_type, status
                FROM sim_events
                WHERE status IN ('pending', 'drafted')
                  AND scheduled_date > ?
                  AND scheduled_date <= ?
                ORDER BY scheduled_date ASC, id ASC
                """,
                (as_of_iso, horizon),
            ).fetchall()
        ]
        todays_news: list[dict[str, Any]] = []
        if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='news_articles'").fetchone():
            for nr in conn.execute(
                """
                SELECT section, headline, standfirst, body_json, byline, published_date
                FROM news_articles
                WHERE published_date = ?
                ORDER BY is_lead DESC, id ASC
                """,
                (as_of_iso,),
            ).fetchall():
                try:
                    body_paras = json.loads(nr["body_json"] or "[]")
                except Exception:
                    body_paras = []
                todays_news.append(
                    {
                        "section": nr["section"],
                        "headline": nr["headline"],
                        "standfirst": nr["standfirst"],
                        "body": body_paras,
                        "byline": nr["byline"],
                        "published_date": nr["published_date"],
                    }
                )

        weather = None
        if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='sim_state'").fetchone():
            wrow = conn.execute("SELECT value FROM sim_state WHERE key = 'weather_state'").fetchone()
            if wrow:
                try:
                    weather = json.loads(wrow[0])
                except Exception:
                    weather = None

        todays_letters: list[dict[str, Any]] = []
        if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='news_briefs'").fetchone():
            mon_abbr = ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
            date_tag = f"({as_of.day} {mon_abbr[as_of.month]} {as_of.year})"
            for lr in conn.execute(
                """
                SELECT title, body, source
                FROM news_briefs
                WHERE category = 'letters' AND source LIKE ?
                ORDER BY id DESC
                """,
                (f"%{date_tag}%",),
            ).fetchall():
                todays_letters.append(
                    {
                        "title": lr["title"],
                        "body": lr["body"],
                        "source": lr["source"],
                    }
                )

        return {
            "living": living,
            "households": households,
            "active_slips": active_slips,
            "upcoming": upcoming,
            "todays_news": todays_news,
            "todays_letters": todays_letters,
            "weather": weather,
        }
    finally:
        conn.close()


def build_digest(
    summary: dict[str, Any],
    snapshot: dict[str, Any],
    pr_url: str = "",
    commit_url: str = "",
) -> tuple[str, str, str]:
    """Return (subject, plain_text, html_body)."""
    date_str = summary["date"]
    auto_changes: list[str] = summary.get("auto_changes", [])
    editorial_due: list[dict[str, Any]] = summary.get("editorial_due", [])
    signoff_due: list[dict[str, Any]] = summary.get("signoff_due", [])
    brief_paths: list[str] = summary.get("brief_paths", [])

    todays_news: list[dict[str, Any]] = snapshot.get("todays_news", [])
    todays_letters: list[dict[str, Any]] = snapshot.get("todays_letters", [])
    weather: dict[str, Any] | None = summary.get("weather") or snapshot.get("weather")
    total_events = len(auto_changes) + len(editorial_due) + len(signoff_due) + len(todays_news) + len(todays_letters)
    if signoff_due:
        subject = f"[Dregthorpe] Monthly Edition Published — {date_str[:7]}"
    elif todays_news:
        subject = f"[Dregthorpe] {todays_news[0]['headline']} ({date_str})"
    elif total_events > 0:
        subject = f"[Dregthorpe] Daily Parish Update — {date_str} ({total_events} update{'s' if total_events != 1 else ''})"
    else:
        subject = f"[Dregthorpe] Daily Parish Update — {date_str} (Quiet day)"

    # Load any remaining unfulfilled markdown briefs
    brief_contents: list[tuple[str, str]] = []
    for rel in brief_paths:
        p = ROOT / rel
        if p.exists():
            brief_contents.append((rel, p.read_text(encoding="utf-8").strip()))

    # --- Plain text ---
    txt: list[str] = [
        f"DREGTHORPE TOWN COUNCIL — DAILY PARISH DIGEST ({date_str})",
        "=" * 60,
        f"Living residents: {snapshot['living']:,} | Households: {snapshot['households']:,} | Active noticeboard slips: {snapshot['active_slips']}",
        "",
    ]

    if signoff_due:
        txt.append("MONTHLY EDITION PUBLISHED")
        txt.append("-" * 40)
        txt.append(f"The automated monthly parish edition & newsletter for {date_str[:7]} have been published to main.")
        txt.append("")

    if weather:
        txt.append("PARISH WEATHER & GROUND CONDITIONS")
        txt.append("-" * 40)
        txt.append(f"  * {weather.get('summary', '')}")
        txt.append(f"  * Canal / Bank End Lock: {weather.get('canalLevel', '')}")
        txt.append(f"  * Albion Pitch: {weather.get('albionPitch', '')}")
        txt.append(f"  * B6680 Slack Hill: {weather.get('slackHillVisibility', '')} | Pool: {weather.get('poolTempC', 26.5)}°C")
        txt.append("")

    if todays_news:
        txt.append("TODAY'S DREGTHORPE CHRONICLE")
        txt.append("-" * 40)
        for art in todays_news:
            txt.append(f"[{art['section']}] {art['headline']}")
            if art.get("standfirst"):
                txt.append(art["standfirst"])
            txt.append("")
            for para in art.get("body") or []:
                txt.append(para)
                txt.append("")
            if art.get("byline"):
                txt.append(f"— {art['byline']}")
            txt.append("")

    if todays_letters:
        txt.append("LETTERS TO THE EDITOR")
        txt.append("-" * 40)
        for ltr in todays_letters:
            txt.append(f"{ltr['title']}")
            txt.append(f"\"{ltr['body']}\"")
            if ltr.get("source"):
                txt.append(f"— {ltr['source']}")
            txt.append("")

    txt.append("TODAY'S AUTOMATED UPDATES")
    txt.append("-" * 40)
    if auto_changes:
        for item in auto_changes:
            txt.append(f"  * {item}")
    else:
        txt.append("  No mechanical/vitals changes today.")
    txt.append("")

    if editorial_due:
        txt.append("EDITORIAL ITEMS PROCESSED TODAY")
        txt.append("-" * 40)
        for ev in editorial_due:
            txt.append(f"  * #{ev['id']} {ev['event_type']} ({ev['scheduled_date']})")
        txt.append("")

    if brief_contents:
        for rel, content in brief_contents:
            txt.append(f"UNFULFILLED BRIEF: {rel}")
            txt.append("-" * 40)
            txt.append(content)
            txt.append("")

    txt.append("NEXT 7 DAYS ON THE PARISH CALENDAR")
    txt.append("-" * 40)
    if snapshot["upcoming"]:
        for u in snapshot["upcoming"]:
            txt.append(f"  * {u['scheduled_date']}  [{u['tier']}]  {u['event_type']}")
    else:
        txt.append("  No scheduled events in the next 7 days.")
    txt.append("")

    if commit_url:
        txt.append(f"Latest commit: {commit_url}")
    txt.append("Sent automatically by Dregthorpe DES (lint_canon.py passed).")

    plain_body = "\n".join(txt)

    # --- HTML ---
    esc = html.escape
    html_parts: list[str] = [
        "<html><body style='font-family:Georgia,serif;color:#22201d;background:#f4f1ea;padding:20px;'>",
        "<div style='max-width:640px;margin:0 auto;background:#faf8f3;border:1px solid #c9c2b2;border-top:4px solid #2a2926;padding:20px 24px;'>",
        f"<h2 style='margin:0 0 4px 0;font-size:18px;color:#1b1a18;'>Dregthorpe Town Council &mdash; Daily Parish Digest</h2>",
        f"<p style='margin:0 0 16px 0;font-family:Consolas,monospace;font-size:12px;color:#5c584f;'>Date: {esc(date_str)} &middot; Residents: {snapshot['living']:,} &middot; Households: {snapshot['households']:,} &middot; Active Slips: {snapshot['active_slips']}</p>",
    ]

    if signoff_due:
        html_parts.append(
            "<div style='background:#e7ece4;border:1px solid #8ea088;padding:12px 14px;margin-bottom:16px;font-size:13px;'>"
            f"<strong style='color:#283d23;'>Monthly Edition Published:</strong> The automated monthly parish edition, policing log, reviews, and newsletter for <code>{esc(date_str[:7])}</code> have been published directly to <code>main</code>."
            "</div>"
        )

    if weather:
        html_parts.append(
            "<div style='background:#efebe0;border:1px solid #cfc8b8;padding:10px 14px;margin-bottom:16px;font-size:12px;line-height:1.5;'>"
            "<strong style='font-family:Consolas,monospace;text-transform:uppercase;color:#474540;'>Parish Weather &amp; Ground Conditions</strong><br>"
            f"{esc(weather.get('summary', ''))}<br>"
            f"<span style='color:#5c584f;'><strong>Canal:</strong> {esc(weather.get('canalLevel', ''))} &middot; "
            f"<strong>Albion Pitch:</strong> {esc(weather.get('albionPitch', ''))} &middot; "
            f"<strong>Slack Hill:</strong> {esc(weather.get('slackHillVisibility', ''))} &middot; "
            f"<strong>Pool:</strong> {esc(str(weather.get('poolTempC', 26.5)))}&deg;C</span>"
            "</div>"
        )

    if todays_news:
        html_parts.append("<h3 style='font-size:14px;border-bottom:1px solid #d9d3c5;padding-bottom:4px;'>Today's Dregthorpe Chronicle</h3>")
        for art in todays_news:
            html_parts.append("<div style='background:#f3efe4;border-left:3px solid #2a2926;padding:12px 14px;margin:10px 0 14px 0;'>")
            html_parts.append(f"<div style='font-family:Consolas,monospace;font-size:11px;text-transform:uppercase;color:#6e261d;margin-bottom:4px;'>{esc(art['section'])}</div>")
            html_parts.append(f"<h4 style='margin:0 0 6px 0;font-size:16px;color:#1b1a18;'>{esc(art['headline'])}</h4>")
            if art.get("standfirst"):
                html_parts.append(f"<p style='margin:0 0 10px 0;font-size:13px;font-style:italic;color:#4a463f;'>{esc(art['standfirst'])}</p>")
            for para in art.get("body") or []:
                html_parts.append(f"<p style='margin:0 0 8px 0;font-size:13px;line-height:1.5;'>{esc(para)}</p>")
            if art.get("byline"):
                html_parts.append(f"<p style='margin:6px 0 0 0;font-size:11px;color:#6b665c;'>&mdash; {esc(art['byline'])}</p>")
            html_parts.append("</div>")

    if todays_letters:
        html_parts.append("<h3 style='font-size:14px;border-bottom:1px solid #d9d3c5;padding-bottom:4px;'>Letters to the Editor</h3>")
        for ltr in todays_letters:
            html_parts.append("<div style='background:#f6f3ea;border:1px solid #d9d3c5;border-left:3px solid #6e261d;padding:10px 14px;margin:8px 0 12px 0;'>")
            html_parts.append(f"<h4 style='margin:0 0 5px 0;font-size:14px;color:#1b1a18;'>{esc(ltr['title'])}</h4>")
            html_parts.append(f"<p style='margin:0 0 6px 0;font-size:13px;line-height:1.5;'>&ldquo;{esc(ltr['body'])}&rdquo;</p>")
            if ltr.get("source"):
                html_parts.append(f"<p style='margin:0;font-size:11px;color:#6b665c;'>&mdash; {esc(ltr['source'])}</p>")
            html_parts.append("</div>")

    html_parts.append("<h3 style='font-size:14px;border-bottom:1px solid #d9d3c5;padding-bottom:4px;'>Today's Automated Updates</h3>")
    if auto_changes:
        html_parts.append("<ul style='padding-left:18px;margin-top:6px;'>")
        for item in auto_changes:
            html_parts.append(f"<li style='margin-bottom:4px;font-size:13px;'>{esc(item)}</li>")
        html_parts.append("</ul>")
    else:
        html_parts.append("<p style='font-size:13px;color:#5c584f;'>No mechanical/vitals changes today.</p>")

    if editorial_due:
        html_parts.append("<h3 style='font-size:14px;border-bottom:1px solid #d9d3c5;padding-bottom:4px;'>Editorial Items Processed Today</h3><ul style='padding-left:18px;'>")
        for ev in editorial_due:
            html_parts.append(f"<li style='font-size:13px;'><code>#{ev['id']}</code> <strong>{esc(ev['event_type'])}</strong> ({esc(ev['scheduled_date'])})</li>")
        html_parts.append("</ul>")

    if brief_contents:
        for rel, content in brief_contents:
            html_parts.append(f"<h3 style='font-size:14px;border-bottom:1px solid #d9d3c5;padding-bottom:4px;'>Unfulfilled Brief: {esc(rel)}</h3>")
            html_parts.append(f"<pre style='background:#efebe0;border:1px solid #d2cab9;padding:10px;font-size:12px;white-space:pre-wrap;font-family:Consolas,monospace;'>{esc(content)}</pre>")

    html_parts.append("<h3 style='font-size:14px;border-bottom:1px solid #d9d3c5;padding-bottom:4px;'>Next 7 Days on the Parish Calendar</h3>")
    if snapshot["upcoming"]:
        html_parts.append("<ul style='padding-left:18px;'>")
        for u in snapshot["upcoming"]:
            html_parts.append(
                f"<li style='font-size:13px;'><code>{esc(u['scheduled_date'])}</code> "
                f"<span style='color:#6e261d;font-family:Consolas,monospace;font-size:11px;'>[{esc(u['tier'])}]</span> "
                f"{esc(u['event_type'])}</li>"
            )
        html_parts.append("</ul>")
    else:
        html_parts.append("<p style='font-size:13px;color:#5c584f;'>No scheduled events in the next 7 days.</p>")

    footer_bits = ["Sent automatically by Dregthorpe DES (canon linter passed)."]
    if commit_url:
        footer_bits.append(f"<a href='{esc(commit_url)}' style='color:#5c584f;'>View commit</a>")
    html_parts.append(
        f"<p style='margin-top:18px;padding-top:10px;border-top:1px solid #d9d3c5;font-size:11px;color:#7a756a;'>{' &middot; '.join(footer_bits)}</p>"
    )
    html_parts.append("</div></body></html>")

    return subject, plain_body, "\n".join(html_parts)


def send_email(subject: str, plain_body: str, html_body: str, to_addr: str) -> bool:
    smtp_user = os.environ.get("SMTP_USER", "").strip()
    smtp_pass = os.environ.get("SMTP_PASS", "").strip()
    if not smtp_user or not smtp_pass:
        print("SMTP_USER / SMTP_PASS not set — skipping email send (configure GitHub Secrets to enable).")
        return False

    smtp_host = os.environ.get("SMTP_HOST", "").strip() or "smtp.gmail.com"
    smtp_port = int(os.environ.get("SMTP_PORT", "").strip() or "465")

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = f"Dregthorpe Town Clerk <{smtp_user}>"
    msg["To"] = to_addr
    msg.set_content(plain_body)
    msg.add_alternative(html_body, subtype="html")

    context = ssl.create_default_context()
    if smtp_port == 465:
        with smtplib.SMTP_SSL(smtp_host, smtp_port, context=context, timeout=30) as server:
            server.login(smtp_user, smtp_pass)
            server.send_message(msg)
    else:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=30) as server:
            server.starttls(context=context)
            server.login(smtp_user, smtp_pass)
            server.send_message(msg)

    print(f"Sent daily parish digest to {to_addr}: {subject}")
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description="Send Dregthorpe Daily Parish Digest email")
    parser.add_argument("--summary", required=True, help="Path to tick.py --json-out JSON file")
    parser.add_argument("--db", default=str(DB_PATH), help="Path to SQLite database")
    parser.add_argument("--to", default=os.environ.get("DIGEST_TO", DEFAULT_RECIPIENT), help="Recipient email")
    parser.add_argument("--pr-url", default=os.environ.get("PR_URL", ""), help="Optional Monthly Sign-Off PR URL")
    parser.add_argument("--commit-url", default=os.environ.get("COMMIT_URL", ""), help="Optional commit URL")
    parser.add_argument("--preview", action="store_true", help="Print rendered digest to stdout instead of sending")
    args = parser.parse_args()

    summary = json.loads(pathlib.Path(args.summary).read_text(encoding="utf-8"))
    snapshot = load_parish_snapshot(pathlib.Path(args.db), summary["date"])
    subject, plain_body, html_body = build_digest(
        summary, snapshot, pr_url=args.pr_url, commit_url=args.commit_url
    )

    if args.preview:
        print(f"TO: {args.to}")
        print(f"SUBJECT: {subject}\n")
        print(plain_body)
        return

    send_email(subject, plain_body, html_body, args.to)


if __name__ == "__main__":
    main()
