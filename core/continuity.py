"""Shared constants / helpers that make two scenes cut together (match cuts, same props at the same size)."""

TAXI_SCALE = 1.55          # beijing taxi used in scene 1 and 2 (same size in both -> identical close-up)
DOOR_LOCAL = (-0.102, 0.088, 0.070)   # handle area of the rear-right door in the taxi's local frame (outside face)


def door_closeup(taxi_loc, scale=TAXI_SCALE, dist=0.052):
    """Camera + target (world) of the match-cut close-up: only red door panel and the handle fill the frame
    (no glass).  taxi_loc = world position of the taxi root (taxi faces -Y, rot 0)."""
    ox, oy, oz = taxi_loc
    lx, ly, lz = DOOR_LOCAL
    cam = (ox + (lx - dist) * scale, oy + ly * scale, oz + lz * scale)
    tgt = (ox + (lx + 0.012) * scale, oy + ly * scale, oz + lz * scale)
    return cam, tgt

# transition scene 2 -> 3: both scenes open/close looking up into the snowy sky
SKY_DIR = (0.12, 0.05, 1.0)   # view direction (not normalised): ~83 deg up
SKY_LENS = 26.0

# transition scene 4 -> 5: the camera pushes in on the red FRONT wall of the gondola cabin until the whole frame is red, and scene 5 opens on
# the very same frame.  Cabin-relative offsets (x = right, y = towards the front wall, z = up; the cabin faces +Y in both scenes).
# The lower front wall is 0.34 wide, 0.07 high, its outer face at y = 0.134: from 0.056 the lens (30 mm, 16:9) sees 0.07 x 0.04 of it.
CAB_CLOSE_CAM = (0.0, 0.19, 0.035)
CAB_CLOSE_TGT = (0.0, 0.134, 0.035)
CAB_CLOSE_LENS = 30.0
CAB_VEIL_RGB = (0.30, 0.025, 0.030)     # emissive red sheet in front of the lens (~ sRGB 151/43/42): both scenes end / start on exactly this colour
CAB_CLOSE_FSTOP = 11.0                 # (core.compat triples it: f/33 keeps the heroes and the glass frame sharp at 0.3 BU)
CAB_WIDE_CAM = (0.10, 0.62, 0.16)      # the framing scene 5 settles into
CAB_WIDE_TGT = (0.0, -0.07, 0.07)
CAB_CRUISE = 0.9 / 24.0                # cabin speed in both scenes (BU / frame)
CAB_CLIMB_H = 0.50                     # height of the cabin floor above the snow once it is under way (scene 5 starts at ~0.55)
