import duckdb
import re
import os

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
ENTITIES_PATH = os.path.join(DATA_DIR, "entities.parquet").replace("\\", "/")

def clean_summary_text(text: str) -> str:
    if not text:
        return ""
    text = text.replace('\u0301', '')
    first_para = text.split('\n')[0].strip()
    
    life_match = re.search(r'\((?:[^)]*?)(\b\d{1,4}\s*(?:г\.|в\.|до н\.э\.)?\s*—\s*\d{1,4}\s*(?:г\.|в\.)?)(?:[^)]*?)\)', first_para)
    dates = f" ({life_match.group(1)})" if life_match else ""
    
    cleaned = re.sub(
        r'\s*\((?:от\s|род\.|яп\.|англ\.|лат\.|греч\.|араб\.|серб\.|нем\.|др\.-греч\.|фр\.|кит\.|ивр\.|МФА:|букв\.|произн\.|итал\.).*?(\)|$)',
        dates,
        first_para
    )
    cleaned = re.sub(r'\s*\(\s*\)', '', cleaned)
    
    abbrevs = ['г.', 'в.', 'вв.', 'гг.', 'ок.', 'т.е.', 'т.д.', 'т.п.', 'руб.', 'коп.', 'им.', 'ул.', 'проф.', 'акад.', 'млн.', 'млрд.', 'тыс.', 'н.э.', 'до н.э.']
    for a in abbrevs:
        cleaned = cleaned.replace(a, a.replace('.', '@@DOT@@'))
    
    sentences = re.split(r'(?<=[.!?])\s+', cleaned)
    if sentences:
        res = " ".join(sentences[:2]).replace('@@DOT@@', '.')
        res = re.sub(r'\s+', ' ', res).strip()
        return res
    return first_para

con = duckdb.connect()
con.execute(f"CREATE TABLE entities AS SELECT * FROM '{ENTITIES_PATH}';")
rows = con.execute("SELECT id, summary_ru FROM entities WHERE summary_ru LIKE '%(от %' OR summary_ru LIKE '%(серб.%'").fetchall()

for eid, s in rows:
    c = clean_summary_text(s)
    con.execute("UPDATE entities SET summary_ru = ? WHERE id = ?", (c, eid))

con.execute(f"COPY entities TO '{ENTITIES_PATH}' (FORMAT PARQUET, COMPRESSION ZSTD);")
print("Cleaned remaining rows:", len(rows))
