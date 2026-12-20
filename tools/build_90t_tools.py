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
open(os.path.join(out, "t90_rock_bucket.toml"), "w", encoding="utf-8", newline="\n").write(item(
    "90t rock bucket", "A 90 t class rock bucket: the EC950E GP bucket's profile 1.7 m wide, heavier plate and five rock teeth.",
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
DARK = (0x37, 0x3B, 0x3E, 0xFF)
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
RIBS = [(-W + 0.06) + i * (2 * W - 0.12) / 8 for i in range(9)]
rows = ""
for s in shell:
    # the shell passes loose dirt and keeps rocks: ribs and bars with gaps between them
    rows += box_row([s["h"][0], s["h"][1] + 0.02, s["h"][2]], s["at"], s["rx"], ', grains = true, passes = ["grains"]')
    for x in RIBS:
        draw_box((0.03, 0.05, s["h"][2] + 0.01), (x, s["at"][1], s["at"][2]), s["rx"], DARK)
for a, b in zip(shell, shell[1:]):
    y, z = (a["at"][1] + b["at"][1]) / 2, (a["at"][2] + b["at"][2]) / 2
    draw_bar((-W, y, z), (W, y, z), 0.035, 0.035, STEEL)
for s in sides:
    rows += box_row(s["h"], s["at"], s["rx"], ", grains = true")
# the side plates drawn whole: the outline of the shell's plates and the lip, one smooth plate each side
import mesh_shapes
outline = []
for s in shell:
    zy, zz = -math.sin(math.radians(s["rx"])), math.cos(math.radians(s["rx"]))
    for sg in (1, -1):
        outline.append((s["at"][1] + sg * zy * s["h"][2], s["at"][2] + sg * zz * s["h"][2]))
outline.append((FACE_AT[1], FACE_AT[2]))
side_plates = mesh_shapes.Shapes()
for x0, x1 in ((-W - 0.09, -W - 0.01), (W + 0.01, W + 0.09)):     # 80 mm plate
    side_plates.plate_x(mesh_shapes.hull(outline), x0, x1, DARK)
# the lip plate, whole across, and the teeth
lip_h, lip_at = (W, 0.035, 0.12), (0.0, FACE_AT[1] + 0.06, FACE_AT[2] - 0.05)
c = math.cos(math.radians(TOOTH_RX))
rows += box_row(lip_h, lip_at, TOOTH_RX, ", grains = true, mouth = true")
draw_box(lip_h, lip_at, TOOTH_RX, STEEL)
rows += teeth_rows([t["at"][0] for t in teeth])
for t in re.finditer(r"box = (\[[^\]]+\]), at = (\[[^\]]+\]), rot_deg = \[([^,]+),", rows.split("mouth = true")[1]):
    draw_box(eval(t.group(1)), eval(t.group(2)), float(t.group(3)), STEEL)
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
TOP_OFF, TOP_HALF = 0.24, 0.62                         # the top plate: off the pins' line toward the bowl, half its run
top_c = (mid[0] + n[0] * TOP_OFF, mid[1] + n[1] * TOP_OFF)
top_rx = math.degrees(math.atan2(-u[0], u[1]))
hang.box((W + 0.09, 0.04, TOP_HALF), (0.0, top_c[0], top_c[1]), top_rx, DARK)
EAR_IN, EAR_OUT = 0.45, 0.53                           # outside the coupler's side plates (0.37 to 0.44)
ear_poly = mesh_shapes.round_hull([(y1, z1), (y2, z2),
                                   (top_c[0] - u[0] * TOP_HALF * 0.85, top_c[1] - u[1] * TOP_HALF * 0.85),
                                   (top_c[0] + u[0] * TOP_HALF * 0.85, top_c[1] + u[1] * TOP_HALF * 0.85)], 0.16, seg=20)
for sg in (-1, 1):
    hang.plate_x(ear_poly, *sorted((sg * EAR_IN, sg * EAR_OUT)), DARK)
for (y, z) in ((y1, z1), (y2, z2)):
    for sg in (-1, 1):
        hang.cyl_x(y, z, 0.15, *sorted((sg * (EAR_IN - 0.03), sg * (EAR_OUT + 0.04))), DARK, seg=20)   # the bosses
    hang.cyl_x(y, z, 0.085, -(EAR_OUT + 0.07), EAR_OUT + 0.07, STEEL, seg=20)                         # the pin
ear = hang
cut = "{ sharpness = 0.02, face = { width = %s, height = 0.6, thickness = 0.05, at = %s } }" % (face.group(1), vec(FACE_AT))
open(os.path.join(out, "t90_sorting_bucket.toml"), "w", encoding="utf-8", newline="\n").write(item(
    "90t sorting bucket", "A 90 t class skeleton (sorting) bucket: loose dirt falls through its ribs, rocks stay in.",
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
