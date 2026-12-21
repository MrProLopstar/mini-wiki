import duckdb
import os

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
ENTITIES_PATH = os.path.join(DATA_DIR, "entities.parquet").replace("\\", "/")
PROPERTIES_PATH = os.path.join(DATA_DIR, "properties.parquet").replace("\\", "/")
FACTS_PATH = os.path.join(DATA_DIR, "facts.parquet").replace("\\", "/")
REL_TYPES_PATH = os.path.join(DATA_DIR, "relation_types.parquet").replace("\\", "/")
LINKS_PATH = os.path.join(DATA_DIR, "links.parquet").replace("\\", "/")

con = duckdb.connect()

print("=== PROPERTIES LIST ===")
props = con.sql(f"SELECT id, name, unit FROM '{PROPERTIES_PATH}' ORDER BY id").fetchall()
for p in props:
    print(p)

print("\n=== FACTS FOR 57245 (Наруто: Ураганные хроники) ===")
f_57245 = con.sql(f"""
SELECT p.id, p.name, p.unit, f.num_val, f.str_val 
FROM '{FACTS_PATH}' f
JOIN '{PROPERTIES_PATH}' p ON f.property_id = p.id
WHERE f.subject_id = 57245
""").fetchall()
for f in f_57245:
    print(f)

print("\n=== FACTS FOR 2257 (Наруто) ===")
f_2257 = con.sql(f"""
SELECT p.id, p.name, p.unit, f.num_val, f.str_val 
FROM '{FACTS_PATH}' f
JOIN '{PROPERTIES_PATH}' p ON f.property_id = p.id
WHERE f.subject_id = 2257
""").fetchall()
for f in f_2257:
    print(f)

print("\n=== DIRECT LINKS FOR 2257 ===")
l_2257 = con.sql(f"""
SELECT l.relation_id, r.name, l.target_id, t.name
FROM '{LINKS_PATH}' l
JOIN '{REL_TYPES_PATH}' r ON l.relation_id = r.id
JOIN '{ENTITIES_PATH}' t ON l.target_id = t.id
WHERE l.source_id = 2257
""").fetchall()
print(f"Direct links count: {len(l_2257)}")
for l in l_2257:
    print(l)

print("\n=== SUMMARY FOR 57245 ===")
s_57245 = con.sql(f"SELECT id, name, category, summary_ru FROM '{ENTITIES_PATH}' WHERE id = 57245").fetchall()
print(s_57245)

print("\n=== SUMMARY FOR 2257 ===")
s_2257 = con.sql(f"SELECT id, name, category, summary_ru FROM '{ENTITIES_PATH}' WHERE id = 2257").fetchall()
print(s_2257)
