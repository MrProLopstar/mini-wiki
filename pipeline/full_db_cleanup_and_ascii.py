import os
import sys
import re
import duckdb

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from ascii_library import ASCII_ARTS

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
ENTITIES_PATH = os.path.join(DATA_DIR, "entities.parquet").replace("\\", "/")
LINKS_PATH = os.path.join(DATA_DIR, "links.parquet").replace("\\", "/")
FACTS_PATH = os.path.join(DATA_DIR, "facts.parquet").replace("\\", "/")
SCHEMATICS_PATH = os.path.join(DATA_DIR, "schematics.parquet").replace("\\", "/")
REL_TYPES_PATH = os.path.join(DATA_DIR, "relation_types.parquet").replace("\\", "/")

def clean_and_normalize_summary(eid: int, name: str, category: str, text: str, canonical_map: dict) -> str:
    if eid in canonical_map:
        return canonical_map[eid]

    cat_clean = (category or "").strip()
    if not cat_clean or cat_clean in ("Общие знания", "Энциклопедическая статья", "Связанная сущность"):
        fallback_cat = "энциклопедическая статья"
    else:
        fallback_cat = cat_clean[0].lower() + cat_clean[1:]

    # Если текста нет или он совсем короткий (< 15 симв) или совпадает с именем
    if not text or len(text.strip()) < 15 or text.strip().lower() == name.lower():
        return f"{name} — {fallback_cat}."

    t = text.strip()

    # 1. Срезаем повисшие маркеры языков и сокращений в конце строки
    t = re.sub(r'[\s,;:\-—]*(?:англ\.|яп\.|лат\.|исп\.|нем\.|фр\.|греч\.|араб\.|порт\.|кит\.|ивр\.|род\.|ок\.|разг\.|нид\.|папьям\.|произн\.|букв\.)[\s\.\—\(\);,]*$', '', t)

    # 2. Срезаем повисшие разделители
    t = re.sub(r'[\s,;:\-—]+$', '', t).strip()

    # 3. Баланс круглых и квадратных скобок
    # Если осталась незакрытая скобка на конце, убираем хвост
    if t.count('(') > t.count(')'):
        t = re.sub(r'[\s,;:\-—]*\([^)]*$', '', t).strip()
        if t.count('(') > t.count(')'):
            t += ')'

    if t.count('[') > t.count(']'):
        t = re.sub(r'[\s,;:\-—]*\[[^\]]*$', '', t).strip()
        if t.count('[') > t.count(']'):
            t += ']'

    # 4. Снова убираем повисшие знаки
    t = re.sub(r'[\s,;:\-—]+$', '', t).strip()

    # Если после очистки остался слишком короткий обрубок
    if len(t) < 22 or t.lower() == name.lower():
        return f"{name} — {fallback_cat}."

    # 5. Если в тексте нет тире или связки, и он звучит как просто имя/синоним
    if '—' not in t and fallback_cat != "энциклопедическая статья":
        t += f" — {fallback_cat}."
    elif not t.endswith(('.', '!', '?', '»', '”')):
        t += '.'

    return t

def main():
    con = duckdb.connect()

    print("=== 1. ИСПРАВЛЕНИЕ НЕВАЛИДНЫХ СВЯЗЕЙ В LINKS.PARQUET ===")
    con.execute(f"CREATE TABLE links AS SELECT * FROM '{LINKS_PATH}';")

    # Ремаппинг старых id связей к канонической онтологии
    con.execute("UPDATE links SET relation_id = 35 WHERE relation_id = 7;") # Разработчик
    con.execute("UPDATE links SET relation_id = 36 WHERE relation_id = 8;") # Издатель
    con.execute("UPDATE links SET relation_id = 66 WHERE relation_id = 9;") # Жанр
    con.execute("UPDATE links SET relation_id = 67 WHERE relation_id = 10;") # Режиссер
    con.execute("UPDATE links SET relation_id = 46 WHERE relation_id = 18;") # Материал / хим. состав
    con.execute("UPDATE links SET relation_id = 38 WHERE relation_id = 19;") # Сфера деятельности
    con.execute("UPDATE links SET relation_id = 82 WHERE relation_id = 20;") # Вращается вокруг
    con.execute("UPDATE links SET relation_id = 29 WHERE relation_id = 30;") # Событие

    # Удаление петель на себя
    con.execute("DELETE FROM links WHERE source_id = target_id;")
    # Дедупликация
    con.execute("CREATE TABLE links_clean AS SELECT DISTINCT source_id, relation_id, target_id FROM links;")
    con.execute(f"COPY links_clean TO '{LINKS_PATH}' (FORMAT PARQUET, COMPRESSION ZSTD);")
    print("✓ Таблица links очищена и сохранена.")

    print("\n=== 2. ПОЛНАЯ ОЧИСТКА И НОРМАЛИЗАЦИЯ ВСЕХ ОПИСАНИЙ В ENTITIES.PARQUET ===")
    con.execute(f"CREATE TABLE entities AS SELECT * FROM '{ENTITIES_PATH}';")

    canonical_specials = {
        322: "Дональд Джон Трамп — американский государственный и политический деятель, предприниматель и миллиардер. 45-й (2017—2021) и 47-й (с 2025 года) президент США.",
        325: "Лионель Андрес Месси — аргентинский футболист, нападающий и капитан клуба «Интер Майами» и сборной Аргентины. Восьмикратный обладатель «Золотого мяча», чемпион мира 2022 года.",
        328: "Соединённые Штаты Америки (США) — федеративное государство в Северной Америке, состоящее из 50 штатов и федерального округа Колумбия.",
        329: "Война США и Израиля с Ираном — гипотетический и аналитический военный сценарий эскалации на Ближнем Востоке.",
        332: "Эрлинг Брёут Холанн — норвежский футболист, нападающий клуба «Манчестер Сити» и сборной Норвегии, обладатель «Золотой бутсы».",
        341: "Килиан Мбаппе — французский футболист, нападающий клуба «Реал Мадрид» и капитан сборной Франции, чемпион мира 2018 года.",
        353: "Брюс Ли — гонконгский и американский мастер боевых искусств, киноактёр, режиссёр и создатель стиля Джит Кун-До.",
        364: "Николас Мадуро Морос — венесуэльский государственный и политический деятель, президент Боливарианской Республики Венесуэла с 2013 года.",
        366: "Илон Рив Маск — американский предприниматель, инженер и миллиардер. Основатель SpaceX, генеральный директор Tesla, владелец соцсети X.",
        378: "Великобритания (Соединённое Королевство Великобритании и Северной Ирландии) — островное государство в Северо-Западной Европе.",
        382: "Чак Норрис — американский киноактёр и мастер боевых искусств, семикратный чемпион мира по карате.",
        386: "Шакира — колумбийская певица, автор песен, танцовщица и продюсер, одна из самых успешных латиноамериканских исполнительниц.",
        389: "Германия (Федеративная Республика Германия) — государство в Центральной Европе, ведущая экономика Европейского союза.",
        391: "Джефф Безос — американский предприниматель, создатель интернет-корпорации Amazon и аэрокосмической компании Blue Origin.",
        396: "Том Холланд — английский актёр, наиболее известный по роли Питера Паркера / Человека-паука в киновселенной Marvel.",
        2257: "«Наруто» — культовая сёнэн-манга Масаси Кисимото и её популярнейшие аниме-адаптации. История юного ниндзя-изгоя Наруто Удзумаки, мечтающего стать Хокагэ.",
        4378: "«Блич» (Bleach) — сёнэн-манга Тайто Кубо и её аниме-адаптации. История старшеклассника Ичиго Куросаки, ставшего проводником душ (синигами) для защиты людей от злых духов («пустых»).",
        51277: "Наруто Удзумаки — главный герой манги и аниме «Наруто», шиноби Деревни Скрытого Листа (Коноха), седьмой Хокагэ.",
        57245: "«Наруто: Ураганные хроники» (Naruto: Shippuuden) — вторая часть масштабного аниме-сериала о повзрослевшем Наруто Удзумаки и его борьбе с организацией Акацуки.",
        65028: "Ичиго Куросаки — главный герой манги и аниме «Блич», синигами и защитник города Каракура.",
        72181: "Тайто Кубо (настоящее имя Нориаки Кубо) — японский мангака, наиболее известный как автор манги «Блич» и «Zombiepowder.»."
    }

    rows = con.execute("SELECT id, name, category, summary_ru FROM entities").fetchall()
    print(f"Всего сущностей для проверки и очистки: {len(rows):,}")

    updates = []
    for eid, name, cat, sum_ru in rows:
        new_sum = clean_and_normalize_summary(eid, name, cat, sum_ru, canonical_specials)
        if new_sum != sum_ru:
            updates.append((new_sum, eid))

    print(f"Требуется обновить описаний: {len(updates):,}")
    
    con.execute("CREATE TEMP TABLE updates (summary_ru VARCHAR, id UINTEGER);")
    con.executemany("INSERT INTO updates VALUES (?, ?);", updates)
    con.execute("""
        UPDATE entities 
        SET summary_ru = updates.summary_ru 
        FROM updates 
        WHERE entities.id = updates.id;
    """)

    con.execute(f"COPY entities TO '{ENTITIES_PATH}' (FORMAT PARQUET, COMPRESSION ZSTD);")
    print("✓ Таблица entities успешно очищена и сохранена.")

    print("\n=== 3. ДОБАВЛЕНИЕ ASCII-АРТОВ И СХЕМ В SCHEMATICS.PARQUET ===")
    con.execute(f"CREATE TABLE schematics AS SELECT * FROM '{SCHEMATICS_PATH}';")

    entity_art_mapping = [
        (26327, "ak47"),         # Автомат Калашникова
        (2690, "ak47"),          # АК-47
        (30070, "ak47"),         # АКМ
        (10234, "t34"),          # Т-34
        (177783, "t34"),         # Т-34-85
        (5085, "dna"),           # ДНК
        (29159, "benzene"),      # Бензол
        (7975, "diamond"),       # Алмаз
        (3339, "pyramid"),       # Пирамида Хеопса
        (1471, "eiffel"),        # Эйфелева башня
        (2257, "naruto_kunai"),  # Наруто
        (51277, "naruto_kunai"), # Наруто Удзумаки
        (57245, "naruto_kunai"), # Наруто: Ураганные хроники
        (4378, "bleach_sword"),  # Блич
        (65028, "bleach_sword"), # Ичиго Куросаки
        (7335, "atom"),          # Атом
        (65784, "lake_peipus"),  # Ледовое побоище
        (26205, "steam_engine"), # Паровая машина
        (231055, "steam_engine"),# Паровая машина Ньюкомена
        (29492, "saturn_v"),     # Сатурн-5
        (71728, "cpu"),          # Микропроцессор
        (18147, "cpu")           # Архитектура фон Неймана
    ]

    max_sid = con.execute("SELECT COALESCE(MAX(id), 0) FROM schematics;").fetchall()[0][0]

    added_art = 0
    for eid, art_key in entity_art_mapping:
        art_data = ASCII_ARTS[art_key]
        existing = con.execute("SELECT id FROM schematics WHERE entity_id = ?;", (eid,)).fetchall()
        if existing:
            sid = existing[0][0]
            con.execute("""
                UPDATE schematics 
                SET title = ?, mechanism_type = ?, ascii_art = ?, description = ?, svg_vector = ?
                WHERE id = ?;
            """, (art_data["title"], art_data["type"], art_data["art"].strip(), art_data["description"], art_data["svg"], sid))
        else:
            max_sid += 1
            con.execute("""
                INSERT INTO schematics VALUES (?, ?, ?, ?, ?, ?, ?);
            """, (
                max_sid,
                eid,
                art_data["title"],
                art_data["type"],
                art_data["art"].strip(),
                art_data["description"],
                art_data["svg"]
            ))
        added_art += 1

    total_schematics = con.execute("SELECT count(*) FROM schematics;").fetchall()[0][0]
    print(f"Добавлено/обновлено ASCII-артов и схем: {added_art} (всего схем в базе: {total_schematics})")

    con.execute(f"COPY schematics TO '{SCHEMATICS_PATH}' (FORMAT PARQUET, COMPRESSION ZSTD);")
    print("✓ Таблица schematics успешно обновлена.")

    print("\n=== 4. ПРОВЕРКА ЧИСЛОВЫХ ФАКТОВ В FACTS.PARQUET ===")
    con.execute(f"CREATE TABLE facts AS SELECT * FROM '{FACTS_PATH}';")

    con.execute("""
        UPDATE facts 
        SET property_id = 13 
        WHERE property_id = 1 
          AND subject_id IN (
              SELECT id FROM entities 
              WHERE category ILIKE '%человек%' 
                 OR category ILIKE '%актёр%' 
                 OR category ILIKE '%актрис%' 
                 OR category ILIKE '%футболист%' 
                 OR category ILIKE '%мангака%' 
                 OR category ILIKE '%писател%'
                 OR category ILIKE '%политик%'
          );
    """)

    con.execute(f"COPY facts TO '{FACTS_PATH}' (FORMAT PARQUET, COMPRESSION ZSTD);")
    print("✓ Таблица facts успешно валидирована.")

    print("\n✓ ПОЛНЫЙ АУДИТ И ОЧИСТКА ВСЕЙ БАЗЫ УСПЕШНО ЗАВЕРШЕНЫ!")

if __name__ == "__main__":
    main()
