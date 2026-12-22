"""The shared 90 t S70 tools (mod bigdig_90t_tools): built from the Volvo EC950E's GP bucket in the coupler's frame.

Usage: python tools/build_90t_tools.py <volvo mod folder built by coupler_volvo.py> <out folder> <version>

Every S70 coupler takes them. Their frame is the coupler's (see coupler_volvo.py: origin on the bucket hinge, the
pins the measured seats), so on every carrier they hang as the Volvo's own bucket does.
  t90_rock_bucket     the GP bucket narrowed to 85 % (1.7 m), heavier, its teeth chisels with a bevel
  t90_sorting_bucket  a skeleton of the GP bucket: ribs over a shell that passes loose dirt, rocks kept
"""
import math, os, re, shutil, struct, subprocess, sys

sys.path.insert(0, os.path.dirname(__file__))
import mesh_io

src, out, version = sys.argv[1], sys.argv[2], int(sys.argv[3])
os.makedirs(out, exist_ok=True)
gp_toml = open(os.path.join(src, "volvo_gp_bucket.toml"), encoding="utf-8").read()
gp_mesh = mesh_io.read_mesh(os.path.join(src, "volvo_gp_bucket.mesh"))
PINS = re.search(r"^pins = (.*)$", gp_toml, re.M).group(1)

# ---- the GP bucket's boxes, in the tool frame
SHAPE = re.compile(r"\{ box = \[([^\]]+)\], at = \[([^\]]+)\](?:, rot_deg = \[([^\]]+)\])?(, grains = true)? \}")
shapes = []
for m in SHAPE.finditer(gp_toml):
    h = [float(v) for v in m.group(1).split(",")]
    at = [float(v) for v in m.group(2).split(",")]
    rx = float(m.group(3).split(",")[0]) if m.group(3) else 0.0
    shapes.append(dict(h=h, at=at, rx=rx, grains=bool(m.group(4))))
shell = [s for s in shapes if s["h"][0] > 0.5]                     # floor and back plates, across the width
sides = [s for s in shapes if s["h"][0] < 0.05]                    # the side plates
teeth = [s for s in shapes if 0.05 <= s["h"][0] <= 0.5]
assert (len(shell), len(sides), len(teeth)) == (10, 16, 5), (len(shell), len(sides), len(teeth))


# The game draws a container's load clipped by its first 28 grains plates and logs "grain clip" past them (2026-12-22),
# and the GP's boxes made these buckets 31 and 32. Each side wall is 8 strips standing in one plane from the rim, each
# back to the bowl's curve; strips 3 to 5 are merged into one box over all three (4 and 5 reach within 1 cm of each
# other, 3 stops 0.16 m short, so on its band the box stands that far past the bowl's back): 16 side boxes become 12.
GRAIN_SLOTS = 28
SIDE_MERGE = (2, 3, 4)                      # 0-based strips of each side's 8, rim to back


def merge_strips(strips):
    rx = strips[0]["rx"]
    assert all(abs(s["rx"] - rx) < 1e-6 and abs(s["at"][0] - strips[0]["at"][0]) < 1e-6 for s in strips)
    c, s_ = math.cos(math.radians(rx)), math.sin(math.radians(rx))
    ys, zs = [], []
    for s in strips:
        yl, zl = c * s["at"][1] + s_ * s["at"][2], -s_ * s["at"][1] + c * s["at"][2]   # into the strip's own frame
        ys += [yl - s["h"][1], yl + s["h"][1]]
        zs += [zl - s["h"][2], zl + s["h"][2]]
    ym, zm = (min(ys) + max(ys)) / 2, (min(zs) + max(zs)) / 2
    return dict(h=[strips[0]["h"][0], (max(ys) - min(ys)) / 2, (max(zs) - min(zs)) / 2],
                at=[strips[0]["at"][0], c * ym - s_ * zm, s_ * ym + c * zm], rx=rx, grains=True)


merged_sides = []
for wall in (sides[:8], sides[8:]):
    keep = [s for i, s in enumerate(wall) if i not in SIDE_MERGE]
    merged_sides += keep[:SIDE_MERGE[0]] + [merge_strips([wall[i] for i in SIDE_MERGE])] + keep[SIDE_MERGE[0]:]
sides = merged_sides
assert len(sides) == 12, len(sides)


# the names carry each bucket's heaped capacity (SAE, 1:2 heap over the strike plane), off the GP shell's side profile,
# 2.41 m2 over a 2.56 m opening, times the inside width: rock 1.62 m, sorting 1.90 m (2026-12-22)


def check_slots(name, rows):
    n = rows.count("grains = true")
    assert n <= GRAIN_SLOTS, "%s has %d grains plates, the game draws a load clipped by %d" % (name, n, GRAIN_SLOTS)
    print("  %s: %d grains plates of %d" % (name, n, GRAIN_SLOTS))
face = re.search(r"face = \{ width = ([\d.]+), height = ([\d.]+), thickness = ([\d.]+), at = \[([^\]]+)\] \}", gp_toml)
FACE_AT = [float(v) for v in face.group(4).split(",")]
HOOK = re.search(r'(name = "hook"\nat = \[[^\]]+\]\nface = \[[^\]]+\])', gp_toml).group(1)


def g(v):
    s = ("%.4f" % (round(v, 4) + 0.0)).rstrip("0")
    s = s + "0" if s.endswith(".") else s
    return "0.0" if s in ("-0.0",) else s


def vec(v):
    return "[" + ", ".join(g(c) for c in v) + "]"


def box_row(h, at, rx, extra=""):
    rot = ", rot_deg = [%s, 0, 0]" % g(rx) if abs(rx) > 1e-6 else ""
    return "  { box = %s, at = %s%s%s },\n" % (vec(h), vec(at), rot, extra)


# The teeth point down the lip's line (the last shell plate toward the cutting face): +z of a box turned rx about x
# runs (y, z) = (-sin rx, cos rx), so a tooth turned TOOTH_RX points along it and its +z end is the chisel.
last = shell[-1]["at"]
TOOTH_DIR = (FACE_AT[1] - last[1], FACE_AT[2] - last[2])
TOOTH_RX = math.degrees(math.atan2(-TOOTH_DIR[0], TOOTH_DIR[1]))


def teeth_rows(xs, half=(0.075, 0.045, 0.2)):
    d = math.hypot(*TOOTH_DIR)
    uy, uz = TOOTH_DIR[0] / d, TOOTH_DIR[1] / d
    rows = ""
    for x in xs:
        at = (x, FACE_AT[1] + uy * (0.2 - half[2]), FACE_AT[2] + uz * (0.2 - half[2]))   # tips 0.2 m past the face, as the GP's
        rows += box_row(half, at, TOOTH_RX, ", grains = true, sharpness = 0.01, bevel = 0.12, cut_margin = 0.1")
    return rows


def item(name, note, body, mass, cut, rows, mesh, extra_model=""):
    return '''name = "%s"

# %s
# An S70 tool in the coupler's frame (tools/coupler_volvo.py): it hangs on every S70 coupler as the Volvo's own bucket.
# Made by tools/build_90t_tools.py.
[[body]]
name = "%s"
part = "tool"
mass = %d
inertia = "shapes"
cut = %s
shape = [
%s]

[s_pins]
pins = %s

[[recovery]]
body = "%s"
drawn = false
side = "rear"
%s

[model]
file = "%s"
coarse = "%s"
axes = ["left", "up", "forward"]
%s''' % (name, note, body, mass, cut, rows, PINS, body, HOOK, mesh, mesh[:-5] + ".coarse", extra_model)


# ================================================================ the rock bucket: the GP bucket at 85 % width
K = 0.85
rows = ""
for s in shell:
    rows += box_row([s["h"][0] * K, s["h"][1] + 0.01, s["h"][2]], s["at"], s["rx"], ", grains = true")
for s in sides:
    rows += box_row([s["h"][0] + 0.01, s["h"][1], s["h"][2]], [s["at"][0] * K, s["at"][1], s["at"][2]], s["rx"], ", grains = true")
rows += teeth_rows([t["at"][0] * K for t in teeth])
cut = "{ sharpness = 0.015, face = { width = %s, height = %s, thickness = 0.05, at = %s } }" % (
    g(float(face.group(1)) * K), face.group(2), vec(FACE_AT))
check_slots("90t rock bucket", rows)
open(os.path.join(out, "t90_rock_bucket.toml"), "w", encoding="utf-8", newline="\n").write(item(
    "90t rock bucket 4.5 m3 / 5.9 yd3", "A 90 t class rock bucket: the EC950E GP bucket's profile 1.7 m wide, heavier plate and five rock teeth.",
    "bucket", 5600, cut, rows, "t90_rock_bucket.mesh"))

rock = {k: [list(x) for x in v] if k != "verts" else list(v) for k, v in gp_mesh.items()}
rock["parts"] = [list(p) for p in gp_mesh["parts"]]
new_verts = []
for v in gp_mesh["verts"]:
    b = bytearray(v)
    for i in range(0, len(b), 28):
        x, y, z, nx, ny, nz = struct.unpack_from("<6f", b, i)
        nx /= K
        n = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
        struct.pack_into("<6f", b, i, x * K, y, z, nx / n, ny / n, nz / n)
    new_verts.append(bytes(b))
rock["verts"] = new_verts
mesh_io.write_mesh(os.path.join(out, "t90_rock_bucket.mesh"), rock)

# ================================================================ the sorting bucket: a skeleton of the GP bucket
STEEL = (0xA0, 0xA0, 0xAA, 0xFF)
verts, idx = bytearray(), []


def quad(a, b, c, d, n, col):
    e1 = [b[i] - a[i] for i in range(3)]
    e2 = [c[i] - a[i] for i in range(3)]
    g = (e1[1] * e2[2] - e1[2] * e2[1], e1[2] * e2[0] - e1[0] * e2[2], e1[0] * e2[1] - e1[1] * e2[0])
    if g[0] * n[0] + g[1] * n[1] + g[2] * n[2] < 0:
        a, b, c, d = a, d, c, b
    base = len(verts) // 28
    for p in (a, b, c, d):
        verts.extend(struct.pack("<6f4B", *p, *n, *col))
    idx.extend([base, base + 1, base + 2, base, base + 2, base + 3])


def add(a, b): return tuple(p + q for p, q in zip(a, b))
def mul(a, s): return tuple(p * s for p in a)


def draw_box(h, at, rx, col):
    c, s = math.cos(math.radians(rx)), math.sin(math.radians(rx))
    ax = ((1.0, 0.0, 0.0), (0.0, c, s), (0.0, -s, c))       # x, and y and z turned rx about x
    for k in range(3):
        n, u, v = ax[k], ax[(k + 1) % 3], ax[(k + 2) % 3]
        hn, hu, hv = h[k], h[(k + 1) % 3], h[(k + 2) % 3]
        for sg in (1, -1):
            cc = add(at, mul(n, sg * hn))
            uu, vv, huu, hvv = (u, v, hu, hv) if sg > 0 else (v, u, hv, hu)
            p = lambda a, b: add(cc, add(mul(uu, a * huu), mul(vv, b * hvv)))
            quad(p(-1, -1), p(1, -1), p(1, 1), p(-1, 1), mul(n, sg), col)


def draw_bar(p0, p1, half_w, half_t, col):
    """A square bar across x from p0 to p1 (both at the same y, z)."""
    draw_box((abs(p1[0] - p0[0]) / 2, half_t, half_w), ((p0[0] + p1[0]) / 2, p0[1], p0[2]), 0.0, col)


W = shell[0]["h"][0]
# Drawn as the user's photos of a sorting bucket (2026-12-22): painted yellow all over with white teeth, solid side
# plates with wear buttons round their edge, the top of the back solid under the hanger, and over the rest of the back
# and the floor a grid of ribs following the bowl, crossed by bars into square holes. Only the drawing: the boxes the
# game digs and sifts with are the rows, as before.
YELLOW = (0xFF, 0xCD, 0x11, 0xFF)                       # CAT yellow, as our 395 and 352
WHITE = (0xEB, 0xEB, 0xE6, 0xFF)                        # the teeth
SOLID = (0, 1)                                          # shell plates drawn solid: the top of the back
GRID = 0.18                                             # m between ribs and between cross bars
RIBS = [(-W + 0.08) + i * (2 * W - 0.16) / round((2 * W - 0.16) / GRID) for i in range(round((2 * W - 0.16) / GRID) + 1)]
rows = ""
for s in shell:
    # the shell passes loose dirt and keeps rocks: ribs and bars with gaps between them
    rows += box_row([s["h"][0], s["h"][1] + 0.02, s["h"][2]], s["at"], s["rx"], ', grains = true, passes = ["grains"]')
for i, s in enumerate(shell):
    hz = s["h"][2]
    if i in SOLID:
        draw_box((W, 0.02, hz + 0.005), s["at"], s["rx"], YELLOW)
        continue
    for x in RIBS:                                      # the ribs, front to back along the bowl
        draw_box((0.02, 0.045, hz + 0.012), (x, s["at"][1], s["at"][2]), s["rx"], YELLOW)
    zy, zz = -math.sin(math.radians(s["rx"])), math.cos(math.radians(s["rx"]))
    n = max(1, round(2 * hz / GRID))
    last = i == len(shell) - 1
    for j in range(n + 1 if last else n):              # the cross bars, square holes between them and the ribs
        tz = -hz + j * 2 * hz / n
        draw_box((W, 0.04, 0.012), (0.0, s["at"][1] + zy * tz, s["at"][2] + zz * tz), s["rx"], YELLOW)
for s in sides:
    rows += box_row(s["h"], s["at"], s["rx"], ", grains = true")
# the side plates drawn whole: the outline of the shell's plates and the lip, one smooth plate each side, wear buttons
# round its edge but along the open top
import mesh_shapes
outline = []
for s in shell:
    zy, zz = -math.sin(math.radians(s["rx"])), math.cos(math.radians(s["rx"]))
    for sg in (1, -1):
        outline.append((s["at"][1] + sg * zy * s["h"][2], s["at"][2] + sg * zz * s["h"][2]))
outline.append((FACE_AT[1], FACE_AT[2]))
side_plates = mesh_shapes.Shapes()
side_poly = mesh_shapes.hull(outline)
for x0, x1 in ((-W - 0.09, -W - 0.01), (W + 0.01, W + 0.09)):     # 80 mm plate
    side_plates.plate_x(side_poly, x0, x1, YELLOW)
cy = sum(p[0] for p in side_poly) / len(side_poly)
cz = sum(p[1] for p in side_poly) / len(side_poly)
edges = list(zip(side_poly, side_poly[1:] + side_poly[:1]))
# the open top: of the two edges from the lip, the one no shell plate runs along (the other is the floor's)
def off_shell(e):
    m = ((e[0][0] + e[1][0]) / 2, (e[0][1] + e[1][1]) / 2)
    return min(math.dist(m, (s_["at"][1], s_["at"][2])) for s_ in shell)
opening = max((e for e in edges if tuple(FACE_AT[1:]) in (tuple(e[0]), tuple(e[1]))), key=off_shell)
for e0, e1 in edges:
    if (e0, e1) == opening:
        continue
    L = math.dist(e0, e1)
    for k in range(max(1, int(L / 0.2))):
        f_ = (k + 0.5) / max(1, int(L / 0.2))
        py, pz = e0[0] + (e1[0] - e0[0]) * f_, e0[1] + (e1[1] - e0[1]) * f_
        d = math.hypot(cy - py, cz - pz)
        py, pz = py + (cy - py) / d * 0.06, pz + (cz - pz) / d * 0.06   # 60 mm in from the edge
        for sg in (-1, 1):
            side_plates.box((0.015, 0.03, 0.03), (sg * (W + 0.105), py, pz), 0.0, YELLOW)
# the lip plate, whole across, and the teeth
# The lip on the teeth's centreline, and drawn with its front edge bevelled on the inside: full 70 mm plate back from
# LIP_BEVEL behind the front, tapering to a 10 mm flat on the outside face at the front.
LIP_T, LIP_FRONT, LIP_BACK, LIP_BEVEL, LIP_EDGE = 0.035, 0.129, -0.111, 0.07, 0.01
ud = math.hypot(*TOOTH_DIR)
lu = (TOOTH_DIR[0] / ud, TOOTH_DIR[1] / ud)                                  # along the teeth, toward the tips
ln = (math.cos(math.radians(TOOTH_RX)), math.sin(math.radians(TOOTH_RX)))    # across the lip (its box y)
mid = ((LIP_FRONT + LIP_BACK) / 2, 0.0)
lip_h, lip_at = (W, LIP_T, (LIP_FRONT - LIP_BACK) / 2), (0.0, FACE_AT[1] + lu[0] * mid[0], FACE_AT[2] + lu[1] * mid[0])
rows += box_row(lip_h, lip_at, TOOTH_RX, ", grains = true, mouth = true")
sc = [sum(s["at"][k] for s in shell) / len(shell) for k in (1, 2)]           # the bowl's middle: which side is inside
ins = 1.0 if (sc[0] - FACE_AT[1]) * ln[0] + (sc[1] - FACE_AT[2]) * ln[1] > 0 else -1.0
P = lambda a, b: (FACE_AT[1] + lu[0] * a + ln[0] * b, FACE_AT[2] + lu[1] * a + ln[1] * b)
lip_poly = [P(LIP_BACK, -ins * LIP_T), P(LIP_FRONT, -ins * LIP_T), P(LIP_FRONT, -ins * (LIP_T - LIP_EDGE)),
            P(LIP_FRONT - LIP_BEVEL, ins * LIP_T), P(LIP_BACK, ins * LIP_T)]
area = sum(lip_poly[i][0] * lip_poly[i - 1][1] - lip_poly[i - 1][0] * lip_poly[i][1] for i in range(len(lip_poly)))
lip_poly = lip_poly if area < 0 else lip_poly[::-1]                         # counter-clockwise
# The teeth drawn as the user's photo of a coupler bucket's teeth (2026-12-22): an adapter on the front of the lip with
# straps back over its top and bottom, a pin across its side, and a long tooth tapering in width and depth to a
# chisel tip on the lip's centreline, the top sloping down to it more than the underside. The boxes the game digs
# with run from the lip to the tips, which now stand 0.32 m past the lip's front.
TIP = 0.45                                                                  # tips, along the teeth from the face
TH = (0.075, 0.045, 0.2)                                                    # a tooth box's half sizes, as teeth_rows
def W3(x, a, b): return (x,) + P(a, b)
def loft(sh, x, secs, col):
    """A solid along the teeth from section to section; a section is (a, half width, b low, b high)."""
    pts = [[W3(x + sx * hw, a, b) for sx, b in ((-1, lo), (1, lo), (1, hi), (-1, hi))] for a, hw, lo, hi in secs]
    cen = [sum(q[k] for r in pts for q in r) / (4 * len(pts)) for k in range(3)]
    def face(qs):
        e1 = [qs[1][k] - qs[0][k] for k in range(3)]; e2 = [qs[2][k] - qs[0][k] for k in range(3)]
        n = (e1[1] * e2[2] - e1[2] * e2[1], e1[2] * e2[0] - e1[0] * e2[2], e1[0] * e2[1] - e1[1] * e2[0])
        L = math.sqrt(sum(v * v for v in n)) or 1.0
        n = [v / L for v in n]
        m = [sum(q[k] for q in qs) / 4 - cen[k] for k in range(3)]
        if sum(n[k] * m[k] for k in range(3)) < 0: n = [-v for v in n]
        sh.quad(*qs, tuple(n), col)
    face(pts[0]); face(pts[-1])
    for r0, r1 in zip(pts, pts[1:]):
        for j in range(4):
            face([r0[j], r0[(j + 1) % 4], r1[(j + 1) % 4], r1[j]])
for t in teeth:
    x = t["at"][0]
    at = (x, FACE_AT[1] + lu[0] * (TIP - TH[2]), FACE_AT[2] + lu[1] * (TIP - TH[2]))
    rows += box_row(TH, at, TOOTH_RX, ", grains = true, sharpness = 0.01, bevel = 0.12, cut_margin = 0.1")
    lo = lambda v: -ins * v                                                 # the outside face side
    hi = lambda v: ins * v                                                  # the inside face side
    # adapter: top strap back over the inside face, bottom strap shorter under the outside face, nose ahead of the lip
    loft(side_plates, x, [(LIP_BACK - 0.06, 0.055, hi(LIP_T), hi(LIP_T + 0.01)), (LIP_FRONT - 0.06, 0.07, hi(LIP_T), hi(LIP_T + 0.04)),
                          (LIP_FRONT, 0.08, hi(LIP_T - 0.03), hi(LIP_T + 0.04))], YELLOW)
    loft(side_plates, x, [(LIP_BACK + 0.06, 0.06, lo(LIP_T), lo(LIP_T + 0.01)), (LIP_FRONT - 0.04, 0.07, lo(LIP_T), lo(LIP_T + 0.035)),
                          (LIP_FRONT, 0.08, lo(LIP_T - 0.03), lo(LIP_T + 0.035))], YELLOW)
    loft(side_plates, x, [(LIP_FRONT - 0.03, 0.08, -0.07, 0.075), (LIP_FRONT + 0.1, 0.07, -0.05, 0.055)], YELLOW)
    # the tooth, over the adapter's nose to the chisel tip
    loft(side_plates, x, [(LIP_FRONT + 0.08, 0.078, -0.058, 0.063), (LIP_FRONT + 0.16, 0.074, -0.045, 0.045),
                          (TIP, 0.062, -0.006, 0.006)], WHITE)
    # the pin across the adapter's side
    pa = P(LIP_FRONT + 0.04, 0.0)
    side_plates.cyl_x(pa[0], pa[1], 0.022, x - 0.083, x + 0.083, STEEL, seg=12)
side_plates.plate_x(lip_poly, -W, W, YELLOW)
# the hanger, as a coupler bucket's: a top plate across the whole width just inside the pins, two ear plates outside
# the coupler's jaws standing up off it, a short boss through each ear round each pin, and the pins bare between the
# ears where the coupler takes them. All drawn only: boxes here would jam in the coupler once let go.
pins = eval(PINS)
(y1, z1), (y2, z2) = pins[0][1:], pins[1][1:]
mid = ((y1 + y2) / 2, (z1 + z2) / 2)
ul = math.hypot(y2 - y1, z2 - z1)
u = ((y2 - y1) / ul, (z2 - z1) / ul)
n = (u[1], -u[0])
cy = sum(s_["at"][1] for s_ in shell) / len(shell) - mid[0]
cz = sum(s_["at"][2] for s_ in shell) / len(shell) - mid[1]
if n[0] * cy + n[1] * cz < 0:
    n = (-n[0], -n[1])
hang = mesh_shapes.Shapes()
# The hanger stops at the bucket's top edge, the line of the open top (the user, 2026-12-22): the ear plates are
# trimmed to it, but for the round of the boss round a pin that stands past it.
(oy0, oz0), (oy1, oz1) = opening
ol = math.hypot(oy1 - oy0, oz1 - oz0)
on = ((oz1 - oz0) / ol, -(oy1 - oy0) / ol)                  # across the open top's line, out of the bowl
bc = (sum(s_["at"][1] for s_ in shell) / len(shell), sum(s_["at"][2] for s_ in shell) / len(shell))
if (bc[0] - oy0) * on[0] + (bc[1] - oz0) * on[1] > 0:
    on = (-on[0], -on[1])
past = lambda p: (p[0] - oy0) * on[0] + (p[1] - oz0) * on[1]   # how far past the top edge, out of the bowl
# The top plate lies along the top edge's line, its outer face flush with it, from the back's top corner back toward
# the pins, stopping clear of the coupler, which takes the pins from the far side.
od = ((oy1 - oy0) / ol, (oz1 - oz0) / ol)                   # along the top edge, from the back's corner to the lip
along = lambda p: (p[0] - oy0) * od[0] + (p[1] - oz0) * od[1]
PIN_CLEAR, TOP_T = 0.17, 0.04
a_end = max(along(p[1:]) for p in pins) + PIN_CLEAR         # toward the pins (along is negative behind the corner)
TOP_HALF = -a_end / 2
top_c = (oy0 + od[0] * a_end / 2 - on[0] * TOP_T, oz0 + od[1] * a_end / 2 - on[1] * TOP_T)
top_rx = math.degrees(math.atan2(-od[0], od[1]))
u = od                                                      # the ears reach the plate's ends along it
hang.box((W + 0.09, TOP_T, TOP_HALF), (0.0, top_c[0], top_c[1]), top_rx, YELLOW)
EAR_IN, EAR_OUT = 0.45, 0.53                           # outside the coupler's side plates (0.37 to 0.44)
ear_poly = mesh_shapes.round_hull([(y1, z1), (y2, z2),
                                   (top_c[0] - u[0] * TOP_HALF, top_c[1] - u[1] * TOP_HALF),
                                   (top_c[0] + u[0] * TOP_HALF, top_c[1] + u[1] * TOP_HALF)], 0.16, seg=20)
clip = []
for i in range(len(ear_poly)):                              # the ear cut along the top edge's line
    a_, b_ = ear_poly[i - 1], ear_poly[i]
    da, db = past(a_), past(b_)
    if (da > 0) != (db > 0):
        t_ = da / (da - db)
        clip.append((a_[0] + (b_[0] - a_[0]) * t_, a_[1] + (b_[1] - a_[1]) * t_))
    if db <= 0:
        clip.append(b_)
ear_poly = clip
for sg in (-1, 1):
    hang.plate_x(ear_poly, *sorted((sg * EAR_IN, sg * EAR_OUT)), YELLOW)
for (y, z) in ((y1, z1), (y2, z2)):
    for sg in (-1, 1):
        hang.cyl_x(y, z, 0.15, *sorted((sg * (EAR_IN - 0.03), sg * (EAR_OUT + 0.04))), YELLOW, seg=20)   # the bosses
    hang.cyl_x(y, z, 0.085, -(EAR_OUT + 0.07), EAR_OUT + 0.07, STEEL, seg=20)                         # the pin
ear = hang
cut = "{ sharpness = 0.02, face = { width = %s, height = 0.6, thickness = 0.05, at = %s } }" % (face.group(1), vec(FACE_AT))
check_slots("90t sorting bucket", rows)
open(os.path.join(out, "t90_sorting_bucket.toml"), "w", encoding="utf-8", newline="\n").write(item(
    "90t sorting bucket 5.5 m3 / 7.1 yd3", "A 90 t class skeleton (sorting) bucket: loose dirt falls through its ribs, rocks stay in.",
    "bucket", 4200, cut, rows, "t90_sorting_bucket.mesh"))
mesh_io.write_mesh(os.path.join(out, "t90_sorting_bucket.mesh"), dict(
    parts=[["tool", -1, [0.0, 0.0, 0.0], [0.0, 0.0, 0.0, 1.0]], ["frame", 0, [0.0, 0.0, 0.0], [0.0, 0.0, 0.0, 1.0]]],
    prims=[[1, 10, None], [1, 10, None], [1, 10, None]], verts=[bytes(verts), bytes(side_plates.verts), bytes(ear.verts)],
    idx=[idx, side_plates.idx, ear.idx]))

open(os.path.join(out, "mod.toml"), "w", encoding="utf-8", newline="\n").write('''format = 2
id = "bigdig_90t_tools"
name = "90t excavator tools (S70)"
author = "Big Dig"
version = %d

[[item]]
id = "t90_rock_bucket"
file = "t90_rock_bucket.toml"

[[item]]
id = "t90_sorting_bucket"
file = "t90_sorting_bucket.toml"
''' % version)
print("ok", out, "tooth rx %.1f" % TOOTH_RX, "sorting tris", len(idx) // 3)
