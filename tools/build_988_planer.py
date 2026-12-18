"""Build the Big Dig 988 Planer: the fuel Big Dig 988's rock bucket item with a cold planer head on the bucket pin.

  - the head: a 3.2 m milling drum (the rock bucket's edge width) with two spiral rows of picks, its housing, side
    plates with skid shoes, a mounting frame on the bucket pins, the drum's hydraulic motor on the left end and a
    discharge chute on the right end. It hangs where the bucket did, so the boom, the tilt linkage and the cab work
    as on the 988.
  - depth by hand with the boom (the user's call): the drum mills whatever it reaches, down to its picks' bottom. The
    skid shoes stand 0.30 m above that, so they meet the uncut ground beside the lane and stop the cut there.
  - milling on N (a toggle): the step script cuts the ground under the drum through the mod loader's extended Luau
    (terrain.dig, one 0.25 m cell at a time) and drops the millings in a windrow to the right of the head
    (terrain.fill): concrete, asphalt and rock as gravel, other ground as itself.
  - the drum spins while milling is on and the engine runs (render script, from a hidden dial the step script turns).

Run:  python tools\\build_988_planer.py
Reads the repo's mods/bigdig988_fuel (its rock bucket item); writes mods/bigdig988_planer and installs it.
"""
import math
import os
import re
import shutil
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import mesh_io

SRC = os.path.join(ROOT, "repo", "mods", "bigdig988_fuel")
OUT = os.path.join(ROOT, "mods", "bigdig988_planer")
INSTALL = os.path.join(os.environ["APPDATA"], "Dirt Town", "34204154", "mods", "bigdig988_planer")
LOADER_TOOLS = os.path.join(ROOT, "reference", "DirtTownModLoader", "tools")
MOD_ID = "bigdig988_planer"
ITEM_ID = "bigdig988_planer"
VERSION = 9

# The head, in the item frame (+x left, +y up, +z forward) with the boom at 0 deg and the curl at 0 deg, where the
# rock bucket's floor sat on the ground. The bucket pin is the head body's origin.
PIN = (0.0, -0.56, 4.57)
DRUM_C = (0.0, -0.45, 5.80)        # the drum's centre
DRUM_R = 0.48                      # its core
PICK_R = 0.60                      # its picks' reach: the cut's bottom is DRUM_C.y - PICK_R
HALF_CUT = 1.60                    # 3.2 m of cut
SKID_LIFT = 0.30                   # the skids' soles stand this far above the picks' bottom: the deepest cut
HEAD_MASS = 3800
WINDROW_X = -(HALF_CUT + 1.40)     # the millings are thrown out this far to the right of the drum's middle
HOOD_R = 0.74                      # the hood's radius about the drum's axle
HOOD_A0, HOOD_A1 = 70, 215         # it covers from 70 deg (ahead, up) over the top to 215 deg (behind, down): the front is open


def sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


DRUM_L = sub(DRUM_C, PIN)          # the drum's centre from the pin, in the head's frame

# ---------------------------------------------------------------------------------------------------------- geometry
SLOT = {"paint": 0, "trim": 1, "rubber": 2, "steel": 3, "dark": 4}


class Prims:
    """Triangles by (part, slot), as the .mesh keeps them: position, normal, colour per vertex."""

    def __init__(self):
        self.groups = {}

    def add(self, part, slot, tris, colour):
        g = self.groups.setdefault((part, SLOT[slot]), ([], []))
        verts, idx = g
        c = bytes(int(max(0, min(1, v)) * 255) for v in colour) + b"\xff"
        for a, b, d in tris:
            n = cross(sub(b, a), sub(d, a))
            ln = math.sqrt(sum(v * v for v in n)) or 1.0
            n = tuple(v / ln for v in n)
            for p in (a, b, d):
                idx.append(len(verts))
                verts.append(struct.pack("<3f3f", *p, *n) + c)


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def obox(c, ax, ay, az, hx, hy, hz):
    """An oriented box: centre c, unit axes ax, ay, az and half sizes. Triangles wound outward."""
    def p(sx, sy, sz):
        return tuple(c[i] + ax[i] * sx * hx + ay[i] * sy * hy + az[i] * sz * hz for i in range(3))
    faces = [
        ((1, -1, -1), (1, 1, -1), (1, 1, 1), (1, -1, 1)),
        ((-1, -1, 1), (-1, 1, 1), (-1, 1, -1), (-1, -1, -1)),
        ((-1, 1, -1), (-1, 1, 1), (1, 1, 1), (1, 1, -1)),
        ((-1, -1, 1), (-1, -1, -1), (1, -1, -1), (1, -1, 1)),
        ((-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)),
        ((1, -1, -1), (-1, -1, -1), (-1, 1, -1), (1, 1, -1)),
    ]
    tris = []
    for f in faces:
        q = [p(*v) for v in f]
        tris += [(q[0], q[1], q[2]), (q[0], q[2], q[3])]
    return tris


def box(lo, hi):
    c = tuple((a + b) / 2 for a, b in zip(lo, hi))
    h = tuple((b - a) / 2 for a, b in zip(lo, hi))
    return obox(c, (1, 0, 0), (0, 1, 0), (0, 0, 1), *h)


def cyl_x(c, r, x0, x1, n=24):
    """A capped cylinder along x."""
    tris = []
    for i in range(n):
        a0, a1 = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
        p0 = (c[1] + r * math.cos(a0), c[2] + r * math.sin(a0))
        p1 = (c[1] + r * math.cos(a1), c[2] + r * math.sin(a1))
        A, B = (x0, *p0), (x0, *p1)
        C, D = (x1, *p1), (x1, *p0)
        tris += [(A, D, C), (A, C, B)]
        tris += [((x1, c[1], c[2]), C, D), ((x0, c[1], c[2]), A, B)]
    return [(t[0], t[2], t[1]) for t in tris]      # wound outward


def cyl(a, b, r, n=12):
    """A capped cylinder from point a to point b."""
    d = sub(b, a)
    ln = math.sqrt(sum(v * v for v in d))
    z = tuple(v / ln for v in d)
    t = (1, 0, 0) if abs(z[0]) < 0.9 else (0, 1, 0)
    x = cross(t, z)
    lx = math.sqrt(sum(v * v for v in x))
    x = tuple(v / lx for v in x)
    y = cross(z, x)
    tris = []
    for i in range(n):
        a0, a1 = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
        o0 = tuple(r * (math.cos(a0) * x[k] + math.sin(a0) * y[k]) for k in range(3))
        o1 = tuple(r * (math.cos(a1) * x[k] + math.sin(a1) * y[k]) for k in range(3))
        A = tuple(a[k] + o0[k] for k in range(3))
        B = tuple(a[k] + o1[k] for k in range(3))
        C = tuple(b[k] + o1[k] for k in range(3))
        D = tuple(b[k] + o0[k] for k in range(3))
        tris += [(A, B, C), (A, C, D), (a, B, A), (b, D, C)]
    return tris


YELLOW = (1, 1, 1)                 # the paint slot is tinted by [model] color
DARK = (0.16, 0.17, 0.18)
STEEL = (0.62, 0.63, 0.65)
WORN = (0.45, 0.44, 0.42)
BLACK = (0.08, 0.08, 0.09)


def head_geometry(pr, head):
    """The head's frame, housing, plates, skids, motor and chute, in the head part's frame (the pin at 0)."""
    def L(p):
        return sub(p, PIN)

    def B(lo, hi, slot, col):
        pr.add(head, slot, box(L(lo), L(hi)), col)

    cz, cy = DRUM_C[2], DRUM_C[1]
    top = cy + HOOD_R + 0.02
    back = cz - 0.78
    side = HALF_CUT + 0.06
    sole = cy - PICK_R + SKID_LIFT
    # mounting frame on the bucket pins: two ears, a cross tube at the pin, a coupler plate
    for sx in (-1, 1):
        B((sx * 0.42 - 0.04, -0.85, 4.40), (sx * 0.42 + 0.04, 0.55, back + 0.02), "dark", DARK)
        B((sx * 0.42 - 0.07, 0.30, 4.48), (sx * 0.42 + 0.07, 0.55, 4.70), "dark", DARK)
    pr.add(head, "steel", cyl_x(L(PIN), 0.11, -0.55, 0.55, 16), STEEL)
    B((-1.20, sole, back - 0.10), (1.20, top - 0.05, back), "dark", DARK)
    for y in (-0.55, -0.05, 0.40):
        B((-1.20, y - 0.06, back - 0.22), (1.20, y + 0.06, back - 0.10), "dark", DARK)
    # the hood: an open-front shell over the back and top of the drum (HOOD_A0 to HOOD_A1, degrees from straight
    # ahead towards up), so the front of the drum meets whatever the loader drives it into
    n = 12
    for i in range(n):
        a0 = math.radians(HOOD_A0 + (HOOD_A1 - HOOD_A0) * i / n)
        a1 = math.radians(HOOD_A0 + (HOOD_A1 - HOOD_A0) * (i + 1) / n)
        am = (a0 + a1) / 2
        rad = (0, math.sin(am), math.cos(am))
        tan = (0, math.cos(am), -math.sin(am))
        c = (0.0, cy + HOOD_R * math.sin(am), cz + HOOD_R * math.cos(am))
        half = HOOD_R * (a1 - a0) / 2 + 0.01
        pr.add(head, "paint", obox(L(c), (1, 0, 0), rad, tan, side, 0.03, half), YELLOW)
    # its leading lip, a steel edge along the front
    a = math.radians(HOOD_A0)
    pr.add(head, "steel", cyl_x(L((0, cy + (HOOD_R + 0.02) * math.sin(a), cz + (HOOD_R + 0.02) * math.cos(a))),
                                0.04, -side, side, 10), STEEL)
    # the rear wall from the frame to the hood
    a = math.radians(HOOD_A1)
    B((-side, cy + HOOD_R * math.sin(a) - 0.04, back), (side, top - 0.08, cz - 0.50), "paint", YELLOW)
    for sx in (-1, 1):
        # side plate over the back half only, with a bearing arm forward to the drum's axle
        x0, x1 = sorted((sx * side, sx * (side + 0.06)))
        B((x0, sole, back - 0.05), (x1, top, cz + 0.05), "paint", YELLOW)
        B((x0, cy - 0.28, cz - 0.10), (x1, cy + 0.28, cz + 0.32), "paint", YELLOW)
        pr.add(head, "steel", cyl_x(L(DRUM_C), 0.16, x0 - 0.01, x1 + 0.01, 16), STEEL)
        # skid shoe under the side plate, its sole SKID_LIFT above the picks' bottom
        x2, x3 = sorted((sx * (side - 0.02), sx * (side + 0.10)))
        B((x2, sole, back - 0.15), (x3, sole + 0.12, cz + 0.20), "steel", WORN)
        pr.add(head, "steel", obox(L((sx * (side + 0.04), sole + 0.10, cz + 0.25)), (1, 0, 0),
                                   (0, math.cos(0.6), math.sin(0.6)), (0, -math.sin(0.6), math.cos(0.6)),
                                   0.06, 0.03, 0.12), WORN)
    # a black band and the lifting eyes on top
    B((-side + 0.05, top - 0.01, cz - 0.30), (side - 0.05, top + 0.005, cz - 0.15), "dark", BLACK)
    for sx in (-1, 1):
        pr.add(head, "steel", cyl((sx * 1.0, top - PIN[1] + 0.03, cz - PIN[2] - 0.45),
                                  (sx * 1.0, top - PIN[1] + 0.03, cz - PIN[2] - 0.15), 0.06, 10), STEEL)
    # the drum's hydraulic motor on the left end, with its two hoses back to the frame
    mx0 = side + 0.06
    pr.add(head, "dark", cyl_x(L(DRUM_C), 0.30, mx0, mx0 + 0.10, 20), DARK)
    pr.add(head, "steel", cyl_x(L(DRUM_C), 0.20, mx0 + 0.10, mx0 + 0.42, 20), STEEL)
    for dz in (-0.08, 0.08):
        pr.add(head, "dark", cyl(L((mx0 + 0.30, cy + 0.15, cz + dz)), L((0.55, 0.45, 4.85 + dz)), 0.035, 8), BLACK)
    # the discharge chute on the right end, behind the drum's axle: the millings are thrown out of it to the right
    x0 = -(side + 0.06)
    B((x0 - 0.55, cy - 0.30, cz - 0.75), (x0, cy + 0.45, cz - 0.12), "paint", YELLOW)
    B((x0 - 0.62, cy - 0.38, cz - 0.77), (x0 - 0.55, cy + 0.40, cz - 0.10), "steel", STEEL)
    B((x0 - 0.55, cy - 0.38, cz - 0.77), (x0, cy - 0.30, cz - 0.10), "dark", DARK)


def drum_geometry(pr, drum):
    """The drum, about its own centre: core, end rings, two spiral rows of picks running in from each end."""
    pr.add(drum, "dark", cyl_x((0, 0, 0), DRUM_R, -HALF_CUT + 0.02, HALF_CUT - 0.02, 28), DARK)
    for x in (-HALF_CUT + 0.02, HALF_CUT - 0.06):
        pr.add(drum, "steel", cyl_x((0, 0, 0), DRUM_R + 0.05, x, x + 0.04, 28), STEEL)
    n = 26
    for side in (-1, 1):
        for row in (0, 1):
            for k in range(n):
                t = k / (n - 1)
                x = side * (HALF_CUT - 0.10 - t * (HALF_CUT - 0.10))
                a = row * math.pi + t * 1.6 * math.pi
                rad = (0, math.cos(a), math.sin(a))
                tan = (0, -math.sin(a), math.cos(a))
                base = tuple(v * (DRUM_R + 0.03) for v in rad)
                base = (x, base[1], base[2])
                # holder block, then the pick leaning forward in the turn
                pr.add(drum, "dark", obox(base, (1, 0, 0), rad, tan, 0.03, 0.035, 0.05), BLACK)
                tip_c = tuple(base[i] + rad[i] * 0.06 + tan[i] * 0.02 for i in range(3))
                pr.add(drum, "steel", obox(tip_c, (1, 0, 0), rad, tan, 0.014, 0.05, 0.014), STEEL)


def build_mesh(src_mesh, out_mesh):
    m = mesh_io.read_mesh(src_mesh)
    names = [p[0] for p in m["parts"]]
    head = names.index("bucket")
    keep = [i for i, (part, _, _) in enumerate(m["prims"]) if part != head]
    m["prims"] = [m["prims"][i] for i in keep]
    m["verts"] = [m["verts"][i] for i in keep]
    m["idx"] = [m["idx"][i] for i in keep]
    drum = len(m["parts"])
    m["parts"].append(["planer_drum", head, list(DRUM_L), [0.0, 0.0, 0.0, 1.0]])
    m["parts"].append(["planer_drum_axis", drum, [1.0, 0.0, 0.0], [0.0, 0.0, 0.0, 1.0]])
    pr = Prims()
    head_geometry(pr, head)
    drum_geometry(pr, drum)
    tris = 0
    for (part, slot), (verts, idx) in pr.groups.items():
        m["prims"].append([part, slot, None])
        m["verts"].append(b"".join(verts))
        m["idx"].append(idx)
        tris += len(idx) // 3
    size = mesh_io.write_mesh(out_mesh, m)
    print("mesh: %d head and drum triangles, %d bytes" % (tris, size))


# ------------------------------------------------------------------------------------------------------------ toml
def head_body():
    cz, cy = DRUM_C[2], DRUM_C[1]
    top, back = cy + HOOD_R + 0.02, cz - 0.78
    sole = cy - PICK_R + SKID_LIFT
    side = HALF_CUT + 0.06

    def shape(lo, hi, ground):
        c = [(a + b) / 2 for a, b in zip(lo, hi)]
        h = [(b - a) / 2 for a, b in zip(lo, hi)]
        return "  { box = [%.3f, %.3f, %.3f], at = [%.3f, %.3f, %.3f], ground = %s }" % (*h, *c, ground)
    shapes = [
        shape((-side, cy + 0.10, back), (side, top, cz + 0.20), "true"),         # the hood, the back half only
        shape((-1.2, sole, back - 0.22), (1.2, 0.55, back), "true"),           # mounting frame
        shape((side - 0.02, sole, back - 0.15), (side + 0.10, sole + 0.30, cz + 0.20), "true"),   # left skid
        shape((-side - 0.10, sole, back - 0.15), (-side + 0.02, sole + 0.30, cz + 0.20), "true"),  # right skid
    ]
    return ('[[body]]\nname = "planer_head"\npart = "bucket"\norigin = [%g, %g, %g]\nmass = %d\n'
            '# The drum itself has no ground shape: it mills its way down (the step script). The game wants a body to meet the\n'
            '# ground with all its shapes or none, so every shape here stands at or above the skids\' soles: the skids, on the\n'
            '# uncut ground beside the lane, stop the cut at its deepest.\nshape = [\n%s\n]\n\n'
            % (*PIN, HEAD_MASS, ",\n".join(shapes)))


MILL_PARTS = '''
# ---- Big Dig 988 Planer ----
[[control]]
name = "mill"
label = "Milling drum"
kind = "toggle"
key = "N"

# A hidden dial: milling's switch, turned by the step script, so the render script (which cannot read levers) spins
# the drum on every game.
[[body]]
name = "mill_dial"
mass = 5
inertia = [0.05, 0.05, 0.05]
shape = [{ box = [0.02, 0.02, 0.02], at = [0.0, 0.3, -1.0], ground = false }]

[[joint]]
name = "mill_switch"
kind = "hinge"
parent = "rear"
child = "mill_dial"
at = [0.0, 0.3, -1.0]
axis = [0.0, 1.0, 0.0]
min_deg = -10
max_deg = 10

[[ram]]
name = "mill_switch_ram"
joint = "mill_switch"
pump = "pump"
rate_deg = 40
'''

TUNE = '''swell = { value = 1.3, min = 1.0, max = 2.0 }          # millings take this much more room than the ground they were
crush = { value = 1, min = 0, max = 1 }                 # 1: concrete, asphalt and rock leave as gravel; 0: as themselves
throw_m = { value = 6, min = 1, max = 15 }             # the millings land this far out past the drum's right end
max_edits = { value = 40, min = 4, max = 200 }          # ground cells cut at most per tick
log = { value = 1, min = 0, max = 1 }                   # 1: milling lines in mods\\modloader.log
'''


def build_toml(text):
    text = text.replace('name = "Big Dig 988 CAT - Rock Bucket (fuel)"', 'name = "Big Dig 988 Planer (fuel)"', 1)
    text = text.replace('step = "bigdig988_step.luau"', 'step = "bigdig988_planer_step.luau"', 1)
    text = text.replace('render = "cat988_render.luau"', 'render = "bigdig988_planer_render.luau"', 1)
    text = text.replace('file = "bigdig988.mesh"', 'file = "bigdig988_planer.mesh"', 1)
    start = text.index('[[body]]\nname = "rock_bucket"')
    end = text.index("[[", text.index("]\n\n", start))
    text = text[:start] + head_body() + text[end:]
    text = text.replace('child = "rock_bucket"', 'child = "planer_head"', 1)
    text = text.replace('edge = { body = "rock_bucket", across = [1.0, 0.0, 0.0], width = 3.18 }',
                        'edge = { body = "planer_head", across = [1.0, 0.0, 0.0], width = %.2f }' % (2 * HALF_CUT), 1)
    assert "rock_bucket" not in text, "rock_bucket left in the item"
    text = text.replace("[tune]\n", "[tune]\n" + TUNE, 1)
    assert "swell" in text, "no [tune] table"
    return text + MILL_PARTS


# ---------------------------------------------------------------------------------------------------------- scripts
STEP = r'''

-- ======================================================================
-- Big Dig 988 Planer: milling (written by tools/build_988_planer.py), wrapped round the 988's step above.
-- With milling on (N) and the engine running, the ground under the drum is cut down to the picks' bottom through the
-- mod loader's extended Luau: terrain.dig at each 0.25 m cell's middle with a radius that reaches that cell alone, so
-- the exact amount. The depth is the boom's: lower it to cut deeper (the skids stop it at the deepest cut). The
-- millings drop in a windrow to the right of the head (terrain.fill): concrete, asphalt and rock as gravel.
-- ======================================================================
local PL_CELL = 0.25
local PL_ONE = 0.13
local PL_HALF = %(half).3f
local PL_DRUM = { %(dx).3f, %(dy).3f, %(dz).3f }   -- the drum's centre, in the item frame (a body's frame is the item's)
local PL_PICK = %(pick).3f
local PL_CLEAR = %(clear).3f    -- the side plates and skids reach out this far: their strips are cleared too
local PL_SOLE = %(sole).3f      -- the skids' soles, in the item frame: the strips are cut to just under them
local PL_WINDROW = %(windrow).3f
local PL_CAP = 4000
local plHead = machine.body("planer_head")
local plFront = machine.body("front")
local plDial = machine.ram("mill_switch_ram")
local plHas = terrain ~= nil and terrain.dig ~= nil and terrain.fill ~= nil and terrain.height ~= nil
local plCut, plOld, plCount = {}, {}, 0          -- each cell's level as cut, so a lagging height is not cut twice
local plHeld = 0
local plOutId: number? = nil
local plIds: { [string]: number } = {}
local plMilled, plPoured, plCells, plConcrete = 0, 0, 0, 0
local plDepth = 0
local plDatum = 0
local plDropWait, plLogWait, plShowWait = 0, 0, 0
local plWasOn = false
local plWarned = false
local plTried: { [string]: boolean } = {}
local plNoFlat: { [string]: boolean } = {}
local PL_CRUSHED = { concrete = "gravel", asphalt = "gravel", rock = "gravel", quartz = "quartz_gravel" }

local function plLog(...)
    if tune.log >= 0.5 and loader ~= nil and loader.log ~= nil then
        pcall(loader.log, "bigdig988_planer:", ...)
    end
end

local function plWorld(lx: number, ly: number, lz: number)
    local p = plHead:position()
    local u, f, r = plHead:up(), plHead:forward(), plHead:right()
    return p.x - r.x * lx + u.x * ly + f.x * lz,
           p.y - r.y * lx + u.y * ly + f.y * lz + plDatum,
           p.z - r.z * lx + u.z * ly + f.z * lz
end

local function plCalibrate()
    local p = plFront:position()
    local ok, th = pcall(terrain.height, p.x, p.z)
    local over = plFront:height()
    if ok and th ~= nil and over ~= nil then plDatum = th - (p.y - over) end
end

-- What a material leaves as: its id, found from the ground itself as the drum meets it.
local function plOut(name: string?, id: number?): number?
    if name == nil then return id end
    local want = name
    if tune.crush >= 0.5 and PL_CRUSHED[name] ~= nil then want = PL_CRUSHED[name] end
    if plIds[want] ~= nil then return plIds[want] end
    if want ~= name and crusher_rocks ~= nil and crusher_rocks.material ~= nil then
        local ok, gid = pcall(crusher_rocks.material, want)
        if ok and type(gid) == "number" then
            plIds[want] = gid
            plLog("material", want, "is", gid)
            return gid
        end
    end
    return id
end

-- Every ground cell the drum's circle reaches is cut down to the circle: the bottom of the drum mills a lane, its front
-- eats into whatever it is driven against (a rock face, a bank, a concrete edge), a wall taller than the drum coming
-- down from the bottom, as the ground keeps one height per cell.
local function plMill()
    local budget = tune.max_edits
    local deepest = 0
    local want: { [number]: { number } } = {}
    local nx = math.ceil(2 * PL_CLEAR / 0.2)
    for j = -3, 3 do
        local dz = PL_PICK * j / 3.5
        local drop = math.sqrt(math.max(0, PL_PICK * PL_PICK - dz * dz))
        for i = 0, nx do
            local off = -PL_CLEAR + 0.05 + (2 * PL_CLEAR - 0.1) * i / nx
            local lx = PL_DRUM[1] + off
            local x, y, z, d = 0, 0, 0, drop
            if math.abs(off) <= PL_HALF then
                x, y, z = plWorld(lx, PL_DRUM[2], PL_DRUM[3] + dz)
            else
                -- beside the drum, under a side plate and its skid: cut just below the sole, so the head slides
                -- through a wall or a bank instead of hanging on it
                x, y, z = plWorld(lx, PL_SOLE - 0.03, PL_DRUM[3] + dz)
                d = 0
            end
            local ix, iz = math.floor(x / PL_CELL), math.floor(z / PL_CELL)
            local key = ix * 1000003 + iz
            local w = want[key]
            if w == nil or y - d < w[3] then
                want[key] = { (ix + 0.5) * PL_CELL, (iz + 0.5) * PL_CELL, y - d }
            end
        end
    end
    for key, w in want do
        local cx, cz, bottom = w[1], w[2], w[3]
        local ok, h = pcall(terrain.height, cx, cz)
        if ok and h ~= nil then
            local was = plCut[key] or plOld[key]
            local top = if was ~= nil then math.min(h, was) else h
            local cut = top - bottom
            if cut > deepest then deepest = cut end
            if cut > 0.01 and cut < 12 and budget >= 1 then
                budget -= 1
                local okm, name, id = false, nil, nil
                if terrain.material ~= nil then okm, name, id = pcall(terrain.material, cx, top - 0.02, cz) end
                if okm and name ~= nil and id ~= nil then plIds[name] = id end
                local step = math.min(0.6, cut)
                local okd, v = pcall(terrain.dig, cx, cz, PL_ONE, step)
                local m3 = if okd and type(v) == "number" then math.abs(v) else 0
                -- flatten only real ground: no material here is open air (a rock prop stands on the ground),
                -- and flattening that, or a cell flatten once raised, builds a column of sand
                if m3 <= 0 and terrain.flatten ~= nil and okm and name ~= nil and not plNoFlat[key] then
                    -- the dig took nothing (rock will not dig): bring the cell down to the level instead
                    local okf, fv = pcall(terrain.flatten, cx, cz, PL_ONE, top - step)
                    local taken = if okf and type(fv) == "number" and fv < 0 then -fv else 0
                    if okf and type(fv) == "number" and fv > 0.01 then plNoFlat[key] = true end
                    local what = tostring(if okm then name else "?")
                    if not plTried[what] then
                        plTried[what] = true
                        plLog(string.format("%%s: dig took %%s, flatten took %%s (%%s)", what, tostring(v),
                            tostring(fv), if okf then "ok" else "error"))
                    end
                    m3 = taken
                end
                if plCut[key] == nil then
                    plCount += 1
                    if plCount >= PL_CAP then plOld, plCut, plCount = plCut, {}, 0 end
                end
                plCut[key] = top - step
                if m3 > 0 then
                    plMilled += m3
                    plHeld += m3 * tune.swell
                    plCells += 1
                    if name == "concrete" then plConcrete += 1 end
                    local out = plOut(if okm then name else nil, if okm then id else nil)
                    if out ~= nil then plOutId = out end
                end
            end
        end
    end
    plDepth = deepest
end

local function plWindrow(dt: number)
    plDropWait -= dt
    if plDropWait > 0 or plHeld < 0.03 or plOutId == nil then return end
    plDropWait = 0.15
    local x, _, z = plWorld(PL_DRUM[1] - PL_HALF - tune.throw_m, PL_DRUM[2], PL_DRUM[3] - 0.4)
    local r = 0.9
    local ask = math.min(0.4, plHeld / (math.pi * r * r) * 2)
    local ok, v = pcall(terrain.fill, x, z, r, ask, plOutId)
    local m3 = if ok and v ~= nil and v > 0 then v else ask * math.pi * r * r * 0.5
    m3 = math.min(m3, plHeld)
    plHeld -= m3
    plPoured += m3
end

local function plStep(dt: number)
    local running = machine.running()
    local on = machine.lever("mill") >= 0.5 and running
    plDial:ask(math.clamp(((if on then 10 else -10) - machine.joint("mill_switch")) * 0.25, -1, 1), 1)
    if not plHas then
        if on and not plWarned then
            plWarned = true
            machine.toast("Milling needs the mod loader's extended Luau (MODS page)")
        end
        return
    end
    local host = loader == nil or loader.is_host == nil or loader.is_host()
    if on ~= plWasOn then
        plWasOn = on
        plLog(string.format("milling %%s: %%d cells, %%.1f m3 milled, %%.1f m3 out", if on then "on" else "off",
            plCells, plMilled, plPoured))
    end
    if on and host then
        plCalibrate()
        plMill()
    elseif not on then
        plDepth = 0
    end
    if host then plWindrow(dt) end
    plShowWait -= dt
    if plShowWait <= 0 and loader ~= nil and loader.show ~= nil and machine.occupied() then
        plShowWait = 0.5
        local text = if on then string.format("MILLING  cut %%.0f cm  |  %%.1f m3 milled  |  N: drum off", plDepth * 100, plMilled)
            else "Drum off  |  N: milling on, lower the boom to cut"
        pcall(loader.show, "bigdig988_planer", text, 1.0)
    end
    plLogWait -= dt
    if plLogWait <= 0 and on then
        plLogWait = 10
        plLog(string.format("milling: speed %%.2f m/s, cut %%.2f m, %%d cells (%%d concrete), %%.2f m3 milled, held %%.2f, out %%.2f",
            math.abs(machine.forward_speed()), plDepth, plCells, plConcrete, plMilled, plHeld, plPoured))
    end
end

local plOriginalStep = step
function step(dt)
    plOriginalStep(dt)
    plStep(dt)
end
'''

RENDER = r'''

-- ======================================================================
-- Big Dig 988 Planer: the drum turns while milling is on (the hidden dial the step script turns), wrapped round the
-- 988's render above.
-- ======================================================================
local plDrum = nil
do
    local ok, p = pcall(machine.part, "planer_drum")
    if ok then plDrum = p end
end
local plSpin, plAngle = 0, 0
local plOriginalRender = render
function render(dt)
    plOriginalRender(dt)
    if plDrum == nil then return end
    local want = if machine.running() and machine.joint("mill_switch") > 5 then 540 else 0
    if plSpin < want then plSpin = math.min(want, plSpin + 300 * dt) else plSpin = math.max(want, plSpin - 200 * dt) end
    plAngle = (plAngle + plSpin * dt) %% 360
    pcall(function() plDrum:turn(-plAngle) end)
end
'''


def main():
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)
    shared = ["LaBambaHorn.wav", "engine_hauler_1.wav", "engine_hauler_2.wav", "engine_hauler_3.wav",
              "engine_hauler_4.wav", "hauler_start.wav", "bigdig988_rig.toml", "bigdig988_cab.luau"]
    for f in shared:
        shutil.copy2(os.path.join(SRC, f), os.path.join(OUT, f))
    build_mesh(os.path.join(SRC, "bigdig988.mesh"), os.path.join(OUT, "bigdig988_planer.mesh"))
    item = build_toml(open(os.path.join(SRC, "bigdig988.toml"), encoding="utf-8").read())
    open(os.path.join(OUT, "bigdig988_planer.toml"), "w", encoding="utf-8").write(item)
    vals = dict(half=HALF_CUT, dx=DRUM_C[0], dy=DRUM_C[1], dz=DRUM_C[2], pick=PICK_R, windrow=WINDROW_X,
                clear=HALF_CUT + 0.06 + 0.14, sole=DRUM_C[1] - PICK_R + SKID_LIFT)
    step = open(os.path.join(SRC, "bigdig988_step.luau"), encoding="utf-8").read() + (STEP % vals)
    open(os.path.join(OUT, "bigdig988_planer_step.luau"), "w", encoding="utf-8").write(step)
    render = open(os.path.join(SRC, "cat988_render.luau"), encoding="utf-8").read() + (RENDER % {})
    open(os.path.join(OUT, "bigdig988_planer_render.luau"), "w", encoding="utf-8").write(render)
    open(os.path.join(OUT, "mod.toml"), "w", encoding="utf-8").write(
        'format = 2\nid = "%s"\nname = "Big Dig 988 Planer"\n'
        'author = "CAT 988 V19 conversion (model); Big Dig 988 planer"\nversion = %d\n\n'
        '[[item]]\nid = "%s"\nfile = "bigdig988_planer.toml"\n' % (MOD_ID, VERSION, ITEM_ID))
    jpg = os.path.join(OUT, "bigdig988_planer.jpg")
    if os.path.exists(os.path.join(HERE, "..", "mods", "_shop", "bigdig988_planer.jpg")):
        shutil.copy2(os.path.join(HERE, "..", "mods", "_shop", "bigdig988_planer.jpg"), jpg)
    else:
        shutil.copy2(os.path.join(SRC, "bigdig988_fuel.jpg"), jpg)
    r = subprocess.run([sys.executable, "-I", os.path.join(LOADER_TOOLS, "dt_check.py"), OUT],
                       capture_output=True, text=True)
    print("dt_check:", (r.stdout + r.stderr).strip()[-1500:])


if __name__ == "__main__":
    main()
