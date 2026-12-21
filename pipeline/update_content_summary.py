# -*- coding: utf-8 -*-
"""Rebuilds data/content_summary.json from the current parquet files.

Run after any content apply or schematic batch:
  python pipeline/update_content_summary.py
"""

import gzip
import json
import os
import sys
import time
from collections import Counter
from pathlib import Path

import duckdb
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from enrich_content import summary_quality  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BASE_DIR = Path(__file__).resolve().parent.parent
DATA = BASE_DIR / "data"
OUT = DATA / "content_summary.json"


def cache_records():
    gz = DATA / "wiki_cache.jsonl.gz"
    raw = DATA / "wiki_cache.jsonl"
    path = gz if gz.exists() else raw
    if not path.exists():
        return 0
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as handle:
        return sum(1 for line in handle if line.strip())


def main():
    df = pd.read_parquet(DATA / "entities.parquet", columns=["id", "name", "category", "summary_ru"])
    qualities = Counter(
        summary_quality(name, category, summary)
        for name, category, summary in zip(df["name"], df["category"], df["summary_ru"])
    )

    con = duckdb.connect()
    schemas, schemas_dsl = con.sql(
        f"""SELECT count(*), count(*) FILTER (WHERE length(coalesce(vector_dsl,'')) > 0)
            FROM '{DATA / 'schematics.parquet'}'"""
    ).fetchall()[0]

    summary = {
        "generated": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "entities": int(len(df)),
        "rich_120plus": int((df["summary_ru"].fillna("").str.len() >= 120).sum()),
        "weak_candidates_left": int(
            sum(qualities[q] for q in ("synthetic", "tautology", "tiny", "generic"))
        ),
        "weak_by_quality": {
            q: int(qualities[q]) for q in ("generic", "tiny", "synthetic", "tautology")
        },
        "synthetic_link_lists": int(
            df["summary_ru"].fillna("").str.contains("Связан со статьями:|Входит в смысловой контекст", regex=True).sum()
        ),
        "schematics": int(schemas),
        "schematics_with_dsl": int(schemas_dsl),
        "wiki_cache_records": cache_records(),
        "entities_mb": round(os.path.getsize(DATA / "entities.parquet") / (1024 * 1024), 1),
        "schematics_kb": round(os.path.getsize(DATA / "schematics.parquet") / 1024, 1),
    }

    OUT.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
