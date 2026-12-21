import sys
sys.stdout.reconfigure(encoding='utf-8')
import duckdb
conn = duckdb.connect()
print("\nFACTS FOR 57245:")
print(conn.execute("SELECT * FROM 'mini-wiki/data/facts.parquet' WHERE subject_id = 57245").fetchdf().to_string())
print("\nENTITY 2257:")
print(conn.execute("SELECT * FROM 'mini-wiki/data/entities.parquet' WHERE id = 2257").fetchdf().to_string())
print("\nFACTS FOR 2257:")
print(conn.execute("SELECT * FROM 'mini-wiki/data/facts.parquet' WHERE subject_id = 2257").fetchdf().to_string())
print("\nLINKS FOR 2257 (OUTGOING):")
print(conn.execute("SELECT * FROM 'mini-wiki/data/links.parquet' WHERE source_id = 2257").fetchdf().to_string())
