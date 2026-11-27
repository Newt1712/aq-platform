"""Download OpenAQ v3 location metadata (provider, monitor vs low-cost sensor, active period) for Vietnam.

Writes <data>/raw/openaq_meta/locations_vn.json (raw API response, immutable once written).
Why the whole country (changed 2026-11-26): the first version asked for a 25 km radius around the
centre (the API maximum) and silently missed 6 reference stations of the Hanoi network 25-42 km out
(Soc Son, Xuan Mai, Lien Quan, Quang Phu Cau, Van Dinh, Doi Binh). Hanoi is selected later by
config.HANOI_BBOX. The old locations_hanoi.json is kept, unused.
Needs OPENAQ_API_KEY (environment or .env); the key is never printed.
CLI: aqp ingest openaq-locations
"""
import json
import urllib.parse
from pathlib import Path

from aqp.config import OPENAQ_API, secret
from aqp.http import get


def run(root: Path) -> None:
    out = root / "raw" / "openaq_meta" / "locations_vn.json"
    if out.exists():
        print(f"exists, not overwritten: {out}")
        return
    q = urllib.parse.urlencode({"iso": "VN", "limit": 1000})
    data = json.loads(get(f"{OPENAQ_API}/locations?{q}", headers={"X-API-Key": secret("OPENAQ_API_KEY")}, attempts=1))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    print(f"{len(data['results'])} locations -> {out}")
