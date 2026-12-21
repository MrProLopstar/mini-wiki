import sys
sys.stdout.reconfigure(encoding='utf-8')
import duckdb

conn = duckdb.connect()
for p in [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21]:
    res = conn.execute(f"SELECT * FROM 'mini-wiki/data/facts.parquet' WHERE property_id = {p} LIMIT 2").fetchdf()
    print(f"--- PROP {p} ---")
    print(res.to_string())
