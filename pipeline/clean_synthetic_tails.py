# -*- coding: utf-8 -*-
"""Removes trailing link-list clauses from synthetic summaries.

"X — тип. Связан со статьями: A, B."  ->  "X — тип."

Run:
  python pipeline/clean_synthetic_tails.py --dry-run
  python pipeline/clean_synthetic_tails.py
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

sys.path.insert(0, str(Path(__file__).resolve().parent))
from enrich_content import summary_quality  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BASE = Path(__file__).resolve().parent.parent
ENTITIES = BASE / "data" / "entities.parquet"
BACKUP = BASE / "data" / "backups"

TAIL_RE = re.compile(
    r"\s*(?:"
    r"Связан со статьями"
    r"|Связан со следующими статьями"
    r"|Ассоциирован со следующими статьями энциклопедии"
    r"|Входит в смысловой контекст"
    r"|Связанные статьи"
    r")\s*:.*$",
    re.S | re.I,
)


def clean(summary):
    text = str(summary or "").strip()
    match = TAIL_RE.search(text)
    if not match:
        return None
    head = text[: match.start()].strip()
    if not head or head.endswith(","):
        return None
    return head


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--all", action="store_true", help="обрабатывать все описания, не только synthetic")
    parser.add_argument("--samples", type=int, default=15)
    args = parser.parse_args()

    df = pd.read_parquet(ENTITIES)
    changes = []
    for idx, row in enumerate(df.itertuples(index=False)):
        if not args.all and summary_quality(row.name, row.category, row.summary_ru) != "synthetic":
            continue
        new = clean(row.summary_ru)
        if not new or new == row.summary_ru:
            continue
        changes.append((idx, int(row.id), str(row.name), str(row.summary_ru), new))

    print(f"Кандидатов на очистку хвостов: {len(changes):,}")
    for _idx, eid, name, old, new in changes[: args.samples]:
        print(f"\n#{eid} {name}\n  было: {old[:130]}\n  стало: {new[:130]}")

    if args.dry_run or not changes:
        return

    BACKUP.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ENTITIES, BACKUP / f"entities-synthclean-{datetime.now():%Y%m%d-%H%M%S}.parquet")
    for idx, _eid, _name, _old, new in changes:
        df.at[idx, "summary_ru"] = new

    temp = ENTITIES.with_suffix(".parquet.tmp")
    pq.write_table(pa.Table.from_pandas(df, preserve_index=False), temp, compression="zstd", compression_level=19, data_page_size=16 * 1024 * 1024)
    os.replace(temp, ENTITIES)
    print(f"\nЗаписано. Очищено описаний: {len(changes):,}")


if __name__ == "__main__":
    main()

