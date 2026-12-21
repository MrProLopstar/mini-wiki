# -*- coding: utf-8 -*-
"""Applies hand-written article overrides from data/manual_overrides.json.

Each entry must match an existing entity by id and exact name; category
and/or summary are replaced. The table is repacked with the same layout
as repack_data.py so compression stays optimal.

Run:
  python pipeline/apply_manual_overrides.py --dry-run
  python pipeline/apply_manual_overrides.py
"""

import argparse
import json
import os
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
DATA = BASE / "data"
ENTITIES = DATA / "entities.parquet"
OVERRIDES = DATA / "manual_overrides.json"
BACKUP = DATA / "backups"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", default=str(OVERRIDES))
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--samples", type=int, default=10)
    args = parser.parse_args()

    overrides = json.loads(Path(args.file).read_text(encoding="utf-8"))
    df = pd.read_parquet(ENTITIES)
    index = {int(row.id): idx for idx, row in df.iterrows()}

    changes = []
    errors = []
    for entry in overrides:
        eid = int(entry["id"])
        idx = index.get(eid)
        if idx is None:
            errors.append(f"#{eid}: нет сущности")
            continue
        old_name = str(df.at[idx, "name"])
        expected_names = {entry["name"], entry.get("new_name", entry["name"])}
        if old_name not in expected_names:
            errors.append(f"#{eid}: имя не совпадает ({old_name!r} != {entry['name']!r})")
            continue
        new_name = str(entry.get("new_name", old_name))
        old_category = str(df.at[idx, "category"] or "")
        old_summary = str(df.at[idx, "summary_ru"] or "")
        new_category = entry.get("category", old_category)
        new_summary = entry.get("summary", old_summary)
        if new_name == old_name and new_category == old_category and new_summary == old_summary:
            continue
        changes.append(
            (idx, eid, old_name, new_name, old_category, new_category, old_summary, new_summary)
        )

    if errors:
        for line in errors:
            print("!", line)
        raise SystemExit(f"Ошибок в manual_overrides.json: {len(errors)}")

    print(f"Записей в файле: {len(overrides)}; изменений: {len(changes)}")
    for idx, eid, old_name, new_name, old_cat, new_cat, old_sum, new_sum in changes[: args.samples]:
        print(f"\n#{eid} {old_name}")
        if old_name != new_name:
            print(f"  имя: {old_name!r} -> {new_name!r}")
        if old_cat != new_cat:
            print(f"  категория: {old_cat!r} -> {new_cat!r}")
        if old_sum != new_sum:
            print(f"  было:  {old_sum[:130]}")
            print(f"  стало: {new_sum[:160]}")

    if args.dry_run or not changes:
        return

    BACKUP.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    shutil.copy2(ENTITIES, BACKUP / f"entities-manual-{stamp}.parquet")

    for idx, _eid, _old_name, new_name, _old_cat, new_cat, _old_sum, new_sum in changes:
        df.at[idx, "name"] = new_name
        df.at[idx, "category"] = new_cat
        df.at[idx, "summary_ru"] = new_sum

    ordered = df.sort_values(["category", "id"], kind="stable").reset_index(drop=True)
    temp = ENTITIES.with_suffix(".parquet.tmp")
    pq.write_table(
        pa.Table.from_pandas(ordered, preserve_index=False),
        temp,
        compression="zstd",
        compression_level=19,
        data_page_size=16 * 1024 * 1024,
    )

    check = pd.read_parquet(temp)
    check_index = {int(row.id): idx for idx, row in check.iterrows()}
    for _idx, eid, _old_name, new_name, _old_cat, new_cat, _old_sum, new_sum in changes:
        ridx = check_index[eid]
        if (
            str(check.at[ridx, "name"]) != new_name
            or str(check.at[ridx, "category"]) != new_cat
            or str(check.at[ridx, "summary_ru"]) != new_sum
        ):
            temp.unlink(missing_ok=True)
            raise SystemExit(f"#{eid}: проверка после записи не пройдена")

    os.replace(temp, ENTITIES)
    print(f"\nЗаписано изменений: {len(changes)}; всего записей: {len(overrides)}")
    print(f"Бэкап: {BACKUP / f'entities-manual-{stamp}.parquet'}")


if __name__ == "__main__":
    main()
