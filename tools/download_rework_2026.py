#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Download the extra recordings for AUDIO_REWORK_2026-12-20 section 5.1
into sfx/20_rework_2026/ and register them in sounds/manifest.json +
sounds/index.csv.

Includes alternative sounds for the door_open / door_close / steps events
(car doors, train/metal doors, snow/pavement/mud/hay footsteps).  Existing
files (incl. the synthesized sounds/sfx_door_*.wav in the sounds/ root)
are never touched.

Sources (no attribution required):
  * Freesound recordings filtered to CC0, HQ preview MP3 from the sound
    page (LQ preview fallback), like tools/download_audit_missing.py;
  * Mixkit WAVs;
  * one Internet Archive field recording marked publicdomain
    (shishiodoshi in the Shisendo garden, Kyoto).

The record list lives in build_sound_library.REWORK_2026 so a full library
rebuild keeps these files in the manifest.  Idempotent: existing valid
files are kept.
"""
import csv
import json
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_sound_library as bsl

SOUNDS = bsl.SOUNDS
UA = {"User-Agent": bsl.UA, "Accept": "*/*"}


def probe_ok(url):
    try:
        req = urllib.request.Request(url, headers=UA, method="HEAD")
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status == 200
    except Exception:
        return False


def main():
    records = bsl.rework_records()
    print(f"{len(records)} rework recordings -> {bsl.REWORK_2026_FOLDER}")
    failed = []
    for rec in records:
        path = SOUNDS / rec["folder"] / rec["file"]
        kind = "mp3" if rec["ext"] == ".mp3" else "wav"
        if bsl.valid_audio(path, kind):
            rec["status"] = "cached"
            rec["bytes"] = path.stat().st_size
            print(f"  cached  {rec['file']}")
        else:
            if rec.get("lq_url") and not probe_ok(rec["url"]):
                print(f"  HQ missing for {rec['source_id']}, using LQ preview")
                rec["url"] = rec["lq_url"]
            try:
                size = bsl.http_get(rec["url"], path, referer=rec.get("referer"))
                if not bsl.valid_audio(path, kind):
                    raise RuntimeError("invalid audio signature")
                rec["status"] = "downloaded"
                rec["bytes"] = size
                print(f"  got     {rec['file']}  ({size} B)")
            except Exception as exc:
                rec["status"] = "failed"
                rec["error"] = str(exc)
                failed.append(rec)
                print(f"  FAILED  {rec['file']}: {exc}")
                continue
            time.sleep(0.6)
        info = bsl.mp3_info(path) if rec["ext"] == ".mp3" else bsl.wav_info(path)
        if info:
            rec["duration_s"] = round(info[0], 3)
            rec["channels"] = info[1]
            rec["sample_rate"] = info[2]
            rec["bits"] = info[3] * 8 if info[3] else 0

    if failed:
        print(f"\n{len(failed)} failed - fix and rerun (script is idempotent)")
        return 1

    mpath = SOUNDS / "manifest.json"
    manifest = json.load(open(mpath, encoding="utf-8"))
    entries = []
    for r in records:
        entries.append({
            "file": r["file"], "title": r["title"], "kind": r["kind"],
            "source": r["source"], "source_id": r["source_id"],
            "license": r["license"], "page": r["page"], "url": r["url"],
            "duration_s": r.get("duration_s"), "channels": r.get("channels"),
            "sample_rate": r.get("sample_rate"), "bits": r.get("bits"),
            "bytes": r.get("bytes"), "status": r.get("status"),
        })
    manifest["folders"][bsl.REWORK_2026_FOLDER] = entries
    manifest["counts"][bsl.REWORK_2026_FOLDER] = len(entries)
    manifest["total_files"] = sum(manifest["counts"].values())
    manifest["total_bytes"] = sum(
        it.get("bytes") or 0 for items in manifest["folders"].values() for it in items)
    manifest.setdefault("sources", {})["Internet Archive"] = {
        "license": "Public domain",
        "license_url": "http://creativecommons.org/licenses/publicdomain/",
        "attribution": "not required (item licenseurl=publicdomain)",
        "note": "Field recording by the item uploader (sfx/20_rework_2026 only)",
    }
    with open(mpath, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    print("Manifest:", mpath, f"(total_files={manifest['total_files']})")

    ipath = SOUNDS / "index.csv"
    existing = set()
    if ipath.exists():
        with open(ipath, encoding="utf-8-sig", newline="") as f:
            for row in csv.reader(f, delimiter=";"):
                if len(row) > 1:
                    existing.add(row[1])
    new_rows = [r for r in records if r["file"] not in existing]
    if new_rows:
        with open(ipath, "a", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f, delimiter=";")
            for r in new_rows:
                w.writerow([r["folder"], r["file"], r["title"], r["kind"], r["source"],
                            r["source_id"], r.get("duration_s") or "", r.get("bytes") or "",
                            r["license"], r["page"], r["url"]])
        print(f"index.csv: +{len(new_rows)} rows")
    else:
        print("index.csv: already up to date")
    return 0


if __name__ == "__main__":
    sys.exit(main())
