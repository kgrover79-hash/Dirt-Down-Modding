"""The 2.7 m concrete paver, made from the 7.3 m one: python tools/paver_narrow.py <source mod folder> <output folder>

The four crawlers stand ahead of the paving kit, inside the 2.7 m it paves, so none of them drives on fresh concrete. The cab,
the engine and the tank stand in a line on a narrow frame, the kit hangs behind under an overhang. The paving code is the big
paver's, moved back by S and made for the width."""
import os, re, shutil, struct, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mesh_io
import prune_paint
from add_driver import box

ITEM, W = "concrete_paver_narrow", 2.7
H = W / 2
S = 5.1                                  # m the paving kit moves back
XC, ZC, HUB = 1.0, 1.7, -1.20            # the crawlers' pivots
AXLES = (0.62, 0.0, -0.62)
CORNERS = (("fl", 1, 1), ("fr", -1, 1), ("rl", 1, -1), ("rr", -1, -1))
CAB, ENG, TANK = np.array([-2.65, 0, 0.5]), np.array([0, 0, -0.45]), np.array([2.70, 0.02, -2.75])
V = np.dtype([("p", "<3f4"), ("n", "<3f4"), ("c", "u1", 4)])
YEL, DARK, STEEL = (255, 205, 17), (50, 50, 52), (140, 143, 148)
AX = ((1.0, 0, 0), (0, 1.0, 0), (0, 0, 1.0))


def rd(d, f): return open(os.path.join(d, f), encoding="utf-8").read()
def wr(s, d, f): open(os.path.join(d, f), "w", encoding="utf-8", newline="\n").write(s)
def once(s, a, b, n=1):
    assert s.count(a) == n, (s.count(a), a[:90])
    return s.replace(a, b)
def cut(s, a, b, new):
    assert s.count(a) == 1, (s.count(a), a[:80])
    i = s.index(a); j = s.index(b, i)
    return s[:i] + new + s[j:]


def pieces(v, idx):
    """Each triangle's loose piece: triangles that share a point belong together."""
    a = np.frombuffer(v, V); _, q = np.unique(np.round(a["p"] * 2000).astype(int), axis=0, return_inverse=True); q = q.ravel()
    t = np.array(idx).reshape(-1, 3); r = np.arange(q.max() + 1)
    while True:
        m, o = r[q[t]].min(1), r.copy()
        for k in range(3): np.minimum.at(r, q[t[:, k]], m)
        r = r[r]
        if (r == o).all(): return a, t, r[q[t[:, 0]]]


def remade(v, idx, rule, slot, area, origin):
    """The primitive with every loose piece put through rule(points, lo, hi, slot, area) -> new points, or None to leave it out."""
    a, t, lab = pieces(v, idx); vs, ix, n = [], [], 0
    for c in np.unique(lab):
        tri = t[lab == c]; u, inv = np.unique(tri, return_inverse=True)
        b = a[u].copy(); p = b["p"] + origin
        q = rule(p, p.min(0), p.max(0), slot, area)
        if q is None: continue
        b["p"] = q - origin; vs.append(b.tobytes()); ix += (inv.reshape(-1) + n).tolist(); n += len(u)
    return b"".join(vs), ix


def in_cab(lo, hi): return lo[0] > 1.35 and hi[0] < 4.0 and lo[1] > 0.55 and lo[2] > -0.55 and hi[2] < 2.80


def frame_rule(p, lo, hi, slot, area):
    c = (lo + hi) / 2; q = p.copy(); far = max(-lo[0], hi[0])
    if c[2] < -3.3 or far > 4.75: return None                                         # the curing cart; ladder and sensor arms
    if in_cab(lo, hi): return q + CAB
    if lo[1] > 0.55:
        if far < 1.35:                                                                # the engine, and no box under the cab
            return None if c[2] > 0.5 else q + ENG
        if hi[0] < -1.2 and lo[0] > -3.85 and hi[2] < -0.15 and lo[2] > -2.2: return q + TANK
        return None                                                                   # hand rails and lockers
    if min(abs(lo[0]), abs(hi[0])) > 3.7 and lo[0] * hi[0] > 0:                       # side beams and legs
        if hi[1] > 0.75 and lo[1] > 0.3: return None                                  # hoses over the legs
        q[:, 0] -= np.sign(c[0]) * (4.3 - XC)
        q[:, 1] = np.minimum(q[:, 1], 0.58)
        if abs(c[2]) > 1.75: q[:, 2] -= np.sign(c[2]) * (2.7 - ZC)
        return q
    if lo[0] < -1.25 and hi[0] > 1.25:
        if hi[0] + lo[0] > 0.6 or hi[0] + lo[0] < -0.6: return None
        q[:, 0] *= 1.28 / far if far < 3 else 1.28 / 4.6
        if far > 3: q[:, 0] *= 4.6 / far
        return q
    return q if far < 1.25 and area is None else None


def mould_rule(p, lo, hi, slot, area):
    c = (lo + hi) / 2; q = p.copy(); far = max(-lo[0], hi[0])
    if c[2] < -2.06 or hi[1] > 0.02: return None
    if lo[0] < -3.0 and hi[0] > 3.0: q[:, 0] *= H / 3.65
    elif min(abs(lo[0]), abs(hi[0])) > 3.25: q[:, 0] -= np.sign(c[0]) * (3.65 - H)
    elif far > 1.27: return None
    return q - [0, 0, S]


def narrow_x(p, lo, hi, slot, area):
    q = p.copy(); q[:, 0] *= H / 3.65; return q


def model(src, out):
    m = mesh_io.read_mesh(src); P = m["parts"]; name = [p[0] for p in P]; ix = {n: i for i, n in enumerate(name)}
    par = [p[1] for p in P]
    def root(i):
        while par[i] >= 0 and name[par[i]] not in ("frame", "mould"): i = par[i]
        return name[i]
    world = []
    for i, p in enumerate(P): world.append(np.array(p[2], float) + (world[par[i]] if par[i] >= 0 else 0))
    gone, newname = set(), {}
    for i, n in enumerate(name):
        r = root(i)
        if re.match(r"wand_|cart_|spray_c_", r): gone.add(i)
        for pre, a, b in (("vib_", 5, 9), ("spray_m_", 4, 9)):
            k = re.match(pre + r"(\d\d)(.*)", n)
            if k:
                if a <= int(k[1]) <= b: newname[i] = "%s%02d%s" % (pre, int(k[1]) - a, k[2])
                else: gone.add(i)
    # the pieces of the frame and the mould
    for k, (p, slot, area) in enumerate(m["prims"]):
        n, r = name[p], root(p); v, idx = m["verts"][k], m["idx"][k]
        rule = frame_rule if n == "frame" else mould_rule if n == "mould" else None
        if rule: m["verts"][k], m["idx"][k] = remade(v, idx, rule, slot, area, world[p])
        elif r[:3] == "pod":                                                          # crawlers half as wide
            a = np.frombuffer(v, V).copy(); sx = 1 if r[5] == "l" else -1
            x = a["p"][:, 0] + world[p][0] - sx * 4.3
            a["p"][:, 0] = (x - 0.15 * sx) * 0.5; m["verts"][k] = a.tobytes()
        elif n in ("auger_l", "auger_r", "tamper"):
            a = np.frombuffer(v, V).copy(); a["p"][:, 0] = (a["p"][:, 0] + world[p][0]) * H / 3.65 - (world[p][0] * H / 3.65); m["verts"][k] = a.tobytes()
        elif n in ("guide_arm_l", "guide_arm_r"):
            a = np.frombuffer(v, V).copy(); a["p"][:, 0] *= 0.65; m["verts"][k] = a.tobytes()
    # where the parts stand
    for i, n in enumerate(name):
        o, w, pn = P[i][2], world[i], name[par[i]] if par[i] >= 0 else None
        if n[:4] == "pod_" and pn == "frame":
            sx, sz = (1 if n[5] == "l" else -1), (1 if n[4] == "f" else -1); o[0], o[2] = sx * XC, sz * ZC
        elif re.match(r"(ps|pi)_..", n) and pn[:3] == "pod": o[0] = 0.0
        elif n.startswith("hubpin_"):
            k = int(n[7:]); t, sx, sz = CORNERS[k // 3]; o[0], o[2] = sx * XC, sz * ZC + AXLES[k % 3]
        elif n in ("shoe_l", "shoe_r"): o[0] = XC if n[-1] == "l" else -XC
        elif re.match(r"gauge_lt_(front|tail)_.$", n): o[0] = 0.95 if o[0] > 0 else -0.95
        elif n.startswith("gauge_bcn_tank_") and pn == "frame": o[:] = [float(x) for x in w + TANK]
        elif n == "rain_cap": o[2] += float(ENG[2])
        elif pn == "frame" and in_cab(w - 0.001, w + 0.001): o[:] = [float(x) for x in w + CAB]
        elif n == "mould": pass
        elif n in ("auger_l", "auger_r", "tamper"): o[0] *= H / 3.65; o[2] -= S
        elif re.match(r"gauge_lt_plow_.$", n): o[0] = 0.9 if o[0] > 0 else -0.9; o[2] -= S
        elif pn == "mould": o[2] -= S
        elif n in ("guide_arm_l", "guide_arm_r"): o[0] = 0.35 if n[-1] == "l" else -0.35; o[2] = 3.22
        elif n in ("guide_chain_l", "guide_chain_r"): o[0] *= 0.65
    f, mo = ix["frame"], ix["mould"]; mw = world[mo]
    def fbox(c, h, col=DARK, slot=0): box(m, f, 1 if col is DARK else slot, (255, 255, 255) if col is DARK else col, c, h, AX)   # slot 1: the trim
    paint = next(np.frombuffer(v, V)["c"][0][:3].tolist() for (p, s, a), v in zip(m["prims"], m["verts"]) if name[p] == "frame" and s == 0 and a is None and v)
    Y = tuple(paint)
    fbox((0, 0.55, 2.80), (1.26, 0.05, 0.32), Y)                                       # the cab's sill
    for sx in (1, -1):
        fbox((sx * 1.19, 0.69, -4.15), (0.09, 0.12, 2.15), Y)                          # the overhang's beams
        fbox((sx * 1.19, 0.535, -2.60), (0.09, 0.04, 0.40), Y)
        for z in (-4.25, -5.55): fbox((sx * 1.19, 0.76, z), (0.13, 0.24, 0.13), Y)     # the mould's lifting posts' sleeves
        for z in (-5.05, -6.22): fbox((sx * 1.24, 1.33, z), (0.02, 0.53, 0.02), Y)     # hand rails at the back
        for y in (1.34, 1.85): fbox((sx * 1.24, y, -5.635), (0.02, 0.02, 0.605), Y)
    for z in (-3.05, -6.25): fbox((0, 0.69, z), (1.10, 0.10, 0.06), Y)
    for y in (1.34, 1.85): fbox((0, y, -6.22), (1.24, 0.02, 0.02), Y)
    fbox((0, 0.80, -5.60), (1.10, 0.015, 0.62), STEEL, 3)                              # the finisher's platform
    fbox((0, 0.63, -3.95), (1.10, 0.03, 0.90), DARK)                                   # the tank's floor
    for sx in (1, -1):
        for z in (-4.25, -5.55): box(m, mo, 3, STEEL, (sx * 1.19 - mw[0], 0.02 - mw[1], z - mw[2]), (0.07, 0.62, 0.07), AX)
        box(m, mo, 0, Y, (sx * 1.19 - mw[0], -0.60 - mw[1], -4.90 - mw[2]), (0.10, 0.06, 0.95), AX)
    # the parts left, renumbered
    keep = [i for i in range(len(P)) if i not in gone]; at = {i: k for k, i in enumerate(keep)}
    out_m = dict(parts=[[newname.get(i, name[i]), at[par[i]] if par[i] >= 0 else -1, P[i][2], P[i][3]] for i in keep], prims=[], verts=[], idx=[])
    for (p, s, a), v, idx in zip(m["prims"], m["verts"], m["idx"]):
        if p in at and idx:
            out_m["prims"].append([at[p], s, a]); out_m["verts"].append(v); out_m["idx"].append(idx)
    mesh_io.write_mesh(out, out_m)


def moved(t, a, b): return once(t, "at = [%s]" % a, "at = [%s]" % b)


SHAPES = '''shape = [
  { box = [0.28, 0.225, 3.000], at = [1.000, 0.275, 0.0] },
  { box = [0.28, 0.225, 3.000], at = [-1.000, 0.275, 0.0] },
''' + "".join("  { box = [0.15, 0.55, 0.22], at = [%.3f, -0.45, %.3f] },\n  { box = [0.28, 0.20, 0.900], at = [%.3f, -0.950, %.3f] },\n" % (sx * XC, sz * ZC, sx * XC, sz * ZC) for _, sx, sz in CORNERS) + '''  { box = [1.25, 0.275, 0.25], at = [0.0, 0.325, 2.25] },
  { box = [1.25, 0.275, 0.25], at = [0.0, 0.325, -2.25] },
  { box = [1.25, 0.30, 2.00], at = [0.0, 0.30, 0.0] },
  { box = [1.20, 0.70, 1.35], at = [0.0, 1.30, -1.50] },
  { box = [1.28, 0.12, 2.15], at = [0.0, 0.69, -4.15] },
  { box = [1.00, 0.38, 0.85], at = [0.0, 1.05, -3.98] },
  { box = [1.28, 0.03, 1.50], at = [0.025, 0.63, 1.60] },
  { box = [1.25, 0.05, 1.45], at = [0.05, 3.05, 1.60] },
  { box = [0.45, 0.48, 0.20], at = [0.0, 1.14, 2.45] },
]

'''


def item(t):
    i = t.index('name = "Concrete Paver"')
    t = '''# Concrete Paver 2.7 m: the four-track paver for a narrow path, by the Realistic Gaming Crew.
# Made by tools/paver_narrow.py from the 7.3 m paver: see that file for what moved.
#
# The item's frame: +x left, +y up, +z forward, the origin 1.60 m over the ground the tracks stand on. The tracks run inside the
# width it paves and ahead of the paving kit, which hangs %.1f m farther back than the big paver's.

''' % S + t[i:]
    t = once(t, 'name = "Concrete Paver"\n', 'name = "Concrete Paver 2.7 m"\n')
    t = t.replace('"concrete_paver', '"' + ITEM)
    t = once(t, "slab_width = { value = 7.3, min = 1.0, max = 7.3 }", "slab_width = { value = 2.7, min = 1.0, max = 2.7 }")
    t = once(t, "crown = { value = 1.5,", "crown = { value = 0.0,")
    t = once(t, "mass = 38000\ncenter_of_mass = [0.0, 0.10, -0.30]\ninertia_box = [4.30, 1.20, 3.40]",
             "mass = 14000\ncenter_of_mass = [0.0, -0.30, 0.35]\ninertia_box = [1.60, 1.20, 3.60]")
    t = cut(t, "shape = [\n  { box = [0.30, 0.225, 3.000]", '[[body]]\nname = "mould"', SHAPES)
    t = once(t, 'origin = [0.000, -0.900, 0.350]\npart = "mould"\nmass = 6000', 'origin = [0.000, -0.900, 0.350]\npart = "mould"\nmass = 2500')
    a = t.index("# Every shape off the ground"); b = t.index("[[joint]]", a); sh = t[a:b]
    def shp(k):
        w, x, z = float(k[1]), float(k[4]), float(k[6])
        if w > 1: w *= H / 3.65
        else: x -= (3.65 - H) * (1 if x > 0 else -1)
        return "{ box = [%.3f, %s, %s], at = [%.3f, %s, %.3f]" % (w, k[2], k[3], x, k[5], z - S)
    t = t[:a] + re.sub(r"\{ box = \[([\d.]+), ([\d.]+), ([\d.]+)\], at = \[([-\d.]+), ([-\d.]+), ([-\d.]+)\]", shp, sh) + t[b:]
    t = once(t, "rate = 0.08\nrelief = 600000", "rate = 0.08\nrelief = 300000")
    for s, sx, y in (("l", 1, "0.860"), ("r", -1, "0.700")):
        t = once(t, "[%.3f, %s, 2.760]" % (sx * 1.65, y), "[%.3f, %s, 3.220]" % (sx * 0.35, y), 3)
    for n, sx, sz in CORNERS:
        for y in ("-0.900", "-1.200"): t = moved(t, "%.3f, %s, %.3f" % (sx * 4.3, y, sz * 2.7), "%.3f, %s, %.3f" % (sx * XC, y, sz * ZC))
        for dz in AXLES: t = moved(t, "%.3f, -0.9898, %.3f" % (sx * 4.45, sz * 2.7 + dz), "%.3f, -0.9898, %.3f" % (sx * XC, sz * ZC + dz))
    t = once(t, "width = 1.20\nmass = 300\n", "width = 0.60\nmass = 120\n")
    t = once(t, "inertia = 300\n", "inertia = 120\n")
    t = once(t, "torque = 21827", "torque = 9095"); t = once(t, "torque = 40000", "torque = 17000", 2)
    t = once(t, "within what 600 kW can push. 480 kN", "within what 250 kW can push. 200 kN"); t = once(t, "(the 600 kW is its law too", "(the 250 kW is its law too")
    t = once(t, "eye = [2.65, 1.99, 1.12]", "eye = [0.0, 1.99, 1.62]")
    t = once(t, 'at = [0.0, -1.300, 0.35], up = 1.5', 'at = [0.0, -1.300, %.2f], up = 1.5' % (0.35 - S))
    t = once(t, "width = 7.3 }", "width = 2.7 }")
    for x in ("2.200", "-2.200"):
        t = moved(t, x + ", 0.300, 2.680", x.replace("2.2", "0.9") + ", 0.300, 2.680"); t = moved(t, x + ", 0.300, -2.680", x.replace("2.2", "0.9") + ", 0.690, -6.320")
    for x, y, z in ((1.60, 2.92, 2.60), (3.80, 2.92, 2.60), (1.60, 2.92, -0.45), (3.80, 2.92, -0.45), (2.20, 2.92, -0.35), (3.20, 2.92, -0.35)):
        t = moved(t, "%.2f, %.2f, %.2f" % (x, y, z), "%.2f, %.2f, %.2f" % (x - 2.65, y, z + 0.5))
    for x in ("1.30", "-1.30"):
        for z in ("2.55", "-2.55"): t = moved(t, "%s, 0.38, %s" % (x, z), "%s, 0.38, %s" % (x.replace("1.30", "0.95"), z))
    t = moved(t, "0.60, 2.82, -0.70", "0.60, 2.82, -1.15")
    return t


def num(x): return ("%.3f" % x).rstrip("0").rstrip(".") if "." in "%.3f" % x else "%.3f" % x


def step(s):
    def r(a, b, n=1):
        nonlocal s; s = once(s, a, b, n)
    r("local LAY_Z = -0.25", "local LAY_Z = %.2f" % (-0.25 - S)); r("local CUT_Z = 2.05", "local CUT_Z = %.2f" % (2.05 - S))
    r("local WATCH_Z, WATCH_BACK, WATCH_EVERY = 3.4,", "local WATCH_Z, WATCH_BACK, WATCH_EVERY = %.1f," % (3.4 - S))
    M = "%.1f" % (1.0 - S)
    r("side * 3.4, 1.0)", "side * 1.15, %s)" % M); r("side * 3.0, 1.0)", "side * 0.85, %s)" % M); r("k * 1.13, 1.0)", "k * 0.38, %s)" % M)
    r("s * (3.9 + k * 0.5), 1.0)", "s * (1.6 + k * 0.5), %s)" % M); r("k * 0.5 + 5.3, true", "k * 0.5 + 2.3, true")
    r("toWorld(side * 3.2, panY(), 1.0)", "toWorld(side * 1.0, panY(), %s)" % M)
    r("    local old = 0.8\n    while old < 7 do", "    local old = 0.5\n    while old < 2.5 do")
    r("side * (3.6 - old), 1.0)", "side * (1.3 - old), %s)" % M); r("        old += 0.4\n", "        old += 0.25\n")
    r("math.max(0, 7.3 - old)", "math.max(0, 2.7 - old)"); r("kit.hold:cross_error() / 7.3", "kit.hold:cross_error() / 2.7")
    r("toWorld((i - 4) * 1.1, 0, WATCH_Z)", "toWorld((i - 4) * 0.38, 0, WATCH_Z)"); r("math.abs(row[21 + i]) < 3.4", "math.abs(row[21 + i]) < 1.2")
    r("* fw.z <= 1.0 then break end", "* fw.z <= %s then break end" % M)
    r("-kit.side * (2 + k) else k * 1.5", "-kit.side * (0.6 + 0.4 * k) else k * 0.5"); r("-kit.side * 2 else 0", "-kit.side * 0.7 else 0")
    r("{ 1, 2.7, ", "{ 1, 1.7, "); r("{ -1, 2.7, ", "{ -1, 1.7, "); r("{ 1, -2.7, ", "{ 1, -1.7, "); r("{ -1, -2.7, ", "{ -1, -1.7, ")
    r("pedal * 480, fore * 480", "pedal * 200, fore * 200")
    # with the pan down the crawlers turn the machine round its pan, so a curve is paved square to the pan's edge
    r("local cap = if lift < 0.25 then 35 else 60", "local down = lift < 0.25\n    local cap = if down then 50 else 60")
    r("local ahead = if steerMode == 1 then 2.7 elseif steerMode == 2 then -2.7 else 0", "local ahead = if steerMode == 1 then 1.7 elseif steerMode == 2 then -1.7 elseif down then -LAY_Z else 0")
    r("1 / (4.3 + (2.7 + math.abs(ahead))", "1 / (1.0 + (1.7 + math.abs(ahead))"); r("1 - c[1] * 4.3 * kit.bend", "1 - c[1] * 1.0 * kit.bend")
    r("side * (3.65 - o), lz)", "side * (1.35 - o), lz)"); r("if b > 7 then return 7.3 end", "if b > 2.4 then return 2.7 end")
    r("kit.lapAt(s, 4.65 + 0.25 * kit.lapRow)", "kit.lapAt(s, 4.35 + 0.25 * kit.lapRow)"); r("toWorld(s * 1.65, panY(), 5.3)", "toWorld(s * 0.35, panY(), 4.9)")
    r("local d = 2 - v", "local d = 1 - v"); r("(v < 1 or v > 3)", "(v < 0.4 or v > 1.8)")
    s = s.replace('"concrete_paver:"', '"%s:"' % ITEM)
    for w in ("7.3", "3.65", "4.3 ", "2.7 elseif", "3.4)"): assert w not in re.sub(r"--[^\n]*", "", s), w
    return s


def render(s):
    def r(a, b, n=1):
        nonlocal s; s = once(s, a, b, n)
    for n, sx, sz in CORNERS: r("x = %.2f, z = %.2f," % (sx * 4.3, sz * 2.7), "x = %.2f, z = %.2f," % (sx * XC, sz * ZC))
    r('numbered("vib_", 15,', 'numbered("vib_", 5,'); r('numbered("spray_m_", 14,', 'numbered("spray_m_", 6,')
    for k in ("local cureFans =", "local wands =", "local WAND_SIDE =", "local cartWheels =", "local tines =", "local tineDown =", "    cartWheels[1]", "    cartWheels[2]", "    local roll ="):
        assert len(re.findall(r"(?m)^%s[^\n]*\n" % re.escape(k), s)) == 1, k
        s = re.sub(r"(?m)^%s[^\n]*\n" % re.escape(k), "", s)
    r("local fansOn = { mist = false, cure = false }", "local fansOn = { mist = false }")
    s = re.sub(r"    for i, w in wands do\n.*?\n    end\n", "", s, count=1, flags=re.S)
    r("local mistOn, cureOn = swMist and running, paving", "local mistOn = swMist and running")
    s, n = re.subn(r"    if cureOn ~= fansOn\.cure then\n.*?\n    end\n", "", s, count=1, flags=re.S); assert n == 1
    s, n = re.subn(r"    local want = if paving then 1 else 0\n.*?\n    put\(tines,[^\n]*\n", "", s, count=1, flags=re.S); assert n == 1
    Z = lambda z: "%.2f" % (z - S)
    r("    local LAY_Z = -0.25", "    local LAY_Z = " + Z(-0.25)); r("    local CUT_Z = 2.05", "    local CUT_Z = " + Z(2.05)); r("local PROBE_Z = 2.40", "local PROBE_Z = " + Z(2.40))
    r("toWorld(k * 1.0, panY(), LAY_Z)", "toWorld(k * 0.35, panY(), LAY_Z)")
    r("local lx = -3.375 + (probeNext - 1) * 0.45", "local lx = -1.125 + (probeNext - 1) % 6 * 0.45")
    r("toWorld(lx, panY(), LAY_Z + 0.4)", "toWorld(lx, panY(), LAY_Z + 0.4 + (probeNext - 1) // 6 * 0.45)")
    r("kit.prime, kit.tried = {}, 0, 0, 0, 0.5, -1e9", "kit.prime, kit.tried = {}, 0, 0, %s, %s, -1e9" % (Z(0), Z(0.5)))
    r("        local n = 18\n", "        local n = 10\n"); r("toWorld(-3.4, panY(), lz)", "toWorld(-1.2, panY(), lz)"); r("toWorld(3.4, panY(), lz)", "toWorld(1.2, panY(), lz)")
    r("(z - z0) * uz - 3.4", "(z - z0) * uz - 1.2"); r("side * (3.4 - 0.4 * (run - 0.5))", "side * (1.2 - 0.2667 * (run - 0.5))")
    r("toWorld(k * 1.5, panY(), LAY_Z)", "toWorld(k * 0.5, panY(), LAY_Z)")
    s = s.replace('"concrete_paver (host):"', '"%s (host):"' % ITEM).replace('"concrete_paver: ', '"%s: ' % ITEM)
    for w in ("3.4,", "3.4 ", "wand", "cure", "cart", "tine"): assert w not in re.sub(r"--[^\n]*", "", s).replace("routine", ""), w
    return s


def main(src, out):
    assert not os.path.exists(out), out
    os.makedirs(out)
    for f in os.listdir(src):
        if f.endswith(".wav"): shutil.copy2(os.path.join(src, f), out)
    o = "concrete_paver"
    model(os.path.join(src, o + ".mesh"), os.path.join(out, ITEM + ".mesh"))
    wr(item(rd(src, o + ".toml")), out, ITEM + ".toml")
    wr(step(rd(src, o + "_step.luau")), out, ITEM + "_step.luau"); wr(render(rd(src, o + "_render.luau")), out, ITEM + "_render.luau")
    wr(rd(src, o + "_rig.toml"), out, ITEM + "_rig.toml")
    prune_paint.prune(os.path.join(out, ITEM + ".toml"))
    wr('format = 2\nid = "%s"\nname = "Concrete Paver 2.7 m"\nauthor = "Realistic Gaming Crew"\nversion = 1\n\n[[item]]\nid = "%s"\nfile = "%s.toml"\n' % (ITEM, ITEM, ITEM), out, "mod.toml")


if __name__ == "__main__":
    main(*sys.argv[1:3])
