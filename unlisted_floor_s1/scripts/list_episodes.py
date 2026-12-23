import glob, json

for path in sorted(glob.glob("episodes/*/manifest.json")):
    with open(path, encoding="utf-8") as f:
        m = json.load(f)
    print(f"{m['episode']} | {m['title']:22s} | scenes={len(m['scenes'])} | {path}")
