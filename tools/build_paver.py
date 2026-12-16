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
VERSION = 4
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
TW = 0.25                  # half the track width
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
            # track pod: side plates inside the loop, a top cover between the idlers
            frame.span(D, DARK, (x - 0.19, HUB - 0.20, zc - A), (x + 0.19, HUB + 0.22, zc + A))
            frame.span(P, WHITE, (x - 0.20, HUB - 0.05, zc - A - 0.05), (x + 0.20, HUB + 0.18, zc + A + 0.05))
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
    frame.span(D, DARK, (2.20, DECK_Y, 1.75), (3.10, DECK_Y + 0.95, 2.15))
    desk = norm((0, 0.6, -0.8))
    frame.box(D, DARK, (2.65, DECK_Y + 1.05, 1.88), (0.50, 0.03, 0.28), ((1, 0, 0), norm((0, 0.8, 0.6)), norm((0, -0.6, 0.8))))
    frame.box(GL, GLASS, (2.65, DECK_Y + 1.09, 1.86), (0.22, 0.012, 0.13), ((1, 0, 0), norm((0, 0.8, 0.6)), norm((0, -0.6, 0.8))))
    for i in range(6):
        frame.cyl(R, RED if i == 0 else STEEL, (2.25 + i * 0.09, DECK_Y + 1.07, 1.70), (2.25 + i * 0.09, DECK_Y + 1.11, 1.68), 0.022, 8)
    # seat
    frame.span(D, DARK, (2.40, DECK_Y, 0.95), (2.90, DECK_Y + 0.42, 1.35))
    frame.span(R, RUBBER, (2.35, DECK_Y + 0.42, 0.90), (2.95, DECK_Y + 0.55, 1.40))
    frame.box(R, RUBBER, (2.65, DECK_Y + 0.90, 0.92), (0.30, 0.38, 0.06), ((1, 0, 0), norm((0, 1, -0.15)), norm((0, 0.15, 1))))
    # canopy on four posts
    for (x, z) in ((1.55, -0.25), (3.85, -0.25), (1.55, 2.45), (3.85, 2.45)):
        frame.span(P, WHITE, (x - 0.05, DECK_Y, z - 0.05), (x + 0.05, 3.00, z + 0.05))
    frame.span(P, WHITE, (1.45, 3.00, -0.35), (3.95, 3.10, 2.55))
    frame.span(D, DARK, (1.50, 2.96, -0.30), (3.90, 3.00, 2.50))
    # beacon and work lights on the canopy
    frame.cyl("beacon", (1.0, 0.55, 0.05), (2.70, 3.10, 1.10), (2.70, 3.28, 1.10), 0.09, 12)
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

    # --- rig parts: idlers, rollers and shoes, children of the frame
    wheels, shoes = [], []
    for side, sx in ((1, 1), (-1, -1)):
        x = sx * XT
        n = 0
        for zc in (ZF, ZR):
            for z in (zc - A, zc + A):
                w = Part("wheel_%s_%d" % ("l" if side > 0 else "r", n), (x, HUB, z), frame); n += 1
                w.cyl(S, STEEL, (x - 0.17, HUB, z), (x + 0.17, HUB, z), RP - 0.06, 20)
                w.cyl(D, DARK, (x - 0.19, HUB, z), (x + 0.19, HUB, z), 0.10, 10)
                for k in range(4):     # spokes so the turn shows
                    a = math.pi * k / 4
                    w.box(D, DARK, (x + 0.175 * sx, HUB, z), (0.01, 0.24, 0.035),
                          ((1, 0, 0), (0, math.cos(a), math.sin(a)), (0, -math.sin(a), math.cos(a))))
                wheels.append((w.name, side, RP - 0.06))
            for dz in (-0.30, 0.0, 0.30):
                ry = HUB - RP + 0.06 + 0.10
                w = Part("wheel_%s_%d" % ("l" if side > 0 else "r", n), (x, ry, zc + dz), frame); n += 1
                w.cyl(S, STEEL, (x - 0.15, ry, zc + dz), (x + 0.15, ry, zc + dz), 0.10, 12)
                w.box(D, DARK, (x + 0.155 * sx, ry, zc + dz), (0.01, 0.08, 0.02))
                wheels.append((w.name, side, 0.10))
    pts = loop_points()
    length = sum(math.dist(pts[i], pts[(i + 1) % len(pts)]) for i in range(len(pts)))
    nshoe = int(round(length / PITCH))
    for side, sx in ((1, 1), (-1, -1)):
        x = sx * XT
        for i in range(nshoe):
            ph = (i + 0.5) * length / nshoe
            z, y = loop_at(pts, ph)
            s = Part("shoe_%s_%03d" % ("l" if side > 0 else "r", i), (x, y, z), frame)
            s.span(D, DARK, (x - TW, y, z - 0.085), (x + TW, y + 0.06, z + 0.085))     # the plate, inward
            s.span(D, DARK, (x - TW, y - 0.04, z - 0.02), (x + TW, y, z + 0.02))       # the grouser, outward
            shoes.append((s.name, side, ph))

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
    return roots, dict(wheels=wheels, shoes=shoes, path=pts, length=length, tow=tow, augers=augers)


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
            hull_shapes.append("{ box = [0.25, 0.30, %.3f], at = [%.3f, %.3f, %.3f] }" % (A + RP - 0.05, x, HUB + 0.02, zc))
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
log = {{ value = 1, min = 0, max = 1 }}                      # 1: paving lines in mods\\modloader.log every few seconds

[model]
file = "{MESH}.mesh"
walk = "{MESH}.walk.toml"
rig = "{MESH}_rig.toml"
axes = ["left", "up", "forward"]
color = [1.0, 0.804, 0.067]
trim = [0.19, 0.19, 0.19]
station_color = [0.16, 0.16, 0.17]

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
  {{ box = [0.03, {(-0.55 - G) / 2:.3f}, 1.30], at = [{HALF_W + 0.04:.2f}, {(-0.55 + G) / 2:.3f}, 0.90], ground = false }},
  {{ box = [0.03, {(-0.55 - G) / 2:.3f}, 1.30], at = [{-HALF_W - 0.04:.2f}, {(-0.55 + G) / 2:.3f}, 0.90], ground = false }},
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
lateral_friction = 1.0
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
rimpull = 420000
top_speed = 1.0
stroke_s = 0.8
brake_rise_s = 0.15
pivot_speed = 0.12
turn_speed = 0.20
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
positions = [0.15, 0.4, 1.0]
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
    out = ["# Belt shoes on one loop per side that runs round both track pods: along each pod's bottom, round its idlers and",
           "# over its top, and between the pods hidden up the legs and through the side beam.",
           "[path]", "points = [%s]" % pts, "length = %.6f" % info["length"], ""]
    for name, side, ph in info["shoes"]:
        out += ["[[track]]", 'node = "%s"' % name, "side = %d" % side, "phase_m = %.6f" % ph, ""]
    for name, side, r in info["wheels"]:
        out += ["[[wheel]]", 'node = "%s"' % name, "side = %d" % side, "radius_m = %.3f" % r, ""]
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
-- With Paving on, the engine running and the machine creeping forward, two lines across the paving kit edit the
-- ground through the mod loader's extended Luau:
--   * at the pan's trailing edge, ground standing over the slab's base is dug down to it (terrain.dig), and concrete
--     is laid on it up to the pan's own height, the slab's top (terrain.fill with the site's concrete).
-- Only relative edits: terrain.flatten dug holes in the first tests.
-- Each 0.25 m cell of the site is edited once by each line; the edits wait in a queue so a tick never sends more
-- than tune.max_edits. The slab's top follows the pan (the mould lift sets it); with the grade lock on it holds the
-- height the pan had when the lock went on, so a pad comes out level.
--
-- The site's concrete has no fixed number (each site numbers its own materials), so the first time it paves the
-- script finds it: it reads concrete off the ground if there is any under the line, else it lays little test dabs
-- of each number in turn under the pan, reads back which one is concrete, and paves from then on. The dabs are
-- paved over.

local MOULD_O = { x = 0.0, y = -0.90, z = 0.35 }     -- the mould body's origin at rest (item frame)
local PAN_Y = -1.30                                  -- the pan's underside at rest
local LAY_Z = -0.25                                  -- the pan's trailing edge
local CUT_Z = 2.05                                   -- the spreader plow
local CANDIDATES = { 7, 8, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15, 0 }

local mould = machine.body("mould")
local hasTerrain = terrain ~= nil and terrain.fill ~= nil and terrain.dig ~= nil and terrain.height ~= nil

local concreteId: number? = nil
local probing = false
local probeNext = 1
local probes = {}            -- { id, x, y, z, at }
local frontDone, rearDone = {}, {}
local doneCount = 0
local frontQ, rearQ = {}, {}
local frontHead, rearHead = 1, 1
local laidM3 = 0
local cellsLaid = 0
local wasPaving = false
local lockOn = false
local lockY = 0
local warned = {}
local showWait = 0
local logWait = 0
local checks = {}            -- cells laid a while ago, to read back for the log
local clock = 0
local datum = 0              -- terrain.height minus the bodies' y at the same place: the two may not share a zero
local datumLogged = false
local lockPending = false
local skipped = 0

local function log(...)
    if tune.log >= 0.5 and loader ~= nil and loader.log ~= nil then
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

-- A point in the mould body's frame (item axes, about its origin) to the site.
local function toWorld(lx: number, ly: number, lz: number)
    local p = mould:position()
    local u = mould:up()
    local f = mould:forward()
    local r = mould:right()
    -- +x is the machine's left, the opposite of right()
    return p.x - r.x * lx + u.x * ly + f.x * lz,
           p.y - r.y * lx + u.y * ly + f.y * lz,
           p.z - r.z * lx + u.z * ly + f.z * lz
end

-- How far the terrain's heights stand over the bodies' positions: the ground under the mould read both ways.
local function calibrate()
    local p = mould:position()
    local th = terrain.height(p.x, p.z)
    local over = mould:height()
    if th ~= nil and over ~= nil then
        datum = th - (p.y - over)
        if not datumLogged then
            datumLogged = true
            local hp = machine.body("hull"):position()
            log(string.format("datum: mould at y %.3f, %.3f over the ground, terrain there %.3f: offset %.3f; hull y %.3f, %.3f over",
                p.y, over, th, datum, hp.y, machine.body("hull"):height()))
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

-- Looks for the concrete id: off the ground under the line, then by test dabs. True once known.
local function resolve(): boolean
    if concreteId ~= nil then return true end
    -- read back the dabs laid at least 8 ticks ago
    local keep = {}
    for _, pb in probes do
        if clock - pb.at >= 8 then
            local name, id = materialAt(pb.x, pb.y, pb.z)
            if name == "concrete" and id ~= nil then
                concreteId = id
                log("concrete is material", id, "on this site (test dab)")
                return true
            end
        else
            table.insert(keep, pb)
        end
    end
    probes = keep
    -- concrete already on the ground under the pan's edge?
    for k = -3, 3 do
        local x, _, z = toWorld(k * 1.0, PAN_Y - MOULD_O.y, LAY_Z - MOULD_O.z)
        local h = terrain.height(x, z)
        if h ~= nil then
            local name, id = materialAt(x, h - 0.05, z)
            if name == "concrete" and id ~= nil then
                concreteId = id
                log("concrete is material", id, "on this site (read off the ground)")
                return true
            end
        end
    end
    -- one more dab a tick, spread along the pan's edge
    if probeNext <= #CANDIDATES then
        local id = CANDIDATES[probeNext]
        local lx = -3.0 + ((probeNext - 1) % 13) * 0.5
        local x, _, z = toWorld(lx, PAN_Y - MOULD_O.y, LAY_Z + 0.4 - MOULD_O.z)
        local h = terrain.height(x, z)
        if h ~= nil then
            terrain.fill(x, z, 0.15, 0.05, id)
            table.insert(probes, { id = id, x = x, y = h + 0.025, z = z, at = clock })
        end
        probeNext += 1
    elseif #probes == 0 then
        warnOnce("noconcrete", "Paver: this site has no concrete material")
    end
    return false
end

-- Queues the cells under one line across the kit at lz (mould frame); top is the slab's top there.
local function sample(lz: number, rear: boolean)
    local half = tune.slab_width / 2
    local step = math.min(0.2, tune.cell * 0.8)
    local n = math.max(1, math.ceil((2 * half - 2 * step) / step))
    local ly = PAN_Y - MOULD_O.y
    for i = 0, n do
        local lx = -half + step + (2 * half - 2 * step) * i / n
        local x, y, z = toWorld(lx, ly, lz - MOULD_O.z)
        local top = lockOn and lockY or (y + datum)
        local key, cx, cz = cellOf(x, z)
        if rear then
            if not rearDone[key] then
                rearDone[key] = true
                doneCount += 1
                table.insert(rearQ, { cx, cz, top })
            end
        else
            if not frontDone[key] then
                frontDone[key] = true
                doneCount += 1
                table.insert(frontQ, { cx, cz, top - tune.slab_thickness })
            end
        end
    end
end

-- The game's edits are soft-edged circles that overlap their neighbours, so a cell's dig or fill raises the
-- ground on average by more (or less) than asked. kFill and kDig are learned from the volumes the game reports:
-- the average change over a cell per metre asked. Only relative edits (dig, fill): flatten dug holes.
local kFill, kDig = 1.5, 1.5

local function work()
    local budget = tune.max_edits
    local r = tune.edit_radius
    local area = tune.cell * tune.cell
    frontQ, frontHead = {}, 1
    if concreteId == nil then return end
    while budget >= 2 and rearHead <= #rearQ do
        local q = rearQ[rearHead]
        rearQ[rearHead] = nil
        rearHead += 1
        local top = q[3]
        local base = top - tune.slab_thickness
        local h = terrain.height(q[1], q[2])
        if h == nil then continue end
        if top - h > 1.0 or h - base > 1.0 then
            skipped += 1
            if skipped == 1 or skipped % 200 == 0 then
                log(string.format("skipped %d cells: the slab top %.2f is %.2f m from the ground %.2f", skipped, top, top - h, h))
            end
            budget -= 1
            continue
        end
        local cut = h - base
        local floor = h
        if cut > 0.01 then
            local ask = math.min(1.2, cut / kDig)
            local v = terrain.dig(q[1], q[2], r, ask)
            if v ~= nil and v > 0 and ask > 0.02 then
                kDig = math.clamp(kDig * 0.9 + 0.1 * (v / (ask * area)), 0.3, 6)
            end
            floor = base
        end
        local need = top - floor
        if need > 0.01 then
            local ask = math.min(1.2, need / kFill)
            local v = terrain.fill(q[1], q[2], r, ask, concreteId)
            if v ~= nil and v > 0 then
                laidM3 += v
                if ask > 0.02 then
                    kFill = math.clamp(kFill * 0.9 + 0.1 * (v / (ask * area)), 0.3, 6)
                end
            end
        end
        cellsLaid += 1
        if cellsLaid % 97 == 0 and #checks < 8 then
            table.insert(checks, { x = q[1], z = q[2], top = top, at = clock })
        end
        budget -= 2
    end
    if rearHead > #rearQ then rearQ, rearHead = {}, 1 end
end

local function readBack()
    local keep = {}
    for _, c in checks do
        if clock - c.at >= 30 then
            local h = terrain.height(c.x, c.z)
            local name = h and materialAt(c.x, h - 0.04, c.z)
            log(string.format("check at (%.2f, %.2f): top %.3f, ground %.3f, %s", c.x, c.z, c.top, h or -999, tostring(name)))
        else
            table.insert(keep, c)
        end
    end
    checks = keep
end

function step(dt)
    clock += 1
    local paveOn = machine.lever("pave") >= 0.5
    local lockLever = machine.lever("grade_lock") >= 0.5
    local lift = machine.joint("mould_lift")

    -- the grade lock takes the pan's height at its trailing edge's middle when it goes on
    if hasTerrain then calibrate() end
    if lockLever and not lockOn and not lockPending then
        lockPending = true
    elseif not lockLever and (lockOn or lockPending) then
        lockOn, lockPending = false, false
        machine.toast("Grade lock off: the slab follows the pan")
    end
    if lockPending and lift < 0.25 then
        local _, y, _ = toWorld(0, PAN_Y - MOULD_O.y, LAY_Z - MOULD_O.z)
        lockY = y + datum
        lockOn, lockPending = true, false
        machine.toast(string.format("Grade lock on: slab top held at %.2f m", lockY))
        log(string.format("grade lock at %.3f (pan y %.3f + offset %.3f)", lockY, y, datum))
    end

    local paving = paveOn and machine.running() and machine.forward_speed() > 0.01 and lift < 0.25
    if paveOn and not wasPaving then
        if not hasTerrain then
            warnOnce("noloader", "Paving needs the mod loader's extended Luau")
        elseif loader ~= nil and loader.is_host ~= nil and not loader.is_host() then
            warnOnce("guest", "Paving works only on the host's game")
        else
            machine.toast(string.format("Paving on: %.1f m x %.2f m", tune.slab_width, tune.slab_thickness))
            local _, y, _ = toWorld(0, PAN_Y - MOULD_O.y, LAY_Z - MOULD_O.z)
            local p = mould:position()
            log(string.format("paving on: width %.2f, thickness %.2f, lift %.2f, pan edge y %.3f (+ offset %.3f), terrain under the mould %.3f",
                tune.slab_width, tune.slab_thickness, lift, y, datum, terrain.height(p.x, p.z) or -999))
            local f, r = mould:forward(), mould:right()
            log(string.format("mould at (%.2f, %.2f, %.2f), forward (%.2f, %.2f, %.2f), right (%.2f, %.2f, %.2f)",
                p.x, p.y, p.z, f.x, f.y, f.z, r.x, r.y, r.z))
            for _, lz in { CUT_Z, MOULD_O.z, LAY_Z } do
                local row = {}
                for k = -3, 3 do
                    local x, yy, z = toWorld(k * 1.2, PAN_Y - MOULD_O.y, lz - MOULD_O.z)
                    table.insert(row, string.format("(%.1f,%.1f) pan %.2f ground %.2f", x, z, yy + datum, terrain.height(x, z) or -999))
                end
                log(string.format("across at z %.2f: %s", lz, table.concat(row, "; ")))
            end
        end
    elseif not paveOn and wasPaving then
        log(string.format("paving off: %d cells, %.1f m3 laid so far", cellsLaid, laidM3))
    end
    wasPaving = paveOn

    if hasTerrain and (loader == nil or loader.is_host == nil or loader.is_host()) then
        if paving then
            sample(LAY_Z, true)
            if concreteId == nil then
                probing = true
                resolve()
            end
        end
        if #rearQ >= rearHead then
            work()
        end
        readBack()
        if doneCount > 60000 then
            frontDone, rearDone, doneCount = {}, {}, 0
        end
    end

    -- a line on the driver's screen
    showWait -= dt
    if showWait <= 0 and loader ~= nil and loader.show ~= nil then
        showWait = 0.25
        local state
        if not paveOn then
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
        pcall(loader.show, "bigdig_paver", string.format("%s | %s | %s | %.1f m3 laid", state, slab, grade, laidM3), 0.5)
    end

    logWait -= dt
    if logWait <= 0 then
        logWait = 5
        if paving then
            log(string.format("paving: speed %.2f m/s, %d cells laid, %.1f m3, queue %d, concrete %s, fill x%.2f, dig x%.2f, %d skipped",
                machine.forward_speed(), cellsLaid, laidM3, #rearQ - rearHead + 1, tostring(concreteId), kFill, kDig, skipped))
        end
    end
end
'''

RENDER = r'''-- Big Dig Slipform Paver: the spreader augers turn while the engine runs and the mould is down (render script, on
-- every game that has the machine).
local left = machine.part("auger_l")
local right = machine.part("auger_r")
local angle = 0

function render(dt)
    if machine.running() and machine.joint("mould_lift") < 0.25 then
        angle = (angle + dt * 200) % 360
        left:turn(angle)
        right:turn(-angle)
    end
end
'''


# ---------------------------------------------------------------------------------------------------------------
def main():
    os.makedirs(OUT, exist_ok=True)
    roots, info = build_model()
    glb = os.path.join(OUT, MESH + ".glb")
    tris, nparts = write_glb(glb, roots)
    print("model: %d triangles, %d parts, %d shoes a side on a %.2f m loop, %d wheels" % (
        tris, nparts, len(info["shoes"]) // 2, info["length"], len(info["wheels"])))
    with open(os.path.join(OUT, ITEM + ".toml"), "w", encoding="utf-8", newline="\n") as f:
        f.write(item_toml(info))
    with open(os.path.join(OUT, MESH + "_rig.toml"), "w", encoding="utf-8", newline="\n") as f:
        f.write(rig_toml(info))
    with open(os.path.join(OUT, "mod.toml"), "w", encoding="utf-8", newline="\n") as f:
        f.write(MOD_TOML)
    with open(os.path.join(OUT, "bigdig_paver_step.luau"), "w", encoding="utf-8", newline="\n") as f:
        f.write(STEP)
    with open(os.path.join(OUT, "bigdig_paver_render.luau"), "w", encoding="utf-8", newline="\n") as f:
        f.write(RENDER)
    sounds = ["engine_dozer_%d.wav" % i for i in range(1, 5)] + ["dozer_start.wav", "relief_valve_hiss.wav", "horn_2.wav"]
    sounds += ["track_hit_%d.wav" % i for i in range(1, 25)] + ["track_bed_%d.wav" % i for i in range(1, 5)]
    for s in sounds:
        shutil.copyfile(os.path.join(DOZER, s), os.path.join(OUT, s))

    r = subprocess.run([sys.executable, "-I", os.path.join(ZIP, "tools", "mod_build.py"), OUT], capture_output=True, text=True)
    print("mod_build:", (r.stdout + r.stderr).strip())
    if r.returncode:
        sys.exit(1)
    os.remove(glb)     # the game reads the .mesh; the GLB is made again on every run
    r = subprocess.run(["uv", "run", os.path.join(ZIP, "tools", "mod_walk.py"), OUT, "--skip", "^(shoe_|wheel_|auger_)"],
                       capture_output=True, text=True)
    print("mod_walk:", (r.stdout + r.stderr).strip()[-1500:])
    if r.returncode:
        sys.exit(1)
    r = subprocess.run([sys.executable, "-I", os.path.join(LOADER_TOOLS, "dt_check.py"), OUT], capture_output=True, text=True)
    print("dt_check:", (r.stdout + r.stderr).strip())


if __name__ == "__main__":
    main()
