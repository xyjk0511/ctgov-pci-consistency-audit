import urllib.request, hashlib, json, os, datetime
DATA_DIR = os.environ.get(
    "M39_DATA_DIR",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "bulk_r2"),
)
os.makedirs(DATA_DIR, exist_ok=True)
targets = {
    "api_version.json": "https://clinicaltrials.gov/api/v2/version",
    "metadata.json": "https://clinicaltrials.gov/api/v2/studies/metadata",
    "enums.json": "https://clinicaltrials.gov/api/v2/studies/enums",
    "openapi.json": "https://clinicaltrials.gov/api/oas/v2",
}
out = []
for fn, url in targets.items():
    req = urllib.request.Request(url, headers={"User-Agent": "m39-preseal-r2/1.0"})
    b = urllib.request.urlopen(req, timeout=120).read()
    p = os.path.join(DATA_DIR, fn)
    open(p, "wb").write(b)
    out.append({"file": fn, "url": url, "bytes": len(b),
                "sha256": hashlib.sha256(b).hexdigest(),
                "fetched_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")})
json.dump(out, open(os.path.join(DATA_DIR, "schema_artifacts.json"), "w"), indent=2)
for x in out:
    print(x["file"], x["bytes"], x["sha256"][:12])
