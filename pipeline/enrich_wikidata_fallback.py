# -*- coding: utf-8 -*-
"""Builds better fallback summaries for weak Latin-named articles.

For entities whose Russian intro is missing, the script:
  1. resolves the English Wikipedia page by exact title (batched),
  2. reads Wikidata claims (P31 type, P106 occupation, P27 citizenship, dates),
  3. composes a Russian summary from Russian labels, e.g.
     "Sunil Joshi — крикетист. Год рождения: 1970 г. Гражданство: Индия.",
  4. verifies the type and, when available, the birth/release year against
     the local facts before writing.

Run:
  python pipeline/enrich_wikidata_fallback.py --dry-run
  python pipeline/enrich_wikidata_fallback.py --apply
"""

import argparse
import json
import os
import re
import shutil
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

import duckdb
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parent))
from enrich_content import is_bad_category, norm_text, summary_quality  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BASE = Path(__file__).resolve().parent.parent
DATA = BASE / "data"
ENTITIES = DATA / "entities.parquet"
QID_CACHE = DATA / "wikidata_qids.jsonl"
REPORT = DATA / "wikidata_fallback_report.json"
BACKUP = DATA / "backups"

USER_AGENT = "MiniWikiWikidataFallback/1.0 (academic; contact: admin@miniwiki.org)"
EN_API = "https://en.wikipedia.org/w/api.php"
WD_API = "https://www.wikidata.org/w/api.php"

KIND_P31 = {
    "person": {"Q5"},
    "film": {"Q11424", "Q202866", "Q506240", "Q24869", "Q17517379", "Q93204"},
    "series": {"Q5398426", "Q1259759", "Q63952888", "Q3464665", "Q581714"},
    "music": {"Q482994", "Q208569", "Q222910", "Q7366", "Q134556", "Q105543609"},
    "book": {"Q571", "Q7725634", "Q47461344", "Q8261", "Q1760610"},
    "place": {
        "Q515", "Q486972", "Q6256", "Q7275", "Q5107", "Q23442", "Q4022",
        "Q23397", "Q8502", "Q165", "Q3957", "Q532", "Q1549591",
    },
    "org": {"Q43229", "Q783794", "Q3918", "Q7278", "Q163740", "Q2385804"},
    "taxon": {"Q16521"},
    "software": {"Q7397"},
    "vehicle": {"Q42889", "Q3231690", "Q15056993"},
    "battle": {"Q178561"},
    "game": {"Q7889", "Q21112633"},
    "chem": {"Q11173", "Q79529", "Q11344"},
    "anatomy": {"Q13147", "Q25427", "Q712378"},
}

BAD_PHRASES = {
    "человек", "люди", "организм", "предмет", "объект", "понятие", "термин",
    "сущность", "страница Викимедиа", "статья", "персоналия",
}

BAD_PHRASE_PARTS = (
    "страница", "викимедиа", "дизамбиг", "неоднознач", "список",
)

PERSON_WORDS = (
    "игрок", "футболист", "политик", "актёр", "актер", "певец", "певица",
    "музыкант", "режиссёр", "режиссер", "учёный", "ученый", "писатель",
    "журналист", "персоналии", "персоналия", "предприниматель", "художник",
    "военнослужащий", "монарх", "боксёр", "боксер", "хоккеист", "теннисист",
    "баскетболист", "волейболист", "крикетист", "бейсболист", "пловец",
    "борец", "велогонщик", "легкоатлет", "дипломат", "композитор", "поэт",
    "скульптор", "архитектор", "врач", "судья", "юрист", "банкир", "тренер",
)


def has_cyrillic(text):
    return any("\u0400" <= ch <= "\u04ff" for ch in str(text or ""))


def cyr_ratio(text):
    letters = [ch for ch in str(text or "") if ch.isalpha()]
    if not letters:
        return 1.0
    return sum(1 for ch in letters if "\u0400" <= ch <= "\u04ff") / len(letters)


def api_get(url, params, tries=5):
    full = url + "?" + urllib.parse.urlencode(params)
    for attempt in range(tries):
        try:
            request = urllib.request.Request(full, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(request, timeout=40) as response:
                return json.loads(response.read().decode("utf-8"))
        except Exception:
            time.sleep(1.5 * (attempt + 1))
    return None


def guess_kind(category):
    low = (category or "").lower()
    if "таксон" in low:
        return "taxon"
    if any(word in low for word in ("телесериал", "сериал")):
        return "series"
    if any(word in low for word in ("фильм", "кинофильм", "мультфильм")):
        return "film"
    if any(word in low for word in ("альбом", "сингл", "песня", "композиция")):
        return "music"
    if any(word in low for word in ("роман", "книга", "повесть", "произведение")):
        return "book"
    if any(word in low for word in PERSON_WORDS):
        return "person"
    if any(
        word in low
        for word in (
            "город", "деревня", "посёлок", "поселок", "село", "станица", "аул",
            "хутор", "река", "озеро", "гора", "остров", "регион", "страна",
            "государство", "коммуна",
        )
    ):
        return "place"
    if any(word in low for word in ("компания", "организация", "университет", "партия")):
        return "org"
    return "thing"


def load_qid_cache():
    cache = {}
    if QID_CACHE.exists():
        with QID_CACHE.open(encoding="utf-8") as handle:
            for line in handle:
                if not line.strip():
                    continue
                record = json.loads(line)
                if record.get("qid"):
                    cache[record["name"]] = record["qid"]
    return cache


def append_qids(records):
    with QID_CACHE.open("a", encoding="utf-8") as handle:
        for name, qid in records.items():
            handle.write(json.dumps({"name": name, "qid": qid}, ensure_ascii=False) + "\n")


def resolve_qids(names, known, delay=0.35):
    missing = [name for name in names if name not in known]
    batches = [missing[i : i + 25] for i in range(0, len(missing), 25)]
    for index, batch in enumerate(batches, 1):
        data = api_get(
            EN_API,
            {
                "action": "query",
                "titles": "|".join(batch),
                "redirects": "1",
                "prop": "pageprops",
                "ppprop": "wikibase_item",
                "format": "json",
            },
        )
        if not data or "query" not in data:
            time.sleep(delay)
            continue
        query = data["query"]
        normalized = {item["from"]: item["to"] for item in query.get("normalized", [])}
        redirects = {item["from"]: item["to"] for item in query.get("redirects", [])}
        pages = {page.get("title"): page for page in (query.get("pages") or {}).values()}
        found = {}
        for name in batch:
            title = name
            for _ in range(4):
                title = normalized.get(title, title)
                title = redirects.get(title, title)
            page = pages.get(title)
            if page and not page.get("missing"):
                qid = (page.get("pageprops") or {}).get("wikibase_item")
                if qid:
                    found[name] = qid
        known.update(found)
        append_qids(found)
        if index % 10 == 0 or index == len(batches):
            print(f"  enwiki {index}/{len(batches)} батчей, QID найдено: {sum(1 for n in names if n in known):,}", flush=True)
        time.sleep(delay)
    return known


def resolve_qids_ru(names, known, delay=0.3):
    pending = [name for name in names if name not in known]
    for index, name in enumerate(pending, 1):
        data = api_get(
            WD_API,
            {
                "action": "wbsearchentities",
                "search": name,
                "language": "ru",
                "uselang": "ru",
                "type": "item",
                "limit": "6",
                "format": "json",
            },
        )
        pick = None
        for hit in (data or {}).get("search", []):
            if norm_text(hit.get("label") or "") == norm_text(name):
                pick = hit.get("id")
                break
        if pick:
            known[name] = pick
            append_qids({name: pick})
        if index % 50 == 0 or index == len(pending):
            print(
                f"  wikidata-поиск {index}/{len(pending)}, QID найдено: "
                f"{sum(1 for n in names if n in known):,}",
                flush=True,
            )
        time.sleep(delay)
    return known


def claim_values(claims, pid):
    out = []
    for claim in claims.get(pid, []):
        value = claim.get("mainsnak", {}).get("datavalue", {}).get("value")
        if isinstance(value, dict):
            if "id" in value:
                out.append(("id", value["id"]))
            elif "time" in value:
                out.append(("time", value["time"]))
            elif "amount" in value:
                out.append(("quantity", value["amount"]))
    return out


def year_of(time_value):
    match = re.match(r"([+-])(\d{4,})", str(time_value or ""))
    if not match:
        return None
    year = int(match.group(2))
    return -year if match.group(1) == "-" else year


def fetch_entities(qids, delay=0.3):
    result = {}
    ids = [qid for qid in qids if qid]
    batches = [ids[i : i + 40] for i in range(0, len(ids), 40)]
    for index, batch in enumerate(batches, 1):
        data = api_get(
            WD_API,
            {
                "action": "wbgetentities",
                "ids": "|".join(batch),
                "props": "claims|descriptions",
                "languages": "ru|en",
                "format": "json",
            },
        )
        if data and "entities" in data:
            result.update(data["entities"])
        if index % 10 == 0 or index == len(batches):
            print(f"  wikidata {index}/{len(batches)} батчей сущностей", flush=True)
        time.sleep(delay)
    return result


def fetch_labels(qids, delay=0.3):
    labels = {}
    ids = sorted({qid for qid in qids if qid})
    batches = [ids[i : i + 45] for i in range(0, len(ids), 45)]
    for index, batch in enumerate(batches, 1):
        data = api_get(
            WD_API,
            {
                "action": "wbgetentities",
                "ids": "|".join(batch),
                "props": "labels",
                "languages": "ru|en",
                "format": "json",
            },
        )
        for qid, entity in ((data or {}).get("entities") or {}).items():
            labels[qid] = (
                (entity.get("labels") or {}).get("ru", {}).get("value")
                or (entity.get("labels") or {}).get("en", {}).get("value")
                or ""
            )
        if index % 10 == 0 or index == len(batches):
            print(f"  labels {index}/{len(batches)} батчей", flush=True)
        time.sleep(delay)
    return labels


def db_years(ids):
    con = duckdb.connect()
    rows = con.sql(
        f"""SELECT subject_id, property_id, num_val, str_val
            FROM '{DATA / 'facts.parquet'}'
            WHERE property_id IN (12, 13, 14)"""
    ).fetchall()
    con.close()
    wanted = set(ids)
    result = defaultdict(dict)
    for subject, prop, num, text in rows:
        if subject not in wanted:
            continue
        year = None
        if text:
            match = re.search(r"(\d{4})", str(text))
            if match:
                year = int(match.group(1))
        if year is None and num is not None:
            year = int(num)
        if year:
            result[subject][prop] = year
    return result


def good_phrase(text):
    value = str(text or "").strip().lower()
    if not value or value in BAD_PHRASES or not has_cyrillic(value):
        return False
    if any(part in value for part in BAD_PHRASE_PARTS):
        return False
    return 3 <= len(value) <= 90


def description_score(phrase_en, description_en):
    phrase_tokens = {
        token for token in re.findall(r"[a-z]+", phrase_en.lower()) if len(token) >= 4
    }
    desc_tokens = {
        token for token in re.findall(r"[a-z]+", description_en.lower()) if len(token) >= 4
    }
    return len(phrase_tokens & desc_tokens)


def build_summary(name, category, kind, entity, labels, facts, min_length=25, old_summary=""):
    claims = entity.get("claims") or {}
    descriptions = (entity.get("descriptions") or {})
    desc_ru = str((descriptions.get("ru") or {}).get("value") or "").strip()
    desc_en = str((descriptions.get("en") or {}).get("value") or "").strip()
    p31 = [qid for kind_tag, qid in claim_values(claims, "P31") if kind_tag == "id"]
    p106 = [qid for kind_tag, qid in claim_values(claims, "P106") if kind_tag == "id"]
    p27 = [qid for kind_tag, qid in claim_values(claims, "P27") if kind_tag == "id"]
    p17 = [qid for kind_tag, qid in claim_values(claims, "P17") if kind_tag == "id"]
    allowed = KIND_P31.get(kind)
    if allowed and not (set(p31) & allowed):
        return None, "type_mismatch"

    phrase = ""
    if good_phrase(desc_ru):
        cleaned = re.sub(r"\s*\([^)]*\d{3,4}[^)]*\)", "", desc_ru).strip().rstrip(".")
        cleaned = cleaned[:1].lower() + cleaned[1:]
        if good_phrase(cleaned):
            phrase = cleaned
    if not phrase:
        if kind == "person":
            options = []
            seen = set()
            for order, qid in enumerate(p106):
                candidate = labels.get(qid, "").strip().lower()
                if good_phrase(candidate) and candidate not in seen:
                    seen.add(candidate)
                    score = description_score(labels.get(qid, ""), desc_en) if desc_en else 0
                    options.append((score, order, candidate))
            if not options:
                return None, "no_occupation"
            options.sort(key=lambda item: (-item[0], item[1]))
            phrase = ", ".join(option[2] for option in options[:2])
        else:
            options = []
            seen = set()
            for order, qid in enumerate(p31):
                candidate = labels.get(qid, "").strip().lower()
                if good_phrase(candidate) and candidate not in seen:
                    seen.add(candidate)
                    score = description_score(labels.get(qid, ""), desc_en) if desc_en else 0
                    options.append((score, order, candidate))
            if not options:
                return None, "no_type"
            options.sort(key=lambda item: (-item[0], item[1]))
            phrase = options[0][2]

    birth = next((year_of(value) for tag, value in claim_values(claims, "P569") if tag == "time"), None)
    death = next((year_of(value) for tag, value in claim_values(claims, "P570") if tag == "time"), None)
    if kind == "person" and not birth and old_summary:
        match = re.search(r"(?:род\.|born)\s*(\d{4})", old_summary, re.I)
        if match:
            birth = int(match.group(1))

    known = facts or {}
    if kind == "person" and not (known.get(13) or known.get(14)) and is_bad_category(category):
        return None, "no_identity_evidence"
    if kind != "person" and not known.get(12) and is_bad_category(category):
        return None, "no_identity_evidence"
    if kind == "person" and birth and known.get(13) and abs(int(known[13]) - birth) > 0:
        return None, "birth_mismatch"
    if birth is None and known.get(13):
        birth = int(known[13])
    if death is None and known.get(14):
        death = int(known[14])

    sentence = f"{name} — {phrase}"
    parts = [sentence + "."]
    if kind == "person":
        if birth:
            parts.append(f"Год рождения: {birth} г.")
        if death:
            parts.append(f"Год смерти: {death} г.")
        citizenship = []
        for qid in p27:
            label = labels.get(qid, "")
            if label and has_cyrillic(label) and label not in citizenship:
                citizenship.append(label)
        if citizenship:
            parts.append("Гражданство: " + ", ".join(citizenship[:2]) + ".")
    else:
        release = next(
            (year_of(value) for tag, value in claim_values(claims, "P577") if tag == "time"),
            None,
        )
        if not release:
            release = next(
                (year_of(value) for tag, value in claim_values(claims, "P571") if tag == "time"),
                None,
            )
        if not release and known.get(12):
            release = int(known[12])
        if not release and desc_en:
            match = re.search(r"\b(1[6-9]\d{2}|20\d{2})\b", desc_en)
            if match:
                release = int(match.group(1))
        if not release and old_summary:
            match = re.search(
                r"\b(1[6-9]\d{2}|20\d{2})\b(?=[^.]{0,30}\b(?:film|album|song|series|game)\b)",
                old_summary,
                re.I,
            )
            if match:
                release = int(match.group(1))
        if release and kind in ("film", "series", "music", "game"):
            if known.get(12) and abs(int(known[12]) - release) > 1:
                return None, "release_mismatch"
            parts.append(f"Год выхода: {release} г.")

    if kind in ("place", "org", "thing"):
        country = next(
            (
                labels.get(qid, "")
                for qid in p17
                if labels.get(qid) and has_cyrillic(labels.get(qid, ""))
            ),
            "",
        )
        if country:
            parts.append(f"Страна: {country}.")
    if kind == "org":
        inception = next(
            (year_of(value) for tag, value in claim_values(claims, "P571") if tag == "time"),
            None,
        )
        if inception:
            parts.append(f"Год основания: {inception} г.")
    if kind == "place":
        population = next(
            (value for tag, value in claim_values(claims, "P1082") if tag == "quantity"),
            None,
        )
        if population:
            try:
                people = int(float(population))
                parts.append(f"Население: {people:,} чел.".replace(",", " "))
            except (TypeError, ValueError):
                pass

    text = " ".join(parts)
    if len(text) < min_length:
        return None, "too_short"
    return text, phrase


TEMPLATE_RE = re.compile(
    r"^.*? — (?:научно-технический термин|объект научно-технической сферы|объект базы знаний)\.",
    re.I | re.S,
)

SAFE_CATEGORIES = {
    "белок", "картина", "остров", "река", "дорога", "озеро", "село", "гора",
    "стадион", "газета", "ураган", "арена", "блюдо", "бренд", "журнал", "язык",
    "водопад", "вулкан", "город", "дворец", "дом", "замок", "зоопарк", "канал",
    "мост", "мыс", "перевал", "пища", "деревня", "посёлок", "станция", "музей",
    "театр", "храм", "собор", "монастырь", "парк", "аэропорт", "полуостров",
    "залив", "пролив", "ледник", "пещера", "порт", "маяк",
    "улица", "шоссе", "больница", "школа", "университет", "институт",
    "компания", "организация", "фильм", "сериал", "телесериал", "книга",
    "роман", "повесть", "пьеса", "альбом", "сингл", "песня", "игра",
    "компьютерная игра", "программа", "сайт", "корабль", "самолёт",
    "автомобиль", "поезд", "оружие", "сражение", "битва", "война", "таксон",
    "вид", "род", "минерал", "вещество", "химическое соединение",
    "лекарственное средство", "фонтан", "водохранилище",
}

STALE_TAIL_RE = re.compile(
    r"^(?:Связан со статьями|Ассоциирован со следующими статьями энциклопедии|"
    r"Входит в смысловой контекст)\s*:",
    re.I,
)


def parse_template_summary(name, summary):
    text = str(summary or "")
    prefix = re.escape(str(name)) + " — "
    match = re.match(prefix, text)
    if not match:
        return None
    rest = text[match.end():]
    body = re.match(
        r"^(?:научно-технический термин|объект научно-технической сферы|объект базы знаний)\.\s*(.*)$",
        rest,
        re.I | re.S,
    )
    if not body:
        return None
    tail = body.group(1).strip()
    if STALE_TAIL_RE.match(tail):
        tail = ""
    return tail


def build_template_summary(name, category, summary, entity, labels):
    tail = parse_template_summary(name, summary)
    if tail is None:
        return None, "parse_failed"

    low_cat = str(category or "").strip().lower()
    phrase = ""
    if low_cat in SAFE_CATEGORIES:
        phrase = low_cat
    elif entity:
        claims = entity.get("claims") or {}
        options = []
        for pid in ("P31", "P279", "P361"):
            for tag, qid in claim_values(claims, pid):
                if tag != "id":
                    continue
                label = labels.get(qid, "").strip().lower()
                if not good_phrase(label) or label in BAD_PHRASES:
                    continue
                if label in {
                    "человек", "организм", "предмет", "объект", "понятие", "термин",
                    "сущность", "группа", "класс", "тип", "вид", "категория",
                    "метакласс", "класс объектов",
                }:
                    continue
                if norm_text(label) and norm_text(label) in norm_text(name):
                    continue
                if pid == "P31":
                    options.append((0, label))
                elif pid == "P279":
                    options.append((1, label))
            if options:
                break
        if options:
            options.sort(key=lambda item: item[0])
            phrase = options[0][1]

    if not phrase:
        return None, "no_phrase"
    text = f"{name} — {phrase}." + (f" {tail}" if tail else "")
    if len(text) < 12:
        return None, "too_short"
    return text, phrase


def build_class_summary(name, entity, labels):
    claims = entity.get("claims") or {}
    name_norm = norm_text(name)
    for pid in ("P279", "P361", "P31"):
        for tag, qid in claim_values(claims, pid):
            if tag != "id":
                continue
            label = labels.get(qid, "").strip().lower()
            if not good_phrase(label):
                continue
            if label in {"класс", "класс объектов", "тип", "вид", "группа", "категория"}:
                continue
            if norm_text(label) and norm_text(label) in name_norm:
                continue
            text = f"{name} — {label}."
            if len(text) >= 12:
                return text, label
    return None, "no_parent"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--samples", type=int, default=20)
    parser.add_argument("--min-latin", type=float, default=0.8)
    parser.add_argument("--cyr", action="store_true", help="обрабатывать кириллические названия")
    parser.add_argument("--english", action="store_true", help="переводить короткие английские описания")
    parser.add_argument("--synthetic", action="store_true", help="собирать определения классов из P279/P361")
    parser.add_argument("--templates", action="store_true", help="чинить шаблонные 'объект базы знаний'")
    args = parser.parse_args()

    con = duckdb.connect()
    rows = con.sql(
        f"SELECT id, name, category, summary_ru FROM '{ENTITIES}' ORDER BY id"
    ).fetchall()
    con.close()

    selected = []
    for eid, name, category, summary in rows:
        name = str(name or "")
        if len(name) < 6 or "|" in name or "\n" in name:
            continue
        if args.english:
            if cyr_ratio(summary or "") >= 0.2 or len(str(summary or "")) > 90:
                continue
        elif args.synthetic:
            if summary_quality(name, category, summary) != "synthetic":
                continue
        elif args.templates:
            if not TEMPLATE_RE.search(str(summary or "")):
                continue
        else:
            if args.cyr:
                if cyr_ratio(name) < 0.6:
                    continue
            elif cyr_ratio(name) > 1 - args.min_latin:
                continue
            if summary_quality(name, category, summary) not in ("generic", "tiny", "synthetic", "tautology"):
                continue
        selected.append(
            {
                "id": eid,
                "name": name,
                "category": category,
                "summary": summary,
                "kind": guess_kind(category),
            }
        )
        if args.limit and len(selected) >= args.limit:
            break

    label = (
        "кириллических"
        if args.cyr
        else (
            "английских"
            if args.english
            else (
                "синтетических"
                if args.synthetic
                else ("шаблонных" if args.templates else "латинских")
            )
        )
    )
    print(f"Слабых {label} статей: {len(selected):,}")
    if not selected:
        return

    known = load_qid_cache()
    if args.cyr:
        resolve_qids_ru([item["name"] for item in selected], known)
    elif args.english or args.synthetic or args.templates:
        latin = [item["name"] for item in selected if cyr_ratio(item["name"]) < 0.2]
        cyr = [item["name"] for item in selected if cyr_ratio(item["name"]) >= 0.2]
        if latin:
            resolve_qids(latin, known)
        if cyr:
            resolve_qids_ru(cyr, known)
    else:
        resolve_qids([item["name"] for item in selected], known)

    with_qid = [item for item in selected if known.get(item["name"])]
    print(f"Найдено QID: {len(with_qid):,}")

    entities = fetch_entities([known[item["name"]] for item in with_qid])
    referenced = set()
    for entity in entities.values():
        claims = entity.get("claims") or {}
        for pid in ("P31", "P106", "P27", "P17", "P279", "P361"):
            referenced.update(qid for tag, qid in claim_values(claims, pid) if tag == "id")
    labels = fetch_labels(referenced)
    facts = db_years([item["id"] for item in with_qid])

    stats = Counter()
    samples = []
    updates = {}
    for item in selected:
        qid = known.get(item["name"])
        entity = entities.get(qid) if qid else None
        if args.templates:
            text, phrase = build_template_summary(
                item["name"], item["category"], item["summary"] or "", entity, labels
            )
        else:
            if not entity:
                stats["no_entity"] += 1
                continue
            if args.synthetic:
                text, phrase = build_class_summary(item["name"], entity, labels)
            else:
                text, phrase = build_summary(
                    item["name"], item["category"], item["kind"], entity, labels,
                    facts.get(item["id"]), min_length=15 if args.english else 25,
                    old_summary=item["summary"] or "",
                )
        if not text:
            stats[phrase or "rejected"] += 1
            continue
        old = item["summary"] or ""
        if (
            args.english
            and item["kind"] != "person"
            and "Год выхода" not in text
            and len(text) < len(old) * 0.75
        ):
            stats["too_little"] += 1
            continue
        if (
            not (args.english or args.synthetic or args.templates)
            and len(text) + 10 < len(old)
            and not is_bad_category(item["category"])
        ):
            stats["shorter_than_old"] += 1
            continue
        updates[item["id"]] = (text, phrase)
        stats["ready"] += 1
        if len(samples) < args.samples:
            samples.append((item["id"], item["name"], old, text, phrase))

    print(f"Готово описаний: {stats['ready']:,}")
    print("Причины пропуска:", dict(stats.most_common()))
    for eid, name, old, text, phrase in samples:
        print(f"\n#{eid} {name} [{phrase}]\n  было: {old[:110]}\n  стало: {text[:180]}")

    REPORT.write_text(
        json.dumps(
            {
                "generated": datetime.now().isoformat(timespec="seconds"),
                "selected": len(selected),
                "with_qid": len(with_qid),
                "stats": dict(stats),
                "samples": [
                    {"id": eid, "name": name, "old": old, "new": text, "phrase": phrase}
                    for eid, name, old, text, phrase in samples
                ],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    if not args.apply or not updates:
        return

    df = pd.read_parquet(ENTITIES)
    changed = 0
    for idx, row in enumerate(df.itertuples(index=False)):
        if row.id not in updates:
            continue
        text, phrase = updates[row.id]
        df.at[idx, "summary_ru"] = text
        if is_bad_category(row.category) or not has_cyrillic(row.category):
            df.at[idx, "category"] = phrase[:1].upper() + phrase[1:]
        changed += 1

    BACKUP.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ENTITIES, BACKUP / f"entities-wikidata-{datetime.now():%Y%m%d-%H%M%S}.parquet")
    temp = ENTITIES.with_suffix(".parquet.tmp")
    pq.write_table(pa.Table.from_pandas(df, preserve_index=False), temp, compression="zstd", compression_level=19, data_page_size=16 * 1024 * 1024)
    os.replace(temp, ENTITIES)
    print(f"\nЗаписано описаний: {changed:,}")


if __name__ == "__main__":
    main()

