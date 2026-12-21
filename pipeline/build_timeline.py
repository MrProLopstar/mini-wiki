import sys
sys.stdout.reconfigure(encoding='utf-8')
import os
import duckdb

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
ENTITIES_PATH = os.path.join(DATA_DIR, "entities.parquet").replace("\\", "/")
FACTS_PATH = os.path.join(DATA_DIR, "facts.parquet").replace("\\", "/")
TIMELINE_PATH = os.path.join(DATA_DIR, "timeline.parquet").replace("\\", "/")

con = duckdb.connect()

print("⏳ Извлечение хронологических дат из фактов и текстов...")

con.execute(f"""
CREATE OR REPLACE TABLE timeline_from_facts AS
SELECT 
    subject_id as entity_id,
    CAST(regexp_extract(str_val, '^-?[0-9]{{1,4}}') AS INTEGER) as year,
    CASE 
        WHEN property_id = 13 THEN 'рождение'
        WHEN property_id = 14 THEN 'смерть'
        WHEN property_id = 12 THEN 'релиз'
        ELSE 'событие'
    END as event_type,
    str_val as display_date
FROM '{FACTS_PATH}'
WHERE property_id IN (12, 13, 14, 2)
  AND str_val IS NOT NULL
  AND regexp_matches(str_val, '^-?[0-9]{{1,4}}');
""")

# Очистка нереалистичных дат
con.execute("""
DELETE FROM timeline_from_facts 
WHERE year IS NULL OR year < -4000 OR year > 2100;
""")

extracted_cnt = con.execute("SELECT count(*) FROM timeline_from_facts").fetchall()[0][0]
print(f" • Из facts извлечено {extracted_cnt:,} датированных записей.")

# Специфические ключевые исторические события, битвы и вехи
spec_events = [
    (26783, -216, "битва", "216 г. до н.э."),
    (28852, 1812, "битва", "26 августа 1812 г."),
    (2010,  1942, "битва", "17 июля 1942 г."),
    (2480,  1815, "битва", "18 июня 1815 г."),
    (10246, 1943, "битва", "5 июля 1943 г."),
    (22037, 1856, "технология", "1856 г. (Бессемеровский процесс)"),
    (36745, 1876, "технология", "1876 г. (4-тактный двигатель Отто)"),
    (21679, 1947, "технология", "1947 г. (Лаборатории Белла)"),
    (19093, 1928, "открытие", "1928 г. (Открытие Флеминга)"),
    (8603,  1909, "открытие", "1909 г. (Синтез Габера)"),
    (4565,  1900, "открытие", "1900 г. (Квантовая гипотеза Планка)"),
    (880,   1856, "рождение", "10 июля 1856 г.")
]

con.execute("CREATE TEMP TABLE spec_t (entity_id UINTEGER, year INTEGER, event_type VARCHAR, display_date VARCHAR);")
for row in spec_events:
    con.execute("INSERT INTO spec_t VALUES (?, ?, ?, ?)", row)

# Объединяем, оставляем самую приоритетную дату для сущности
con.execute(f"""
CREATE OR REPLACE TABLE unified_timeline AS
SELECT 
    t.entity_id,
    t.year,
    t.event_type,
    t.display_date
FROM (
    SELECT entity_id, year, event_type, display_date FROM spec_t
    UNION ALL
    SELECT entity_id, year, event_type, display_date FROM timeline_from_facts
) t
QUALIFY ROW_NUMBER() OVER (
    PARTITION BY t.entity_id 
    ORDER BY 
        CASE 
            WHEN t.event_type = 'битва' THEN 1 
            WHEN t.event_type = 'открытие' THEN 2 
            WHEN t.event_type = 'технология' THEN 3
            WHEN t.event_type = 'релиз' THEN 4
            WHEN t.event_type = 'рождение' THEN 5
            ELSE 6
        END ASC
) = 1;
""")

con.execute(f"COPY (SELECT * FROM unified_timeline ORDER BY year, entity_id) TO '{TIMELINE_PATH}' (FORMAT PARQUET, COMPRESSION ZSTD);")
cnt_total = con.execute(f"SELECT count(*) FROM '{TIMELINE_PATH}'").fetchall()[0][0]
sz = os.path.getsize(TIMELINE_PATH) / 1024
print(f"✅ timeline.parquet успешно создан! Всего {cnt_total:,} датированных сущностей. Размер файла: {sz:.1f} КБ.")
