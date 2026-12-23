import json
import os
import sys
import requests

EP_DIR = sys.argv[1] if len(sys.argv) > 1 else "episodes/ep01"
MANIFEST = os.path.join(EP_DIR, "manifest.json")
VO_DIR = os.path.join(EP_DIR, "vo")
os.makedirs(VO_DIR, exist_ok=True)

API_KEY = os.environ.get("ELEVEN_API_KEY")
if not API_KEY:
    sys.exit('Error: ELEVEN_API_KEY is not set. Run: export ELEVEN_API_KEY="your_key"')

VOICE_MAP = {
    "nadir": "pNInz6obpgDQGcFmaJgB",
    "salma_radio": "21m00Tcm4TlvDq8ikWAM",
    "yasmine_copy": "EXAVITQu4vr4xnSDxMaL",
}
DEFAULT_VOICE = "pNInz6obpgDQGcFmaJgB"

with open(MANIFEST, "r", encoding="utf-8") as f:
    data = json.load(f)

headers = {
    "xi-api-key": API_KEY,
    "Content-Type": "application/json",
    "Accept": "audio/mpeg",
}

for line in data.get("vo", []):
    out_path = os.path.join(VO_DIR, f"{line['id']}.mp3")
    if os.path.exists(out_path):
        print(f"[SKIP] {out_path} already exists")
        continue

    voice_id = VOICE_MAP.get(line.get("speaker", ""), DEFAULT_VOICE)
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
    payload = {
        "text": line["text"],
        "model_id": "eleven_multilingual_v2",
        "voice_settings": {"stability": 0.45, "similarity_boost": 0.75},
    }

    print(f"[GEN] {line['id']} ({line.get('speaker')})...")
    r = requests.post(url, headers=headers, json=payload, timeout=60)
    r.raise_for_status()
    with open(out_path, "wb") as out:
        out.write(r.content)
    print(f"      -> saved {out_path}")

print("Done generating VO.")
