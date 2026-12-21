#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Download CC0 Freesound previews (or Mixkit WAVs) into the sound library and register them (manifest.json + index.csv).

    py -3 tools/fetch_sound.py picks.json [--folder sfx/21_review_2026]

picks.json = list of records (the output of tools/freesound_search.py --json can be filtered and used as is):
    {"source": "freesound", "id": 612665, "user": "Nox_Sound", "user_id": 9250976, "title": "Snowboard slide loop", "why": "S5 slide layer"}
    {"source": "mixkit",    "id": 2014,   "title": "Wind chimes"}                  # Mixkit SFX id (WAV)

The file name is NN_title__freesound-ID.mp3 (NN = running number in the folder), the licence is written to the manifest.
Idempotent: a record whose id is already in the folder is skipped.  Only CC0 / Mixkit Free: nothing else is accepted.
After downloading:  py -3 tools/verify_sound_library.py  and  py -3 tools/make_sound_guide.py
"""
import csv
import json
import sys
import time
import argparse
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_sound_library as bsl  # noqa: E402

SOUNDS = bsl.SOUNDS


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("picks")
    ap.add_argument("--folder", default="sfx/21_review_2026")
    a = ap.parse_args()
    picks = json.load(open(a.picks, encoding="utf-8"))
    mpath = SOUNDS / "manifest.json"
    manifest = json.load(open(mpath, encoding="utf-8"))
    entries = manifest["folders"].setdefault(a.folder, [])
    have = {(e["source"].lower(), str(e["source_id"])) for e in entries}
    n = len(entries)
    new_rows, failed = [], []
    for p in picks:
        src = p.get("source", "freesound").lower()
        sid = str(p["id"])
        if (src, sid) in have:
            print(f"  have    {src}-{sid}")
            continue
        title = bsl.clean_title(p.get("title") or sid)
        n += 1
        if src == "freesound":
            ext = ".mp3"
            fn = f"{n:02d}_{bsl.slugify(title)}__freesound-{sid}.mp3"
            url = f"https://cdn.freesound.org/previews/{int(sid) // 1000}/{sid}_{p['user_id']}-hq.mp3"
            lq = url.replace("-hq.mp3", "-lq.mp3")
            page = f"https://freesound.org/people/{urllib.parse.quote(p['user'])}/sounds/{sid}/"
            lic, source, ref = bsl.FREESOUND_CC0_LICENSE, "Freesound", None
        elif src == "mixkit":
            ext = ".wav"
            fn = f"{n:02d}_{bsl.slugify(title)}__mixkit-{sid}.wav"
            url = f"https://assets.mixkit.co/active_storage/sfx/{sid}/{sid}.wav"
            lq = None
            page = f"https://mixkit.co/free-sound-effects/download/{sid}/"
            lic, source, ref = bsl.MIXKIT_LICENSE, "Mixkit", "https://mixkit.co/"
        else:
            raise SystemExit(f"source {src!r} not allowed (only freesound CC0 / mixkit)")
        dest = SOUNDS / a.folder / fn
        kind = "mp3" if ext == ".mp3" else "wav"
        try:
            try:
                size = bsl.http_get(url, dest, referer=ref)
            except Exception:
                if not lq:
                    raise
                print("  HQ missing, LQ preview")
                size = bsl.http_get(lq, dest, referer=ref)
            if not bsl.valid_audio(dest, kind):
                raise RuntimeError("invalid audio signature")
        except Exception as exc:
            print(f"  FAILED  {fn}: {exc}")
            failed.append(sid)
            n -= 1
            continue
        info = bsl.mp3_info(dest) if ext == ".mp3" else bsl.wav_info(dest)
        e = {"file": fn, "title": title, "kind": "sfx", "source": source, "source_id": sid, "license": lic, "page": page,
             "url": url, "duration_s": round(info[0], 3) if info else None, "channels": info[1] if info else None,
             "sample_rate": info[2] if info else None, "bits": (info[3] * 8) if info and info[3] else 0,
             "bytes": size, "status": "downloaded", "why": p.get("why", "")}
        entries.append(e)
        new_rows.append((a.folder, e))
        print(f"  got     {fn}  ({size} B, {e['duration_s']} s)")
        time.sleep(0.6)
    manifest["counts"][a.folder] = len(entries)
    manifest["total_files"] = sum(manifest["counts"].values())
    manifest["total_bytes"] = sum(it.get("bytes") or 0 for items in manifest["folders"].values() for it in items)
    json.dump(manifest, open(mpath, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    ipath = SOUNDS / "index.csv"
    with open(ipath, "a", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        for folder, e in new_rows:
            w.writerow([folder, e["file"], e["title"], "sfx", e["source"], e["source_id"], e["duration_s"] or "",
                        e["bytes"], e["license"], e["page"], e["url"]])
    print(f"registered {len(new_rows)} files in {a.folder}; failed: {failed or 'none'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
