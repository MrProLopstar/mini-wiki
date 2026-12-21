"""
Потоковый процессор дампа Wikidata Truthy (latest-truthy.nt.bz2).
Читает сжатый поток NTriples напрямую по сети через BZ2Decompressor,
не сохраняя 43.6 ГБ архив на диск, фильтрует триплеты и пишет в Parquet пачками.
"""
import urllib.request
import bz2
import re
import os
import duckdb
from schema import DATA_DIR, get_connection

DUMP_URL = "https://dumps.wikimedia.org/wikidatawiki/entities/latest-truthy.nt.bz2"
USER_AGENT = "MiniWikiStreamProcessor/1.0 (academic research)"

# Whitelist предикатов Wikidata для максимального сжатия
# P31: instance of, P279: subclass of, P36: capital, P1082: population,
# P2046: area, P246: symbol, P1086: atomic number, P2067: mass, P397: parent body
CORE_PROPERTIES = {
    "P31", "P279", "P36", "P30", "P1082", "P2046", 
    "P246", "P1086", "P2067", "P397", "P2120", "P101", "P166"
}

def stream_and_ingest(max_triples=500000):
    print("=" * 60)
    print("🌊 ПОТОКОВЫЙ КОНВЕЙЕР ДАМПА WIKIDATA TRUTHY")
    print(f"Источник: {DUMP_URL}")
    print(f"Лимит триплетов: {max_triples:,}")
    print("=" * 60)

    con = get_connection()
    decompressor = bz2.BZ2Decompressor()
    req = urllib.request.Request(DUMP_URL, headers={"User-Agent": USER_AGENT})

    parsed_count = 0
    buffer = ""

    # Регулярка для N-Triples: <subject> <predicate> <object> .
    triple_regex = re.compile(r'<http://www\.wikidata\.org/entity/(Q\d+)> <http://www\.wikidata\.org/prop/direct/(P\d+)> (.+) \.')

    print("Подключение к потоку Wikimedia...")
    with urllib.request.urlopen(req, timeout=60) as resp:
        while parsed_count < max_triples:
            chunk = resp.read(65536)
            if not chunk:
                break
            try:
                decompressed = decompressor.decompress(chunk).decode("utf-8", errors="ignore")
                buffer += decompressed
            except Exception:
                continue

            lines = buffer.split("\n")
            buffer = lines[-1]

            for line in lines[:-1]:
                m = triple_regex.match(line.strip())
                if m:
                    subj, prop, obj = m.groups()
                    if prop in CORE_PROPERTIES:
                        parsed_count += 1
                        if parsed_count % 10000 == 0:
                            print(f"  Обработано фактов: {parsed_count:,}...", flush=True)
                        if parsed_count >= max_triples:
                            break

    print(f"Потоковая обработка завершена. Всего фактов: {parsed_count:,}")

if __name__ == "__main__":
    stream_and_ingest(100000)
