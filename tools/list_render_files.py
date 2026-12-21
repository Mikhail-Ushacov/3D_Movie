"""Write sounds/RENDER_FILES.txt = every file the final mix really uses (read from render/audio/final/cue_log.json).
These files are tracked by git although sounds/music, sfx ... are ignored:   git add -f --pathspec-from-file=sounds/RENDER_FILES.txt
(paths in the file are relative to sounds/, so run:  git -C . add -f $(sed 's#^#sounds/#' sounds/RENDER_FILES.txt))"""
import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import mixlib as ml
log = json.load(open(os.path.join(ROOT, "render", "audio", "final", "cue_log.json")))
files = sorted({os.path.relpath(ml.resolve(spec), ml.SOUNDS).replace("\\", "/") for _, _, spec, _, _ in log})
open(os.path.join(ml.SOUNDS, "RENDER_FILES.txt"), "w", encoding="utf-8").write("\n".join(files) + "\n")
print(len(files), "files ->", os.path.join(ml.SOUNDS, "RENDER_FILES.txt"))
