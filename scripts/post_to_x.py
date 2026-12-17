"""
Dregthorpe Town Council — Automated X (Twitter) Poster (X API v2, OAuth 2.0).

Zero external Python dependencies (pure stdlib urllib + base64) and zero extra
Gemini credits. Designed for X apps created on/after Dec 1, 2026 (OAuth 2.0).

Runs inside `.github/workflows/daily-tick.yml` after `lint_canon.py`:
  1. Checks for today's lead *Dregthorpe Chronicle* story in `db/dregthorpe.db`.
  2. Exchanges `X_REFRESH_TOKEN` (+ `X_CLIENT_ID` / `X_CLIENT_SECRET`) for a
     fresh OAuth 2.0 Bearer access token via `https://api.x.com/2/oauth2/token`.
  3. Posts a deadpan, <=280-char update to `https://api.x.com/2/tweets`.
  4. Writes any rotated `refresh_token` to `--new-refresh-out` (so GitHub
     Actions can securely rotate `X_REFRESH_TOKEN` without ever writing a
     secret into the git repository).
  5. Tracks posted keys in `sim_state` (`x_posted_keys`) so re-runs never
     double-post, and exits cleanly (0) if X secrets are unset.

Required GitHub Secrets:
  X_CLIENT_ID
  X_CLIENT_SECRET
  X_REFRESH_TOKEN  (generated on X Console -> Keys & Tokens -> OAuth 2.0 Access Token)

Usage:
  python scripts/post_to_x.py --date 2026-12-17 --dry-run
  python scripts/post_to_x.py --date 2026-12-17 --new-refresh-out /tmp/x_refresh.txt
"""

from __future__ import annotations

import argparse
import base64
import datetime
import json
import os
import pathlib
import sqlite3
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Any
from zoneinfo import ZoneInfo

ROOT = pathlib.Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "db" / "dregthorpe.db"
DEFAULT_SITE_URL = "https://robgrant7.github.io/dregthorpe-tc"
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
    trimmed = keys[-200:]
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


def format_news_post(headline: str, standfirst: str, url: str) -> str:
    """Format a <=280-char post accounting for X's 23-char t.co URL weight."""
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


def weighted_x_length(text: str, url: str) -> int:
    return len(text.replace(url, "x" * TCO_URL_LEN))


def build_daily_post(conn: sqlite3.Connection, as_of_iso: str, site_url: str) -> tuple[str, str] | None:
    conn.row_factory = sqlite3.Row
    base = site_url.rstrip("/")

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
        url = f"{base}/news.html"
        return f"news:{row['slug']}", format_news_post(row["headline"], row["standfirst"], url)

    wrow = conn.execute("SELECT value FROM sim_state WHERE key = 'weather_state'").fetchone()
    if wrow:
        try:
            w = json.loads(wrow[0])
            if w.get("date") == as_of_iso and w.get("minceMuseumFrostClosed"):
                url = f"{base}/index.html"
                txt = (
                    f"Dregthorpe Parish Notice ({as_of_iso}): {w.get('summary', '')} "
                    f"Mince Museum subject to frost closure. Canal: {w.get('canalLevel', '')}.\n\n{url}"
                )
                if weighted_x_length(txt, url) <= MAX_POST_LEN:
                    return f"weather:{as_of_iso}", txt
        except Exception:
            pass

    return None


def main() -> None:
    parser = argparse.ArgumentParser(description="Dregthorpe Town Council — X Auto-Poster (OAuth 2.0)")
    parser.add_argument("--date", default=None, help="Simulation date YYYY-MM-DD (defaults to UK today)")
    parser.add_argument("--db", default=str(DB_PATH), help="Path to SQLite database")
    parser.add_argument("--site-url", default=os.environ.get("SITE_URL", DEFAULT_SITE_URL), help="Base site URL")
    parser.add_argument("--new-refresh-out", default=None, help="Optional temp path to write rotated refresh_token")
    parser.add_argument("--dry-run", action="store_true", help="Preview formatted post without calling X API")
    args = parser.parse_args()

    as_of = datetime.date.fromisoformat(args.date) if args.date else uk_today()
    as_of_iso = as_of.isoformat()

    conn = sqlite3.connect(args.db)
    try:
        candidate = build_daily_post(conn, as_of_iso, args.site_url)
        if not candidate:
            print(f"[post_to_x] Nothing new to post for {as_of_iso}.")
            return

        post_key, text = candidate
        posted = load_posted_keys(conn)
        if post_key in posted:
            print(f"[post_to_x] Already posted '{post_key}'; skipping.")
            return

        if args.dry_run:
            wlen = weighted_x_length(text, f"{args.site_url.rstrip('/')}/news.html")
            print(f"[post_to_x] DRY RUN ({post_key}, weighted_len={wlen}/{MAX_POST_LEN}):\n---\n{text}\n---")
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
        posted.append(post_key)
        save_posted_keys(conn, posted)
        conn.commit()
        print(f"[post_to_x] Posted '{post_key}' to X (tweet_id={tweet_id}).")
    except Exception as exc:
        print(f"[post_to_x] ERROR posting to X: {exc}", file=sys.stderr)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
