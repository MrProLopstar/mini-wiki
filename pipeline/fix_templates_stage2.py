# -*- coding: utf-8 -*-
"""Второй безопасный этап очистки шаблонных описаний сущностей.

Отбирает только те записи, чьё `summary_ru` всё ещё построено по шаблону
«<name> — научно-технический термин. …», «<name> — объект базы знаний. …»,
«<name> — объект научно-технической сферы. …», и заменяет шаблонную фразу
на конкретный тип:

  1. по категории — для однозначных категорий (SAFE_CATEGORIES из
     enrich_wikidata_fallback.py + небольшое расширение EXTRA_SAFE_CATEGORIES);
  2. по Викиданным — P31 / описание (ru) / P279 связанной сущности, только
     если метка сущности в Викиданных совпадает с названием статьи (иначе
     QID считается устаревшим и не используется).

Полезные хвосты фактов («Страна: …», «Население: …», «Включает в состав: …»,
«Часть целого: …», «Члены объединения: …» и т.п.) сохраняются, устаревшие
хвосты-списки связей («Связан со статьями: …» и родственные) удаляются.

QID, отсутствующие в data/wikidata_qids.jsonl, при наличии сети ищутся
только на чтение: локальный кэш QID не изменяется. При недоступности сети
скрипт безопасно деградирует до правил по категории.

Запуск:
  python pipeline/fix_templates_stage2.py --dry-run   # по умолчанию
  python pipeline/fix_templates_stage2.py --apply
  python pipeline/fix_templates_stage2.py --dry-run --offline
"""

import argparse
import json
import os
import re
import shutil
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

import duckdb
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parent))
import enrich_wikidata_fallback as ewf  # noqa: E402
from enrich_content import norm_text  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BASE = Path(__file__).resolve().parent.parent
DATA = BASE / "data"
ENTITIES = DATA / "entities.parquet"
QID_CACHE = DATA / "wikidata_qids.jsonl"
REPORT = DATA / "templates_stage2_report.json"
BACKUP = DATA / "backups"

# Категории из enrich_wikidata_fallback.SAFE_CATEGORIES, проверенные как
# однозначные типы. Остальные категории кандидатов (Суверен, Философ, Медье,
# Башня, Квартал, Ратуша и т.п.) либо ошибочны, либо неоднозначны и не
# используются как определение.
EXTRA_SAFE_CATEGORIES = {
    "операционная система",
    "валюта",
    "дуэт",
    "медье",
}
SAFE_CATEGORIES = {c.strip().lower() for c in ewf.SAFE_CATEGORIES} | EXTRA_SAFE_CATEGORIES

# Слова, не дающие полезного определения (включая исключения из
# build_template_summary и мусорные метки Викиданных).
WEAK_PHRASES = {
    "человек", "люди", "организм", "предмет", "объект", "понятие", "термин",
    "сущность", "группа", "класс", "тип", "вид", "род", "категория",
    "метакласс", "класс объектов", "группа людей", "стояние", "совокупность",
    "множество", "набор", "перечень", "список", "страница", "статья",
    "таксон", "спорт", "род занятий", "профессия", "занятие",
}
GENERIC_P31 = {
    "таксон", "спорт", "вид", "род", "группа", "категория", "тип", "класс",
    "род занятий", "профессия", "занятие", "человек", "люди",
}
BAD_PARTS = (
    "метакласс", "страница значений", "список", "перечень", "дизамбиг",
    "неоднознач", "викимедиа", "объект базы знаний",
    "объект научно-технической сферы", "научно-технический термин",
)
WIKIMEDIA_MARKERS = (
    "викимедиа", "страница значений", "статья-список", "список", "дизамбиг",
    "неоднознач", "страница в пространстве имён", "страница в проекте",
)

STALE_TAIL_RE = re.compile(
    r"^(?:Связан со статьями|Ассоциирован со следующими статьями энциклопедии|"
    r"Входит в смысловой контекст)\s*:",
    re.I,
)
TEMPLATE_PHRASE = (
    r"(?:научно-технический термин|объект научно-технической сферы|объект базы знаний)"
)
TEMPLATE_ANY_RE = re.compile(r" — " + TEMPLATE_PHRASE + r"\.", re.I)


def clean_ws(value):
    return re.sub(r"\s+", " ", str(value or "")).strip()


def has_cyrillic(text):
    return any("\u0400" <= ch <= "\u04ff" for ch in str(text or ""))


def parse_template(name, summary):
    """Возвращает (tail, stale_removed) или None, если описание не шаблонное."""
    name = str(name or "")
    text = str(summary or "")
    tokens = name.split()
    if not tokens:
        return None
    prefix = r"\s+".join(re.escape(token) for token in tokens)
    match = re.match(
        prefix + r"\s+—\s+" + TEMPLATE_PHRASE + r"\.\s*(.*)$",
        text,
        re.I | re.S,
    )
    if not match:
        return None
    raw_tail = clean_ws(match.group(1))
    stale = bool(STALE_TAIL_RE.match(raw_tail))
    return ("" if stale else raw_tail), stale


def clean_description(raw):
    text = clean_ws(raw)
    text = re.sub(r"\s*\([^)]*\d[^)]*\)", "", text).strip().rstrip(".")
    if not text:
        return ""
    return text[0].lower() + text[1:]


def phrase_problem(phrase, name):
    """None, если фраза годится как сказуемое; иначе код причины."""
    raw = clean_ws(phrase)
    if not raw:
        return "empty"
    low = raw.lower().strip(" .")
    if not has_cyrillic(low):
        return "no_russian"
    if (
        not ewf.good_phrase(low)
        or low in WEAK_PHRASES
        or any(part in low for part in BAD_PARTS)
        or re.search(r"[.;:!?]", low)
        or len(low.split()) > 12
    ):
        return "weak_or_bad"
    phrase_norm = norm_text(low)
    name_norm = norm_text(name)
    if not phrase_norm or phrase_norm == name_norm or name_norm.startswith(phrase_norm + " "):
        return "tautology"
    return None


def phrase_ok(phrase, name):
    return phrase_problem(phrase, name) is None


def resolve_qid_phrase(name, entity, labels):
    """Подбирает фразу по P31 / ru-описанию / P279. Возвращает (phrase, source, reason)."""
    if not entity:
        return "", "", "qid_no_entity"
    self_labels = [
        item.get("value")
        for item in (entity.get("labels") or {}).values()
        if isinstance(item, dict) and item.get("value")
    ]
    if not any(norm_text(label) == norm_text(name) for label in self_labels):
        return "", "", "qid_label_mismatch"

    claims = entity.get("claims") or {}
    p31 = [
        clean_ws(labels.get(qid, "")).lower()
        for tag, qid in ewf.claim_values(claims, "P31")
        if tag == "id"
    ]
    p31 = [label for label in p31 if label]
    p279 = [
        clean_ws(labels.get(qid, "")).lower()
        for tag, qid in ewf.claim_values(claims, "P279")
        if tag == "id"
    ]
    p279 = [label for label in p279 if label]
    raw_desc = clean_ws((entity.get("descriptions") or {}).get("ru", {}).get("value"))
    desc = clean_description(raw_desc)

    # Порядок: P31 -> ru-описание -> P279 (первый подходящий кандидат).
    candidates = [("qid_P31", label) for label in p31]
    if desc:
        candidates.append(("qid_desc", desc))
    candidates.extend(("qid_P279", label) for label in p279)

    all_labels = p31 + p279 + ([raw_desc.lower()] if raw_desc else [])
    saw_wikimedia = any(
        marker in label for label in all_labels for marker in WIKIMEDIA_MARKERS
    )
    had_weak = False
    had_tautology = False
    for source, candidate in candidates:
        problem = phrase_problem(candidate, name)
        if problem is None:
            if candidate.lower() in GENERIC_P31:
                had_weak = True
                continue
            return candidate, source, ""
        if problem == "tautology":
            had_tautology = True
        elif problem == "weak_or_bad":
            had_weak = True

    if saw_wikimedia:
        return "", "", "qid_disambiguation_list"
    if had_tautology and not had_weak:
        return "", "", "qid_tautology"
    if had_weak or had_tautology:
        return "", "", "qid_weak_phrase"
    return "", "", "qid_no_russian_phrase"


def resolve_missing_qids_online(names, delay=0.35):
    """Ищет QID для имён вне локального кэша. Только чтение, кэш не меняется."""
    found = {}
    latin = [name for name in names if ewf.cyr_ratio(name) < 0.2]
    cyr = [name for name in names if ewf.cyr_ratio(name) >= 0.2]

    batches = [latin[i : i + 25] for i in range(0, len(latin), 25)]
    for index, batch in enumerate(batches, 1):
        data = ewf.api_get(
            ewf.EN_API,
            {
                "action": "query",
                "titles": "|".join(batch),
                "redirects": "1",
                "prop": "pageprops",
                "ppprop": "wikibase_item",
                "format": "json",
            },
        )
        query = (data or {}).get("query") or {}
        normalized = {item["from"]: item["to"] for item in query.get("normalized", [])}
        redirects = {item["from"]: item["to"] for item in query.get("redirects", [])}
        pages = {page.get("title"): page for page in (query.get("pages") or {}).values()}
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
        if index % 5 == 0 or index == len(batches):
            print(f"  enwiki {index}/{len(batches)} батчей, QID найдено: {len(found)}", flush=True)
        time.sleep(delay)

    for index, name in enumerate(cyr, 1):
        data = ewf.api_get(
            ewf.WD_API,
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
        for hit in (data or {}).get("search", []):
            if norm_text(hit.get("label") or "") == norm_text(name):
                found[name] = hit.get("id")
                break
        if index % 25 == 0 or index == len(cyr):
            print(f"  wikidata-поиск {index}/{len(cyr)}, QID найдено: {len(found)}", flush=True)
        time.sleep(delay)
    return found


def fetch_entities(qids, delay=0.25):
    result = {}
    qids = sorted({qid for qid in qids if qid})
    batches = [qids[i : i + 40] for i in range(0, len(qids), 40)]
    for index, batch in enumerate(batches, 1):
        data = ewf.api_get(
            ewf.WD_API,
            {
                "action": "wbgetentities",
                "ids": "|".join(batch),
                "props": "claims|descriptions|labels",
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


def fetch_labels(qids, delay=0.25):
    labels = {}
    qids = sorted({qid for qid in qids if qid})
    batches = [qids[i : i + 45] for i in range(0, len(qids), 45)]
    for index, batch in enumerate(batches, 1):
        data = ewf.api_get(
            ewf.WD_API,
            {
                "action": "wbgetentities",
                "ids": "|".join(batch),
                "props": "labels",
                "languages": "ru|en",
                "format": "json",
            },
        )
        for qid, entity in ((data or {}).get("entities") or {}).items():
            entity_labels = entity.get("labels") or {}
            labels[qid] = (
                (entity_labels.get("ru") or {}).get("value")
                or (entity_labels.get("en") or {}).get("value")
                or ""
            )
        if index % 10 == 0 or index == len(batches):
            print(f"  labels {index}/{len(batches)} батчей", flush=True)
        time.sleep(delay)
    return labels


def build_summary(name, phrase, tail):
    return f"{name} — {phrase}." + (f" {tail}" if tail else "")


def pick_examples(ready, limit=30):
    groups = defaultdict(list)
    for item in ready:
        groups[item["source"]].append(item)
    order = ["category", "qid_P31", "qid_desc", "qid_P279"]
    index = Counter()
    picked = []
    while len(picked) < limit:
        progressed = False
        for source in order:
            if index[source] < len(groups[source]) and len(picked) < limit:
                picked.append(groups[source][index[source]])
                index[source] += 1
                progressed = True
        if not progressed:
            break
    return picked


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="только отчёт, ничего не менять (по умолчанию)")
    mode.add_argument("--apply", action="store_true", help="записать изменения в data/entities.parquet")
    parser.add_argument("--offline", action="store_true", help="не обращаться к сети (только правила по категории)")
    parser.add_argument("--samples", type=int, default=30, help="сколько примеров показать и сохранить в отчёте")
    args = parser.parse_args()
    do_apply = bool(args.apply)

    con = duckdb.connect()
    rows = con.sql(f"SELECT id, name, category, summary_ru FROM '{ENTITIES}' ORDER BY id").fetchall()
    con.close()
    print(f"Всего записей в entities.parquet: {len(rows):,}")

    candidates = []
    for eid, name, category, summary in rows:
        name = str(name or "")
        category = str(category or "")
        summary = str(summary or "")
        parsed = parse_template(name, summary)
        if parsed is None:
            continue
        tail, stale_removed = parsed
        candidates.append(
            {
                "id": int(eid),
                "name": name,
                "category": category,
                "old": summary,
                "tail": tail,
                "stale_removed": stale_removed,
            }
        )
    print(f"Шаблонных описаний (кандидатов): {len(candidates):,}")

    known = dict(ewf.load_qid_cache())
    cached_count = sum(1 for item in candidates if known.get(item["name"]))

    network_ok = False
    online_resolved = {}
    entities = {}
    labels = {}
    if not args.offline:
        probe = ewf.api_get(
            ewf.WD_API,
            {
                "action": "wbgetentities",
                "ids": "Q564",
                "props": "labels",
                "languages": "ru",
                "format": "json",
            },
            tries=2,
        )
        network_ok = bool(probe and "entities" in probe)
    if args.offline:
        print("Режим --offline: Викиданные не запрашиваются, только правила по категории.")
    elif not network_ok:
        print("Сеть/Викиданные недоступны: только правила по категории.")
    else:
        missing = [
            item["name"]
            for item in candidates
            if not known.get(item["name"])
            and len(item["name"]) >= 2
            and "|" not in item["name"]
            and "\n" not in item["name"]
        ]
        print(f"QID в локальном кэше: {cached_count}; ищем в сети для {len(missing)} имён…", flush=True)
        try:
            online_resolved = resolve_missing_qids_online(missing)
        except Exception as exc:  # noqa: BLE001
            print(f"Поиск QID прерван ошибкой: {exc}")
            online_resolved = {}
        known.update(online_resolved)
        print(f"QID найдено в сети дополнительно: {len(online_resolved)}")
        qids = {known[item["name"]] for item in candidates if known.get(item["name"])}
        try:
            entities = fetch_entities(qids)
            referenced = set()
            for entity in entities.values():
                claims = entity.get("claims") or {}
                for pid in ("P31", "P279"):
                    referenced.update(
                        qid for tag, qid in ewf.claim_values(claims, pid) if tag == "id"
                    )
            labels = fetch_labels(referenced)
        except Exception as exc:  # noqa: BLE001
            print(f"Загрузка Викиданных прервана ошибкой: {exc}")
            entities, labels = {}, {}

    ready = []
    skipped_reasons = Counter()
    for item in candidates:
        name = item["name"]
        low_cat = item["category"].strip().lower()
        phrase = ""
        source = ""
        reason = ""

        if low_cat in SAFE_CATEGORIES:
            if phrase_ok(low_cat, name) and norm_text(low_cat) not in norm_text(name):
                phrase, source = low_cat, "category"
            else:
                reason = "category_tautology"

        if not phrase:
            if args.offline or not network_ok:
                if not reason:
                    reason = "offline_or_no_network"
            else:
                qid = known.get(name)
                if qid:
                    qphrase, qsource, qreason = resolve_qid_phrase(
                        name, entities.get(qid), labels
                    )
                    if qphrase:
                        phrase, source, reason = qphrase, qsource, ""
                    elif not reason:
                        reason = qreason
                elif not reason:
                    reason = "no_qid"

        if not phrase:
            skipped_reasons[reason or "no_phrase"] += 1
            continue

        new_summary = build_summary(name, phrase, item["tail"])
        if new_summary == item["old"]:
            skipped_reasons["unchanged"] += 1
            continue
        if len(new_summary) < 8:
            skipped_reasons["too_short"] += 1
            continue
        if TEMPLATE_ANY_RE.search(new_summary):
            skipped_reasons["self_check_failed"] += 1
            continue
        if not new_summary.startswith(f"{name} — {phrase}."):
            skipped_reasons["self_check_failed"] += 1
            continue
        ready.append(
            {
                "id": item["id"],
                "name": name,
                "category": item["category"],
                "source": source,
                "phrase": phrase,
                "old": item["old"],
                "new": new_summary,
                "tail": item["tail"],
                "stale_removed": item["stale_removed"],
            }
        )

    by_source = Counter(item["source"] for item in ready)
    tails_preserved = sum(1 for item in ready if item["tail"])
    stale_removed = sum(1 for item in ready if item["stale_removed"])
    examples = pick_examples(ready, args.samples)

    print(f"\nГотово описаний: {len(ready):,} из {len(candidates):,} кандидатов")
    print(f"По источникам: {dict(by_source)}")
    print(f"Полезных хвостов сохранено: {tails_preserved}; устаревших хвостов-списков убрано: {stale_removed}")
    print(f"Пропущено: {sum(skipped_reasons.values())}; причины: {dict(skipped_reasons.most_common())}")
    print(f"\nПримеры ({len(examples)}):")
    for item in examples:
        print(f"\n#{item['id']} {item['name']} [{item['category']}] ({item['source']})")
        print(f"  было:  {item['old'][:190]}")
        print(f"  стало: {item['new'][:230]}")

    report = {
        "generated": datetime.now().isoformat(timespec="seconds"),
        "mode": "apply" if do_apply else "dry-run",
        "candidates": len(candidates),
        "ready": len(ready),
        "skipped": sum(skipped_reasons.values()),
        "skip_reasons": dict(skipped_reasons.most_common()),
        "ready_by_source": dict(by_source),
        "tails": {"preserved": tails_preserved, "stale_removed": stale_removed},
        "qids": {
            "offline": bool(args.offline),
            "network_available": network_ok,
            "cached_for_candidates": cached_count,
            "online_resolved_for_candidates": sum(
                1 for item in candidates if item["name"] in online_resolved
            ),
            "with_qid": sum(1 for item in candidates if known.get(item["name"])),
        },
        "examples": [
            {
                "id": item["id"],
                "name": item["name"],
                "category": item["category"],
                "source": item["source"],
                "phrase": item["phrase"],
                "old": item["old"],
                "new": item["new"],
            }
            for item in examples
        ],
        "ready_ids": [item["id"] for item in ready],
    }
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nОтчёт: {REPORT}")

    if not do_apply:
        print("Dry-run: data/entities.parquet не изменялся.")
        return
    if not ready:
        print("Изменений нет.")
        return

    updates = {item["id"]: item["new"] for item in ready}
    df = pd.read_parquet(ENTITIES)
    changed = 0
    for idx, row in enumerate(df.itertuples(index=False)):
        new_summary = updates.get(int(row.id))
        if new_summary is None:
            continue
        df.at[idx, "summary_ru"] = new_summary
        changed += 1
    if changed != len(updates):
        raise SystemExit(f"Обновлено строк {changed}, ожидалось {len(updates)}; запись отменена")

    BACKUP.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_path = BACKUP / f"entities-stage2-{stamp}.parquet"
    shutil.copy2(ENTITIES, backup_path)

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
    if len(check) != len(df):
        temp.unlink(missing_ok=True)
        raise SystemExit(f"Проверка после записи не пройдена: строк {len(check)} вместо {len(df)}")
    check_index = {int(row.id): idx for idx, row in check.iterrows()}
    for eid, new_summary in updates.items():
        cidx = check_index.get(eid)
        if cidx is None or str(check.at[cidx, "summary_ru"]) != new_summary:
            temp.unlink(missing_ok=True)
            raise SystemExit(f"#{eid}: проверка после записи не пройдена")

    os.replace(temp, ENTITIES)
    print(f"\nЗаписано описаний: {changed:,}")
    print(f"Бэкап: {backup_path}")


if __name__ == "__main__":
    main()
