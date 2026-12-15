"""Plot music / ambience / sfx levels of every scene with camera cuts: render/audio/final/review/sceneNN.png"""
import os, sys, json
import numpy as np
import soundfile as sf
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
cues = json.load(open(os.path.join(ROOT, "render", "audio", "motion_cues.json"), encoding="utf-8"))
names = ["01_China_Street", "02_Onsen_Courtyard", "03_CableCar", "04_Sledding", "05_SkiDescent", "06_Market_Cafe"]
out = os.path.join(ROOT, "render", "audio", "final", "review")
os.makedirs(out, exist_ok=True)
for sc in range(1, 7):
    fig, ax = plt.subplots(figsize=(16, 4.2))
    for k, c in (("music", "#2a6fdb"), ("amb", "#2e9e5b"), ("sfx", "#e0662a")):
        x, sr = sf.read(os.path.join(os.path.dirname(out), "stems", f"scene{sc:02d}_{k}.wav"))
        m = x.mean(axis=1) if x.ndim > 1 else x
        blk = sr // 4
        r = np.sqrt((m[: len(m) // blk * blk].reshape(-1, blk) ** 2).mean(axis=1))
        ax.plot(np.arange(len(r)) / 4.0, 20 * np.log10(r + 1e-6), color=c, lw=1.0, label=k)
    for fr, nm in cues[names[sc - 1]]["markers"]:
        ax.axvline((fr - 1) / 24.0, color="#888", lw=0.5)
    ax.set_ylim(-70, -5); ax.set_xlim(0, len(r) / 4.0); ax.grid(alpha=0.2); ax.legend(loc="lower right")
    ax.set_title(f"scene {sc} {names[sc-1]}  (grey lines = camera cuts)"); ax.set_xlabel("seconds"); ax.set_ylabel("dBFS rms")
    fig.tight_layout(); fig.savefig(os.path.join(out, f"scene{sc:02d}.png"), dpi=70); plt.close(fig)
print("ok")
