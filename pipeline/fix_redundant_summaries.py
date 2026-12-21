# -*- coding: utf-8 -*-
"""Collapses doubled summaries: "Сидр — слабоалкогольный напиток … — слабоалкогольный напиток …."

Run after a content apply:
  python pipeline/fix_redundant_summaries.py --dry-run
  python pipeline/fix_redundant_summaries.py
"""

import argparse
import os
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BASE_DIR = Path(__file__).resolve().parent.parent
ENTITIES = BASE_DIR / "data" / "entities.parquet"
BACKUP = BASE_DIR / "data" / "backups"

SPLIT_RE = re.compile(r"^(?P<first>.{25,400}?) — (?P<second>.{25,400})\.?$", re.S)


def norm(text):
    return re.sub(r"\s+", " ", str(text or "")).strip().lower().strip(".").strip()


def sentence(text):
    text = re.sub(r"\s+", " ", str(text or "")).strip().rstrip(".")
    return text[:1].upper() + text[1:] + "."


def collapse(name, summary):
    match = SPLIT_RE.match(str(summary or "").strip())
    if not match:
        return None
    first = norm(match.group("first"))
    second = norm(match.group("second"))
    if len(first) < 25 or len(second) < 25:
        return None
    name_norm = norm(name)
    if first == name_norm or second == name_norm:
        return None
    if first == second or first.startswith(second):
        return f"{name} — {sentence(match.group('first'))}"
    if second.startswith(first):
        return f"{name} — {sentence(match.group('second'))}"
    return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--samples", type=int, default=15)
    args = parser.parse_args()

    df = pd.read_parquet(ENTITIES)
    changes = []
    for idx, row in enumerate(df.itertuples(index=False)):
        new = collapse(row.name, row.summary_ru)
        if not new:
            continue
        if norm(new) == norm(row.summary_ru):
            continue
        changes.append((idx, int(row.id), str(row.name), str(row.summary_ru), new))

    print(f"Кандидатов на схлопывание повторов: {len(changes):,}")
    for _idx, eid, name, old, new in changes[: args.samples]:
        print(f"\n#{eid} {name}\n  было: {old[:150]}\n  стало: {new[:150]}")

    if args.dry_run or not changes:
        return

    BACKUP.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ENTITIES, BACKUP / f"entities-redundant-{datetime.now():%Y%m%d-%H%M%S}.parquet")
    for idx, _eid, _name, _old, new in changes:
        df.at[idx, "summary_ru"] = new

    temp = ENTITIES.with_suffix(".parquet.tmp")
    pq.write_table(pa.Table.from_pandas(df, preserve_index=False), temp, compression="zstd", compression_level=19, data_page_size=16 * 1024 * 1024)
    os.replace(temp, ENTITIES)
    print(f"\nЗаписано. Схлопнуто описаний: {len(changes):,}")


if __name__ == "__main__":
    main()

