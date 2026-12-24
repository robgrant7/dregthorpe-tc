"""
Dregthorpe Town Council — Automated Canon & Tone Guardrail Linter.

Runs on every daily tick and monthly sign-off PR to enforce `lore/TONE.md`
and database consistency:
  1. Weather rule: No sunny/bright/pleasant weather descriptions.
  2. Phone rule: Every UK phone number must be in Ofcom-reserved drama ranges
     (01632 960000-960999 or 07700 900000-900999).
  3. Vitals variety: No two vital notices in the same month share a closing sentence.
  4. DB integrity: SQLite foreign_key_check + stats.js matches live resident count.
  5. Mystery tripwires (warnings): Flags explanatory phrasing near never-explain threads.

Exit code: 0 if no errors (warnings allowed unless --strict), 1 if any errors.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import sqlite3
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "db" / "dregthorpe.db"

FORBIDDEN_WEATHER_RE = re.compile(
    r"\b(sunny|sunshine|sunlit|glorious\s+weather|pleasant\s+weather|bright\s+skies|blue\s+skies|glorious\s+day)\b",
    re.IGNORECASE,
)

# Match UK landline/mobile patterns like 01226 123456, 07812 345678, 01632 960101
UK_PHONE_RE = re.compile(r"\b(01\d{3}|02\d{2}|07\d{3})[\s\-]?(\d{6})\b")

NEVER_EXPLAIN_RE = re.compile(
    r"(14\s+slag\s+heap\s+lane|mexborough|02:15[^.\n]{0,80}hum|slack\s+hill\s+hatch|locker\s+6|bank\s+end\s+lock[^.\n]{0,60}brick|mere\s+stone|the\s+balk|dark-coated\s+crossbreed).{0,120}\b(because|caused\s+by|revealed\s+to\s+be|turned\s+out\s+to\s+be|secretly)\b",
    re.IGNORECASE,
)

FORBIDDEN_SPY_VOCAB_RE = re.compile(
    r"\b(kgb|soviet|sleeper\s+cell|mind\s+control|brainwashing|russian\s+(?:agent|spy|spies))\b",
    re.IGNORECASE,
)

FORBIDDEN_FOLKLORE_VOCAB_RE = re.compile(
    r"\b(barghest|padfoot|boggart|jenny\s+greenteeth|grindylow|peg\s+powler|witch[\s\-]bottle|paranormal|supernatural|haunted|cursed)\b",
    re.IGNORECASE,
)

FORBIDDEN_PRIVACY_RE = re.compile(
    r"github\.io",
    re.IGNORECASE,
)


def strip_js_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    text = re.sub(r"^\s*//.*$", "", text, flags=re.MULTILINE)
    return text


def is_ofcom_drama_number(prefix: str, subscriber: str) -> bool:
    if prefix == "01632" and subscriber.startswith("960"):
        return True
    if prefix == "07700" and subscriber.startswith("900"):
        return True
    return False


def lint_content_files(errors: list[str], warnings: list[str]) -> None:
    targets: list[pathlib.Path] = []
    for name in ("news.js", "noticeboard.js", "policing.js", "traders.js", "whats-on.js", "minutes.js", "weather.js", "report-it.js", "albion.js"):
        p = ROOT / "data" / name
        if p.exists():
            targets.append(p)
    editions_dir = ROOT / "editions"
    if editions_dir.exists():
        targets.extend(sorted(editions_dir.glob("*.txt")))
        targets.extend(sorted(editions_dir.glob("*.html")))

    for path in targets:
        raw = path.read_text(encoding="utf-8", errors="replace")
        body = strip_js_comments(raw) if path.suffix == ".js" else raw
        rel = path.relative_to(ROOT)

        # 1. Weather check
        for m in FORBIDDEN_WEATHER_RE.finditer(body):
            errors.append(f"[weather] {rel}: forbidden sunny/pleasant term '{m.group(0)}'")

        # 2. Phone check
        for m in UK_PHONE_RE.finditer(body):
            prefix, sub = m.group(1), m.group(2)
            if not is_ofcom_drama_number(prefix, sub):
                errors.append(f"[phone] {rel}: non-Ofcom UK phone number '{m.group(0)}' (use 01632 960xxx or 07700 900xxx)")

        # 3. Mystery tripwire (warning) & forbidden overt spy vocabulary (error)
        for m in NEVER_EXPLAIN_RE.finditer(body):
            warnings.append(f"[mystery] {rel}: possible explanation near never-explain motif: '{m.group(0)[:90]}...'")
        for m in FORBIDDEN_SPY_VOCAB_RE.finditer(body):
            errors.append(f"[mystery] {rel}: overt spy/thriller term '{m.group(0)}' violates deadpan parish rule")
        for m in FORBIDDEN_FOLKLORE_VOCAB_RE.finditer(body):
            errors.append(f"[mystery] {rel}: overt folklore/paranormal term '{m.group(0)}' violates deadpan parish rule")
        for m in FORBIDDEN_PRIVACY_RE.finditer(body):
            errors.append(f"[privacy] {rel}: forbidden GitHub Pages URL '{m.group(0)}' (use https://dregthorpetowncouncil.org.uk)")


def lint_database(db_path: pathlib.Path, errors: list[str], warnings: list[str]) -> None:
    if not db_path.exists():
        errors.append(f"[db] Database not found: {db_path}")
        return

    conn = sqlite3.connect(db_path)
    try:
        # 1. Foreign key integrity
        fk_issues = conn.execute("PRAGMA foreign_key_check").fetchall()
        for issue in fk_issues[:10]:
            errors.append(f"[db-fk] Foreign key violation: {issue}")

        # 2. Vitals closing-sentence uniqueness per month
        has_vitals = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='vital_events'"
        ).fetchone()
        if has_vitals:
            rows = conn.execute(
                "SELECT event_month, notice_ref, notice_body FROM vital_events ORDER BY event_month, id"
            ).fetchall()
            seen_closers: dict[str, dict[str, str]] = {}
            for em, ref, body in rows:
                parts = [s.strip() for s in re.split(r"(?<=[.!?])\s+", (body or "").strip()) if s.strip()]
                closer = parts[-1].lower() if parts else ""
                if not closer:
                    continue
                month_map = seen_closers.setdefault(em, {})
                if closer in month_map:
                    errors.append(
                        f"[vitals] {em}: {ref} shares identical closing line with {month_map[closer]}: '{closer[:60]}'"
                    )
                else:
                    month_map[closer] = ref

        # 3. stats.js matches living residents count
        stats_path = ROOT / "data" / "stats.js"
        if stats_path.exists():
            stats_txt = stats_path.read_text(encoding="utf-8")
            m = re.search(r"window\.DREGTHORPE_STATS\s*=\s*(\{.*?\});", stats_txt, re.DOTALL)
            if m:
                stats_obj = json.loads(m.group(1))
                living = conn.execute("SELECT COUNT(*) FROM people WHERE status = 'alive'").fetchone()[0]
                if stats_obj.get("livingResidents") != living:
                    errors.append(
                        f"[stats] data/stats.js livingResidents={stats_obj.get('livingResidents')} "
                        f"does not match db/dregthorpe.db ({living})"
                    )
            else:
                warnings.append("[stats] Could not parse window.DREGTHORPE_STATS in data/stats.js")
    finally:
        conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Dregthorpe Canon & Tone Guardrail Linter")
    parser.add_argument("--db", default=str(DB_PATH), help="Path to SQLite database")
    parser.add_argument("--strict", action="store_true", help="Treat warnings as errors")
    args = parser.parse_args()

    errors: list[str] = []
    warnings: list[str] = []

    lint_content_files(errors, warnings)
    lint_database(pathlib.Path(args.db), errors, warnings)

    if warnings:
        print(f"WARNINGS ({len(warnings)}):")
        for w in warnings:
            print(f"  ! {w}")
    if errors:
        print(f"ERRORS ({len(errors)}):")
        for e in errors:
            print(f"  x {e}")
        sys.exit(1)

    if args.strict and warnings:
        sys.exit(1)

    print("Canon & tone lint PASSED (0 errors).")


if __name__ == "__main__":
    main()
