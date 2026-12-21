# -*- coding: utf-8 -*-
"""One-off repair for three search false positives from the Latin pass.

Restores factual manual summaries, fixes categories, and marks the bad
search-cache records as misses so later applies do not reuse them.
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

FIXES = {
    450426: (
        "Музыкальный сервис",
        "Nintendo Music — мобильное приложение и музыкальный сервис Nintendo "
        "для прослушивания саундтреков игр.",
    ),
    513113: (
        "Сингл",
        "«We Belong» — песня американской певицы Пат Беннитар, выпущенная в 1984 году.",
    ),
    132726: (
        "Газета",
        "Le Siècle — французская ежедневная газета, выходившая в 1836–1939 годах.",
    ),
}

BAD_NAMES = {"Nintendo Music", "We Belong", "Le Siècle"}


def main():
    BACKUP.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")

    df = pd.read_parquet(ENTITIES)
    for eid, (category, summary) in FIXES.items():
        mask = df["id"] == eid
        if not mask.any():
            print(f"! нет сущности {eid}")
            continue
        df.loc[mask, "category"] = category
        df.loc[mask, "summary_ru"] = summary
        print(f"#{eid}: {summary}")

    shutil.copy2(ENTITIES, BACKUP / f"entities-searchfix-{stamp}.parquet")
    temp = ENTITIES.with_suffix(".parquet.tmp")
    pq.write_table(pa.Table.from_pandas(df, preserve_index=False), temp, compression="zstd", compression_level=19, data_page_size=16 * 1024 * 1024)
    os.replace(temp, ENTITIES)

    cache_path = CACHE if CACHE.exists() else CACHE_LEGACY
    if cache_path.exists():
        shutil.copy2(cache_path, BACKUP / f"wiki_cache-{stamp}.jsonl.gz")
        lines = []
        changed = 0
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

    print("Готово.")


if __name__ == "__main__":
    main()

