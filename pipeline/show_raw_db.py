import duckdb
import json

con = duckdb.connect()

entities_raw = con.sql("SELECT * FROM 'mini-wiki/data/entities.parquet' WHERE id = 7975").df().to_dict(orient='records')
facts_raw = con.sql("""
    SELECT f.subject_id, p.name AS property_name, f.num_val, f.str_val, p.unit 
    FROM 'mini-wiki/data/facts.parquet' f 
    JOIN 'mini-wiki/data/properties.parquet' p ON f.property_id = p.id 
    WHERE f.subject_id = 7975
""").df().to_dict(orient='records')
links_raw = con.sql("""
    SELECT l.source_id, l.relation, l.target_id, target.name AS target_name 
    FROM 'mini-wiki/data/links.parquet' l 
    JOIN 'mini-wiki/data/entities.parquet' target ON l.target_id = target.id 
    WHERE l.source_id = 7975
""").df().to_dict(orient='records')

print("=== ENTITIES ROW ===")
print(json.dumps(entities_raw, indent=2, ensure_ascii=False))
print("\n=== FACTS ROWS ===")
print(json.dumps(facts_raw, indent=2, ensure_ascii=False))
print("\n=== LINKS ROWS ===")
print(json.dumps(links_raw, indent=2, ensure_ascii=False))
