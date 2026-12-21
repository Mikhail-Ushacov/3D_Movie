#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""List Mixkit tracks / sound effects of a page (reads the schema.org JSON-LD that every Mixkit list page contains).

    py -3 tools/mixkit_list.py music ambient                  # https://mixkit.co/free-stock-music/ambient/
    py -3 tools/mixkit_list.py music discover/japanese        # keyword search page (works when the page carries JSON-LD)
    py -3 tools/mixkit_list.py sfx footsteps                  # https://mixkit.co/free-sound-effects/footsteps/
    py -3 tools/mixkit_list.py sfx discover/snow --json out.json

Output: id | duration | title | artist | file URL.  Mixkit Free License (no credit needed): every item listed is usable in the film.
Take an item into the library with tools/fetch_sound.py (record {"source": "mixkit", "id": 2014, "title": "..."}; WAV for sfx);
music (mp3) goes by hand to sounds/music/<scene folder>/ + manifest (see AGENT_SOUND_SEARCH.md, section on music).
Genre / category slugs: https://mixkit.co/free-stock-music/ (ambient, cinematic, classical, holiday, world, ...) and
https://mixkit.co/free-sound-effects/ (animals, nature, footsteps, ...).
"""
import re
import sys
import json
import argparse
import urllib.request

UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36"}


def dur(iso):
    m = re.match(r"PT(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    return int(m.group(1) or 0) * 60 + int(m.group(2) or 0) if m else 0


def list_page(kind, path):
    base = "free-stock-music" if kind == "music" else "free-sound-effects"
    url = f"https://mixkit.co/{base}/{path.strip('/')}/"
    req = urllib.request.Request(url, headers=UA)
    h = urllib.request.urlopen(req, timeout=40).read().decode("utf-8", "replace")
    out = []
    for blob in re.findall(r'<script type="application/ld\+json">(.*?)</script>', h, flags=re.S):
        try:
            d = json.loads(blob)
        except Exception:
            continue
        stack = [d]
        while stack:
            x = stack.pop()
            if isinstance(x, list):
                stack.extend(x)
            elif isinstance(x, dict):
                if x.get("@type") in ("MusicRecording", "AudioObject") and x.get("url"):
                    m = re.search(r"/(\d+)/\1\.(?:mp3|wav)", x["url"])
                    if m:
                        out.append({"id": int(m.group(1)), "title": x.get("name", ""), "duration": dur(x.get("duration")),
                                    "artist": x.get("byArtist") if isinstance(x.get("byArtist"), str) else "", "url": x["url"]})
                stack.extend(x.values())
    if kind == "sfx" or not out:        # sfx list pages: HTML cards (id + title); duration is not on the page (see the WAV length after download)
        for m in re.finditer(r'data-audio-player-item-id-value="(\d+)"\s+data-audio-player-item-type-value="sfx".*?'
                             r'item-grid-card__title">\s*(.*?)\s*</h2>', h, flags=re.S):
            out.append({"id": int(m.group(1)), "title": re.sub(r"\s+", " ", m.group(2)), "duration": 0, "artist": "",
                        "url": f"https://assets.mixkit.co/active_storage/sfx/{m.group(1)}/{m.group(1)}.wav"})
    seen, res = set(), []
    for r in out:
        if r["id"] not in seen:
            seen.add(r["id"])
            res.append(r)
    return url, res


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("kind", choices=("music", "sfx"))
    ap.add_argument("path")
    ap.add_argument("--json", default="")
    a = ap.parse_args()
    url, res = list_page(a.kind, a.path)
    print(url, len(res), "items")
    for r in res:
        print(f"{r['id']:>6} | {r['duration']:4d}s | {r['title'][:44]:<44} | {r['artist'][:22]:<22} | {r['url']}")
    if a.json:
        json.dump(res, open(a.json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
