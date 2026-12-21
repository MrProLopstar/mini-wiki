# -*- coding: utf-8 -*-
"""
Conservative category repair from the first sentence of a summary.

Only replaces categories that are clearly placeholder/topic/English when the
article's own first sentence states a concrete role or type.
"""

import argparse
import os
import re
import shutil
import sys
import unicodedata
from collections import Counter
from datetime import datetime
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BASE_DIR = Path(__file__).resolve().parent.parent
ENTITIES = BASE_DIR / "data" / "entities.parquet"
BACKUP = BASE_DIR / "data" / "backups"

TOPIC_CATEGORIES = {
    "экономика / финансы",
    "экономика",
    "история",
    "политика",
    "культура",
    "искусство",
    "спорт",
    "наука и техника",
    "наука и общество",
    "общие знания",
    "творец / деятель",
    "солдат",
    "персоналии",
    "продукция / изделие",
    "тип физического объекта",
    "машина",
    "продуктовая категория",
    "документ",
    "событие",
    "прочее",
    "нет данных",
    "none",
    "null",
    "nan",
}

ROLE_MAP = [
    ("кинорежиссёр", "Кинорежиссёр"),
    ("кинорежиссер", "Кинорежиссёр"),
    ("режиссёр", "Кинорежиссёр"),
    ("режиссер", "Кинорежиссёр"),
    ("актриса", "Актёр"),
    ("актёр", "Актёр"),
    ("актер", "Актёр"),
    ("футболист", "Футболист"),
    ("баскетболист", "Баскетболист"),
    ("хоккеист", "Хоккеист"),
    ("теннисист", "Теннисист"),
    ("волейболист", "Волейболист"),
    ("боксёр", "Боксёр"),
    ("боксер", "Боксёр"),
    ("борец", "Борец"),
    ("пловец", "Пловец"),
    ("велогонщик", "Велогонщик"),
    ("политик", "Политик"),
    ("политический деятель", "Политик"),
    ("государственный деятель", "Политик"),
    ("военный историк", "Учёный"),
    ("военный деятель", "Военнослужащий"),
    ("военачальник", "Военнослужащий"),
    ("певица", "Певец"),
    ("певец", "Певец"),
    ("музыкант", "Музыкант"),
    ("композитор", "Композитор"),
    ("гитарист", "Музыкант"),
    ("пианист", "Музыкант"),
    ("писатель", "Писатель"),
    ("поэт", "Поэт"),
    ("поэтесса", "Поэт"),
    ("драматург", "Драматург"),
    ("художник", "Художник"),
    ("скульптор", "Скульптор"),
    ("фотограф", "Фотограф"),
    ("журналист", "Журналист"),
    ("учёный", "Учёный"),
    ("ученый", "Учёный"),
    ("физик", "Учёный"),
    ("химик", "Учёный"),
    ("биолог", "Учёный"),
    ("математик", "Учёный"),
    ("историк", "Учёный"),
    ("психолог", "Психолог"),
    ("философ", "Философ"),
    ("врач", "Врач"),
    ("инженер", "Инженер"),
    ("архитектор", "Архитектор"),
    ("предприниматель", "Предприниматель"),
    ("бизнесмен", "Предприниматель"),
    ("банкир", "Банкир"),
    ("юрист", "Юрист"),
    ("адвокат", "Юрист"),
    ("судья", "Судья"),
    ("офицер", "Военнослужащий"),
    ("генерал", "Военнослужащий"),
    ("папа", "Папа Римский"),
    ("монарх", "Монарх"),
    ("король", "Монарх"),
    ("королева", "Монарх"),
    ("президент", "Президент"),
    ("тренер", "Тренер"),
    ("спортсмен", "Спортсмен"),
    ("блогер", "Блогер"),
    ("ютубер", "Блогер"),
    ("стример", "Блогер"),
]

TYPE_MAP = [
    (r"\bсражение\b", "Сражение"),
    (r"\bбитва\b", "Сражение"),
    (r"\bподводная лодка\b", "Подводная лодка"),
    (r"\bтелесериал\b", "Телесериал"),
    (r"\bмини-сериал\b", "Телесериал"),
    (r"\bмультсериал\b", "Мультсериал"),
    (r"\bмультфильм\b", "Мультфильм"),
    (r"\bфильм\b", "Фильм"),
    (r"\bкинофильм\b", "Фильм"),
    (r"\bкомпьютерн\w* игра\b", "Компьютерная игра"),
    (r"\bвидеоигр\w*\b", "Компьютерная игра"),
    (r"\bальбом\b", "Музыкальный альбом"),
    (r"\bсингл\b", "Сингл"),
    (r"\bпесня\b", "Сингл"),
    (r"\bроман\b", "Литературное произведение"),
    (r"\bповесть\b", "Литературное произведение"),
    (r"\bкнига\b", "Литературное произведение"),
    (r"\bкомикс\b", "Комикс"),
    (r"\bгород\b", "Город"),
    (r"\bдеревня\b", "Деревня"),
    (r"\bпосёлок\b", "Посёлок"),
    (r"\bпоселок\b", "Посёлок"),
    (r"\bрека\b", "Река"),
    (r"\bозеро\b", "Озеро"),
    (r"\bостров\b", "Остров"),
    (r"\bгора\b", "Гора"),
    (r"\bвулкан\b", "Вулкан"),
    (r"\bгосударство\b", "Государство / Страна"),
    (r"\bстрана\b", "Государство / Страна"),
    (r"\bкомпания\b", "Организация / Компания"),
    (r"\bкорпорация\b", "Организация / Компания"),
    (r"\bорганизация\b", "Организация / Компания"),
    (r"\bпартия\b", "Политическая партия"),
    (r"\bуниверситет\b", "Университет"),
    (r"\bмузей\b", "Музей"),
    (r"\bтеатр\b", "Театр"),
    (r"\bхимическ\w* (соединение|вещество)\b", "Химическое вещество"),
    (r"\bлекарственн\w* (средство|препарат)\b", "Лекарственное средство"),
    (r"\bзвезда\b", "Астрономический объект / Звезда"),
    (r"\bпланета\b", "Планета"),
    (r"\bгалактика\b", "Галактика"),
]

EN_CATEGORY_MAP = [
    ("u-boat", "Подводная лодка"),
    ("submarine", "Подводная лодка"),
    ("election", "Выборы"),
    ("municipality", "Город"),
    ("physicist", "Учёный"),
    ("governing body", "Организация / Компания"),
    ("authority", "Государственный орган"),
    ("agency", "Государственный орган"),
    ("television series", "Телесериал"),
    ("tv series", "Телесериал"),
    ("film", "Фильм"),
    ("album", "Музыкальный альбом"),
    ("song", "Сингл"),
    ("single", "Сингл"),
    ("video game", "Компьютерная игра"),
    ("footballer", "Футболист"),
    ("basketball player", "Баскетболист"),
    ("politician", "Политик"),
    ("actress", "Актёр"),
    ("actor", "Актёр"),
    ("singer", "Певец"),
    ("writer", "Писатель"),
    ("author", "Писатель"),
    ("company", "Организация / Компания"),
    ("organization", "Организация / Компания"),
    ("city", "Город"),
    ("river", "Река"),
    ("island", "Остров"),
    ("species", "Таксон"),
    ("genus", "Таксон"),
]


def map_english_category(category):
    low = str(category or "").strip().lower()
    if not low or has_cyrillic(low):
        return None
    for word, mapped in EN_CATEGORY_MAP:
        if re.search(r"\b" + re.escape(word) + r"\b", low):
            return mapped
    return None


def has_cyrillic(text):
    letters = [ch for ch in str(text) if ch.isalpha()]
    if not letters:
        return False
    cyr = sum(1 for ch in letters if "а" <= ch.lower() <= "я" or ch.lower() == "ё")
    return cyr / len(letters) >= 0.35


def first_after_dash(summary):
    text = str(summary or "").strip()
    for dash in (" — ", " – ", " - "):
        if dash in text:
            return text.split(dash, 1)[1][:180].lower()
    return ""


def infer_category(summary):
    after = first_after_dash(summary)
    if not after:
        return None
    first = re.split(r"(?<=[.!?])\s+", after, maxsplit=1)[0]
    candidates = []
    for order, (word, category) in enumerate(ROLE_MAP):
        match = re.search(r"\b" + re.escape(word) + r"\b", first)
        if match:
            candidates.append((match.start(), 0, order, category))
    for order, (pattern, category) in enumerate(TYPE_MAP):
        match = re.search(pattern, first)
        if match:
            candidates.append((match.start(), 1, order, category))
    if not candidates:
        return None
    return min(candidates, key=lambda item: (item[0], item[1], item[2]))[3]


def is_repairable(category):
    low = str(category or "").strip().lower()
    if not low or low in TOPIC_CATEGORIES:
        return True
    if not has_cyrillic(low):
        return True
    return False


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--samples", type=int, default=15)
    args = parser.parse_args()

    df = pd.read_parquet(ENTITIES)
    changes = []
    counts = Counter()
    for idx, row in enumerate(df.itertuples(index=False)):
        if args.limit and len(changes) >= args.limit:
            break
        if not is_repairable(row.category):
            continue
        inferred = map_english_category(row.category) or infer_category(row.summary_ru)
        if not inferred:
            continue
        if str(row.category or "").strip() == inferred:
            continue
        changes.append((idx, int(row.id), str(row.name), str(row.category), inferred))
        counts[inferred] += 1

    print(f"Кандидатов на исправление категории: {len(changes):,}")
    for cat, cnt in counts.most_common():
        print(f"  {cat:<28} {cnt:,}")
    for idx, eid, name, old, new in changes[: args.samples]:
        print(f"\n#{eid} {name}\n  было: {old}\n  стало: {new}")

    if args.dry_run or not changes:
        return

    BACKUP.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ENTITIES, BACKUP / f"entities-categories-{datetime.now():%Y%m%d-%H%M%S}.parquet")
    for idx, _eid, _name, _old, new in changes:
        df.at[idx, "category"] = new

    temp = ENTITIES.with_suffix(".parquet.tmp")
    pq.write_table(pa.Table.from_pandas(df, preserve_index=False), temp, compression="zstd", compression_level=19, data_page_size=16 * 1024 * 1024)
    os.replace(temp, ENTITIES)
    print(f"\nЗаписано. Исправлено категорий: {len(changes):,}")


if __name__ == "__main__":
    main()

