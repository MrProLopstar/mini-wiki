import duckdb
import os

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
os.makedirs(DATA_DIR, exist_ok=True)

ENTITIES_PATH = os.path.join(DATA_DIR, "entities.parquet").replace("\\", "/")
PROPERTIES_PATH = os.path.join(DATA_DIR, "properties.parquet").replace("\\", "/")
FACTS_PATH = os.path.join(DATA_DIR, "facts.parquet").replace("\\", "/")
BENCHMARKS_PATH = os.path.join(DATA_DIR, "benchmarks.parquet").replace("\\", "/")
PROCESS_STEPS_PATH = os.path.join(DATA_DIR, "process_steps.parquet").replace("\\", "/")
REL_TYPES_PATH = os.path.join(DATA_DIR, "relation_types.parquet").replace("\\", "/")
LINKS_PATH = os.path.join(DATA_DIR, "links.parquet").replace("\\", "/")

def get_connection():
    con = duckdb.connect()
    con.execute("""
    -- 1. Сущности с категорией и кратким русским определением
    CREATE TABLE IF NOT EXISTS entities (
        id UINTEGER PRIMARY KEY,
        name VARCHAR,
        category VARCHAR,
        summary_ru VARCHAR
    );

    -- 2. Свойства (Предикаты фактов)
    CREATE TABLE IF NOT EXISTS properties (
        id USMALLINT PRIMARY KEY,
        name VARCHAR,
        unit VARCHAR
    );

    -- 3. Факты (Значения свойств)
    CREATE TABLE IF NOT EXISTS facts (
        subject_id UINTEGER,
        property_id USMALLINT,
        target_id UINTEGER,
        num_val DOUBLE,
        str_val VARCHAR
    );

    -- 4. Сенсорные калибровки
    CREATE TABLE IF NOT EXISTS benchmarks (
        dimension VARCHAR,
        val_numeric DOUBLE,
        sensory_cue VARCHAR,
        test_method VARCHAR
    );

    -- 5. Пошаговые алгоритмы и техпроцессы
    CREATE TABLE IF NOT EXISTS process_steps (
        process_id UINTEGER,
        step_seq UTINYINT,
        action VARCHAR,
        input_name VARCHAR,
        output_name VARCHAR,
        tool_name VARCHAR,
        temp_c SMALLINT,
        key_instruction VARCHAR
    );

    -- 6. Словарь типов отношений (с доменными группами и обратными ролями)
    CREATE TABLE IF NOT EXISTS relation_types (
        id USMALLINT PRIMARY KEY,
        code VARCHAR,
        domain_group VARCHAR,
        name VARCHAR,
        reverse_name VARCHAR
    );

    -- 7. Нормализованные связи в графе: (source_id -> relation_id -> target_id)
    CREATE TABLE IF NOT EXISTS links (
        source_id UINTEGER,
        relation_id USMALLINT,
        target_id UINTEGER
    );
    """)
    return con

def export_all_to_parquet(con):
    print("Экспорт базы знаний в Parquet со сжатием ZSTD...")
    con.execute(f"COPY entities TO '{ENTITIES_PATH}' (FORMAT PARQUET, COMPRESSION ZSTD);")
    con.execute(f"COPY properties TO '{PROPERTIES_PATH}' (FORMAT PARQUET, COMPRESSION ZSTD);")
    con.execute(f"COPY relation_types TO '{REL_TYPES_PATH}' (FORMAT PARQUET, COMPRESSION ZSTD);")
    con.execute(f"COPY (SELECT * FROM facts ORDER BY subject_id, property_id) TO '{FACTS_PATH}' (FORMAT PARQUET, COMPRESSION ZSTD);")
    con.execute(f"COPY (SELECT * FROM benchmarks ORDER BY dimension, val_numeric) TO '{BENCHMARKS_PATH}' (FORMAT PARQUET, COMPRESSION ZSTD);")
    con.execute(f"COPY (SELECT * FROM process_steps ORDER BY process_id, step_seq) TO '{PROCESS_STEPS_PATH}' (FORMAT PARQUET, COMPRESSION ZSTD);")
    con.execute(f"COPY (SELECT * FROM links ORDER BY source_id, relation_id) TO '{LINKS_PATH}' (FORMAT PARQUET, COMPRESSION ZSTD);")
    print("Готово. Все таблицы сохранены в Parquet!")
