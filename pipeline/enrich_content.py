# -*- coding: utf-8 -*-
"""
Content enrichment for mini-wiki.

Modes:
  report  — показать масштаб проблемы и примеры, ничего не менять
  fetch   — скачать интро из русской Википедии в кэш (можно прерывать)
  apply   — собрать описания (wiki -> факты/связи) и записать entities.parquet

Скрипт не трогает полноценные статьи. Он работает только с «плохими» описаниями:
  * синтетические списки «Связан со статьями: ...»;
  * тавтологии «X — X» / «категория — категория»;
  * короткие заглушки без содержания.

Запуск:
  python pipeline/enrich_content.py --mode report
  python pipeline/enrich_content.py --mode fetch --limit 30000 --delay 1.0
  python pipeline/enrich_content.py --mode apply --limit 30000
"""

import argparse
import gzip
import json
import os
import re
import shutil
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from datetime import datetime
from pathlib import Path

import duckdb
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
ENTITIES_PATH = DATA_DIR / "entities.parquet"
FACTS_PATH = DATA_DIR / "facts.parquet"
LINKS_PATH = DATA_DIR / "links.parquet"
REL_TYPES_PATH = DATA_DIR / "relation_types.parquet"
PROPERTIES_PATH = DATA_DIR / "properties.parquet"
TIMELINE_PATH = DATA_DIR / "timeline.parquet"
CACHE_PATH = DATA_DIR / "wiki_cache.jsonl.gz"
CACHE_LEGACY = DATA_DIR / "wiki_cache.jsonl"
BACKUP_DIR = DATA_DIR / "backups"
REPORT_PATH = DATA_DIR / "content_report.json"

WIKI_API = "https://ru.wikipedia.org/w/api.php"
USER_AGENT = (
    "mini-wiki-content-enricher/1.0 "
    "(offline local encyclopedia; contact: local project)"
)

GENERIC_CATEGORIES = {
    "",
    "общие знания",
    "энциклопедическая статья",
    "связанная сущность",
    "понятие",
    "термин",
    "наука и общество",
    "наука и техника",
    "историческое явление / событие",
    "продукция / изделие",
    "тип физического объекта",
    "машина",
    "продуктовая категория",
    "творец / деятель",
    "солдат",
    "персоналии",
    "объект",
    "none",
    "null",
    "nan",
}

BAD_CATEGORY_PREFIXES = (
    "творец / деятель",
    "солдат",
    "продукция / изделие",
    "тип физического объекта",
    "продуктовая категория",
    "наука и техника",
    "наука и общество",
    "общие знания",
)

TYPE_LABEL = {
    "film": "фильм",
    "series": "телесериал",
    "music": "музыкальный релиз",
    "game": "компьютерная игра",
    "book": "литературное произведение",
    "taxon": "биологический таксон",
    "person": "персоналия",
    "place": "населённый пункт",
    "country": "государство",
    "org": "организация",
    "battle": "сражение",
    "chem": "химическое вещество",
    "anatomy": "анатомическая структура",
    "software": "программное обеспечение",
    "vehicle": "транспортное средство",
    "thing": "объект базы знаний",
}

GENERIC_TYPE_LINES = (
    "транспортное средство",
    "сражение",
    "организация",
    "химическое вещество",
    "анатомическая структура",
    "программное обеспечение",
    "биологический таксон",
    "персоналия",
    "объект базы знаний",
)

# Какие категории можно уверенно исправлять, если модель определила тип.
KIND_CATEGORY = {
    "film": "Фильм",
    "series": "Телесериал",
    "music": "Музыкальный альбом",
    "game": "Компьютерная игра",
    "book": "Литературное произведение",
    "taxon": "Таксон",
    "place": "Населённый пункт",
    "country": "Государство / Страна",
    "org": "Организация / Компания",
    "battle": "Сражение",
    "chem": "Химическое вещество",
    "anatomy": "Анатомия",
    "software": "Программное обеспечение",
    "vehicle": "Транспортное средство",
}

STRICT_HINT_KINDS = {
    "film",
    "series",
    "music",
    "game",
    "book",
    "taxon",
    "person",
    "place",
    "country",
    "battle",
    "chem",
    "anatomy",
    "software",
    "vehicle",
}

KIND_HINTS = {
    "film": (
        "фильм",
        "картина",
        "боевик",
        "комедия",
        "драма",
        "триллер",
        "ужас",
        "мелодрама",
        "снят",
        "режисс",
    ),
    "series": ("сериал", "сезон", "эпизод", "телесериал"),
    "music": ("альбом", "сингл", "песня", "группа", "исполнител", "релиз", "трек"),
    "game": ("игра", "игровой", "платформ", "разработчик"),
    "book": ("книга", "роман", "повесть", "произведение", "автор", "издан", "поэма"),
    "taxon": (
        "вид",
        "род",
        "семейство",
        "таксон",
        "растени",
        "животн",
        "бактери",
        "гриб",
        "класс",
    ),
    "person": (
        "род.",
        "родил",
        "актёр",
        "актер",
        "актриса",
        "футболист",
        "теннисист",
        "теннисистка",
        "велогонщик",
        "хоккеист",
        "баскетболист",
        "волейболист",
        "боксёр",
        "боксер",
        "борец",
        "пловец",
        "легкоатлет",
        "вратарь",
        "нападающий",
        "полузащитник",
        "защитник",
        "тренер",
        "игрок",
        "политик",
        "певец",
        "певица",
        "учёный",
        "ученый",
        "писатель",
        "художник",
        "композитор",
        "режиссёр",
        "режиссер",
        "спортсмен",
        "боец",
        "военный",
        "предприниматель",
        "журналист",
    ),
    "place": (
        "город",
        "деревня",
        "посёлок",
        "поселок",
        "населён",
        "населен",
        "район",
        "регион",
        "муниципалитет",
        "административ",
    ),
    "country": ("государство", "страна", "столица", "республика", "монархия"),
    "org": (
        "организац",
        "компани",
        "корпорац",
        "партия",
        "движение",
        "орден",
        "основан",
        "учрежден",
        "предприят",
        "общество",
        "союз",
        "ассоциац",
        "институт",
        "университет",
        "академия",
        "колледж",
        "школа",
        "музей",
        "театр",
        "фонд",
        "центр",
        "лаборатория",
    ),
    "battle": ("сражение", "битва", "война", "конфликт", "армия", "фронт"),
    "chem": (
        "вещество",
        "соединение",
        "элемент",
        "формула",
        "молекул",
        "сплав",
        "материал",
        "минерал",
        "кристалл",
        "кислот",
        "лекарств",
    ),
    "anatomy": ("орган", "анатом", "структура", "ткань", "клетка", "система органов"),
    "software": (
        "программ",
        "язык программирования",
        "приложение",
        "система",
        "алгоритм",
        "протокол",
        "библиотека",
        "фреймворк",
    ),
    "vehicle": (
        "судно",
        "корабль",
        "самолёт",
        "самолет",
        "автомобиль",
        "танк",
        "ракета",
        "поезд",
        "велосипед",
        "вертолёт",
        "вертолет",
        "транспорт",
        "крейсер",
        "линкор",
        "эсминец",
        "фрегат",
        "авианосец",
        "подводная лодка",
        "катер",
        "яхта",
        "пароход",
        "паровоз",
        "локомотив",
        "автобус",
        "грузовик",
        "мотоцикл",
    ),
}

SYNTH_RE = re.compile(r"(связан со статьями|входит в смысловой контекст)", re.I)


# ---------------------------------------------------------------------------
# Data loading
# ---------------------------------------------------------------------------


def load_data():
    con = duckdb.connect()
    entities = pd.read_parquet(ENTITIES_PATH)
    facts_rows = con.sql(
        f"SELECT subject_id, property_id, num_val, str_val FROM '{FACTS_PATH}'"
    ).fetchall()
    link_rows = con.sql(
        f"SELECT source_id, relation_id, target_id FROM '{LINKS_PATH}'"
    ).fetchall()
    rel_rows = con.sql(
        f"SELECT id, code, domain_group, name, reverse_name FROM '{REL_TYPES_PATH}'"
    ).fetchall()
    prop_rows = con.sql(f"SELECT id, name, unit FROM '{PROPERTIES_PATH}'").fetchall()
    timeline_rows = con.sql(
        f"SELECT entity_id, year, display_date FROM '{TIMELINE_PATH}'"
    ).fetchall()
    con.close()

    facts = defaultdict(list)
    for subject_id, prop_id, num, text in facts_rows:
        facts[int(subject_id)].append((int(prop_id), num, text))

    out_links = defaultdict(list)
    in_links = defaultdict(list)
    for source_id, rel_id, target_id in link_rows:
        out_links[int(source_id)].append((int(rel_id), int(target_id)))
        in_links[int(target_id)].append((int(rel_id), int(source_id)))

    rels = {}
    for rel_id, code, group, name, rev in rel_rows:
        rels[int(rel_id)] = {
            "code": code or "",
            "group": group or "",
            "name": clean_rel(name or ""),
            "rev": clean_rel(rev or ""),
        }
    props = {int(pid): (name or "", unit) for pid, name, unit in prop_rows}
    timeline = {int(eid): int(year) for eid, year, _display in timeline_rows}

    return entities, facts, out_links, in_links, rels, props, timeline


# ---------------------------------------------------------------------------
# Text helpers
# ---------------------------------------------------------------------------


def clean_rel(text):
    text = re.sub(r"[^\w\s/–\-—«»(),.:;]", "", text)
    text = " ".join(text.split())
    return text or "связан с"


def norm_text(text):
    text = unicodedata.normalize("NFKD", str(text))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.lower().replace("ё", "е")
    text = re.sub(r"[^a-zа-я0-9]+", " ", text)
    return " ".join(text.split())


def has_cyrillic(text):
    cyr = sum(1 for ch in text if "а" <= ch.lower() <= "я" or ch.lower() == "ё")
    letters = sum(1 for ch in text if ch.isalpha())
    return letters > 0 and cyr / letters >= 0.35


def capitalize(text):
    text = text.strip()
    if not text:
        return text
    return text[0].upper() + text[1:]


def fmt_int(value):
    try:
        return f"{int(round(float(value))):,}".replace(",", " ")
    except Exception:
        return str(value)


def fmt_number(value):
    try:
        number = float(value)
    except Exception:
        return str(value)
    if abs(number - round(number)) < 1e-9:
        return fmt_int(number)
    return f"{number:.2f}".rstrip("0").rstrip(".")


def fmt_year(value):
    if value is None:
        return ""
    if isinstance(value, str):
        match = re.search(r"(-?\d{3,4})", value)
        if not match:
            return ""
        year = int(match.group(1))
    else:
        try:
            year = int(float(value))
        except Exception:
            return ""
    if year > 0:
        return f"{year} г."
    if year < 0:
        return f"{-year} г. до н.э."
    return "0 г."


def date_year(value):
    if value is None:
        return None
    if isinstance(value, str):
        match = re.search(r"(-?\d{3,4})", value)
        return int(match.group(1)) if match else None
    try:
        return int(float(value))
    except Exception:
        return None


def is_generic_category(category):
    return (category or "").strip().lower() in GENERIC_CATEGORIES


def is_bad_category(category):
    cat = (category or "").strip().lower()
    if is_generic_category(cat):
        return True
    return any(cat.startswith(prefix) for prefix in BAD_CATEGORY_PREFIXES)


EN_CATEGORY_REPLACEMENTS = [
    ("south korea", "южнокорейский"),
    ("north korea", "северокорейский"),
    ("united states", "американский"),
    ("great britain", "британский"),
    ("new zealand", "новозеландский"),
    ("south africa", "южноафриканский"),
    ("american", "американский"),
    ("british", "британский"),
    ("english", "английский"),
    ("japanese", "японский"),
    ("colombian", "колумбийский"),
    ("indian", "индийский"),
    ("french", "французский"),
    ("german", "немецкий"),
    ("russian", "российский"),
    ("italian", "итальянский"),
    ("spanish", "испанский"),
    ("chinese", "китайский"),
    ("canadian", "канадский"),
    ("australian", "австралийский"),
    ("brazilian", "бразильский"),
    ("mexican", "мексиканский"),
    ("dutch", "нидерландский"),
    ("swedish", "шведский"),
    ("polish", "польский"),
    ("turkish", "турецкий"),
    ("korean", "корейский"),
    ("tv series", "телесериал"),
    ("television series", "телесериал"),
    ("drama series", "драматический сериал"),
    ("serial killer", "серийный убийца"),
    ("baseball player", "бейсболист"),
    ("basketball player", "баскетболист"),
    ("football player", "футболист"),
    ("footballer", "футболист"),
    ("military officer", "офицер"),
    ("film director", "кинорежиссёр"),
    ("directed by", "режиссёра"),
    ("written by", "автор"),
    ("created by", "создатель"),
    ("based on", "основано на"),
    ("social media personality", "инфлюенсер"),
    ("businesswoman", "предпринимательница"),
    ("tennis player", "теннисист"),
    ("av idol", "идол"),
    ("gravure idol", "идол"),
    ("wife", "жена"),
    ("husband", "муж"),
    ("drug lord", "наркобарон"),
    ("serial killer", "серийный убийца"),
    ("murderer", "убийца"),
    ("gangster", "гангстер"),
    ("terrorist", "террорист"),
    ("criminal", "преступник"),
    ("physicist", "физик"),
    ("chemist", "химик"),
    ("biologist", "биолог"),
    ("mathematician", "математик"),
    ("economist", "экономист"),
    ("researcher", "исследователь"),
    ("professor", "профессор"),
    ("screenwriter", "сценарист"),
    ("producer", "продюсер"),
    ("composer", "композитор"),
    ("photographer", "фотограф"),
    ("presenter", "телеведущий"),
    ("poet", "поэт"),
    ("painter", "художник"),
    ("idol", "идол"),
    ("politician", "политик"),
    ("actress", "актриса"),
    ("actor", "актёр"),
    ("singer", "певец"),
    ("entrepreneur", "предприниматель"),
    ("investor", "инвестор"),
    ("officer", "офицер"),
    ("writer", "писатель"),
    ("director", "режиссёр"),
    ("musician", "музыкант"),
    ("journalist", "журналист"),
    ("lawyer", "юрист"),
    ("scientist", "учёный"),
    ("artist", "художник"),
    ("video game", "компьютерная игра"),
    ("television", "телевидение"),
    ("film", "фильм"),
    ("album", "альбом"),
    ("song", "песня"),    ("company", "компания"),
    ("organization", "организация"),
    ("city", "город"),
    ("village", "деревня"),
    ("river", "река"),
    ("mountain", "гора"),
    ("island", "остров"),
    ("species", "вид"),
    ("genus", "род"),
    ("family", "семейство"),
    ("or program", ""),
    (" and ", " и "),
]


def localize_category(category):
    """Переводит типовые английские категории в русские обозначения."""
    cat = (category or "").strip()
    if not cat or has_cyrillic(cat):
        return cat
    text = cat.lower()
    text = re.sub(r"\([^)]*\)", " ", text)
    text = re.sub(r"\b(19|20)\d{2}\b", " ", text)
    for source, target in EN_CATEGORY_REPLACEMENTS:
        text = text.replace(source, target)
    text = re.sub(r"\b[a-z]{2,}\b", " ", text)
    text = re.sub(r"\b[a-z]+\d+\b", " ", text)
    text = re.sub(r"\b(\w+)\s+и\s+\1\b", r"\1", text)
    text = re.sub(r"\s+([.,;:])", r"\1", text)
    text = re.sub(r"([.,;:])\1+", r"\1", text)
    text = re.sub(r"\s+", " ", text)
    text = text.replace(" ,", ",").strip(" ,;:-")
    return text or cat


ACRONYMS_RU = {
    "сша": "США",
    "ссср": "СССР",
    "рф": "РФ",
    "оон": "ООН",
    "нато": "НАТО",
    "днк": "ДНК",
    "рнк": "РНК",
    "ии": "ИИ",
    "впк": "ВПК",
    "снг": "СНГ",
    "ес": "ЕС",
    "мвф": "МВФ",
    "воз": "ВОЗ",
    "юнеско": "ЮНЕСКО",
}


def fix_acronyms(text):
    if not text:
        return text
    def repl(match):
        word = match.group(0)
        return ACRONYMS_RU.get(word.lower(), word)
    return re.sub(r"\b[а-яё]{2,8}\b", repl, text)


def lower_first(text):
    if not text:
        return text
    return text[:1].lower() + text[1:]


# ---------------------------------------------------------------------------
# Weak-summary detection
# ---------------------------------------------------------------------------


def summary_quality(name, category, summary):
    text = (summary or "").strip()
    if not text:
        return "empty"
    low = text.lower().strip()
    n = (name or "").strip().lower()
    c = (category or "").strip().lower()

    if SYNTH_RE.search(low):
        return "synthetic"
    if len(text) < 25:
        return "tiny"

    core = low.rstrip(".").strip()
    if core == f"{c} — {c}" or core == f"{c} - {c}":
        return "tautology"
    if core.startswith(f"{c} — {c}") or core.startswith(f"{c} - {c}"):
        return "tautology"
    if core == f"{n} — это {c}":
        return "tautology"
    if len(text) < 70 and is_generic_category(c):
        return "generic"
    return "ok"


def is_candidate(name, category, summary):
    return summary_quality(name, category, summary) in {
        "synthetic",
        "tautology",
        "tiny",
        "generic",
    }


# ---------------------------------------------------------------------------
# Kind (type) inference
# ---------------------------------------------------------------------------


def fact_map(facts):
    result = {}
    for pid, num, text in facts:
        result[pid] = (num, text)
    return result


def infer_kind(category, fm, out_ids, in_ids):
    c = localize_category(category).lower()
    text = c

    if "фильм" in c or "кинокартина" in c or 67 in out_ids:
        return "film"
    if 12 in fm and 31 in in_ids and not any(
        w in c for w in ("альбом", "сингл", "игра", "книга", "роман")
    ):
        return "film"
    if "телесериал" in c or "сериал" in c or 18 in fm:
        return "series"
    if any(w in c for w in ("альбом", "сингл", "песня", "музыкальная группа", "музыкальный релиз")):
        return "music"
    if ("игр" in c and any(w in c for w in ("компьютер", "видео", "настоль"))) or 53 in out_ids:
        return "game"
    if any(w in c for w in ("книга", "роман", "повесть", "литератур", "пьеса", "поэма")):
        return "book"
    if 22 in fm or 25 in fm:
        return "book"
    if any(w in c for w in ("таксон", "биологический вид", "биологический род", "семейство", "царство")):
        return "taxon"
    if 13 in fm or 14 in fm:
        return "person"
    if any(
        w in c
        for w in (
            "персонал",
            "актёр",
            "актер",
            "актриса",
            "футболист",
            "бейсболист",
            "баскетболист",
            "хоккеист",
            "теннисист",
            "волейболист",
            "политик",
            "политич",
            "папа",
            "понтифик",
            "наркобарон",
            "преступник",
            "убийца",
            "гангстер",
            "мафиози",
            "террорист",
            "революционер",
            "диктатор",
            "император",
            "царь",
            "принц",
            "принцесса",
            "герцог",
            "граф",
            "барон",
            "полководец",
            "адмирал",
            "маршал",
            "разведчик",
            "шпион",
            "философ",
            "историк",
            "социолог",
            "психолог",
            "деятель",
            "деятельница",
            "сценарист",
            "продюсер",
            "певец",
            "певица",
            "учёный",
            "ученый",
            "писатель",
            "художник",
            "композитор",
            "режиссёр",
            "режиссер",
            "спортсмен",
            "монарх",
            "король",
            "королева",
            "президент",
            "министр",
            "генерал",
            "предприниматель",
            "журналист",
            "бизнесмен",
            "миллиардер",
            "менеджер",
            "директор",
            "основатель",
            "педагог",
            "учитель",
            "преподаватель",
            "офицер",
            "военнослужащий",
            "военачальник",
            "полковник",
            "лейтенант",
            "капитан",
            "сержант",
            "рядовой",
            "матрос",
            "десантник",
            "артиллерист",
            "танкист",
            "снайпер",
            "полицейский",
            "дипломат",
            "юрист",
            "врач",
            "инженер",
            "архитектор",
            "математик",
            "физик",
            "химик",
            "биолог",
            "экономист",
            "банкир",
            "меценат",
            "путешественник",
            "лётчик",
            "летчик",
            "космонавт",
            "астронавт",
            "боксёр",
            "боксер",
            "борец",
            "тренер",
            "судья",
        )
    ):
        return "person"
    if any(
        w in c
        for w in (
            "населён",
            "населен",
            "город",
            "деревня",
            "посёлок",
            "поселок",
            "район",
            "регион",
            "муниципалитет",
            "административ",
        )
    ):
        return "place"
    if 78 in out_ids or any(w in c for w in ("государство", "страна", "республика", "монархия")):
        return "country"
    if 24 in out_ids or 83 in out_ids or any(
        w in c
        for w in (
            "организац",
            "компани",
            "корпорац",
            "партия",
            "движение",
            "орден",
            "бизнес",
            "предприятие",
            "учреждение",
            "церковь",
            "деноминация",
            "религия",
            "конфессия",
            "секта",
            "монастырь",
            "университет",
            "институт",
            "школа",
            "музей",
            "театр",
            "клуб",
            "фонд",
            "союз",
            "ассоциация",
            "федерация",
        )
    ):
        return "org"
    if any(w in c for w in ("битва", "сражен", "военн", "конфликт", "война")) or 23 in out_ids:
        return "battle"
    if 1 in fm or 20 in fm or 21 in fm or any(
        w in c
        for w in ("химическ", "вещество", "элемент", "соединени", "сплав", "материал", "минерал", "кристалл")
    ):
        return "chem"
    if any(w in c for w in ("анатом", "орган", "ткань", "клетка")) or 14 in in_ids:
        return "anatomy"
    if (
        any(
            w in c
            for w in (
                "программ",
                "язык программирования",
                "операционная система",
                "алгоритм",
                "протокол",
                "формат данных",
                "библиотека",
            )
        )
        or 51 in out_ids
        or 52 in out_ids
        or 35 in out_ids
    ):
        return "software"
    if any(
        w in c
        for w in (
            "судно",
            "корабл",
            "самолёт",
            "самолет",
            "автомобиль",
            "танк",
            "ракета",
            "поезд",
            "велосипед",
            "вертолёт",
            "вертолет",
            "транспорт",
            "крейсер",
            "линкор",
            "эсминец",
            "фрегат",
            "авианосец",
            "подводная лодка",
            "катер",
            "яхта",
            "пароход",
            "паровоз",
            "локомотив",
            "автобус",
            "грузовик",
            "мотоцикл",
        )
    ):
        return "vehicle"
    if "тип " in text or "класс " in text or "группа " in text:
        # Классы/типы обычно лучше описывать через «является/подкласс».
        return "thing"
    return "thing"


def type_phrase(name, category, kind):
    cat = fix_acronyms(localize_category(category))
    low = cat.lower()
    if not cat or is_generic_category(cat) or low == (name or "").strip().lower():
        return TYPE_LABEL.get(kind, "объект базы знаний")
    if kind == "film":
        return "фильм"
    if kind == "series":
        return "телесериал"
    if kind == "music" and any(w in low for w in ("альбом", "сингл", "песня")):
        return lower_first(cat)
    if kind == "game":
        return "компьютерная игра"
    if kind == "book":
        return "литературное произведение"
    if kind in ("taxon", "vehicle", "org", "battle", "chem", "anatomy", "software"):
        hints = KIND_HINTS.get(kind, ())
        if cat and not is_generic_category(cat) and any(hint in low for hint in hints):
            if not (kind == "battle" and "история" in low):
                return lower_first(cat)
    if kind == "taxon":
        return "биологический таксон"
    if kind == "person" and any(
        w in low
        for w in (
            "актёр",
            "актер",
            "актриса",
            "футболист",
            "бейсболист",
            "баскетболист",
            "хоккеист",
            "теннисист",
            "волейболист",
            "политик",
            "политич",
            "папа",
            "понтифик",
            "наркобарон",
            "преступник",
            "убийца",
            "гангстер",
            "мафиози",
            "террорист",
            "революционер",
            "диктатор",
            "император",
            "царь",
            "принц",
            "принцесса",
            "герцог",
            "граф",
            "барон",
            "полководец",
            "адмирал",
            "маршал",
            "разведчик",
            "шпион",
            "философ",
            "историк",
            "социолог",
            "психолог",
            "деятель",
            "деятельница",
            "сценарист",
            "продюсер",
            "певец",
            "певица",
            "учёный",
            "ученый",
            "писатель",
            "художник",
            "композитор",
            "режиссёр",
            "режиссер",
            "спортсмен",
            "монарх",
            "король",
            "королева",
            "президент",
            "министр",
            "генерал",
            "предприниматель",
            "журналист",
            "бизнесмен",
            "миллиардер",
            "менеджер",
            "директор",
            "основатель",
            "педагог",
            "учитель",
            "преподаватель",
            "офицер",
            "военнослужащий",
            "военачальник",
            "полковник",
            "лейтенант",
            "капитан",
            "сержант",
            "рядовой",
            "матрос",
            "десантник",
            "артиллерист",
            "танкист",
            "снайпер",
            "полицейский",
            "дипломат",
            "юрист",
            "врач",
            "инженер",
            "архитектор",
            "математик",
            "физик",
            "химик",
            "биолог",
            "экономист",
            "банкир",
            "меценат",
            "путешественник",
            "лётчик",
            "летчик",
            "космонавт",
            "астронавт",
            "боксёр",
            "боксер",
            "борец",
            "тренер",
            "судья",
            "киберспортсмен",
            "исполнитель",
            "идол",
            "блогер",
            "ютубер",
            "стример",
            "инфлюенсер",
            "поэт",
            "поэтесса",
            "драматург",
            "переводчик",
            "гитарист",
            "пианист",
            "скрипач",
            "дирижёр",
            "исследователь",
            "профессор",
        )
    ):
        return lower_first(cat)
    if kind == "place" and any(
        w in low for w in ("город", "деревня", "посёлок", "поселок", "район", "регион", "населён", "населен")
    ):
        return lower_first(cat)
    if kind == "country" and any(w in low for w in ("государство", "страна", "республика")):
        return lower_first(cat)
    if kind == "thing" and cat and not is_generic_category(cat):
        return lower_first(cat)
    return TYPE_LABEL.get(kind, cat.lower())


# ---------------------------------------------------------------------------
# Structured summaries from facts and links
# ---------------------------------------------------------------------------


def names_for(links, rel_id, ent_names, exclude=None, limit=3):
    found = []
    for rid, other_id in links:
        if rid != rel_id or other_id == exclude:
            continue
        name = ent_names.get(other_id)
        if not name or name in found:
            continue
        found.append(name)
        if len(found) >= limit:
            break
    return found


def add_relation(parts, links, rel_id, label, ent_names, eid, limit=3):
    names = names_for(links, rel_id, ent_names, exclude=eid, limit=limit)
    if names:
        parts.append(f"{label}: {', '.join(names)}.")


def fact_value(fm, pid):
    if pid not in fm:
        return None
    num, text = fm[pid]
    if text is not None and str(text).strip():
        return str(text).strip()
    return num


def add_fact(parts, fm, pid, label, unit="", formatter=None, limit=None):
    value = fact_value(fm, pid)
    if value is None:
        return
    if formatter is not None:
        formatted = formatter(value)
    else:
        formatted = fmt_number(value)
    if not formatted:
        return
    suffix = f" {unit}" if unit else ""
    parts.append(f"{label}: {formatted}{suffix}.")


def relation_priority(kind):
    common = [
        (77, "out", "Гражданство"),
        (37, "out", "Профессия"),
        (38, "out", "Сфера деятельности"),
        (67, "out", "Режиссёр"),
        (34, "out", "Автор"),
        (35, "out", "Разработчик"),
        (36, "out", "Издатель"),
        (66, "out", "Жанр"),
        (73, "out", "Страна"),
        (76, "out", "Страна"),
        (78, "out", "Столица"),
        (79, "out", "Расположено в"),
        (61, "out", "Родительский таксон"),
        (62, "out", "Таксономический ранг"),
        (63, "out", "Ареал"),
        (46, "out", "Материал"),
        (47, "out", "Назначение"),
        (48, "out", "Использует технологию"),
        (51, "out", "Язык программирования"),
        (52, "out", "Операционная система"),
        (53, "out", "Платформа"),
        (31, "out", "Изобретения / труды"),
        (32, "out", "Изобретатель"),
        (33, "out", "Создатель"),
        (39, "out", "Награды"),
        (40, "out", "Организация"),
        (24, "out", "Основатель"),
        (83, "out", "Штаб-квартира"),
        (25, "out", "Должность"),
        (26, "out", "Партия"),
        (23, "out", "Конфликт"),
        (29, "out", "Событие"),
        (4, "out", "Состоит из"),
        (3, "out", "Часть целого"),
        (5, "out", "Входит в группу"),
        (82, "out", "Вращается вокруг"),
        (84, "out", "Система письменности"),
        (85, "out", "Религия"),
        (1, "out", "Является"),
        (2, "out", "Подкласс"),
        (33, "in", "Связанные персоны"),
        (31, "in", "Связанные персоны"),
        (34, "in", "Связанные персоны"),
        (35, "in", "Связанные персоны"),
        (5, "in", "Члены объединения"),
        (46, "in", "Изделия из материала"),
        (49, "in", "Производитель"),
        (3, "in", "Включает в состав"),
        (14, "in", "Связанные заболевания"),
        (23, "in", "Участники и события"),
        (76, "in", "Объекты страны"),
        (82, "in", "Спутники"),
        (39, "in", "Лауреаты"),
    ]
    if kind == "film":
        order = [(67, "out"), (66, "out"), (73, "out"), (76, "out"), (68, "out"), (34, "out"), (33, "in"), (31, "in")]
    elif kind == "series":
        order = [(67, "out"), (66, "out"), (73, "out"), (76, "out"), (34, "out"), (33, "in"), (31, "in")]
    elif kind == "music":
        order = [(66, "out"), (73, "out"), (36, "out"), (68, "out"), (34, "out"), (33, "out"), (31, "in")]
    elif kind == "game":
        order = [(35, "out"), (36, "out"), (53, "out"), (66, "out"), (73, "out"), (51, "out"), (52, "out")]
    elif kind == "book":
        order = [(34, "out"), (36, "out"), (66, "out"), (73, "out"), (69, "out"), (31, "in")]
    elif kind == "taxon":
        order = [(61, "out"), (62, "out"), (63, "out"), (76, "out"), (3, "in"), (4, "out")]
    elif kind == "person":
        order = [(77, "out"), (37, "out"), (38, "out"), (39, "out"), (40, "out"), (25, "out"), (26, "out"), (31, "out"), (32, "out"), (33, "out")]
    elif kind == "place":
        order = [(76, "out"), (79, "out"), (78, "out"), (16, "out"), (17, "out")]
    elif kind == "country":
        order = [(78, "out"), (16, "out"), (17, "out"), (76, "in")]
    elif kind == "org":
        order = [(24, "out"), (83, "out"), (38, "out"), (26, "out"), (5, "in"), (39, "out")]
    elif kind == "battle":
        order = [(23, "out"), (29, "out"), (76, "out"), (3, "out"), (23, "in")]
    elif kind == "chem":
        order = [(1, "out"), (2, "out"), (4, "out"), (46, "out"), (47, "out"), (48, "out"), (46, "in")]
    elif kind == "anatomy":
        order = [(3, "out"), (4, "out"), (3, "in"), (14, "in"), (61, "out")]
    elif kind == "software":
        order = [(35, "out"), (51, "out"), (52, "out"), (53, "out"), (36, "out"), (48, "out")]
    elif kind == "vehicle":
        order = [(47, "out"), (46, "out"), (49, "in"), (35, "out"), (48, "out")]
    else:
        order = [
            (1, "out"),
            (2, "out"),
            (3, "out"),
            (4, "out"),
            (5, "out"),
            (46, "out"),
            (47, "out"),
            (48, "out"),
            (61, "out"),
            (76, "out"),
            (79, "out"),
            (46, "in"),
            (5, "in"),
            (3, "in"),
        ]
    lookup = {(rid, direction): label for rid, direction, label in common}
    return [(rid, direction, lookup.get((rid, direction), "")) for rid, direction in order]


def build_structured_summary(
    eid,
    name,
    category,
    kind,
    facts,
    out_links,
    in_links,
    rels,
    props,
    timeline,
    *,
    old_summary=None,
    old_quality=None,
    force_replace=False,
):
    fm = fact_map(facts)
    ent_names = _ENT_NAMES
    parts = []

    phrase = type_phrase(name, category, kind)
    if kind in ("film", "series", "music", "game", "book"):
        opening = f"«{name}» — {phrase}"
    else:
        opening = f"{name} — {phrase}"
    opening = opening.rstrip(".") + "."
    parts.append(capitalize(opening))

    # --- Даты и ключевые факты -------------------------------------------------
    date_pid = {
        "film": 12,
        "series": 12,
        "music": 12,
        "game": 12,
        "book": 12,
        "battle": 2,
    }.get(kind)
    if date_pid is not None:
        value = fact_value(fm, date_pid)
        year = date_year(value)
        if year is None:
            year = timeline.get(eid)
        if year is not None:
            label = "Год выхода" if kind in ("film", "music", "game") else "Год"
            parts.append(f"{label}: {fmt_year(year)}.")

    if kind == "person":
        add_fact(parts, fm, 13, "Год рождения", formatter=lambda v: fmt_year(v))
        add_fact(parts, fm, 14, "Год смерти", formatter=lambda v: fmt_year(v))
    elif kind == "series":
        add_fact(parts, fm, 18, "Количество серий", unit="эп.")
    elif kind == "book":
        add_fact(parts, fm, 22, "Количество томов", unit="т.")
        add_fact(parts, fm, 25, "Количество глав", unit="гл.")
    elif kind == "place":
        add_fact(parts, fm, 16, "Население", unit="чел.")
        add_fact(parts, fm, 17, "Площадь", unit="км²")
    elif kind == "country":
        add_fact(parts, fm, 16, "Население", unit="чел.")
        add_fact(parts, fm, 17, "Площадь", unit="км²")
    elif kind == "chem":
        formula = fact_value(fm, 1)
        if formula:
            parts.append(f"Химическая формула: {formula}.")
        add_fact(parts, fm, 10, "Плотность", unit="г/см³")
        add_fact(parts, fm, 11, "Температура плавления", unit="°C")
        add_fact(parts, fm, 19, "Температура кипения", unit="°C")
        if 15 in fm:
            add_fact(parts, fm, 15, "Молярная масса", unit="г/моль")
    elif kind == "battle":
        year = timeline.get(eid) or date_year(fact_value(fm, 2))
        if year is not None and not any(p.startswith("Год") for p in parts):
            parts.append(f"Дата: {fmt_year(year)}.")

    # Общие числовые факты, если они ещё не использованы.
    if kind not in ("person", "series", "book", "place", "country", "chem"):
        if len(parts) < 5:
            add_fact(parts, fm, 10, "Плотность", unit="г/см³")
        if len(parts) < 5:
            add_fact(parts, fm, 15, "Масса", unit="кг")

    # --- Связи -----------------------------------------------------------------
    out_ids = {rid for rid, _ in out_links}
    in_ids = {rid for rid, _ in in_links}
    used_labels = set()
    relation_count = 0
    for rel_id, direction, fallback_label in relation_priority(kind):
        if relation_count >= 3:
            break
        if direction == "out" and rel_id not in out_ids:
            continue
        if direction == "in" and rel_id not in in_ids:
            continue
        if direction == "out":
            links = out_links
            label = rels.get(rel_id, {}).get("name") or fallback_label
        else:
            links = in_links
            label = rels.get(rel_id, {}).get("rev") or fallback_label
        label = label.strip(" :")
        if not label or label in used_labels:
            continue
        names = names_for(links, rel_id, ent_names, exclude=eid, limit=3)
        if not names:
            continue
        if kind in ("film", "series", "music", "game", "book") and direction == "out" and rel_id == 1:
            continue
        if kind == "thing" and direction == "out" and rel_id in (1, 2):
            continue
        if (
            kind == "person"
            and direction == "out"
            and rel_id == 37
            and any(norm_text(n) == norm_text(phrase) for n in names)
        ):
            continue
        parts.append(f"{capitalize(label)}: {', '.join(names)}.")
        used_labels.add(label)
        relation_count += 1

    # --- Определение для «thing», если открытие пустое ------------------------
    if kind == "thing":
        is_a = names_for(out_links, 1, ent_names, exclude=eid, limit=1)
        if not is_a:
            is_a = names_for(out_links, 2, ent_names, exclude=eid, limit=1)
        if is_a and len(parts) == 1:
            parts[0] = f"{name} — {is_a[0].lower()}."
        elif is_a and parts[0].endswith("объект базы знаний."):
            parts[0] = f"{name} — {is_a[0].lower()}."

    text = " ".join(p for p in parts if p and p != ".").strip()
    text = re.sub(r"\.\.+", ".", text)
    text = re.sub(r"\s+", " ", text)
    generic_phrase = phrase in ("персоналия", "объект базы знаний")
    generic_old = bool(
        old_summary
        and (
            "объект базы знаний" in old_summary
            or "— персоналия." in old_summary
        )
    )
    if len(parts) <= 1 and old_quality != "tautology":
        if not (generic_old and not generic_phrase):
            return None
    if old_quality in ("ok", "generic") and generic_phrase and not force_replace:
        return None
    if kind == "person" and is_generic_category(category) and relation_count == 0:
        return None
    allow_short_specific = generic_old and not generic_phrase
    if len(text) < 10:
        return None
    if len(text) < 40 and not allow_short_specific:
        return None
    if (
        not force_replace
        and old_quality in ("ok", "generic")
        and old_summary
        and len(text) + 10 < len(old_summary)
    ):
        return None
    if SYNTH_RE.search(text):
        return None
    if old_summary and norm_text(text) == norm_text(old_summary):
        return None
    if (
        text.lower().strip(".") == f"{name.lower()} — {(category or '').lower()}"
        and not allow_short_specific
    ):
        return None
    return capitalize(text[:1200].rsplit(" ", 1)[0] + "…" if len(text) > 1200 else text)


# ---------------------------------------------------------------------------
# Wikipedia intro fetching
# ---------------------------------------------------------------------------


def open_text(path, mode="rt"):
    if str(path).endswith(".gz"):
        return gzip.open(path, mode, encoding="utf-8")
    return open(path, mode, encoding="utf-8")


def load_cache():
    cache = {}
    path = CACHE_PATH if CACHE_PATH.exists() else CACHE_LEGACY
    if path.exists():
        with open_text(path) as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    item = json.loads(line)
                except json.JSONDecodeError:
                    continue
                key = item.get("key")
                if key:
                    cache[key] = item
    return cache


def append_cache(items):
    if not items:
        return
    with gzip.open(CACHE_PATH, "at", encoding="utf-8") as handle:
        for item in items:
            handle.write(json.dumps(item, ensure_ascii=False) + "\n")
        handle.flush()


def wiki_query(titles, retries=5, timeout=45):
    params = {
        "action": "query",
        "format": "json",
        "formatversion": "2",
        "prop": "extracts|pageprops",
        "exintro": "1",
        "explaintext": "1",
        "redirects": "1",
        "exlimit": "max",
        "maxlag": "5",
        "titles": "|".join(titles),
    }
    url = WIKI_API + "?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    last_error = None
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            last_error = error
            retry_after = error.headers.get("Retry-After")
            pause = int(retry_after) if retry_after and retry_after.isdigit() else 8 * (attempt + 1)
            time.sleep(min(pause, 60))
        except Exception as error:  # noqa: BLE001
            last_error = error
            time.sleep(3 * (attempt + 1))
    print(f"  ! wiki error: {last_error}", flush=True)
    return None


def wiki_search_query(query, retries=5, timeout=45):
    params = {
        "action": "query",
        "format": "json",
        "formatversion": "2",
        "generator": "search",
        "gsrsearch": query,
        "gsrlimit": "3",
        "gsrnamespace": "0",
        "prop": "extracts|pageprops",
        "exintro": "1",
        "explaintext": "1",
        "redirects": "1",
        "exlimit": "max",
        "maxlag": "5",
    }
    url = WIKI_API + "?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    last_error = None
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            last_error = error
            retry_after = error.headers.get("Retry-After")
            pause = int(retry_after) if retry_after and retry_after.isdigit() else 8 * (attempt + 1)
            time.sleep(min(pause, 60))
        except Exception as error:  # noqa: BLE001
            last_error = error
            time.sleep(3 * (attempt + 1))
    print(f"  ! search error: {last_error}", flush=True)
    return None


def strip_stress(text):
    text = unicodedata.normalize("NFC", text)
    return text.replace("\u0301", "").replace("\u0300", "")


def clean_intro(text):
    text = strip_stress(text)
    text = text.replace("[…]", "").replace("[...]", "")
    text = re.sub(r"\[\s*…\s*\]", "", text)
    text = text.replace("\u00a0", " ")
    return re.sub(r"\s+", " ", text).strip()


def trim_extract(text, limit=900):
    text = clean_intro(text)
    text = text.replace("\r", " ").replace("\n", " ")
    text = re.sub(r"(?<!\s)\[\d+\]", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= limit:
        return text
    sentences = re.split(r"(?<=[.!?])\s+", text)
    result = []
    for sentence in sentences:
        candidate = " ".join(result + [sentence])
        if len(candidate) > limit:
            break
        result.append(sentence)
    trimmed = " ".join(result).strip()
    if len(trimmed) >= 100:
        return trimmed
    return text[:limit].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def validate_extract(name, kind, requested, resolved_title, page, category=None):
    if not page or page.get("missing"):
        return "miss", None
    pageprops = page.get("pageprops") or {}
    if pageprops.get("disambiguation") is not None:
        return "disambig", None
    extract = (page.get("extract") or "").strip()
    if len(extract) < 80:
        return "bad", None
    low = extract.lower()
    if any(
        marker in low[:400]
        for marker in (
            "может означать",
            "могут означать",
            "неоднозначн",
            "список значений",
        )
    ):
        return "bad", None
    if not has_cyrillic(extract):
        return "bad", None

    exact = norm_text(resolved_title) == norm_text(name) or norm_text(resolved_title) == norm_text(requested)
    name_norm = norm_text(name)
    text_norm = norm_text(extract[:600])
    name_match = bool(name_norm) and name_norm in text_norm
    tokens = [token for token in name_norm.split() if len(token) >= 3]
    token_match = any(token in text_norm for token in tokens[:3])

    if not exact and not (name_match or token_match):
        return "name_mismatch", None

    if kind in STRICT_HINT_KINDS:
        clear_category = (
            bool(category)
            and not is_bad_category(category)
            and not is_generic_category(category)
        )
        if (not exact) or clear_category:
            hints = KIND_HINTS.get(kind, ())
            if hints and not any(hint in low for hint in hints):
                return "hint_mismatch", None

    return "ok", trim_extract(extract)


def resolve_page(query, requested):
    normalized = {item["from"]: item["to"] for item in query.get("normalized", [])}
    redirects = {item["from"]: item["to"] for item in query.get("redirects", [])}
    title = requested
    for _ in range(4):
        title = normalized.get(title, title)
        title = redirects.get(title, title)
    pages = {page.get("title"): page for page in query.get("pages", [])}
    return title, pages.get(title)


def fetch_candidates(candidates, cache, *, batch_size=20, delay=1.0):
    pending = []
    for item in candidates:
        key = item["key"]
        if key in cache:
            continue
        pending.append(item)

    if not pending:
        print("Новых точных запросов нет; проверяю уточняющие варианты.")

    total_batches = (len(pending) + batch_size - 1) // batch_size
    print(
        f"Скачивание интро: {len(pending)} кандидатов, "
        f"{total_batches} запросов, задержка {delay:.1f} c",
        flush=True,
    )
    started = time.time()
    ok = 0
    miss = 0

    for batch_index in range(0, len(pending), batch_size):
        batch = pending[batch_index : batch_index + batch_size]
        titles = [item["name"] for item in batch]
        data = wiki_query(titles)
        records = []

        if data and "query" in data:
            for item in batch:
                resolved, page = resolve_page(data["query"], item["name"])
                status, extract = validate_extract(
                    item["name"],
                    item["kind"],
                    item["name"],
                    resolved,
                    page,
                    category=item.get("category"),
                )
                records.append(
                    {
                        "key": item["key"],
                        "name": item["name"],
                        "kind": item["kind"],
                        "requested": item["name"],
                        "title": resolved,
                        "status": status,
                        "extract": extract or "",
                        "ts": int(time.time()),
                    }
                )
        else:
            for item in batch:
                records.append(
                    {
                        "key": item["key"],
                        "name": item["name"],
                        "kind": item["kind"],
                        "requested": item["name"],
                        "title": "",
                        "status": "error",
                        "extract": "",
                        "ts": int(time.time()),
                    }
                )

        for record in records:
            cache[record["key"]] = record
            if record["status"] == "ok":
                ok += 1
            else:
                miss += 1
        append_cache(records)

        done = batch_index + len(batch)
        elapsed = max(time.time() - started, 1)
        rate = done / elapsed
        eta = (len(pending) - done) / max(rate, 0.001)
        if batch_index % (batch_size * 10) == 0 or done == len(pending):
            print(
                f"  {done}/{len(pending)}  ok={ok}  miss={miss}  "
                f"ETA {eta/60:.1f} мин",
                flush=True,
            )
        time.sleep(delay)

    # Второй проход: уточняющие варианты для медиа и персоналий.
    variants = []
    for item in candidates:
        record = cache.get(item["key"], {})
        if record.get("status") == "ok":
            continue
        kind = item["kind"]
        name = item["name"]
        year = item.get("year")
        variant_titles = []
        if kind == "film":
            variant_titles = [f"{name} (фильм)"]
            if year:
                variant_titles.append(f"{name} (фильм, {year})")
        elif kind == "series":
            variant_titles = [f"{name} (телесериал)", f"{name} (сериал)"]
        elif kind == "music":
            variant_titles = [f"{name} (альбом)", f"{name} (сингл)", f"{name} (песня)"]
        elif kind == "game":
            variant_titles = [f"{name} (игра)", f"{name} (видеоигра)"]
        elif kind == "book":
            variant_titles = [f"{name} (роман)", f"{name} (книга)", f"{name} (повесть)"]
        elif kind == "person" and "," in name:
            left, right = [part.strip() for part in name.split(",", 1)]
            if left and right:
                variant_titles = [f"{right} {left}", f"{left} ({right})"]
        for variant in variant_titles[:2]:
            variant_key = f"{item['key']}|{variant}"
            if variant_key not in cache:
                variants.append(
                    {
                        "key": variant_key,
                        "name": name,
                        "kind": kind,
                        "category": item.get("category"),
                        "requested": variant,
                        "year": year,
                    }
                )

    if not variants:
        return

    print(f"Уточняющие запросы: {len(variants)}", flush=True)
    by_title = {item["requested"]: item for item in variants}
    titles = list(by_title)
    v_ok = 0
    for batch_index in range(0, len(titles), batch_size):
        batch_titles = titles[batch_index : batch_index + batch_size]
        data = wiki_query(batch_titles)
        records = []
        if data and "query" in data:
            for title in batch_titles:
                item = by_title[title]
                resolved, page = resolve_page(data["query"], title)
                status, extract = validate_extract(
                    item["name"],
                    item["kind"],
                    title,
                    resolved,
                    page,
                    category=item.get("category"),
                )
                records.append(
                    {
                        "key": item["key"],
                        "name": item["name"],
                        "kind": item["kind"],
                        "requested": title,
                        "title": resolved,
                        "status": status,
                        "extract": extract or "",
                        "ts": int(time.time()),
                    }
                )
        else:
            for title in batch_titles:
                item = by_title[title]
                records.append(
                    {
                        "key": item["key"],
                        "name": item["name"],
                        "kind": item["kind"],
                        "requested": title,
                        "title": "",
                        "status": "error",
                        "extract": "",
                        "ts": int(time.time()),
                    }
                )
        for record in records:
            cache[record["key"]] = record
            if record["status"] == "ok":
                v_ok += 1
        append_cache(records)
        if batch_index % (batch_size * 5) == 0:
            print(f"  варианты {batch_index + len(batch_titles)}/{len(titles)}", flush=True)
        time.sleep(delay)
    print(f"Варианты дали ещё {v_ok} интро.", flush=True)


def validate_search_page(name, kind, title, page, category=None):
    status, extract = validate_extract(name, kind, name, title, page, category=category)
    if status != "ok":
        return status, None

    name_norm = norm_text(name)
    title_norm = norm_text(title)
    tokens = [token for token in name_norm.split() if len(token) >= 2]
    if not tokens:
        return "title_mismatch", None
    if len(tokens) == 1:
        if title_norm != tokens[0]:
            return "title_mismatch", None
    else:
        if not any(token in title_norm for token in tokens if len(token) >= 3):
            return "title_mismatch", None
        if SequenceMatcher(None, name_norm, title_norm).ratio() < 0.55:
            return "title_mismatch", None

    if kind in STRICT_HINT_KINDS:
        hints = KIND_HINTS.get(kind, ())
        if hints and not any(hint in extract.lower() for hint in hints):
            return "hint_mismatch", None

    if kind == "person" and not name_tokens_ok(name, extract):
        return "name_mismatch", None

    if kind == "person" and not title_tokens_ok(name, title):
        return "title_mismatch", None

    return "ok", extract


def search_candidates(candidates, cache, *, delay=1.0):
    pending = []
    for item in candidates:
        if item["kind"] not in STRICT_HINT_KINDS:
            continue
        if pick_cached(cache, item):
            continue
        if f"{item['key']}|search" in cache:
            continue
        pending.append(item)

    print(f"Поиск по Википедии: {len(pending)} кандидатов, задержка {delay:.1f} c", flush=True)
    if not pending:
        return

    started = time.time()
    ok = 0
    miss = 0
    for index, item in enumerate(pending, 1):
        data = wiki_search_query(item["name"])
        found_title = ""
        found_extract = ""
        if data and "query" in data:
            pages = sorted(
                data["query"].get("pages", []),
                key=lambda page: page.get("index", 999),
            )
            for page in pages:
                title = page.get("title", "")
                status, extract = validate_search_page(
                    item["name"],
                    item["kind"],
                    title,
                    page,
                    category=item.get("category"),
                )
                if status == "ok":
                    found_title = title
                    found_extract = extract or ""
                    break

        record = {
            "key": f"{item['key']}|search",
            "name": item["name"],
            "kind": item["kind"],
            "category": item.get("category"),
            "requested": item["name"],
            "title": found_title,
            "status": "ok" if found_extract else "search_miss",
            "extract": found_extract,
            "ts": int(time.time()),
        }
        cache[record["key"]] = record
        append_cache([record])
        if found_extract:
            ok += 1
        else:
            miss += 1

        if index % 20 == 0 or index == len(pending):
            elapsed = max(time.time() - started, 1)
            rate = index / elapsed
            eta = (len(pending) - index) / max(rate, 0.001)
            print(
                f"  поиск {index}/{len(pending)}  ok={ok}  miss={miss}  "
                f"ETA {eta/60:.1f} мин",
                flush=True,
            )
        time.sleep(delay)


# ---------------------------------------------------------------------------
# Candidate preparation
# ---------------------------------------------------------------------------

_ENT_NAMES = {}
_ENT_CATS = {}


def make_candidate(row, facts, out_links, in_links, timeline):
    eid = int(row.id)
    name = str(row.name or "").strip()
    category = str(row.category or "").strip()
    summary = str(row.summary_ru or "")
    fm = fact_map(facts.get(eid, []))
    out_ids = {rid for rid, _ in out_links.get(eid, [])}
    in_ids = {rid for rid, _ in in_links.get(eid, [])}
    kind = infer_kind(category, fm, out_ids, in_ids)
    year = date_year(fact_value(fm, 12)) or timeline.get(eid)
    return {
        "id": eid,
        "name": name,
        "category": category,
        "summary": summary,
        "quality": summary_quality(name, category, summary),
        "kind": kind,
        "year": year,
        "key": f"{name}\t{kind}",
    }


def build_candidates(entities, facts, out_links, in_links, timeline, limit=0):
    candidates = []
    for row in entities.itertuples(index=False):
        name = str(row.name or "").strip()
        category = str(row.category or "").strip()
        summary = str(row.summary_ru or "")
        if not is_candidate(name, category, summary):
            continue
        candidates.append(make_candidate(row, facts, out_links, in_links, timeline))
    return candidates


STOPWORDS = {
    "the", "and", "for", "with", "from", "von", "van", "der", "den", "die", "das",
    "les", "des", "une", "los", "las", "del", "della", "of", "the",
    "и", "в", "во", "на", "с", "со", "по", "из", "от", "до", "о", "об",
}


def fuzzy_contains(token, text):
    token = norm_text(token)
    if not token or token in text:
        return True
    if len(token) < 4:
        return False
    words = re.findall(r"[a-zа-яё0-9-]+", text)
    return any(
        abs(len(word) - len(token)) <= 3
        and (
            SequenceMatcher(None, token, word).ratio() >= 0.74
            or (len(token) >= 4 and token[:4] == word[:4])
        )
        for word in words
    )


def name_tokens_ok(name, extract):
    name_norm = norm_text(name)
    tokens = [token for token in name_norm.split() if len(token) >= 4]
    if not tokens:
        return True
    window = norm_text(str(extract or "")[:400])
    if name_norm and name_norm in window:
        return True
    return all(fuzzy_contains(token, window) for token in tokens[:4])


def title_tokens_ok(name, title):
    """Every significant title word must occur in the entity name.

    Catches search results that extend the requested name:
    "We Belong" -> "We Belong Together", "Nintendo Music" -> "Wii Music".
    """
    title_norm = norm_text(re.sub(r"\([^)]*\)", " ", str(title or "")))
    tokens = [
        token
        for token in title_norm.split()
        if len(token) >= 3 and token not in STOPWORDS
    ]
    if not tokens:
        return True
    name_norm = norm_text(name)
    return all(fuzzy_contains(token, name_norm) for token in tokens)


def cached_extract_valid(record, item):
    if not record or record.get("status") != "ok" or not record.get("extract"):
        return None
    extract = clean_intro(record["extract"])
    kind = item.get("kind")
    category = item.get("category")
    if (
        kind == "person"
        and "|search" in str(record.get("key", ""))
        and (
            not name_tokens_ok(item.get("name", ""), extract)
            or not title_tokens_ok(item.get("name", ""), record.get("title", ""))
        )
    ):
        return None
    if (
        kind in STRICT_HINT_KINDS
        and category
        and not is_bad_category(category)
        and not is_generic_category(category)
    ):
        hints = KIND_HINTS.get(kind, ())
        if hints and not any(hint in extract.lower() for hint in hints):
            return None
    return extract


def cache_has_ok(cache, item):
    if cached_extract_valid(cache.get(item["key"]), item):
        return True
    prefix = item["key"] + "|"
    return any(
        key.startswith(prefix) and cached_extract_valid(record, item)
        for key, record in cache.items()
    )


def pick_cached(cache, item):
    key = item["key"]
    extract = cached_extract_valid(cache.get(key), item)
    if extract:
        return extract
    # Вариант с тем же исходным ключом.
    prefix = key + "|"
    for cache_key, cached in cache.items():
        if cache_key.startswith(prefix):
            extract = cached_extract_valid(cached, item)
            if extract:
                return extract
    return None


def apply_content(
    entities,
    candidates,
    cache,
    facts,
    out_links,
    in_links,
    rels,
    props,
    timeline,
    *,
    fix_categories=True,
    force_replace=False,
):
    index = {int(row.id): idx for idx, row in entities.iterrows()}
    updated = 0
    wiki_used = 0
    structured_used = 0
    fallback_used = 0
    categories_fixed = 0
    changes = []

    for item in candidates:
        idx = index.get(item["id"])
        if idx is None:
            continue
        old = str(entities.at[idx, "summary_ru"] or "")
        wiki = pick_cached(cache, item)
        new_summary = None
        source = ""

        if wiki:
            new_summary = wiki
            source = "wiki"
        else:
            structured = build_structured_summary(
                item["id"],
                item["name"],
                item["category"],
                item["kind"],
                facts.get(item["id"], []),
                out_links.get(item["id"], []),
                in_links.get(item["id"], []),
                rels,
                props,
                timeline,
                old_summary=old,
                old_quality=item["quality"],
                force_replace=force_replace or cache_has_ok(cache, item),
            )
            if structured:
                new_summary = structured
                source = "structured"

        if not new_summary and SYNTH_RE.search(old):
            fallback = type_phrase(item["name"], item["category"], item["kind"])
            if (
                fallback
                and fallback != "объект базы знаний"
                and not (fallback == "персоналия" and is_generic_category(item["category"]))
            ):
                if item["kind"] in ("film", "series", "music", "game", "book"):
                    new_summary = f"«{item['name']}» — {fallback}."
                else:
                    new_summary = f"{item['name']} — {fallback}."
                source = "fallback"

        if not new_summary and old:
            fallback = type_phrase(item["name"], item["category"], item["kind"])
            old_low = old.lower().strip()
            if (
                fallback
                and fallback not in ("персоналия", "объект базы знаний")
                and any(old_low.endswith(f"— {generic}.") for generic in GENERIC_TYPE_LINES)
                and f"— {fallback.lower()}." not in old_low
            ):
                if item["kind"] in ("film", "series", "music", "game", "book"):
                    new_summary = f"«{item['name']}» — {fallback}."
                else:
                    new_summary = f"{item['name']} — {fallback}."
                source = "fallback"

        if not new_summary:
            continue
        if norm_text(new_summary) == norm_text(old):
            continue
        if SYNTH_RE.search(new_summary):
            continue
        if len(new_summary) > 1400:
            new_summary = new_summary[:1400].rsplit(" ", 1)[0] + "…"

        entities.at[idx, "summary_ru"] = capitalize(new_summary)
        updated += 1
        if source == "wiki":
            wiki_used += 1
        elif source == "structured":
            structured_used += 1
        else:
            fallback_used += 1

        if fix_categories:
            kind = item["kind"]
            new_cat = KIND_CATEGORY.get(kind)
            old_cat = str(entities.at[idx, "category"] or "")
            if new_cat and (is_bad_category(old_cat) or old_cat.lower() == item["name"].lower()):
                if old_cat.strip() != new_cat:
                    entities.at[idx, "category"] = new_cat
                    categories_fixed += 1

        if len(changes) < 40:
            changes.append(
                {
                    "id": item["id"],
                    "name": item["name"],
                    "kind": item["kind"],
                    "source": source,
                    "old": old[:220],
                    "new": str(entities.at[idx, "summary_ru"])[:320],
                }
            )

    return {
        "updated": updated,
        "wiki_used": wiki_used,
        "structured_used": structured_used,
        "fallback_used": fallback_used,
        "categories_fixed": categories_fixed,
        "changes": changes,
    }


def write_entities(entities):
    backup_dir = BACKUP_DIR
    backup_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = backup_dir / f"entities-{timestamp}.parquet"
    shutil.copy2(ENTITIES_PATH, backup)

    temp = ENTITIES_PATH.with_suffix(".parquet.tmp")
    ordered = entities.sort_values(["category", "id"], kind="stable").reset_index(drop=True)
    table = pa.Table.from_pandas(ordered, preserve_index=False)
    pq.write_table(
        table,
        temp,
        compression="zstd",
        compression_level=19,
        data_page_size=16 * 1024 * 1024,
    )
    os.replace(temp, ENTITIES_PATH)
    return backup


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main():
    parser = argparse.ArgumentParser(description="Обогащение статей mini-wiki")
    parser.add_argument("--mode", choices=["report", "fetch", "search", "apply"], default="report")
    parser.add_argument("--limit", type=int, default=0, help="макс. кандидатов (0 = все)")
    parser.add_argument("--ids", default="", help="явный список id через запятую")
    parser.add_argument("--candidates-file", default="", help="JSON со списком кандидатов")
    parser.add_argument("--save-candidates", default="", help="сохранить кандидатов в JSON")
    parser.add_argument("--min-id", type=int, default=0)
    parser.add_argument("--max-id", type=int, default=0)
    parser.add_argument("--delay", type=float, default=1.0)
    parser.add_argument("--batch-size", type=int, default=20)
    parser.add_argument("--no-wiki", action="store_true", help="в apply не использовать кэш Википедии")
    parser.add_argument("--no-categories", action="store_true", help="не исправлять категории")
    parser.add_argument("--force", action="store_true", help="разрешить замену даже на более короткий текст")
    parser.add_argument("--samples", type=int, default=12)
    args = parser.parse_args()

    print("Загрузка данных...", flush=True)
    entities, facts, out_links, in_links, rels, props, timeline = load_data()

    global _ENT_NAMES, _ENT_CATS
    _ENT_NAMES = {int(row.id): str(row.name) for row in entities.itertuples(index=False)}
    _ENT_CATS = {int(row.id): str(row.category) for row in entities.itertuples(index=False)}

    candidates = []
    if args.candidates_file:
        with open_text(args.candidates_file) as handle:
            candidates = json.load(handle)
        ent_map = {int(row.id): row for row in entities.itertuples(index=False)}
        for item in candidates:
            row = ent_map.get(int(item["id"]))
            if row is None:
                continue
            eid = int(item["id"])
            item["name"] = str(row.name)
            item["category"] = str(row.category)
            item["summary"] = str(row.summary_ru or "")
            item["quality"] = summary_quality(
                item["name"], item["category"], item["summary"]
            )
            fm = fact_map(facts.get(eid, []))
            out_ids = {rid for rid, _ in out_links.get(eid, [])}
            in_ids = {rid for rid, _ in in_links.get(eid, [])}
            item["kind"] = infer_kind(item["category"], fm, out_ids, in_ids)
            item["year"] = date_year(fact_value(fm, 12)) or timeline.get(eid)
            item["key"] = f"{item['name']}\t{item['kind']}"
    else:
        candidates = build_candidates(entities, facts, out_links, in_links, timeline)
    if args.ids:
        wanted = {
            int(part.strip())
            for part in args.ids.split(",")
            if part.strip().isdigit()
        }
        known = {item["id"] for item in candidates}
        for eid in wanted - known:
            rows = entities[entities["id"] == eid]
            for row in rows.itertuples(index=False):
                candidates.append(
                    make_candidate(row, facts, out_links, in_links, timeline)
                )
        candidates = [item for item in candidates if item["id"] in wanted]
    if args.min_id:
        candidates = [item for item in candidates if item["id"] >= args.min_id]
    if args.max_id:
        candidates = [item for item in candidates if item["id"] <= args.max_id]
    if args.limit:
        candidates = candidates[: args.limit]

    if args.save_candidates:
        with open(args.save_candidates, "w", encoding="utf-8") as handle:
            json.dump(
                [
                    {
                        "id": item["id"],
                        "name": item["name"],
                        "category": item["category"],
                        "kind": item["kind"],
                        "year": item.get("year"),
                        "key": item["key"],
                    }
                    for item in candidates
                ],
                handle,
                ensure_ascii=False,
                indent=2,
            )
        print(f"Кандидаты сохранены: {args.save_candidates}")

    counts = Counter(item["quality"] for item in candidates)
    kinds = Counter(item["kind"] for item in candidates)
    print(f"Кандидатов: {len(candidates):,}")
    print(f"  по качеству: {dict(counts)}")
    print(f"  по типу:     {dict(kinds)}")

    if args.mode == "report":
        cache = load_cache()
        for item in candidates[: args.samples]:
            wiki = pick_cached(cache, item)
            structured = build_structured_summary(
                item["id"],
                item["name"],
                item["category"],
                item["kind"],
                facts.get(item["id"], []),
                out_links.get(item["id"], []),
                in_links.get(item["id"], []),
                rels,
                props,
                timeline,
                old_summary=item["summary"],
                old_quality=item["quality"],
                force_replace=cache_has_ok(cache, item),
            )
            proposed = wiki or structured or "(без изменений)"
            print(
                f"\n#{item['id']} {item['name']} [{item['category']}] "
                f"({item['quality']} -> {item['kind']})\n"
                f"  старое: {item['summary'][:240]}\n"
                f"  новое:  {proposed[:360]}"
            )
        return

    cache = load_cache()
    print(f"Кэш Википедии: {len(cache):,} записей")

    if args.mode == "search":
        search_candidates(
            candidates,
            cache,
            delay=max(0.5, args.delay),
        )
        ok = sum(1 for item in candidates if pick_cached(cache, item))
        print(f"Итого с интро: {ok:,} из {len(candidates):,}")
        return

    if args.mode == "fetch":
        fetch_candidates(
            candidates,
            cache,
            batch_size=max(1, min(20, args.batch_size)),
            delay=max(0.2, args.delay),
        )
        ok = sum(1 for item in candidates if pick_cached(cache, item))
        print(f"Итого с интро: {ok:,} из {len(candidates):,}")
        return

    # apply
    result = apply_content(
        entities,
        candidates,
        {} if args.no_wiki else cache,
        facts,
        out_links,
        in_links,
        rels,
        props,
        timeline,
        fix_categories=not args.no_categories,
        force_replace=args.force,
    )
    print(
        f"Обновлено описаний: {result['updated']:,} "
        f"(wiki {result['wiki_used']:,}, structured {result['structured_used']:,}, "
        f"fallback {result['fallback_used']:,})"
    )
    print(f"Исправлено категорий: {result['categories_fixed']:,}")

    if result["updated"]:
        backup = write_entities(entities)
        print(f"Записано. Бэкап: {backup}")
    else:
        print("Нечего записывать.")

    REPORT_PATH.write_text(
        json.dumps(
            {
                "generated": datetime.now().isoformat(timespec="seconds"),
                "candidates": len(candidates),
                "quality": dict(counts),
                "kinds": dict(kinds),
                **{k: v for k, v in result.items() if k != "changes"},
                "changes": result["changes"],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"Отчёт: {REPORT_PATH}")


if __name__ == "__main__":
    main()
