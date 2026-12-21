import os
import sys
import duckdb

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
FACTS_PATH = os.path.join(DATA_DIR, "facts.parquet").replace("\\", "/")
PROPERTIES_PATH = os.path.join(DATA_DIR, "properties.parquet").replace("\\", "/")
ENTITIES_PATH = os.path.join(DATA_DIR, "entities.parquet").replace("\\", "/")

def main():
    con = duckdb.connect()

    print("1. Обновление справочника свойств (properties.parquet)...")
    PROPERTIES_LIST = [
        (1,  "Химическая формула", None),
        (2,  "Год события / открытия", "год"),
        (3,  "Температура процесса", "°C"),
        (4,  "Эффективность / Выход", "%"),
        (5,  "Твердость", "HRC"),
        (6,  "Длительность воздействия", "мин"),
        (7,  "Смертность без лечения", "%"),
        (8,  "Смертность с протоколом", "%"),
        (9,  "Напряжение ячейки", "Вольт"),
        (10, "Плотность", "г/см³"),
        (11, "Температура плавления", "°C"),
        (12, "Дата начала / выхода", None),
        (13, "Дата рождения", None),
        (14, "Дата смерти", None),
        (15, "Масса", "кг"),
        (16, "Население", "чел."),
        (17, "Площадь", "км²"),
        (18, "Количество серий", "эп."),
        (19, "Температура кипения", "°C"),
        (20, "Символ элемента", None),
        (21, "Атомный номер", None),
        (22, "Количество томов", "т."),
        (23, "Твердость по Моосу", "из 10"),
        (24, "Дата окончания", None),
        (25, "Количество глав", "гл.")
    ]

    con.execute("CREATE TABLE properties (id USMALLINT PRIMARY KEY, name VARCHAR, unit VARCHAR);")
    for r in PROPERTIES_LIST:
        con.execute("INSERT INTO properties VALUES (?, ?, ?);", r)
    con.execute(f"COPY properties TO '{PROPERTIES_PATH}' (FORMAT PARQUET, COMPRESSION ZSTD);")
    print(f"   Свойства обновлены ({len(PROPERTIES_LIST)} канонических свойств).")

    print("2. Загрузка facts.parquet в память DuckDB...")
    con.execute(f"CREATE TABLE facts AS SELECT * FROM '{FACTS_PATH}';")
    total_before = con.execute("SELECT count(*) FROM facts;").fetchall()[0][0]
    print(f"   Фактов до миграции: {total_before}")

    print("3. Исправление перепутанных свойств (даты публикаций, рождения и смерти)...")
    # 1 (Химическая формула) -> 12 (Дата начала / выхода) если значение содержит дату
    p1_migrated = con.execute("""
        UPDATE facts 
        SET property_id = 12 
        WHERE property_id = 1 
          AND regexp_matches(COALESCE(str_val, ''), '^[+-]?[0-9]{4}-[0-9]{2}');
    """).fetchall()

    # 2 (Год открытия / события) -> 13 (Дата рождения) если значение содержит дату
    p2_migrated = con.execute("""
        UPDATE facts 
        SET property_id = 13 
        WHERE property_id = 2 
          AND regexp_matches(COALESCE(str_val, ''), '^[+-]?[0-9]{4}-[0-9]{2}');
    """).fetchall()

    # 3 (Температура процесса) -> 14 (Дата смерти) если значение содержит дату
    p3_migrated = con.execute("""
        UPDATE facts 
        SET property_id = 14 
        WHERE property_id = 3 
          AND regexp_matches(COALESCE(str_val, ''), '^[+-]?[0-9]{4}-[0-9]{2}');
    """).fetchall()

    print("   Миграция дат завершена.")

    # Удаляем абсурдную 'Эффективность / Выход: 500%' для Наруто: Ураганные хроники
    con.execute("DELETE FROM facts WHERE subject_id = 57245 AND property_id = 4;")
    # Удаляем любые дубликаты у мангак
    con.execute("DELETE FROM facts WHERE subject_id = 72181 AND property_id = 2;")
    con.execute("DELETE FROM facts WHERE subject_id = 36936 AND property_id = 2;")

    # 4. Точечные канонические факты для ключевых произведений и авторов
    print("4. Установка точных канонических параметров (начало, окончание, тома, главы)...")
    
    # Блич (#4378)
    con.execute("DELETE FROM facts WHERE subject_id = 4378;")
    con.execute("INSERT INTO facts VALUES (4378, 12, NULL, NULL, '2001-08-07');") # Начало
    con.execute("INSERT INTO facts VALUES (4378, 24, NULL, NULL, '2016-08-22');") # Окончание
    con.execute("INSERT INTO facts VALUES (4378, 22, NULL, 74.0, NULL);")         # Тома
    con.execute("INSERT INTO facts VALUES (4378, 25, NULL, 686.0, NULL);")        # Главы

    # Наруто (#2257)
    con.execute("DELETE FROM facts WHERE subject_id = 2257;")
    con.execute("INSERT INTO facts VALUES (2257, 12, NULL, NULL, '1999-09-21');") # Начало
    con.execute("INSERT INTO facts VALUES (2257, 24, NULL, NULL, '2014-11-10');") # Окончание
    con.execute("INSERT INTO facts VALUES (2257, 22, NULL, 72.0, NULL);")         # Тома
    con.execute("INSERT INTO facts VALUES (2257, 25, NULL, 700.0, NULL);")        # Главы

    # Наруто: Ураганные хроники (#57245)
    con.execute("DELETE FROM facts WHERE subject_id = 57245;")
    con.execute("INSERT INTO facts VALUES (57245, 12, NULL, NULL, '2007-02-15');") # Начало
    con.execute("INSERT INTO facts VALUES (57245, 24, NULL, NULL, '2017-03-23');") # Окончание
    con.execute("INSERT INTO facts VALUES (57245, 18, NULL, 500.0, NULL);")        # Серии

    # Кубо, Тайто (#72181)
    con.execute("DELETE FROM facts WHERE subject_id = 72181;")
    con.execute("INSERT INTO facts VALUES (72181, 13, NULL, NULL, '1977-06-26');") # Дата рождения

    # Кисимото, Масаси (#36936)
    con.execute("DELETE FROM facts WHERE subject_id = 36936;")
    con.execute("INSERT INTO facts VALUES (36936, 13, NULL, NULL, '1974-11-08');") # Дата рождения

    # Удаление точных дубликатов facts если есть
    print("5. Дедупликация facts...")
    con.execute("""
        CREATE TABLE facts_clean AS 
        SELECT DISTINCT subject_id, property_id, target_id, num_val, str_val 
        FROM facts;
    """)
    total_after = con.execute("SELECT count(*) FROM facts_clean;").fetchall()[0][0]
    print(f"   Фактов после дедупликации: {total_after} (было {total_before})")

    print("6. Сохранение facts.parquet...")
    con.execute(f"COPY facts_clean TO '{FACTS_PATH}' (FORMAT PARQUET, COMPRESSION ZSTD);")
    print("✓ База фактов успешно исправлена и сохранена!")

if __name__ == "__main__":
    main()
