import urllib.request
import urllib.parse
import json
import duckdb
import os
import sys
import time
import re

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
ENTITIES_PATH = os.path.join(DATA_DIR, "entities.parquet").replace("\\", "/")
PROPERTIES_PATH = os.path.join(DATA_DIR, "properties.parquet").replace("\\", "/")
FACTS_PATH = os.path.join(DATA_DIR, "facts.parquet").replace("\\", "/")
REL_TYPES_PATH = os.path.join(DATA_DIR, "relation_types.parquet").replace("\\", "/")
LINKS_PATH = os.path.join(DATA_DIR, "links.parquet").replace("\\", "/")

USER_AGENT = "MiniWikiOfflineKnowledgeBase/3.0 (academic; concise encyclopedic extractor)"

# 63 структурных предиката онтологии
ONTOLOGY_CONFIG = {
    # 1. ТАКСОНОМИЯ И ОНТОЛОГИЯ (1-10)
    "P31":   (1,  "Таксономия и иерархия", "🔹 Является (тип/класс)", "🔹 Экземпляры"),
    "P279":  (2,  "Таксономия и иерархия", "🔺 Подкласс / категория", "🔻 Включает подклассы"),
    "P361":  (3,  "Таксономия и иерархия", "🧩 Часть целого", "📦 Включает в состав"),
    "P527":  (4,  "Таксономия и иерархия", "📦 Состоит из частей", "🧩 Входит в состав"),
    "P463":  (5,  "Таксономия и иерархия", "👥 Входит в группу / союз", "👥 Члены объединения"),

    # 2. МЕДИЦИНА И ЗДОРОВЬЕ (11-20)
    "P780":  (11, "Медицина и здоровье", "🩺 Симптом / синдром", "🩺 Симптом при"),
    "P2176": (12, "Медицина и здоровье", "💊 Лекарство / терапия", "💊 Применяется при"),
    "P828":  (13, "Медицина и здоровье", "🔬 Причина / возбудитель", "🔬 Вызывает патологии"),
    "P927":  (14, "Медицина и здоровье", "🫀 Анатомическая локализация", "🫀 Заболевания органа"),
    "P1995": (15, "Медицина и здоровье", "👨‍⚕️ Раздел медицины", "👨‍⚕️ Изучаемые патологии"),

    # 3. ИСТОРИЯ, ВЛАСТЬ И ПОЛИТИКА (21-30)
    "P155":  (21, "История и власть", "⏳ Предшественник", "⏳ Преемник"),
    "P156":  (22, "История и власть", "⏳ Преемник", "⏳ Предшественник"),
    "P607":  (23, "История и власть", "⚔️ Военный конфликт / битва", "⚔️ Участники и события"),
    "P112":  (24, "История и власть", "🏛️ Основатель", "🏛️ Основанное"),
    "P39":   (25, "История и власть", "👑 Должность / титул", "👑 Занимавшие должность"),
    "P102":  (26, "История и власть", "🗳️ Политическая партия", "🗳️ Члены партии"),
    "P1365": (27, "История и власть", "📜 Заменил", "📜 Был заменён на"),
    "P1366": (28, "История и власть", "📜 Был заменён на", "📜 Заменил"),
    "P793":  (29, "История и власть", "📅 Историческое событие", "📅 Участники и объекты"),

    # 4. НАУКА, ТВОРЧЕСТВО И ИЗОБРЕТЕНИЯ (31-45)
    "P800":  (31, "Наука и творчество", "💡 Изобретения / труды", "⚙️ Создатель / автор"),
    "P61":   (32, "Наука и творчество", "⚙️ Изобретатель / открыватель", "💡 Изобретения / открытия"),
    "P170":  (33, "Наука и творчество", "💡 Создатель", "💡 Созданное"),
    "P50":   (34, "Наука и творчество", "✍️ Автор", "✍️ Произведения автора"),
    "P178":  (35, "Наука и творчество", "🎮 Разработчик", "🎮 Разработанное"),
    "P123":  (36, "Наука и творчество", "🏢 Издатель", "🏢 Изданное"),
    "P106":  (37, "Наука и творчество", "👔 Профессия", "👔 Персоналии"),
    "P101":  (38, "Наука и творчество", "🔬 Сфера деятельности", "🔬 Деятели науки"),
    "P166":  (39, "Наука и творчество", "🏆 Награда", "🏆 Лауреаты"),
    "P108":  (40, "Наука и творчество", "🏢 Организация / работодатель", "🏢 Сотрудники"),
    "P138":  (41, "Наука и творчество", "🏷️ Названо в честь", "🏷️ Названо в честь персоны"),
    "P184":  (42, "Наука и творчество", "🎓 Научный руководитель", "🎓 Ученики"),
    "P802":  (43, "Наука и творчество", "🎓 Ученики", "🎓 Научный руководитель"),

    # 5. ИНЖЕНЕРИЯ, ТЕХНОЛОГИИ И МАТЕРИАЛЫ (46-60)
    "P186":  (46, "Инженерия и материалы", "🧪 Материал / хим. состав", "🧪 Изделия из материала"),
    "P366":  (47, "Инженерия и материалы", "🛠️ Назначение / применение", "🛠️ Средства применения"),
    "P2283": (48, "Инженерия и материалы", "🔋 Использует технологию", "🔋 Применяется в"),
    "P1056": (49, "Инженерия и материалы", "⚙️ Производимый продукт", "⚙️ Производитель"),
    "P2563": (50, "Инженерия и материалы", "💎 Сингония кристаллов", "💎 Минералы сингонии"),
    "P277":  (51, "Инженерия и материалы", "💻 Язык программирования", "💻 Проекты на языке"),
    "P306":  (52, "Инженерия и материалы", "🖥️ Операционная система", "🖥️ Софт для ОС"),
    "P400":  (53, "Инженерия и материалы", "🕹️ Платформа", "🕹️ Продукты платформы"),
    "P1343": (54, "Инженерия и материалы", "📐 Описано в стандарте / ГОСТ", "📐 Объекты стандарта"),
    "P2079": (55, "Инженерия и материалы", "🏭 Способ изготовления", "🏭 Изделия техпроцесса"),

    # 6. БИОЛОГИЯ И ПРИРОДА (61-65)
    "P171":  (61, "Биология и природа", "🧬 Родительский таксон", "🧬 Дочерние таксоны"),
    "P105":  (62, "Биология и природа", "🏷️ Таксономический ранг", "🏷️ Таксоны ранга"),
    "P183":  (63, "Биология и природа", "🌿 Ареал обитания / эндемик", "🌿 Флора и фауна региона"),

    # 7. КУЛЬТУРА, МЕДИА И ИСКУССТВО (66-75)
    "P136":  (66, "Культура и медиа", "🎭 Жанр", "🎭 Произведения жанра"),
    "P57":   (67, "Культура и медиа", "🎬 Режиссёр", "🎬 Фильмы режиссёра"),
    "P272":  (68, "Культура и медиа", "📽️ Киностудия / лейбл", "📽️ Релизы студии"),
    "P144":  (69, "Культура и медиа", "📖 Основано на", "📖 Адаптации и ремейки"),
    "P179":  (70, "Культура и медиа", "🌌 Медиафраншиза / цикл", "🌌 Произведения цикла"),
    "P674":  (71, "Культура и медиа", "👤 Персонажи", "👤 Появляется в"),
    "P1441": (72, "Культура и медиа", "📖 Появляется в произведении", "👤 Персонажи"),
    "P495":  (73, "Культура и медиа", "🇯🇵 Страна создания", "🇯🇵 Произведения страны"),

    # 8. ГЕОГРАФИЯ И АСТРОНОМИЯ (76-85)
    "P17":   (76, "География и астрономия", "🌍 Страна", "🌍 Объекты страны"),
    "P27":   (77, "География и астрономия", "🪪 Гражданство", "🪪 Граждане страны"),
    "P36":   (78, "География и астрономия", "🏛️ Столица / центр", "🏛️ Государство / регион"),
    "P131":  (79, "География и астрономия", "📍 Расположено в", "📍 Достопримечательности"),
    "P47":   (80, "География и астрономия", "🌐 Граничит с", "🌐 Граничит с"),
    "P403":  (81, "География и астрономия", "🌊 Впадает в", "🌊 Притоки"),
    "P397":  (82, "География и астрономия", "🪐 Вращается вокруг", "🪐 Спутники"),
    "P159":  (83, "География и астрономия", "🏢 Штаб-квартира", "🏢 Базирующиеся компании"),
    "P282":  (84, "География и астрономия", "✍️ Система письменности", "✍️ Языки письменности"),
    "P140":  (85, "География и астрономия", "🕊️ Религия / верование", "🕊️ Приверженцы")
}

FACT_PROPERTIES = {
    "P274":  (1,  "Химическая формула", None),
    "P2054": (10, "Плотность", "г/см³"),
    "P2101": (11, "Температура плавления", "°C"),
    "P577":  (12, "Дата выхода / публикации", None),
    "P569":  (13, "Дата рождения", None),
    "P570":  (14, "Дата смерти", None),
    "P2067": (15, "Масса", "кг"),
    "P1082": (16, "Население", "чел."),
    "P2046": (17, "Площадь", "км²"),
    "P1113": (18, "Количество серий", "эп."),
    "P2102": (19, "Температура кипения", "°C"),
    "P246":  (20, "Символ элемента", None),
    "P1086": (21, "Атомный номер", None),
    "P2635": (22, "Количество томов", "т."),
    "P2522": (23, "Твердость по Моосу", "из 10")
}

def safe_fetch(url: str, retries=3):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=12) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(1.5 * (attempt + 1))
            else:
                break
        except Exception:
            time.sleep(1)
    return {}

def clean_summary_text(text: str) -> str:
    """Удаляет лингвистические пометы, этимологию и исключает обрезание на сокращениях с точками"""
    if not text:
        return ""
    text = text.replace('\u0301', '')
    first_para = text.split('\n')[0].strip()
    
    life_match = re.search(r'\((?:[^)]*?)(\b\d{1,4}\s*(?:г\.|в\.|до н\.э\.)?\s*—\s*\d{1,4}\s*(?:г\.|в\.)?)(?:[^)]*?)\)', first_para)
    dates = f" ({life_match.group(1)})" if life_match else ""
    
    cleaned = re.sub(
        r'\s*\((?:от\s|род\.|яп\.|англ\.|лат\.|греч\.|араб\.|серб\.|нем\.|др\.-греч\.|фр\.|кит\.|ивр\.|МФА:|букв\.|произн\.|итал\.).*?\)',
        dates,
        first_para
    )
    cleaned = re.sub(r'\s*\(\s*\)', '', cleaned)
    
    abbrevs = ['г.', 'в.', 'вв.', 'гг.', 'ок.', 'т.е.', 'т.д.', 'т.п.', 'руб.', 'коп.', 'им.', 'ул.', 'проф.', 'акад.', 'млн.', 'млрд.', 'тыс.', 'н.э.', 'до н.э.']
    for a in abbrevs:
        cleaned = cleaned.replace(a, a.replace('.', '@@DOT@@'))
    
    sentences = re.split(r'(?<=[.!?])\s+', cleaned)
    if sentences:
        res = " ".join(sentences[:2]).replace('@@DOT@@', '.')
        res = re.sub(r'\s+', ' ', res).strip()
        return res
    return first_para

def lookup_ruwiki_direct(title: str):
    """Ищет статью напрямую в русской Википедии с получением QID из pageprops"""
    url = "https://ru.wikipedia.org/w/api.php?" + urllib.parse.urlencode({
        "action": "query",
        "prop": "extracts|pageprops",
        "exintro": 1,
        "explaintext": 1,
        "redirects": 1,
        "titles": title,
        "format": "json"
    })
    data = safe_fetch(url)
    pages = data.get("query", {}).get("pages", {})
    if pages:
        p = list(pages.values())[0]
        if "missing" not in p:
            real_title = p.get("title")
            qid = p.get("pageprops", {}).get("wikibase_item")
            extract = p.get("extract", "")
            return real_title, qid, clean_summary_text(extract)
    return None, None, None

def search_wikidata_entity(title: str):
    url = "https://www.wikidata.org/w/api.php?" + urllib.parse.urlencode({
        "action": "wbsearchentities",
        "search": title,
        "language": "ru",
        "format": "json",
        "limit": 3
    })
    data = safe_fetch(url)
    return data.get("search", [])

def get_wikidata_claims(qid: str):
    url = "https://www.wikidata.org/w/api.php?" + urllib.parse.urlencode({
        "action": "wbgetentities",
        "ids": qid,
        "languages": "ru|en",
        "props": "labels|descriptions|claims",
        "format": "json"
    })
    data = safe_fetch(url)
    return data.get("entities", {}).get(qid)

def resolve_qids_dict(qids: list):
    if not qids:
        return {}
    qids_str = "|".join(list(set(qids))[:50])
    url = "https://www.wikidata.org/w/api.php?" + urllib.parse.urlencode({
        "action": "wbgetentities",
        "ids": qids_str,
        "languages": "ru|en",
        "props": "labels|descriptions",
        "format": "json"
    })
    data = safe_fetch(url)
    res = {}
    for q, obj in data.get("entities", {}).items():
        lbl = obj.get("labels", {}).get("ru", {}).get("value") or obj.get("labels", {}).get("en", {}).get("value") or q
        desc = obj.get("descriptions", {}).get("ru", {}).get("value") or "Связанная сущность"
        res[q] = (lbl, desc.capitalize()[:60])
    return res

def ingest_entity(query_name: str) -> int:
    """Универсально загружает сущность в Parquet-базу знаний с полной онтологией"""
    print(f"📥 Поиск в глобальном графе: '{query_name}'...", flush=True)

    wiki_title, qid, wiki_summary = lookup_ruwiki_direct(query_name)
    name_ru = wiki_title or query_name
    desc_ru = ""

    if not qid:
        search_res = search_wikidata_entity(query_name)
        if search_res:
            best = search_res[0]
            qid = best.get("id")
            name_ru = best.get("label", query_name)
            desc_ru = best.get("description", "")
        else:
            print(f"⚠️ Не найдено в энциклопедическом графе: {query_name}")
            return None

    print(f"📥 Загрузка знаний: {name_ru} ({qid})...", flush=True)

    final_summary = wiki_summary or desc_ru

    details = get_wikidata_claims(qid)
    if not details:
        return None

    con = duckdb.connect()
    con.execute(f"CREATE TABLE entities AS SELECT * FROM '{ENTITIES_PATH}';")
    con.execute(f"CREATE TABLE properties AS SELECT * FROM '{PROPERTIES_PATH}';")
    con.execute(f"CREATE TABLE facts AS SELECT * FROM '{FACTS_PATH}';")
    con.execute(f"CREATE TABLE relation_types AS SELECT * FROM '{REL_TYPES_PATH}';")
    con.execute(f"CREATE TABLE links AS SELECT * FROM '{LINKS_PATH}';")

    max_id = con.sql("SELECT COALESCE(MAX(id), 0) FROM entities").fetchall()[0][0]
    new_entity_id = max_id + 1

    claims = details.get("claims", {})
    links_data = [] # (relation_id, target_qid)
    facts_data = [] # (prop_name, num_val, str_val, unit)

    # 1. Сбор связей по 63 предикатам онтологии
    target_qids = []
    for pid, (rel_id, grp, rel_name, rev_name) in ONTOLOGY_CONFIG.items():
        if pid in claims:
            for claim in claims[pid][:5]:
                mainsnak = claim.get("mainsnak", {})
                dv = mainsnak.get("datavalue", {})
                if dv.get("type") == "wikibase-entityid":
                    target_q = dv.get("value", {}).get("id")
                    if target_q and target_q != qid:
                        links_data.append((rel_id, target_q))
                        target_qids.append(target_q)

    # 2. Сбор фактов
    for pid, (prop_id, prop_name, unit) in FACT_PROPERTIES.items():
        if pid in claims:
            claim = claims[pid][0]
            mainsnak = claim.get("mainsnak", {})
            dv = mainsnak.get("datavalue", {})
            val_type = dv.get("type")
            val = dv.get("value")

            if val_type == "string":
                facts_data.append((prop_name, None, str(val), unit))
            elif val_type == "quantity":
                try:
                    num_val = float(val.get("amount"))
                    facts_data.append((prop_name, num_val, None, unit))
                except Exception:
                    pass
            elif val_type == "time":
                t_str = val.get("time", "")[:11].replace("+", "")
                facts_data.append((prop_name, None, t_str, unit))

    # 3. Резолвинг категорий и целевых сущностей
    p31_targets = [c.get("mainsnak", {}).get("datavalue", {}).get("value", {}).get("id") for c in claims.get("P31", [])]
    p106_targets = [c.get("mainsnak", {}).get("datavalue", {}).get("value", {}).get("id") for c in claims.get("P106", [])]
    all_q_to_resolve = list(set(target_qids + p31_targets + p106_targets))
    resolved_info = resolve_qids_dict(all_q_to_resolve)

    # 4. Осмысленная категория (без заглушек)
    category = "Общие знания"
    if p31_targets:
        if p31_targets[0] == "Q5" and p106_targets and p106_targets[0] in resolved_info:
            category = resolved_info[p106_targets[0]][0].capitalize()
        elif p31_targets[0] in resolved_info:
            category = resolved_info[p31_targets[0]][0].capitalize()
        elif desc_ru:
            category = desc_ru.capitalize()[:60]
    elif desc_ru:
        category = desc_ru.capitalize()[:60]

    # Вставляем основную сущность
    con.execute(
        "INSERT INTO entities VALUES (?, ?, ?, ?)",
        [new_entity_id, name_ru, category, final_summary]
    )

    # Вставляем факты
    for p_name, num_val, str_val, unit in facts_data:
        p_row = con.sql(f"SELECT id FROM properties WHERE name = '{p_name}'").fetchall()
        if p_row:
            p_id = p_row[0][0]
        else:
            max_p_id = con.sql("SELECT COALESCE(MAX(id), 0) FROM properties").fetchall()[0][0]
            p_id = max_p_id + 1
            con.execute("INSERT INTO properties VALUES (?, ?, ?)", [p_id, p_name, unit])

        con.execute(
            "INSERT INTO facts VALUES (?, ?, NULL, ?, ?)",
            [new_entity_id, p_id, num_val, str_val]
        )

    # Вставляем нормализованные связи в links
    added_targets = set()
    curr_id = new_entity_id
    for rel_id, t_qid in links_data:
        t_info = resolved_info.get(t_qid, (t_qid, "Связанная сущность"))
        t_name, t_cat = t_info
        if t_name == name_ru or t_name in added_targets:
            continue
        added_targets.add(t_name)

        t_row = con.execute("SELECT id FROM entities WHERE name = ?", [t_name]).fetchall()
        if t_row:
            target_id = t_row[0][0]
        else:
            curr_id += 1
            target_id = curr_id
            con.execute("INSERT INTO entities VALUES (?, ?, ?, ?)", [target_id, t_name, t_cat, None])

        con.execute("INSERT INTO links VALUES (?, ?, ?)", [new_entity_id, rel_id, target_id])

    # Экспорт в Parquet
    con.execute(f"COPY entities TO '{ENTITIES_PATH}' (FORMAT PARQUET, COMPRESSION ZSTD);")
    con.execute(f"COPY properties TO '{PROPERTIES_PATH}' (FORMAT PARQUET, COMPRESSION ZSTD);")
    con.execute(f"COPY relation_types TO '{REL_TYPES_PATH}' (FORMAT PARQUET, COMPRESSION ZSTD);")
    con.execute(f"COPY facts TO '{FACTS_PATH}' (FORMAT PARQUET, COMPRESSION ZSTD);")
    con.execute(f"COPY (SELECT DISTINCT * FROM links ORDER BY source_id, relation_id) TO '{LINKS_PATH}' (FORMAT PARQUET, COMPRESSION ZSTD);")

    print(f"✅ Успешно сохранено локально в Parquet: {name_ru} (#{new_entity_id})!")
    return new_entity_id
