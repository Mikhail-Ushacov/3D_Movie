#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Search Freesound (CC0 only) WITHOUT an API key, by reading the public search page, and print candidates.

    py -3 tools/freesound_search.py "snow groomer" --max 60
    py -3 tools/freesound_search.py "capybara" --min 0.5 --max 20 --n 20 --page 2
    py -3 tools/freesound_search.py "gondola brake" --json out.json      # machine-readable list

Every result is a Creative Commons 0 sound (filter is hard-wired: CC BY / NC are never listed).
Output columns: id | duration s | user | title | preview URL (HQ mp3).  A hit is taken into the library with
tools/fetch_sound.py (it needs exactly: id, user_id, user name, title).  The --json file contains all of them.

Be polite: one request per call, no hammering (sleep between calls when running many queries).
"""
import re
import sys
import json
import argparse
import html
import urllib.parse
import urllib.request

UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36"}
CC0 = 'license:"Creative Commons 0"'


def search(query, dmin=None, dmax=None, page=1, sort="score desc"):
    flt = CC0
    if dmin is not None or dmax is not None:
        flt += f" duration:[{dmin if dmin is not None else 0} TO {dmax if dmax is not None else '*'}]"
    url = ("https://freesound.org/search/?" + urllib.parse.urlencode(
        {"q": query, "f": flt, "s": sort, "advanced": 0, "g": 1, "page": page}))
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=40) as r:
        h = r.read().decode("utf-8", "replace")
    out = []
    for blk in re.findall(r'<div\s+class="bw-player"(.*?)tabindex', h, flags=re.S):
        def g(k):
            m = re.search(r'data-' + k + r'="([^"]*)"', blk)
            return html.unescape(m.group(1)) if m else ""
        sid = g("sound-id")
        if not sid:
            continue
        uid = g("user-id")
        out.append({
            "id": int(sid), "user": g("username"), "user_id": int(uid) if uid else 0, "title": g("title"),
            "duration": round(float(g("duration") or 0), 2), "samplerate": g("samplerate"),
            "page": f"https://freesound.org/people/{urllib.parse.quote(g('username'))}/sounds/{sid}/",
            "preview_hq": f"https://cdn.freesound.org/previews/{int(sid) // 1000}/{sid}_{uid}-hq.mp3",
            "downloads": g("num-downloads"),
            "spectrum": g("spectrum"), "waveform": g("waveform"),      # PNG/JPG: open them (image viewer) to judge noise / music / voices before downloading
        })
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("query")
    ap.add_argument("--min", type=float, default=None, help="min duration, s")
    ap.add_argument("--max", type=float, default=None, help="max duration, s")
    ap.add_argument("--page", type=int, default=1)
    ap.add_argument("--n", type=int, default=15)
    ap.add_argument("--sort", default="score desc", help='e.g. "downloads_total desc", "duration desc"')
    ap.add_argument("--json", default="")
    a = ap.parse_args()
    res = search(a.query, a.min, a.max, a.page, a.sort)[: a.n]
    for r in res:
        print(f"{r['id']:>8} | {r['duration']:7.1f}s | {r['user'][:18]:<18} | {r['title'][:64]:<64} | dl {r['downloads']}")
    if not res:
        print("(no CC0 results)")
    if a.json:
        json.dump(res, open(a.json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
