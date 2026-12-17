r"""Build the Big Dig slipform paver mod (mods\bigdig_paver) from scratch: no outside model.

A 4-track highway slipform paver in the style of a GOMACO GHP-2800 / Wirtgen SP 64, CAT yellow to match the Big Dig
fleet, laying a 7.3 m wide concrete slab through the mod loader's extended Luau (terrain.dig / terrain.fill with
the site's concrete material). Everything here is made by this script:

  bigdig_paver.glb        the model, built from boxes and cylinders below, packed by the official mod_build.py
  bigdig_paver.mesh       ... into this
  bigdig_slipform.toml    the item: bodies, slider-hung mould, tracks, engine, drive, controls, voices
  bigdig_paver_rig.toml   belt shoes on a loop that runs round all four track pods (hidden through the legs and
                          the side beams), idlers and rollers
  bigdig_paver_step.luau  the paving: strike-off ahead of the mould, concrete laid behind it, grade lock
  bigdig_paver_render.luau  the spreader augers turning
  bigdig_paver.walk.toml  the walk surface, fitted by the official mod_walk.py
  mod.toml + the example dozer's sounds (the game's own, from the modding zip)

Frames: the item's own, +x left, +y up, +z forward; the model is built in it ([model] axes left/up/forward, no
offset). The ground under the tracks is y = G.

Run:  python tools\build_paver.py
"""
import json, math, os, re, shutil, struct, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "mods", "bigdig_paver")
ZIP = os.path.join(ROOT, "reference", "dirt_town_mods_zip_new")
DOZER = os.path.join(ZIP, "examples", "crawler_dozer")
LOADER_TOOLS = os.path.join(ROOT, "reference", "DirtTownModLoader", "tools")

MOD_ID = "bigdig_paver"
ITEM = "bigdig_slipform"
VERSION = 15
MESH = "bigdig_paver"

# ---------------------------------------------------------------------------------------------------------------
# Dimensions (metres)
G = -1.60                  # ground under the tracks
XT = 4.30                  # track pods' centre line, left; right mirrored
ZF, ZR = 2.70, -2.70       # front and rear pods' centres
A = 0.62                   # half the idler spacing in a pod
RP = 0.36                  # the shoe loop's radius round an idler (path line: the shoes' grouser base)
HUB = G + 0.04 + RP        # idler hubs: path bottom 4 cm (the grousers) over the ground
TOP = HUB + RP             # path's top run
TW = 0.45                  # half the track width (0.9 m pads)
PITCH = 0.19               # shoe pitch
BEAM_Y1, BEAM_Y2 = 0.20, 0.32   # the two hidden runs through the side beam
LEG_DZ = 0.12              # the two hidden runs down each leg, either side of its centre
HALF_W = 3.65              # half the paving width (7.3 m)
SLAB = 0.30                # default slab thickness: the mould's bottom this far over the track ground at rest
MOULD_B = G + SLAB         # the mould's bottom at rest
MOULD_O = (0.0, -0.90, 0.35)   # the mould body's origin and the slider's anchor
Z_LAY = -0.25              # where the slab is laid: the pan's trailing edge
Z_CUT = 2.05               # where the ground is struck off to the slab's base: the spreader plow

YELLOW = (1.0, 0.804, 0.067)
WHITE = (1.0, 1.0, 1.0)
DARK = (0.10, 0.10, 0.11)
STEEL = (0.55, 0.56, 0.58)
CHROME = (0.80, 0.81, 0.83)
RUBBER = (0.07, 0.07, 0.07)
GLASS = (0.25, 0.32, 0.36)
LAMP = (1.0, 0.97, 0.88)
RED = (0.75, 0.08, 0.06)


# ---------------------------------------------------------------------------------------------------------------
# Geometry
def sub(a, b): return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def add(a, b): return (a[0] + b[0], a[1] + b[1], a[2] + b[2])
def mul(a, s): return (a[0] * s, a[1] * s, a[2] * s)
def dot(a, b): return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
def cross(a, b): return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
def norm(a):
    l = math.sqrt(dot(a, a))
    return (a[0] / l, a[1] / l, a[2] / l)


class Part:
    """A model node: its world origin, its parent, and per material slot its triangles in world coordinates."""
    def __init__(self, name, origin=(0.0, 0.0, 0.0), parent=None):
        assert len(name) <= 31, name
        self.name, self.origin, self.parent, self.prims, self.children = name, origin, parent, {}, []
        if parent:
            parent.children.append(self)

    def prim(self, mat):
        return self.prims.setdefault(mat, ([], [], [], []))   # positions, normals, colours, indices

    def quad(self, mat, col, a, b, c, d, n):
        pos, nrm, cols, idx = self.prim(mat)
        i = len(pos)
        for p in (a, b, c, d):
            pos.append(sub(p, self.origin)); nrm.append(n); cols.append(col)
        idx += [i, i + 1, i + 2, i, i + 2, i + 3]

    def box(self, mat, col, c, h, axes=None):
        """A box centred at c, half extents h along its axes (columns ux, uy, uz; the item's by default)."""
        ux, uy, uz = axes or ((1, 0, 0), (0, 1, 0), (0, 0, 1))
        ax = (ux, uy, uz)
        for k in range(3):
            n = ax[k]
            u, v = ax[(k + 1) % 3], ax[(k + 2) % 3]
            hu, hv, hn = h[(k + 1) % 3], h[(k + 2) % 3], h[k]
            for s in (1, -1):
                nn = mul(n, s)
                cc = add(c, mul(n, s * hn))
                uu, vv = (u, v) if s > 0 else (v, u)
                huu, hvv = (hu, hv) if s > 0 else (hv, hu)
                p = lambda a, b: add(cc, add(mul(uu, a * huu), mul(vv, b * hvv)))
                self.quad(mat, col, p(-1, -1), p(1, -1), p(1, 1), p(-1, 1), nn)

    def span(self, mat, col, lo, hi):
        """An axis-aligned box from corner lo to corner hi."""
        c = tuple((a + b) / 2 for a, b in zip(lo, hi))
        h = tuple(abs(b - a) / 2 for a, b in zip(lo, hi))
        self.box(mat, col, c, h)

    def cyl(self, mat, col, p0, p1, r, seg=16, caps=True):
        w = norm(sub(p1, p0))
        e1 = norm(cross(w, (0, 1, 0) if abs(w[1]) < 0.9 else (1, 0, 0)))
        e2 = cross(w, e1)
        d = [add(mul(e1, math.cos(2 * math.pi * i / seg)), mul(e2, math.sin(2 * math.pi * i / seg))) for i in range(seg)]
        pos, nrm, cols, idx = self.prim(mat)
        base = len(pos)
        for i in range(seg):
            for p in (p0, p1):
                pos.append(sub(add(p, mul(d[i], r)), self.origin)); nrm.append(d[i]); cols.append(col)
        for i in range(seg):
            j = (i + 1) % seg
            a0, b0, a1, b1 = base + 2 * i, base + 2 * i + 1, base + 2 * j, base + 2 * j + 1
            idx += [a0, a1, b1, a0, b1, b0]
        if caps:
            for p, s in ((p1, 1), (p0, -1)):
                n = mul(w, s)
                c0 = len(pos)
                pos.append(sub(p, self.origin)); nrm.append(n); cols.append(col)
                for i in range(seg):
                    pos.append(sub(add(p, mul(d[i], r)), self.origin)); nrm.append(n); cols.append(col)
                for i in range(seg):
                    j = (i + 1) % seg
                    idx += [c0, c0 + 1 + i, c0 + 1 + j] if s > 0 else [c0, c0 + 1 + j, c0 + 1 + i]


def all_parts(roots):
    out = []
    def visit(p):
        out.append(p)
        for c in p.children:
            visit(c)
    for r in roots:
        visit(r)
    return out


def write_glb(path, roots):
    parts = all_parts(roots)
    index = {id(p): i for i, p in enumerate(parts)}
    blob = bytearray()
    views, accessors, meshes, materials, mat_index = [], [], [], [], {}

    def view(data, target):
        while len(blob) % 4:
            blob.append(0)
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(data), "target": target})
        blob.extend(data)
        return len(views) - 1

    def acc(data, comp, count, typ, extra=None):
        a = {"bufferView": view(data, 34963 if typ == "SCALAR" else 34962), "componentType": comp, "count": count, "type": typ}
        a.update(extra or {})
        accessors.append(a)
        return len(accessors) - 1

    nodes = []
    for p in parts:
        node = {"name": p.name}
        po = p.parent.origin if p.parent else (0.0, 0.0, 0.0)
        t = sub(p.origin, po)
        if any(abs(v) > 1e-9 for v in t):
            node["translation"] = list(t)
        if p.children:
            node["children"] = [index[id(c)] for c in p.children]
        if p.prims:
            prims = []
            for mat, (pos, nrm, cols, idx) in sorted(p.prims.items()):
                if mat not in mat_index:
                    mat_index[mat] = len(materials)
                    materials.append({"name": mat})
                lo = [min(v[k] for v in pos) for k in range(3)]
                hi = [max(v[k] for v in pos) for k in range(3)]
                prims.append({
                    "attributes": {
                        "POSITION": acc(b"".join(struct.pack("<3f", *v) for v in pos), 5126, len(pos), "VEC3", {"min": lo, "max": hi}),
                        "NORMAL": acc(b"".join(struct.pack("<3f", *v) for v in nrm), 5126, len(nrm), "VEC3"),
                        "COLOR_0": acc(b"".join(struct.pack("<4f", c[0], c[1], c[2], 1.0) for c in cols), 5126, len(cols), "VEC4"),
                    },
                    "indices": acc(struct.pack("<%dI" % len(idx), *idx), 5125, len(idx), "SCALAR"),
                    "material": mat_index[mat],
                    "mode": 4,
                })
            meshes.append({"name": p.name, "primitives": prims})
            node["mesh"] = len(meshes) - 1
        nodes.append(node)
    doc = {
        "asset": {"version": "2.0", "generator": "build_paver.py"},
        "scene": 0,
        "scenes": [{"nodes": [index[id(r)] for r in roots]}],
        "nodes": nodes, "meshes": meshes, "materials": materials,
        "accessors": accessors, "bufferViews": views, "buffers": [{"byteLength": len(blob)}],
    }
    js = json.dumps(doc, separators=(",", ":")).encode()
    while len(js) % 4:
        js += b" "
    while len(blob) % 4:
        blob.append(0)
    total = 12 + 8 + len(js) + 8 + len(blob)
    with open(path, "wb") as f:
        f.write(struct.pack("<4sII", b"glTF", 2, total))
        f.write(struct.pack("<I4s", len(js), b"JSON")); f.write(js)
        f.write(struct.pack("<I4s", len(blob), b"BIN\0")); f.write(blob)
    return sum(len(i) // 3 for p in parts for (_, _, _, i) in p.prims.values()), len(parts)


# ---------------------------------------------------------------------------------------------------------------
# The shoe loop (side view: forward z, up y), run forward along the bottom as the game's dozer's is
def arc(cz, cy, r, a0, a1, n=12):
    return [(cz + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)), cy + r * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


def loop_points():
    pts = []
    def run(seq):
        for p in seq:
            if not pts or math.dist(pts[-1], p) > 1e-6:
                pts.append(p)
    run([(ZR - A, HUB - RP), (ZR + A, HUB - RP)])                 # rear pod's bottom, forward
    run(arc(ZR + A, HUB, RP, -90, 90))                            # up round its front idler
    run([(ZR + LEG_DZ, TOP), (ZR + LEG_DZ, BEAM_Y1)])             # back along its top, up the rear leg
    run([(ZF - LEG_DZ, BEAM_Y1), (ZF - LEG_DZ, TOP)])             # forward through the side beam, down the front leg
    run([(ZF - A, TOP)])                                          # back along the front pod's top
    run(arc(ZF - A, HUB, RP, 90, 270))                            # down round its rear idler
    run([(ZF + A, HUB - RP)])                                     # its bottom, forward
    run(arc(ZF + A, HUB, RP, -90, 90))                            # up round its front idler
    run([(ZF + LEG_DZ, TOP), (ZF + LEG_DZ, BEAM_Y2)])             # back along its top, up the front leg
    run([(ZR - LEG_DZ, BEAM_Y2), (ZR - LEG_DZ, TOP)])             # back through the side beam, down the rear leg
    run(arc(ZR - A, HUB, RP, 90, 270)[0:0] + [(ZR - A, TOP)])     # back along the rear pod's top
    run(arc(ZR - A, HUB, RP, 90, 270)[1:-1])                      # down round its rear idler, closing on the start
    return pts


def loop_at(pts, s):
    segs = [(pts[i], pts[(i + 1) % len(pts)]) for i in range(len(pts))]
    for a, b in segs:
        l = math.dist(a, b)
        if s <= l:
            t = s / l
            return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
        s -= l
    return pts[0]


POD_LOOP = 4 * A + 2 * math.pi * RP     # one pod's shoe loop, metres round


def pod_loop_at(zc, s):
    """A point s metres round a pod's shoe loop (bottom forward, up the front, top back, down the rear) and the
    loop's direction there, both as (y, z)."""
    s %= POD_LOOP
    half = math.pi * RP
    for kind in range(4):
        l = 2 * A if kind % 2 == 0 else half
        if s <= l or kind == 3:
            if kind == 0:
                return (HUB - RP, zc - A + s), (0.0, 1.0)
            if kind == 2:
                return (TOP, zc + A - s), (0.0, -1.0)
            th = s / RP + (-math.pi / 2 if kind == 1 else math.pi / 2)
            cz = zc + A if kind == 1 else zc - A
            return (HUB + RP * math.sin(th), cz + RP * math.cos(th)), (math.cos(th), -math.sin(th))
        s -= l


# ---------------------------------------------------------------------------------------------------------------
# The model
def build_model():
    frame = Part("frame")
    mould = Part("mould", MOULD_O)
    roots = [frame, mould]
    P, T, S, D, R, GL, L = "paint", "trim", "steel", "dark", "rubber", "glass", "lamp"

    # --- tractor frame: side beams along each track line, front and rear cross members, centre box
    for sx in (1, -1):
        x = sx * XT
        frame.span(P, WHITE, (x - 0.30, 0.05, ZR - 0.30), (x + 0.30, 0.50, ZF + 0.30))
        # legs: an outer yellow column over a telescoping steel inner tube, down to the pod
        for zc in (ZF, ZR):
            frame.span(P, WHITE, (x - 0.31, -0.35, zc - 0.28), (x + 0.31, 0.05, zc + 0.28))
            frame.span(S, CHROME, (x - 0.27, TOP - 0.06, zc - 0.25), (x + 0.27, -0.35, zc + 0.25))
            frame.span(D, DARK, (x - 0.33, -0.40, zc - 0.30), (x + 0.33, -0.33, zc + 0.30))   # the collar
    for zc, zl in ((2.25, 0.25), (-2.25, 0.25)):
        frame.span(P, WHITE, (-XT + 0.30, 0.05, zc - zl), (XT - 0.30, 0.60, zc + zl))
    frame.span(P, WHITE, (-1.40, 0.00, -2.00), (1.40, 0.60, 2.00))
    frame.span(D, DARK, (-XT + 0.30, -0.02, -2.00), (XT - 0.30, 0.05, 2.00))             # the deck plate under it all

    # --- power unit: engine hood, grille, stack, air cleaner, radiator
    frame.span(P, WHITE, (-1.20, 0.60, -2.40), (1.20, 1.85, 0.30))
    frame.span(P, WHITE, (-1.05, 1.85, -2.25), (1.05, 2.00, 0.15))
    frame.span(D, DARK, (-1.00, 0.75, -2.43), (1.00, 1.75, -2.40))                      # rear grille
    for i in range(9):
        y = 0.82 + i * 0.105
        frame.span(S, STEEL, (-0.98, y, -2.46), (0.98, y + 0.03, -2.42))
    for sx in (1, -1):                                                                  # side louvres
        for i in range(6):
            z = -2.0 + i * 0.28
            frame.span(D, DARK, (sx * 1.20 - 0.02, 1.05, z), (sx * 1.20 + 0.02, 1.60, z + 0.16))
    frame.cyl(S, STEEL, (0.60, 2.00, -0.70), (0.60, 2.75, -0.70), 0.085)               # exhaust stack
    frame.cyl(D, DARK, (0.60, 2.75, -0.70), (0.60, 2.82, -0.70), 0.095)
    frame.cyl(D, DARK, (-0.55, 2.00, -0.40), (-0.55, 2.45, -0.40), 0.20)               # air cleaner
    frame.cyl(S, STEEL, (-0.55, 2.45, -0.40), (-0.55, 2.52, -0.40), 0.12)
    # hydraulic tank and fuel tank on the right
    frame.span(P, WHITE, (-3.70, 0.60, -2.10), (-1.70, 1.40, -0.40))
    frame.cyl(D, DARK, (-2.20, 1.40, -1.20), (-2.20, 1.50, -1.20), 0.09)
    frame.span(P, WHITE, (-3.70, 0.60, 0.20), (-1.90, 1.10, 1.80))
    frame.cyl(D, DARK, (-2.60, 1.10, 1.00), (-2.60, 1.18, 1.00), 0.08)
    # hose reels / valve bank on the frame's front
    frame.span(D, DARK, (-1.20, 0.60, 1.50), (1.20, 1.10, 2.10))
    for i in range(8):
        frame.cyl(S, CHROME, (-1.05 + i * 0.30, 0.85, 2.10), (-1.05 + i * 0.30, 0.85, 2.22), 0.04, 8)

    # --- operator deck on the left front: plate, rails, console, seat, canopy
    DECK_Y = 0.66
    frame.span(D, DARK, (1.40, 0.60, -0.40), (3.95, DECK_Y, 2.60))
    for (x0, z0, x1, z1) in ((1.45, 2.55, 3.90, 2.55), (3.90, -0.35, 3.90, 2.55), (1.45, -0.35, 1.45, 0.50)):
        for y in (DECK_Y + 0.50, DECK_Y + 1.00):
            frame.cyl(P, WHITE, (x0, y, z0), (x1, y, z1), 0.025, 8)
    for (x, z) in ((1.45, 2.55), (2.70, 2.55), (3.90, 2.55), (3.90, 1.10), (3.90, -0.35), (1.45, -0.35), (1.45, 0.50)):
        frame.cyl(P, WHITE, (x, DECK_Y, z), (x, DECK_Y + 1.00, z), 0.03, 8)
    # console: a pedestal and a sloped desk with its screen and switches
    DESK_DROP = 0.25                   # v11: 25 cm lower, under the driver's line of sight
    frame.span(P, WHITE, (2.20, DECK_Y, 1.75), (3.10, DECK_Y + 0.95 - DESK_DROP, 2.15))     # v13: machine yellow
    # the desk slopes up away from the seat, its face toward the driver
    dn, dup, dright = norm((0, 0.8, -0.6)), norm((0, 0.6, 0.8)), (-1.0, 0.0, 0.0)
    dc = (2.65, DECK_Y + 1.05 - DESK_DROP, 1.88)
    frame.box(P, WHITE, dc, (0.50, 0.03, 0.28), ((1, 0, 0), dn, dup))
    screen = Part("gauge_screen", add(dc, mul(dn, 0.04)), frame)       # self-lit: a display glow
    screen.box("paint:screen", WHITE, add(dc, mul(dn, 0.04)), (0.22, 0.012, 0.13), ((1, 0, 0), dn, dup))
    # four dials beside the screen. Face, ticks and dot are one self-lit part per dial, the needle another the render
    # script turns about the face's normal, clockwise from 7:30 to 4:30 as the driver sees it.
    gauge_dot = {"rpm": (1.0, 0.45, 0.05), "speed": WHITE, "load": YELLOW, "mould": (0.15, 0.8, 0.25)}
    for gname, gx, gu in (("rpm", 2.29, 0.09), ("speed", 2.29, -0.09), ("load", 3.01, 0.09), ("mould", 3.01, -0.09)):
        gc = add(add(dc, mul(dup, gu)), (gx - dc[0], 0.0, 0.0))
        face = add(gc, mul(dn, 0.03))
        frame.cyl(S, STEEL, add(face, mul(dn, 0.002)), add(face, mul(dn, 0.010)), 0.072, 20, caps=False)
        dial = Part("gauge_face_" + gname, face, frame)
        dial.cyl("paint:dial", WHITE, face, add(face, mul(dn, 0.012)), 0.065, 20)     # white face (named paint: true colour)
        top = add(face, mul(dn, 0.013))
        for k in range(7):
            ph = math.radians(225 + 45 * k)
            dr = add(mul(dup, math.cos(ph)), mul(dright, math.sin(ph)))
            dial.box(D, DARK, add(top, mul(dr, 0.050)), (0.012, 0.003, 0.001), (dr, cross(dn, dr), dn))
        dial.box("paint:dot_" + gname, WHITE, add(top, mul(dup, -0.035)), (0.009, 0.009, 0.001), (dright, dup, cross(dright, dup)))
        hub = add(face, mul(dn, 0.016))
        needle = Part("gauge_" + gname, hub, frame)
        Part(needle.name + "_axis", add(hub, dn), needle)
        zero = norm(add(mul(dright, -0.7071), mul(dup, -0.7071)))
        needle.box("paint:needle", WHITE, add(hub, mul(zero, 0.024)), (0.034, 0.0045, 0.0015), (zero, cross(dn, zero), dn))
        needle.cyl(D, DARK, add(hub, mul(dn, -0.002)), add(hub, mul(dn, 0.003)), 0.009, 10)
    for i in range(6):     # a row of switches along the desk's near edge, under the screen
        sw = add(add(dc, mul(dup, -0.22)), (2.425 + i * 0.09 - dc[0], 0.0, 0.0))
        frame.cyl("paint:switch_red" if i == 0 else "paint:switch", WHITE, add(sw, mul(dn, 0.03)), add(sw, mul(dn, 0.055)), 0.022, 8)
    # seat
    frame.span(D, DARK, (2.40, DECK_Y, 0.95), (2.90, DECK_Y + 0.42, 1.35))
    frame.span(R, RUBBER, (2.35, DECK_Y + 0.42, 0.90), (2.95, DECK_Y + 0.55, 1.40))
    frame.box(R, RUBBER, (2.65, DECK_Y + 0.90, 0.92), (0.30, 0.38, 0.06), ((1, 0, 0), norm((0, 1, -0.15)), norm((0, 0.15, 1))))
    # canopy on four posts
    for (x, z) in ((1.55, -0.25), (3.85, -0.25), (1.55, 2.45), (3.85, 2.45)):
        frame.span(P, WHITE, (x - 0.05, DECK_Y, z - 0.05), (x + 0.05, 3.00, z + 0.05))
    # the roof: a frame round a big opening, so the sun reaches the deck
    WX0, WX1, WZ0, WZ1 = 1.80, 3.60, 0.05, 2.20
    for lo, hi in (((1.45, 3.00, -0.35), (3.95, 3.10, WZ0)), ((1.45, 3.00, WZ1), (3.95, 3.10, 2.55)),
                   ((1.45, 3.00, WZ0), (WX0, 3.10, WZ1)), ((WX1, 3.00, WZ0), (3.95, 3.10, WZ1))):
        frame.span(P, WHITE, lo, hi)
    for lo, hi in (((1.50, 2.96, -0.30), (3.90, 3.00, WZ0)), ((1.50, 2.96, WZ1), (3.90, 3.00, 2.50)),
                   ((1.50, 2.96, WZ0), (WX0, 3.00, WZ1)), ((WX1, 2.96, WZ0), (3.90, 3.00, WZ1))):
        frame.span(D, DARK, lo, hi)
    # v13: left open (a sunroof): glass still throws the sun's shadow on the deck
    # beacon and work lights on the canopy
    frame.cyl("beacon", (1.0, 0.55, 0.05), (2.70, 3.10, -0.15), (2.70, 3.28, -0.15), 0.09, 12)
    for (x, z, dz) in ((1.60, 2.55, 1), (3.80, 2.55, 1), (1.60, -0.35, -1), (3.80, -0.35, -1)):
        frame.span(D, DARK, (x - 0.12, 2.86, z - 0.04 * dz - 0.04), (x + 0.12, 2.98, z + 0.04 * dz + 0.04))
        frame.span(L, LAMP, (x - 0.10, 2.88, z + 0.08 * dz - 0.01), (x + 0.10, 2.96, z + 0.08 * dz + 0.01))
    # ladder up the left rear, from the ground beside the pod to the deck
    for sx in (3.55, 3.95):
        frame.span(P, WHITE, (sx - 0.03, G + 0.25, -0.62), (sx + 0.03, DECK_Y, -0.56))
    for i in range(5):
        y = G + 0.45 + i * 0.36
        frame.span(S, STEEL, (3.55, y, -0.64), (3.95, y + 0.04, -0.54))

    # --- clevises at the four tow points: a U bow round a pin, as on the Big Dig machines' frames
    def clevis(x, z, dz):
        y = 0.32
        frame.span(P, WHITE, (x - 0.16, y - 0.12, z), (x + 0.16, y + 0.12, z + 0.08 * dz))     # the lug plate
        for i in range(8):
            a0, a1 = math.pi * i / 8, math.pi * (i + 1) / 8
            p0 = (x + 0.10 * math.cos(a0), y - 0.02, z + dz * (0.08 + 0.12 * math.sin(a0)))
            p1 = (x + 0.10 * math.cos(a1), y - 0.02, z + dz * (0.08 + 0.12 * math.sin(a1)))
            frame.cyl(T, WHITE, p0, p1, 0.022, 8)
        frame.cyl(S, CHROME, (x - 0.13, y - 0.02, z + dz * 0.09), (x + 0.13, y - 0.02, z + dz * 0.09), 0.025, 8)
    tow = []
    for z, dz in ((2.50, 1), (-2.50, -1)):
        for x in (2.20, -2.20):
            clevis(x, z, dz)
            tow.append((x, 0.30, z + dz * 0.18))

    # --- lamps' glass at the frame's corners
    for x in (1.30, -1.30):
        frame.span(L, LAMP, (x - 0.12, 0.30, 2.50), (x + 0.12, 0.45, 2.53))
        frame.span("lamp", RED, (x - 0.12, 0.30, -2.53), (x + 0.12, 0.45, -2.50))

    # --- the four track pods, each its own part turned by the render script about its leg (pod_xx_axis above it):
    #     side plates, top cover, idlers, rollers and the shoes all round it, fixed to the pod so it swings whole
    pods, idlers, track_shoes = [], [], []
    for zc, fr in ((ZF, "f"), (ZR, "r")):
        for sx, lr in ((1, "l"), (-1, "r")):
            x = sx * XT
            pod = Part("pod_%s%s" % (fr, lr), (x, HUB, zc), frame)
            Part(pod.name + "_axis", (x, HUB + 1.0, zc), pod)
            pod.span(D, DARK, (x - TW + 0.06, HUB - 0.20, zc - A), (x + TW - 0.06, HUB + 0.22, zc + A))
            pod.span(P, WHITE, (x - TW + 0.04, HUB - 0.05, zc - A - 0.05), (x + TW - 0.04, HUB + 0.18, zc + A + 0.05))
            pod.span(P, WHITE, (x - 0.30, HUB + 0.18, zc - 0.30), (x + 0.30, TOP - 0.06, zc + 0.30))   # the turntable
            # idlers: their own parts, spun by the render script with the belt (bolts on the faces show the turn)
            for k, z in enumerate((zc - A, zc + A)):
                idl = Part("pi_%s%s_%d" % (fr, lr, k), (x, HUB, z), pod)
                Part(idl.name + "_axis", (x + 1.0, HUB, z), idl)
                idl.cyl(S, STEEL, (x - TW + 0.08, HUB, z), (x + TW - 0.08, HUB, z), RP - 0.06, 20)
                idl.cyl(D, DARK, (x - TW + 0.06, HUB, z), (x + TW - 0.06, HUB, z), 0.10, 10)
                for b in range(6):
                    a = math.radians(60 * b)
                    for fx in (x - TW + 0.065, x + TW - 0.065):
                        idl.box(D, DARK, (fx, HUB + 0.19 * math.sin(a), z + 0.19 * math.cos(a)), (0.02, 0.03, 0.03))
                idlers.append((idl.name, 1 if lr == "l" else 2))
            for dz in (-0.30, 0.0, 0.30):
                ry = HUB - RP + 0.06 + 0.10
                pod.cyl(S, STEEL, (x - TW + 0.10, ry, zc + dz), (x + TW - 0.10, ry, zc + dz), 0.10, 12)
            # shoes: each its own part, turned by the render script from its place toward the next shoe's along
            # the belt (the way they move going forward) about the centre of that move, so all of them together
            # creep round one pitch and start again; going round an idler the centre is the idler's hub
            n = int(round(POD_LOOP / PITCH))
            pitch = POD_LOOP / n
            poses = [pod_loop_at(zc, i * pitch) for i in range(n)]
            for i in range(n):
                (p0, t0), (p1, t1) = poses[i], poses[i - 1]            # (y, z) points and tangents
                d = math.atan2(t1[1], t1[0]) - math.atan2(t0[1], t0[0])
                d = (d + math.pi) % (2 * math.pi) - math.pi
                if abs(d) < 1e-4:                                      # a straight run: a far centre on the inside
                    ty, tz = p1[0] - p0[0], p1[1] - p0[1]
                    d = math.hypot(ty, tz) / 15.0
                    cy, cz = p0[0] - tz / d, p0[1] + ty / d
                else:
                    c, s = math.cos(d), math.sin(d)
                    ry = p1[0] - (c * p0[0] - s * p0[1]); rz = p1[1] - (s * p0[0] + c * p0[1])
                    k = 1.0 / (2 - 2 * c)
                    cy, cz = k * ((1 - c) * ry - s * rz), k * (s * ry + (1 - c) * rz)
                sh = Part("ps_%s%s_%02d" % (fr, lr, i), (x, cy, cz), pod)
                Part(sh.name + "_axis", (x + 1.0, cy, cz), sh)
                y0, z0 = p0
                t = (0.0, t0[0], t0[1])
                inward = (0.0, t[2], -t[1])
                axes = ((1, 0, 0), inward, t)
                sh.box(D, DARK, add((x, y0, z0), mul(inward, 0.03)), (TW, 0.03, 0.085), axes)
                sh.box(D, DARK, add((x, y0, z0), mul(inward, -0.02)), (TW, 0.02, 0.02), axes)
                track_shoes.append((sh.name, 1 if lr == "l" else 2, math.degrees(d)))
            pods.append(pod.name)
    # The game draws plain belts of its own under a tracked machine unless the rig draws shoes: one tiny shoe a
    # side runs round a tiny loop hidden inside each side beam.
    shoes = []
    for side, sx in ((1, 1), (-1, -1)):
        sh = Part("shoe_%s" % ("l" if side > 0 else "r"), (sx * XT, 0.25, 0.0), frame)
        sh.span(D, DARK, (sx * XT - 0.02, 0.24, -0.02), (sx * XT + 0.02, 0.26, 0.02))
        shoes.append((sh.name, side, 0.0))

    # --- the paving kit, hung from the frame on the slider: pan, mould, side forms, tamper, vibrators, plow,
    #     augers, correcting beam and finishing pan
    yb = MOULD_B
    mould.span(S, STEEL, (-HALF_W, yb, -0.20), (HALF_W, yb + 0.10, 0.90))                 # the pan
    mould.span(P, WHITE, (-HALF_W + 0.05, yb + 0.10, -0.15), (HALF_W - 0.05, -0.55, 0.85)) # the mould's box
    for sx in (1, -1):                                                                     # side forms
        x = sx * (HALF_W + 0.04)
        mould.span(P, WHITE, (x - 0.025, G - 0.02, -0.40), (x + 0.025, -0.55, 2.20))
        mould.span(S, STEEL, (x - 0.03, G - 0.02, -0.40), (x + 0.03, G + 0.05, 2.20))
    mould.span(S, STEEL, (-HALF_W + 0.05, yb, 0.92), (HALF_W - 0.05, yb + 0.18, 1.05))   # tamper bar
    mould.span(P, WHITE, (-HALF_W + 0.05, -0.80, 1.18), (HALF_W - 0.05, -0.66, 1.32))    # vibrator header
    for i in range(15):
        x = -HALF_W + 0.25 + i * (2 * HALF_W - 0.5) / 14
        mould.cyl(S, CHROME, (x, -0.66, 1.25), (x, yb + 0.20, 1.25), 0.045, 10)
        mould.cyl(D, DARK, (x, -0.66, 1.25), (x, -0.40, 1.25), 0.02, 6)                 # its hose
    mould.span(P, WHITE, (-HALF_W + 0.05, -0.62, 1.45), (HALF_W - 0.05, -0.50, 1.90))    # auger beam over the augers
    mould.span(P, WHITE, (-HALF_W, yb + 0.15, 2.03), (HALF_W, -0.55, 2.08))              # spreader plow
    mould.span(S, STEEL, (-HALF_W, yb + 0.10, 2.03), (HALF_W, yb + 0.16, 2.10))
    for x in (-3.0, -1.0, 1.0, 3.0):                                                      # hangers up into the frame
        mould.span(P, WHITE, (x - 0.08, -0.55, 0.20), (x + 0.08, 0.30, 0.40))
        mould.span(S, CHROME, (x - 0.05, -0.55, 1.60), (x + 0.05, 0.30, 1.70))
    mould.span(S, STEEL, (-HALF_W + 0.10, yb, -0.75), (HALF_W - 0.10, yb + 0.12, -0.45))  # correcting beam
    mould.span(P, WHITE, (-HALF_W + 0.10, yb + 0.12, -0.70), (HALF_W - 0.10, -0.85, -0.50))
    mould.span(S, STEEL, (-3.40, yb, -1.80), (3.40, yb + 0.04, -1.00))                    # finishing pan
    mould.span(P, WHITE, (-3.40, yb + 0.04, -1.45), (3.40, yb + 0.20, -1.35))
    for x in (-2.5, 0.0, 2.5):
        mould.span(P, WHITE, (x - 0.05, yb + 0.12, -1.45), (x + 0.05, -0.55, -0.70))
    # the two spreader augers, turned by the render script about their _axis children
    augers = []
    AY, AZ = yb + 0.40, 1.67
    for sx, nm in ((1, "auger_l"), (-1, "auger_r")):
        a = Part(nm, (sx * 0.06, AY, AZ), mould)
        Part(nm + "_axis", (sx * 0.06 + sx * 1.0, AY, AZ), a)
        a.cyl(S, STEEL, (sx * 0.06, AY, AZ), (sx * (HALF_W - 0.10), AY, AZ), 0.07, 12)
        n = int((HALF_W - 0.25) / 0.07)
        for k in range(n):
            x = sx * (0.15 + k * 0.07)
            ang = math.radians(k * 35.0) * sx
            u = (0, math.cos(ang), math.sin(ang))
            a.box(S, STEEL, add((x, AY, AZ), mul(u, 0.175)), (0.035, 0.105, 0.012), ((1, 0, 0), u, cross((1, 0, 0), u)))
        augers.append(nm)
    return roots, dict(shoes=shoes, path=[(-0.1, 0.22), (0.1, 0.22), (0.1, 0.28), (-0.1, 0.28)], length=0.52,
                       tow=tow, augers=augers, pods=pods, idlers=idlers, track_shoes=track_shoes,
                       pitch=POD_LOOP / round(POD_LOOP / PITCH))


# ---------------------------------------------------------------------------------------------------------------
# The item file
def item_toml(info):
    MO = MOULD_O
    tows = "\n".join(
        '[[recovery]]\nbody = "hull"\nside = "%s"\nat = [%.3f, %.3f, %.3f]\nthrough = [1.0, 0.0, 0.0]\nface = [0.0, 0.0, %.1f]\ndrawn = false\nname = "clevis"\n'
        % ("front" if z > 0 else "rear", x, y, z, 1.0 if z > 0 else -1.0) for (x, y, z) in info["tow"])
    hull_shapes = []
    for sx in (1, -1):
        x = sx * XT
        hull_shapes.append("{ box = [0.30, 0.225, %.3f], at = [%.3f, 0.275, 0.0] }" % ((ZF - ZR) / 2 + 0.30, x))
        for zc in (ZF, ZR):
            hull_shapes.append("{ box = [0.31, 0.62, 0.28], at = [%.3f, -0.25, %.3f] }" % (x, zc))
            hull_shapes.append("{ box = [%.2f, 0.30, %.3f], at = [%.3f, %.3f, %.3f] }" % (TW, A + RP - 0.05, x, HUB + 0.02, zc))
    hull_shapes += [
        "{ box = [%.3f, 0.275, 0.25], at = [0.0, 0.325, 2.25] }" % (XT - 0.30),
        "{ box = [%.3f, 0.275, 0.25], at = [0.0, 0.325, -2.25] }" % (XT - 0.30),
        "{ box = [1.40, 0.30, 2.00], at = [0.0, 0.30, 0.0] }",
        "{ box = [1.20, 0.70, 1.35], at = [0.0, 1.30, -1.05] }",
        "{ box = [1.00, 0.40, 0.85], at = [-2.70, 1.00, -1.25] }",
        "{ box = [0.90, 0.25, 0.80], at = [-2.80, 0.85, 1.00] }",
        "{ box = [1.275, 0.03, 1.50], at = [2.675, 0.63, 1.10] }",
        "{ box = [1.25, 0.05, 1.45], at = [2.70, 3.05, 1.10] }",
        "{ box = [0.45, 0.48, 0.20], at = [2.65, 1.14, 1.95] }",
    ]
    rel = lambda y: y - MO[1]
    return f'''# Big Dig Slipform Paver: a 4-track highway slipform paver laying a 7.3 m concrete slab. Built by
# tools\\build_paver.py: the model is made in that script, CAT yellow to match the Big Dig fleet.
#
# The item's frame: +x left, +y up, +z forward, the origin in the tractor frame's middle {-G:.2f} m over the ground the
# tracks stand on. The paving kit (pan, side forms, tamper, vibrators, augers, plow, correcting beam and finishing pan) is
# its own body hung on a vertical slider, the mould lift: at 0 its pan stands {SLAB:.2f} m over the track ground, the slab's
# top; down to -0.35 it paves flush with the ground (digging the base first), up to +0.55 it clears the ground to travel.
#
# Paving is the step script's, through the mod loader's extended Luau (terrain.dig and terrain.fill with the site's
# concrete): at the pan's trailing edge the ground is dug down to the slab's base where it stands over it, and
# concrete is laid up to the pan's own height. With the grade lock on it holds the level it had when locked, for a flat pad. Concrete is
# free. Without the loader the machine drives and its mould works, and it lays nothing.

name = "Big Dig Slipform Paver"

[scripts]
step = "bigdig_paver_step.luau"
render = "bigdig_paver_render.luau"

[tune]
slab_thickness = {{ value = {SLAB}, min = 0.10, max = 0.60 }}   # m of concrete under the pan: the base is struck off this far under it
slab_width = {{ value = {2 * HALF_W:.1f}, min = 1.0, max = {2 * HALF_W:.1f} }}   # m, centred on the machine
cell = {{ value = 0.25, min = 0.15, max = 0.50 }}            # m between the ground edits, both ways
edit_radius = {{ value = 0.30, min = 0.15, max = 0.80 }}     # m each ground edit reaches
max_edits = {{ value = 24, min = 2, max = 200 }}             # ground edits a tick at most; the rest wait their turn
log = {{ value = 0, min = 0, max = 1 }}                      # 1: paving lines in mods\\modloader.log every few seconds (diagnostics)

[model]
file = "{MESH}.mesh"
walk = "{MESH}.walk.toml"
rig = "{MESH}_rig.toml"
axes = ["left", "up", "forward"]
color = [1.0, 0.804, 0.067]
trim = [0.19, 0.19, 0.19]
station_color = [0.16, 0.16, 0.17]
lit = ["gauge_"]

[model.paint]
dial = [0.95, 0.95, 0.90]
needle = [0.90, 0.10, 0.05]
screen = [0.10, 0.28, 0.34]
dot_rpm = [1.0, 0.45, 0.05]
dot_speed = [0.15, 0.35, 0.90]
dot_load = [0.10, 0.10, 0.11]
dot_mould = [0.15, 0.70, 0.25]
switch = [0.55, 0.56, 0.58]
switch_red = [0.80, 0.08, 0.06]

[[body]]
name = "hull"
part = "frame"
mass = 38000
center_of_mass = [0.0, 0.10, -0.30]
inertia_box = [{XT:.2f}, 1.20, 3.40]
friction = 0.6
damping = {{ linear = 0.05, angular = 0.3 }}
hull = true
shape = [
  {(",\n  ").join(hull_shapes)},
]

[[body]]
name = "mould"
origin = [{MO[0]:.3f}, {MO[1]:.3f}, {MO[2]:.3f}]
part = "mould"
mass = 6000
inertia = "shapes"
friction = 0.6
sleeps = false
# Every shape off the ground: the kit rides over it (the slab is the script's), and still meets machines and rocks.
shape = [
  {{ box = [{HALF_W:.2f}, 0.05, 0.55], at = [0.0, {MOULD_B + 0.05:.3f}, 0.35], ground = false }},
  {{ box = [{HALF_W - 0.05:.2f}, {(-0.55 - MOULD_B - 0.10) / 2:.3f}, 0.50], at = [0.0, {(-0.55 + MOULD_B + 0.10) / 2:.3f}, 0.35], ground = false }},
  {{ box = [0.03, {(-0.55 - MOULD_B) / 2:.3f}, 1.30], at = [{HALF_W + 0.04:.2f}, {(-0.55 + MOULD_B) / 2:.3f}, 0.90], ground = false }},
  {{ box = [0.03, {(-0.55 - MOULD_B) / 2:.3f}, 1.30], at = [{-HALF_W - 0.04:.2f}, {(-0.55 + MOULD_B) / 2:.3f}, 0.90], ground = false }},
  {{ box = [{HALF_W:.2f}, {(-0.55 - MOULD_B - 0.10) / 2:.3f}, 0.04], at = [0.0, {(-0.55 + MOULD_B + 0.10) / 2:.3f}, 2.06], ground = false }},
  {{ box = [3.40, 0.10, 0.40], at = [0.0, {MOULD_B + 0.10:.3f}, -1.40], ground = false }},
]

[[joint]]
name = "mould_lift"
kind = "slider"
parent = "hull"
child = "mould"
at = [{MO[0]:.3f}, {MO[1]:.3f}, {MO[2]:.3f}]
axis = [0.0, 1.0, 0.0]
min = -0.35
max = 0.55

[[ram]]
name = "mould_ram"
joint = "mould_lift"
pump = "pump"
ask = "kit_lift.value"
rate = 0.08
relief = 600000

# A hidden dial the render script reads, as the game saves and sends every hinge: the steering mode (0 all-steer,
# 30 front, 60 rear). A tiny box inside the frame; the step script drives it.
[[body]]
name = "steer_dial"
mass = 5
inertia = [0.05, 0.05, 0.05]
shape = [{{ box = [0.02, 0.02, 0.02], at = [0.0, 0.30, -0.6], ground = false }}]

[[joint]]
name = "steer_mode"
kind = "hinge"
parent = "hull"
child = "steer_dial"
at = [0.0, 0.30, -0.6]
axis = [0.0, 1.0, 0.0]
min_deg = -5
max_deg = 65

[[ram]]
name = "steer_mode_ram"
joint = "steer_mode"
pump = "pump"
rate_deg = 120

[[track_pair]]
name = "tracks"
x = {XT:.2f}
axle_y = {HUB:.3f}
stations = 8
spacing = 0.94
radius = {RP + 0.04:.2f}
width = {2 * TW:.2f}
seat = 0.002
friction = 1.0
keyed = 0.6
shear_gain = 0.5
wear = 2
flat_length = 0.94
longitudinal_friction = 2.0
lateral_friction = 0.55
rolling_resistance = 0.05
compact_depth = 0.4

[[engine]]
name = "engine"
seat = "cab"
start_s = 1.0
idle_rpm = 800
rated_rpm = 2100
power = 220000
governor = {{ range = "range.position", range_rpm = [1600, 1900, 2100], load_rpm = 300, demand = "drive.push", demand_free = 0.3, demand_full = 0.75 }}

[[pump]]
name = "pump"
engine = "engine"

[[hydrostatic_drive]]
name = "drive"
engine = "engine"
tracks = "tracks"
left = "travel.left"
right = "travel.right"
brake = "brake.value"
range = {{ share = "range.value" }}
rimpull = 480000
top_speed = 3.0
stroke_s = 0.8
brake_rise_s = 0.15
pivot_speed = 0.80
turn_speed = 0.75
load_sense = 1.0

[[seat]]
name = "cab"
body = "hull"
eye = [2.65, 1.95, 1.05]
spring = {{ hz = 1.6, damping = 0.35, travel = 0.02 }}
fov_deg = 80
chase_focus = {{ body = "mould", at = [0.0, {MOULD_B:.3f}, 0.35], up = 1.5 }}

[[control]]
name = "throttle"
label = "Throttle"
kind = "axis"
ends = ["reverse", "forward"]
key = "W / S"
pad = "-LS y"
stick = "-left y"

[[control]]
name = "steer"
label = "Steer"
kind = "axis"
ends = ["left", "right"]
key = "D / A"
pad = "LS x"
stick = "left x"

[[control]]
name = "brake"
label = "Brake"
kind = "hold"

[[control]]
name = "range"
kind = "select"
positions = [0.05, 0.17, 1.0]
start = 0

[[control]]
name = "kit_lift"
label = "Mould lower / raise"
kind = "axis"
ends = ["lower", "raise"]
key = "Down / Up"
pad = "LB + RS y"
stick = "right y"

[[control]]
name = "pave"
label = "Paving on / off"
kind = "toggle"
key = "N"
pad = "A"
stick = "right button 4"

[[control]]
name = "grade_lock"
label = "Grade lock (hold this level)"
kind = "toggle"
key = "G"
pad = "d-pad up"
stick = "right hat up"

[[control]]
name = "steer_mode_next"
label = "Steering mode (all / front / rear)"
kind = "press"
key = "X"
pad = "d-pad right"
stick = "right hat right"

[[control]]
name = "transport_mode"
label = "Transport mode (mould up, no paving)"
kind = "toggle"
key = "V"
pad = "d-pad down"
stick = "right hat down"

[[control]]
name = "horn"
label = "Horn"
kind = "hold"
key = "M"

[[filter]]
name = "travel"
throttle = "throttle.value"
steer = "steer.value"

{tows}
[[lamp]]
part = "frame"
at = [1.60, 2.92, 2.60]
aim = [0.0, -0.45, 1.0]

[[lamp]]
part = "frame"
at = [3.80, 2.92, 2.60]
aim = [0.0, -0.45, 1.0]

[[lamp]]
part = "frame"
at = [1.30, 0.38, 2.55]
aim = [0.0, -0.10, 1.0]

[[lamp]]
part = "frame"
at = [-1.30, 0.38, 2.55]
aim = [0.0, -0.10, 1.0]

[[lamp]]
kind = "backup"
part = "frame"
at = [1.60, 2.92, -0.45]
aim = [0.0, -0.70, -1.0]

[[lamp]]
kind = "backup"
part = "frame"
at = [3.80, 2.92, -0.45]
aim = [0.0, -0.70, -1.0]

[[lamp]]
kind = "tail"
part = "frame"
at = [1.30, 0.38, -2.55]
aim = [0.0, 0.0, -1.0]

[[lamp]]
kind = "tail"
part = "frame"
at = [-1.30, 0.38, -2.55]
aim = [0.0, 0.0, -1.0]

[exhaust]
part = "frame"
at = [0.60, 2.82, -0.70]
aim = [0.0, 1.0, 0.0]

# Heard: the game's crawler dozer's engine, pump and belts (its recordings, from the modding zip's example).
[[engine_voice]]
name = "engine_voice"
engine = "engine"
gain = 0.25
load_lift = 0.45
cylinders = 6
pipe_m = 1.4
muffler_m = 0.7
stack_m = 1.1
knock = 1.0
block_modes_hz = [520, 910, 1480, 2250, 3400]
valves = 1.0
turbo = 1.0
spool_s = 1.0
fan = 1.0
wander = 0.012
samples = [{{ file = "engine_dozer_1.wav", rpm = 850 }}, {{ file = "engine_dozer_2.wav", rpm = 966, at_rpm = 1300 }}, {{ file = "engine_dozer_3.wav", rpm = 982, at_rpm = 1800 }}, {{ file = "engine_dozer_4.wav", rpm = 1238 }}]
sample_gain = 1.38
sample_load_db = 3.0
start = {{ file = "dozer_start.wav", gain = 1.6, fade_s = 0.3 }}

[[pump_voice]]
pump = "pump"
relief = {{ file = "relief_valve_hiss.wav", gain = 2.9, pitch = 0.8 }}

[[track_voice]]
speeds = {{ left = "drive.left_speed", right = "drive.right_speed" }}
hits = [{", ".join('"track_hit_%d.wav"' % i for i in range(1, 25))}]
beds = [{{ file = "track_bed_1.wav", speed = 0.5 }}, {{ file = "track_bed_2.wav", speed = 1.0 }}, {{ file = "track_bed_3.wav", speed = 1.6 }}, {{ file = "track_bed_4.wav", speed = 2.4 }}]
hit_gain = 0.8
bed_gain = 1.6
bed_stretch = 1.25
full_speed = 1.0
pick_spread = 0.35
pitch_spread = 0.075
level_spread_db = 2.0
asphalt_hz = 20000
dirt_hz = 5000
grass_hz = 4500
gravel_hz = 8000
mud_hz = 2500
snow_hz = 3000
asphalt_gain = 2.0
gravel_gain = 1.4

[[horn]]
control = "horn"
file = "horn_2.wav"
release_s = 3.71
pitch = 0.954
'''


def rig_toml(info):
    pts = ", ".join("[%.5f, %.5f]" % p for p in info["path"])
    out = ["# The pods carry their own shoes and swing whole (the render script turns them), so the belt here is only one",
           "# tiny shoe a side hidden in the side beam: with a belt in the rig the game draws no plain tracks of its own.",
           "[path]", "points = [%s]" % pts, "length = %.6f" % info["length"], ""]
    for name, side, ph in info["shoes"]:
        out += ["[[track]]", 'node = "%s"' % name, "side = %d" % side, "phase_m = %.6f" % ph, ""]
    return "\n".join(out)


MOD_TOML = f'''format = 2
id = "{MOD_ID}"
name = "Big Dig Slipform Paver"
author = "Big Dig (model and setup)"
version = {VERSION}

[[item]]
id = "{ITEM}"
file = "{ITEM}.toml"
'''

STEP = r'''-- Big Dig Slipform Paver: the paving (step script, on the game that simulates the machine).
--
-- With Paving on, the engine running, the mould down and the machine creeping forward, two lines across the paving
-- kit edit the ground through the mod loader's extended Luau, with relative edits only (terrain.flatten dug holes):
--   * the spreader plow's line digs the ground standing over the slab's base down to it (terrain.dig);
--   * the pan's trailing edge fills concrete up to the pan's height, the slab's top (terrain.fill with the site's
--     concrete). The two lines are 2.3 m apart, so a cell's dig has long landed before its fill.
-- The heights come from the tractor frame and the mould lift's reading, the kit as designed: the mould body itself
-- is held off the ground by the game. Each 0.25 m cell is edited once by each line, through queues that send at
-- most tune.max_edits a tick. The game's edits are soft-edged circles overlapping their neighbours, so the fill is
-- scaled by how far the ground really rose under sampled cells a moment later (gain, learned as it paves).
--
-- The site's concrete has no fixed number (each site numbers its own materials), so the first time it paves the
-- script reads concrete off the ground if there is any, else lays test dabs of each number in turn under the pan
-- and reads back which one is concrete. The dabs are paved over.

local PAN_Y = -1.30                                  -- the pan's underside at rest, item frame
local LAY_Z = -0.25                                  -- the pan's trailing edge
local CUT_Z = 2.05                                   -- the spreader plow
local CANDIDATES = { 7, 8, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15, 0 }

local hull = machine.body("hull")
local steerRam = machine.ram("steer_mode_ram")
local mouldRam = machine.ram("mould_ram")
local steerMode = 0          -- 0 all-steer, 1 front, 2 rear: kept on the hidden steer_mode dial (0 / 30 / 60 degrees)
local MODE_NAMES = { "Steering: all pods", "Steering: front pods", "Steering: rear pods" }
local hasTerrain = terrain ~= nil and terrain.fill ~= nil and terrain.dig ~= nil and terrain.height ~= nil

local concreteId: number? = nil
local probing = false
local probeNext = 1
local probeRound = 0
local probes = {}
-- cells already queued, recent ones only: two generations each, the older dropped when the newer fills, so the
-- script's memory stays small however far it paves (every cell ever kept ran it out of its 4 MB in ~175 m)
local DONE_CAP = 3000
local frontDone, rearDone, frontOld, rearOld = {}, {}, {}, {}
local frontCount, rearCount = 0, 0
local frontQ, rearQ = {}, {}
local frontHead, rearHead = 1, 1
local laidM3, dugM3 = 0, 0
local cellsLaid, cellsDug = 0, 0
local skipped = 0
local wasPaving = false
local lockOn, lockPending = false, false
local lockY = 0
local warned = {}
local showWait, logWait = 0, 0
local samples = {}           -- filled cells to measure: { x, z, h0, ask, top, at }
local gain = 0.80            -- metres the ground rises, on average, per metre of fill asked
local clock = 0
local datum = 0
local datumLogged = false

local function log(...)
    if tune.log >= 0.5 and loader ~= nil and loader.log ~= nil then
        pcall(loader.log, "bigdig_paver:", ...)
    end
end

local function note(...)          -- always written: the concrete search, rare and worth seeing
    if loader ~= nil and loader.log ~= nil then
        pcall(loader.log, "bigdig_paver:", ...)
    end
end

local function warnOnce(key: string, text: string)
    if not warned[key] then
        warned[key] = true
        machine.toast(text)
        log(text)
    end
end

-- A point of the item frame (+x left, +y up, +z forward) to the site, by the tractor frame.
local function toWorld(lx: number, ly: number, lz: number)
    local p = hull:position()
    local u = hull:up()
    local f = hull:forward()
    local r = hull:right()
    return p.x - r.x * lx + u.x * ly + f.x * lz,
           p.y - r.y * lx + u.y * ly + f.y * lz + datum,
           p.z - r.z * lx + u.z * ly + f.z * lz
end

local function calibrate()
    local p = hull:position()
    local th = terrain.height(p.x, p.z)
    local over = hull:height()
    if th ~= nil and over ~= nil then
        datum = th - (p.y - over)
        if not datumLogged then
            datumLogged = true
            log(string.format("datum: frame at y %.3f, %.3f over the ground, terrain there %.3f: offset %.3f", p.y, over, th, datum))
        end
    end
end

local function cellOf(x: number, z: number)
    local c = tune.cell
    local ix, iz = math.floor(x / c), math.floor(z / c)
    return ix * 1000003 + iz, (ix + 0.5) * c, (iz + 0.5) * c
end

local function materialAt(x: number, y: number, z: number)
    if terrain.material == nil then return nil, nil end
    local ok, name, id = pcall(terrain.material, x, y, z)
    if ok then return name, id end
    return nil, nil
end

local function panY(): number
    return PAN_Y + machine.joint("mould_lift")
end

local function resolve(): boolean
    if concreteId ~= nil then return true end
    local keep = {}
    for _, pb in probes do
        if clock - pb.at >= 20 then
            -- read the dab where its top is now, not where it was meant to come to
            local h2 = terrain.height(pb.x, pb.z) or pb.y
            local name, id = materialAt(pb.x, h2 - 0.02, pb.z)
            if name == nil then name, id = materialAt(pb.x, pb.y, pb.z) end
            note(string.format("dab of %d rose %.3f m, reads %s (%s)", pb.id, h2 - pb.h0, tostring(name), tostring(id)))
            if name == "concrete" and id ~= nil then
                concreteId = id
                note("concrete is material", id, "on this site (test dab)")
                return true
            end
        else
            table.insert(keep, pb)
        end
    end
    probes = keep
    for k = -3, 3 do
        local x, _, z = toWorld(k * 1.0, panY(), LAY_Z)
        local h = terrain.height(x, z)
        if h ~= nil then
            local name, id = materialAt(x, h - 0.05, z)
            if name == "concrete" and id ~= nil then
                concreteId = id
                note("concrete is material", id, "on this site (read off the ground)")
                return true
            end
        end
    end
    if probeNext <= #CANDIDATES then
        local id = CANDIDATES[probeNext]
        local lx = -3.375 + (probeNext - 1) * 0.45      -- each candidate its own spot across the pan, none shared
        local x, _, z = toWorld(lx, panY(), LAY_Z + 0.4)
        local h = terrain.height(x, z)
        if h ~= nil then
            terrain.fill(x, z, 0.15, 0.05 + 0.05 * probeRound, id)
            table.insert(probes, { id = id, x = x, y = h + 0.025, z = z, h0 = h, at = clock })
        end
        probeNext += 1
    elseif #probes == 0 then
        if probeRound < 2 then    -- none read back as concrete: go round again with bigger dabs
            probeRound += 1
            probeNext = 1
            note("no concrete found yet; dabbing again, round", probeRound + 1)
        else
            warnOnce("noconcrete", "No concrete found: see modloader.log")
        end
    end
    return false
end

-- Queues the cells under one line across the kit at lz; the slab's top there is the pan's height (or the lock's).
local function sample(lz: number, rear: boolean)
    local half = tune.slab_width / 2
    local step = math.min(0.2, tune.cell * 0.8)
    local n = math.max(1, math.ceil((2 * half - 2 * step) / step))
    local ly = panY()
    for i = 0, n do
        local lx = -half + step + (2 * half - 2 * step) * i / n
        local x, y, z = toWorld(lx, ly, lz)
        local top = lockOn and lockY or y
        local key, cx, cz = cellOf(x, z)
        if rear then
            if not rearDone[key] and not rearOld[key] then
                rearDone[key] = true
                rearCount += 1
                if rearCount >= DONE_CAP then rearOld, rearDone, rearCount = rearDone, {}, 0 end
                table.insert(rearQ, { cx, cz, top })
            end
        elseif not rear and not frontDone[key] and not frontOld[key] then
            frontDone[key] = true
            frontCount += 1
            if frontCount >= DONE_CAP then frontOld, frontDone, frontCount = frontDone, {}, 0 end
            table.insert(frontQ, { cx, cz, top - tune.slab_thickness })
        end
    end
end

local function skip(what: string, want: number, h: number)
    skipped += 1
    if skipped == 1 or skipped % 200 == 0 then
        log(string.format("skipped %d cells: the %s %.2f is %.2f m from the ground %.2f", skipped, what, want, want - h, h))
    end
end

local function work()
    local budget = tune.max_edits
    local r = tune.edit_radius
    while budget >= 1 and frontHead <= #frontQ do
        local q = frontQ[frontHead]
        frontQ[frontHead] = nil
        frontHead += 1
        local h = terrain.height(q[1], q[2])
        if h ~= nil then
            local cut = h - q[3]
            if cut > 1.0 then
                skip("base", q[3], h)
            elseif cut > 0.01 then
                local v = terrain.dig(q[1], q[2], r, math.min(1.2, cut / gain))
                dugM3 += math.abs(v or 0)
                cellsDug += 1
            end
        end
        budget -= 1
    end
    if frontHead > #frontQ then frontQ, frontHead = {}, 1 end
    if concreteId == nil then return end
    while budget >= 1 and rearHead <= #rearQ do
        local q = rearQ[rearHead]
        rearQ[rearHead] = nil
        rearHead += 1
        local h = terrain.height(q[1], q[2])
        if h ~= nil then
            local need = q[3] - h
            if need > 1.0 then
                skip("slab top", q[3], h)
            elseif need > 0.005 then
                local ask = math.min(1.2, need / gain)
                local v = terrain.fill(q[1], q[2], r, ask, concreteId)
                laidM3 += math.max(0, v or 0)
                cellsLaid += 1
                if cellsLaid % 13 == 0 and #samples < 60 and ask > 0.05 then
                    table.insert(samples, { x = q[1], z = q[2], h0 = h, ask = ask, top = q[3], at = clock })
                end
            end
        end
        budget -= 1
    end
    if rearHead > #rearQ then rearQ, rearHead = {}, 1 end
end

-- 1.5 s after a sampled cell was filled (its neighbours filled too), how far did the ground rise per metre asked?
local function measure()
    local keep = {}
    local logged = 0
    for _, c in samples do
        if clock - c.at >= 90 then
            local h = terrain.height(c.x, c.z)
            if h ~= nil then
                local rose = (h - c.h0) / c.ask
                if rose > 0.2 and rose < 5 then
                    gain = math.clamp(gain * 0.85 + rose * 0.15, 0.3, 4)
                end
                if logged < 2 then
                    logged += 1
                    local name = materialAt(c.x, h - 0.04, c.z)
                    log(string.format("check at (%.2f, %.2f): top %.3f, ground %.3f (%+.3f), %s; rose %.2f of asked, gain now %.2f",
                        c.x, c.z, c.top, h, h - c.top, tostring(name), rose, gain))
                end
            end
        else
            table.insert(keep, c)
        end
    end
    samples = keep
end

function start()
    steerMode = math.clamp(math.floor((machine.joint("steer_mode") + 15) / 30), 0, 2)
end

-- Drives a hidden dial's ram toward its angle.
local function dial(ram, joint: string, target: number)
    local d = target - machine.joint(joint)
    if math.abs(d) > 0.5 then
        ram:ask(math.clamp(d / 10, -1, 1), 1)
    end
end

function step(dt)
    clock += 1
    local transport = machine.lever("transport_mode") >= 0.5
    if machine.occupied() then
        if machine.pressed("steer_mode_next") then
            steerMode = (steerMode + 1) % 3
            machine.toast(MODE_NAMES[steerMode + 1])
        end
        dial(steerRam, "steer_mode", steerMode * 30)
        if transport and machine.joint("mould_lift") < 0.54 then
            mouldRam:ask(1, 1)      -- transport carries the mould right up
        end
    end
    local paveOn = machine.lever("pave") >= 0.5
    local lockLever = machine.lever("grade_lock") >= 0.5
    local lift = machine.joint("mould_lift")
    if hasTerrain then calibrate() end

    if lockLever and not lockOn and not lockPending then
        lockPending = true
    elseif not lockLever and (lockOn or lockPending) then
        lockOn, lockPending = false, false
        machine.toast("Grade lock off: the slab follows the pan")
    end
    if lockPending and lift < 0.25 then
        local _, y, _ = toWorld(0, panY(), LAY_Z)
        lockY = y
        lockOn, lockPending = true, false
        machine.toast(string.format("Grade lock on: slab top held at %.2f m", lockY))
        log(string.format("grade lock at %.3f", lockY))
    end

    local paving = paveOn and not transport and machine.running() and machine.forward_speed() > 0.01 and lift < 0.25
    if paveOn and not wasPaving then
        if not hasTerrain then
            warnOnce("noloader", "Paving needs the mod loader's extended Luau")
        elseif loader ~= nil and loader.is_host ~= nil and not loader.is_host() then
            warnOnce("guest", "Paving works only on the host's game")
        else
            machine.toast(string.format("Paving on: %.1f m x %.2f m", tune.slab_width, tune.slab_thickness))
            if concreteId == nil and probeNext > #CANDIDATES and #probes == 0 then   -- a search that gave up: start it again
                probeNext, probeRound, warned["noconcrete"] = 1, 0, nil
            end
            local row = {}
            for k = -3, 3 do
                local x, y, z = toWorld(k * 1.2, panY(), LAY_Z)
                table.insert(row, string.format("pan %.2f ground %.2f", y, terrain.height(x, z) or -999))
            end
            log(string.format("paving on: width %.2f, thickness %.2f, lift %.2f; across the pan's edge: %s",
                tune.slab_width, tune.slab_thickness, lift, table.concat(row, "; ")))
        end
    elseif not paveOn and wasPaving then
        log(string.format("paving off: %d cells laid, %.1f m3; %d dug; gain %.2f", cellsLaid, laidM3, cellsDug, gain))
    end
    wasPaving = paveOn

    if hasTerrain and (loader == nil or loader.is_host == nil or loader.is_host()) then
        if paving then
            sample(CUT_Z, false)
            sample(LAY_Z, true)
            if concreteId == nil then
                probing = true
                resolve()
            end
        end
        if #frontQ >= frontHead or #rearQ >= rearHead then
            work()
        end
        measure()
    end

    showWait -= dt
    if showWait <= 0 and loader ~= nil and loader.show ~= nil then
        showWait = 0.25
        local state
        if transport then
            state = "TRANSPORT (V for work)"
        elseif not paveOn then
            state = "Paving off (N)"
        elseif not hasTerrain then
            state = "Paving needs the mod loader"
        elseif lift >= 0.25 then
            state = "Lower the mould to pave"
        elseif concreteId == nil and probing then
            state = "Finding the site's concrete..."
        elseif paving then
            state = "PAVING"
        else
            state = "Paving on: drive forward"
        end
        local slab = string.format("%.1f m x %.2f m, mould %+.2f m", tune.slab_width, tune.slab_thickness, lift)
        local grade = lockOn and string.format("grade locked at %.2f", lockY) or (lockPending and "grade lock waits for the mould" or "grade follows the pan (G locks)")
        pcall(loader.show, "bigdig_paver", string.format("%s | %s | %s | %s (X) | %.1f m3 laid", state, slab, grade,
            MODE_NAMES[steerMode + 1], laidM3), 0.5)
    end

    logWait -= dt
    if logWait <= 0 then
        logWait = 5
        if paving then
            log(string.format("paving: speed %.2f m/s, %d cells laid, %.1f m3, %d dug, queues %d / %d, concrete %s, gain %.2f, %d skipped",
                machine.forward_speed(), cellsLaid, laidM3, cellsDug, #frontQ - frontHead + 1, #rearQ - rearHead + 1,
                tostring(concreteId), gain, skipped))
        end
    end
end
'''

RENDER = r'''-- Big Dig Slipform Paver: drawn motion (render script, on every game that has the machine).
--   * the spreader augers turn while the engine runs and the mould is down;
--   * the four track pods swing about their legs with the turn the belts make (the machine steers by its belts,
--     the game's only tracked steering): all-steer swings front and rear pods opposite ways, front-steer the front
--     pair only, rear-steer the rear pair only, as the hidden steer_mode dial says.
local left = machine.part("auger_l")
local right = machine.part("auger_r")
local pods = {
    { part = machine.part("pod_fl"), front = true },
    { part = machine.part("pod_fr"), front = true },
    { part = machine.part("pod_rl"), front = false },
    { part = machine.part("pod_rr"), front = false },
}
local GAUGE = 8.6            -- metres between the belts
local ARM = 2.7              -- each pod's distance from the machine's middle, along it
local MAX_DEG = 40
local angle = 0
local cur = { 0, 0, 0, 0 }

-- the belts: each shoe turns from its place toward the next one's as its side's belt runs a pitch, then starts
-- again (SHOES and IDLERS are made by the build: name, side 1 left 2 right, and the shoe's turn over a pitch)
for _, s in SHOES do s.part = machine.part(s.name) end
for _, s in IDLERS do s.part = machine.part(s.name) end
local travel = { 0, 0 }

-- the dials: tach 0-2500 rpm, speed 0-12 km/h, engine load 0-100 %, mould height bottom to top
local dials = {
    rpm = machine.part("gauge_rpm"), speed = machine.part("gauge_speed"),
    load = machine.part("gauge_load"), mould = machine.part("gauge_mould"),
}
local shown = { rpm = 0, speed = 0, load = 0, mould = 0 }

local function needle(name: string, share: number, dt: number)
    share = math.clamp(share, 0, 1)
    shown[name] += (share - shown[name]) * math.min(1, dt * 6)
    dials[name]:turn(-270 * shown[name])
end

local function steerAngle(w: number, v: number, arm: number): number
    if math.abs(w) < 0.004 or arm == 0 then return 0 end
    local a = math.deg(math.atan2(w * arm, math.abs(v)))
    if v < -0.02 then a = -a end
    return math.clamp(a, -MAX_DEG, MAX_DEG)
end

function render(dt)
    if machine.running() and machine.joint("mould_lift") < 0.25 then
        angle = (angle + dt * 200) % 360
        left:turn(angle)
        right:turn(-angle)
    end

    local mode = math.clamp(math.floor((machine.joint("steer_mode") + 15) / 30), 0, 2)
    local l, r = machine.track_speed()
    local v = (l + r) / 2
    local w = (r - l) / GAUGE          -- positive turning left
    local frontArm, rearArm = ARM, -ARM
    if mode == 1 then frontArm, rearArm = 2 * ARM, 0
    elseif mode == 2 then frontArm, rearArm = 0, -2 * ARM end
    local fa = steerAngle(w, v, frontArm)
    local ra = steerAngle(w, v, rearArm)
    for i, pod in pods do
        local target = pod.front and fa or ra
        local step = 70 * dt
        cur[i] += math.clamp(target - cur[i], -step, step)
        pod.part:turn(cur[i])
    end

    travel[1] += l * dt
    travel[2] += r * dt
    local share = { (travel[1] % PITCH) / PITCH, (travel[2] % PITCH) / PITCH }
    for _, s in SHOES do
        s.part:turn(share[s.side] * s.turn)
    end
    for _, s in IDLERS do
        s.part:turn(math.deg(travel[s.side] / IDLER_R) % 360)
    end

    needle("rpm", machine.rpm() / 2500, dt)
    needle("speed", math.abs(machine.speed()) * 3.6 / 12, dt)
    needle("load", machine.load(), dt)
    needle("mould", (machine.joint("mould_lift") + 0.35) / 0.90, dt)
end
'''


def render_luau(info):
    """The render script, with the shoe and idler tables the build made put at its head."""
    head = ["local PITCH = %.6f" % info["pitch"], "local IDLER_R = %.4f" % RP, "local SHOES = {"]
    head += ['    { name = "%s", side = %d, turn = %.4f },' % s for s in info["track_shoes"]]
    head += ["}", "local IDLERS = {"]
    head += ['    { name = "%s", side = %d },' % s for s in info["idlers"]]
    head += ["}", ""]
    lines = RENDER.split("\n")
    at = next(i for i, l in enumerate(lines) if not l.startswith("--"))
    return "\n".join(lines[:at] + head + lines[at:])


# ---------------------------------------------------------------------------------------------------------------
def main():
    os.makedirs(OUT, exist_ok=True)
    roots, info = build_model()
    glb = os.path.join(OUT, MESH + ".glb")
    tris, nparts = write_glb(glb, roots)
    print("model: %d triangles, %d parts, pods %s" % (tris, nparts, ", ".join(info["pods"])))
    with open(os.path.join(OUT, ITEM + ".toml"), "w", encoding="utf-8", newline="\n") as f:
        f.write(item_toml(info))
    with open(os.path.join(OUT, MESH + "_rig.toml"), "w", encoding="utf-8", newline="\n") as f:
        f.write(rig_toml(info))
    with open(os.path.join(OUT, "mod.toml"), "w", encoding="utf-8", newline="\n") as f:
        f.write(MOD_TOML)
    with open(os.path.join(OUT, "bigdig_paver_step.luau"), "w", encoding="utf-8", newline="\n") as f:
        f.write(STEP)
    with open(os.path.join(OUT, "bigdig_paver_render.luau"), "w", encoding="utf-8", newline="\n") as f:
        f.write(render_luau(info))
    sounds = ["engine_dozer_%d.wav" % i for i in range(1, 5)] + ["dozer_start.wav", "relief_valve_hiss.wav", "horn_2.wav"]
    sounds += ["track_hit_%d.wav" % i for i in range(1, 25)] + ["track_bed_%d.wav" % i for i in range(1, 5)]
    for s in sounds:
        shutil.copyfile(os.path.join(DOZER, s), os.path.join(OUT, s))

    r = subprocess.run([sys.executable, "-I", os.path.join(ZIP, "tools", "mod_build.py"), OUT], capture_output=True, text=True)
    print("mod_build:", (r.stdout + r.stderr).strip())
    if r.returncode:
        sys.exit(1)
    os.remove(glb)     # the game reads the .mesh; the GLB is made again on every run
    r = subprocess.run(["uv", "run", os.path.join(ZIP, "tools", "mod_walk.py"), OUT, "--skip", "^(shoe_|auger_|ps_|pi_|gauge_)"],
                       capture_output=True, text=True)
    print("mod_walk:", (r.stdout + r.stderr).strip()[-1500:])
    if r.returncode:
        sys.exit(1)
    r = subprocess.run([sys.executable, "-I", os.path.join(LOADER_TOOLS, "dt_check.py"), OUT], capture_output=True, text=True)
    print("dt_check:", (r.stdout + r.stderr).strip())


if __name__ == "__main__":
    main()
