# -*- coding: utf-8 -*-
"""Appends missing local facts to very short summaries.

"Sinan-G — певец." -> "Sinan-G — певец. Год рождения: 1998 г."

Uses only facts already present in data/facts.parquet.

Run:
  python pipeline/enrich_short_from_facts.py --dry-run
  python pipeline/enrich_short_from_facts.py
"""

import argparse
import os
import re
import shutil
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import duckdb
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parent))
from enrich_content import summary_quality  # noqa: E402
from enrich_wikidata_fallback import guess_kind  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BASE = Path(__file__).resolve().parent.parent
DATA = BASE / "data"
ENTITIES = DATA / "entities.parquet"
BACKUP = DATA / "backups"


def year_of(num, text):
    if text:
        match = re.search(r"(\d{4})", str(text))
        if match:
            return int(match.group(1))
    if num is not None:
        year = int(num)
        if 1000 <= year <= 2100:
            return year
    return None


def number_of(num, text):
    if num is not None:
        return float(num)
    if text:
        match = re.search(r"\d+(?:[.,]\d+)?", str(text).replace(" ", ""))
        if match:
            return float(match.group(0).replace(",", "."))
    return None


def fmt_int(value):
    return str(int(round(value))).replace(",", " ")


def suffix_for(kind, facts):
    parts = []
    if kind == "person":
        birth = year_of(*facts.get(13, (None, None)))
        death = year_of(*facts.get(14, (None, None)))
        if birth:
            parts.append(f"Год рождения: {birth} г.")
        if death:
            parts.append(f"Год смерти: {death} г.")
    elif kind in ("film", "series", "music", "game", "book"):
        release = year_of(*facts.get(12, (None, None)))
        if release:
            parts.append(f"Год выхода: {release} г.")
    elif kind == "place":
        population = number_of(*facts.get(16, (None, None)))
        area = number_of(*facts.get(17, (None, None)))
        if population:
            parts.append(f"Население: {fmt_int(population)} чел.")
        if area:
            parts.append(f"Площадь: {('%g' % area).replace('.', ',')} км²")
    return " ".join(parts)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--samples", type=int, default=15)
    args = parser.parse_args()

    con = duckdb.connect()
    rows = con.sql(f"SELECT id, name, category, summary_ru FROM '{ENTITIES}'").fetchall()
    fact_rows = con.sql(
        f"""SELECT subject_id, property_id, num_val, str_val
            FROM '{DATA / 'facts.parquet'}'
            WHERE property_id IN (12, 13, 14, 16, 17)"""
    ).fetchall()
    con.close()

    facts = defaultdict(dict)
    for subject, prop, num, text in fact_rows:
        facts[subject][prop] = (num, text)

    changes = []
    for eid, name, category, summary in rows:
        text = str(summary or "").strip()
        if not text or len(text) >= 70:
            continue
        if summary_quality(name, category, text) not in ("generic", "tiny"):
            continue
        kind = guess_kind(category)
        if kind not in ("person", "place", "film", "series", "music", "game", "book"):
            continue
        item_facts = dict(facts.get(eid, {}))
        for prop in list(item_facts):
            num, text_val = item_facts[prop]
            if prop in (12, 13, 14):
                year = year_of(num, text_val)
                if year and str(year) in text:
                    item_facts.pop(prop)
                elif prop == 13 and "(род." in text:
                    item_facts.pop(prop)
                elif prop == 14 and "ум." in text:
                    item_facts.pop(prop)
            elif prop in (16, 17):
                value = number_of(num, text_val)
                if value is not None and (fmt_int(value) in text or ("%g" % value) in text):
                    item_facts.pop(prop)
        extra = suffix_for(kind, item_facts)
        if not extra:
            continue
        low = text.lower()
        if any(marker in low for marker in ("год рождения", "год смерти", "год выхода", "население:", "площадь:")):
            continue
        base = text if text.endswith((".", "!", "?", "…")) else text + "."
        new = f"{base} {extra}"
        if len(new) < len(text) + 5:
            continue
        changes.append((eid, str(name), category, text, new))

    print(f"Кандидатов на дополнение фактами: {len(changes):,}")
    for eid, name, category, old, new in changes[: args.samples]:
        print(f"\n#{eid} {name} [{category}]\n  было: {old}\n  стало: {new}")

    if args.dry_run or not changes:
        return

    df = pd.read_parquet(ENTITIES)
    BACKUP.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ENTITIES, BACKUP / f"entities-shortfacts-{datetime.now():%Y%m%d-%H%M%S}.parquet")
    updates = {eid: new for eid, _name, _category, _old, new in changes}
    changed = 0
    for idx, row in enumerate(df.itertuples(index=False)):
        if row.id in updates:
            df.at[idx, "summary_ru"] = updates[row.id]
            changed += 1
    temp = ENTITIES.with_suffix(".parquet.tmp")
    pq.write_table(pa.Table.from_pandas(df, preserve_index=False), temp, compression="zstd", compression_level=19, data_page_size=16 * 1024 * 1024)
    os.replace(temp, ENTITIES)
    print(f"\nЗаписано описаний: {changed:,}")


if __name__ == "__main__":
    main()

