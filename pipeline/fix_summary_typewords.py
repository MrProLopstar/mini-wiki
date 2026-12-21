# -*- coding: utf-8 -*-
"""Repairs the type word in generated summaries: "U-2513 — сражение." → "U-2513 — подводная лодка."

Only touches the first "NAME — TYPE." fragment and only when the entity category
is a concrete type while the summary type word is generic or English.

Run after a content apply:
  python pipeline/fix_summary_typewords.py --dry-run
  python pipeline/fix_summary_typewords.py
"""

import argparse
import os
import re
import shutil
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fix_categories_from_summary import EN_CATEGORY_MAP, ROLE_MAP, TYPE_MAP  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BASE_DIR = Path(__file__).resolve().parent.parent
ENTITIES = BASE_DIR / "data" / "entities.parquet"
BACKUP = BASE_DIR / "data" / "backups"

CONCRETE = {category for _word, category in ROLE_MAP}
CONCRETE |= {category for _pattern, category in TYPE_MAP}
CONCRETE |= {category for _word, category in EN_CATEGORY_MAP}
CONCRETE |= {"Сражение", "Государственный орган", "Выборы", "Подводная лодка"}

GENERIC_TYPEWORDS = {
    "персоналия",
    "событие",
    "сражение",
    "битва",
    "военный конфликт / битва",
    "творец / деятель",
    "тип процесса",
    "тип клетки",
    "тип программного обеспечения",
    "наука и техника",
    "наука и общество",
    "история",
    "политика",
    "культура",
    "экономика / финансы",
    "техника и технологии",
    "тип физического объекта",
    "тип анатомической системы",
    "жизнедеятельность",
    "физика",
    "химия",
    "биология",
}

TYPEWORD_RE = re.compile(
    r"^(?P<head>[^()]{1,140}?) — (?P<typeword>[A-Za-zА-Яа-яЁё][A-Za-zА-Яа-яЁё /-]{0,59})\.(?P<tail>.*)$",
    re.S,
)


def norm(text):
    return str(text or "").strip().lower()


def looks_like_typeword(text):
    words = str(text or "").split()
    return 0 < len(words) <= 6 and not any(ch.isdigit() for ch in str(text))


def needs_repair(typeword, category):
    tw = norm(typeword)
    cat = str(category or "").strip()
    if not tw or cat not in CONCRETE or not looks_like_typeword(tw):
        return False
    has_cyr = any("а" <= ch.lower() <= "я" or ch.lower() == "ё" for ch in tw)
    if has_cyr:
        if tw not in GENERIC_TYPEWORDS:
            return False
    elif len(tw) < 4:
        return False
    new = cat.lower()
    return new != tw


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--samples", type=int, default=15)
    args = parser.parse_args()

    df = pd.read_parquet(ENTITIES)
    changes = []
    counts = Counter()
    skip_prefixes = (
        "list of", "suicide of", "history of", "timeline of", "index of",
        "список", "история", "хронология",
    )
    for idx, row in enumerate(df.itertuples(index=False)):
        if args.limit and len(changes) >= args.limit:
            break
        if str(row.name or "").strip().lower().startswith(skip_prefixes):
            continue
        match = TYPEWORD_RE.match(str(row.summary_ru or ""))
        if not match:
            continue
        typeword = match.group("typeword").strip()
        if not needs_repair(typeword, row.category):
            continue
        new_type = str(row.category).strip().lower()
        summary = (
            f"{match.group('head')} — {new_type}.{match.group('tail')}"
        )
        changes.append((idx, int(row.id), str(row.name), typeword, new_type, summary))
        counts[(typeword, new_type)] += 1

    print(f"Кандидатов на замену типа в описании: {len(changes):,}")
    for (old, new), cnt in counts.most_common(15):
        print(f"  {old!r} -> {new!r}: {cnt:,}")
    for _idx, eid, name, old, new, summary in changes[: args.samples]:
        print(f"\n#{eid} {name}\n  было: «{old}»\n  стало: «{new}»\n  {summary[:160]}")

    if args.dry_run or not changes:
        return

    BACKUP.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ENTITIES, BACKUP / f"entities-typewords-{datetime.now():%Y%m%d-%H%M%S}.parquet")
    for idx, _eid, _name, _old, _new, summary in changes:
        df.at[idx, "summary_ru"] = summary

    temp = ENTITIES.with_suffix(".parquet.tmp")
    pq.write_table(pa.Table.from_pandas(df, preserve_index=False), temp, compression="zstd", compression_level=19, data_page_size=16 * 1024 * 1024)
    os.replace(temp, ENTITIES)
    print(f"\nЗаписано. Исправлено описаний: {len(changes):,}")


if __name__ == "__main__":
    main()

