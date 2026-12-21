import urllib.request
import json

url = "https://www.wikidata.org/w/api.php?action=wbgetentities&ids=Q9036&languages=ru|en&props=labels|descriptions|claims&format=json"
req = urllib.request.Request(url, headers={"User-Agent": "MiniWikiTester/1.0"})
with urllib.request.urlopen(req) as resp:
    data = json.loads(resp.read().decode("utf-8"))

entity = data["entities"]["Q9036"]
print("Label RU:", entity.get("labels", {}).get("ru", {}).get("value"))
print("Desc RU:", entity.get("descriptions", {}).get("ru", {}).get("value"))

claims = entity.get("claims", {})
print("\nAll Claim Properties for Tesla:", list(claims.keys()))

interesting_props = ["P800", "P106", "P101", "P166", "P61", "P31", "P27", "P19", "P20", "P108"]
all_target_qids = []

for prop in interesting_props:
    if prop in claims:
        q_targets = []
        for c in claims[prop]:
            snak = c.get("mainsnak", {})
            if snak.get("snaktype") == "value":
                val = snak.get("datavalue", {}).get("value", {})
                if isinstance(val, dict) and "id" in val:
                    q_targets.append(val["id"])
        print(f"Property {prop}: {q_targets}")
        all_target_qids.extend(q_targets)

# Fetch labels for target QIDs
if all_target_qids:
    qids_str = "|".join(list(set(all_target_qids)))
    lbl_url = f"https://www.wikidata.org/w/api.php?action=wbgetentities&ids={qids_str}&languages=ru|en&props=labels&format=json"
    req2 = urllib.request.Request(lbl_url, headers={"User-Agent": "MiniWikiTester/1.0"})
    with urllib.request.urlopen(req2) as resp:
        lbl_data = json.loads(resp.read().decode("utf-8"))
    
    print("\n--- Target Labels ---")
    for qid, qdata in lbl_data.get("entities", {}).items():
        lbl = qdata.get("labels", {}).get("ru", {}).get("value") or qdata.get("labels", {}).get("en", {}).get("value")
        print(f"  {qid}: {lbl}")
