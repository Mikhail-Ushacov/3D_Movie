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
