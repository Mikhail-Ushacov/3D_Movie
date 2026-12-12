"""Film timing.  Six scenes, ~13 minutes @ 24 fps.

Scene code writes "story frames"; every keyframe helper adds the scene offset (SCENE_INTRO) so
story frame 1 == scene frame INTRO+1.  Scenes that were rebuilt from scratch use INTRO = 0
(story frame == scene frame); scene 1 keeps its legacy story and an extended prologue.
Neighbouring scenes overlap by TRANSITION frames (cross-dissolve) in the master movie.
"""
FPS = 24
STORY_FRAMES = 960

SCENES_ORDER = [
    "01_China_Street",
    "02_Onsen_Courtyard",
    "03_CableCar",
    "04_Sledding",
    "05_SkiDescent",
    "06_Market_Cafe",
]

SCENE_SECONDS = {
    "01_China_Street": 90,
    "02_Onsen_Courtyard": 150,
    "03_CableCar": 100,
    "04_Sledding": 120,
    "05_SkiDescent": 250,
    "06_Market_Cafe": 90,
}
SCENE_FRAMES = {k: v * FPS for k, v in SCENE_SECONDS.items()}
SCENE_FRAMES["06_Market_Cafe"] = 1990      # the film ends on frame 1990 of scene 6 (no fly-away shot)
# frames added in FRONT of story frame 1 (story frames <= 0 are the prologue)
SCENE_INTRO = {
    "01_China_Street": 1152,
    "02_Onsen_Courtyard": 0,
    "03_CableCar": 0,
    "04_Sledding": 0,
    "05_SkiDescent": 0,
    "06_Market_Cafe": 0,
}
# overlap (frames) between scene i and scene i+1 in the master sequencer
TRANSITION = {
    "01_China_Street": 30,
    "02_Onsen_Courtyard": 36,
    "03_CableCar": 36,
    "04_Sledding": 30,
    "05_SkiDescent": 0,          # scene 5 -> 6 is a dip to black (TRANSITION_KIND), not an overlap
    "06_Market_Cafe": 0,
}
# dip to black between scenes: name -> (kind, frames fading out at the end of that scene, frames fading in at the start of the next)
TRANSITION_KIND = {"05_SkiDescent": ("black", 20, 20)}
TOTAL_FRAMES = sum(SCENE_FRAMES.values()) - sum(TRANSITION.values())

_offset = 0
_name = ""
_total = STORY_FRAMES


def begin_scene(name):
    """Activate time offset for a scene.  Returns (offset, total_frames)."""
    global _offset, _total, _name
    _offset = SCENE_INTRO[name]
    _total = SCENE_FRAMES[name]
    _name = name
    return _offset, _total


def offset():
    return _offset


def total():
    return _total


def T(f):
    """story frame -> scene frame (int)."""
    return int(round(f)) + _offset


def story_end():
    """last story frame of the scene (outro end)."""
    return _total - _offset


def master_start(name):
    s = 1
    for n in SCENES_ORDER:
        if n == name:
            return s
        s += SCENE_FRAMES[n] - TRANSITION[n]
    raise KeyError(name)


def scene_name():
    return _name


# ---- sound-event registry (scenes report WHEN things happen; audio is placed from it) ----
EVENTS = []


def reset_events():
    EVENTS.clear()


def add_event(kind, story_frame, dur=None, **kw):
    """Register a sound event at a story frame of the active scene.  Master-timeline frame
    is computed here so audio always lines up with the picture."""
    f = int(round(story_frame)) + _offset
    ev = {"kind": kind, "scene": _name, "frame": master_start(_name) - 1 + f, "dur": dur}
    ev.update(kw)
    EVENTS.append(ev)
