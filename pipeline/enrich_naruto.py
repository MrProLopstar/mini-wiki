import sys
sys.stdout.reconfigure(encoding='utf-8')
import os
import duckdb

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
ENTITIES_PATH = os.path.join(DATA_DIR, "entities.parquet").replace("\\", "/")
LINKS_PATH = os.path.join(DATA_DIR, "links.parquet").replace("\\", "/")
FACTS_PATH = os.path.join(DATA_DIR, "facts.parquet").replace("\\", "/")

con = duckdb.connect()

# 1. Обновляем entities.parquet (добавляем описание для #57245)
con.execute(f"CREATE TABLE entities AS SELECT * FROM '{ENTITIES_PATH}';")
shippuden_desc = "«Наруто: Ураганные хроники» (Naruto: Shippuden) — аниме-сериал, адаптация второй части манги «Наруто» Масаси Кисимото. Действие разворачивается спустя два с половиной года после событий первой части, когда повзрослевший Наруто Удзумаки возвращается в Деревню Скрытого Листа и сталкивается с угрозой организации Акацуки."
con.execute(f"""
UPDATE entities
SET summary_ru = '{shippuden_desc}'
WHERE id = 57245;
""")
con.execute(f"COPY (SELECT * FROM entities ORDER BY id) TO '{ENTITIES_PATH}' (FORMAT PARQUET, COMPRESSION ZSTD);")
print("✅ Описание для #57245 (Наруто: Ураганные хроники) обновлено.")

# 2. Обновляем facts.parquet (добавляем факты для #2257: 72 тома, дата выхода)
con.execute(f"CREATE TABLE facts AS SELECT * FROM '{FACTS_PATH}';")
con.execute("""
DELETE FROM facts WHERE subject_id = 2257;
INSERT INTO facts VALUES
    (2257, 22, NULL, 72.0, NULL),
    (2257, 12, NULL, NULL, '1999-09-21');
""")
con.execute(f"COPY (SELECT * FROM facts ORDER BY subject_id, property_id) TO '{FACTS_PATH}' (FORMAT PARQUET, COMPRESSION ZSTD);")
print("✅ Факты для #2257 (72 тома, 1999 г.) добавлены.")

# 3. Обновляем links.parquet (добавляем исходящие связи для #2257)
con.execute(f"CREATE TABLE links AS SELECT * FROM '{LINKS_PATH}';")
links_to_add = [
    (2257, 34, 36936),  # Автор: Кисимото
    (2257, 73, 315),    # Страна: Япония
    (2257, 66, 11269),  # Жанр: боевик
    (2257, 66, 11265),  # Жанр: приключения
    (2257, 66, 16648),  # Жанр: фэнтези
    (2257, 71, 51277),  # Персонаж: Наруто
    (2257, 71, 58614),  # Персонаж: Саскэ
    (2257, 71, 12844),  # Персонаж: Сакура
    (2257, 71, 123500), # Персонаж: Хината
]
for link in links_to_add:
    con.execute(f"""
    INSERT INTO links 
    SELECT {link[0]}, {link[1]}, {link[2]}
    WHERE NOT EXISTS (
        SELECT 1 FROM links WHERE source_id = {link[0]} AND relation_id = {link[1]} AND target_id = {link[2]}
    );
    """)

con.execute(f"COPY (SELECT * FROM links ORDER BY source_id, relation_id, target_id) TO '{LINKS_PATH}' (FORMAT PARQUET, COMPRESSION ZSTD);")
print("✅ Исходящие связи для #2257 успешно добавлены в граф.")
