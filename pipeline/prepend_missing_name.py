# -*- coding: utf-8 -*-
"""Prepends the missing article name to descriptions that start with a definition.

"Тринидадская певица, рэперша… — певица."  ->  "Ники Минаж — тринидадская певица, рэперша…"

Only rewrites summaries where:
  * the name is absent from the first part,
  * the tail after the dash is a short lowercase type phrase,
  * the first part is not a subordinate clause.

Run:
  python pipeline/prepend_missing_name.py --dry-run
  python pipeline/prepend_missing_name.py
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

BASE = Path(__file__).resolve().parent.parent
ENTITIES = BASE / "data" / "entities.parquet"
BACKUP = BASE / "data" / "backups"

CLAUSE_MARKERS = (
    " как ", " который", " которая", " которые", " которого", " что ",
    " если ", " когда ", " поскольку ", " хотя ",
)
BAD_FIRST_START = ("как ", "когда ", "если ", "по ", "при ", "для ", "в ", "во ")


def norm(text):
    return re.sub(r"\s+", " ", str(text or "").lower()).strip().strip(".")


def rewrite(name, summary):
    text = str(summary or "").strip()
    name = str(name or "").strip()
    if not text or not name or " — " not in text:
        return None
    if norm(text).startswith(norm(name)):
        return None

    first, second = text.split(" — ", 1)
    first = first.strip()
    second = second.strip().rstrip(".")
    low_first = first.lower()
    if "(" in first or ")" in first or not (12 <= len(first) <= 300):
        return None
    if any(marker in f" {low_first} " for marker in CLAUSE_MARKERS):
        return None
    if low_first.startswith(BAD_FIRST_START) or first.endswith(","):
        return None
    if second.count(",") > 0 or any(ch.isdigit() for ch in second) or len(second) > 40:
        return None
    if not second[:1].islower() or len(second.split()) > 5:
        return None

    tokens = [token for token in re.findall(r"[a-zа-яё0-9-]+", norm(name)) if len(token) >= 3]
    if any(token in low_first for token in tokens):
        return None

    body = first[:1].lower() + first[1:]
    body = body.rstrip(".")
    result = f"{name} — {body}."
    return result if len(result) >= 25 else None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--samples", type=int, default=20)
    args = parser.parse_args()

    df = pd.read_parquet(ENTITIES)
    changes = []
    for idx, row in enumerate(df.itertuples(index=False)):
        new = rewrite(row.name, row.summary_ru)
        if not new or new == row.summary_ru:
            continue
        changes.append((idx, int(row.id), str(row.name), str(row.summary_ru), new))

    print(f"Кандидатов на добавление имени: {len(changes):,}")
    for _idx, eid, name, old, new in changes[: args.samples]:
        print(f"\n#{eid} {name}\n  было: {old[:140]}\n  стало: {new[:140]}")

    if args.dry_run or not changes:
        return

    BACKUP.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ENTITIES, BACKUP / f"entities-prepend-{datetime.now():%Y%m%d-%H%M%S}.parquet")
    for idx, _eid, _name, _old, new in changes:
        df.at[idx, "summary_ru"] = new

    temp = ENTITIES.with_suffix(".parquet.tmp")
    pq.write_table(pa.Table.from_pandas(df, preserve_index=False), temp, compression="zstd", compression_level=19, data_page_size=16 * 1024 * 1024)
    os.replace(temp, ENTITIES)
    print(f"\nЗаписано. Исправлено описаний: {len(changes):,}")


if __name__ == "__main__":
    main()

