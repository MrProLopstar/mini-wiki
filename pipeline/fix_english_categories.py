# -*- coding: utf-8 -*-
"""Replaces English categories with the Russian type phrase from the summary.

"Baseball league" + "Лига пионеров — профессиональная бейсбольная лига…" -> "Профессиональная бейсбольная лига"

Run:
  python pipeline/fix_english_categories.py --dry-run
  python pipeline/fix_english_categories.py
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

BAD_PHRASES = {
    "персоналия", "американский", "британский", "немецкий", "французский",
    "российский", "советский", "японский", "китайский", "итальянский",
    "испанский", "польский", "индийский", "австралийский", "канадский",
    "объект базы знаний",
}

BAD_PARTS = (
    " это ", "явля", "создан", "располож", "представля", "в составе",
    "один из", "одна из", "происход", "использует", "состоит", "входит",
    "список", "викимедиа", "страница значений",
)


def cyr_ratio(text):
    letters = [ch for ch in str(text or "") if ch.isalpha()]
    if not letters:
        return 1.0
    return sum(1 for ch in letters if "\u0400" <= ch <= "\u04ff") / len(letters)


def candidate_phrase(name, category, summary):
    if not category or cyr_ratio(category) >= 0.2:
        return None
    text = str(summary or "")
    match = re.match(r'^[«"]?' + re.escape(str(name)) + r'[»"]? — ([^.]{8,60})\.', text)
    if not match:
        return None
    phrase = match.group(1).strip().rstrip(",")
    low = phrase.lower()
    if cyr_ratio(phrase) < 0.5:
        return None
    if low in BAD_PHRASES or any(part in f" {low} " for part in BAD_PARTS):
        return None
    if not (8 <= len(phrase) <= 40):
        return None
    return phrase[:1].upper() + phrase[1:]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--samples", type=int, default=15)
    args = parser.parse_args()

    df = pd.read_parquet(ENTITIES)
    changes = []
    for idx, row in enumerate(df.itertuples(index=False)):
        new = candidate_phrase(row.name, row.category, row.summary_ru)
        if not new or new == row.category:
            continue
        changes.append((idx, int(row.id), str(row.name), str(row.category), new))

    print(f"Кандидатов на замену английской категории: {len(changes):,}")
    for _idx, eid, name, old, new in changes[: args.samples]:
        print(f"\n#{eid} {name}\n  было: {old}\n  стало: {new}")

    if args.dry_run or not changes:
        return

    BACKUP.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ENTITIES, BACKUP / f"entities-engcat-{datetime.now():%Y%m%d-%H%M%S}.parquet")
    for idx, _eid, _name, _old, new in changes:
        df.at[idx, "category"] = new

    temp = ENTITIES.with_suffix(".parquet.tmp")
    pq.write_table(pa.Table.from_pandas(df, preserve_index=False), temp, compression="zstd", compression_level=19, data_page_size=16 * 1024 * 1024)
    os.replace(temp, ENTITIES)
    print(f"\nЗаписано. Исправлено категорий: {len(changes):,}")


if __name__ == "__main__":
    main()

