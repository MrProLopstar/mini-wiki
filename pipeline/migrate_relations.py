import duckdb
import os

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
ENTITIES_PATH = os.path.join(DATA_DIR, "entities.parquet").replace("\\", "/")
PROPERTIES_PATH = os.path.join(DATA_DIR, "properties.parquet").replace("\\", "/")
FACTS_PATH = os.path.join(DATA_DIR, "facts.parquet").replace("\\", "/")
LINKS_PATH = os.path.join(DATA_DIR, "links.parquet").replace("\\", "/")
REL_TYPES_PATH = os.path.join(DATA_DIR, "relation_types.parquet").replace("\\", "/")

con = duckdb.connect()

# 1. Создаем relation_types (словарь связей)
con.execute("""
CREATE TABLE relation_types (
    id USMALLINT PRIMARY KEY,
    name VARCHAR
);
""")

relations = [
    (1, "💡 Изобретения / работы"),
    (2, "👔 Профессия"),
    (3, "🔬 Сфера деятельности"),
    (4, "🏆 Награда"),
    (5, "🔹 Является"),
    (6, "🔺 Подкласс"),
    (7, "🎮 Разработчик"),
    (8, "🏢 Издатель"),
    (9, "🎭 Жанр"),
    (10, "🎬 Режиссёр"),
    (11, "✍️ Автор / Сценарист"),
    (12, "💡 Создатель"),
    (13, "📽️ Киностудия"),
    (14, "🇯🇵 Страна создания"),
    (15, "🌍 Страна"),
    (16, "🪪 Гражданство"),
    (17, "📖 Основано на"),
    (18, "🧪 Состоит из"),
    (19, "💎 Сингония кристаллов"),
    (20, "🪐 Вращается вокруг"),
    (21, "🏛️ Столица"),
    (22, "⚙️ Изобретатель"),
    (23, "🛠️ Применение"),
    (24, "🔋 Использует"),
    (25, "🏷️ Названо в честь"),
    (26, "🏢 Работодатель"),
    (27, "⬅️ Требуется для"),
    (28, "🔻 Требуется"),
    (29, "🔗 Связанная сущность")
]

for rid, rname in relations:
    con.execute("INSERT INTO relation_types VALUES (?, ?)", (rid, rname))

con.execute(f"COPY relation_types TO '{REL_TYPES_PATH}' (FORMAT PARQUET, COMPRESSION ZSTD);")
print(f"relation_types.parquet successfully created with {len(relations)} rows.")

# 2. Создаем нормализованную таблицу links с relation_id
# Если links.parquet уже существует, проверим ее схему
cur_cols = [c[0] for c in con.sql(f"DESCRIBE SELECT * FROM '{LINKS_PATH}'").fetchall()]
print("Current links columns:", cur_cols)

if "relation_id" not in cur_cols:
    print("Migrating links to use relation_id...")
    # Мигрируем существующие связи
    # Сопоставим relation VARCHAR -> relation_id
    con.execute(f"""
        CREATE TABLE new_links AS
        SELECT 
            l.source_id,
            COALESCE(r.id, 29) AS relation_id,
            l.target_id
        FROM '{LINKS_PATH}' l
        LEFT JOIN relation_types r ON TRIM(l.relation) = TRIM(r.name)
    """)
    con.execute(f"COPY (SELECT * FROM new_links ORDER BY source_id, relation_id) TO '{LINKS_PATH}' (FORMAT PARQUET, COMPRESSION ZSTD);")
    print("links.parquet migrated to (source_id, relation_id, target_id) schema.")
else:
    print("links.parquet already has relation_id.")
