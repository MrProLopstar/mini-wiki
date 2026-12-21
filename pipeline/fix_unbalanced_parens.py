# -*- coding: utf-8 -*-
"""Balances parentheses in summaries that were truncated mid-parenthetical.

Two cases:
  * extra "("  -> truncate at the first unmatched "(";
  * extra ")"  -> drop the stray closing parentheses.

Run:
  python pipeline/fix_unbalanced_parens.py --dry-run
  python pipeline/fix_unbalanced_parens.py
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


def unmatched_positions(text):
    stack, stray_close = [], []
    for index, ch in enumerate(text):
        if ch == "(":
            stack.append(index)
        elif ch == ")":
            if stack:
                stack.pop()
            else:
                stray_close.append(index)
    return stack, stray_close


def balance(text):
    original = str(text or "").strip()
    if not original or original.count("(") == original.count(")"):
        return None

    stack, stray_close = unmatched_positions(original)
    current = original
    if stray_close:
        current = "".join(ch for i, ch in enumerate(original) if i not in set(stray_close))
        stack, _ = unmatched_positions(current)

    if stack:
        current = current.rstrip(" .,;:—-")
        if current and current[-1].isalnum():
            current += "…"
        current += ")" * len(stack) + "."

    current = re.sub(r"\s+", " ", current).strip()
    if current and current[-1] not in ".!?…":
        current += "."
    return current if current != original else None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--samples", type=int, default=15)
    args = parser.parse_args()

    df = pd.read_parquet(ENTITIES)
    changes = []
    for idx, row in enumerate(df.itertuples(index=False)):
        new = balance(row.summary_ru)
        if not new:
            continue
        changes.append((idx, int(row.id), str(row.name), str(row.summary_ru), new))

    print(f"Кандидатов на балансировку скобок: {len(changes):,}")
    for _idx, eid, name, old, new in changes[: args.samples]:
        print(f"\n#{eid} {name}\n  было: {old[:130]}\n  стало: {new[:130]}")

    if args.dry_run or not changes:
        return

    BACKUP.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ENTITIES, BACKUP / f"entities-parens-{datetime.now():%Y%m%d-%H%M%S}.parquet")
    for idx, _eid, _name, _old, new in changes:
        df.at[idx, "summary_ru"] = new

    temp = ENTITIES.with_suffix(".parquet.tmp")
    pq.write_table(pa.Table.from_pandas(df, preserve_index=False), temp, compression="zstd", compression_level=19, data_page_size=16 * 1024 * 1024)
    os.replace(temp, ENTITIES)
    print(f"\nЗаписано. Исправлено описаний: {len(changes):,}")


if __name__ == "__main__":
    main()

