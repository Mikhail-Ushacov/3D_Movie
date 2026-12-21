#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Build the winter_film sound library.

Downloads:
  * Mixkit - music (MP3) and sound effects / ambience (WAV)
  * a small set of CC0 loops synthesized for this project

Everything is written into sounds/<kind>/<folder>/ with descriptive names and
metadata is collected in sounds/manifest.json + sounds/README.md.

The script is idempotent: existing valid files are kept, missing files are
downloaded again.  Run with --list to only print the plan.
"""
import argparse
import concurrent.futures
import json
import math
import os
import queue
import random
import re
import shutil
import struct
import sys
import threading
import time
import urllib.error
import urllib.request
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOUNDS = ROOT / "sounds"
TMP = Path(os.environ.get("TEMP", r"C:\Users\Owner\AppData\Local\Temp")) / "opencode"

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
MIXKIT_LICENSE = "Mixkit Free License (https://mixkit.co/license/)"
GENERATED_LICENSE = "CC0 1.0 (generated for this project)"

# --------------------------------------------------------------------------- #
#  Curation
# --------------------------------------------------------------------------- #
# Music is grouped by the scene it was chosen for.  IDs are Mixkit track ids.
MUSIC = {
    "01_china_street": [863, 1065, 502, 40, 653, 87, 979, 944],
    "02_onsen": [114, 148, 139, 441, 669, 506, 601, 147],
    "03_cablecar": [184, 31, 543, 587, 606, 743, 79, 607, 27, 443],
    "04_sledding": [5, 2, 9, 3, 1072, 897, 862, 675],
    "05_ski_descent": [51, 78, 49, 48, 706, 680, 676, 470, 623, 777, 1091, 80],
    "06_market_cafe": [691, 912, 511, 533, 866, 916, 93, 981, 534],
    "07_credits": [839, 599, 22, 1076, 724, 964, 1073, 546],
}

# Long background beds, grouped by environment.
AMBIENCE = {
    "01_city_night": [2678, 2930, 2465, 361, 375, 346, 434, 371, 2931],
    "02_onsen_water": [61, 3126, 2452, 2514, 1216, 1210],
    "03_mountain_forest": [1267, 1276, 1237, 1153, 2658, 1177, 2427, 1238, 1213],
    "04_market_cafe": [444, 453, 452, 355, 364, 366, 2981, 368],
    "05_fireplace": [1330, 1329, 1331, 1736, 1335, 1328, 1345, 2590],
}

# One-shot effects and short loops, by usage category.
MIX_SFX = {
    "01_snow_wind": [1175, 2411, 2413, 1167, 1474, 1471, 1461, 1275,
                     1157, 1162, 1172, 2407, 2410],
    "02_footsteps": [539, 535, 538, 1274, 542, 1230, 1214, 533,
                     532, 543, 1269, 1222, 1236, 1270, 1921, 536, 1231, 1232, 540, 365, 2711],
    "03_city_transport": [1554, 1538, 1561, 1558, 1564, 1535, 1536, 1559, 1566, 3129, 2706, 3031, 3019, 3021,
                          369, 2932, 2463, 2929, 2680, 2677, 2676, 2679, 2710, 2708, 2707],
    "04_vehicles": [719, 718, 717, 1563, 1539, 1541, 1654, 1635,
                    1553, 1565, 720, 1540, 1560, 1630, 1632, 1629, 1636, 1634],
    "05_doors": [195, 189, 196, 194, 202, 191, 188, 1523, 199, 337,
                 197, 190, 2842, 187, 193, 192, 1908, 204, 1902, 2856,
                 934, 936, 935, 931, 333, 335],
    "06_water_onsen": [1317, 1321, 3000, 1307, 2826, 2834, 1819, 1817,
                       1311, 1180, 3179, 1879, 2516, 125, 1324, 1318, 1310, 156,
                       2445, 3017, 2457],
    "07_camera": [1133, 1430, 1438, 1432, 1440, 1437,
                  1433, 1431, 1434, 1436, 1439, 432],
    "08_lift_gondola": [2504, 2745, 2650, 112, 2709, 1534,
                        2689, 2757, 2705, 2691, 2754],
    "09_sled_ski": [2101, 2094, 1484, 167, 1469, 2498, 754, 1273,
                    1721],
    "10_cafe_kitchen": [2936, 2836, 154, 2833, 2835, 132, 133, 2933, 2934, 1799, 1797, 121, 1831, 1791,
                        123, 136, 134, 3158, 2935, 1808, 1833, 119, 3143, 1838, 1809, 3135,
                        2829, 1798, 1843, 1861, 1832, 1850, 1855, 3207, 3181, 2183, 153],
    "11_crowd_people": [424, 431, 2265, 2263, 2261, 427, 462, 442, 485, 477, 531, 418,
                        478, 429, 476, 610, 460, 3022, 502, 363, 423, 437, 377, 354,
                        2111, 438, 506, 504, 422, 410, 416, 2264, 2266, 2885, 411, 425,
                        428, 512, 362, 482, 510, 517, 519, 513, 475, 521, 923, 448, 2262, 372,
                        2253, 449],
    "12_fireworks": [1689, 3103, 2993, 2994, 2989, 524, 2990, 3106,
                     2991, 3105, 3104, 2986, 2985, 2992],
    "13_bells_chimes": [584, 945, 603, 621, 619, 623, 587, 602, 626, 3109, 3108, 939, 2988, 2987,
                        933, 937, 600, 601, 586, 765, 592, 617, 620, 628, 624, 627, 625, 618,
                        585, 1107, 1108, 2352],
    "14_transitions": [166, 174, 164, 1486, 1465, 3115, 1482, 3161, 2350, 2918,
                       1492, 1490, 1493, 3024, 1714, 1491, 1489, 168, 169, 2290, 1146, 175,
                       1168, 2615, 2919, 3057, 2907, 2412, 2608, 2909],
    "15_impacts_foley": [2182, 498, 2901, 2908, 772, 753, 756, 751, 2943, 3157, 1898, 3167,
                         833, 2150, 2655, 2782, 3049, 835, 820, 757, 752, 3133, 748, 749,
                         2958, 398, 400, 403, 1272, 1271],
    "16_birds_animals": [17, 1212, 2432, 2433, 2472, 1268, 62, 74, 73, 1769, 93, 1782,
                         27, 23, 67, 70, 20, 2466, 2467, 1235, 1239, 1241, 2392, 54, 60,
                         1775, 1776, 2485, 1751, 1744, 1741, 76, 85, 83, 77, 45, 86, 96, 1780],
    # Sounds found for the gaps listed in sounds/MISSING.md (recorded ones;
    # synthesized counterparts with matching names live in the same folder).
    "18_missing_for_film": [2364, 1815, 182, 200, 176, 178, 339, 3141, 1304, 1198, 1137, 743],
}

# Still-missing recordings from sounds/AUDIO_AUDIT_2026-12-19.md section 4.3,
# downloaded 2026-12-19 into sfx/19_audit_missing/ (see
# tools/download_audit_missing.py).  Real recordings only, no attribution:
# Freesound recordings filtered to CC0 (HQ preview MP3, ~192 kbps) and two
# Mixkit WAVs.  Tuples: (source, id, freesound_user_id, username, title).
# Freesound user id is only needed to build the CDN preview URL.
AUDIT_MISSING_2026 = [
    # 1. Ski / snowboard / sled on snow (real recordings, replaces skateboard/sand)
    ("freesound", 592379, 3728489, "cribbler", "Ski passby"),
    ("freesound", 379331, 7020229, "13FPanska_Marval_Lukas", "Skiing"),
    ("freesound", 680075, 270868, "Selector", "Skiing and snowboarding"),
    ("freesound", 720302, 13504080, "xkeril", "Ski slope"),
    ("freesound", 667729, 9250976, "Nox_Sound", "Snowboard sequence"),
    ("freesound", 519453, 2669559, "andriiperevodchyk", "Snowboard binding strap"),
    ("freesound", 411598, 1093880, "whertigo", "Ski poles"),
    ("freesound", 450847, 612689, "kyles", "Sled dragging across snow"),
    ("freesound", 718116, 12458758, "ilmari_freesound", "Plastic toy sled pulled on snow"),
    # 2. Capybara voice (real CC0 capybara) + guinea-pig group squeaks
    ("freesound", 849980, 18656191, "Капыбара_12345", "Capybara"),
    ("freesound", 583078, 9159316, "Breviceps", "Squeaking guinea pigs"),
    ("freesound", 840081, 15895934, "TheKingOfGeeks360", "Guinea pig close squeaks"),
    # 3. Onsen: furin wind chime; tsukubai bamboo spout is the closest CC0
    #    recording to shishiodoshi (no CC0 shishiodoshi recording was found)
    ("freesound", 501168, 4648939, "ayustat2001", "Furin japanese wind chime"),
    ("freesound", 611000, 1696610, "TheWandermiles", "Tsukubai loop, bamboo water spout"),
    ("freesound", 588244, 10029869, "Romeo_Kaleikau", "Bamboo knock"),
    ("mixkit", 2014, None, None, "Wind chimes"),
    # 4. Snowmobile distant/near; SnowPlow stands in for a piste groomer
    #    (no CC0 PistenBully recording was found)
    ("freesound", 452103, 612689, "kyles", "Snowmobile approaching from far"),
    ("freesound", 454191, 612689, "kyles", "Snowmobile fast pass, doppler echo"),
    ("freesound", 560871, 8949646, "craig5595", "Snowmobiles 3"),
    ("freesound", 338256, 4205952, "PhilllChabbb", "SnowPlow"),
    # 5. Gondola / chairlift: station, tower pass, brake and stop
    ("freesound", 377749, 2348156, "Oscarno", "Happo gondola"),
    ("freesound", 592378, 3728489, "cribbler", "Ski-lift riding"),
    ("freesound", 519459, 2669559, "andriiperevodchyk", "Passing chairlift tower"),
    ("freesound", 419316, 98337, "schafferdavid", "Inside the cable car terminal"),
    ("freesound", 238229, 2258946, "mhtaylor67", "Cable car pulls up, stops, and pulls away"),
    # 6. Crowd "oooh / aah" reactions (fireworks, jumps)
    ("freesound", 264499, 3890365, "noah0189", "Crowd ooohs and ahhhs in excitement"),
    ("freesound", 826789, 2730147, "jeffjb91", "Ooh and ahhs, man impressed"),
    ("freesound", 264376, 1654262, "HowardV", "Small crowd gasp, shock, surprise"),
    # 7. Snow off branches, hail/ice on glass, flags in wind
    ("freesound", 452094, 612689, "kyles", "Forest wind blowing snow off trees"),
    ("freesound", 116136, 2057442, "Barbamiz", "Snow falling from the trees"),
    ("freesound", 775014, 13973196, "Vrymaa", "Snow collapse and fall"),
    ("freesound", 654304, 2185992, "raliuga", "Hail hitting glass window"),
    ("mixkit", 1248, None, None, "Heavy rain on car glass interior"),
    ("freesound", 386797, 7236624, "RichieMcMullen", "Flag flap"),
    ("freesound", 701647, 9616576, "IENBA", "Fabric flapping"),
]
AUDIT_MISSING_FOLDER = "sfx/19_audit_missing"
FREESOUND_CC0_LICENSE = "CC0 1.0 (Freesound, https://freesound.org/help/faq/#licenses)"

# Extra recordings downloaded 2026-12-20 into sfx/20_rework_2026/ (see
# tools/download_rework_2026.py): alternative door_open/door_close/steps
# sounds for the events in core/timing.py + the gaps from
# sounds/AUDIO_REWORK_2026-12-20.md section 5.1.  Existing files are kept.
# Tuples: (source, id, freesound_user_id_or_ia_filename, username, title).
REWORK_2026 = [
    # door_open / door_close alternatives (car doors, matched pair first)
    ("freesound", 488056, 4763661, "BenDrain", "Car door open"),
    ("freesound", 488053, 4763661, "BenDrain", "Car door close"),
    ("freesound", 556690, 5620304, "NachtmahrTV", "Car door open and close"),
    ("freesound", 778421, 8927049, "BlondPanda", "Car door closing, dull"),
    ("freesound", 260078, 3877322, "supersnd", "Car door opening variant"),
    ("mixkit", 1637, None, None, "Train door open"),
    ("mixkit", 1638, None, None, "Train door close"),
    ("mixkit", 201, None, None, "Prison metal door close"),
    # steps (regular walking): snow variants + pavement pair walking
    ("freesound", 613849, 9250976, "Nox_Sound", "Footsteps, mountain boots in snow"),
    ("freesound", 335416, 2367139, "petebuchwald", "Walking in snow, stereo"),
    ("freesound", 559459, 2679905, "mshahen", "Walking in hard crunchy snow"),
    ("freesound", 682773, 14662423, "thomasanthony321", "Walking footsteps on pavement"),
    ("freesound", 334457, 2367065, "evsecrets", "Two people footsteps, wet cement sidewalk"),
    ("mixkit", 537, None, None, "Footsteps in deep mud"),
    ("mixkit", 541, None, None, "Footsteps on hay loop"),
    # capybara voice variety (guinea-pig stand-ins; only one real CC0 capybara
    # recording exists in the sources checked, already in 19_audit_missing)
    ("freesound", 583077, 9159316, "Breviceps", "Purring guinea pig"),
    ("freesound", 479607, 2524442, "craigsmith", "Close hungry guinea pig"),
    ("freesound", 435748, 3450800, "RICHERlandTV", "Guinea pig squeak, single"),
    ("freesound", 459951, 6971826, "Karola3206", "Cute guinea pig"),
    # soft snow impact (closest CC0 to a snow landing puff found: snowball hit)
    ("freesound", 378059, 2341984, "bajko", "Snowball hit"),
    # clean ski glide (cross-country, no music/voices in title)
    ("freesound", 588618, 12244617, "Urkki69", "Cross country skiing"),
    ("freesound", 394003, 7414526, "DigPro120", "Skiing, cross country"),
    # real shishiodoshi: Internet Archive field recording, Shisendo garden,
    # Kyoto (item licenseurl = publicdomain; the user_id slot holds the
    # archive filename, username slot is unused)
    ("ia", "20051009_YoyogiParkMeijiShrine", "06-20051013_Jardin.wav", None,
     "Shishiodoshi in Shisendo garden"),
    # pigeon wings, close
    ("freesound", 414671, 6651484, "zouzmusic", "Short pigeon wing flap"),
    ("freesound", 689998, 2247456, "Kinoton", "Pigeon flies away, flapping wings"),
    # wet stones / wooden veranda steps
    ("freesound", 398680, 4162229, "Dominik_W", "Footsteps walking on stones at the beach"),
    ("freesound", 575898, 3283195, "VMan533", "Wooden floor, old, creaking, footsteps"),
    # brake squeal fragment (car brakes; trim to the squeal in the mix)
    ("freesound", 456764, 9514571, "WavJunction.com", "Car brakes squeak, screech, stop"),
    # cloth / jacket rustle
    ("freesound", 658410, 9616576, "IENBA", "Nylon jacket or raincoat"),
    ("freesound", 850705, 9616576, "IENBA", "Soft fabric rustle"),
    # winter birds (chickadees) and snowfall texture
    ("freesound", 454024, 612689, "kyles", "Winter birds, chickadees in forest"),
    ("freesound", 455929, 6253486, "florianreichelt", "Fresh and light snowfall"),
    # cafe steam (milk frothing / steam wand)
    ("freesound", 718196, 9931663, "markdmurray", "Milk frothing and cleaning steam wand"),
    # cable car departure (clunks/creaks to trim)
    ("freesound", 238230, 2258946, "mhtaylor67", "Cable car leaving stop"),
]
REWORK_2026_FOLDER = "sfx/20_rework_2026"
IA_PD_LICENSE = "Public domain (Internet Archive item licenseurl=publicdomain)"



# --------------------------------------------------------------------------- #
#  Helpers
# --------------------------------------------------------------------------- #
_ENTITY = {"&#39;": "'", "&amp;": "&", "&quot;": '"', "&lt;": "<", "&gt;": ">"}


def clean_title(s):
    for k, v in _ENTITY.items():
        s = s.replace(k, v)
    return re.sub(r"\s+", " ", s).strip()


def slugify(s, maxlen=58):
    s = clean_title(s)
    s = s.replace("'", "")
    s = re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_").lower()
    return s[:maxlen].rstrip("_") or "sound"


def wav_info(path):
    """Return (duration_s, channels, rate, sample_width) for PCM WAV."""
    try:
        with wave.open(str(path), "rb") as w:
            frames = w.getnframes()
            rate = w.getframerate()
            return frames / float(rate or 1), w.getnchannels(), rate, w.getsampwidth()
    except Exception:
        return None


def mp3_info(path):
    try:
        from mutagen.mp3 import MP3
        a = MP3(str(path))
        return float(a.info.length), 2 if a.info.channels == 2 else 1, a.info.sample_rate, 0
    except Exception:
        return None


def valid_audio(path, kind):
    try:
        size = path.stat().st_size
        if size < 1024:
            return False
        with open(path, "rb") as f:
            head = f.read(12)
        if kind == "mp3":
            return head[:3] == b"ID3" or (head[0] == 0xFF and (head[1] & 0xE0) == 0xE0)
        return head[:4] == b"RIFF" and head[8:12] == b"WAVE"
    except Exception:
        return False


def http_get(url, dest, referer=None, tries=12, timeout=20):
    """Download url to dest atomically, resuming .part files with HTTP Range."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    headers = {"User-Agent": UA, "Accept": "*/*"}
    if referer:
        headers["Referer"] = referer
    last = None
    for attempt in range(1, tries + 1):
        offset = part.stat().st_size if part.exists() else 0
        req_headers = dict(headers)
        if offset:
            req_headers["Range"] = f"bytes={offset}-"
        try:
            req = urllib.request.Request(url, headers=req_headers)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                if offset and getattr(r, "status", 200) == 206:
                    mode = "ab"
                    total = offset + int(r.headers.get("Content-Length") or 0)
                else:
                    mode = "wb"
                    offset = 0
                    total = int(r.headers.get("Content-Length") or 0)
                with open(part, mode) as f:
                    while True:
                        chunk = r.read(1 << 18)
                        if not chunk:
                            break
                        f.write(chunk)
                written = part.stat().st_size
                if total and written != total:
                    raise IOError(f"short read {written}/{total}")
            os.replace(part, dest)
            return written
        except urllib.error.HTTPError as exc:
            last = exc
            if exc.code == 416 and part.exists():
                try:
                    part.unlink()
                except OSError:
                    pass
                continue
            if exc.code in (403, 429, 500, 502, 503, 504):
                time.sleep(min(10, 1.0 + attempt + random.random() * 2))
                if exc.code == 403 and attempt >= 4:
                    break
                continue
            break
        except Exception as exc:
            last = exc
            # keep the .part file: the next attempt resumes where this one stopped
            time.sleep(min(8, 1.0 + 0.7 * attempt) + random.random())
    raise RuntimeError(f"{url}: {last}")


# --------------------------------------------------------------------------- #
#  Records
# --------------------------------------------------------------------------- #
def load_caches():
    music = json.load(open(TMP / "mixkit_music.json", encoding="utf-8"))
    sfx = json.load(open(TMP / "mixkit_cats.json", encoding="utf-8"))
    music_by_id, sfx_by_id = {}, {}
    for items in music.values():
        for it in items:
            music_by_id.setdefault(it["id"], it)
    for items in sfx.values():
        for it in items:
            sfx_by_id.setdefault(it["id"], it)
    return music_by_id, sfx_by_id


def audit_missing_records():
    """Records for sfx/19_audit_missing/ (Freesound CC0 + 2 Mixkit WAVs)."""
    import urllib.parse

    records = []
    for i, (source, sid, user_id, username, title) in enumerate(AUDIT_MISSING_2026, 1):
        title = clean_title(title)
        if source == "freesound":
            records.append(dict(
                kind="sfx", folder=AUDIT_MISSING_FOLDER, index=i,
                title=title,
                file=f"{i:02d}_{slugify(title)}__freesound-{sid}.mp3",
                page=f"https://freesound.org/people/{urllib.parse.quote(username)}/sounds/{sid}/",
                url=(f"https://cdn.freesound.org/previews/{sid // 1000}/"
                     f"{sid}_{user_id}-hq.mp3"),
                source="Freesound", source_id=str(sid),
                license=FREESOUND_CC0_LICENSE, ext=".mp3", referer=None,
                scene="", duration_hint="",
            ))
            records[-1]["lq_url"] = (f"https://cdn.freesound.org/previews/{sid // 1000}/"
                                     f"{sid}_{user_id}-lq.mp3")
        else:
            records.append(dict(
                kind="sfx", folder=AUDIT_MISSING_FOLDER, index=i,
                title=title,
                file=f"{i:02d}_{slugify(title)}__mixkit-{sid}.wav",
                page=f"https://mixkit.co/free-sound-effects/download/{sid}/",
                url=f"https://assets.mixkit.co/active_storage/sfx/{sid}/{sid}.wav",
                source="Mixkit", source_id=str(sid),
                license=MIXKIT_LICENSE, ext=".wav", referer="https://mixkit.co/",
                scene="", duration_hint="",
            ))
    return records


def rework_records():
    """Records for sfx/20_rework_2026/ (Freesound CC0 HQ previews, Mixkit WAVs,
    one Internet Archive PD field recording)."""
    import urllib.parse

    records = []
    for i, (source, sid, user_id, username, title) in enumerate(REWORK_2026, 1):
        title = clean_title(title)
        if source == "freesound":
            records.append(dict(
                kind="sfx", folder=REWORK_2026_FOLDER, index=i,
                title=title,
                file=f"{i:02d}_{slugify(title)}__freesound-{sid}.mp3",
                page=f"https://freesound.org/people/{urllib.parse.quote(username)}/sounds/{sid}/",
                url=(f"https://cdn.freesound.org/previews/{sid // 1000}/"
                     f"{sid}_{user_id}-hq.mp3"),
                source="Freesound", source_id=str(sid),
                license=FREESOUND_CC0_LICENSE, ext=".mp3", referer=None,
                scene="", duration_hint="",
            ))
            records[-1]["lq_url"] = (f"https://cdn.freesound.org/previews/{sid // 1000}/"
                                     f"{sid}_{user_id}-lq.mp3")
        elif source == "mixkit":
            records.append(dict(
                kind="sfx", folder=REWORK_2026_FOLDER, index=i,
                title=title,
                file=f"{i:02d}_{slugify(title)}__mixkit-{sid}.wav",
                page=f"https://mixkit.co/free-sound-effects/download/{sid}/",
                url=f"https://assets.mixkit.co/active_storage/sfx/{sid}/{sid}.wav",
                source="Mixkit", source_id=str(sid),
                license=MIXKIT_LICENSE, ext=".wav", referer="https://mixkit.co/",
                scene="", duration_hint="",
            ))
        else:  # ia: sid = archive identifier, user_id slot = filename in the item
            records.append(dict(
                kind="sfx", folder=REWORK_2026_FOLDER, index=i,
                title=title,
                file=f"{i:02d}_{slugify(title)}__ia-{sid}.wav",
                page=f"https://archive.org/details/{sid}",
                url=f"https://archive.org/download/{sid}/{user_id}",
                source="Internet Archive", source_id=str(sid),
                license=IA_PD_LICENSE, ext=".wav", referer=None,
                scene="", duration_hint="",
            ))
    return records


def build_plan():
    music_by_id, sfx_by_id = load_caches()
    records, errors = [], []

    for folder, ids in MUSIC.items():
        for i, mid in enumerate(ids, 1):
            it = music_by_id.get(mid)
            if not it:
                errors.append(f"music id {mid} missing from cache ({folder})")
                continue
            title = clean_title(it["title"])
            records.append(dict(
                kind="music", folder=f"music/{folder}", index=i,
                title=title,
                file=f"{i:02d}_{slugify(title)}__mixkit-{mid}.mp3",
                page=f"https://mixkit.co/free-stock-music/{mid}/",
                url=f"https://assets.mixkit.co/music/{mid}/{mid}.mp3",
                source="Mixkit", source_id=str(mid),
                license=MIXKIT_LICENSE, ext=".mp3", referer="https://mixkit.co/",
                scene=folder,
            ))

    for folder, ids in AMBIENCE.items():
        for i, sid in enumerate(ids, 1):
            it = sfx_by_id.get(sid)
            if not it:
                errors.append(f"ambience id {sid} missing from cache ({folder})")
                continue
            title = clean_title(it["title"])
            records.append(dict(
                kind="ambience", folder=f"ambience/{folder}", index=i,
                title=title,
                file=f"{i:02d}_{slugify(title)}__mixkit-{sid}.wav",
                page=f"https://mixkit.co/free-sound-effects/download/{sid}/",
                url=f"https://assets.mixkit.co/active_storage/sfx/{sid}/{sid}.wav",
                source="Mixkit", source_id=str(sid),
                license=MIXKIT_LICENSE, ext=".wav", referer="https://mixkit.co/",
                scene="", duration_hint=it.get("dur", ""),
            ))

    for folder, ids in MIX_SFX.items():
        for i, sid in enumerate(ids, 1):
            it = sfx_by_id.get(sid)
            if not it:
                errors.append(f"sfx id {sid} missing from cache ({folder})")
                continue
            title = clean_title(it["title"])
            records.append(dict(
                kind="sfx", folder=f"sfx/{folder}", index=i,
                title=title,
                file=f"{i:02d}_{slugify(title)}__mixkit-{sid}.wav",
                page=f"https://mixkit.co/free-sound-effects/download/{sid}/",
                url=f"https://assets.mixkit.co/active_storage/sfx/{sid}/{sid}.wav",
                source="Mixkit", source_id=str(sid),
                license=MIXKIT_LICENSE, ext=".wav", referer="https://mixkit.co/",
                scene="", duration_hint=it.get("dur", ""),
            ))

    records.extend(audit_missing_records())
    records.extend(rework_records())

    seen = set()
    for r in records:
        key = (r["folder"], r["file"])
        if key in seen:
            errors.append(f"duplicate target {key}")
        seen.add(key)
    return records, errors


# --------------------------------------------------------------------------- #
#  Download
# --------------------------------------------------------------------------- #
_print_lock = threading.Lock()
_done = {"n": 0}
_total = {"n": 0}


def _log(msg):
    with _print_lock:
        print(msg, flush=True)


def download_one(rec, dry_run=False):
    path = SOUNDS / rec["folder"] / rec["file"]
    rec["path"] = path.relative_to(ROOT).as_posix()
    part = path.with_suffix(path.suffix + ".part")
    if valid_audio(path, "mp3" if rec["ext"] == ".mp3" else "wav"):
        rec["status"] = "cached"
        try:
            part.unlink()
        except OSError:
            pass
    elif dry_run:
        rec["status"] = "planned"
        return rec
    else:
        try:
            size = http_get(rec["url"], path, referer=rec.get("referer"))
            if not valid_audio(path, "mp3" if rec["ext"] == ".mp3" else "wav"):
                raise RuntimeError("invalid audio signature")
            rec["status"] = "downloaded"
            rec["bytes"] = size
        except Exception as exc:
            rec["status"] = "failed"
            rec["error"] = str(exc)
            _log(f"  !! {rec['source']} {rec['source_id']}: {exc}")
            return rec
    if "bytes" not in rec:
        try:
            rec["bytes"] = path.stat().st_size
        except OSError:
            rec["bytes"] = 0
    info = mp3_info(path) if rec["ext"] == ".mp3" else wav_info(path)
    if info:
        rec["duration_s"] = round(info[0], 3)
        rec["channels"] = info[1]
        rec["sample_rate"] = info[2]
        rec["bits"] = info[3] * 8 if info[3] else 0
    with _print_lock:
        _done["n"] += 1
        if _done["n"] % 25 == 0 or _done["n"] == _total["n"]:
            print(f"  ... {_done['n']}/{_total['n']}", flush=True)
    return rec


def run_downloads(records, dry_run=False, workers=6):
    _total["n"] = len(records)
    _done["n"] = 0
    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(2, workers)) as ex:
        futs = [ex.submit(download_one, r, dry_run) for r in records]
        for f in concurrent.futures.as_completed(futs):
            results.append(f.result())
    order = {id(r): i for i, r in enumerate(records)}
    results.sort(key=lambda r: order.get(id(r), 0))
    return results


# --------------------------------------------------------------------------- #
#  Manifest / README
# --------------------------------------------------------------------------- #
SCENE_LABEL = {
    "01_china_street": "Сцена 01 — зимняя китайская улица",
    "02_onsen": "Сцена 02 — японский онсэн",
    "03_cablecar": "Сцена 03 — канатная дорога / кресельный подъёмник",
    "04_sledding": "Сцена 04 — катание на санях",
    "05_ski_descent": "Сцена 05 — спуск на лыжах / сноуборде",
    "06_market_cafe": "Сцена 06 — рождественский рынок и кафе",
    "07_credits": "Титры",
}
AMBIENCE_LABEL = {
    "01_city_night": "Ночной город, улица, прохожие",
    "02_onsen_water": "Онсэн: вода, пузыри, пар, лес",
    "03_mountain_forest": "Горы, ветер, лес, птицы",
    "04_market_cafe": "Рынок, кафе, толпа, посуда",
    "05_fireplace": "Камин, огонь, уютный интерьер",
}
SFX_LABEL = {
    "01_snow_wind": "Снег, ветер, вьюга, сугробы",
    "02_footsteps": "Шаги по снегу, дереву, камню, гравию",
    "03_city_transport": "Городской транспорт, такси, автобус, трамвай",
    "04_vehicles": "Машины, сигналы, двигатели, поезд",
    "05_doors": "Двери, скрипы, замки, колокольчик магазина",
    "06_water_onsen": "Вода, пузыри, пар, чайник, посуда",
    "07_camera": "Фотоаппарат: затвор, клик, автофокус",
    "08_lift_gondola": "Подъёмник, гондола, тросы, механика",
    "09_sled_ski": "Сани, лыжи, сноуборд, скольжение, снег",
    "10_cafe_kitchen": "Кафе и кухня: посуда, напитки, готовка",
    "11_crowd_people": "Толпа, смех, дети, аплодисменты",
    "12_fireworks": "Фейерверки, петарды, искры, спички",
    "13_bells_chimes": "Колокола, бубенцы, гонги, поющие чаши",
    "14_transitions": "Переходы, whoosh, свисты, магия",
    "15_impacts_foley": "Удары, падения, ткань, молнии, фoley",
    "16_birds_animals": "Птицы, голуби, кошки, лес",
    "17_asia_percussion": "Тайко, гонги, азиатская перкуссия",
    "18_missing_for_film": "Недостающие звуки под конкретные кадры фильма (см. MISSING.md)",
    "19_audit_missing": "Записи из аудита 2026-12-19 (раздел 4.3): лыжи/сноуборд, капибара, фурин, снегоход, гондола, «ооо» толпы, снег с веток, град по стеклу, флаги (Freesound CC0 + Mixkit)",
    "20_rework_2026": "Записи из реворка 2026-12-20 (раздел 5.1): другие двери (car/train/metal), другие шаги (снег/тротуар/грязь/сено), голоса капибары (морские свинки), снежный удар, чистый ход лыж, настоящий шишиодоси (IA PD), крылья голубя, мокрый камень и веранда, тормоз, ткань куртки, зимние птицы, снегопад, пар кофемашины, уход кабеля (Freesound CC0 + Mixkit + Internet Archive)",
}


def make_readme(records, counts):
    total = len(records)
    total_bytes = sum(r.get("bytes") or 0 for r in records)
    failed = [r for r in records if r.get("status") == "failed"]
    lines = []
    A = lines.append
    A("# Звуковая библиотека зимнего фильма")
    A("")
    A(f"Подборка из **{total}** звуков для шести сцен фильма и титров. "
      f"Общий объём — около **{total_bytes / (1024*1024):.1f} MB**. "
      "Музыка, эмбиент и эффекты разложены по отдельным папкам, чтобы каждый "
      "звук можно было быстро найти и поставить в нужную сцену.")
    A("")
    A("## Структура")
    A("")
    A("```")
    A("sounds/")
    A("  music/                 музыка по сценам")
    A("    01_china_street/ 02_onsen/ 03_cablecar/ 04_sledding/")
    A("    05_ski_descent/ 06_market_cafe/ 07_credits/")
    A("  ambience/              длинные фоновые слои")
    A("    01_city_night/ 02_onsen_water/ 03_mountain_forest/")
    A("    04_market_cafe/ 05_fireplace/")
    A("  sfx/                   одноразовые эффекты и короткие лупы")
    A("    01_snow_wind/ 02_footsteps/ 03_city_transport/ 04_vehicles/")
    A("    05_doors/ 06_water_onsen/ 07_camera/ 08_lift_gondola/")
    A("    09_sled_ski/ 10_cafe_kitchen/ 11_crowd_people/ 12_fireworks/")
    A("    13_bells_chimes/ 14_transitions/ 15_impacts_foley/")
    A("    16_birds_animals/ 17_asia_percussion/")
    A("  manifest.json          полный каталог: файл, источник, лицензия, длина")
    A("  index.csv              тот же каталог таблицей для Excel")
    A("  README.md              этот файл")
    A("```")
    A("")
    A("В корне `sounds/` также лежат старые синтезированные файлы "
      "(`music_winter_theme.wav`, `sfx_*.wav`) и готовая сборка "
      "`generated/winter_film_mix.wav` — они не входят в новый каталог и "
      "относятся к первоначальному саундтреку фильма.")
    A("")
    A("## Что где лежит")
    A("")
    A("| Папка | Содержимое | Файлов |")
    A("|---|---|---:|")
    for folder, label in (
        [(f"music/{k}", v) for k, v in SCENE_LABEL.items()]
        + [(f"ambience/{k}", v) for k, v in AMBIENCE_LABEL.items()]
        + [(f"sfx/{k}", v) for k, v in SFX_LABEL.items()]
    ):
        n = sum(1 for r in records if r["folder"] == folder)
        A(f"| `{folder}` | {label} | {n} |")
    A("")
    A("## Музыка по сценам")
    A("")
    for folder, label in SCENE_LABEL.items():
        items = [r for r in records if r["folder"] == f"music/{folder}"]
        if not items:
            continue
        A(f"**{label}**")
        A("")
        for r in items:
            dur = f"{r['duration_s']:.1f} с" if r.get("duration_s") else "?"
            A(f"- `{r['file']}` — {r['title']} ({dur})")
        A("")
    A("## Источники и лицензии")
    A("")
    A("- **Mixkit** — бесплатные музыка и SFX по [Mixkit Free License](https://mixkit.co/license/). "
      "Разрешено использовать в проектах, включая коммерческие; повторная продажа "
      "или распространение звуков как отдельной библиотеки запрещены. "
      "Атрибуция не требуется.")
    A("- **Generated** — короткие лупы и акценты, синтезированные специально для "
      "этого фильма скриптом `tools/generate_library_sfx.py`. Лицензия CC0 "
      "(public domain); помечены суффиксом `__generated`.")
    A("")
    A("Точные ссылки на каждый исходник — в `manifest.json` (поля `page`, `url`, "
      "`source`, `license`).")
    A("")
    A("## Как пользоваться")
    A("")
    A("- Для монтажа в Blender: `Add > Sound` и выбрать файл; музыкальные треки "
      "можно ставить с кроссфейдом 1–2 с, эмбиент — зацикливать.")
    A("- Для быстрой замены синтезированных звуков в сборке: скопируйте нужный "
      "файл в `sounds/custom/` под именем `music.*` или `sfx_<event>.*` "
      "(список событий — в `sounds/custom/README.txt`).")
    A("- Имена файлов: `<номер>_<название>__<источник>-<id>`. Номер задаёт "
      "рекомендуемый порядок внутри папки, суффикс — точный исходник.")
    A("")
    if failed:
        A(f"> Внимание: {len(failed)} файлов не скачались. Повторите запуск "
          "`python tools/build_sound_library.py` — скрипт докачает только "
          "недостающие файлы.")
        A("")
        for r in failed:
            A(f"> - `{r['folder']}/{r['file']}` — {r.get('error', 'error')}")
        A("")
    A("## Пересборка каталога")
    A("")
    A("```powershell")
    A(r"C:\Users\Owner\AppData\Local\Programs\Python\Python313\python.exe tools\build_sound_library.py")
    A("```")
    A("")
    A("Скрипт идемпотентен: уже скачанные файлы проверяются по сигнатуре и не "
      "загружаются повторно. `--list` показывает план без загрузки.")
    A("")
    return "\n".join(lines) + "\n"


def write_manifest(records):
    manifest = {
        "project": "winter_film",
        "description": "Scene-matched music, ambience and SFX library for the winter animated film.",
        "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "root": "sounds",
        "counts": {},
        "total_files": len(records),
        "total_bytes": sum(r.get("bytes") or 0 for r in records),
        "sources": {
            "Mixkit": {
                "license": "Mixkit Free License",
                "license_url": "https://mixkit.co/license/",
                "attribution": "not required",
            },
            "Generated": {
                "license": "CC0 1.0",
                "attribution": "not required",
                "note": "Synthesized for this project by tools/generate_library_sfx.py",
            },
            "Freesound": {
                "license": "CC0 1.0",
                "license_url": "https://creativecommons.org/publicdomain/zero/1.0/",
                "attribution": "not required",
                "note": "HQ preview MP3 from the sound page (sfx/19_audit_missing only)",
            },
            "Internet Archive": {
                "license": "Public domain",
                "license_url": "http://creativecommons.org/licenses/publicdomain/",
                "attribution": "not required (item licenseurl=publicdomain)",
                "note": "Field recording by the item uploader (sfx/20_rework_2026 only)",
            },
        },
        "folders": {},
    }
    for r in records:
        manifest["folders"].setdefault(r["folder"], []).append({
            "file": r["file"],
            "title": r["title"],
            "kind": r["kind"],
            "source": r["source"],
            "source_id": r["source_id"],
            "license": r["license"],
            "page": r["page"],
            "url": r["url"],
            "duration_s": r.get("duration_s"),
            "channels": r.get("channels"),
            "sample_rate": r.get("sample_rate"),
            "bits": r.get("bits"),
            "bytes": r.get("bytes"),
            "status": r.get("status"),
        })
    for folder, items in manifest["folders"].items():
        manifest["counts"][folder] = len(items)
    path = SOUNDS / "manifest.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

    # compact spreadsheet-friendly index
    import csv
    with open(SOUNDS / "index.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["folder", "file", "title", "kind", "source", "source_id",
                    "duration_s", "bytes", "license", "page", "url"])
        for r in records:
            w.writerow([r["folder"], r["file"], r["title"], r["kind"], r["source"],
                        r["source_id"], r.get("duration_s") or "", r.get("bytes") or "",
                        r["license"], r["page"], r["url"]])
    return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true", help="print the plan and exit")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--no-generated", action="store_true", help="skip the synthesized bonus loops")
    args = ap.parse_args()

    records, errors = build_plan()
    if errors:
        print("Plan errors:")
        for e in errors:
            print("  -", e)
        return 2

    by_kind = {}
    for r in records:
        by_kind[r["kind"]] = by_kind.get(r["kind"], 0) + 1
    print(f"Plan: {len(records)} files  {by_kind}")
    print(f"Output: {SOUNDS}")
    if args.list:
        for r in records:
            print(f"  {r['folder']}/{r['file']}")
        return 0

    started = time.time()
    records = run_downloads(records, workers=args.workers)
    ok = [r for r in records if r.get("status") != "failed"]
    failed = [r for r in records if r.get("status") == "failed"]
    print(f"\nDone in {time.time()-started:.1f}s: {len(ok)} ok, {len(failed)} failed")

    if not args.no_generated:
        print("\nGenerating supplemental loops...")
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from generate_library_sfx import generate_all
        records.extend(generate_all())

    manifest = write_manifest(records)
    readme = SOUNDS / "README.md"
    readme.write_text(make_readme(records, by_kind), encoding="utf-8")
    print("Manifest:", manifest)
    print("README:  ", readme)
    if failed:
        print("\nFailed files:")
        for r in failed:
            print("  -", r["folder"] + "/" + r["file"], "|", r.get("error"))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
