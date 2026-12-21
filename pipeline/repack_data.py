# -*- coding: utf-8 -*-
"""Repacks parquet files for better compression without changing data.

Entities are sorted by category, which groups similar rows and lets ZSTD
compress the text column much better. Other tables are sorted by their keys.

Run:
  python pipeline/repack_data.py
"""

import argparse
import os
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BASE = Path(__file__).resolve().parent.parent
DATA = BASE / "data"
BACKUP = DATA / "backups"

FILES = {
    "entities": {
        "sort": ["category", "id"],
        "page": 16 * 1024 * 1024,
    },
    "links": {
        "sort": ["source_id", "relation_id", "target_id"],
        "page": 1 * 1024 * 1024,
    },
    "facts": {
        "sort": ["subject_id", "property_id", "target_id"],
        "page": 2 * 1024 * 1024,
    },
    "schematics": {
        "sort": ["id"],
        "page": 1 * 1024 * 1024,
    },
}


def repack(name, config):
    path = DATA / f"{name}.parquet"
    if not path.exists():
        return
    before = os.path.getsize(path)
    frame = pd.read_parquet(path)
    ordered = frame.sort_values(config["sort"], kind="stable").reset_index(drop=True)

    temp = path.with_suffix(".parquet.tmp")
    started = time.time()
    pq.write_table(
        pa.Table.from_pandas(ordered, preserve_index=False),
        temp,
        compression="zstd",
        compression_level=19,
        data_page_size=config["page"],
    )

    check = pd.read_parquet(temp).reset_index(drop=True)
    if len(check) != len(ordered) or not check.equals(ordered):
        temp.unlink(missing_ok=True)
        raise SystemExit(f"{name}: проверка целостности не пройдена")

    BACKUP.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, BACKUP / f"repack-{datetime.now():%Y%m%d-%H%M%S}-{name}.parquet")
    os.replace(temp, path)
    after = os.path.getsize(path)
    print(
        f"{name:11} {before/1048576:7.2f} -> {after/1048576:7.2f} МБ "
        f"({(1-after/before)*100:5.1f}%)  {time.time()-started:5.1f} c"
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("tables", nargs="*", choices=list(FILES))
    args = parser.parse_args()
    for name in args.tables or list(FILES):
        repack(name, FILES[name])


if __name__ == "__main__":
    main()
