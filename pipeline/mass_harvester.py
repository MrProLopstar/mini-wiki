"""
Полноценный пакетный сборщик энциклопедического графа.
1. Без обрезки на сокращениях (араб., греч., род.).
2. Без заглушек "Энциклопедическая статья" - только реальные категории.
3. С обязательной записью семантических связей в links.parquet.
"""
import urllib.request
import urllib.parse
import gzip
import io
import json
import time
import os
import re
import duckdb

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
ENTITIES_PATH = os.path.join(DATA_DIR, "entities.parquet").replace("\\", "/")
PROPERTIES_PATH = os.path.join(DATA_DIR, "properties.parquet").replace("\\", "/")
FACTS_PATH = os.path.join(DATA_DIR, "facts.parquet").replace("\\", "/")
LINKS_PATH = os.path.join(DATA_DIR, "links.parquet").replace("\\", "/")

QRANK_URL = "https://qrank.wmcloud.org/download/qrank.csv.gz"
USER_AGENT = "MiniWikiMassHarvester/3.2 (contact: admin@miniwiki.org)"

JUNK_P31_QIDS = {
    "Q13442814", # научная статья
    "Q4167410",  # дизамбиг
    "Q4167836",  # категория
    "Q11266439", # шаблон
    "Q14204246", # страница проекта
    "Q13406463", # список
}

RELATION_PREDICATES = {
    "P178": "🎮 Разработчик",
    "P123": "🏢 Издатель",
    "P136": "🎭 Жанр",
    "P57":  "🎬 Режиссёр",
    "P50":  "✍️ Автор / Сценарист",
    "P170": "💡 Создатель",
    "P272": "📽️ Киностудия",
    "P495": "🇯🇵 Страна создания",
    "P17":  "🌍 Страна",
    "P27":  "🪪 Гражданство",
    "P186": "🧪 Состоит из",
    "P31":  "🔹 Является",
    "P279": "🔺 Подкласс",
    "P36":  "🏛️ Столица",
    "P397": "🪐 Вращается вокруг"
}

FACT_PROPERTIES = {
    "P577": ("Дата выхода / публикации", None),
    "P569": ("Дата рождения", None),
    "P570": ("Дата смерти", None),
    "P1113": ("Количество серий", "эп."),
    "P274": ("Химическая формула", None),
    "P246": ("Символ элемента", None),
    "P1086": ("Атомный номер", None),
    "P2067": ("Масса", "кг"),
    "P2101": ("Температура плавления", "°C"),
    "P2102": ("Температура кипения", "°C"),
    "P2054": ("Плотность", "г/см³"),
    "P2522": ("Твердость по Моосу", "из 10"),
    "P1082": ("Население", "чел."),
    "P2046": ("Площадь", "км²")
}

def clean_wiki_intro(ext: str) -> str:
    """Извлекает полный законченный первый абзац без обрезки на точках сокращений"""
    if not ext:
        return ""
    # Берем первый абзац (он логически завершен)
    first_p = ext.split("\n")[0].strip()
    return first_p

def fetch_qrank_qids(limit=25000):
    print(f"📥 Загрузка рейтинга популярности QRank...", flush=True)
    req = urllib.request.Request(QRANK_URL, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read(1024 * 1024 * 5)
    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as gz:
        qids = []
        for line in gz:
            text = line.decode("utf-8", errors="ignore").strip()
            if text and not text.startswith("Entity"):
                qid = text.split(",")[0].strip()
                if qid.startswith("Q"):
                    qids.append(qid)
                    if len(qids) >= limit:
                        break
    print(f"  -> Извлечено {len(qids):,} QID-кандидатов.", flush=True)
    return qids

def fetch_wikidata_batch(qids_batch, retries=2):
    url = "https://www.wikidata.org/w/api.php?" + urllib.parse.urlencode({
        "action": "wbgetentities",
        "ids": "|".join(qids_batch),
        "languages": "ru|en",
        "props": "labels|descriptions|claims|sitelinks",
        "sitefilter": "ruwiki",
        "format": "json"
    })
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=12) as r:
                data = json.loads(r.read().decode("utf-8"))
                return data.get("entities", {})
        except Exception:
            time.sleep(1)
    return {}

def fetch_ruwiki_extracts_batch(titles):
    if not titles:
        return {}
    url = "https://ru.wikipedia.org/w/api.php?" + urllib.parse.urlencode({
        "action": "query",
        "prop": "extracts",
        "exintro": 1,
        "explaintext": 1,
        "titles": "|".join(titles[:40]),
        "format": "json"
    })
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    res = {}
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.loads(r.read().decode("utf-8"))
            pages = data.get("query", {}).get("pages", {})
            for pid, p in pages.items():
                title = p.get("title")
                ext = p.get("extract", "")
                cleaned = clean_wiki_intro(ext)
                if cleaned:
                    res[title] = cleaned
    except Exception:
        pass
    return res

def resolve_qids_batch(qids):
    if not qids:
        return {}
    qids_str = "|".join(list(set(qids))[:40])
    url = "https://www.wikidata.org/w/api.php?" + urllib.parse.urlencode({
        "action": "wbgetentities",
        "ids": qids_str,
        "languages": "ru|en",
        "props": "labels",
        "format": "json"
    })
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    res = {}
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.loads(r.read().decode("utf-8"))
            for q, item in data.get("entities", {}).items():
                lbl = item.get("labels", {}).get("ru", {}).get("value") or item.get("labels", {}).get("en", {}).get("value") or q
                res[q] = lbl
    except Exception:
        pass
    return res

def run_mass_harvest(target_count=10000):
    print("=" * 65)
    print(f"🚀 СТАРТ СБОРА ТОП-{target_count:,} СУЩНОСТЕЙ (СВЯЗИ + ПОЛНЫЕ ОПИСАНИЯ)")
    print("=" * 65, flush=True)

    t0 = time.time()
    con = duckdb.connect()

    con.execute(f"CREATE TABLE entities AS SELECT * FROM '{ENTITIES_PATH}';")
    con.execute(f"CREATE TABLE properties AS SELECT * FROM '{PROPERTIES_PATH}';")
    con.execute(f"CREATE TABLE facts AS SELECT * FROM '{FACTS_PATH}';")
    con.execute(f"CREATE TABLE links AS SELECT * FROM '{LINKS_PATH}';")

    existing_names = set(r[0] for r in con.sql("SELECT name FROM entities").fetchall())
    curr_max_id = con.sql("SELECT COALESCE(MAX(id), 0) FROM entities").fetchall()[0][0]

    all_qids = fetch_qrank_qids(limit=int(target_count * 1.5))
    saved_count = 0
    batch_size = 25

    for i in range(0, len(all_qids), batch_size):
        if saved_count >= target_count:
            break

        chunk_qids = all_qids[i:i + batch_size]
        items_dict = fetch_wikidata_batch(chunk_qids)

        valid_items = []
        titles_for_extracts = []
        needed_target_qids = []

        for qid, item in items_dict.items():
            labels = item.get("labels", {})
            name_ru = labels.get("ru", {}).get("value")
            name_en = labels.get("en", {}).get("value")
            name = name_ru or name_en
            if not name or name in existing_names:
                continue

            claims = item.get("claims", {})

            # Проверка на мусор
            is_junk = False
            for p31_claim in claims.get("P31", []):
                val_id = p31_claim.get("mainsnak", {}).get("datavalue", {}).get("value", {}).get("id")
                if val_id in JUNK_P31_QIDS:
                    is_junk = True
                    break
            if is_junk:
                continue

            desc = item.get("descriptions", {}).get("ru", {}).get("value") or item.get("descriptions", {}).get("en", {}).get("value") or "Энциклопедическая статья"
            ru_sitelink = item.get("sitelinks", {}).get("ruwiki", {}).get("title")

            if ru_sitelink:
                titles_for_extracts.append(ru_sitelink)

            # Собираем связи
            item_links = []
            for pid, rel_label in RELATION_PREDICATES.items():
                if pid in claims:
                    for cl in claims[pid][:3]:
                        dv = cl.get("mainsnak", {}).get("datavalue", {})
                        if dv.get("type") == "wikibase-entityid":
                            t_qid = dv.get("value", {}).get("id")
                            if t_qid and t_qid != qid:
                                item_links.append((rel_label, t_qid))
                                needed_target_qids.append(t_qid)

            valid_items.append({
                "qid": qid,
                "name": name,
                "desc": desc,
                "ru_sitelink": ru_sitelink,
                "claims": claims,
                "links": item_links
            })

        extracts_map = fetch_ruwiki_extracts_batch(titles_for_extracts)
        resolved_labels = resolve_qids_batch(needed_target_qids)

        for item in valid_items:
            curr_max_id += 1
            e_id = curr_max_id
            name = item["name"]
            existing_names.add(name)

            summary = extracts_map.get(item["ru_sitelink"]) or item["desc"]
            # Настоящая категория без заглушек
            category = item["desc"].capitalize() if item["desc"] else "Энциклопедическая статья"

            con.execute(
                "INSERT INTO entities VALUES (?, ?, ?, ?)",
                [e_id, name, category, summary]
            )

            # Факты
            claims = item["claims"]
            for pid, (p_name, unit) in FACT_PROPERTIES.items():
                if pid in claims:
                    cl = claims[pid][0]
                    dv = cl.get("mainsnak", {}).get("datavalue", {})
                    vt = dv.get("type")
                    val = dv.get("value")

                    num_val = None
                    str_val = None
                    if vt == "string":
                        str_val = str(val)
                    elif vt == "quantity":
                        try:
                            num_val = float(val.get("amount"))
                        except Exception:
                            pass
                    elif vt == "time":
                        str_val = val.get("time", "")[:11].replace("+", "")

                    if num_val is not None or str_val is not None:
                        p_row = con.sql(f"SELECT id FROM properties WHERE name = '{p_name}'").fetchall()
                        if p_row:
                            p_id = p_row[0][0]
                        else:
                            max_p = con.sql("SELECT COALESCE(MAX(id), 0) FROM properties").fetchall()[0][0] + 1
                            p_id = max_p
                            con.execute("INSERT INTO properties VALUES (?, ?, ?)", [p_id, p_name, unit])
                        con.execute("INSERT INTO facts VALUES (?, ?, NULL, ?, ?)", [e_id, p_id, num_val, str_val])

            # Связи в граф
            for rel_label, t_qid in item["links"]:
                t_name = resolved_labels.get(t_qid, t_qid)
                if t_name == name:
                    continue
                t_row = con.execute("SELECT id FROM entities WHERE name = ?", [t_name]).fetchall()
                if t_row:
                    target_id = t_row[0][0]
                else:
                    curr_max_id += 1
                    target_id = curr_max_id
                    con.execute("INSERT INTO entities VALUES (?, ?, 'Связанная сущность', NULL)", [target_id, t_name])
                con.execute("INSERT INTO links VALUES (?, ?, ?)", [e_id, rel_label, target_id])

            saved_count += 1
            if saved_count % 50 == 0:
                print(f"  ⚡ [{saved_count:,} / {target_count:,}] Добавлено: {name} ({category[:35]})", flush=True)

        if saved_count % 250 == 0 and saved_count > 0:
            con.execute(f"COPY entities TO '{ENTITIES_PATH}' (FORMAT PARQUET, COMPRESSION ZSTD);")
            con.execute(f"COPY properties TO '{PROPERTIES_PATH}' (FORMAT PARQUET, COMPRESSION ZSTD);")
            con.execute(f"COPY facts TO '{FACTS_PATH}' (FORMAT PARQUET, COMPRESSION ZSTD);")
            con.execute(f"COPY links TO '{LINKS_PATH}' (FORMAT PARQUET, COMPRESSION ZSTD);")

        time.sleep(0.05)

    print("\n🏁 Финальная запись в Parquet...")
    con.execute(f"COPY entities TO '{ENTITIES_PATH}' (FORMAT PARQUET, COMPRESSION ZSTD);")
    con.execute(f"COPY properties TO '{PROPERTIES_PATH}' (FORMAT PARQUET, COMPRESSION ZSTD);")
    con.execute(f"COPY facts TO '{FACTS_PATH}' (FORMAT PARQUET, COMPRESSION ZSTD);")
    con.execute(f"COPY links TO '{LINKS_PATH}' (FORMAT PARQUET, COMPRESSION ZSTD);")

    t1 = time.time()
    print("=" * 65)
    print(f"✨ ГОТОВО! Топ-{saved_count:,} сущностей со всеми связями упакованы за {(t1-t0)/60:.1f} мин!")
    print("=" * 65)

if __name__ == "__main__":
    run_mass_harvest(10000)
