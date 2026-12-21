# -*- coding: utf-8 -*-
"""Repairs seven namesake false positives applied during the Latin pass.

Summaries are taken from the pre-apply backup; categories are corrected
where the wrong intro had changed them.
"""

import gzip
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
ENTITIES = BASE / "data" / "entities.parquet"
CACHE = BASE / "data" / "wiki_cache.jsonl.gz"
CACHE_LEGACY = BASE / "data" / "wiki_cache.jsonl"
BACKUP = BASE / "data" / "backups"
PRE_APPLY = BACKUP / "entities-20261130-030507.parquet"

CATEGORY_FIX = {
    1559: "Писатель",
    477101: "Политик",
}

SUMMARY_OVERRIDE = {
    477101: "Кужугет Сереевич Шойгу — отец Сергея Шойгу.",
}

BAD_NAMES = {
    "Элизабет Смарт",
    "Мария Фёдоровна",
    "Даниель Дюбуа",
    "Анна Франк",
    "Халид ибн Мухаммад Аль Сауд",
    "Джон Малкольм",
    "Кужугет Сереевич Шойгу",
}


def main():
    pre = pd.read_parquet(PRE_APPLY, columns=["id", "summary_ru"]).set_index("id")
    df = pd.read_parquet(ENTITIES)

    for eid, name in [
        (1887, "Элизабет Смарт"),
        (9262, "Мария Фёдоровна"),
        (4943, "Даниель Дюбуа"),
        (1559, "Анна Франк"),
        (382442, "Халид ибн Мухаммад Аль Сауд"),
        (346464, "Джон Малкольм"),
        (477101, "Кужугет Сереевич Шойгу"),
    ]:
        mask = df["id"] == eid
        if not mask.any():
            print(f"! нет сущности {eid}")
            continue
        if eid in SUMMARY_OVERRIDE:
            summary = SUMMARY_OVERRIDE[eid]
        elif eid in pre.index:
            summary = str(pre.loc[eid, "summary_ru"])
        else:
            continue
        df.loc[mask, "summary_ru"] = summary
        if eid in CATEGORY_FIX:
            df.loc[mask, "category"] = CATEGORY_FIX[eid]
        print(f"#{eid} {name}: {summary[:100]}")

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    shutil.copy2(ENTITIES, BACKUP / f"entities-namesakefix-{stamp}.parquet")
    temp = ENTITIES.with_suffix(".parquet.tmp")
    pq.write_table(pa.Table.from_pandas(df, preserve_index=False), temp, compression="zstd", compression_level=19, data_page_size=16 * 1024 * 1024)
    os.replace(temp, ENTITIES)

    cache_path = CACHE if CACHE.exists() else CACHE_LEGACY
    shutil.copy2(cache_path, BACKUP / f"wiki_cache-{stamp}.jsonl.gz")
    lines, changed = [], 0
    opener = gzip.open if cache_path.suffix == ".gz" else open
    with opener(cache_path, "rt", encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            record = json.loads(line)
            if record.get("name") in BAD_NAMES and "|search" in str(record.get("key", "")):
                record["status"] = "search_miss"
                record["title"] = ""
                record["extract"] = ""
                changed += 1
            lines.append(json.dumps(record, ensure_ascii=False))
    temp = cache_path.with_name(cache_path.name + ".tmp")
    writer = gzip.open if cache_path.suffix == ".gz" else open
    with writer(temp, "wt", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    os.replace(temp, cache_path)
    print(f"Кэш: помечено промахами {changed} записей")


if __name__ == "__main__":
    main()

