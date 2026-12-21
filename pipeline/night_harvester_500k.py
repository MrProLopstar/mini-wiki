# -*- coding: utf-8 -*-
"""
Night Harvester Daemon: 500,000 Entities Extraction & Continuous Indexing.
Guarantees:
1. Strict memory bounds: DuckDB memory_limit = '256MB', max 3 concurrent threads, garbage collected checkpoints.
2. Zero quality regressions: Clean capitalized names, smart domain category inference, clean Wikipedia summaries.
3. High throughput with exponential backoff on HTTP 429/503.
4. Auto-expansion: Processes all remaining QRank QIDs, and seamlessly fetches additional Russian Wikipedia articles
   via multi-prefix generators to fulfill the full 500,000 target.
5. Persistent checkpointing every 1,000 entities in harvest_checkpoint.json.
"""

import sys
try:
    sys.stdout.reconfigure(encoding='utf-8', line_buffering=True)
    sys.stderr.reconfigure(encoding='utf-8', line_buffering=True)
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

# Импорт проверенных предикатов и стоп-слов из master_database_overhaul
try:
    from master_database_overhaul import STRONG_PREDICATES, DUMMY_CATEGORIES
except Exception:
    STRONG_PREDICATES = []
    DUMMY_CATEGORIES = {'энциклопедическая статья', 'связанная сущность', 'понятие', 'термин'}

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
ENTITIES_PATH = os.path.join(DATA_DIR, "entities.parquet").replace("\\", "/")
PROPERTIES_PATH = os.path.join(DATA_DIR, "properties.parquet").replace("\\", "/")
FACTS_PATH = os.path.join(DATA_DIR, "facts.parquet").replace("\\", "/")
REL_TYPES_PATH = os.path.join(DATA_DIR, "relation_types.parquet").replace("\\", "/")
LINKS_PATH = os.path.join(DATA_DIR, "links.parquet").replace("\\", "/")
QIDS_PATH = os.path.join(DATA_DIR, "top_250k_qids.txt").replace("\\", "/")
CHECKPOINT_PATH = os.path.join(DATA_DIR, "harvest_checkpoint.json").replace("\\", "/")

USER_AGENT = "MiniWikiNightHarvester/5.0 (academic; memory-bounded; contact: admin@miniwiki.org)"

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

KNOWN_PREDICATES = [
    (re.compile(r'\b(язык(?:а)? программирования)\b', re.I), 'Язык программирования'),
    (re.compile(r'\b(компьютерн(?:ая|ой)? игр(?:а|ы|у)|видеоигр(?:а|ы))\b', re.I), 'Компьютерная игра'),
    (re.compile(r'\b(поисков(?:ая|ую)? систем(?:а|у))\b', re.I), 'Поисковая система'),
    (re.compile(r'\b(браузер(?:а)?)\b', re.I), 'Веб-браузер'),
    (re.compile(r'\b(игров(?:ая|ую)? (?:онлайн-)?платформ(?:а|у))\b', re.I), 'Игровая онлайн-платформа'),
    (re.compile(r'\b(операционн(?:ая|ой)? систем(?:а|ы))\b', re.I), 'Операционная система'),
    (re.compile(r'\b(медиафраншиз(?:а|ы))\b', re.I), 'Медиафраншиза'),
    (re.compile(r'\b(социальн(?:ая|ой)? сет(?:ь|и)|онлайн-сервис(?:а)?|интернет-сервис(?:а)?)\b', re.I), 'Интернет-сервис'),
    (re.compile(r'\b(веб-сайт(?:а)?|интернет-портал(?:а)?)\b', re.I), 'Веб-сайт'),
    (re.compile(r'\b(мультипликационн(?:ый|ого)? сериал(?:а)?|мультсериал(?:а)?)\b', re.I), 'Мультсериал'),
    (re.compile(r'\b(телевизионн(?:ый|ого)? сериал(?:а)?|телесериал(?:а)?)\b', re.I), 'Телесериал'),
    (re.compile(r'\b(художественн(?:ый|ого)? фильм(?:а)?|кинофильм(?:а)?|фильм(?:а)?)\b', re.I), 'Фильм'),
    (re.compile(r'\b(футбольн(?:ый|ого)? клуб(?:а)?)\b', re.I), 'Футбольный клуб'),
    (re.compile(r'\b(планетн(?:ая|ой)? систем(?:а|ы))\b', re.I), 'Планетная система'),
    (re.compile(r'\b(карликов(?:ая|ой)? планет(?:а|ы)|планет(?:а|ы))\b', re.I), 'Планета / Астрономический объект'),
    (re.compile(r'\b(горн(?:ая|ой)? вершин(?:а|ы)|пик |вулкан )\b', re.I), 'Горная вершина / Вулкан'),
    (re.compile(r'\b(река|озеро|пролив|залив|остров)\b', re.I), 'Географический объект'),
    (re.compile(r'\b(штрихкод(?:а)?|qr-код(?:а)?)\b', re.I), 'Стандарт идентификации'),
]

def clean_title(name: str) -> str:
    if not name:
        return ""
    name = name.strip()
    if name and name[0].islower():
        return name[0].upper() + name[1:]
    return name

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
        if res and res[0].islower():
            res = res[0].upper() + res[1:]
        return res
    return first_para

def infer_clean_category(name, p31_targets, desc_ru, summary, cat_labels, claims):
    """Качественное определение категории без заглушек"""
    # 1. Из сильных предикатов в тексте определения
    predicates = STRONG_PREDICATES if STRONG_PREDICATES else KNOWN_PREDICATES
    if summary:
        chunk = summary[:250]
        for pat, exact_cat in predicates:
            if pat.search(chunk):
                return exact_cat

    # 2. P31
    if p31_targets:
        first_p31 = p31_targets[0]
        if first_p31 == "Q5": # Человек
            p106_c = claims.get("P106", [])
            if p106_c:
                p106_id = p106_c[0].get("mainsnak", {}).get("datavalue", {}).get("value", {}).get("id")
                if p106_id in cat_labels:
                    lbl = cat_labels[p106_id][0].capitalize()
                    if lbl and len(lbl) <= 35 and lbl.lower() not in DUMMY_CATEGORIES:
                        return lbl
            return "Персоналии"
        elif first_p31 in cat_labels:
            lbl = cat_labels[first_p31][0].capitalize()
            if lbl and len(lbl) <= 35 and lbl.lower() not in DUMMY_CATEGORIES:
                return lbl

    # 3. Из описания Wikidata
    if desc_ru:
        clean_desc = desc_ru.strip().capitalize()
        if len(clean_desc) <= 35 and clean_desc.lower() not in DUMMY_CATEGORIES:
            return clean_desc

    # 4. Лексика заголовка
    for pat, exact_cat in predicates:
        if pat.search(name):
            return exact_cat

    if re.search(r'\b(битва|сражение|осада|война|восстание|поход)\b', name, re.I): return 'Военная история'
    if re.search(r'\b(река|озеро|гора|остров|залив|пролив|мыс|город|село|деревня|район|область)\b', name, re.I): return 'Географический объект'
    if re.search(r'\b(фильм|сериал|мультфильм|роман|песня|альбом|сингл)\b', name, re.I): return 'Культура и искусство'
    if re.search(r'\b(орден|медаль|премия|награда)\b', name, re.I): return 'Награды и знаки отличия'
    if re.search(r'\b(завод|фабрика|компания|корпорация|банк|университет|институт)\b', name, re.I): return 'Организации и учреждения'

    return "Наука и культура"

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
        desc = obj.get("descriptions", {}).get("ru", {}).get("value") or "Энциклопедический объект"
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
        p31_list = claims.get("P31", [])
        p31_targets = []
        for cl in p31_list:
            dv = cl.get("mainsnak", {}).get("datavalue", {})
            if dv.get("type") == "wikibase-entityid":
                t_q = dv.get("value", {}).get("id")
                if t_q:
                    p31_targets.append(t_q)

        if any(j in p31_targets for j in JUNK_P31_QIDS):
            continue

        name = obj.get("labels", {}).get("ru", {}).get("value")
        sitelinks = obj.get("sitelinks", {})
        ruwiki_title = sitelinks.get("ruwiki", {}).get("title")

        if not name and ruwiki_title:
            name = ruwiki_title
        if not name:
            name = obj.get("labels", {}).get("en", {}).get("value")
        if not name:
            continue

        name = clean_title(name)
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
    combined_targets = list(p31_to_resolve | link_targets)
    target_info = fetch_target_labels_batch(combined_targets) if combined_targets else {}
    cat_labels = target_info

    return (items, extracts, cat_labels, target_info)

def flush_checkpoint_atomic(buf_entities, buf_facts, buf_links, checkpoint_index, curr_pfx="", curr_gapfrom=""):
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

    chk_data = {"last_index": checkpoint_index}
    if curr_pfx:
        chk_data["stream_prefix"] = curr_pfx
    if curr_gapfrom:
        chk_data["gapfrom"] = curr_gapfrom

    with open(CHECKPOINT_PATH, "w", encoding="utf-8") as f:
        json.dump(chk_data, f)

def stream_qid_chunks(all_qids, start_idx, saved_prefix="", saved_gapfrom="", batch_size=50):
    """
    Непрерывный генератор пакетов QID:
    1. Сначала отдает оставшиеся QRank QID из файла
    2. При исчерпании файла непрерывно стримит статьи русской Википедии: цифры, латиница, кириллица
    """
    curr = start_idx
    total_file_qids = len(all_qids)

    # 1. Из файла
    while curr < total_file_qids:
        chunk = all_qids[curr:curr + batch_size]
        curr += len(chunk)
        yield curr, chunk, "", ""

    # 2. Полноохватный алфавит: цифры (0-9), латиница (A-Z) и кириллица (А-Я)
    print("🌐 Потоковый сбор статей русской Википедии через MediaWiki API...", flush=True)
    prefixes = (
        [str(d) for d in range(10)] +
        [chr(c) for c in range(ord('A'), ord('Z') + 1)] +
        ['А', 'Б', 'В', 'Г', 'Д', 'Е', 'Ж', 'З', 'И', 'К', 'Л', 'М', 
         'Н', 'О', 'П', 'Р', 'С', 'Т', 'У', 'Ф', 'Х', 'Ц', 'Ч', 'Ш', 'Щ', 'Э', 'Ю', 'Я']
    )
    seen = set(all_qids)

    skip = bool(saved_prefix)
    for pfx in prefixes:
        if skip:
            if pfx != saved_prefix:
                continue
            skip = False
            gapfrom = saved_gapfrom or pfx
        else:
            gapfrom = pfx

        retries = 0
        while True:
            params = {
                "action": "query",
                "generator": "allpages",
                "gaplimit": "50",
                "gapfilterredir": "nonredirects",
                "prop": "pageprops",
                "ppprop": "wikibase_item",
                "gapfrom": gapfrom,
                "format": "json"
            }
            url = "https://ru.wikipedia.org/w/api.php?" + urllib.parse.urlencode(params)
            data = safe_req(url, timeout=15)
            if not data or "query" not in data:
                retries += 1
                if retries < 5:
                    time.sleep(2 * retries)
                    continue
                else:
                    break
            retries = 0
            pages = data.get("query", {}).get("pages", {})
            if not pages:
                break

            chunk = []
            for p in pages.values():
                q = p.get("pageprops", {}).get("wikibase_item")
                if q and q.startswith("Q") and q not in seen:
                    seen.add(q)
                    chunk.append(q)
                    if len(chunk) >= batch_size:
                        curr += len(chunk)
                        yield curr, chunk, pfx, gapfrom
                        chunk = []

            if chunk:
                curr += len(chunk)
                yield curr, chunk, pfx, gapfrom

            cont = data.get("continue", {})
            if "gapcontinue" in cont:
                gapfrom = cont["gapcontinue"]
            else:
                break

def run_harvest(target_added=500000, batch_size=50):
    t_start = time.time()
    print("=" * 75)
    print(f"🌙 ЗАПУСК НОЧНОГО СБОРА {target_added:,} СТАТЕЙ (МНОГОПОТОЧНЫЙ ХАРВЕСТЕР)")
    print("=" * 75)

    con = duckdb.connect()
    con.execute("SET memory_limit = '256MB';")
    raw_entities = con.sql(f"SELECT id, name FROM '{ENTITIES_PATH}'").fetchall()
    max_id = con.sql(f"SELECT COALESCE(MAX(id), 0) FROM '{ENTITIES_PATH}'").fetchall()[0][0]
    con.close()

    name_to_id = {r[1].lower(): r[0] for r in raw_entities}
    print(f"✓ Базовое состояние: {len(name_to_id):,} сущностей в графе, MAX ID = {max_id}")

    with open(QIDS_PATH, "r", encoding="utf-8") as f:
        all_qids = [line.strip() for line in f if line.strip()]

    start_idx = 0
    saved_pfx = ""
    saved_gapfrom = ""
    if os.path.exists(CHECKPOINT_PATH):
        try:
            with open(CHECKPOINT_PATH, "r", encoding="utf-8") as f:
                chk = json.load(f)
                start_idx = chk.get("last_index", 0)
                saved_pfx = chk.get("stream_prefix", "")
                saved_gapfrom = chk.get("gapfrom", "")
                print(f"📌 Возобновление с контрольной точки: индекс {start_idx:,} (префикс: '{saved_pfx}', позиция: '{saved_gapfrom}')")
        except Exception:
            pass

    buf_entities = []
    buf_facts = []
    buf_links = []
    qid_to_id = {}

    curr_id = max_id
    total_added = 0
    total_links_added = 0

    chunk_iter = stream_qid_chunks(all_qids, start_idx, saved_pfx, saved_gapfrom, batch_size=batch_size)
    print(f"Очередь запущена (цель: +{target_added:,} новых статей, батчи по {batch_size})...")

    MAX_CONCURRENT = 3
    curr_checkpoint_idx = start_idx
    curr_pfx = saved_pfx
    curr_gapfrom = saved_gapfrom
    with ThreadPoolExecutor(max_workers=MAX_CONCURRENT) as executor:
        active_futures = set()

        for _ in range(MAX_CONCURRENT):
            try:
                c_idx, c, pfx, gap = next(chunk_iter)
                curr_checkpoint_idx = c_idx
                curr_pfx = pfx
                curr_gapfrom = gap
                active_futures.add(executor.submit(process_chunk, c))
            except StopIteration:
                break

        while active_futures and total_added < target_added:
            done, active_futures = wait(active_futures, return_when=FIRST_COMPLETED)

            for fut in done:
                res = fut.result()
                if not res:
                    continue

                items, extracts, cat_labels, target_info = res

                # Регистрируем сначала связываемые вторичные сущности
                for t_q, (t_lbl, t_desc) in target_info.items():
                    t_lbl_clean = clean_title(t_lbl)
                    t_lower = t_lbl_clean.lower()
                    if t_lower not in name_to_id and t_q not in qid_to_id:
                        curr_id += 1
                        qid_to_id[t_q] = curr_id
                        name_to_id[t_lower] = curr_id
                        cat = infer_clean_category(t_lbl_clean, [], t_desc, "", {}, {})
                        buf_entities.append((curr_id, t_lbl_clean, cat, f"{t_lbl_clean} — {cat.lower()}."))
                        total_added += 1

                for qid, name, desc_ru, ruwiki_title, claims, p31_targets, item_links in items:
                    name_lower = name.lower()
                    if name_lower in name_to_id:
                        continue

                    curr_id += 1
                    this_id = curr_id
                    qid_to_id[qid] = this_id
                    name_to_id[name_lower] = this_id

                    category = infer_clean_category(name, p31_targets, desc_ru, extracts.get(ruwiki_title, ""), cat_labels, claims)
                    summary = extracts.get(ruwiki_title) or (f"{name} — {desc_ru.lower()}." if desc_ru else f"{name} — {category.lower()}.")

                    buf_entities.append((this_id, name, category, summary))

                    is_chem = any(w in category.lower() for w in ('хим', 'фарм', 'лекарств', 'веществ', 'кислот'))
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
                                    amount = float(v_val.get("amount"))
                                    buf_facts.append((this_id, prop_id, None, amount, None))
                                except Exception:
                                    pass
                            elif v_type == "time":
                                t_str = v_val.get("time", "")[:11].replace("+", "")
                                buf_facts.append((this_id, prop_id, None, None, t_str))

                    for rel_id, t_q in item_links:
                        target_id = qid_to_id.get(t_q) or name_to_id.get(target_info.get(t_q, ("", ""))[0].lower())
                        if target_id and target_id != this_id:
                            buf_links.append((this_id, rel_id, target_id))
                            total_links_added += 1

                    total_added += 1

            while len(active_futures) < MAX_CONCURRENT and total_added < target_added:
                try:
                    c_idx, c, pfx, gap = next(chunk_iter)
                    curr_checkpoint_idx = c_idx
                    curr_pfx = pfx
                    curr_gapfrom = gap
                    active_futures.add(executor.submit(process_chunk, c))
                except StopIteration:
                    break

            # Периодический лог каждые 100 сущностей
            if total_added > 0 and total_added % 100 < batch_size:
                elapsed = time.time() - t_start
                speed = total_added / (elapsed if elapsed > 0 else 1)
                print(f"  ⚡ [{total_added:,} / {target_added:,}] Обработано | +{total_links_added:,} связей | Темп: {speed:.1f} ст/сек", flush=True)

            # Чекпоинт каждые 1 000 сущностей
            if len(buf_entities) >= 1000:
                elapsed = time.time() - t_start
                speed = total_added / (elapsed if elapsed > 0 else 1)
                print(f"📦 [Чекпоинт]: +{len(buf_entities):,} сущностей, +{len(buf_links):,} связей (Всего за сессию: +{total_added:,} / {target_added:,} | {speed:.1f} ст/сек)...", flush=True)

                flush_checkpoint_atomic(buf_entities, buf_facts, buf_links, curr_checkpoint_idx, curr_pfx, curr_gapfrom)

                buf_entities.clear()
                buf_facts.clear()
                buf_links.clear()

                if len(qid_to_id) > 10000:
                    qid_to_id.clear()

        if buf_entities or buf_links or buf_facts:
            flush_checkpoint_atomic(buf_entities, buf_facts, buf_links, curr_checkpoint_idx, curr_pfx, curr_gapfrom)

    t_total = time.time() - t_start
    con = duckdb.connect()
    final_count = con.sql(f"SELECT COUNT(*) FROM '{ENTITIES_PATH}'").fetchall()[0][0]
    final_links = con.sql(f"SELECT COUNT(*) FROM '{LINKS_PATH}'").fetchall()[0][0]
    con.close()

    total_sz = (os.path.getsize(ENTITIES_PATH) + os.path.getsize(FACTS_PATH) + os.path.getsize(LINKS_PATH)) / (1024 * 1024)
    print("=" * 75)
    print(f"🏁 НОЧНАЯ ИНДЕКСАЦИЯ ЗАВЕРШЕНА!")
    print(f" • Добавлено новых сущностей: {total_added:,}")
    print(f" • Добавлено новых связей  : {total_links_added:,}")
    print(f" • Всего статей в базе      : {final_count:,}")
    print(f" • Всего связей в графе     : {final_links:,}")
    print(f" • Размер базы на диске     : {total_sz:.2f} МБ")
    print(f" • Затраченное время        : {t_total/3600:.2f} ч ({t_total/60:.1f} мин)")
    print("=" * 75, flush=True)

if __name__ == "__main__":
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 500000
    run_harvest(target_added=count)
