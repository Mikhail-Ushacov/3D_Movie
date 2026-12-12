"""Bookkeeping for partial rebuilds (update_scenes.py): file hashes + sound events stored in the .blend."""
import os
import json
import hashlib

SCENE_FILES = {
    "01_China_Street": "scenes/scene_01_city.py",
    "02_Onsen_Courtyard": "scenes/scene_02_onsen.py",
    "03_CableCar": "scenes/scene_03_cablecar.py",
    "04_Sledding": "scenes/scene_04_sledding.py",
    "05_SkiDescent": "scenes/scene_05_ski.py",
    "06_Market_Cafe": "scenes/scene_06_market_cafe.py",
}
AUDIO_FILES = ["core/audio.py", "core/sound_map.py"]
MASTER_FILES = ["scenes/master_movie.py"]
NOT_SHARED = set(AUDIO_FILES) | set(MASTER_FILES) | set(SCENE_FILES.values()) | {"core/wf_state.py"}


def _h(path):
    try:
        with open(path, "rb") as f:
            return hashlib.md5(f.read().replace(b"\r\n", b"\n")).hexdigest()
    except OSError:
        return ""


def compute(root):
    """-> {'shared': h, 'audio': h, 'master': h, '<scene>': h}"""
    out = {}
    shared = hashlib.md5()
    for sub in ("core", "assets"):
        d = os.path.join(root, sub)
        for fn in sorted(os.listdir(d)):
            rel = f"{sub}/{fn}"
            if fn.endswith(".py") and rel not in NOT_SHARED:
                shared.update((rel + _h(os.path.join(d, fn))).encode())
    out["shared"] = shared.hexdigest()
    out["audio"] = "".join(_h(os.path.join(root, p)) for p in AUDIO_FILES)
    out["master"] = "".join(_h(os.path.join(root, p)) for p in MASTER_FILES)
    for n, p in SCENE_FILES.items():
        out[n] = _h(os.path.join(root, p))
    return out


def store_events(scene, events):
    scene["wf_events"] = json.dumps([e for e in events if e["scene"] == scene.name])


def load_events(scene):
    try:
        return json.loads(scene.get("wf_events", "[]"))
    except Exception:
        return []


def record(master, root, keys=None):
    """remember the hashes of the files the .blend was built from (only `keys` if given)"""
    cur = compute(root)
    try:
        old = json.loads(master.get("wf_hashes", "{}"))
    except Exception:
        old = {}
    old.update({k: v for k, v in cur.items() if keys is None or k in keys})
    master["wf_hashes"] = json.dumps(old)


def stored(master):
    try:
        return json.loads(master.get("wf_hashes", "{}"))
    except Exception:
        return {}
