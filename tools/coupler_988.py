"""Big Dig 988 on a quick coupler (2026-12-23, user: "combine all them into one version", "the exhaust stack has some
holes in it", "make a return to dig script"; answers: two mods, with and without fuel; the rock 6.9 m3 and the GP 9.6 m3
buckets as attachments; one key, bucket flat + boom down).

One loader per mod, its bucket a [bracket] attachment ([hooks] items, the kit README's "Making an attachment"):

  - the carrier: the Rock 988's model and linkage, the Big Bucket's frame masses (the heavier counterweight, for the
    big buckets), the model's bucket part turned into a drawn coupler that hangs on the 988's own two pins, the boom
    pin B and the tilt link's pin K; the coupler's front carries the bucket's two pins 0.40 m out, where each bucket's
    own lug bosses (its old pin-on lugs) now hook on;
  - the buckets: each its model's bucket part alone in a mesh of its own, its plates the old item's moved into the
    bucket body's frame, a [bucket] load box (bucket_frame.bucket_table, heap as the 395's);
  - the exhaust stack: the torn bend and outlet cut off at the straight pipe's top and a new top built, solid both
    sides, its slanted outlet under the rain-cap flap;
  - Big Dig orange, the dark grey trim;
  - the step script: the 988's own (Z bar, keys, float, grade hold), plus return to dig and a quiet curl while the
    bracket draws an attachment home.

Usage: python tools/coupler_988.py <out folder> <version> <fuel version>
    reads the repo's sources/bigdig988_v26 (the 988 before the coupler, rock and big bucket items) and
    sources/bigdig988_fuel_v3_installed (the fuel code of the installed fuel copy, 12-22, newer than the repo's v3)
"""
import math, os, re, shutil, struct, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import mesh_io, mesh_shapes, bucket_frame  # noqa: E402

# run from the repo's tools or from the work folder's tools beside the repo
REPO = ROOT if os.path.isdir(os.path.join(ROOT, "sources")) else os.path.join(ROOT, "repo")
SRC = os.path.join(REPO, "sources", "bigdig988_v26")
FUEL_SRC = os.path.join(REPO, "sources", "bigdig988_fuel_v3_installed")

out_root, VERSION, FUEL_VERSION = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])

# ---- the frames -------------------------------------------------------------------------------------------------
B = (0.0, -0.56, 4.57)            # the boom's pin on the coupler, the coupler's origin (the old bucket pin)
K = (0.39, -0.12)                 # the tilt link's pin on the coupler, (y, z) from B (the rock model's)
D = 0.40                          # the bucket hangs this far out from where the pin-on bucket was
PIN_LO = (0.0, D)                 # the coupler's lower front pin (y, z): the bucket's old B lug boss, moved out
BAR = (K[0], K[1] + D)            # its upper front pin, the hook shaft: the bucket's old K lug boss, moved out
BODY_AT = (0.0, -0.40, D)         # the bucket body's origin in the coupler's frame: on the floor, under the lower pin
HOOKS = dict(offset=BODY_AT, bar=(0.0, BAR[0], BAR[1]), ear_x=0.45, seat_radius=0.08)
COUPLER_MASS = 1100               # a 988-size pin-grab coupler
HEAP = 0.6                        # as the 395's and 352's buckets

ORANGE = (237, 158, 26)          # [0.93, 0.62, 0.10]
TRIM = (51, 54, 59, 255)              # [0.20, 0.21, 0.23]
STEEL = (150, 152, 156, 255)
STACK = (36, 36, 38, 255)             # the stack's own black

BUCKETS = [
    # (item id, mesh it is cut from, old item toml, name, mass, cut face)
    ("bigdig988_rock_bucket", "bigdig988.mesh", "bigdig988.toml", "988 Rock bucket"),
    ("bigdig988_hc_bucket", "bigdig988_big.mesh", "bigdig988_big.toml", "988 High-capacity bucket"),
]


def f(v):
    s = ("%.5f" % (round(v, 5) + 0.0)).rstrip("0")
    s = s + "0" if s.endswith(".") else s
    return "0.0" if s in ("-0.0", "0.0") else s


def vec(v):
    return "[%s]" % ", ".join(f(x) for x in v)


def rd(path):
    return open(path, encoding="utf-8").read()


def wr(path, text):
    open(path, "w", encoding="utf-8", newline="\n").write(text)


def recolour(m):
    """Every shade of the model's CAT yellow (255,205,17; 252,203,16; 241,194,16: r over 200, g 0.78 to 0.83 of r,
    b under 40) to Big Dig orange at the same brightness."""
    n = 0
    for k, b in enumerate(m["verts"]):
        v = bytearray(b)
        for i in range(0, len(v), 28):
            r, g, bl = v[i + 24], v[i + 25], v[i + 26]
            if r > 200 and 0.78 * r <= g <= 0.83 * r and bl < 40:
                v[i + 24:i + 27] = bytes(min(255, round(c * r / 255)) for c in ORANGE)
                n += 1
        m["verts"][k] = bytes(v)
    return n


def part_index(m, name):
    return [p[0] for p in m["parts"]].index(name)


# ---- the coupler drawn ------------------------------------------------------------------------------------------
def coupler_shapes():
    s = mesh_shapes.Shapes()
    side = mesh_shapes.round_hull([(0.0, 0.0), PIN_LO, BAR, (0.10, 0.48)], 0.14)
    for x0, x1 in ((0.24, 0.31), (0.80, 0.87)):
        s.plate_x(side, x0, x1, TRIM)
        s.plate_x(side, -x1, -x0, TRIM)
    ear = mesh_shapes.round_hull([K, BAR], 0.11)
    for x0, x1 in ((0.13, 0.20),):
        s.plate_x(ear, x0, x1, TRIM)
        s.plate_x(ear, -x1, -x0, TRIM)
    s.box((0.87, 0.27, 0.04), (0.0, 0.17, 0.21), 0.0, TRIM)                   # the cross member
    s.box((0.87, 0.04, 0.12), (0.0, 0.46, 0.20), 0.0, TRIM)                   # the top plate
    for (y, z), r, h in (((0.0, 0.0), 0.065, 0.92), (PIN_LO, 0.065, 0.92), (BAR, 0.07, 0.92), (K, 0.06, 0.22)):
        s.cyl_x(y, z, r, -h, h, STEEL)
    for x in (0.87, -0.90):                                                      # the pin keeper bosses
        s.cyl_x(0.0, 0.0, 0.11, x, x + 0.03, TRIM)
    return s


def coupler_boxes():
    """The coupler body's boxes in the item's frame (ground = false): the four side plates, the ears and the cross member."""
    by, bz = B[1], B[2]
    rows = []
    for x in (0.275, 0.835, -0.275, -0.835):
        rows.append(((0.035, 0.32, 0.36), (x, by + 0.17, bz + 0.18)))
    for x in (0.165, -0.165):
        rows.append(((0.035, 0.13, 0.30), (x, by + K[0], bz + 0.08)))
    rows.append(((0.87, 0.27, 0.04), (0.0, by + 0.17, bz + 0.21)))
    return ",\n".join("  { box = %s, at = %s, ground = false }" % (vec(h), vec(a)) for h, a in rows)


# ---- the stack --------------------------------------------------------------------------------------------------
def fix_stack(m):
    """Cut the stack's torn bend off where its straight pipe ends and build a clean slanted top under the flap."""
    ri = part_index(m, "rear")
    fi = part_index(m, "bd_flap_1")
    CX, CZ, R = 0.428, -3.595, 0.153
    # the flap's underside plane, from its vertices in the rear frame (it hangs off the rear, turned half about y)
    fp = m["parts"][fi]
    fx, fy, fz = fp[2]
    flap = []
    for (pp, _, _), v in zip(m["prims"], m["verts"]):
        if pp == fi:
            for i in range(0, len(v), 28):
                x, y, z = struct.unpack_from("<3f", v, i)
                flap.append((fx - x, fy + y, fz - z))          # turned half a turn about y
    # the plane y = a + b z fitted through the flap's lowest points along z
    zs = sorted(flap, key=lambda p: p[2])
    lo_back = min((p for p in flap if p[2] < zs[0][2] + 0.03), key=lambda p: p[1])
    lo_front = min((p for p in flap if p[2] > zs[-1][2] - 0.03), key=lambda p: p[1])
    b = (lo_front[1] - lo_back[1]) / (lo_front[2] - lo_back[2])
    a = lo_back[1] - b * lo_back[2] - 0.012                      # just under the flap

    cut_y, removed = 3.01, 0              # the straight wall is one face from its 2.50 ring to its 3.02 ring
    top_kept = 0.0
    for k, ((pp, slot, _), v, ind) in enumerate(zip(m["prims"], m["verts"], m["idx"])):
        if pp != ri:
            continue
        P = [struct.unpack_from("<3f", v, i) for i in range(0, len(v), 28)]
        near = lambda p: (p[0] - CX) ** 2 + (p[2] - CZ) ** 2 < 0.26 ** 2 and p[1] > 2.2
        keep = []
        for p in P:
            if near(p) and abs(p[1] - 3.02) < 0.0015:
                top_kept = max(top_kept, math.hypot(p[0] - CX, p[2] - CZ))
        for t in range(0, len(ind), 3):
            tri = [P[ind[t + j]] for j in range(3)]
            if all(near(p) and p[1] > cut_y for p in tri):
                removed += 1
                continue
            keep += ind[t:t + 3]
        if len(keep) != len(ind):
            m["idx"][k] = keep
            stack_prim = k
    # the new top: the pipe from just under the kept wall's top to the slanted cut, an inner wall, and the rim
    s = mesh_shapes.Shapes()
    R = top_kept                             # the kept wall's top ring, y 3.02, where the new pipe stands
    seg, y0, t = 32, 3.02, 0.008
    for i in range(seg):
        a0, a1 = 2 * math.pi * i / seg, 2 * math.pi * (i + 1) / seg
        pts = []
        for ang in (a0, a1):
            c, sn = math.cos(ang), math.sin(ang)
            for r in (R, R - t):
                x, z = CX + r * c, CZ + r * sn
                pts.append((x, z, c, sn, a + b * z))
        (xo0, zo0, c0, s0, yo0), (xi0, zi0, _, _, yi0), (xo1, zo1, c1, s1, yo1), (xi1, zi1, _, _, yi1) = pts
        nm = ((c0 + c1) / 2, 0.0, (s0 + s1) / 2)
        s.quad((xo0, y0, zo0), (xo1, y0, zo1), (xo1, yo1, zo1), (xo0, yo0, zo0), nm, STACK)
        s.quad((xi0, y0, zi0), (xi0, yi0, zi0), (xi1, yi1, zi1), (xi1, y0, zi1), tuple(-x for x in nm), STACK)
        L = math.hypot(1.0, b)
        s.quad((xo0, yo0, zo0), (xo1, yo1, zo1), (xi1, yi1, zi1), (xi0, yi0, zi0), (0.0, 1 / L, -b / L), STACK)
    base = len(m["verts"][stack_prim]) // 28
    m["verts"][stack_prim] = bytes(m["verts"][stack_prim]) + bytes(s.verts)
    m["idx"][stack_prim] = m["idx"][stack_prim] + [i + base for i in s.idx]
    return removed, len(s.idx) // 3, top_kept, (a, b)


# ---- the carrier mesh -------------------------------------------------------------------------------------------
def carrier_mesh(path_out):
    m = mesh_io.read_mesh(os.path.join(SRC, "bigdig988.mesh"))
    bi = part_index(m, "bucket")
    m["parts"][bi][0] = "coupler"
    keep = [k for k, p in enumerate(m["prims"]) if p[0] != bi]
    slot = next(p[1] for p in m["prims"] if p[0] == bi)
    m["prims"] = [m["prims"][k] for k in keep]
    m["verts"] = [m["verts"][k] for k in keep]
    m["idx"] = [m["idx"][k] for k in keep]
    s = coupler_shapes()
    m["prims"].append([bi, slot, None])
    m["verts"].append(bytes(s.verts))
    m["idx"].append(s.idx)
    stack = fix_stack(m)
    n = recolour(m)
    assert all(len(i) for i in m["idx"]), "an empty primitive"
    size = mesh_io.write_mesh(path_out, m)
    assert size < 16 * 1024 * 1024, size
    return size, n, stack


# The level reference on every loader bucket's side plates (user, 2026-12-24: "The back edge of the side plate has a
# portion that is parallel with the bottom of the bucket and cutting edge ... a reference for the angle of the cutting
# edge"): the plate's back top corner raised to a flat edge, level with the floor, meeting the plate's sloping top edge
# L forward. Read off each side plate's outline: its back top corner (z, y), its top edge's rise a metre forward, the
# flat's length, and the plate's inner and outer x.
LEVEL_TAB = {
    "bigdig988.mesh": dict(corner=(0.342, 0.749), slope=0.563, length=0.30, x=(1.62, 1.68)),
    "bigdig988_big.mesh": dict(corner=(0.450, 0.865), slope=0.653, length=0.35, x=(2.125, 2.19)),
}


def level_tabs(tab):
    zc, yc = tab["corner"]
    L = tab["length"]
    h, lap = tab["slope"] * L, 0.03          # down into the plate, so no gap shows along the old edge
    poly = mesh_shapes.hull([(yc - lap, zc), (yc - lap + h, zc + L), (yc + h, zc + L), (yc + h, zc)])
    s = mesh_shapes.Shapes()
    xi, xo = tab["x"]
    for x0, x1 in ((xi, xo), (-xo, -xi)):
        s.plate_x(poly, x0, x1, ORANGE + (255,))
    return s


def bucket_mesh(src_mesh, path_out):
    m = mesh_io.read_mesh(os.path.join(SRC, src_mesh))
    bi = part_index(m, "bucket")
    keep = [k for k, p in enumerate(m["prims"]) if p[0] == bi]
    mesh = dict(parts=[["bucket", -1, [0.0, -BODY_AT[1], 0.0], [0.0, 0.0, 0.0, 1.0]]],
                prims=[[0, m["prims"][k][1], m["prims"][k][2]] for k in keep],
                verts=[m["verts"][k] for k in keep], idx=[m["idx"][k] for k in keep])
    n = recolour(mesh)
    s = level_tabs(LEVEL_TAB[src_mesh])       # after the recolour: the tabs are Big Dig orange already
    mesh["prims"].append([0, mesh["prims"][0][1], None])
    mesh["verts"].append(bytes(s.verts))
    mesh["idx"].append(s.idx)
    assert all(len(i) for i in mesh["idx"])
    return mesh_io.write_mesh(path_out, mesh), n


# ---- the bucket items -------------------------------------------------------------------------------------------
def to_body(p):
    """An item-frame point of the old bucket into the bucket body's frame."""
    return (p[0] - B[0], p[1] - B[1] - BODY_AT[1], p[2] - B[2] + D - BODY_AT[2])


def plate_ends(sh):
    """A middle plate's two ends along its length, (z, y), on its centre line."""
    r = math.radians(sh["rot_deg"][0])
    y0, z0, hz = sh["at"][1], sh["at"][2], sh["box"][2]
    return [(z0 + s * hz * math.cos(r), y0 - s * hz * math.sin(r)) for s in (-1, 1)]


def loader_table(shapes):
    """The [bucket] load record of a loader bucket, read off its plates as the game's large bucket's figures stand
    (kit examples/wheel_loader/bucket.toml): the clear width between the side plates, nine tenths of it the cut's;
    the floor plate's top; the back plate's face; the lip's tip; the spill guard's two ends; the side plates' top over
    the floor. Its capacity: the section inside the back, floor, strike line and guard, across the clear width, with
    the heap mounded on the strike line. Returns (text, capacity m3, the lifting hook's place)."""
    bowl = [sh for sh in shapes if abs(sh["at"][0]) < 0.3]
    sides = [sh for sh in shapes if abs(sh["at"][0]) >= 0.3]
    lhw = min(abs(sh["at"][0]) - sh["box"][0] for sh in sides)
    flat = [sh for sh in bowl if abs(math.cos(math.radians(sh["rot_deg"][0]))) > 0.95]
    floor = max(flat, key=lambda sh: sh["box"][2])                   # the long flat plate
    floor_y = floor["at"][1] + floor["box"][1]
    upright = [sh for sh in bowl if abs(math.cos(math.radians(sh["rot_deg"][0]))) < 0.35]
    back_z = min(sh["at"][2] for sh in upright) + max(sh["box"][1] for sh in upright)
    lip = max(bowl, key=lambda sh: sh["at"][2])
    tip = max(plate_ends(lip))                                     # (z, y) of its front end
    guard = max(bowl, key=lambda sh: sh["at"][1])
    g_back, g_front = sorted(plate_ends(guard))
    side_top = max(sh["at"][1] + sh["box"][1] for sh in sides)
    wall = side_top - floor_y
    poly = [(back_z, floor_y), (tip[0], floor_y), tip, g_front, g_back, (back_z, g_back[1])]
    area = 0.5 * abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(poly, poly[1:] + poly[:1])))
    strike = math.dist(tip, g_front)
    cap = 2 * lhw * (area + strike * HEAP / 2)
    text = """
[bucket]                                     # coupler_988.py: read off the plates as the game's large bucket's
half_width = %s
depth = %s
wall_height = %s
heap = %s
load_half_width = %s
floor_y = %s
back_z = %s
lip_z = %s
guard_back = [%s, %s]
guard_front = [%s, %s]
strike_lip = [%s, %s]
""" % (f(0.9 * lhw), f(tip[0]), f(wall), f(HEAP), f(lhw), f(floor_y), f(back_z), f(tip[0]),
       f(g_back[0]), f(g_back[1]), f(g_front[0]), f(g_front[1]), f(tip[0]), f(tip[1]))
    return text, cap, (g_back[1], g_back[0])


def bucket_item(old_toml, name, mesh_file):
    text = rd(os.path.join(SRC, old_toml))
    blk = re.search(r'(?ms)^\[\[body\]\]\nname = "rock_bucket"\n(.*?)(?=^\[\[)', text).group(1)
    mass = float(re.search(r"(?m)^mass = (\S+)", blk).group(1))
    face = re.search(r"face = \{ width = (\S+), height = (\S+), thickness = (\S+), at = \[([^\]]*)\] \}", blk)
    fat = to_body([float(x) for x in face.group(4).split(",")])
    shapes = []
    for row in re.finditer(r"\{ box = \[([^\]]*)\], at = \[([^\]]*)\], rot_deg = \[([^\]]*)\], grains = true \}", blk):
        box = [float(x) for x in row.group(1).split(",")]
        at = to_body([float(x) for x in row.group(2).split(",")])
        rot = [float(x) for x in row.group(3).split(",")]
        shapes.append(dict(box=box, at=list(at), rot_deg=rot))
    # the mouth: the floor and lip plates, the middle plates from the floor's lowest forward
    bowl = [sh for sh in shapes if abs(sh["at"][0]) < 0.3]
    floor_y = min(sh["at"][1] for sh in bowl)
    for sh in bowl:
        sh["mouth"] = sh["at"][1] < floor_y + 0.06 and sh["at"][2] > min(x["at"][2] for x in bowl) + 0.5
    table, cap, hook = loader_table(shapes)
    full = "%s %.1f m3 / %.1f yd3" % (name, cap, cap * 1.30795)
    rows = ",\n".join("  { box = %s, at = %s, rot_deg = %s, grains = true%s }"
                      % (vec(sh["box"]), vec(sh["at"]), vec(sh["rot_deg"]), ", mouth = true" if sh.get("mouth") else "")
                      for sh in shapes)
    item = '''# %s, an attachment for any loader bracket (tools/coupler_988.py): the Big Dig 988's bucket off its quick coupler,
# its frame the bucket body's, +x left, +y up, +z toward the lip, its origin on the floor under the lower hook pin.

name = "%s"

[[body]]
name = "bucket"
part = "bucket"
mass = %s
cut = { sharpness = 0.02, face = { width = %s, height = %s, thickness = %s, at = %s } }
shape = [
%s
]

# The hooks: the bucket's lug bosses on the 988 coupler's two front pins, the upper one the shaft.
[hooks]
offset = %s
bar = %s
ear_x = %s
seat_radius = %s
%s
[[recovery]]
body = "bucket"
side = "rear"
name = "hook"
at = %s
face = [0.0, 0.6, -0.8]
drawn = false

[model]
file = "%s"
axes = ["left", "up", "forward"]
color = [0.93, 0.62, 0.10]
trim = [0.20, 0.21, 0.23]
''' % (full, full, f(mass), face.group(1), face.group(2), face.group(3), vec(fat), rows,
       vec(HOOKS["offset"]), vec(HOOKS["bar"]), f(HOOKS["ear_x"]), f(HOOKS["seat_radius"]), table,
       vec((0.0, hook[0], hook[1])), mesh_file)
    return item, full, cap, shapes


# ---- the carrier item -------------------------------------------------------------------------------------------
STEP_RTD = r'''
-- ======================================================================
-- Big Dig 988 on a quick coupler (tools/coupler_988.py, 2026-12-23):
--   return to dig, on its own key: the bucket rolls to flat (its floor level with the front frame) and the boom
--   comes down to dig height, the bucket on the ground; either lever moved past a fifth cancels it;
--   the coupler hangs on the coupler_mount gimbal: its level turn is set to the lift's stroke at the end of the
--   tick (below), so the curl is the bucket's attitude on the front frame and no Z bar is solved.
-- The step above is wrapped here.
-- ======================================================================
local rtdInner = step
local RTD_BOOM = 0.0          -- the boom's angle with the bucket's floor on the ground
local RTD_CANCEL = 0.2
local rtdOn = false
local rtdCurl = machine.ram("curl_ram")
local rtdLift = machine.ram("boom_ram")
local rtdHold = machine.grade("hold")
local function rtdClamp(x: number, a: number, b: number): number return math.max(a, math.min(b, x)) end
local function rtdToast(s: string) pcall(machine.toast, s) end

function step(dt: number)
    if machine.pressed("rtd") then
        rtdOn = not rtdOn
        rtdToast(if rtdOn then "Return to dig" else "Return to dig off")
    end
    if rtdOn and (math.abs(machine.lever("lift")) > RTD_CANCEL or math.abs(machine.lever("tilt")) > RTD_CANCEL) then
        rtdOn = false
    end
    if not rtdOn then
        rtdInner(dt)
        return
    end
    rtdHold:let_go()
    local boom = machine.joint("boom_joint")
    local att = machine.joint("coupler_mount.curl")  -- the bucket's pitch on the front frame, 0 flat
    local eb = RTD_BOOM - boom
    rtdLift:ask(rtdClamp(eb / 4, -1, 1), if eb < 0 then LOWER_GAIN else 1)
    rtdCurl:ask(rtdClamp(-att / 6, -1, 1), 0.75)    -- the tilt at 0.75 of its rate here (user, 2026-12-24)
    if math.abs(eb) < 0.8 and math.abs(att) < 1.5 then
        rtdOn = false
        rtdLift:ask(0, 1)
        rtdCurl:ask(0, 1)
        rtdToast("Ready to dig")
    end
end
'''

# Last in the step script, after every ask of the tick (the fuel's included, which asks the rams 0 when empty): the
# coupler's level turn set to the lift's stroke, the kit loader's Z bar (level:set(lift:command())).
STEP_LEVEL = r'''
-- ======================================================================
-- The Z bar (tools/coupler_988.py, 2026-12-24, the kit loader's): the coupler_mount's level turn set to the lift
-- ram's command, last in the tick, so the coupler keeps its attitude on the front frame through a lift.
-- ======================================================================
local zbarLevel = machine.axis("coupler_mount.level")
local zbarLift = machine.ram("boom_ram")
local zbarInner = step
function step(dt: number)
    zbarInner(dt)
    zbarLevel:set(zbarLift:command())
end
'''


def gimbal_step(src):
    """The 988's own step with its solved Z bar taken out (user, 2026-12-24: the empty bucket "shakes back and forth";
    "Why do we need the script to correct the tilt cylinder?"): the lift, the grade hold and the float as they were, and
    the tilt lever working the curl ram, rackback at RACKBACK_SHARE; at rest the curl is not asked, its row's ask
    standing, so the bracket draws a tool home undisturbed."""
    jr = 'local lo, hi = machine.joint_range("curl_joint")\n'
    assert src.count(jr) == 1
    note_old = ("--   the Z bar: with the tilt lever at rest the tilt cylinder holds its length, as its oil does, and the\n"
                "--   bucket goes where the linkage puts it: each tick the curl at which the cylinder is that long at the\n"
                "--   boom's angle is solved and the curl ram driven there. Through a lift the linkage keeps the bucket\n"
                "--   within about 8 degrees of level, and the drawn cylinder does not stretch.\n")
    assert src.count(note_old) == 1
    src = src.replace(note_old,
                      "--   the Z bar: the coupler hangs on the coupler_mount gimbal, whose level turn is set to the lift ram's\n"
                      "--   command last in the tick (tools/coupler_988.py), so the bucket keeps its attitude on the front\n"
                      "--   frame through a lift and the tilt lever works that attitude; nothing is solved or corrected.\n")
    head = src[:src.index("\n-- The Z bar in the model's frame")].replace(jr, "")
    body = src[src.index("function step(dt: number)"):src.index('    local boom = machine.joint("boom_joint")\n'
                                                                  '    local bucket = machine.joint("curl_joint")')]
    return (head + "\n\n-- (tools/coupler_988.py) No solved Z bar: the coupler_mount gimbal's level turn keeps the bucket's"
            "\n-- attitude through a lift, set at the end of the step script.\n"
            "local lastErr = 0\nlocal wasHolding = false\n\n" + body +
            "    if math.abs(tilt) > 0.08 then\n"
            "        curl:ask(if tilt > 0 then tilt * RACKBACK_SHARE else tilt, 1)\n"
            "    end\nend\n")


def carrier_toml(fuel):
    rock = rd(os.path.join(SRC, "bigdig988.toml"))
    big = rd(os.path.join(SRC, "bigdig988_big.toml"))
    t = rock
    t = t.replace('name = "Big Dig 988 CAT - Rock Bucket"', 'name = "Big Dig 988%s"' % (" with fuel" if fuel else ""))
    t = t.replace("color = [1.0, 0.804, 0.067]\ntrim = [0.27, 0.29, 0.30]",
                  "color = [0.93, 0.62, 0.10]\ntrim = [0.20, 0.21, 0.23]")
    # the frame masses of the big bucket's item: the heavier counterweight
    for body in ("rear", "front", "boom"):
        get = lambda s: re.search(r'(?ms)^\[\[body\]\]\nname = "%s"\n.*?(?=^\[\[)' % body, s).group(0)
        t = t.replace(get(rock), get(big))
    t = t.replace('[[body]]\nname = "boom"\npart = "boom"\n',
                  '[[body]]\nname = "boom"\npart = "boom"\ndrawn = "joint"\nsleeps = false\n'
                  'solver = { velocity_steps = 40, position_steps = 8 }\n')
    old = re.search(r'(?ms)^\[\[body\]\]\nname = "rock_bucket"\n.*?(?=^\[\[)', t).group(0)
    t = t.replace(old, '''# The quick coupler, the [bracket]'s body: its origin the boom's pin, its frame the coupler's, the bucket's before.
[[body]]
name = "coupler"
part = "coupler"
drawn = "joint"
origin = %s
mass = %d
inertia = "shapes"
friction = 0.2
sleeps = false
solver = { velocity_steps = 40, position_steps = 8 }
shape = [
%s
]

''' % (vec(B), COUPLER_MASS, coupler_boxes()))
    # The coupler on a gimbal, the kit loader's bracket_mount (user, 2026-12-24, the solved Z bar's shake): a level turn
    # set to the lift's stroke and the curl the attitude on the front frame, its hard stops the old hinge's on the boom
    # (-137 to 45) at the boom's stops (-8 to 77): attitude -60 to 37.
    hinge = ('[[joint]]\nname = "curl_joint"\nkind = "hinge"\nparent = "boom"\nchild = "rock_bucket"\n'
             'at = [0,-0.56,4.57]\naxis = [-1,0,0]\nmin_deg = -137\nmax_deg = 45\n')
    assert t.count(hinge) == 1, "the curl hinge moved"
    t = t.replace(hinge, '''[[joint]]
name = "coupler_mount"
kind = "gimbal"
parent = "boom"
child = "coupler"
at = [0,-0.56,4.57]
axes = [
  { name = "level", axis = [1, 0, 0], set = true, reads = "boom_joint", rod = "set" },
  { name = "curl", axis = [-1, 0, 0], min_deg = -60, max_deg = 37, hard_stops = true },
]
''')
    # The front half square to the rear and the rear axle oscillating instead, the kit loader's (user, 2026-12-24: "a
    # left to right rocking" of the front end with the bucket off): the old articulation roll of +-4 degrees, sprung
    # only past 1, let the front half rock free in between.
    roll_old = '{ name = "roll", axis = [0,0,1], min_deg = -4, max_deg = 4 }'
    assert t.count(roll_old) == 1
    t = t.replace(roll_old, '{ name = "roll", axis = [0,0,1], min_deg = 0, max_deg = 0 }')
    spring = re.search(r'(?ms)^\[\[roll_spring\]\]\nname = "roll_support"\n.*?(?=^\[\[)', t).group(0)
    t = t.replace(spring, "")
    rear_old = '[[axle]]\nname = "rear_axle"\nbody = "rear"\nz = -2.315\ny = 0.0\ntrack = 2.55\nmount = "tyre"\n'
    assert t.count(rear_old) == 1
    t = t.replace(rear_old, rear_old + 'oscillate = { pivot_y = 0.17, roll_max_deg = 13, roll_rate = 1.0, roll_friction = 0.03, '
                  'roll_spring = 10.0, roll_spring_from_deg = 8, roll_spring_to_deg = 15 }\n')
    assert t.count('joint = "curl_joint"') == 1
    t = t.replace('joint = "curl_joint"', 'joint = "coupler_mount.curl"')
    t = re.sub(r'(?m)^force = 392000\nlever = 1\.7682$',
               "force = 392000\nlever = 2.2\ninertia = %s\ndamping = 10.0\nhung_reach = 1.0\nyields = true"
               % f(COUPLER_MASS * 0.36), t)
    t = t.replace('edge = { body = "rock_bucket", across = [1.0, 0.0, 0.0], width = 3.18 }', 'edge = "pinned"')
    # The lift carries what the coupler pins (user, 2026-12-24: "The coupler is a bit unstable", a buzz with a loaded
    # bucket): a pinned attachment is no body on the boom's joint, so the lift's drive is told it, the kit loader's way,
    # the arm's mass x length^2 / 3 and the bucket and its load hung at the arm's length, the arm pin to the coupler pin.
    arm_len = math.hypot(B[1] - 1.68, B[2] - 0.86)
    lift_old = 'name = "boom_ram"\njoint = "boom_joint"\npump = "pump"\nrate_deg = 10.6\nforce = 2272125\nfloat_relief = 4000\nlever = 0.9116\n'
    assert t.count(lift_old) == 1
    t = t.replace(lift_old, lift_old + "inertia = %d\nhung_reach = %s\n" % (round(4564 * arm_len ** 2 / 3, -2), f(round(arm_len, 2))))
    # Reverse as fast as forward (user, 2026-12-24: "Match forward"; the forward gears backward were "still slow"):
    # one reverse gear, the top forward one, as the game's large loader's [-1.1].
    rev_old = "reverse_ratios = [-5.089, -2.870, -1.645]"
    assert t.count(rev_old) == 1
    t = t.replace(rev_old, "reverse_ratios = [-1.100]")
    assert "rock_bucket" not in t
    t += '''
# Return to dig (the step script): the bucket flat and the boom down to dig height; either lever cancels it.
[[control]]
name = "rtd"
label = "Return to dig"
kind = "press"
key = "U"
pad = "RB"

# The attachment lock, the game's Attachment lock press: lets go of what the coupler pins, or draws one home.
[[control]]
name = "lock"
label = "Attachment lock"
kind = "press"
key = "Y"

# The attachment lever, the game's row of that label: a pinned plow's angle, a flipper's flaps, the forks' tines.
[[control]]
name = "slew"
label = "Attachment lever"
kind = "axis"
key = "E / Q"
pad = "d-pad up / d-pad down"
stick = "right button 1 / left button 1"

# The quick coupler: its hook shaft the coupler's upper front pin; the boom lets down past its stop with nothing on
# it, so the shaft drops out of the hooks of an attachment standing on the ground.
[bracket]
body = "coupler"
bar = %s
curl = "curl_ram"
release = { joint = "boom_joint", min_deg = -12 }
lock = "lock.value"
slew = "slew.value"
lock_reach = 0.3
assist_s = 0.5
ask_reach = 4.0
keep_reach = 8.0
takes = ["bucket", "large_bucket", "loader_planing_bucket", "loader_rock_bucket", "plow", "flipper", "forks", "jib"]
''' % vec((0.0, B[1] + BAR[0], B[2] + BAR[1]))
    return t


def main():
    if os.path.exists(out_root):
        sys.exit("out folder exists: " + out_root)
    os.makedirs(out_root)
    base_files = ["LaBambaHorn.wav", "engine_hauler_1.wav", "engine_hauler_2.wav", "engine_hauler_3.wav",
                  "engine_hauler_4.wav", "hauler_start.wav", "bigdig988_rig.toml", "bigdig988_cab.luau",
                  "cat988_render.luau"]
    report = []
    for fuel in (False, True):
        mod = "bigdig988_fuel" if fuel else "bigdig988"
        sfx = "_fuel" if fuel else ""
        out = os.path.join(out_root, mod)
        os.makedirs(out)
        for fn in base_files:
            shutil.copy2(os.path.join(SRC, fn), os.path.join(out, fn))
        size, n, stack = carrier_mesh(os.path.join(out, "bigdig988.mesh"))
        report.append("%s: carrier mesh %.2f MB, %d vertices to orange, stack: %d torn triangles off, %d new, "
                      "straight pipe kept to y %.3f, outlet plane y = %.3f + %.3f z" % (mod, size / 2 ** 20, n, *stack[:3], *stack[3]))
        step = gimbal_step(rd(os.path.join(SRC, "bigdig988_step.luau"))) + STEP_RTD
        cab = rd(os.path.join(SRC, "bigdig988_cab.luau"))
        render = rd(os.path.join(SRC, "cat988_render.luau"))
        # the old curl hinge's angle on the boom is the gimbal's curl (the attitude) less the boom's angle
        for old, new in (('att = num(machine.joint, "boom_joint") + num(machine.joint, "curl_joint"),',
                          'att = num(machine.joint, "coupler_mount.curl"),'),
                         ('local bj, cj = num(machine.joint, "boom_joint"), num(machine.joint, "curl_joint")',
                          'local bj = num(machine.joint, "boom_joint")\n\tlocal cj = num(machine.joint, "coupler_mount.curl") - bj')):
            assert cab.count(old) == 1, old
            cab = cab.replace(old, new)
        old = 'local a=math.rad(machine.joint("curl_joint"))'
        assert render.count(old) == 1
        render = render.replace(old, 'local a=math.rad(machine.joint("coupler_mount.curl")-machine.joint("boom_joint"))')
        toml = carrier_toml(fuel)
        if fuel:
            fs = lambda fn: rd(os.path.join(FUEL_SRC, fn))
            cut = lambda s: s[s.index("\n-- ======================================================================\n-- Fuel"):]
            step += cut(fs("bigdig988_step.luau"))
            cab += cut(fs("bigdig988_cab.luau"))
            render += cut(fs("cat988_render.luau"))
            ft = fs("bigdig988.toml")
            toml += ft[ft.index("\n# ---- Fuel (multiplayer-safe) ----"):]
        step += STEP_LEVEL      # last, after every ask of the tick, the fuel's included
        assert "curl_joint" not in step + cab + render + toml
        wr(os.path.join(out, "bigdig988_step.luau"), step)
        wr(os.path.join(out, "bigdig988_cab.luau"), cab)
        wr(os.path.join(out, "cat988_render.luau"), render)
        wr(os.path.join(out, "bigdig988.toml"), toml)
        items = ['[[item]]\nid = "bigdig988%s"\nfile = "bigdig988.toml"\n' % sfx]
        for bid, src_mesh, old_toml, name in BUCKETS:
            mesh_file = bid + ".mesh"
            bsize, bn = bucket_mesh(src_mesh, os.path.join(out, mesh_file))
            item, full, cap, _ = bucket_item(old_toml, name, mesh_file)
            wr(os.path.join(out, bid + ".toml"), item)
            items.append('[[item]]\nid = "%s%s"\nfile = "%s.toml"\n' % (bid, sfx, bid))
            report.append("  %s%s: %s (%.2f MB mesh)" % (bid, sfx, full, bsize / 2 ** 20))
        wr(os.path.join(out, "mod.toml"), '''format = 2
id = "%s"
name = "Big Dig 988%s"
author = "CAT 988 V19 personal conversion (model); Big Dig 988 setup%s"
version = %d

%s''' % (mod, " with fuel" if fuel else "", "; fuel" if fuel else "", FUEL_VERSION if fuel else VERSION,
         "\n".join(items)))
    print("\n".join(report))


if __name__ == "__main__":
    main()
