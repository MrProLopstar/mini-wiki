import urllib.request
import urllib.parse
import json
import time
import os
import threading
from concurrent.futures import ThreadPoolExecutor

QIDS_FILE = "mini-wiki/data/top_250k_qids.txt"

with open(QIDS_FILE, "r", encoding="utf-8") as f:
    existing_qids = set(line.strip() for line in f if line.strip())

print(f"Existing QIDs in file: {len(existing_qids):,}")

target_total = 1050000
needed = target_total - len(existing_qids)
print(f"Need to collect: {needed:,} new QIDs to reach {target_total:,}...")

PREFIXES = [
    'А', 'Б', 'В', 'Г', 'Д', 'Е', 'Ж', 'З', 'И', 'К', 'Л', 'М', 
    'Н', 'О', 'П', 'Р', 'С', 'Т', 'У', 'Ф', 'Х', 'Ц', 'Ч', 'Ш', 'Щ', 'Э', 'Ю', 'Я'
]

lock = threading.Lock()
collected = []

def fetch_for_prefix(pfx):
    gapfrom = pfx
    for step in range(120): # up to 60,000 per prefix
        with lock:
            if len(collected) >= needed:
                break
        params = {
            "action": "query",
            "generator": "allpages",
            "gaplimit": "500",
            "gapfilterredir": "nonredirects",
            "prop": "pageprops",
            "ppprop": "wikibase_item",
            "gapfrom": gapfrom,
            "format": "json"
        }
        url = "https://ru.wikipedia.org/w/api.php?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(url, headers={"User-Agent": "MiniWikiBatchCrawler/5.0 (academic; contact: admin@miniwiki.org)"})
        try:
            with urllib.request.urlopen(req, timeout=12) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except Exception:
            time.sleep(0.5)
            continue
            
        pages = data.get("query", {}).get("pages", {})
        if not pages:
            break
            
        new_batch = []
        with lock:
            for p in pages.values():
                q = p.get("pageprops", {}).get("wikibase_item")
                if q and q.startswith("Q") and q not in existing_qids:
                    existing_qids.add(q)
                    new_batch.append(q)
                    collected.append(q)
                    
        cont = data.get("continue", {})
        if "gapcontinue" in cont:
            gapfrom = cont["gapcontinue"]
        else:
            break

t0 = time.time()
with ThreadPoolExecutor(max_workers=6) as ex:
    futs = [ex.submit(fetch_for_prefix, pfx) for pfx in PREFIXES]
    while any(not f.done() for f in futs):
        time.sleep(2)
        print(f"[{time.time()-t0:.1f}s] Total new QIDs collected: {len(collected):,} / {needed:,}...", flush=True)

print(f"Writing {len(collected):,} new QIDs to {QIDS_FILE}...")
with open(QIDS_FILE, "a", encoding="utf-8") as f:
    for q in collected:
        f.write(q + "\n")

print(f"Done! Final QIDs in file: {len(existing_qids):,} (took {time.time()-t0:.1f}s)")
