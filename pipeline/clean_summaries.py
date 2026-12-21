# -*- coding: utf-8 -*-
"""
Light cleanup of entity summaries:
  * removes Russian stress marks (combining acute/grave);
  * removes citation placeholders like [1], […];
  * collapses whitespace.

Does not rewrite content, only normalizes presentation.
"""

import argparse
import os
import re
import shutil
import sys
import unicodedata
from datetime import datetime
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
ENTITIES_PATH = DATA_DIR / "entities.parquet"
BACKUP_DIR = DATA_DIR / "backups"


def clean(text):
    if not isinstance(text, str):
        return text
    text = unicodedata.normalize("NFC", text)
    text = text.replace("\u0301", "").replace("\u0300", "")
    text = text.replace("\u00a0", " ")
    text = text.replace("[…]", "").replace("[...]", "")
    text = re.sub(r"\[\s*…\s*\]", "", text)
    text = re.sub(r"(?<!\s)\[\d+\]", "", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\s*\n\s*", " ", text)
    return text.strip()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()

    df = pd.read_parquet(ENTITIES_PATH)
    changed = 0
    samples = []
    for idx, value in enumerate(df["summary_ru"].tolist()):
        new = clean(value)
        if new != value:
            changed += 1
            if len(samples) < 10:
                samples.append((int(df.at[idx, "id"]), str(value)[:120], str(new)[:120]))
            df.at[idx, "summary_ru"] = new
            if args.limit and changed >= args.limit:
                break

    print(f"Изменено описаний: {changed:,}")
    for eid, old, new in samples:
        print(f"\n#{eid}\n  было: {old}\n  стало: {new}")
    if args.dry_run or not changed:
        return

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = BACKUP_DIR / f"entities-clean-{stamp}.parquet"
    shutil.copy2(ENTITIES_PATH, backup)

    temp = ENTITIES_PATH.with_suffix(".parquet.tmp")
    table = pa.Table.from_pandas(df, preserve_index=False)
    pq.write_table(table, temp, compression="zstd")
    os.replace(temp, ENTITIES_PATH)
    print(f"Записано. Бэкап: {backup}")


if __name__ == "__main__":
    main()
