"""
Dregthorpe Town Council — Monthly EmailOctopus Newsletter Builder.

Generates an email-client-safe HTML newsletter (with EmailOctopus merge tags)
and plain-text version directly from db/dregthorpe.db for a given edition month.

Usage:
  python scripts/build_newsletter.py --month 2026-12
  python scripts/build_newsletter.py --month 2026-12 --site-url https://dregthorpe.example.com
"""

from __future__ import annotations

import argparse
import html
import json
import pathlib
import re
import sqlite3
import subprocess

ROOT = pathlib.Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "db" / "dregthorpe.db"
OUT_DIR = ROOT / "editions"

MONTH_NAMES = [
    "", "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]


def month_label(ym: str) -> str:
    y, m = int(ym[:4]), int(ym[5:7])
    return f"{MONTH_NAMES[m]} {y}"


def esc(s: str | None) -> str:
    return html.escape(str(s or ""), quote=True)


def build_newsletter(month: str | None, site_url: str) -> tuple[pathlib.Path, pathlib.Path, str]:
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    if not month:
        row = cur.execute("SELECT MAX(edition_month) FROM news_articles").fetchone()
        if not row or not row[0]:
            raise SystemExit("No news_articles found in db/dregthorpe.db.")
        month = row[0]

    label = month_label(month)
    base = site_url.rstrip("/")

    # 1. Articles
    articles = cur.execute(
        """
        SELECT section, headline, standfirst, body_json, byline, is_lead
        FROM news_articles
        WHERE edition_month = ?
        ORDER BY is_lead DESC, published_date DESC, id ASC
        """,
        (month,),
    ).fetchall()

    # 2. Weather
    weather = cur.execute(
        "SELECT summary, notes FROM news_weather WHERE edition_month = ?",
        (month,),
    ).fetchone()

    # 3. Briefs
    briefs = cur.execute(
        "SELECT category, title, body, source FROM news_briefs WHERE edition_month = ? ORDER BY id ASC",
        (month,),
    ).fetchall()

    # 4. Latest Council Meetings (current or previous month)
    meetings = cur.execute(
        """
        SELECT id, ref, committee, title, meeting_date
        FROM council_meetings
        ORDER BY meeting_date DESC
        LIMIT 2
        """
    ).fetchall()

    meeting_summaries = []
    for mid, ref, committee, title, mdate in meetings:
        items = cur.execute(
            "SELECT heading, outcome FROM minute_items WHERE meeting_id = ? ORDER BY sort_order ASC LIMIT 3",
            (mid,),
        ).fetchall()
        meeting_summaries.append((ref, committee, title, mdate, items))

    # 5. Vitals (Births & Deaths)
    vitals = []
    has_vitals = cur.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='vital_events'"
    ).fetchone()
    if has_vitals:
        vitals = cur.execute(
            """
            SELECT event_type, notice_title, notice_body
            FROM vital_events
            WHERE event_month = ?
            ORDER BY CASE event_type WHEN 'birth' THEN 0 ELSE 1 END, event_date DESC
            """,
            (month,),
        ).fetchall()

    conn.close()

    # 6. Neighbourhood Policing summary (from data/policing.js if matching month)
    policing_html = ""
    policing_path = ROOT / "data" / "policing.js"
    if policing_path.exists():
        pdata = None
        try:
            proc = subprocess.run(
                [
                    "node",
                    "-e",
                    "global.window={}; require('./data/policing.js'); console.log(JSON.stringify(window.DREGTHORPE_POLICING));",
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=True,
            )
            pdata = json.loads(proc.stdout)
        except Exception:
            pdata = None
        if pdata and pdata.get("monthKey") == month:
            di = pdata.get("nextDropIn") or {}
            top_inc = (pdata.get("incidents") or [])[:2]
            inc_html = "".join(
                f"<p style=\"margin:0 0 8px;font-family:Arial,Helvetica,sans-serif;font-size:13px;line-height:1.5;color:#2a2926;\">"
                f"<strong>{esc(i.get('area'))} ({esc(i.get('category'))}):</strong> {esc(i.get('summary'))}</p>"
                for i in top_inc
            )
            dropin_line = (
                f"<p style=\"margin:6px 0 8px;font-family:Consolas,'Courier New',monospace;font-size:12px;color:#1d2d3d;\">"
                f"<strong>Next Drop-In:</strong> {esc(di.get('when'))} &middot; {esc(di.get('where'))}</p>"
                if di.get("when")
                else ""
            )
            policing_html = f"""
            <tr>
              <td style="padding:16px 26px;border-bottom:1px solid #d6d1c6;">
                <h3 style="margin:0 0 8px;font-family:Georgia,'Times New Roman',serif;font-size:15px;color:#1d2d3d;text-transform:uppercase;letter-spacing:0.5px;">Neighbourhood Policing Beat</h3>
                {inc_html}
                {dropin_line}
                <a href="{esc(base)}/policing.html" style="font-family:Arial,Helvetica,sans-serif;font-size:12px;font-weight:bold;color:#1d2d3d;">View full beat report &rarr;</a>
              </td>
            </tr>
            """

    # --- Build HTML (Email-safe inline table layout for EmailOctopus Custom HTML) ---
    lead_html = ""
    other_html = ""
    plain_lines = [
        f"THE DREGTHORPE CHRONICLE — {label.upper()}",
        "Monthly Parish Dispatch · Dregthorpe Town Council, North Daleshire",
        "=" * 64,
        "",
    ]

    for idx, (sec, headline, standfirst, body_json, byline, is_lead) in enumerate(articles):
        paras = json.loads(body_json) if body_json else []
        first_para = paras[0] if paras else ""
        if idx == 0:
            lead_html = f"""
            <tr>
              <td style="padding:22px 26px 18px;border-bottom:1px solid #d6d1c6;">
                <div style="font-family:Consolas,'Courier New',monospace;font-size:11px;text-transform:uppercase;letter-spacing:1.2px;color:#6e261d;font-weight:bold;margin-bottom:6px;">Lead Story &middot; {esc(sec)}</div>
                <h2 style="margin:0 0 8px;font-family:Georgia,'Times New Roman',serif;font-size:22px;line-height:1.25;color:#1b1a18;">{esc(headline)}</h2>
                <p style="margin:0 0 10px;font-family:Georgia,'Times New Roman',serif;font-style:italic;font-size:15px;line-height:1.45;color:#474540;">{esc(standfirst)}</p>
                <p style="margin:0 0 10px;font-family:Arial,Helvetica,sans-serif;font-size:14px;line-height:1.6;color:#26231f;">{esc(first_para)}</p>
                <a href="{esc(base)}/news.html" style="font-family:Arial,Helvetica,sans-serif;font-size:13px;font-weight:bold;color:#6e261d;text-decoration:underline;">Read full edition on The Dregthorpe Chronicle &rarr;</a>
              </td>
            </tr>
            """
            plain_lines.extend([f"LEAD STORY: {headline}", standfirst, first_para, ""])
        elif idx <= 4:
            other_html += f"""
            <tr>
              <td style="padding:12px 0;border-bottom:1px dotted #c9c2b2;">
                <div style="font-family:Consolas,'Courier New',monospace;font-size:10px;text-transform:uppercase;letter-spacing:1px;color:#66635c;">{esc(sec)}</div>
                <div style="font-family:Georgia,'Times New Roman',serif;font-size:16px;font-weight:bold;color:#1b1a18;margin:2px 0 4px;">{esc(headline)}</div>
                <div style="font-family:Arial,Helvetica,sans-serif;font-size:13px;line-height:1.5;color:#474540;">{esc(standfirst)}</div>
              </td>
            </tr>
            """
            plain_lines.extend([f"- {headline}: {standfirst}"])

    plain_lines.append("")

    # Council chamber summary
    minutes_rows = ""
    if meeting_summaries:
        plain_lines.append("FROM THE COUNCIL CHAMBER")
        for ref, committee, title, mdate, items in meeting_summaries:
            item_lis = "".join(
                f"<li style=\"margin-bottom:4px;\"><strong>{esc(h)}</strong> &mdash; <em>{esc(o)}</em></li>"
                for h, o in items
            )
            minutes_rows += f"""
            <div style="margin-bottom:12px;">
              <div style="font-family:Consolas,'Courier New',monospace;font-size:11px;color:#6e261d;font-weight:bold;">{esc(ref)} &middot; {esc(committee)} ({esc(mdate)})</div>
              <ul style="margin:4px 0 0;padding-left:18px;font-family:Arial,Helvetica,sans-serif;font-size:13px;line-height:1.5;color:#2a2926;">{item_lis}</ul>
            </div>
            """
            plain_lines.append(f"* {ref} ({committee}, {mdate}): " + "; ".join(f"{h} [{o}]" for h, o in items))
        plain_lines.append("")

    # Births & Deaths
    vitals_html = ""
    if vitals:
        plain_lines.append("PARISH BIRTHS & DEATHS")
        v_items = ""
        for etype, vtitle, vbody in vitals:
            v_items += f"""
            <p style="margin:0 0 10px;font-family:Arial,Helvetica,sans-serif;font-size:13px;line-height:1.5;color:#2a2926;">
              <strong>{esc(vtitle)}</strong> &mdash; {esc(vbody)}
            </p>
            """
            plain_lines.append(f"- {vtitle}: {vbody}")
        vitals_html = f"""
        <tr>
          <td style="padding:18px 26px;background-color:#f4f1ea;border-top:1px solid #d6d1c6;border-bottom:1px solid #d6d1c6;">
            <h3 style="margin:0 0 10px;font-family:Georgia,'Times New Roman',serif;font-size:16px;color:#1b1a18;text-transform:uppercase;letter-spacing:0.5px;">Parish Births &amp; Deaths</h3>
            {v_items}
            <a href="{esc(base)}/noticeboard.html#births-deaths" style="font-family:Arial,Helvetica,sans-serif;font-size:12px;font-weight:bold;color:#6e261d;">View Community Noticeboard &rarr;</a>
          </td>
        </tr>
        """
        plain_lines.append("")

    # Weather & Travel
    wx_html = ""
    if weather:
        wx_sum, wx_notes = weather
        wx_html = f"""
        <tr>
          <td style="padding:16px 26px;border-bottom:1px solid #d6d1c6;">
            <h3 style="margin:0 0 6px;font-family:Georgia,'Times New Roman',serif;font-size:15px;color:#1b1a18;text-transform:uppercase;">Outlook &amp; Highways Note</h3>
            <p style="margin:0 0 6px;font-family:Arial,Helvetica,sans-serif;font-size:13px;line-height:1.5;color:#36332e;">{esc(wx_sum)}</p>
            <p style="margin:0;font-family:Consolas,'Courier New',monospace;font-size:12px;line-height:1.45;color:#5a564e;">{esc(wx_notes)}</p>
          </td>
        </tr>
        """
        plain_lines.extend(["OUTLOOK & HIGHWAYS", wx_sum, wx_notes or "", ""])

    plain_lines.extend([
        f"Read online: {base}/news.html",
        "Unsubscribe: {{UnsubscribeURL}}",
        "{{SenderInfoLine}}",
    ])

    subject = f"The Dregthorpe Chronicle — {label} Parish Dispatch"

    html_doc = f"""<!DOCTYPE html>
<html lang="en-GB">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{esc(subject)}</title>
</head>
<body style="margin:0;padding:0;background-color:#d8d4ca;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="background-color:#d8d4ca;padding:18px 10px;">
    <tr>
      <td align="center">
        <table role="presentation" width="600" cellspacing="0" cellpadding="0" border="0" style="max-width:600px;width:100%;background-color:#faf8f3;border:1px solid #bcb6a8;">
          <!-- Top Utility Strip -->
          <tr>
            <td style="background-color:#1b1a18;color:#c5c0b4;padding:8px 26px;font-family:Arial,Helvetica,sans-serif;font-size:11px;border-bottom:3px solid #6e261d;">
              Dregthorpe Town Council &mdash; North Daleshire &middot; {esc(label)}
            </td>
          </tr>
          <!-- Masthead -->
          <tr>
            <td style="background-color:#f4f1ea;padding:20px 26px 16px;border-bottom:2px solid #2a2926;">
              <h1 style="margin:0;font-family:Georgia,'Times New Roman',serif;font-size:26px;letter-spacing:1px;text-transform:uppercase;color:#1b1a18;">The Dregthorpe Chronicle</h1>
              <div style="margin-top:4px;font-family:Georgia,'Times New Roman',serif;font-style:italic;font-size:14px;color:#6e261d;">Ex Tenebris ad Tenebras &mdash; Monthly Parish Dispatch</div>
            </td>
          </tr>
          <!-- Lead Story -->
          {lead_html}
          <!-- Also This Month -->
          <tr>
            <td style="padding:16px 26px 12px;border-bottom:1px solid #d6d1c6;">
              <h3 style="margin:0 0 6px;font-family:Georgia,'Times New Roman',serif;font-size:15px;color:#1b1a18;text-transform:uppercase;letter-spacing:0.5px;">Also This Month</h3>
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0">
                {other_html}
              </table>
            </td>
          </tr>
          <!-- Council Chamber -->
          <tr>
            <td style="padding:18px 26px;">
              <h3 style="margin:0 0 10px;font-family:Georgia,'Times New Roman',serif;font-size:15px;color:#1b1a18;text-transform:uppercase;letter-spacing:0.5px;">From the Council Chamber</h3>
              {minutes_rows}
              <a href="{esc(base)}/minutes.html" style="font-family:Arial,Helvetica,sans-serif;font-size:12px;font-weight:bold;color:#6e261d;">Read confirmed minutes &rarr;</a>
            </td>
          </tr>
          <!-- Births & Deaths -->
          {vitals_html}
          <!-- Neighbourhood Policing -->
          {policing_html}
          <!-- Weather & Travel -->
          {wx_html}
          <!-- Quick Links -->
          <tr>
            <td style="padding:14px 26px;background-color:#2a2926;color:#dedad0;font-family:Arial,Helvetica,sans-serif;font-size:12px;text-align:center;">
              <a href="{esc(base)}/news.html" style="color:#faf8f3;text-decoration:none;margin:0 6px;">News</a> &middot;
              <a href="{esc(base)}/minutes.html" style="color:#faf8f3;text-decoration:none;margin:0 6px;">Minutes</a> &middot;
              <a href="{esc(base)}/noticeboard.html" style="color:#faf8f3;text-decoration:none;margin:0 6px;">Noticeboard</a> &middot;
              <a href="{esc(base)}/directory.html" style="color:#faf8f3;text-decoration:none;margin:0 6px;">Traders</a> &middot;
              <a href="{esc(base)}/map.html" style="color:#faf8f3;text-decoration:none;margin:0 6px;">Map</a> &middot;
              <a href="{esc(base)}/policing.html" style="color:#faf8f3;text-decoration:none;margin:0 6px;">Policing</a>
            </td>
          </tr>
          <!-- EmailOctopus Footer -->
          <tr>
            <td style="padding:14px 26px;background-color:#1b1a18;color:#a9a497;font-family:Arial,Helvetica,sans-serif;font-size:11px;line-height:1.5;text-align:center;">
              <p style="margin:0 0 6px;">Dregthorpe Town Hall, Market Place, Dregthorpe, North Daleshire</p>
              <p style="margin:0 0 6px;color:#8f8a7e;font-size:10px;">Disclaimer: Dregthorpe, Dregthorpe Town Council, and all residents, businesses, and notices in this dispatch are works of fiction and satire, not a real UK local authority or police service.</p>
              <p style="margin:0 0 6px;">{{{{SenderInfoLine}}}}</p>
              <p style="margin:0;"><a href="{{{{UnsubscribeURL}}}}" style="color:#d6d1c6;text-decoration:underline;">Unsubscribe from Dregthorpe Parish Dispatches</a></p>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>
"""

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    html_path = OUT_DIR / f"{month}-newsletter.html"
    txt_path = OUT_DIR / f"{month}-newsletter.txt"
    sub_path = OUT_DIR / f"{month}-substack.md"
    html_path.write_text(html_doc, encoding="utf-8")
    txt_path.write_text("\n".join(plain_lines) + "\n", encoding="utf-8")

    # Also build a clean Substack-ready Markdown edition (copy-paste into dregthorpe.substack.com)
    sub_lines = [
        f"# {subject}",
        "",
        f"*Official monthly parish dispatch from Dregthorpe Town Council, North Daleshire ({label}).*",
        "",
    ]
    if articles:
        _, lead_hl, lead_sf, lead_body_json, _, _ = articles[0]
        sub_lines.extend([f"## {lead_hl}", "", f"*{lead_sf}*", ""])
        for para in json.loads(lead_body_json):
            sub_lines.extend([para, ""])
        if len(articles) > 1:
            sub_lines.extend(["### Also in The Dregthorpe Chronicle", ""])
            for _, a_hl, a_sf, _, _, _ in articles[1:]:
                sub_lines.append(f"- **{a_hl}** — {a_sf}")
            sub_lines.append("")
        sub_lines.extend([f"[Read the full edition on The Dregthorpe Chronicle →]({site_url}/news.html)", ""])
    if meeting_summaries:
        ref, committee, mtitle, mdate, mitems = meeting_summaries[0]
        sub_lines.extend([f"## Council Minutes ({ref} — {committee})", ""])
        for heading, outcome in mitems:
            sub_lines.append(f"- **{heading}** (*{outcome}*)")
        sub_lines.extend(["", f"[Read full council minutes →]({site_url}/minutes.html)", ""])
    if vitals:
        sub_lines.extend(["## Parish Vitals (Births & Deaths)", ""])
        for _, v_title, v_body in vitals[:6]:
            sub_lines.append(f"- **{v_title}:** {v_body}")
        sub_lines.extend(["", f"[View Community Noticeboard →]({site_url}/noticeboard.html)", ""])
    sub_lines.extend([
        "---",
        f"*Dregthorpe Town Council · Market Place, Dregthorpe · [{site_url.replace('https://', '')}]({site_url})*",
    ])
    sub_path.write_text("\n".join(sub_lines) + "\n", encoding="utf-8")
    return html_path, txt_path, subject


def main() -> None:
    parser = argparse.ArgumentParser(description="Build EmailOctopus-ready monthly newsletter from dregthorpe.db")
    parser.add_argument("--month", default=None, help="Edition month (YYYY-MM), defaults to latest")
    parser.add_argument("--site-url", default="https://dregthorpetowncouncil.org.uk", help="Base URL for links")
    args = parser.parse_args()
    html_path, txt_path, subject = build_newsletter(args.month, args.site_url)
    print(f"Built EmailOctopus newsletter:")
    print(f"  Subject: {subject}")
    print(f"  HTML:    {html_path}")
    print(f"  Text:    {txt_path}")


if __name__ == "__main__":
    main()
