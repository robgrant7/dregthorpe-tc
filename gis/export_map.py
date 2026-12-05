"""
Export gis/dregthorpe.gpkg (EPSG:27700) into a compact static JS bundle
(`data/map-data.js`) for the interactive Dregthorpe Parish Map (`map.html`).

Pure Python (sqlite3 + struct) — zero external GIS dependencies required.

Usage:
  python gis/export_map.py
"""

from __future__ import annotations

import json
import pathlib
import sqlite3
import struct
from collections import defaultdict
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parent.parent
GPKG_PATH = ROOT / "gis" / "dregthorpe.gpkg"
OUT_PATH = ROOT / "data" / "map-data.js"


def strip_gpkg_header(blob: bytes) -> tuple[bytes, tuple[float, float, float, float] | None]:
    if not blob or len(blob) < 8 or blob[:2] != b"GP":
        return b"", None
    flags = blob[3]
    endian = "<" if (flags & 1) else ">"
    env_ind = (flags >> 1) & 0x07
    env_doubles = {0: 0, 1: 4, 2: 6, 3: 6, 4: 8}.get(env_ind, 0)
    env = None
    if env_doubles >= 4:
        env = struct.unpack_from(endian + "4d", blob, 8)
    offset = 8 + env_doubles * 8
    return blob[offset:], env


def parse_wkb(wkb: bytes, offset: int = 0) -> tuple[str, Any, int]:
    """Parse standard WKB (2D/Z/M/ZM) into (geom_type, coords, next_offset)."""
    if offset + 5 > len(wkb):
        return "Empty", [], offset
    bo = "<" if wkb[offset] == 1 else ">"
    raw_type = struct.unpack_from(bo + "I", wkb, offset + 1)[0]
    offset += 5

    # Handle ISO Z/M/ZM and EWKB flags
    has_z = bool(raw_type & 0x80000000) or (1000 <= (raw_type % 4000) < 2000) or (3000 <= (raw_type % 4000) < 4000)
    has_m = bool(raw_type & 0x40000000) or (2000 <= (raw_type % 4000) < 3000) or (3000 <= (raw_type % 4000) < 4000)
    has_srid = bool(raw_type & 0x20000000)
    if has_srid:
        offset += 4
    gtype = (raw_type & 0xFF) if (raw_type & 0xE0000000) else (raw_type % 1000)
    dims = 2 + (1 if has_z else 0) + (1 if has_m else 0)
    pt_stride = dims * 8

    def read_points(n: int, pos: int) -> tuple[list[tuple[float, float]], int]:
        pts = []
        for _ in range(n):
            x, y = struct.unpack_from(bo + "2d", wkb, pos)
            pts.append((x, y))
            pos += pt_stride
        return pts, pos

    if gtype == 1:  # Point
        pts, offset = read_points(1, offset)
        return "Point", pts[0], offset

    if gtype == 2:  # LineString
        n = struct.unpack_from(bo + "I", wkb, offset)[0]
        offset += 4
        pts, offset = read_points(n, offset)
        return "LineString", pts, offset

    if gtype == 3:  # Polygon
        n_rings = struct.unpack_from(bo + "I", wkb, offset)[0]
        offset += 4
        rings = []
        for _ in range(n_rings):
            n = struct.unpack_from(bo + "I", wkb, offset)[0]
            offset += 4
            pts, offset = read_points(n, offset)
            rings.append(pts)
        return "Polygon", rings, offset

    if gtype in (4, 5, 6, 7):  # Multi* / GeometryCollection
        n_geoms = struct.unpack_from(bo + "I", wkb, offset)[0]
        offset += 4
        items = []
        for _ in range(n_geoms):
            sub_type, sub_coords, offset = parse_wkb(wkb, offset)
            items.append((sub_type, sub_coords))
        return f"Multi_{gtype}", items, offset

    return "Unknown", [], offset


def extract_lines(geom_type: str, coords: Any) -> list[list[tuple[float, float]]]:
    if geom_type == "LineString":
        return [coords]
    if geom_type.startswith("Multi_"):
        out = []
        for st, sc in coords:
            out.extend(extract_lines(st, sc))
        return out
    return []


def extract_polygons(geom_type: str, coords: Any) -> list[list[tuple[float, float]]]:
    """Return exterior rings of all polygons."""
    if geom_type == "Polygon" and coords:
        return [coords[0]]
    if geom_type.startswith("Multi_"):
        out = []
        for st, sc in coords:
            out.extend(extract_polygons(st, sc))
        return out
    return []


def simplify_pts(pts: list[tuple[float, float]], ox: float, oy: float, min_dist: float) -> list[int]:
    """Convert to flat integer [x0, y0, x1, y1, ...] relative to origin, dropping tiny segments."""
    if not pts:
        return []
    out: list[int] = []
    min_d2 = min_dist * min_dist
    last_x = last_y = None
    for idx, (x, y) in enumerate(pts):
        rx = int(round(x - ox))
        ry = int(round(y - oy))
        if last_x is not None and idx < len(pts) - 1:
            dx = rx - last_x
            dy = ry - last_y
            if dx * dx + dy * dy < min_d2:
                continue
        out.append(rx)
        out.append(ry)
        last_x, last_y = rx, ry
    return out


def road_rank(cls: str | None) -> int:
    if not cls:
        return 4
    c = cls.lower()
    if c.startswith("a road"):
        return 1
    if c.startswith("b road"):
        return 2
    if "minor" in c:
        return 3
    return 4


def main() -> None:
    conn = sqlite3.connect(GPKG_PATH)
    cur = conn.cursor()

    # Global bounding box from gpkg_contents
    bounds = cur.execute(
        "SELECT MIN(min_x), MIN(min_y), MAX(max_x), MAX(max_y) FROM gpkg_contents"
    ).fetchone()
    min_x, min_y, max_x, max_y = bounds
    width = int(round(max_x - min_x))
    height = int(round(max_y - min_y))

    # 1. Woodland polygons
    woodland: list[list[int]] = []
    for (geom,) in cur.execute("SELECT geom FROM woodland"):
        wkb, _ = strip_gpkg_header(geom)
        gt, gc, _ = parse_wkb(wkb)
        for ring in extract_polygons(gt, gc):
            flat = simplify_pts(ring, min_x, min_y, min_dist=8.0)
            if len(flat) >= 6:
                woodland.append(flat)

    # 2. Water polygons & lines
    water_polys: list[list[int]] = []
    water_lines: list[list[int]] = []
    for (geom,) in cur.execute("SELECT geom FROM water"):
        wkb, _ = strip_gpkg_header(geom)
        gt, gc, _ = parse_wkb(wkb)
        for ring in extract_polygons(gt, gc):
            flat = simplify_pts(ring, min_x, min_y, min_dist=5.0)
            if len(flat) >= 6:
                water_polys.append(flat)
        for line in extract_lines(gt, gc):
            flat = simplify_pts(line, min_x, min_y, min_dist=5.0)
            if len(flat) >= 4:
                water_lines.append(flat)

    # 3. Rail lines
    rail: list[list[int]] = []
    for (geom,) in cur.execute("SELECT geom FROM rail"):
        wkb, _ = strip_gpkg_header(geom)
        gt, gc, _ = parse_wkb(wkb)
        for line in extract_lines(gt, gc):
            flat = simplify_pts(line, min_x, min_y, min_dist=6.0)
            if len(flat) >= 4:
                rail.append(flat)

    # 4. Roads
    roads: list[dict[str, Any]] = []
    for name, rnum, cls, geom in cur.execute(
        "SELECT DISTNAME, ROADNUMBER, CLASSIFICA, geom FROM roads"
    ):
        wkb, _ = strip_gpkg_header(geom)
        gt, gc, _ = parse_wkb(wkb)
        rank = road_rank(cls)
        min_d = 4.0 if rank <= 2 else 6.0
        for line in extract_lines(gt, gc):
            flat = simplify_pts(line, min_x, min_y, min_dist=min_d)
            if len(flat) >= 4:
                roads.append(
                    {
                        "n": name or "",
                        "r": rnum or "",
                        "k": rank,
                        "p": flat,
                    }
                )

    # 5. Functional sites (civic landmarks)
    sites: list[dict[str, Any]] = []
    for name, theme, cls, geom in cur.execute(
        "SELECT DISTNAME, SITETHEME, CLASSIFICA, geom FROM functional_sites WHERE DISTNAME IS NOT NULL"
    ):
        _, env = strip_gpkg_header(geom)
        if not env:
            continue
        cx = int(round(((env[0] + env[1]) / 2.0) - min_x))
        cy = int(round(((env[2] + env[3]) / 2.0) - min_y))
        sites.append({"name": name, "theme": theme or "", "cls": cls or "", "x": cx, "y": cy})

    # 6. Buildings (compact [x, y, w, h, useCode]) & Postcode lookup index
    # useCode: 0=Residential, 1=Outbuilding, 2=Industrial, 3=Commercial, 4=Civic
    def use_code(u: str | None) -> int:
        if not u:
            return 0
        ul = u.lower()
        if "outbuilding" in ul:
            return 1
        if "industrial" in ul:
            return 2
        if "commercial" in ul:
            return 3
        if "civic" in ul:
            return 4
        return 0

    buildings: list[list[int]] = []
    pc_acc: dict[str, dict[str, Any]] = defaultdict(lambda: {"sx": 0.0, "sy": 0.0, "n": 0, "streets": set()})

    for buse, street, postcode, geom in cur.execute(
        "SELECT BUILDING_USE, STREET, POSTCODE, geom FROM buildings"
    ):
        _, env = strip_gpkg_header(geom)
        if not env:
            continue
        x0 = int(round(env[0] - min_x))
        y0 = int(round(env[2] - min_y))
        bw = max(4, int(round(env[1] - env[0])))
        bh = max(4, int(round(env[3] - env[2])))
        buildings.append([x0, y0, bw, bh, use_code(buse)])

        if postcode:
            acc = pc_acc[postcode]
            acc["sx"] += (env[0] + env[1]) / 2.0 - min_x
            acc["sy"] += (env[2] + env[3]) / 2.0 - min_y
            acc["n"] += 1
            if street:
                acc["streets"].add(street)

    postcodes = []
    for pc, acc in sorted(pc_acc.items()):
        streets = sorted(acc["streets"])
        postcodes.append(
            {
                "pc": pc,
                "st": ", ".join(streets[:2]),
                "n": acc["n"],
                "x": int(round(acc["sx"] / acc["n"])),
                "y": int(round(acc["sy"] / acc["n"])),
            }
        )

    conn.close()

    # 7. Canonical businesses & planning applications from db/dregthorpe.db (linked via db/link_gis.py)
    businesses: list[dict[str, Any]] = []
    planning: list[dict[str, Any]] = []
    db_path = ROOT / "db" / "dregthorpe.db"
    if db_path.exists():
        db_conn = sqlite3.connect(db_path)
        try:
            has_emp = db_conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='employers'"
            ).fetchone()
            if has_emp:
                for name, cat, addr, pc, easting, northing, slug in db_conn.execute(
                    """
                    SELECT name, category, address_label, postcode, easting, northing, trader_slug
                    FROM employers
                    WHERE easting IS NOT NULL AND northing IS NOT NULL
                    ORDER BY id
                    """
                ):
                    businesses.append(
                        {
                            "name": name,
                            "cat": cat,
                            "addr": addr or "",
                            "pc": pc or "",
                            "x": int(round(easting - min_x)),
                            "y": int(round(northing - min_y)),
                            "slug": slug or "",
                        }
                    )
            has_plan = db_conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='planning_applications'"
            ).fetchone()
            if has_plan:
                for ref, addr, proposal, status, note, easting, northing in db_conn.execute(
                    """
                    SELECT ref, address, proposal, status, decision_note, easting, northing
                    FROM planning_applications
                    WHERE easting IS NOT NULL AND northing IS NOT NULL
                    ORDER BY id
                    """
                ):
                    planning.append(
                        {
                            "ref": ref,
                            "addr": addr,
                            "prop": proposal,
                            "st": status,
                            "note": note,
                            "x": int(round(easting - min_x)),
                            "y": int(round(northing - min_y)),
                        }
                    )
        finally:
            db_conn.close()

    payload = {
        "origin": [round(min_x, 1), round(min_y, 1)],
        "size": [width, height],
        "woodland": woodland,
        "waterPolys": water_polys,
        "waterLines": water_lines,
        "rail": rail,
        "roads": roads,
        "sites": sites,
        "businesses": businesses,
        "planning": planning,
        "buildings": buildings,
        "postcodes": postcodes,
    }

    header = (
        "/*\n"
        " * DREGTHORPE TOWN COUNCIL — PARISH GIS MAP DATA\n"
        " * GENERATED FROM gis/dregthorpe.gpkg via `python gis/export_map.py`.\n"
        " * Coordinates are British National Grid (EPSG:27700) metres relative to origin.\n"
        " */\n"
        "window.DREGTHORPE_MAP = "
    )
    OUT_PATH.write_text(header + json.dumps(payload, separators=(",", ":")) + ";\n", encoding="utf-8")
    size_kb = OUT_PATH.stat().st_size / 1024.0
    print(
        f"Exported data/map-data.js ({size_kb:.1f} KB): "
        f"{len(roads)} roads, {len(buildings)} buildings, {len(woodland)} woodland, "
        f"{len(water_polys)}+{len(water_lines)} water, {len(rail)} rail, "
        f"{len(sites)} civic sites, {len(postcodes)} postcodes."
    )


if __name__ == "__main__":
    main()
