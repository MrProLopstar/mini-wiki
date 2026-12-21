import urllib.request, urllib.parse, json

# Optimized SPARQL for countries
q_countries = """
SELECT ?item ?itemLabel ?capital ?capitalLabel ?continent ?continentLabel ?pop ?area WHERE {
  ?item wdt:P31 wd:Q6256.
  ?item wdt:P36 ?capital.
  ?item wdt:P30 ?continent.
  OPTIONAL { ?item wdt:P1082 ?pop. }
  OPTIONAL { ?item wdt:P2046 ?area. }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "ru,en". }
}
"""
url = "https://query.wikidata.org/sparql?" + urllib.parse.urlencode({"query": q_countries, "format": "json"})
req = urllib.request.Request(url, headers={"User-Agent": "MiniWikiHarvester/1.0 (test@domain.com)"})
with urllib.request.urlopen(req, timeout=15) as r:
    data = json.loads(r.read().decode())
    print("Countries with capitals & continents:", len(data['results']['bindings']))
    print(data['results']['bindings'][0]['itemLabel']['value'], 
          "-> Столица:", data['results']['bindings'][0]['capitalLabel']['value'],
          "-> Континент:", data['results']['bindings'][0]['continentLabel']['value'])
