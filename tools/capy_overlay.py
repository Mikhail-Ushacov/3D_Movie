"""Draw the side silhouette of the capybara model over the reference photos (pure python: numpy + matplotlib).
  py -3 tools/capy_overlay.py OUT.png [stand|loaf|sit ...]
Photos are looked up in $CAPY_REF_DIR (stand.png, loaf.png, sit.png); missing photos -> silhouette only."""
import os
import sys
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets"))
import capy_shape as cs                      # noqa: E402
import matplotlib                            # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt              # noqa: E402

# photo px = (ox + y / mmpp, oy - z / mmpp)  - measured on the reference photos
XFORM = {"stand": (900.0, 940.0, 0.10), "loaf": (125.0 + 68.7 / 0.095, 600.0 + 45.0 / 0.095, 0.095),
         "sit": (330.0, 712.0, 0.25)}


def side_mask(sh, h=0.5):
    ys = np.arange(-85, 85, h, dtype=np.float32)
    zs = np.arange(0, 115, h, dtype=np.float32)
    Y, Z = np.meshgrid(ys, zs, indexing="ij")
    inside = np.zeros(Y.shape, bool)
    for x in np.arange(-36, 36.1, 1.5, dtype=np.float32):
        p = np.stack([np.full(Y.size, x, np.float32), Y.ravel(), Z.ravel()], 1)
        inside |= (sh.d_all(p) < 0).reshape(Y.shape)
    return ys, zs, inside


out = sys.argv[1]
poses = sys.argv[2:] or ["stand"]
ref = os.environ.get("CAPY_REF_DIR", "")
fig, axs = plt.subplots(1, len(poses), figsize=(9 * len(poses), 7))
axs = np.atleast_1d(axs)
for ax, pose in zip(axs, poses):
    sh = cs.Shape(pose)
    ys, zs, m = side_mask(sh)
    ox, oy, k = XFORM.get(pose, (900, 940, 0.1))
    f = os.path.join(ref, pose + ".png")
    if os.path.exists(f):
        ax.imshow(plt.imread(f))
    Y, Z = np.meshgrid(ys, zs, indexing="ij")
    ax.contour(ox + Y / k, oy - Z / k, m.astype(float), levels=[0.5], colors="cyan", linewidths=2)
    for e in cs.eye_centres(sh.head):
        ax.plot(ox + e[1] / k, oy - e[2] / k, "c+", ms=14)
    ax.set_title(pose)
    if not os.path.exists(f):
        ax.set_aspect("equal")
        ax.invert_yaxis()
plt.tight_layout()
plt.savefig(out, dpi=int(os.environ.get("DPI", "55")))
