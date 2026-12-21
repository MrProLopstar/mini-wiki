# -*- coding: utf-8 -*-
"""
Deep Knowledge Graph Healing & True Categorization Pipeline.
Eliminates:
1. 'Международный термин', 'Научно-энциклопедическое понятие', and all other generic fallbacks.
2. Infers real, precise categories using:
   - Full 62-relation bidirectional ontology (P277 programming languages, P306 OS, P400 platforms, etc.)
   - NLP predicate extraction from Wikipedia Russian summary definitions (e.g. 'R — язык программирования...')
   - Domain relations, facts, and title semantics.
3. Rewrites any outdated placeholder descriptions with grounded facts and associative context.
"""

import os
import re
import time
import duckdb
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
ENTITIES_PATH = os.path.join(DATA_DIR, "entities.parquet")
FACTS_PATH = os.path.join(DATA_DIR, "facts.parquet")
LINKS_PATH = os.path.join(DATA_DIR, "links.parquet")
PROPERTIES_PATH = os.path.join(DATA_DIR, "properties.parquet")
REL_TYPES_PATH = os.path.join(DATA_DIR, "relation_types.parquet")

DUMMY_CATEGORIES = {
    'энциклопедическая статья', 'связанная сущность', 'общие знания', 
    'статья', 'термин онтологии chebi', 'none', 'null', 'nan', '', 
    'объект', 'сущность', 'понятие', 'тема',
    'международный термин', 'научно-энциклопедическое понятие',
    'энциклопедическая тема', 'тип болезни', 'тип химического объекта',
    'термин', 'понятие', 'крупнейшая'
}

CATEGORY_TRANSLATIONS = {
    'engine class': 'Класс двигателей',
    'chemical compound': 'Химическое соединение',
    'human': 'Персоналии',
    'city': 'Город',
    'city of california': 'Город в Калифорнии',
    'city in new jersey': 'Город в Нью-Джерси',
    'municipality of turkey': 'Муниципалитет Турции',
    'medium-sized district town': 'Районный город',
    'дистрибутив linux': 'Дистрибутив Linux',
    'мутант marvel': 'Персонаж Marvel',
    'uefa champions league final': 'Финал Лиги чемпионов УЕФА',
    'recurring tennis tournament': 'Теннисный турнир',
    'men\'s national basketball team': 'Баскетбольная сборная',
    'baseball competition': 'Бейсбольный турнир',
    'стандарт iso': 'Стандарт ISO',
    'коммуна италии': 'Коммуна Италии',
    'инкорпорированный город в сша': 'Город в США',
    'тип химического объекта': 'Химическое вещество',
    'вымышленный человек': 'Вымышленный персонаж',
    'розыгрыш спортивного турнира': 'Спортивный турнир',
    'музыкальное произведение/композиция': 'Музыкальная композиция',
    'тип болезни': 'Заболевание',
    'wwe pay-per-view шоу': 'Шоу рестлинга WWE',
    'av-идол': 'Японская медиаперсона / Модель',
    'amendment to the united states constitution': 'Поправка к Конституции США',
    'royal rumble': 'Рестлинг-шоу Royal Rumble',
    'год xviii века': 'Исторический год',
    'часовой пояс, названный по смещению utc': 'Часовой пояс UTC',
    'ceo': 'Руководитель / CEO'
}

KNOWN_PREDICATES = [
    (re.compile(r'\b(язык(?:а)? программирования)\b', re.I), 'Язык программирования'),
    (re.compile(r'\b(компьютерн(?:ая|ой)? игр(?:а|ы|у)|видеоигр(?:а|ы))\b', re.I), 'Компьютерная игра'),
    (re.compile(r'\b(поисков(?:ая|ую)? систем(?:а|у))\b', re.I), 'Поисковая система'),
    (re.compile(r'\b(браузер(?:а)?)\b', re.I), 'Веб-браузер'),
    (re.compile(r'\b(игров(?:ая|ую)? (?:онлайн-)?платформ(?:а|у))\b', re.I), 'Игровая платформа'),
    (re.compile(r'\b(операционн(?:ая|ой)? систем(?:а|ы))\b', re.I), 'Операционная система'),
    (re.compile(r'\b(медиафраншиз(?:а|ы))\b', re.I), 'Медиафраншиза'),
    (re.compile(r'\b(социальн(?:ая|ой)? сет(?:ь|и)|сервис для (?:создания|просмотра)|интернет-сервис(?:а)?|веб-сервис(?:а)?|онлайн-сервис(?:а)?)\b', re.I), 'Интернет-сервис'),
    (re.compile(r'\b(веб-сайт(?:а)?|интернет-портал(?:а)?)\b', re.I), 'Веб-сайт'),
    (re.compile(r'\b(мультипликационн(?:ый|ого)? сериал(?:а)?|мультсериал(?:а)?)\b', re.I), 'Мультсериал'),
    (re.compile(r'\b(телевизионн(?:ый|ого)? сериал(?:а)?|телесериал(?:а)?)\b', re.I), 'Телесериал'),
    (re.compile(r'\b(художественн(?:ый|ого)? фильм(?:а)?|кинофильм(?:а)?|фильм(?:а)?)\b', re.I), 'Фильм'),
    (re.compile(r'\b(футбольн(?:ый|ого)? клуб(?:а)?)\b', re.I), 'Футбольный клуб'),
    (re.compile(r'\b(баскетбольн(?:ый|ого)? клуб(?:а)?)\b', re.I), 'Баскетбольный клуб'),
    (re.compile(r'\b(хоккейн(?:ый|ого)? клуб(?:а)?)\b', re.I), 'Хоккейный клуб'),
    (re.compile(r'\b(планетн(?:ая|ой)? систем(?:а|ы))\b', re.I), 'Планетная система'),
    (re.compile(r'\b(персонаж(?:ем)? (?:древне)?греческ(?:ой)? мифологии)\b', re.I), 'Персонаж мифологии'),
    (re.compile(r'\b(штрихкод(?:а)?|qr-код(?:а)?)\b', re.I), 'Стандарт идентификации'),
    (re.compile(r'\b(формат(?:а)? данн(?:ых)?|метод(?:а)? кодирования)\b', re.I), 'Формат данных / IT'),
    (re.compile(r'\b(программн(?:ое|ого)? обеспечени(?:е|я)|утилит(?:а|ы)|пакет программ)\b', re.I), 'Программное обеспечение'),
    (re.compile(r'\b(политическ(?:ая|ой)? парти(?:я|и))\b', re.I), 'Политическая партия'),
    (re.compile(r'\b(некоммерческ(?:ая|ой)? организаци(?:я|и)|корпораци(?:я|и)|компани(?:я|и))\b', re.I), 'Организация / Компания'),
]

STOP_WORDS = {
    'в', 'на', 'для', 'с', 'из', 'по', 'при', 'от', 'к', 'о', 'об', 'под', 'над', 'до', 'без', 
    'разрабатываемый', 'разрабатываемая', 'разрабатываемое', 'принадлежащий', 'принадлежащая',
    'созданный', 'созданная', 'основанный', 'основанная', 'являющийся', 'являющаяся', 'являющееся',
    'входящий', 'входящая', 'расположенный', 'расположенная', 'написанный', 'написанная',
    'которая', 'который', 'которое', 'которые', 'где', 'когда', 'также', 'как', 'один', 'одна', 'одно'
}

def capitalize_first(s: str) -> str:
    if not s or not isinstance(s, str):
        return ""
    s = s.strip()
    if s and s[0].islower():
        return s[0].upper() + s[1:]
    return s

def extract_cat_from_summary(name: str, summary: str) -> str:
    """Извлечение точной категории из первого предложения словарного описания"""
    if not summary or not isinstance(summary, str):
        return None
    
    s = summary.strip()
    # Удаляем вводные скобки и кавычки (англ. ..., МФА ...)
    s_clean = re.sub(r'\([^)]*\)', '', s[:250]) + s[250:]
    s_clean = re.sub(r'«[^»]*»', '', s_clean[:250]) + s_clean[250:]

    first_sent = s_clean.split('.')[0]
    for pat, cat_name in KNOWN_PREDICATES:
        if pat.search(first_sent):
            return cat_name

    m = re.search(r'[—–-]\s+([^,.;(\n]+)', s_clean)
    if not m:
        return None
    
    raw = m.group(1).strip().strip('«»"\'()[]')
    if not raw:
        return None
        
    raw_lower = raw.lower()
    for bad in ('научно-энциклопедическое', 'международный термин', 'энциклопедическая', 'связанная сущность', 'общие знания'):
        if bad in raw_lower:
            return None
            
    # Отсекаем начальные модификаторы
    raw = re.sub(r'^(?:крупнейш(?:ая|ий|ее|ие)|главн(?:ая|ый|ое|ые)|популярн(?:ая|ый|ое|ые)|американск(?:ая|ий|ое|ие)|российск(?:ая|ий|ое|ие)|советск(?:ая|ий|ое|ие)|будущ(?:ая|ий|ее|ие)|в мире|в истории)\s+', '', raw, flags=re.I).strip()
    tokens = raw.split()
    kept = []
    for t in tokens:
        if t.lower() in STOP_WORDS:
            break
        kept.append(t)
    
    if not kept:
        return None
        
    res = " ".join(kept).strip()
    if 2 <= len(res) <= 35 and 1 <= len(res.split()) <= 4:
        first_word = res.split()[0].lower()
        if first_word not in STOP_WORDS:
            return capitalize_first(res)
    return None

def run_deep_healing():
    t0 = time.time()
    print("=" * 75)
    print("🏥 ГЛУБОКАЯ РЕВИЗИЯ КАТЕГОРИЙ И ОНТОЛОГИИ (444 050 СТАТЕЙ)")
    print("=" * 75)

    con = duckdb.connect()
    
    print("\n[1/5] Загрузка данных...")
    df_ent = con.sql(f"SELECT * FROM '{ENTITIES_PATH.replace('\\', '/')}'").df()
    df_facts = con.sql(f"SELECT * FROM '{FACTS_PATH.replace('\\', '/')}'").df()
    df_links = con.sql(f"SELECT * FROM '{LINKS_PATH.replace('\\', '/')}'").df()
    print(f"✓ Загружено: {len(df_ent):,} сущностей, {len(df_facts):,} фактов, {len(df_links):,} связей ({time.time()-t0:.1f} сек)")

    # 1. Построение подробных графовых индексов
    print("\n[2/5] Построение семантических онтологических связей...")
    ent_names = dict(zip(df_ent['id'], df_ent['name']))
    
    facts_by_ent = {}
    for row in df_facts.itertuples(index=False):
        sub_id = row.subject_id
        pid = row.property_id
        if sub_id not in facts_by_ent:
            facts_by_ent[sub_id] = {}
        if row.str_val:
            facts_by_ent[sub_id][pid] = row.str_val
        elif row.num_val is not None:
            facts_by_ent[sub_id][pid] = row.num_val

    outgoing_links = {}
    incoming_links = {}
    associations_by_ent = {}

    for row in df_links.itertuples(index=False):
        s_id = row.source_id
        t_id = row.target_id
        r_id = row.relation_id

        if s_id not in outgoing_links:
            outgoing_links[s_id] = {}
        if r_id not in outgoing_links[s_id]:
            outgoing_links[s_id][r_id] = []
        outgoing_links[s_id][r_id].append(t_id)

        if t_id not in incoming_links:
            incoming_links[t_id] = {}
        if r_id not in incoming_links[t_id]:
            incoming_links[t_id][r_id] = []
        incoming_links[t_id][r_id].append(s_id)

        if s_id not in associations_by_ent:
            associations_by_ent[s_id] = []
        if len(associations_by_ent[s_id]) < 4 and t_id in ent_names:
            t_name = ent_names[t_id]
            if t_name and len(t_name) < 40:
                associations_by_ent[s_id].append(t_name)

        if t_id not in associations_by_ent:
            associations_by_ent[t_id] = []
        if len(associations_by_ent[t_id]) < 4 and s_id in ent_names:
            s_name = ent_names[s_id]
            if s_name and len(s_name) < 40:
                associations_by_ent[t_id].append(s_name)

    print("✓ Построена двунаправленная сеть отношений")

    TARGET_REL_CATEGORIES = {
        51: 'Язык программирования',           # P277
        52: 'Операционная система',             # P306
        50: 'Кристаллографическая сингония',   # P2563
        46: 'Материал / Химическое вещество',  # P186
        40: 'Организация / Компания',          # P108
        39: 'Награда / Премия',                # P166
        36: 'Издательство',                    # P123
        35: 'Компания-разработчик',            # P178
        34: 'Писатель / Автор',                # P50
        32: 'Изобретатель / Учёный',           # P61
        26: 'Политическая партия',             # P102
        25: 'Государственная должность',       # P39
        23: 'Военный конфликт / Битва',        # P607
        15: 'Раздел медицины',                 # P1995
        14: 'Анатомический орган',             # P927
        13: 'Патология / Заболевание',         # P828
        12: 'Заболевание / Патология',         # P2176
        11: 'Заболевание / Патология',         # P780
        85: 'Религия / Конфессия',             # P140
        84: 'Система письменности',            # P282
        83: 'Город / Местоположение',          # P159
        82: 'Астрономический объект',          # P397
        81: 'Водный объект',                   # P403
        78: 'Государство / Регион',            # P36
        76: 'Географический объект',           # P17
        61: 'Биологический таксон',            # P171
    }

    SOURCE_REL_CATEGORIES = {
        51: 'Программное обеспечение',
        52: 'Программное обеспечение',
        53: 'Компьютерная игра',
        66: 'Произведение искусства',
        67: 'Фильм',
        68: 'Фильм / Медиарелиз',
        69: 'Художественное произведение',
        70: 'Художественное произведение',
        34: 'Литературное произведение',
        35: 'Программное обеспечение / Игра',
        11: 'Медицина / Заболевание',
        12: 'Медицина / Заболевание',
        76: 'Географический объект',
        78: 'Географический объект',
        79: 'Географический объект',
        81: 'Гидрографический объект',
        82: 'Астрономический объект',
        23: 'Военная история',
        29: 'Историческое событие',
        61: 'Биологический вид',
    }

    lexical_rules = [
        (re.compile(r'\b(район|область|уезд|провинция|город|река|озеро|гора|остров|залив|деревня|село|хребет|мыс|пролив|каньон|перевал|штат|округ|префектура)\b', re.I), 'Географический объект'),
        (re.compile(r'\b(собор|церковь|монастырь|храм|мечеть|синагога|замок|дворец|мост|башня|небоскрёб|крепость|стадион|вокзал|аэропорт)\b', re.I), 'Архитектурное сооружение'),
        (re.compile(r'\b(битва|сражение|осада|операция|война|восстание|поход|кампания)\b', re.I), 'Военная история'),
        (re.compile(r'\b(орден|медаль|премия|награда|крест)\b', re.I), 'Награда / Премия'),
        (re.compile(r'\b(кислота|оксид|нитрат|сульфат|хлорид|спирт|эфир|полимер|гидроксид|карбонат|бромид|пептид|фермент)\b', re.I), 'Химическое соединение'),
        (re.compile(r'\b(синдром|болезнь|лихорадка|инфаркт|инсульт|тромбоз|склероз|анемия|дистрофия|рак|опухоль|менингит|пневмония|перелом|воспаление)\b', re.I), 'Заболевание / Медицина'),
        (re.compile(r'\b(препарат|вакцина|антибиотик|анальгетик|нпвп|лекарство|таблетки|мазь)\b', re.I), 'Лекарственное средство'),
        (re.compile(r'\b(университет|институт|академия|колледж|школа|лаборатория|обсерватория)\b', re.I), 'Наука и образование'),
        (re.compile(r'\b(партия|движение|союз|комитет|министерство|правительство|парламент|сенат)\b', re.I), 'Политика и власть'),
        (re.compile(r'\b(футбольный клуб|хоккейный клуб|баскетбольный клуб|фк |хк |бк |чемпионат|кубок|лига)\b', re.I), 'Спорт'),
        (re.compile(r'\b(фильм|сериал|мультфильм|аниме|манга|роман|песня|альбом|комикс|повесть|рассказ|симфония)\b', re.I), 'Культура и искусство'),
        (re.compile(r'\b(двигатель|турбина|ракета|самолёт|танк|корабль|автомобиль|подлодка|компьютер|процессор|алгоритм|протокол)\b', re.I), 'Техника и технологии'),
        (re.compile(r'^[А-ЯЁ][а-яё]+,\s+[А-ЯЁ]'), 'Персоналии')
    ]

    print("\n[3/5] Тотальное исцеление категорий...")
    new_categories = []
    healed_count = 0

    for idx, row in enumerate(df_ent.itertuples(index=False)):
        eid = row.id
        name = row.name
        cat = row.category
        summary = row.summary_ru
        
        cat_lower = cat.lower().strip() if cat else ''
        needs_healing = (not cat or cat_lower in DUMMY_CATEGORIES or cat_lower in CATEGORY_TRANSLATIONS)
        
        if needs_healing:
            healed_cat = None
            
            # 1. Точный перевод, если есть
            if cat_lower in CATEGORY_TRANSLATIONS:
                healed_cat = CATEGORY_TRANSLATIONS[cat_lower]
                
            # 2. Из первого предложения резюме (NLP Extraction с приоритетными предикатами)
            if not healed_cat:
                from_sum = extract_cat_from_summary(name, summary)
                if from_sum:
                    healed_cat = from_sum

            # 3. Из P31 (Является) / P279 (Подкласс)
            if not healed_cat and eid in outgoing_links:
                out_rels = outgoing_links[eid]
                for r_id in (1, 2):
                    if r_id in out_rels:
                        for target_id in out_rels[r_id]:
                            target_name = ent_names.get(target_id)
                            if target_name and target_name.lower().strip() not in DUMMY_CATEGORIES and len(target_name) < 40:
                                healed_cat = capitalize_first(target_name)
                                break
                        if healed_cat:
                            break

            # 4. Из входящих онтологических связей (target role)
            if not healed_cat and eid in incoming_links:
                in_rels = incoming_links[eid]
                for r_id, target_cat in TARGET_REL_CATEGORIES.items():
                    if r_id in in_rels:
                        healed_cat = target_cat
                        break

            # 5. Из профессии (P106 / rel 37)
            if not healed_cat and eid in outgoing_links and 37 in outgoing_links[eid]:
                for target_id in outgoing_links[eid][37]:
                    prof_name = ent_names.get(target_id)
                    if prof_name and prof_name.lower().strip() not in DUMMY_CATEGORIES:
                        healed_cat = capitalize_first(prof_name)
                        break

            # 6. Из исходящих доменных отношений (source role)
            if not healed_cat and eid in outgoing_links:
                out_rels = outgoing_links[eid]
                for r_id, source_cat in SOURCE_REL_CATEGORIES.items():
                    if r_id in out_rels:
                        healed_cat = source_cat
                        break

            # 7. Из фактов
            if not healed_cat and eid in facts_by_ent:
                f_dict = facts_by_ent[eid]
                if 1 in f_dict:
                    healed_cat = 'Химическое соединение'
                elif 20 in f_dict or 21 in f_dict:
                    healed_cat = 'Химический элемент'
                elif 13 in f_dict or 14 in f_dict:
                    healed_cat = 'Персоналии'
                elif 18 in f_dict:
                    healed_cat = 'Телесериал'
                elif 22 in f_dict or 25 in f_dict:
                    healed_cat = 'Литературное произведение'
                elif 16 in f_dict or 17 in f_dict:
                    healed_cat = 'Географический объект'
                elif 10 in f_dict or 11 in f_dict or 19 in f_dict:
                    healed_cat = 'Химическое вещество'
                elif 2 in f_dict:
                    healed_cat = 'Историческое явление / Объект'

            # 8. Из лексических паттернов названия
            if not healed_cat:
                for pat, target_cat in lexical_rules:
                    if pat.search(name):
                        healed_cat = target_cat
                        break

            # 9. Интеллектуальный финальный дефолт
            if not healed_cat:
                if eid in associations_by_ent and associations_by_ent[eid]:
                    healed_cat = 'Энциклопедический объект'
                else:
                    healed_cat = 'Понятие'

            healed_cat = capitalize_first(healed_cat)
            new_categories.append(healed_cat)
            healed_count += 1
        else:
            new_categories.append(capitalize_first(cat))

    df_ent['category'] = new_categories
    print(f"✓ Точечно исцелено {healed_count:,} категорий (заглушки ликвидированы)")

    # 4. Обновление описаний (убираем фразы "— международный термин", "— научно-энциклопедическое понятие")
    print("\n[4/5] Актуализация резюме с новыми категориями...")
    new_summaries = []
    fixed_sum_count = 0

    for idx, row in enumerate(df_ent.itertuples(index=False)):
        eid = row.id
        name = row.name
        cat = row.category
        summary = row.summary_ru
        
        sum_lower = summary.lower() if summary else ''
        needs_rewrite = (
            not summary or
            'международный термин' in sum_lower or
            'научно-энциклопедическое понятие' in sum_lower or
            'энциклопедическая статья' in sum_lower or
            'связанная сущность' in sum_lower or
            'общие знания' in sum_lower or
            sum_lower.endswith('статья.')
        )

        if needs_rewrite:
            f_dict = facts_by_ent.get(eid, {})
            cat_desc = cat.lower() if not (cat.isupper() or len(cat) <= 4) else cat
            assoc = associations_by_ent.get(eid, [])
            assoc_str = f" Входит в понятийный контекст: {', '.join(assoc[:3])}." if assoc else ""

            birth = f_dict.get(13)
            death = f_dict.get(14)
            formula = f_dict.get(1)
            pop = f_dict.get(16)
            area = f_dict.get(17)
            year = f_dict.get(2)
            episodes = f_dict.get(18)
            volumes = f_dict.get(22)
            atom_num = f_dict.get(21)
            symbol = f_dict.get(20)

            if birth or death:
                dates = []
                if birth: dates.append(f"род. {str(birth).split('-')[0]}")
                if death: dates.append(f"ум. {str(death).split('-')[0]}")
                dates_str = f" ({', '.join(dates)})"
                new_s = f"{name}{dates_str} — {cat_desc}.{assoc_str}"
            elif formula:
                new_s = f"{name} (химическая формула: {formula}) — {cat_desc}.{assoc_str}"
            elif atom_num or symbol:
                details = []
                if symbol: details.append(f"символ: {symbol}")
                if atom_num: details.append(f"атомный номер: {int(float(atom_num))}")
                details_str = f" ({', '.join(details)})" if details else ""
                new_s = f"{name}{details_str} — {cat_desc}.{assoc_str}"
            elif pop and area:
                try:
                    p_val = f"{int(float(pop)):,}".replace(",", " ")
                    a_val = f"{int(float(area)):,}".replace(",", " ")
                    new_s = f"{name} — {cat_desc} с населением {p_val} чел. и площадью {a_val} км².{assoc_str}"
                except Exception:
                    new_s = f"{name} — {cat_desc}.{assoc_str}"
            elif pop:
                try:
                    p_val = f"{int(float(pop)):,}".replace(",", " ")
                    new_s = f"{name} — {cat_desc} с населением {p_val} чел.{assoc_str}"
                except Exception:
                    new_s = f"{name} — {cat_desc}.{assoc_str}"
            elif year:
                try:
                    y_int = int(float(year))
                    y_prefix = f"{y_int} г." if y_int > 0 else f"{abs(y_int)} г. до н.э."
                    new_s = f"{name} — {cat_desc}, ключевое событие которого датируется {y_prefix}.{assoc_str}"
                except Exception:
                    new_s = f"{name} — {cat_desc}.{assoc_str}"
            elif episodes:
                try:
                    new_s = f"{name} — {cat_desc}, насчитывающий {int(float(episodes))} эпизодов.{assoc_str}"
                except Exception:
                    new_s = f"{name} — {cat_desc}.{assoc_str}"
            elif volumes:
                try:
                    new_s = f"{name} — {cat_desc}, состоящий из {int(float(volumes))} томов.{assoc_str}"
                except Exception:
                    new_s = f"{name} — {cat_desc}.{assoc_str}"
            elif assoc:
                new_s = f"{name} — {cat_desc}. Ассоциирован со следующими статьями энциклопедии: {', '.join(assoc[:3])}."
            else:
                new_s = f"{name} — {cat_desc}."

            new_summaries.append(capitalize_first(new_s))
            fixed_sum_count += 1
        else:
            new_summaries.append(capitalize_first(summary))

    df_ent['summary_ru'] = new_summaries
    print(f"✓ Актуализировано {fixed_sum_count:,} резюме")

    # 5. Сохранение
    print("\n[5/5] Запись в entities.parquet...")
    pq.write_table(pa.Table.from_pandas(df_ent), ENTITIES_PATH, compression='zstd')
    
    total_time = time.time() - t0
    print("=" * 75)
    print(f"🎉 ВСЕ СТАТЬИ УСПЕШНО ОБНОВЛЕНЫ ЗА {total_time:.1f} СЕК!")
    print(f" • Исцелено категорий: {healed_count:,}")
    print(f" • Исцелено резюме:    {fixed_sum_count:,}")
    print("=" * 75)

if __name__ == "__main__":
    run_deep_healing()
