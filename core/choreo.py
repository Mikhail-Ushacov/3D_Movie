"""Tiny choreography helpers: an Actor remembers where a character stands and which way it faces,
so scenes can chain  idle -> walk -> turn -> idle  without bookkeeping."""
import math
from .compat import kf_obj, set_key_interp
from . import animation
from .animation import (animate_pigeon_walk, animate_capybara_walk, animate_pigeon_idle, animate_capybara_idle)


def _wrap_to(prev, new):
    while new - prev > math.pi:
        new -= 2 * math.pi
    while new - prev < -math.pi:
        new += 2 * math.pi
    return new


class Actor:
    def __init__(self, rig, kind, pos, yaw, ground):
        self.rig, self.kind, self.g = rig, kind, ground
        self.pos = (pos[0], pos[1], 0.0)
        self.yaw = yaw

    def _idle_fn(self):
        return animate_pigeon_idle if self.kind == "pigeon" else animate_capybara_idle

    def idle(self, f0, f1, yaw=None, turn_frames=14, **kw):
        if yaw is not None:
            yaw = _wrap_to(self.yaw, yaw)
            if abs(yaw - self.yaw) > 0.02 and f1 - f0 > turn_frames + 2:
                set_key_interp('BEZIER')
                z = self.g.z(self.pos[0], self.pos[1], default=0.0)
                kf_obj(self.rig, f0, loc=(self.pos[0], self.pos[1], z), rot=(0.0, 0.0, self.yaw))
                kf_obj(self.rig, f0 + turn_frames, loc=(self.pos[0], self.pos[1], z), rot=(0.0, 0.0, yaw))
                f0 = f0 + turn_frames + 1
            self.yaw = yaw
        self._idle_fn()(self.rig, f0, f1, self.pos, self.yaw, ground=self.g, **kw)

    def walk(self, f0, f1, pts, step_frames=2, **kw):
        fn = animate_pigeon_walk if self.kind == "pigeon" else animate_capybara_walk
        if animation.SMOOTH:
            kw.setdefault("start_yaw", self.yaw)
        last = fn(self.rig, f0, f1, [self.pos] + [(p[0], p[1], 0.0) for p in pts], ground=self.g, step_frames=step_frames, **kw)
        self.pos = (last[0], last[1], 0.0)
        self.yaw = last[3]
        return last

    def face(self, target_xy):
        import math as m
        return m.atan2(target_xy[0] - self.pos[0], -(target_xy[1] - self.pos[1]))
