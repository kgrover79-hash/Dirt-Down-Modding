"""Volvo EC950E: one machine with an S70 quick coupler ([coupler]) and its tools as [s_pins] items.

Usage: python tools/coupler_volvo.py <source mod folder> <out mod folder> <version>

The carrier's pin-on bucket body becomes the coupler (no shapes), the rake item goes, and the GP bucket and the
grapple rake become S70 tools of their own. Each tool's frame is the coupler's frame (the bucket pin, the item's
axes with the bucket hinge at 0), so its boxes are the old body's moved by -pin and its mesh is the old part
hung from a root at the pin. PINS (the seats in that frame) are set from an in-game measurement.
"""
import os, re, shutil, struct, sys

sys.path.insert(0, os.path.dirname(__file__))
import mesh_io

PIN = (0.0, 2.731, 12.439252)          # bucket_joint at = the coupler's origin
# The S70 seats in the coupler's frame (from its hinge, the bucket hinge at 0), seat end first, measured in game
# 2026-12-20 with the probe (two poses, CJ 0 and 120, agree to 0.1 mm; the kit example's model gives the same).
# A tool whose pins are these hangs with its frame on the coupler's.
PINS = [(0.0, -0.0711, 0.4007), (0.0, 0.5966, 0.5184)]
PROBE = False

src, out, version = sys.argv[1], sys.argv[2], int(sys.argv[3])
if os.path.exists(out):
    sys.exit("out folder exists: " + out)
shutil.copytree(src, out)
os.remove(os.path.join(out, "volvo_ec950e_gp_rake.toml"))
if os.path.exists(os.path.join(out, "volvo_ec950e_gp_rake.walk.toml")):
    os.remove(os.path.join(out, "volvo_ec950e_gp_rake.walk.toml"))

def rd(name):
    return open(os.path.join(src, name), encoding="utf-8").read()

def wr(name, text):
    open(os.path.join(out, name), "w", encoding="utf-8", newline="\n").write(text)

def body_block(text, name):
    m = re.search(r'(?ms)^\[\[body\]\]\r?\nname = "%s"\r?\n.*?(?=^\[\[|^\[[a-z])' % name, text)
    return m

def f(v):
    s = ("%.6f" % (round(v, 6) + 0.0)).rstrip("0")
    s = s + "0" if s.endswith(".") else s
    return "0.0" if s in ("-0.0", "0.0") else s

def shift_at(block):
    def one(m):
        x, y, z = (float(s) for s in m.group(2).split(","))
        return '%s[%s, %s, %s]' % (m.group(1), f(x - PIN[0]), f(y - PIN[1]), f(z - PIN[2]))
    return re.sub(r'(\bat = )\[([^\]]+)\]', one, block)

def fmt_pins():
    return "[" + ", ".join("[%s, %s, %s]" % tuple(f(c) for c in p) for p in PINS) + "]"

# The game's S70 tools hang the other way round from the old pin-on bucket (2026-12-20: "the buckets are backward"):
# every tool is turned 180 degrees about the line through its two S pins, which keeps the pins in their seats and
# puts the bowl on the game buckets' side. FLIP(p) = S1 + R (p - S1), R = 2 u u^T - I, u along S1 -> S2.
import math
_S1 = PINS[0]
_d = (PINS[1][1] - PINS[0][1], PINS[1][2] - PINS[0][2])
_n = math.hypot(*_d)
_U = (_d[0] / _n, _d[1] / _n)                     # (uy, uz)
_PHI = math.degrees(math.atan2(_U[0], _U[1]))      # the pin line's angle, atan2(y, z)

def _refl(x, y, z):
    k = 2 * (y * _U[0] + z * _U[1])
    return (-x, k * _U[0] - y, k * _U[1] - z)

def _refl_pt(x, y, z):
    v = _refl(x - _S1[0], y - _S1[1], z - _S1[2])
    return (v[0] + _S1[0], v[1] + _S1[1], v[2] + _S1[2])

# ...and then moved so the tool's own two pins (the old bucket hinge H and link pin L, where the model's bosses are)
# stand in the coupler's two seats, H in the seat end, as a coupler bucket's do: "the pins are too high" (12-20).
_H, _L = _refl_pt(0.0, 0.0, 0.0), _refl_pt(0.0, 0.56, 0.24)
_DELTA = math.atan2(PINS[1][1] - PINS[0][1], PINS[1][2] - PINS[0][2]) - math.atan2(_L[1] - _H[1], _L[2] - _H[2])
_CS, _SN = math.cos(_DELTA), math.sin(_DELTA)
_SRC = ((_H[1] + _L[1]) / 2, (_H[2] + _L[2]) / 2)
_DST = ((PINS[0][1] + PINS[1][1]) / 2, (PINS[0][2] + PINS[1][2]) / 2)

def _turn(y, z):
    return (y * _CS + z * _SN, -y * _SN + z * _CS)

def flip_vec(x, y, z):
    x, y, z = _refl(x, y, z)
    y, z = _turn(y, z)
    return (x, y, z)

def flip_pt(x, y, z):
    x, y, z = _refl_pt(x, y, z)
    y, z = _turn(y - _SRC[0], z - _SRC[1])
    return (x, y + _DST[0], z + _DST[1])

# A tool's boxes must stand clear of the coupler (its hinge, link pin and both seats, 0.22 m round), or the tool,
# once let go, is jammed in it and stays hooked on ("it released the coupler, but the bucket is still stuck on"):
# a box or plate that reaches into it is moved straight off the pins' line toward the bowl until it is clear.
import mesh_shapes
_CLEAR = mesh_shapes.round_hull([(0.0, 0.0), (0.56, 0.24), (PINS[0][1], PINS[0][2]), (PINS[1][1], PINS[1][2])], 0.15)

def _in_coupler(p):
    for i in range(len(_CLEAR)):
        a, b = _CLEAR[i], _CLEAR[(i + 1) % len(_CLEAR)]
        if (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]) < 0:
            return False
    return True

def _box_pts(h, at, rx):
    r = math.radians(rx)
    zy, zz, yy, yz = -math.sin(r), math.cos(r), math.cos(r), math.sin(r)
    return [(at[1] + a * h[1] * yy + b * h[2] * zy, at[2] + a * h[1] * yz + b * h[2] * zz)
            for a in (-1, 0, 1) for b in (-1, -0.5, 0, 0.5, 1)]

def clear_coupler(block, bowl):
    """bowl: a (y, z) point inside the tool's bowl, the side boxes are moved to."""
    mid = ((PINS[0][1] + PINS[1][1]) / 2, (PINS[0][2] + PINS[1][2]) / 2)
    n = (_U[1], -_U[0])
    if n[0] * (bowl[0] - mid[0]) + n[1] * (bowl[1] - mid[1]) < 0:
        n = (-n[0], -n[1])
    out = []
    for ln in block.split("\n"):
        mb = re.search(r'box = \[([^\]]+)\], at = \[([^\]]+)\](?:, rot_deg = \[([^,]+),)?', ln)
        mp = re.search(r'at = \[([^\]]+)\], profile = \[((?:\[[^\]]+\](?:, )?)+)\]', ln) or \
             re.search(r'profile = \[((?:\[[^\]]+\](?:, )?)+)\].*?at = \[([^\]]+)\]', ln)
        if mb:
            h, at = _nums(mb.group(1)), _nums(mb.group(2))
            if abs(at[0]) - h[0] > 0.47:
                out.append(ln); continue
            pts = lambda d: _box_pts(h, (at[0], at[1] + n[0] * d, at[2] + n[1] * d), float(mb.group(3) or 0))
        elif mp:
            if mp.re.pattern.startswith("at"):
                at, prof = _nums(mp.group(1)), mp.group(2)
            else:
                prof, at = mp.group(1), _nums(mp.group(2))
            offs = [tuple(float(v) for v in q) for q in re.findall(r'\[([-\d.]+), ([-\d.]+)\]', prof)]
            pts = lambda d: [(at[1] + n[0] * d + oy, at[2] + n[1] * d + oz) for oy, oz in offs]
        else:
            out.append(ln); continue
        d = 0.0
        while any(_in_coupler(q) for q in pts(d)) and d < 1.5:
            d += 0.02
        if d > 0:
            ln = re.sub(r'(\bat = )\[([^\]]+)\]', lambda m: m.group(1) + "[%s, %s, %s]" % (
                f(_nums(m.group(2))[0]), f(_nums(m.group(2))[1] + n[0] * d), f(_nums(m.group(2))[2] + n[1] * d)), ln, count=1)
            ln += "   # moved %.2f m off the coupler" % d
        out.append(ln)
    return "\n".join(out)

def _nums(t):
    return [float(v) for v in t.split(",")]

def flip_text(block):
    out = []
    for ln in block.split("\n"):
        ln = re.sub(r'(\bat = )\[([^\]]+)\]', lambda m: m.group(1) + "[%s, %s, %s]" % tuple(f(c) for c in flip_pt(*_nums(m.group(2)))), ln)
        ln = re.sub(r'(\brot_deg = )\[([^,\]]+),', lambda m: m.group(1) + "[%s," % f(-2 * _PHI - float(m.group(2)) - math.degrees(_DELTA)), ln)
        if "box = " in ln and "rot_deg" not in ln and "at = " in ln:
            ln = re.sub(r'(at = \[[^\]]+\])', lambda m: m.group(1) + ", rot_deg = [%s, 0, 0]" % f(-2 * _PHI - math.degrees(_DELTA)), ln, count=1)
        ln = re.sub(r'^(face = )\[([^\]]+)\]', lambda m: m.group(1) + "[%s, %s, %s]" % tuple(f(c) for c in flip_vec(*_nums(m.group(2)))), ln)
        def prof(m):
            pts = re.findall(r'\[([-\d.]+), ([-\d.]+)\]', m.group(2))
            o = []
            for y, z in pts:
                v = flip_vec(0.0, float(y), float(z))
                o.append("[%s, %s]" % (f(v[1]), f(v[2])))
            return m.group(1) + "[" + ", ".join(o) + "]"
        ln = re.sub(r'(profile = )\[((?:\[[^\]]+\](?:, )?)+)\]', prof, ln)
        out.append(ln)
    return "\n".join(out)

# ---------------------------------------------------------------- the carrier
gp = rd("volvo_ec950e_gp.toml")
m = body_block(gp, "bucket")
coupler = '''[[body]]
name = "coupler"
part = "coupler"
tool_coat = true          # the coupler wears the pinned tool's coat, as the game's excavator's does
origin = [0.0, 2.731, 12.439252]
mass = 1100               # the S70 coupler; its boxes are the standard's, laid by the game
bears = true              # the game's coupler: Excavator::soilTools
friction = 0.2
sleeps = false            # v45: as the game's own coupler body; without these the empty coupler chattered on the stick
solver = { velocity_steps = 40, position_steps = 8 }

'''
gp = gp[:m.start()] + coupler + gp[m.end():]
gp = gp.replace('# v28: no quick coupler. The bucket is pinned straight on the stick\'s bucket pin, as a pin-on bucket is, its hook bar\n'
                '# (where the coupler held it) on the pin, and the rocker linkage curls it. A cutting body, so no `solver` or `sleeps` (the game\'s own).\n',
                '# v%d: an S70 quick coupler on the bucket pin, curled by the rocker linkage. The buckets, the rake and the other\n'
                '# tools are items of their own ([s_pins]) that it pins, lets go and draws home with the Attachment lock.\n' % version)
gp = gp.replace('child = "bucket"', 'child = "coupler"')
old_ram = ('# v28: no inertia or hung_reach: the tool is a body of the machine now, the game works it out from it\n'
           'damping = 8.0          # steadies the tool well out from the pin\n')
assert gp.count(old_ram) == 1
gp = gp.replace(old_ram, '# v45: as the game\'s coupler ram: a fixed inertia, the coupler about its pin (1100 x 0.4068^2), damping 1, a spool\n'
                         'inertia = 182.0\n'
                         'rise_s = 0.25\n')
# (Refuel stays on R: the game gives a coupler machine no Switch attachment in the seat, 12-20.)
gp, n = re.subn(r'(\[\[body\]\]\nname = "thumb"\n)', r'\1meets = ["coupler"]   # the thumb closes on what the coupler holds\n', gp)
assert n == 1
gp = gp.replace('leave_out = ["tool_rake"]   # v28: both tools hang on the pin in the one model; this machine draws its own',
                'leave_out = ["tool_rake", "tool_bucket"]   # the tools are items of their own and draw themselves')
# the bucket's lifting hook goes with the bucket
gp, n = re.subn(r'\[\[recovery\]\]\nbody = "bucket"\n(?:[^\[\n][^\n]*\n)*\n*', '', gp)
assert n == 1, n
for ram, reach in (("boom_ram", 8.384), ("stick_ram", 3.815), ("slew_ram", 12.45)):
    gp, n = re.subn(r'(\[\[ram\]\]\nname = "%s"\n)' % ram,
                    r'\1hung_reach = %s   # the pinned tool and its load carried here\n' % reach, gp)
    assert n == 1, ram
gp = gp.rstrip("\n") + '''

# ---- The S70 quick coupler (v%d) ----
[[control]]
name = "lock"
label = "Attachment lock"
kind = "press"
key = "Y"
pad = "d-pad left"

[coupler]
body = "coupler"
ram = "bucket_ram"
lock = "lock.value"
meets = ["boom", "house"]
''' % version
wr("volvo_ec950e_gp.toml", gp)

PROBE_C = '''

-- ======================================================================================================
-- Coupler probe (coupler_volvo.py test build): the coupler's frame, toasted in turn, for measuring the seats.
local cpBody = machine.body("coupler")
local cpT, cpI = 0, 0
local cpStep = step
function step(dt)
    cpStep(dt)
    cpT += dt
    if cpT < 1.1 then return end
    cpT = 0
    cpI = cpI %% 4 + 1
    local p, v = cpBody:position(), nil
    if cpI == 1 then v = p
    elseif cpI == 2 then v = cpBody:forward()
    elseif cpI == 3 then v = cpBody:up()
    end
    if v then
        machine.toast(string.format("C%%s %%.4f %%.4f %%.4f", ({ "P", "F", "U" })[cpI], v.x, v.y, v.z))
    else
        machine.toast(string.format("CJ %%.3f", machine.joint("bucket_joint")))
    end
end
'''.replace("%%", "%")
if PROBE:
    wr("volvo_ec950e_gp_step.luau", rd("volvo_ec950e_gp_step.luau").rstrip("\n") + PROBE_C)

# ---------------------------------------------------------------- the tools
mesh = mesh_io.read_mesh(os.path.join(src, "volvo_ec950e_gp.mesh"))
names = [p[0] for p in mesh["parts"]]

# ---------------------------------------------------------------- the coupler drawn (its part had no triangles)
import mesh_shapes
COUP_DARK, COUP_STEEL, COUP_PIN = (0x30, 0x33, 0x36, 0xFF), (0x8C, 0x8E, 0x92, 0xFF), (0xB4, 0xB6, 0xBA, 0xFF)
H, L = (0.0, 0.0), (0.56, 0.24)                 # the bucket hinge and the link pin (the model's link_pin), (y, z)
S1, S2 = (PINS[0][1], PINS[0][2]), (PINS[1][1], PINS[1][2])
cp = mesh_shapes.Shapes()
side = mesh_shapes.round_hull([H, L, S1, S2], 0.17)
for x0, x1 in ((-0.44, -0.37), (0.37, 0.44)):
    cp.plate_x(side, x0, x1, COUP_DARK)
cp.cyl_x(H[0], H[1], 0.14, -0.47, 0.47, COUP_STEEL)
cp.cyl_x(L[0], L[1], 0.12, -0.47, 0.47, COUP_STEEL)
cp.bar((0.0, H[0] - 0.05, H[1] + 0.1), (0.0, S1[0] - 0.02, S1[1] + 0.06), 0.37, 0.035, COUP_DARK)   # the frame's web
cp.bar((0.0, L[0] + 0.12, L[1]), (0.0, S2[0] + 0.1, S2[1] - 0.05), 0.37, 0.035, COUP_DARK)
for (y, z) in (S1, S2):                          # the two jaws, a pin in each once a tool is pinned
    cp.cyl_x(y, z, 0.11, -0.36, 0.36, COUP_DARK)
wd = mesh_shapes.Shapes()                        # the wedge, slid by the lock along the jaws
uy, uz = S2[0] - S1[0], S2[1] - S1[1]
n_ = (uy * uy + uz * uz) ** 0.5
wd.bar((0.0, S2[0] + uy / n_ * 0.05, S2[1] + uz / n_ * 0.05), (0.0, S2[0] + uy / n_ * 0.30, S2[1] + uz / n_ * 0.30), 0.22, 0.07, COUP_PIN)
cm = dict(parts=[list(p) for p in mesh["parts"]], prims=[list(p) for p in mesh["prims"]], verts=list(mesh["verts"]), idx=list(mesh["idx"]))
for part, sh in (("coupler", cp), ("coupler_wedge", wd)):
    cm["prims"].append([names.index(part), 10, None])
    cm["verts"].append(bytes(sh.verts))
    cm["idx"].append(sh.idx)
mesh_io.write_mesh(os.path.join(out, "volvo_ec950e_gp.mesh"), cm)
gp_text = open(os.path.join(out, "volvo_ec950e_gp.toml"), encoding="utf-8").read()
gp_text = gp_text.replace('meets = ["boom", "house"]\n', 'meets = ["boom", "house"]\nwedge = "coupler_wedge"\n')
open(os.path.join(out, "volvo_ec950e_gp.toml"), "w", encoding="utf-8", newline="\n").write(gp_text)

def tool_mesh(part, outname):
    i = names.index(part)
    assert names[mesh["parts"][i][1]] == "coupler"
    assert not any(p[1] == i for p in mesh["parts"]), "has children"
    assert mesh["parts"][i][3] == [0.0, 0.0, 0.0, 1.0]
    o = mesh["parts"][i][2]
    parts = [["tool", -1, [0.0, 0.0, 0.0], [0.0, 0.0, 0.0, 1.0]], [part, 0, [0.0, 0.0, 0.0], [0.0, 0.0, 0.0, 1.0]]]
    keep = [k for k, pr in enumerate(mesh["prims"]) if pr[0] == i]
    verts = []
    for k in keep:
        b = bytearray(mesh["verts"][k])
        for j in range(0, len(b), 28):
            x, y, z, nx, ny, nz = struct.unpack_from("<6f", b, j)
            struct.pack_into("<6f", b, j, *flip_pt(x + o[0], y + o[1], z + o[2]), *flip_vec(nx, ny, nz))
        verts.append(bytes(b))
    tm = dict(parts=parts, prims=[[1, mesh["prims"][k][1], mesh["prims"][k][2]] for k in keep],
              verts=verts, idx=[mesh["idx"][k] for k in keep])
    return mesh_io.write_mesh(os.path.join(out, outname), tm)

probe_lua = '''-- S70 tool probe (coupler_volvo.py test build): the tool's frame, toasted in turn, for measuring the seats.
local tpBody = machine.body("%s")
local tpT, tpI = 0.5, 0
function step(dt)
    tpT += dt
    if tpT < 1.3 then return end
    tpT = 0
    tpI = tpI %% 3 + 1
    local v = if tpI == 1 then tpBody:position() elseif tpI == 2 then tpBody:forward() else tpBody:up()
    machine.toast(string.format("T%%s %%.4f %%.4f %%.4f", ({ "P", "F", "U" })[tpI], v.x, v.y, v.z))
end
'''

def tool(src_toml, body, tool_body, item_file, mesh_file, title, mass, note):
    text = rd(src_toml)
    blk = body_block(text, body).group(0)
    lines = blk.rstrip("\n").split("\n")
    keep = []
    for ln in lines:
        if ln.startswith(("name =", "part =", "origin =", "mass =")):
            continue
        keep.append(ln)
    shapes = flip_text(shift_at("\n".join(keep[1:])))
    shapes = clear_coupler(shapes, flip_pt(0.0, PIN[1] - PIN[1] + 0.9, 1.0)[1:])   # the old bowl, about (0.9, 1.0) off the pin
    rec = re.search(r'\[\[recovery\]\]\nbody = "%s"\n((?:[^\[\n][^\n]*\n)*)' % body, text)
    rec_rows = flip_text(shift_at(rec.group(1))) if rec else ""
    stem = mesh_file[:-5]
    toml = '''name = "%s"

# %s
# An S70 tool: its frame is the coupler's (origin on the bucket pin, the carrier's axes with the bucket hinge at 0),
# every box the carrier's old one moved by the pin and turned about the S pins' line. Made by tools/coupler_volvo.py.
%s[[body]]
name = "%s"
part = "tool"
mass = %d
%s

[s_pins]
pins = %s

[[recovery]]
body = "%s"
drawn = false
%s
[model]
file = "%s"
coarse = "%s.coarse"
axes = ["left", "up", "forward"]
''' % (title, note, ('[scripts]\nstep = "%s_probe.luau"\n\n' % stem) if PROBE else "", tool_body, mass, shapes,
       fmt_pins(), tool_body, rec_rows, mesh_file, stem)
    wr(item_file, toml)
    if PROBE:
        wr(stem + "_probe.luau", probe_lua % tool_body)

tool_mesh("tool_bucket", "volvo_gp_bucket.mesh")
tool("volvo_ec950e_gp.toml", "bucket", "bucket", "volvo_gp_bucket.toml", "volvo_gp_bucket.mesh",
     "90t GP bucket (Volvo)", 3500, "The EC950E's 4.6 t GP bucket less the coupler's 1.1 t.")
tool_mesh("tool_rake", "volvo_rake.mesh")
tool("volvo_ec950e_gp_rake.toml", "rake", "rake", "volvo_rake.toml", "volvo_rake.mesh",
     "90t grapple rake (Volvo)", 1700, "The EC950E's 1.7 t grapple rake.")

# ---------------------------------------------------------------- the manifest
man = rd("mod.toml")
man = re.sub(r'version = \d+', 'version = %d' % version, man)
man = man.replace('id = "volvo_ec950e_gp_rake_fuel"\nfile = "volvo_ec950e_gp_rake.toml"',
                  'id = "volvo_ec950e_gp_bucket"\nfile = "volvo_gp_bucket.toml"\n\n[[item]]\nid = "volvo_ec950e_rake"\nfile = "volvo_rake.toml"')
assert "volvo_gp_bucket" in man
wr("mod.toml", man)
print("ok", out)
