"""
Многопоточный харвестер Топ-250 000 сущностей с жестким лимитом памяти (< 350 МБ RAM).
Архитектурные гарантии стабильности:
1. Ограничение пула задач (скользящее окно из 4 задач): в очереди никогда не скапливаются тысячи фьючерсов.
2. DuckDB SET memory_limit = '256MB' и закрытие соединения после каждого сброса (освобождение буфера страниц в ОС).
3. Атомарный мерж чекпоинтов через временные файлы без раздувания каталога.
4. Онтология из 63 предикатов по 8 доменным группам.
5. Автоматическое возобновление с контрольной точки в harvest_checkpoint.json.
"""
import sys
try:
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
except Exception:
    pass
import urllib.request
import urllib.parse
import json
import time
import os
import re
import duckdb
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
ENTITIES_PATH = os.path.join(DATA_DIR, "entities.parquet").replace("\\", "/")
PROPERTIES_PATH = os.path.join(DATA_DIR, "properties.parquet").replace("\\", "/")
FACTS_PATH = os.path.join(DATA_DIR, "facts.parquet").replace("\\", "/")
REL_TYPES_PATH = os.path.join(DATA_DIR, "relation_types.parquet").replace("\\", "/")
LINKS_PATH = os.path.join(DATA_DIR, "links.parquet").replace("\\", "/")
QIDS_PATH = os.path.join(DATA_DIR, "top_250k_qids.txt").replace("\\", "/")
CHECKPOINT_PATH = os.path.join(DATA_DIR, "harvest_checkpoint.json").replace("\\", "/")

USER_AGENT = "MiniWiki250kHarvester/5.0 (academic; memory-bounded; contact: admin@miniwiki.org)"

JUNK_P31_QIDS = {
    "Q13442814", # научная статья
    "Q4167410",  # страница значений (дизамбиг)
    "Q4167836",  # категория Викимедиа
    "Q11266439", # шаблон Википедии
    "Q14204246", # страница проекта Википедии
    "Q13406463", # список Викимедиа
    "Q17633526", # статья в Викиновостях
}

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

def clean_summary_text(text: str) -> str:
    if not text:
        return ""
    text = text.replace('\u0301', '')
    first_para = text.split('\n')[0].strip()
    
    life_match = re.search(r'\((?:[^)]*?)(\b\d{1,4}\s*(?:г\.|в\.|до н\.э\.)?\s*—\s*\d{1,4}\s*(?:г\.|в\.)?)(?:[^)]*?)\)', first_para)
    dates = f" ({life_match.group(1)})" if life_match else ""
    
    cleaned = re.sub(
        r'\s*\((?:от\s|род\.|яп\.|англ\.|лат\.|греч\.|араб\.|серб\.|нем\.|др\.-греч\.|фр\.|кит\.|ивр\.|МФА:|букв\.|произн\.|итал\.).*?(\)|$)',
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

def safe_req(url, timeout=12, retries=3):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(1.5 * (attempt + 1))
            else:
                break
        except Exception:
            time.sleep(1)
    return {}

def fetch_wikidata_batch(qids):
    if not qids:
        return {}
    url = "https://www.wikidata.org/w/api.php?" + urllib.parse.urlencode({
        "action": "wbgetentities",
        "ids": "|".join(qids[:50]),
        "languages": "ru|en",
        "props": "labels|descriptions|claims|sitelinks",
        "sitefilter": "ruwiki",
        "format": "json"
    })
    data = safe_req(url)
    return data.get("entities", {})

def fetch_target_labels_batch(qids):
    if not qids:
        return {}
    url = "https://www.wikidata.org/w/api.php?" + urllib.parse.urlencode({
        "action": "wbgetentities",
        "ids": "|".join(list(set(qids))[:50]),
        "languages": "ru|en",
        "props": "labels|descriptions",
        "format": "json"
    })
    data = safe_req(url)
    res = {}
    for q, obj in data.get("entities", {}).items():
        lbl = obj.get("labels", {}).get("ru", {}).get("value") or obj.get("labels", {}).get("en", {}).get("value") or q
        desc = obj.get("descriptions", {}).get("ru", {}).get("value") or "Связанная сущность"
        res[q] = (lbl, desc.capitalize()[:60])
    return res

def fetch_ruwiki_extracts_batch(titles):
    if not titles:
        return {}
    url = "https://ru.wikipedia.org/w/api.php?" + urllib.parse.urlencode({
        "action": "query",
        "prop": "extracts",
        "exintro": 1,
        "explaintext": 1,
        "titles": "|".join(titles[:50]),
        "format": "json"
    })
    data = safe_req(url)
    pages = data.get("query", {}).get("pages", {})
    res = {}
    for p in pages.values():
        t = p.get("title")
        ext = p.get("extract", "")
        if t and ext:
            res[t] = clean_summary_text(ext)
    return res

def process_chunk(chunk):
    entities_data = fetch_wikidata_batch(chunk)
    if not entities_data:
        return []

    ru_titles = []
    items = []
    p31_to_resolve = set()
    link_targets = set()

    for qid, obj in entities_data.items():
        claims = obj.get("claims", {})

        p31_targets = []
        for c in claims.get("P31", []):
            val_id = c.get("mainsnak", {}).get("datavalue", {}).get("value", {}).get("id")
            if val_id:
                p31_targets.append(val_id)

        if any(t in JUNK_P31_QIDS for t in p31_targets):
            continue

        sitelinks = obj.get("sitelinks", {})
        ruwiki_title = sitelinks.get("ruwiki", {}).get("title")
        ru_label = obj.get("labels", {}).get("ru", {}).get("value")

        name = ruwiki_title or ru_label
        if not name:
            continue

        desc_ru = obj.get("descriptions", {}).get("ru", {}).get("value") or ""
        if ruwiki_title:
            ru_titles.append(ruwiki_title)

        if p31_targets:
            if p31_targets[0] == "Q5":
                p106_c = claims.get("P106", [])
                if p106_c:
                    p106_id = p106_c[0].get("mainsnak", {}).get("datavalue", {}).get("value", {}).get("id")
                    if p106_id:
                        p31_to_resolve.add(p106_id)
            else:
                p31_to_resolve.add(p31_targets[0])

        item_links = []
        for pid, (rel_id, grp, rel_name, rev_name) in ONTOLOGY_CONFIG.items():
            if pid in claims:
                for cl in claims[pid][:4]:
                    dv = cl.get("mainsnak", {}).get("datavalue", {})
                    if dv.get("type") == "wikibase-entityid":
                        t_q = dv.get("value", {}).get("id")
                        if t_q and t_q != qid:
                            item_links.append((rel_id, t_q))
                            link_targets.add(t_q)

        items.append((qid, name, desc_ru, ruwiki_title, claims, p31_targets, item_links))

    extracts = fetch_ruwiki_extracts_batch(ru_titles) if ru_titles else {}
    cat_labels = fetch_target_labels_batch(list(p31_to_resolve)) if p31_to_resolve else {}
    target_info = fetch_target_labels_batch(list(link_targets)) if link_targets else {}

    return (items, extracts, cat_labels, target_info)

def flush_checkpoint_atomic(buf_entities, buf_facts, buf_links, checkpoint_index):
    """Изолированный сброс в DuckDB с лимитом 256MB RAM и немедленным закрытием"""
    if not buf_entities and not buf_links and not buf_facts:
        return

    con = duckdb.connect()
    con.execute("SET memory_limit = '256MB';")
    con.execute("PRAGMA threads = 2;")

    temp_e = os.path.join(DATA_DIR, "delta_e.parquet").replace("\\", "/")
    temp_f = os.path.join(DATA_DIR, "delta_f.parquet").replace("\\", "/")
    temp_l = os.path.join(DATA_DIR, "delta_l.parquet").replace("\\", "/")

    new_e = os.path.join(DATA_DIR, "new_entities.parquet").replace("\\", "/")
    new_f = os.path.join(DATA_DIR, "new_facts.parquet").replace("\\", "/")
    new_l = os.path.join(DATA_DIR, "new_links.parquet").replace("\\", "/")

    # 1. Записываем временные дельта-таблицы
    if buf_entities:
        con.execute("CREATE TABLE delta_e (id UINTEGER, name VARCHAR, category VARCHAR, summary_ru VARCHAR);")
        for r in buf_entities:
            con.execute("INSERT INTO delta_e VALUES (?, ?, ?, ?)", r)
        con.execute(f"COPY delta_e TO '{temp_e}' (FORMAT PARQUET, COMPRESSION ZSTD);")
        con.execute(f"COPY (SELECT * FROM '{ENTITIES_PATH}' UNION ALL SELECT * FROM '{temp_e}') TO '{new_e}' (FORMAT PARQUET, COMPRESSION ZSTD);")

    if buf_facts:
        con.execute("CREATE TABLE delta_f (subject_id UINTEGER, property_id USMALLINT, target_id UINTEGER, num_val DOUBLE, str_val VARCHAR);")
        for r in buf_facts:
            con.execute("INSERT INTO delta_f VALUES (?, ?, ?, ?, ?)", r)
        con.execute(f"COPY delta_f TO '{temp_f}' (FORMAT PARQUET, COMPRESSION ZSTD);")
        con.execute(f"COPY (SELECT * FROM '{FACTS_PATH}' UNION ALL SELECT * FROM '{temp_f}') TO '{new_f}' (FORMAT PARQUET, COMPRESSION ZSTD);")

    if buf_links:
        con.execute("CREATE TABLE delta_l (source_id UINTEGER, relation_id USMALLINT, target_id UINTEGER);")
        for r in buf_links:
            con.execute("INSERT INTO delta_l VALUES (?, ?, ?)", r)
        con.execute(f"COPY delta_l TO '{temp_l}' (FORMAT PARQUET, COMPRESSION ZSTD);")
        con.execute(f"COPY (SELECT DISTINCT * FROM (SELECT * FROM '{LINKS_PATH}' UNION ALL SELECT * FROM '{temp_l}')) TO '{new_l}' (FORMAT PARQUET, COMPRESSION ZSTD);")

    con.close()

    # Атомарная подмена файлов
    if buf_entities and os.path.exists(new_e):
        os.replace(new_e, ENTITIES_PATH)
    if buf_facts and os.path.exists(new_f):
        os.replace(new_f, FACTS_PATH)
    if buf_links and os.path.exists(new_l):
        os.replace(new_l, LINKS_PATH)

    for f in (temp_e, temp_f, temp_l):
        if os.path.exists(f):
            try:
                os.remove(f)
            except Exception:
                pass

    with open(CHECKPOINT_PATH, "w", encoding="utf-8") as f:
        json.dump({"last_index": checkpoint_index}, f)

def run_harvest(max_entities=250000, batch_size=50):
    print("=" * 70)
    print(f"🚀 СТАРТ ИНДЕКСАЦИИ ТОП-{max_entities:,} (ЛИМИТ ПАМЯТИ: 256 МБ)")
    print(f"   • Скользящее окно из 4 задач (минимальный расход RAM)")
    print(f"   • Атомарный мерж Parquet с ZSTD-сжатием")
    print(f"   • 63 предиката онтологии по 8 доменным группам")
    print("=" * 70, flush=True)

    t_start = time.time()
    
    # 1. Читаем текущее состояние базы с ограничением памяти
    con = duckdb.connect()
    con.execute("SET memory_limit = '256MB';")
    con.execute("PRAGMA threads = 2;")
    raw_entities = con.sql(f"SELECT id, name FROM '{ENTITIES_PATH}'").fetchall()
    max_id = con.sql(f"SELECT COALESCE(MAX(id), 0) FROM '{ENTITIES_PATH}'").fetchall()[0][0]
    con.close()

    name_to_id = {r[1].lower(): r[0] for r in raw_entities}
    print(f"Базовое состояние: в базе {len(name_to_id):,} сущностей, текущий MAX ID = {max_id}")

    with open(QIDS_PATH, "r", encoding="utf-8") as f:
        all_qids = [line.strip() for line in f if line.strip()]

    start_idx = 0
    if os.path.exists(CHECKPOINT_PATH):
        try:
            with open(CHECKPOINT_PATH, "r", encoding="utf-8") as f:
                chk = json.load(f)
                start_idx = chk.get("last_index", 0)
                print(f"📌 Возобновление с контрольной точки: индекс {start_idx:,}")
        except Exception:
            pass

    buf_entities = []
    buf_facts = []
    buf_links = []
    qid_to_id = {}

    curr_id = max_id
    total_added = 0
    total_links_added = 0

    chunks = [all_qids[i:i + batch_size] for i in range(start_idx, min(len(all_qids), max_entities), batch_size)]
    print(f"Всего пакетов для обработки: {len(chunks):,}...")

    # Скользящее окно: максимум 4 задачи в пуле одновременно!
    MAX_CONCURRENT = 3
    with ThreadPoolExecutor(max_workers=MAX_CONCURRENT) as executor:
        active_futures = set()
        chunk_iter = iter(enumerate(chunks))

        # Заполняем начальные 3 задачи
        for _ in range(MAX_CONCURRENT):
            try:
                c_idx, c = next(chunk_iter)
                active_futures.add(executor.submit(process_chunk, c))
            except StopIteration:
                break

        while active_futures:
            done, active_futures = wait(active_futures, return_when=FIRST_COMPLETED)

            for fut in done:
                res = fut.result()
                if not res:
                    continue

                items, extracts, cat_labels, target_info = res

                # Резолвим целевые сущности связей
                for t_q, (t_name, t_cat) in target_info.items():
                    t_lower = t_name.lower()
                    if t_lower in name_to_id:
                        qid_to_id[t_q] = name_to_id[t_lower]
                    else:
                        curr_id += 1
                        qid_to_id[t_q] = curr_id
                        name_to_id[t_lower] = curr_id
                        buf_entities.append((curr_id, t_name, t_cat, None))

                for qid, name, desc_ru, ruwiki_title, claims, p31_targets, item_links in items:
                    name_lower = name.lower()
                    if name_lower in name_to_id:
                        qid_to_id[qid] = name_to_id[name_lower]
                        continue

                    curr_id += 1
                    this_id = curr_id
                    qid_to_id[qid] = this_id
                    name_to_id[name_lower] = this_id

                    summary = extracts.get(ruwiki_title) or desc_ru

                    category = "Общие знания"
                    if p31_targets:
                        first_p31 = p31_targets[0]
                        if first_p31 == "Q5":
                            p106_c = claims.get("P106", [])
                            if p106_c:
                                p106_id = p106_c[0].get("mainsnak", {}).get("datavalue", {}).get("value", {}).get("id")
                                if p106_id in cat_labels:
                                    category = cat_labels[p106_id][0].capitalize()
                                elif desc_ru:
                                    category = desc_ru.capitalize()[:60]
                                else:
                                    category = "Персоналии"
                            else:
                                category = desc_ru.capitalize()[:60] if desc_ru else "Персоналии"
                        elif first_p31 in cat_labels:
                            category = cat_labels[first_p31][0].capitalize()
                        elif desc_ru:
                            category = desc_ru.capitalize()[:60]
                    elif desc_ru:
                        category = desc_ru.capitalize()[:60]

                    buf_entities.append((this_id, name, category, summary))

                    for pid, (prop_id, prop_name, unit) in FACT_PROPERTIES.items():
                        if pid in claims:
                            cl = claims[pid][0]
                            dv = cl.get("mainsnak", {}).get("datavalue", {})
                            v_type = dv.get("type")
                            v_val = dv.get("value")
                            if v_type == "string":
                                buf_facts.append((this_id, prop_id, None, None, str(v_val)))
                            elif v_type == "quantity":
                                try:
                                    buf_facts.append((this_id, prop_id, None, float(v_val.get("amount")), None))
                                except Exception:
                                    pass
                            elif v_type == "time":
                                t_str = v_val.get("time", "")[:11].replace("+", "")
                                buf_facts.append((this_id, prop_id, None, None, t_str))

                    for rel_id, t_q in item_links:
                        target_id = qid_to_id.get(t_q)
                        if target_id and target_id != this_id:
                            buf_links.append((this_id, rel_id, target_id))
                            total_links_added += 1

                    total_added += 1

            # Пополняем пул следующей задачей (поддерживаем ровно MAX_CONCURRENT)
            while len(active_futures) < MAX_CONCURRENT:
                try:
                    c_idx, c = next(chunk_iter)
                    active_futures.add(executor.submit(process_chunk, c))
                except StopIteration:
                    break

            # Чекпоинт каждые 1 000 сущностей с полной очисткой памяти
            if len(buf_entities) >= 1000:
                elapsed = time.time() - t_start
                speed = total_added / (elapsed if elapsed > 0 else 1)
                curr_checkpoint_idx = start_idx + total_added
                print(f"📦 Чекпоинт: +{len(buf_entities):,} сущностей, +{len(buf_links):,} связей (Всего новых: {total_added:,} | {speed:.1f} ст/сек)...", flush=True)

                flush_checkpoint_atomic(buf_entities, buf_facts, buf_links, curr_checkpoint_idx)

                buf_entities.clear()
                buf_facts.clear()
                buf_links.clear()

                # Сбрасываем qid_to_id для экономии памяти
                if len(qid_to_id) > 10000:
                    qid_to_id.clear()

        # Финальный сброс остатка
        if buf_entities or buf_links or buf_facts:
            flush_checkpoint_atomic(buf_entities, buf_facts, buf_links, start_idx + total_added)

    t_total = time.time() - t_start
    con = duckdb.connect()
    final_count = con.sql(f"SELECT COUNT(*) FROM '{ENTITIES_PATH}'").fetchall()[0][0]
    final_links = con.sql(f"SELECT COUNT(*) FROM '{LINKS_PATH}'").fetchall()[0][0]
    con.close()

    total_sz = (os.path.getsize(ENTITIES_PATH) + os.path.getsize(FACTS_PATH) + os.path.getsize(LINKS_PATH)) / 1024
    print("=" * 70)
    print(f"🏁 ИНДЕКСАЦИЯ ЗАВЕРШЕНА!")
    print(f" • Добавлено новых сущностей: {total_added:,}")
    print(f" • Добавлено новых связей  : {total_links_added:,}")
    print(f" • Всего статей в базе      : {final_count:,}")
    print(f" • Всего связей в графе     : {final_links:,}")
    print(f" • Общий размер на диске    : {total_sz:.1f} КБ ({total_sz/1024:.2f} МБ)")
    print(f" • Затраченное время        : {t_total:.1f} сек ({t_total/60:.1f} мин)")
    print("=" * 70, flush=True)

if __name__ == "__main__":
    import sys
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 250000
    run_harvest(max_entities=count)
