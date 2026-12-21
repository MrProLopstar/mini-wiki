import urllib.request
import gzip
import io
import time
import os

QRANK_URL = "https://qrank.wmcloud.org/download/qrank.csv.gz"
OUTPUT_FILE = os.path.join(os.path.dirname(__file__), "..", "data", "top_250k_qids.txt")

print("Starting streaming download of QRank...", flush=True)
t0 = time.time()

req = urllib.request.Request(QRANK_URL, headers={"User-Agent": "MiniWikiIndexer/3.0 (academic; contact: admin@miniwiki.org)"})

# Read in chunks and decompress with gzip
qids = []
target_count = 250000

# Stream through gzip
with urllib.request.urlopen(req, timeout=30) as resp:
    # Use gzip decompression on the fly
    with gzip.GzipFile(fileobj=resp) as gz:
        for line in gz:
            text = line.decode("utf-8", errors="ignore").strip()
            if text and not text.startswith("Entity"):
                parts = text.split(",")
                qid = parts[0].strip()
                if qid.startswith("Q"):
                    qids.append(qid)
                    if len(qids) % 25000 == 0:
                        print(f"Collected {len(qids):,} QIDs... ({time.time() - t0:.1f}s)", flush=True)
                    if len(qids) >= target_count:
                        break

t1 = time.time()
print(f"Collected {len(qids):,} QIDs in {t1 - t0:.1f} seconds! Saving to {OUTPUT_FILE}...", flush=True)

with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
    for q in qids:
        f.write(q + "\n")

print(f"Saved {len(qids):,} QIDs. File size: {os.path.getsize(OUTPUT_FILE) / 1024:.1f} KB")
