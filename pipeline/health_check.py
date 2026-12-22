# -*- coding: utf-8 -*-
"""Quick integrity check for the mini-wiki data directory."""

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import duckdb

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BASE = Path(__file__).resolve().parent.parent
DATA = BASE / "data"


def main():
    con = duckdb.connect()
    failures = []

    entities = con.sql(
        f"""SELECT count(*), count(distinct id), count(distinct name),
                   count(*) FILTER (WHERE summary_ru IS NULL OR trim(summary_ru)='')
            FROM '{DATA / 'entities.parquet'}'"""
    ).fetchall()[0]
    print(f"entities: {entities[0]:,}, unique ids: {entities[1]:,}, unique names: {entities[2]:,}, empty: {entities[3]}")
    if entities[1] != entities[0]:
        failures.append("duplicate entity ids")
    if entities[3]:
        failures.append("empty summaries")

    synthetic = con.sql(
        f"SELECT count(*) FROM '{DATA / 'entities.parquet'}' "
        "WHERE summary_ru LIKE '%Связан со статьями:%' OR summary_ru LIKE '%Входит в смысловой контекст%'"
    ).fetchall()[0][0]
    print(f"synthetic link-lists: {synthetic:,}")

    overrides_path = DATA / "manual_overrides.json"
    if overrides_path.exists():
        overrides = json.loads(overrides_path.read_text(encoding="utf-8"))
        override_ids = [int(item["id"]) for item in overrides]
        duplicates = len(override_ids) - len(set(override_ids))
        db_names = {
            int(eid): str(name)
            for eid, name in con.sql(
                f"SELECT id, name FROM '{DATA / 'entities.parquet'}' WHERE id IN ({','.join(map(str, override_ids))})"
            ).fetchall()
        }
        mismatches = [
            eid
            for eid, item in ((int(x["id"]), x) for x in overrides)
            if db_names.get(eid) not in {item["name"], item.get("new_name", item["name"])}
        ]
        print(f"manual overrides: {len(overrides):,}; duplicates: {duplicates}; name mismatches: {len(mismatches)}")
        if duplicates:
            failures.append("duplicate manual override ids")
        if mismatches:
            failures.append(f"manual override name mismatches: {mismatches[:5]}")

    links = con.sql(f"SELECT count(*) FROM '{DATA / 'links.parquet'}'").fetchall()[0][0]
    facts = con.sql(f"SELECT count(*) FROM '{DATA / 'facts.parquet'}'").fetchall()[0][0]
    print(f"links: {links:,}; facts: {facts:,}")

    orphans = con.sql(
        f"""SELECT
            (SELECT count(*) FROM '{DATA / 'links.parquet'}' l
             LEFT JOIN '{DATA / 'entities.parquet'}' e ON e.id=l.target_id WHERE e.id IS NULL),
            (SELECT count(*) FROM '{DATA / 'facts.parquet'}' f
             LEFT JOIN '{DATA / 'entities.parquet'}' e ON e.id=f.subject_id WHERE e.id IS NULL)"""
    ).fetchall()[0]
    print(f"orphan links: {orphans[0]}; orphan facts: {orphans[1]}")
    if orphans[0] or orphans[1]:
        failures.append("orphan links/facts")

    schemas = con.sql(
        f"""SELECT count(*), count(distinct entity_id),
                   count(*) FILTER (WHERE length(coalesce(vector_dsl,''))>0)
            FROM '{DATA / 'schematics.parquet'}'"""
    ).fetchall()[0]
    print(f"schematics: {schemas[0]:,}; unique entities: {schemas[1]:,}; with DSL: {schemas[2]:,}")
    if schemas[0] != schemas[1]:
        failures.append("duplicate schematic entity ids")

    bad_svg = []
    for sid, title, svg in con.sql(
        f"SELECT id, title, svg_vector FROM '{DATA / 'schematics.parquet'}'"
    ).fetchall():
        try:
            ET.fromstring(svg or "")
        except Exception:
            bad_svg.append((sid, title))
    print(f"invalid SVG: {len(bad_svg)}")
    if bad_svg:
        failures.append(f"invalid SVG: {bad_svg[:3]}")

    for name in ("schematic_gallery.html",):
        path = DATA / name
        print(f"{name}: {'ok' if path.exists() else 'missing'} ({path.stat().st_size if path.exists() else 0} bytes)")

    print("\n" + ("FAIL: " + "; ".join(failures) if failures else "OK: база и схемы согласованы"))
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
