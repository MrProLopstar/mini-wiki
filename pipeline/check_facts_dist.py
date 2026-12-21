import sys
sys.stdout.reconfigure(encoding='utf-8')
import duckdb

conn = duckdb.connect()
df = conn.execute("""
    SELECT property_id, count(*) as cnt, min(num_val) as min_num, max(num_val) as max_num, count(str_val) as str_cnt
    FROM 'mini-wiki/data/facts.parquet'
    GROUP BY property_id
    ORDER BY property_id
""").fetchdf()
print(df.to_string())
