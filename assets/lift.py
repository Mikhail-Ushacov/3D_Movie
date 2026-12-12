"""Endless cable loop (chairs / gondola cabins): one parameter d (distance along the loop) drives position AND heading,
so carriers always travel forward: up line facing uphill (yaw=pi), wheel arc, down line facing downhill (yaw=0)."""
import math
from mathutils import Vector


class CableLoop:
    def __init__(self, cable_fn, down_dx, n_samples=400):
        """cable_fn(s in [0,1]) -> Vector of the UP-line cable point (x, y, z).  Down line = same + (down_dx, 0, 0)."""
        self.fn, self.dx, self.R = cable_fn, down_dx, down_dx / 2.0
        self.n = n_samples
        self.cum = [0.0]
        for i in range(n_samples):
            self.cum.append(self.cum[-1] + (cable_fn((i + 1) / n_samples) - cable_fn(i / n_samples)).length)
        self.L = self.cum[-1]
        self.ARC = math.pi * self.R
        self.TOT = 2 * self.L + 2 * self.ARC

    def _s(self, dd):
        lo, hi = 0, self.n
        while hi - lo > 1:
            m = (lo + hi) // 2
            if self.cum[m] <= dd:
                lo = m
            else:
                hi = m
        seg = self.cum[hi] - self.cum[lo]
        return (lo + (dd - self.cum[lo]) / seg) / self.n

    def pose(self, d):
        d = d % self.TOT
        R = self.R
        if d < self.L:
            return self.fn(self._s(d)), math.pi, 'up'
        d -= self.L
        if d < self.ARC:
            th = d / R
            p = self.fn(1.0)
            return Vector((p.x + R * (1 - math.cos(th)), p.y + R * math.sin(th), p.z)), math.pi - th, 'arc'
        d -= self.ARC
        if d < self.L:
            p = self.fn(self._s(self.L - d))
            return Vector((p.x + self.dx, p.y, p.z)), 0.0, 'down'
        d -= self.L
        th = d / R
        p = self.fn(0.0)
        return Vector((p.x + self.dx - R * (1 - math.cos(th)), p.y - R * math.sin(th), p.z)), -th, 'arc'
