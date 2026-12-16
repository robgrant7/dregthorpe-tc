"""
Dregthorpe Town Council — Stateful Daily Weather & Ground Conditions Engine.

Maintains a persistent Markov weather & ground-saturation model in `sim_state`
(`key = 'weather_state'`) inside `db/dregthorpe.db`, exports `data/weather.js`
for the website, and supplies live conditions to `scripts/draft_editorial.py`
and `scripts/send_daily_digest.py`.

Zero external dependencies, zero API cost.
Strictly enforces the Dregthorpe Weather Rule (`lore/TONE.md`):
weather is NEVER sunny, bright, or pleasant — only dull, overcast, damp,
drizzle, rain, hill mist, sleet, frost, or windy.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import pathlib
import random
import sqlite3
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parent.parent
WEATHER_JS = ROOT / "data" / "weather.js"

# Monthly North Daleshire (Pennine fringe) baseline climate: (mean_high_c, mean_low_c, base_wind_mph)
MONTHLY_CLIMATE: dict[int, tuple[float, float, int]] = {
    1: (5.2, 0.4, 15),
    2: (5.8, 0.7, 15),
    3: (8.4, 2.1, 14),
    4: (11.0, 3.8, 13),
    5: (14.2, 6.5, 11),
    6: (16.8, 9.4, 11),
    7: (18.4, 11.2, 10),
    8: (18.0, 10.9, 11),
    9: (15.4, 8.7, 12),
    10: (11.8, 5.8, 14),
    11: (8.0, 2.8, 15),
    12: (5.8, 1.0, 16),
}

WIND_DIRS = ["WSW", "W", "SW", "WNW", "NW", "S", "ENE", "NNE"]

REGIME_LABELS: dict[str, str] = {
    "overcast_dry": "Dull & overcast",
    "drizzle": "Persistent fine drizzle",
    "steady_rain": "Steady Pennine rain",
    "heavy_rain": "Heavy downpours & low cloud",
    "hill_mist": "Low hill mist & damp",
    "cold_snap_frost": "Raw overcast & hard frost",
    "sleet_wet_snow": "Driving sleet & wet snow",
    "windy_squalls": "Gusty squalls & grey cloud",
}


def _rng_for_date(d: datetime.date) -> random.Random:
    seed = int(hashlib.sha256(f"dregthorpe-weather:{d.isoformat()}".encode("utf-8")).hexdigest()[:16], 16)
    return random.Random(seed)


def load_weather_state(conn: sqlite3.Connection) -> dict[str, Any] | None:
    row = conn.execute("SELECT value FROM sim_state WHERE key = 'weather_state'").fetchone()
    if not row:
        return None
    try:
        return json.loads(row[0] if isinstance(row, tuple) else row["value"])
    except Exception:
        return None


def _pick_next_regime(prev: str | None, month: int, rng: random.Random) -> str:
    is_winter = month in (12, 1, 2)
    is_shoulder = month in (3, 11)
    cold_allowed = is_winter or is_shoulder

    # 55% persistence so spells (cold snaps, wet runs, mist banks) last multiple days
    if prev and rng.random() < 0.52:
        if prev in ("cold_snap_frost", "sleet_wet_snow") and not cold_allowed:
            return "overcast_dry"
        return prev

    # Seasonal weighted draw — strictly gloomy Yorkshire regimes only
    weights: list[tuple[str, float]] = [
        ("overcast_dry", 0.24),
        ("drizzle", 0.22),
        ("steady_rain", 0.16),
        ("hill_mist", 0.14),
        ("windy_squalls", 0.12),
        ("heavy_rain", 0.08),
    ]
    if is_winter:
        weights.extend([("cold_snap_frost", 0.18), ("sleet_wet_snow", 0.10)])
    elif is_shoulder:
        weights.extend([("cold_snap_frost", 0.08), ("sleet_wet_snow", 0.04)])

    total = sum(w for _, w in weights)
    r = rng.random() * total
    acc = 0.0
    for name, w in weights:
        acc += w
        if r <= acc:
            return name
    return "overcast_dry"


def _step_one_day(prev: dict[str, Any] | None, d: datetime.date) -> dict[str, Any]:
    rng = _rng_for_date(d)
    mean_hi, mean_lo, base_wind = MONTHLY_CLIMATE[d.month]
    prev_regime = prev.get("regime") if prev else "hill_mist"
    regime = _pick_next_regime(prev_regime, d.month, rng)

    # Temperature anomaly with day-to-day autocorrelation
    prev_anom = float(prev.get("temp_anomaly_c", -0.5)) if prev else -0.5
    target_anom = 0.0
    if regime == "cold_snap_frost":
        target_anom = -3.8
    elif regime == "sleet_wet_snow":
        target_anom = -3.2
    elif regime == "hill_mist":
        target_anom = -1.0
    elif regime in ("steady_rain", "heavy_rain"):
        target_anom = -0.4

    anom = round(prev_anom * 0.55 + target_anom * 0.45 + rng.uniform(-1.1, 1.1), 1)
    anom = max(-6.0, min(2.5, anom))

    temp_hi = round(mean_hi + anom, 1)
    temp_lo = round(min(temp_hi - 1.8, mean_lo + anom + rng.uniform(-0.8, 0.6)), 1)
    if regime == "cold_snap_frost":
        temp_lo = min(temp_lo, round(rng.uniform(-3.2, -0.4), 1))
        temp_hi = min(temp_hi, round(rng.uniform(0.8, 3.2), 1))
    elif regime == "sleet_wet_snow":
        temp_lo = min(temp_lo, round(rng.uniform(-1.5, 0.5), 1))
        temp_hi = min(temp_hi, round(rng.uniform(1.5, 3.8), 1))

    temp_cur = round(temp_lo + (temp_hi - temp_lo) * 0.6, 1)

    # Wind & pressure
    wind_boost = {
        "windy_squalls": 12,
        "heavy_rain": 8,
        "sleet_wet_snow": 7,
        "steady_rain": 4,
        "hill_mist": -5,
        "cold_snap_frost": -4,
    }.get(regime, 0)
    wind_mph = max(4, min(42, int(round(base_wind + wind_boost + rng.uniform(-4, 5)))))
    prev_dir = prev.get("wind_dir", "WSW") if prev else "WSW"
    wind_dir = prev_dir if rng.random() < 0.65 else rng.choice(WIND_DIRS)

    prev_press = int(prev.get("pressure_hpa", 1004)) if prev else 1004
    press_target = 1020 if regime in ("cold_snap_frost", "overcast_dry") else (994 if regime in ("heavy_rain", "windy_squalls") else 1004)
    pressure_hpa = max(978, min(1032, int(round(prev_press * 0.65 + press_target * 0.35 + rng.uniform(-3, 3)))))

    # Wind-chill feels-like approximation
    feels_like = round(temp_cur - (wind_mph * 0.16), 1)

    # Rainfall mm & rolling 7-day saturation
    rain_ranges = {
        "overcast_dry": (0.0, 0.2),
        "cold_snap_frost": (0.0, 0.0),
        "hill_mist": (0.2, 1.4),
        "drizzle": (1.2, 3.8),
        "windy_squalls": (2.5, 7.5),
        "steady_rain": (5.0, 12.0),
        "sleet_wet_snow": (3.0, 8.5),
        "heavy_rain": (11.0, 22.0),
    }
    r_lo, r_hi = rain_ranges[regime]
    rainfall_mm = round(rng.uniform(r_lo, r_hi), 1)

    prev_hist = list(prev.get("rain_history_7d", [4.2, 6.8, 3.1, 8.4, 2.0, 5.5, 4.0])) if prev else [4.2, 6.8, 3.1, 8.4, 2.0, 5.5, 4.0]
    rain_history = (prev_hist + [rainfall_mm])[-7:]
    rain_7d_mm = round(sum(rain_history), 1)

    rain_streak = (int(prev.get("rain_streak_days", 0)) + 1) if (prev and rainfall_mm >= 1.0) else (1 if rainfall_mm >= 1.0 else 0)
    frost_streak = (int(prev.get("frost_streak_days", 0)) + 1) if (prev and temp_lo <= 0.0) else (1 if temp_lo <= 0.0 else 0)

    # Derived Dregthorpe physical & civic conditions
    if rain_7d_mm >= 48:
        canal_cm = int(round(16 + (rain_7d_mm - 48) * 0.6))
        canal_level = f"High (+{canal_cm}cm above Bank End weir)"
    elif rain_7d_mm >= 28:
        canal_cm = int(round(6 + (rain_7d_mm - 28) * 0.5))
        canal_level = f"Elevated (+{canal_cm}cm at Bank End Lock)"
    else:
        canal_level = "Steady (normal winter mark)" if d.month in (11, 12, 1, 2, 3) else "Steady (bank-full)"

    if frost_streak >= 2 or temp_hi <= 1.0:
        albion_pitch = "Frozen solid — match inspection required"
    elif rain_7d_mm >= 42:
        albion_pitch = "Waterlogged at canal end (standing silt)"
    elif rain_7d_mm >= 24:
        albion_pitch = "Heavy & soft — puddles by visitors' car park"
    else:
        albion_pitch = "Damp & holding (leaning canal end sticky)"

    if regime == "hill_mist":
        vis_m = rng.choice([70, 90, 110, 140])
        slack_hill_vis = f"Poor — low hill mist (vis. ~{vis_m}m)"
    elif regime in ("heavy_rain", "sleet_wet_snow"):
        slack_hill_vis = "Reduced — driving spray across spoil tip"
    elif regime == "cold_snap_frost":
        slack_hill_vis = "Hazy grey — black ice risk on upper bend"
    else:
        slack_hill_vis = "Dull & flat (low cloud over ridge)"

    mince_museum_frost = temp_lo <= 0.0
    # Leisure centre pool hovers stubbornly around 26.5°C
    prev_pool = float(prev.get("pool_temp_c", 26.5)) if prev else 26.5
    pool_temp_c = round(max(26.1, min(26.8, prev_pool + rng.uniform(-0.15, 0.15))), 1)

    condition_label = REGIME_LABELS[regime]
    notes: list[str] = []
    if frost_streak >= 2:
        notes.append(f"Day {frost_streak} of overnight frost; Mince Museum closed in heavy frost.")
    elif mince_museum_frost:
        notes.append("Overnight frost on shaded verges; Mince Museum subject to frost closure.")
    if rain_streak >= 3:
        notes.append(f"{rain_streak} consecutive damp/wet days; canal-end sump under strain.")
    if temp_cur <= 4.0:
        notes.append("Cold-weather shutter sticking reported at Old Foundry Yard.")
    if not notes:
        notes.append("Standard overcast North Daleshire conditions; no dry spell forecast.")

    summary = (
        f"{condition_label}, {temp_cur:.0f}°C (feels {feels_like:.0f}°C, overnight {temp_lo:.0f}°C), "
        f"wind {wind_mph} mph {wind_dir}, {rainfall_mm:.1f} mm rain."
    )

    return {
        "date": d.isoformat(),
        "regime": regime,
        "conditionLabel": condition_label,
        "summary": summary,
        "tempCurrentC": temp_cur,
        "tempHighC": temp_hi,
        "tempLowC": temp_lo,
        "feelsLikeC": feels_like,
        "temp_anomaly_c": anom,
        "windMph": wind_mph,
        "windDir": wind_dir,
        "pressureHpa": pressure_hpa,
        "rainfallMm": rainfall_mm,
        "rain7dMm": rain_7d_mm,
        "rain_history_7d": rain_history,
        "rain_streak_days": rain_streak,
        "frost_streak_days": frost_streak,
        "canalLevel": canal_level,
        "albionPitch": albion_pitch,
        "slackHillVisibility": slack_hill_vis,
        "minceMuseumFrostClosed": mince_museum_frost,
        "poolTempC": pool_temp_c,
        "advisory": " ".join(notes),
    }


def export_weather_js(state: dict[str, Any], out_path: pathlib.Path = WEATHER_JS) -> None:
    public_payload = {
        "date": state["date"],
        "conditionLabel": state["conditionLabel"],
        "summary": state["summary"],
        "tempCurrentC": state["tempCurrentC"],
        "tempHighC": state["tempHighC"],
        "tempLowC": state["tempLowC"],
        "feelsLikeC": state["feelsLikeC"],
        "windMph": state["windMph"],
        "windDir": state["windDir"],
        "pressureHpa": state["pressureHpa"],
        "rainfallMm": state["rainfallMm"],
        "rain7dMm": state["rain7dMm"],
        "rainStreakDays": state["rain_streak_days"],
        "frostStreakDays": state["frost_streak_days"],
        "canalLevel": state["canalLevel"],
        "albionPitch": state["albionPitch"],
        "slackHillVisibility": state["slackHillVisibility"],
        "minceMuseumFrostClosed": state["minceMuseumFrostClosed"],
        "poolTempC": state["poolTempC"],
        "advisory": state["advisory"],
    }
    header = (
        "/*\n"
        " * DREGTHORPE TOWN COUNCIL — LIVE STATEFUL WEATHER & GROUND CONDITIONS\n"
        " * Auto-generated daily by `scripts/weather_sim.py` via `scripts/tick.py`.\n"
        " */\n\n"
    )
    out_path.write_text(
        header + "window.DREGTHORPE_WEATHER = " + json.dumps(public_payload, indent=2, ensure_ascii=False) + ";\n",
        encoding="utf-8",
    )


def advance_daily_weather(
    conn: sqlite3.Connection,
    as_of: datetime.date,
    dry_run: bool = False,
    export_files: bool = True,
) -> dict[str, Any]:
    """Advance stateful weather up to `as_of` (idempotent if already at `as_of`)."""
    prev = load_weather_state(conn)
    if prev and prev.get("date") == as_of.isoformat():
        if export_files and not dry_run and not WEATHER_JS.exists():
            export_weather_js(prev)
        return prev

    state = prev
    if prev and prev.get("date"):
        cur = datetime.date.fromisoformat(prev["date"])
        if cur < as_of:
            # Step day-by-day (capped at 31 days for safety)
            gap = min(31, (as_of - cur).days)
            start = as_of - datetime.timedelta(days=gap - 1)
            for i in range(gap):
                state = _step_one_day(state, start + datetime.timedelta(days=i))
        else:
            state = _step_one_day(prev, as_of)
    else:
        state = _step_one_day(None, as_of)

    if not dry_run:
        conn.execute(
            """
            INSERT INTO sim_state (key, value, updated_at)
            VALUES ('weather_state', ?, strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
            ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
            """,
            (json.dumps(state, ensure_ascii=False),),
        )
        if export_files:
            export_weather_js(state)
    return state


def format_weather_for_prompt(state: dict[str, Any] | None) -> str:
    if not state:
        return "Overcast and damp North Daleshire weather."
    return (
        f"Live Dregthorpe Parish Weather ({state['date']}):\n"
        f"- Conditions: {state['summary']} (Pressure: {state['pressureHpa']} hPa, 7-day rain: {state['rain7dMm']} mm)\n"
        f"- Streaks: {state['rain_streak_days']} wet day(s), {state['frost_streak_days']} frost day(s)\n"
        f"- Canal & Bank End Lock: {state['canalLevel']}\n"
        f"- Dregthorpe Albion Pitch: {state['albionPitch']}\n"
        f"- B6680 Slack Hill: {state['slackHillVisibility']}\n"
        f"- Leisure Centre Pool: {state['poolTempC']}°C | Mince Museum frost closure: {state['minceMuseumFrostClosed']}\n"
        f"- Advisory: {state['advisory']}"
    )
