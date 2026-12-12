#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Validate every file in sounds/ and write sounds/VERIFY.md."""
import hashlib
import json
import math
import os
import wave
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SOUNDS = ROOT / "sounds"
LIB_DIRS = ("music", "ambience", "sfx")
EXT = (".wav", ".mp3", ".ogg", ".flac", ".m4a", ".aac")


def audio_info(path):
    ext = path.suffix.lower()
    if ext == ".wav":
        try:
            # Prefer soundfile: it decodes 24-bit and float WAV correctly.
            try:
                import soundfile as sf
                data, sr = sf.read(str(path), dtype="float32")
                peak = float(np.max(np.abs(data))) if data.size else 0.0
                rms = float(np.sqrt(np.mean(data.astype(np.float64) ** 2))) if data.size else 0.0
                ch = data.shape[1] if data.ndim > 1 else 1
                return dict(ok=True, duration=len(data) / float(sr or 1), channels=ch, rate=sr,
                            bits=0, peak=round(peak, 4), rms=round(rms, 4))
            except ImportError:
                pass
            with wave.open(str(path), "rb") as w:
                ch, sw, sr, n = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
                raw = w.readframes(n)
            if sw == 2:
                x = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
            elif sw == 1:
                x = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128) / 128.0
            elif sw == 3:  # 24-bit PCM, little-endian (what Mixkit serves)
                a = np.frombuffer(raw, dtype=np.uint8)
                if len(a) % 3:
                    a = a[: len(a) - len(a) % 3]
                v = a.reshape(-1, 3).astype(np.int32)
                v = v[:, 0] | (v[:, 1] << 8) | (v[:, 2] << 16)
                v = np.where(v >= (1 << 23), v - (1 << 24), v)
                x = v.astype(np.float32) / 8388608.0
            elif sw == 4:
                x = np.frombuffer(raw, dtype="<i4").astype(np.float32) / 2147483648.0
            else:
                x = np.zeros(1, np.float32)
            peak = float(np.max(np.abs(x))) if len(x) else 0.0
            rms = float(np.sqrt(np.mean(x.astype(np.float64) ** 2))) if len(x) else 0.0
            return dict(ok=True, duration=n / float(sr or 1), channels=ch, rate=sr, bits=sw * 8,
                        peak=round(peak, 4), rms=round(rms, 4))
        except Exception as exc:
            return dict(ok=False, error=str(exc))
    if ext == ".mp3":
        try:
            from mutagen.mp3 import MP3
            a = MP3(str(path))
            return dict(ok=True, duration=float(a.info.length), channels=a.info.channels,
                        rate=a.info.sample_rate, bits=0, peak=None, rms=None)
        except Exception as exc:
            return dict(ok=False, error=str(exc))
    return dict(ok=True, duration=None, channels=None, rate=None, bits=None, peak=None, rms=None)


def main():
    manifest_path = SOUNDS / "manifest.json"
    manifest = json.load(open(manifest_path, encoding="utf-8")) if manifest_path.exists() else {"folders": {}}
    expected = {f: {it["file"] for it in items} for f, items in manifest.get("folders", {}).items()}

    rows, issues, hashes = [], [], defaultdict(list)
    listed = set()
    for sub in LIB_DIRS:
        base = SOUNDS / sub
        if not base.exists():
            continue
        for path in sorted(base.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in EXT:
                continue
            rel = path.relative_to(SOUNDS).as_posix()
            folder = rel.rsplit("/", 1)[0]
            listed.add(rel)
            info = audio_info(path)
            size = path.stat().st_size
            h = hashlib.sha1(path.read_bytes()).hexdigest()
            hashes[h].append(rel)
            rows.append(dict(rel=rel, folder=folder, size=size, **info))
            if not info.get("ok"):
                issues.append(("corrupt", rel, info.get("error", "")))
            else:
                if info.get("duration") is not None and info["duration"] < 0.12:
                    issues.append(("too short", rel, f"{info['duration']:.3f}s"))
                if info.get("peak") is not None and info["peak"] < 0.003:
                    issues.append(("silent", rel, f"peak={info['peak']}"))
            # manifest consistency
            if expected and folder in expected and path.name not in expected[folder]:
                issues.append(("not in manifest", rel, ""))

    if expected:
        for folder, names in expected.items():
            for name in names:
                rel = f"{folder}/{name}"
                if rel not in listed:
                    issues.append(("missing file", rel, "in manifest but absent"))

    dupes = {h: v for h, v in hashes.items() if len(v) > 1}

    total = sum(r["size"] for r in rows)
    by_folder = defaultdict(lambda: [0, 0, 0.0])
    for r in rows:
        e = by_folder[r["folder"]]
        e[0] += 1
        e[1] += r["size"]
        e[2] += r.get("duration") or 0.0

    lines = ["# Проверка звуковой библиотеки", ""]
    lines.append(f"- Файлов: **{len(rows)}**")
    lines.append(f"- Объём: **{total / (1024*1024):.1f} MB**")
    lines.append(f"- Суммарная длительность: **{sum(r.get('duration') or 0 for r in rows)/60:.1f} мин**")
    lines.append(f"- Проблем: **{len(issues)}**")
    lines.append(f"- Дубликатов по SHA-1: **{sum(len(v)-1 for v in dupes.values())}**")
    lines.append("")
    lines.append("## Папки")
    lines.append("")
    lines.append("| Папка | Файлов | MB | Длительность |")
    lines.append("|---|---:|---:|---:|")
    for f in sorted(by_folder):
        n, b, d = by_folder[f]
        lines.append(f"| `{f}` | {n} | {b/(1024*1024):.1f} | {d/60:.1f} мин |")
    lines.append("")
    if issues:
        lines.append("## Проблемы")
        lines.append("")
        for kind, rel, detail in issues:
            lines.append(f"- **{kind}** `{rel}` {detail}")
        lines.append("")
    else:
        lines.append("## Проблемы")
        lines.append("")
        lines.append("Не найдено: все файлы читаются, не тише порога и присутствуют в манифесте.")
        lines.append("")
    if dupes:
        lines.append("## Дубликаты")
        lines.append("")
        for h, v in list(dupes.items())[:50]:
            lines.append(f"- `{h[:10]}`: " + ", ".join(f"`{x}`" for x in v))
        lines.append("")
    (SOUNDS / "VERIFY.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"checked {len(rows)} files, {total/(1024*1024):.1f} MB, issues={len(issues)}, dupes={sum(len(v)-1 for v in dupes.values())}")
    for kind, rel, detail in issues[:30]:
        print(f"  {kind}: {rel} {detail}")
    print("report:", SOUNDS / "VERIFY.md")


if __name__ == "__main__":
    main()
