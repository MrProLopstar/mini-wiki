import urllib.request
import urllib.parse
import json
import time
import os
import sys

sys.stdout.reconfigure(encoding='utf-8', line_buffering=True)

QIDS_FILE = "mini-wiki/data/top_250k_qids.txt"

with open(QIDS_FILE, "r", encoding="utf-8") as f:
    existing_qids = set(line.strip() for line in f if line.strip())

print(f"Current QIDs in file: {len(existing_qids):,}")

target_total = 820000
needed = target_total - len(existing_qids)
print(f"Need to collect: {needed:,} new QIDs from Russian Wikipedia...")

# Будем запрашивать порциями по 500 статей
gapfrom = "А"
collected_new = 0
t0 = time.time()

with open(QIDS_FILE, "a", encoding="utf-8") as out_f:
    while collected_new < needed:
        params = {
            "action": "query",
            "generator": "allpages",
            "gaplimit": "500",
            "gapfilterredir": "nonredirects",
            "prop": "pageprops",
            "ppprop": "wikibase_item",
            "format": "json"
        }
        if gapfrom:
            params["gapfrom"] = gapfrom

        url = "https://ru.wikipedia.org/w/api.php?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(url, headers={"User-Agent": "MiniWikiIndexer/5.0 (contact: admin@miniwiki.org)"})

        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except Exception as e:
            time.sleep(1)
            continue

        pages = data.get("query", {}).get("pages", {})
        if not pages:
            break

        batch_new = []
        for p in pages.values():
            q = p.get("pageprops", {}).get("wikibase_item")
            if q and q.startswith("Q") and q not in existing_qids:
                batch_new.append(q)
                existing_qids.add(q)

        if batch_new:
            for q in batch_new:
                out_f.write(q + "\n")
            out_f.flush()
            collected_new += len(batch_new)

        cont = data.get("continue", {})
        if "gapcontinue" in cont:
            gapfrom = cont["gapcontinue"]
        else:
            break

        if collected_new % 5000 < 500 or time.time() - t0 > 10:
            elapsed = time.time() - t0
            speed = collected_new / (elapsed if elapsed > 0 else 1)
            print(f"[{elapsed:.0f}s] Collected +{collected_new:,} new QIDs (Total in file: {len(existing_qids):,} | {speed:.1f} q/s) | Next: '{gapfrom[:20]}'...", flush=True)

print(f"DONE! Added {collected_new:,} QIDs in {time.time()-t0:.1f}s. Total file QIDs: {len(existing_qids):,}")
