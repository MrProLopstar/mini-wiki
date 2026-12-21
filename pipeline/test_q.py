import urllib.request, urllib.parse, json

query = """
SELECT ?item ?itemLabel WHERE {
  ?item wdt:P31 wd:Q6256.
  SERVICE wikibase:label { bd:serviceParam wikibase:language "ru,en". }
} LIMIT 20
"""
url = "https://query.wikidata.org/sparql?" + urllib.parse.urlencode({"query": query, "format": "json"})
print("Connecting...", flush=True)
req = urllib.request.Request(url, headers={"User-Agent": "MiniWikiHarvester/1.0 (test@domain.com)"})
try:
    with urllib.request.urlopen(req, timeout=10) as r:
        data = json.loads(r.read().decode())
        print(f"Got {len(data['results']['bindings'])} results:", flush=True)
        for b in data['results']['bindings'][:5]:
            print(b['itemLabel']['value'], flush=True)
except Exception as e:
    print("Error:", e, flush=True)
