"""Small solids written straight into a packed mesh's vertex bytes (28 bytes: position, normal, RGBA), for mesh_io.

Shapes collects one primitive's vertices and indices; add it to a mesh with prim(part, slot).
"""
import math, struct


class Shapes:
    def __init__(self):
        self.verts, self.idx = bytearray(), []

    def _v(self, p, n, col):
        self.verts.extend(struct.pack("<6f4B", *p, *n, *col))

    def quad(self, a, b, c, d, n, col):
        e1 = [b[i] - a[i] for i in range(3)]
        e2 = [c[i] - a[i] for i in range(3)]
        g = (e1[1] * e2[2] - e1[2] * e2[1], e1[2] * e2[0] - e1[0] * e2[2], e1[0] * e2[1] - e1[1] * e2[0])
        if g[0] * n[0] + g[1] * n[1] + g[2] * n[2] < 0:      # wound the way its normal faces
            a, b, c, d = a, d, c, b
        base = len(self.verts) // 28
        for p in (a, b, c, d):
            self._v(p, n, col)
        self.idx.extend([base, base + 1, base + 2, base, base + 2, base + 3])

    def box(self, h, at, rx, col):
        """A box of half extents h at `at`, turned rx degrees about x (the game's rot_deg [rx, 0, 0])."""
        c, s = math.cos(math.radians(rx)), math.sin(math.radians(rx))
        ax = ((1.0, 0.0, 0.0), (0.0, c, s), (0.0, -s, c))
        for k in range(3):
            n, u, v = ax[k], ax[(k + 1) % 3], ax[(k + 2) % 3]
            hn, hu, hv = h[k], h[(k + 1) % 3], h[(k + 2) % 3]
            for sg in (1, -1):
                cc = tuple(at[i] + n[i] * sg * hn for i in range(3))
                uu, vv, huu, hvv = (u, v, hu, hv) if sg > 0 else (v, u, hv, hu)
                p = lambda a, b: tuple(cc[i] + uu[i] * a * huu + vv[i] * b * hvv for i in range(3))
                self.quad(p(-1, -1), p(1, -1), p(1, 1), p(-1, 1), tuple(x * sg for x in n), col)

    def bar(self, a, b, half_w, half_t, col):
        """A box from point a to point b (in the y-z plane, same x) of half width half_w across x."""
        dy, dz = b[1] - a[1], b[2] - a[2]
        L = math.hypot(dy, dz)
        rx = math.degrees(math.atan2(-dy, dz))
        self.box((half_w, half_t, L / 2), (a[0], (a[1] + b[1]) / 2, (a[2] + b[2]) / 2), rx, col)

    def cyl_x(self, y, z, r, x0, x1, col, seg=16):
        """A capped cylinder along x from x0 to x1 about (y, z)."""
        ring = [(math.cos(2 * math.pi * i / seg), math.sin(2 * math.pi * i / seg)) for i in range(seg)]
        for i in range(seg):
            (c0, s0), (c1, s1) = ring[i], ring[(i + 1) % seg]
            p = lambda x, c, s: (x, y + r * c, z + r * s)
            n = (0.0, (c0 + c1) / 2, (s0 + s1) / 2)
            self.quad(p(x0, c0, s0), p(x0, c1, s1), p(x1, c1, s1), p(x1, c0, s0), n, col)
        for x, sg in ((x0, -1.0), (x1, 1.0)):
            for i in range(seg):
                (c0, s0), (c1, s1) = ring[i], ring[(i + 1) % seg]
                a, b = (x, y + r * c0, z + r * s0), (x, y + r * c1, z + r * s1)
                base = len(self.verts) // 28
                for q in ((x, y, z), a, b):
                    self._v(q, (sg, 0.0, 0.0), col)
                self.idx.extend([base, base + 1, base + 2] if sg > 0 else [base, base + 2, base + 1])

    def plate_x(self, poly, x0, x1, col):
        """A plate across x from x0 to x1 whose side is the convex polygon poly [(y, z), ...], counter-clockwise."""
        n = len(poly)
        cy = sum(p[0] for p in poly) / n
        cz = sum(p[1] for p in poly) / n
        for x, sg in ((x0, -1.0), (x1, 1.0)):
            for i in range(n):
                a, b = poly[i], poly[(i + 1) % n]
                base = len(self.verts) // 28
                for q in ((x, cy, cz), (x, a[0], a[1]), (x, b[0], b[1])):
                    self._v(q, (sg, 0.0, 0.0), col)
                self.idx.extend([base, base + 1, base + 2] if sg > 0 else [base, base + 2, base + 1])
        for i in range(n):
            a, b = poly[i], poly[(i + 1) % n]
            ny, nz = b[1] - a[1], -(b[0] - a[0])
            L = math.hypot(ny, nz) or 1.0
            self.quad((x0, a[0], a[1]), (x1, a[0], a[1]), (x1, b[0], b[1]), (x0, b[0], b[1]), (0.0, ny / L, nz / L), col)


def hull(points):
    """The convex hull of [(y, z)], counter-clockwise in (y, z)."""
    pts = sorted(set(points))
    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo, hi = [], []
    for p in pts:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], p) <= 0:
            lo.pop()
        lo.append(p)
    for p in reversed(pts):
        while len(hi) >= 2 and cross(hi[-2], hi[-1], p) <= 0:
            hi.pop()
        hi.append(p)
    return lo[:-1] + hi[:-1]


def round_hull(centres, r, seg=12):
    return hull([(y + r * math.cos(2 * math.pi * i / seg), z + r * math.sin(2 * math.pi * i / seg))
                 for y, z in centres for i in range(seg)])
