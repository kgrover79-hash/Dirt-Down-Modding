"""Pallet forks for the 988: an attachment for any loader bracket, our own model.   python tools/forks_988.py <988 mod folder>   (adds them in place)

Frame as the 988's buckets': +x left, +y up, +z toward the tips, the origin on the floor under the coupler's lower front pin.
A pallet (dirtworks and the like) stands on corner feet: the way in is 1.38 m wide and 0.20 m high, 1.7 m deep, 900 kg.
The tines are 0.20 wide at x 0.48 (1.16 m outside), 0.09 thick at the heel, 2.0 m long."""
import math, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mesh_io, mesh_shapes

SETS = [
    # id, name, mass, a tine's middle x, half width, heel thickness, length, taper length, what it is
    ("bigdig988_pallet_forks", "988 Pallet forks", 1450, 0.48, 0.10, 0.09, 2.0, 0.75, "two tines 2.0 m long, 1.16 m wide outside, for pallets"),
    # user, 2026-12-29: "twice as long so we can move some of Oreo's machines": spread wide, a 26 m stacker teeters on the pallet tines
    ("bigdig988_long_forks", "988 Long forks, 4 m", 2300, 0.975, 0.125, 0.10, 4.0, 1.40, "two tines 4.0 m long, 2.20 m wide outside, for machines"),
]
W, ST, DK = (255, 255, 255, 255), (140, 143, 148, 255), (26, 26, 28, 255)
PIN_LO, BAR = (0.40, 0.0), (0.79, -0.12)          # the coupler's two front pins, (y, z) here
FACE = 0.46                                       # the shanks' front: the load's back stands here
BOT = -0.10                                       # the tines' underside
HALF = 1.30                                       # the carriage's half width
LO, HI, TOP = 0.16, 1.02, 1.95                    # the two rails and the backrest's top, y

boxes = []                                        # (half, at, rx)


def use(row):
    global ID, NAME, MASS, TX, TW, HEEL, TIP, TAPER, WHAT
    ID, NAME, MASS, TX, TW, HEEL, length, TAPER, WHAT = row
    TIP = FACE + length
    boxes.clear()


def b(h, at, rx=0.0):
    boxes.append((h, at, rx))


def shapes():
    s = {k: mesh_shapes.Shapes() for k in ("orange", "trim", "steel", "dark")}
    o, t, st, dk = s["orange"], s["trim"], s["steel"], s["dark"]
    # carriage: two rails, end posts and four uprights
    for y, h in ((LO, 0.09), (HI, 0.08)):
        o.box((HALF, h, 0.05), (0.0, y, 0.30), 0.0, W)
        o.box((HALF, 0.02, 0.025), (0.0, y + h - 0.02, 0.365), 0.0, W)            # the lip the shanks hook over
    for x in (-HALF + 0.05, HALF - 0.05):
        o.box((0.05, (HI - LO) / 2 + 0.08, 0.06), (x, (HI + LO) / 2, 0.30), 0.0, W)
    for x in (-0.76, 0.76):
        o.box((0.05, (HI - LO) / 2, 0.04), (x, (HI + LO) / 2, 0.29), 0.0, W)
    # hanger: two pairs of lugs in the coupler's gaps, one plate each, bosses at the pins
    side = mesh_shapes.round_hull([PIN_LO, BAR], 0.12) 
    gus = mesh_shapes.hull(side + [(LO - 0.05, 0.27), (HI + 0.05, 0.27)])
    for a, c in ((0.36, 0.41), (0.70, 0.75)):
        for x0, x1 in ((a, c), (-c, -a)):
            o.plate_x(gus, x0, x1, W)
    for a, c in ((0.345, 0.425), (0.685, 0.765)):
        for x0, x1 in ((a, c), (-c, -a)):
            for y, z in (PIN_LO, BAR):
                t.cyl_x(y, z, 0.105, x0, x1, W, 24)
    # backrest: a frame with upright bars, open to see the tips through
    R = 0.035
    for x in (-HALF + 0.04, HALF - 0.04):
        o.box((0.04, (TOP - HI) / 2, 0.035), (x, (TOP + HI) / 2, 0.40), 0.0, W)
        o.box((0.04, 0.05, 0.06), (x, HI, 0.37), 0.0, W)
    o.box((HALF, 0.04, 0.035), (0.0, TOP, 0.40), 0.0, W)
    for i in range(1, 8):
        x = -HALF + 2 * HALF * i / 8
        o.box((0.018, (TOP - HI) / 2, 0.018), (x, (TOP + HI) / 2, 0.40), 0.0, W)
        o.box((0.018, 0.04, 0.06), (x, HI, 0.37), 0.0, W)
    # level flats at the backrest's two ends: level when the tines are
    for x in (-HALF - 0.05, HALF + 0.05):
        t.box((0.05, 0.015, 0.20), (x, TOP + 0.02, 0.40), 0.0, W)
    # tines: a shank with a top hook, a rounded heel, a blade that thins to the tip, its corners cut
    for sx in (-1, 1):
        x0, x1 = sx * TX - TW, sx * TX + TW
        st.plate_x(mesh_shapes.hull([(BOT + 0.07, FACE - 0.07), (BOT + 0.02, FACE - 0.05), (BOT, FACE), (HI + 0.12, FACE), (HI + 0.12, FACE - 0.07)]), x0, x1, ST)
        st.plate_x(mesh_shapes.hull([(BOT + HEEL - 0.01, FACE - 0.01), (BOT + HEEL + 0.035, FACE - 0.01), (BOT + HEEL - 0.01, FACE + 0.035)]), x0, x1, ST)
        bend = TIP - TAPER
        st.plate_x(mesh_shapes.hull([(BOT, FACE - 0.005), (BOT, bend), (BOT + HEEL, bend), (BOT + HEEL, FACE - 0.005)]), x0, x1, ST)
        # the taper: top falls, sides draw in at the very end
        cut, y0 = TIP - 0.10, BOT + HEEL
        ym = y0 - (HEEL - 0.045) * ((TAPER - 0.10) / TAPER)
        st.plate_x(mesh_shapes.hull([(BOT, bend), (BOT + 0.01, cut), (ym, cut), (y0, bend)]), x0, x1, ST)
        n = 0.045
        A = [(x0, BOT + 0.01, cut), (x1, BOT + 0.01, cut), (x1 - n, BOT + 0.02, TIP), (x0 + n, BOT + 0.02, TIP)]
        B = [(x0, ym, cut), (x1, ym, cut), (x1 - n, BOT + 0.045, TIP), (x0 + n, BOT + 0.045, TIP)]
        st.quad(*A, (0.0, -1.0, 0.0), ST)
        L = math.hypot(ym - BOT - 0.045, 0.10)
        st.quad(*B, (0.0, 0.10 / L, (ym - BOT - 0.045) / L), ST)
        st.quad(A[2], A[3], B[3], B[2], (0.0, 0.0, 1.0), ST)
        for i, k, sg in ((0, 3, -1.0), (1, 2, 1.0)):
            q = math.hypot(0.10, n)
            st.quad(A[i], A[k], B[k], B[i], (sg * 0.10 / q, 0.0, n / q), ST)
        # hook over the top rail, and the lock pin's knob
        st.box((TW, 0.03, 0.07), (sx * TX, HI + 0.105, 0.36), 0.0, ST)
        t.cyl_x(HI + 0.15, 0.36, 0.028, sx * TX - 0.05, sx * TX + 0.05, W, 16)
        # load centre mark, a dark band 0.6 m (24 in) out
        dk.box((TW + 0.002, 0.002, 0.02), (sx * TX, BOT + HEEL + 0.001, FACE + 0.61), 0.0, DK)
    return s


def solids():
    for y, h in ((LO, 0.09), (HI, 0.08)):
        b((HALF, h, 0.05), (0.0, y, 0.30))
    for x in (-HALF + 0.05, HALF - 0.05, -0.55, 0.55):
        b((0.05 if abs(x) > 1 else 0.20, (HI - LO) / 2, 0.05), (x, (HI + LO) / 2, 0.29))
    # one flat face for the load to lean on, level with the shanks' front
    b((HALF, (TOP - HI) / 2, 0.03), (0.0, (TOP + HI) / 2 + 0.02, 0.41))
    bend = TIP - TAPER
    for sx in (-1, 1):
        x = sx * TX
        b((TW, (HI + 0.12 - BOT) / 2, 0.035), (x, (HI + 0.12 + BOT) / 2, FACE - 0.035))
        b((TW, HEEL / 2, (bend - FACE + 0.04) / 2), (x, BOT + HEEL / 2, (bend + FACE - 0.04) / 2))
        # the thinning end: its top along the drawn one
        fall = HEEL - 0.045
        a = math.degrees(math.atan2(fall, TAPER))
        th = 0.0205                       # the game wants 0.02 at least of a body that bears
        b((TW, th, TAPER / 2 / math.cos(math.radians(a))), (x, BOT + HEEL - fall / 2 - th / math.cos(math.radians(a)), bend + TAPER / 2), a)


def item():
    rows = ",\n".join("  { box = [%s], at = [%s]%s }" % (", ".join("%.4g" % v for v in h), ", ".join("%.4g" % v for v in at),
                      ", rot_deg = [%.4g, 0, 0]" % rx if rx else "") for h, at, rx in boxes)
    return '''# Big Dig 988 pallet forks, an attachment for any loader bracket (tools/forks_988.py): %s.
# Its frame as the 988's buckets', +x left, +y up, +z toward the tips, its origin on the floor under the lower hook pin.

name = "%s"

[[body]]
name = "forks"
part = "forks"
mass = %d
bears = { edge = 0.08 }          # rests on the ground, cuts nothing; its friction is the game's own 0.6
shape = [
%s
]

# On the 988 coupler's two front pins, the upper one the shaft.
[hooks]
offset = [0.0, -0.4, 0.4]
bar = [0.0, 0.39, 0.28]
ear_x = 0.45
seat_radius = 0.08

[[recovery]]
body = "forks"
side = "rear"
name = "hook"
at = [0.0, 1.1, 0.30]
face = [0.0, 0.6, -0.8]
drawn = false

[model]
file = "%s.mesh"
axes = ["left", "up", "forward"]
color = [0.93, 0.62, 0.10]
trim = [0.20, 0.21, 0.23]
''' % (WHAT, NAME, MASS, rows, ID)


def main(d):
    for row in SETS:
        use(row)
        one(d)


def one(d):
    solids()
    s = shapes()
    mesh = dict(parts=[["forks", -1, [0.0, 0.0, 0.0], [0.0, 0.0, 0.0, 1.0]]], prims=[], verts=[], idx=[])
    for k, slot in (("orange", 0), ("trim", 1), ("steel", 3), ("dark", 4)):
        mesh["prims"].append([0, slot, None]); mesh["verts"].append(bytes(s[k].verts)); mesh["idx"].append(list(s[k].idx))
    mesh_io.write_mesh(os.path.join(d, ID + ".mesh"), mesh)
    open(os.path.join(d, ID + ".toml"), "w", encoding="utf-8", newline="\n").write(item())
    f = os.path.join(d, "mod.toml")
    t = open(f, encoding="utf-8").read()
    if ID not in t:
        t = re.sub(r"(?m)^version = (\d+)", lambda g: "version = %d" % (int(g[1]) + 1), t.rstrip("\n"), count=1)
        t += '\n\n[[item]]\nid = "%s"\nfile = "%s.toml"\n' % (ID, ID)
        open(f, "w", encoding="utf-8", newline="\n").write(t)


if __name__ == "__main__":
    main(sys.argv[1])
