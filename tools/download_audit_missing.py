#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Download the still-missing recordings listed in
sounds/AUDIO_AUDIT_2026-12-19.md section 4.3 into sfx/19_audit_missing/
and register them in sounds/manifest.json + sounds/index.csv.

Sources (no attribution required, per sounds/MUSIC_LICENSES.md):
  * Freesound recordings filtered to CC0, downloaded as the HQ preview MP3
    served from each sound page (download of originals requires an account);
    falls back to the LQ preview when no HQ preview exists.
  * Two Mixkit WAVs (ids 2014, 1248).

The record list lives in build_sound_library.AUDIT_MISSING_2026 so a full
library rebuild keeps these files in the manifest.  This script only
touches the new folder: existing valid files are kept (idempotent).
"""
import csv
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_sound_library as bsl

ROOT = bsl.ROOT
SOUNDS = bsl.SOUNDS
UA = {"User-Agent": bsl.UA, "Accept": "*/*"}


def probe_ok(url):
    try:
        req = urllib.request.Request(url, headers=UA, method="HEAD")
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status == 200, r.headers.get("Content-Length")
    except Exception:
        return False, None


def main():
    records = bsl.audit_missing_records()
    print(f"{len(records)} audit-missing recordings -> {bsl.AUDIT_MISSING_FOLDER}")
    failed = []
    for rec in records:
        path = SOUNDS / rec["folder"] / rec["file"]
        kind = "mp3" if rec["ext"] == ".mp3" else "wav"
        if bsl.valid_audio(path, kind):
            rec["status"] = "cached"
            rec["bytes"] = path.stat().st_size
            print(f"  cached  {rec['file']}")
        else:
            # Prefer the HQ preview; fall back to LQ when it does not exist.
            if rec.get("lq_url"):
                ok, size = probe_ok(rec["url"])
                if not ok:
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

    # --- merge into manifest.json -------------------------------------------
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
    manifest["folders"][bsl.AUDIT_MISSING_FOLDER] = entries
    manifest["counts"][bsl.AUDIT_MISSING_FOLDER] = len(entries)
    manifest["total_files"] = sum(manifest["counts"].values())
    manifest["total_bytes"] = sum(
        it.get("bytes") or 0 for items in manifest["folders"].values() for it in items)
    manifest.setdefault("sources", {})["Freesound"] = {
        "license": "CC0 1.0",
        "license_url": "https://creativecommons.org/publicdomain/zero/1.0/",
        "attribution": "not required",
        "note": "HQ preview MP3 from the sound page (sfx/19_audit_missing only)",
    }
    with open(mpath, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    print("Manifest:", mpath, f"(total_files={manifest['total_files']})")

    # --- append to index.csv (idempotent by filename) ------------------------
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
