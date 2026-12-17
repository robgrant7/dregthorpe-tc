"""
Dregthorpe Town Council — Automated X (Twitter) Poster (X API v2, OAuth 2.0).

Zero external Python dependencies (pure stdlib urllib + base64) and zero extra
Gemini credits. Posts 2–3 varied, staggered updates per day across three slots:
  - `morning`   (~06:17 UTC, in daily-tick.yml): Today's lead *Chronicle* story.
  - `midday`    (~12:27 UTC, in x-social-pulse.yml): Rotates varied live local
                items (Report-It fault, Letter to the Editor, Noticeboard slip,
                or Live Weather & Ground Conditions).
  - `afternoon` (~17:13 UTC, in x-social-pulse.yml, ~60% of days for a natural
                2–3 posts/day cadence): Rotates civic/facility notices, What's On
                review snippets, Local Traders mentions, or Policing updates.

All posts are strictly deduplicated via `sim_state` (`x_posted_keys`) so the
same story, fault, letter, or slip is never posted twice.

Required GitHub Secrets:
  X_CLIENT_ID
  X_CLIENT_SECRET
  X_REFRESH_TOKEN
  GH_SECRETS_PAT (for automatic OAuth 2.0 refresh-token rotation)

Usage:
  python scripts/post_to_x.py --date 2026-12-17 --slot morning --dry-run
  python scripts/post_to_x.py --date 2026-12-17 --slot midday --dry-run
  python scripts/post_to_x.py --date 2026-12-17 --slot afternoon --dry-run
"""

from __future__ import annotations

import argparse
import base64
import datetime
import hashlib
import json
import os
import pathlib
import re
import sqlite3
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Any
from zoneinfo import ZoneInfo

ROOT = pathlib.Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "db" / "dregthorpe.db"
WHATS_ON_JS = ROOT / "data" / "whats-on.js"
TRADERS_JS = ROOT / "data" / "traders.js"
POLICING_JS = ROOT / "data" / "policing.js"
DEFAULT_SITE_URL = "https://dregthorpetowncouncil.org.uk"
X_TOKEN_URL = "https://api.x.com/2/oauth2/token"
X_TWEETS_URL = "https://api.x.com/2/tweets"

TCO_URL_LEN = 23
MAX_POST_LEN = 280


def uk_today() -> datetime.date:
    try:
        return datetime.datetime.now(ZoneInfo("Europe/London")).date()
    except Exception:
        return datetime.date.today()


def refresh_oauth2_token(client_id: str, client_secret: str, refresh_token: str) -> tuple[str, str | None]:
    """Exchange OAuth 2.0 refresh_token for (access_token, new_refresh_token)."""
    form = urllib.parse.urlencode(
        {
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
            "client_id": client_id,
        }
    ).encode("utf-8")
    basic = base64.b64encode(f"{client_id}:{client_secret}".encode("utf-8")).decode("ascii")
    req = urllib.request.Request(
        X_TOKEN_URL,
        data=form,
        headers={
            "Authorization": f"Basic {basic}",
            "Content-Type": "application/x-www-form-urlencoded",
            "User-Agent": "DregthorpeTownCouncilBot/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"X OAuth2 token refresh HTTP {exc.code}: {err_body[:400]}") from exc

    access_token = data.get("access_token")
    if not access_token:
        raise RuntimeError(f"X OAuth2 token refresh returned no access_token: {json.dumps(data)[:300]}")
    return access_token, data.get("refresh_token")


def post_tweet_oauth2(text: str, access_token: str) -> dict[str, Any]:
    body = json.dumps({"text": text}, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        X_TWEETS_URL,
        data=body,
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
            "User-Agent": "DregthorpeTownCouncilBot/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"X API HTTP {exc.code}: {err_body[:400]}") from exc


def load_posted_keys(conn: sqlite3.Connection) -> list[str]:
    row = conn.execute("SELECT value FROM sim_state WHERE key = 'x_posted_keys'").fetchone()
    if not row:
        return []
    try:
        return list(json.loads(row[0]))
    except Exception:
        return []


def save_posted_keys(conn: sqlite3.Connection, keys: list[str]) -> None:
    trimmed = keys[-400:]
    conn.execute(
        """
        INSERT INTO sim_state (key, value, updated_at)
        VALUES ('x_posted_keys', ?, strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
        ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
        """,
        (json.dumps(trimmed),),
    )


def _truncate_words(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    cut = text[: limit - 1]
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip(" ,;:-") + "…"


def _format_with_url(body: str, url: str) -> str:
    budget = MAX_POST_LEN - 2 - TCO_URL_LEN
    trimmed = _truncate_words(body.strip(), budget)
    return f"{trimmed}\n\n{url}"


def format_news_post(headline: str, standfirst: str, url: str) -> str:
    prefix = "Dregthorpe Chronicle: "
    budget = MAX_POST_LEN - 2 - TCO_URL_LEN
    head_block = f"{prefix}{headline.strip()}"

    if len(head_block) > budget:
        head_block = _truncate_words(head_block, budget)
        return f"{head_block}\n\n{url}"

    rem = budget - len(head_block) - 2
    sf = (standfirst or "").strip()
    if sf and rem >= 40:
        sf = _truncate_words(sf, rem)
        return f"{head_block}\n\n{sf}\n\n{url}"

    return f"{head_block}\n\n{url}"


def weighted_x_length(text: str) -> int:
    return len(re.sub(r"https?://\S+", "x" * TCO_URL_LEN, text))


def _parse_js_var(path: pathlib.Path, var_name: str) -> Any:
    if not path.exists():
        return None
    text = path.read_text(encoding="utf-8")
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    text = re.sub(r"^\s*//.*$", "", text, flags=re.MULTILINE)
    m = re.search(rf"window\.{re.escape(var_name)}\s*=\s*([{{\[].*[}}\]])\s*;", text, flags=re.DOTALL)
    if not m:
        return None
    raw = m.group(1)

    def _quote_key(match: re.Match[str]) -> str:
        if match.group(1) is not None:
            return match.group(1)
        return f'"{match.group(2)}":'

    jsonish = re.sub(r'("(?:\\.|[^"\\])*")|(?<=[{,\s])([A-Za-z_][A-Za-z0-9_]*)\s*:', _quote_key, raw)
    jsonish = re.sub(r",\s*([}\]])", r"\1", jsonish)
    try:
        return json.loads(jsonish)
    except Exception:
        return None


def _day_seed(as_of_iso: str, salt: str) -> int:
    return int(hashlib.sha256(f"{as_of_iso}:{salt}".encode("utf-8")).hexdigest()[:12], 16)


# ---------------------------------------------------------------------------
# Candidate Builders by Slot
# ---------------------------------------------------------------------------

def _cand_morning_news(conn: sqlite3.Connection, as_of_iso: str, base: str, posted: set[str]) -> tuple[str, str] | None:
    row = conn.execute(
        """
        SELECT slug, headline, standfirst
        FROM news_articles
        WHERE published_date = ?
        ORDER BY is_lead DESC, id ASC
        LIMIT 1
        """,
        (as_of_iso,),
    ).fetchone()
    if row:
        key = f"news:{row['slug']}"
        if key not in posted:
            return key, format_news_post(row["headline"], row["standfirst"], f"{base}/news.html")
    return None


def _cand_report_it(conn: sqlite3.Connection, _as_of_iso: str, base: str, posted: set[str]) -> tuple[str, str] | None:
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='report_it_faults'").fetchone():
        return None
    rows = conn.execute(
        """
        SELECT ref, location, category, status, summary
        FROM report_it_faults
        ORDER BY updated_date DESC, id DESC
        LIMIT 15
        """
    ).fetchall()
    for r in rows:
        key = f"report_it:{r['ref']}"
        if key in posted:
            continue
        body = (
            f"Report-It Fault Update [{r['ref']}]: {r['location']} ({r['category']}). "
            f"{r['summary']} Status: {r['status']}."
        )
        return key, _format_with_url(body, f"{base}/report-it.html")
    return None


def _cand_letter(conn: sqlite3.Connection, _as_of_iso: str, base: str, posted: set[str]) -> tuple[str, str] | None:
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='news_briefs'").fetchone():
        return None
    rows = conn.execute(
        """
        SELECT id, title, body, source
        FROM news_briefs
        WHERE category = 'letters'
        ORDER BY id DESC
        LIMIT 10
        """
    ).fetchall()
    for r in rows:
        key = f"letter:{r['id']}"
        if key in posted:
            continue
        src = f" — {r['source']}" if r["source"] else ""
        body = f"Letters to the Chronicle — \"{r['title']}\": {r['body']}{src}"
        return key, _format_with_url(body, f"{base}/news.html")
    return None


def _cand_noticeboard(conn: sqlite3.Connection, _as_of_iso: str, base: str, posted: set[str]) -> tuple[str, str] | None:
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='noticeboard_slips'").fetchone():
        return None
    rows = conn.execute(
        """
        SELECT ref, section_id, title, body, posted_by
        FROM noticeboard_slips
        WHERE status = 'active'
        ORDER BY posted_date DESC, id DESC
        LIMIT 15
        """
    ).fetchall()
    sec_labels = {
        "small-ads": "Parish Noticeboard (Small Ads)",
        "lost-found": "Parish Noticeboard (Lost & Found)",
        "clubs-events": "Parish Noticeboard (Clubs & Events)",
        "services-trades": "Parish Noticeboard (Local Services)",
    }
    for r in rows:
        key = f"slip:{r['ref']}"
        if key in posted:
            continue
        prefix = sec_labels.get(r["section_id"], "Parish Noticeboard")
        body = f"{prefix}: {r['title']} — {r['body']}"
        return key, _format_with_url(body, f"{base}/noticeboard.html")
    return None


def _cand_weather(conn: sqlite3.Connection, as_of_iso: str, base: str, posted: set[str]) -> tuple[str, str] | None:
    key = f"weather:{as_of_iso}"
    if key in posted:
        return None
    wrow = conn.execute("SELECT value FROM sim_state WHERE key = 'weather_state'").fetchone()
    if not wrow:
        return None
    try:
        w = json.loads(wrow[0])
    except Exception:
        return None
    frost = " Mince Museum subject to frost closure." if w.get("minceMuseumFrostClosed") else ""
    body = (
        f"Dregthorpe Weather & Ground Conditions: {w.get('summary', '')} "
        f"Canal: {w.get('canalLevel', 'Steady')}. Albion Pitch: {w.get('albionPitch', 'Damp')}. "
        f"Leisure Centre Pool: {w.get('poolTempC', 26.5)}°C.{frost}"
    )
    return key, _format_with_url(body, f"{base}/index.html")


def _cand_whats_on_review(_conn: sqlite3.Connection, as_of_iso: str, base: str, posted: set[str]) -> tuple[str, str] | None:
    places = _parse_js_var(WHATS_ON_JS, "DREGTHORPE_PLACES") or []
    all_revs: list[tuple[str, dict[str, Any]]] = []
    for p in places:
        for rev in p.get("reviews") or []:
            all_revs.append((p.get("name", "Dregthorpe"), rev))
    if not all_revs:
        return None
    start = _day_seed(as_of_iso, "review") % len(all_revs)
    for i in range(len(all_revs)):
        pname, rev = all_revs[(start + i) % len(all_revs)]
        rhash = hashlib.sha1(f"{pname}:{rev.get('title', '')}".encode("utf-8")).hexdigest()[:10]
        key = f"review:{rhash}"
        if key in posted:
            continue
        body = (
            f"Visitor Review — {pname} ({rev.get('rating', 2)}/5): "
            f"\"{rev.get('title', '')}\" — {rev.get('body', '')} ({rev.get('reviewer', 'Visitor')}, {rev.get('location', '')})"
        )
        return key, _format_with_url(body, f"{base}/whats-on.html")
    return None


def _cand_trader(_conn: sqlite3.Connection, as_of_iso: str, base: str, posted: set[str]) -> tuple[str, str] | None:
    data = _parse_js_var(TRADERS_JS, "DREGTHORPE_TRADERS") or {}
    biz = data.get("businesses") or []
    if not biz:
        return None
    ym = as_of_iso[:7]
    start = _day_seed(as_of_iso, "trader") % len(biz)
    for i in range(len(biz)):
        b = biz[(start + i) % len(biz)]
        key = f"trader:{b.get('id', i)}:{ym}"
        if key in posted:
            continue
        note = b.get("note") or (b.get("bullets") or [""])[0]
        phone = f" Tel: {b['phone']}." if b.get("phone") else ""
        body = f"Local Traders Directory: {b.get('name', '')} — {b.get('subhead', '')}. {note}{phone}"
        return key, _format_with_url(body, f"{base}/directory.html")
    return None


def _cand_policing(_conn: sqlite3.Connection, as_of_iso: str, base: str, posted: set[str]) -> tuple[str, str] | None:
    data = _parse_js_var(POLICING_JS, "DREGTHORPE_POLICING") or {}
    incidents = data.get("incidents") or []
    for inc in incidents:
        key = f"policing:{inc.get('ref', '')}"
        if not inc.get("ref") or key in posted:
            continue
        body = (
            f"Neighbourhood Policing Log [{inc['ref']}] ({inc.get('area', 'Dregthorpe')}): "
            f"{inc.get('summary', '')}"
        )
        return key, _format_with_url(body, f"{base}/policing.html")
    dropin = data.get("nextDropIn") or {}
    if dropin.get("when"):
        key = f"cuppa:{dropin['when']}"
        if key not in posted:
            body = f"{dropin.get('title', 'Cuppa with a Copper')}: {dropin['when']} — {dropin.get('where', '')}. {dropin.get('note', '')}"
            return key, _format_with_url(body, f"{base}/policing.html")
    return None


def build_post_for_slot(
    conn: sqlite3.Connection,
    as_of_iso: str,
    slot: str,
    site_url: str,
    posted: set[str],
) -> tuple[str, str] | None:
    conn.row_factory = sqlite3.Row
    base = site_url.rstrip("/")

    if slot == "morning":
        # Primary: today's lead Chronicle story; fallback: live weather
        return (
            _cand_morning_news(conn, as_of_iso, base, posted)
            or _cand_weather(conn, as_of_iso, base, posted)
        )

    if slot == "midday":
        # Rotate daily across live local parish updates (Report-It, Letters, Noticeboard, Weather)
        pool = [_cand_report_it, _cand_noticeboard, _cand_letter, _cand_weather]
        offset = _day_seed(as_of_iso, "midday") % len(pool)
        for i in range(len(pool)):
            cand = pool[(offset + i) % len(pool)](conn, as_of_iso, base, posted)
            if cand:
                return cand
        return None

    if slot == "afternoon":
        # Post on ~60% of days so total cadence naturally lands at 2–3 posts/day
        if (_day_seed(as_of_iso, "afternoon-gate") % 5) in (0, 3):
            return None
        pool = [_cand_policing, _cand_whats_on_review, _cand_trader, _cand_noticeboard, _cand_report_it]
        offset = _day_seed(as_of_iso, "afternoon") % len(pool)
        for i in range(len(pool)):
            cand = pool[(offset + i) % len(pool)](conn, as_of_iso, base, posted)
            if cand:
                return cand
        return None

    return None


def main() -> None:
    parser = argparse.ArgumentParser(description="Dregthorpe Town Council — Multi-Slot X Auto-Poster (OAuth 2.0)")
    parser.add_argument("--date", default=None, help="Simulation date YYYY-MM-DD (defaults to UK today)")
    parser.add_argument("--slot", choices=["morning", "midday", "afternoon"], default="morning", help="Daily posting slot")
    parser.add_argument("--db", default=str(DB_PATH), help="Path to SQLite database")
    parser.add_argument("--site-url", default=os.environ.get("SITE_URL", DEFAULT_SITE_URL), help="Base site URL")
    parser.add_argument("--new-refresh-out", default=None, help="Optional temp path to write rotated refresh_token")
    parser.add_argument("--dry-run", action="store_true", help="Preview formatted post without calling X API")
    args = parser.parse_args()

    as_of = datetime.date.fromisoformat(args.date) if args.date else uk_today()
    as_of_iso = as_of.isoformat()

    conn = sqlite3.connect(args.db)
    try:
        posted_list = load_posted_keys(conn)
        posted_set = set(posted_list)
        candidate = build_post_for_slot(conn, as_of_iso, args.slot, args.site_url, posted_set)
        if not candidate:
            print(f"[post_to_x] Slot '{args.slot}' ({as_of_iso}): nothing scheduled/new to post.")
            return

        post_key, text = candidate
        if args.dry_run:
            wlen = weighted_x_length(text)
            print(f"[post_to_x] DRY RUN [{args.slot}] ({post_key}, weighted_len={wlen}/{MAX_POST_LEN}):\n---\n{text}\n---")
            return

        client_id = os.environ.get("X_CLIENT_ID", "").strip()
        client_secret = os.environ.get("X_CLIENT_SECRET", "").strip()
        refresh_token = os.environ.get("X_REFRESH_TOKEN", "").strip()
        direct_access = os.environ.get("X_ACCESS_TOKEN", "").strip()

        if client_id and client_secret and refresh_token:
            access_token, new_refresh = refresh_oauth2_token(client_id, client_secret, refresh_token)
            if new_refresh and args.new_refresh_out:
                pathlib.Path(args.new_refresh_out).write_text(new_refresh, encoding="utf-8")
        elif direct_access:
            access_token = direct_access
        else:
            print(
                "[post_to_x] X OAuth 2.0 secrets not set (need X_CLIENT_ID, X_CLIENT_SECRET, "
                "X_REFRESH_TOKEN) — skipping X post."
            )
            return

        resp = post_tweet_oauth2(text, access_token)
        tweet_id = (resp.get("data") or {}).get("id", "unknown")
        posted_list.append(post_key)
        save_posted_keys(conn, posted_list)
        conn.commit()
        print(f"[post_to_x] Posted [{args.slot}] '{post_key}' to X (tweet_id={tweet_id}).")
    except Exception as exc:
        print(f"[post_to_x] ERROR posting to X: {exc}", file=sys.stderr)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
