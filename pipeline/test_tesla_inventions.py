import urllib.request
import urllib.parse
import json

# SPARQL query to find what was invented by or has creator Nikola Tesla (Q9036)
sparql_query = """
SELECT ?item ?itemLabel WHERE {
  { ?item wdt:P61 wd:Q9036. }
  UNION
  { ?item wdt:P170 wd:Q9036. }
  UNION
  { ?item wdt:P138 wd:Q9036. }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "ru,en". }
} LIMIT 25
"""

url = "https://query.wikidata.org/sparql?" + urllib.parse.urlencode({"query": sparql_query, "format": "json"})
req = urllib.request.Request(url, headers={"User-Agent": "MiniWikiTester/1.0 (contact: admin@miniwiki.org)"})
try:
    with urllib.request.urlopen(req) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        bindings = data.get("results", {}).get("bindings", [])
        print(f"Found {len(bindings)} items where Tesla is inventor/creator/eponym:")
        for b in bindings:
            qid = b["item"]["value"].split("/")[-1]
            label = b.get("itemLabel", {}).get("value", "N/A")
            print(f"  {qid}: {label}")
except Exception as e:
    print("SPARQL error:", e)
