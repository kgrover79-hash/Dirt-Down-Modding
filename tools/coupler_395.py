"""Big Dig 395 (GP and Mass): an S70 quick coupler ([coupler]) on each, their buckets as [s_pins] tools of their own.

Usage: python tools/coupler_395.py <source mod folder> <out mod folder> <version> [<item id suffix, e.g. _fuel>]

The 395's model already draws a quick coupler (its `coupler` part) with the bucket's two pins in the S70 seats, so the
carrier keeps that drawing on a [coupler] body and leaves the bucket part out; each bucket becomes a tool whose frame
is the coupler's, turned half a turn about the S pins' line as the Volvo's are (tools/coupler_volvo.py, 2026-12-20:
the game hangs an S70 tool that way round), its pins staying in the seats.
"""
import math, os, re, shutil, struct, sys

sys.path.insert(0, os.path.dirname(__file__))
import mesh_io, mesh_shapes

PINS = [(0.0, -0.0711, 0.4007), (0.0, 0.5966, 0.5184)]   # the S70 seats in the coupler's frame (measured, 12-20)

src, out, version = sys.argv[1], sys.argv[2], int(sys.argv[3])
suffix = sys.argv[4] if len(sys.argv) > 4 else ""
if os.path.exists(out):
    sys.exit("out folder exists: " + out)
shutil.copytree(src, out)

def rd(name):
    return open(os.path.join(src, name), encoding="utf-8").read()

def wr(name, text):
    open(os.path.join(out, name), "w", encoding="utf-8", newline="\n").write(text)

def f(v):
    s = ("%.6f" % (round(v, 6) + 0.0)).rstrip("0")
    s = s + "0" if s.endswith(".") else s
    return "0.0" if s in ("-0.0", "0.0") else s

def _nums(t):
    return [float(v) for v in t.split(",")]

def body_block(text, name):
    return re.search(r'(?ms)^\[\[body\]\]\r?\nname = "%s"\r?\n.*?(?=^\[\[|^\[[a-z])' % name, text)

# ---- the half turn about the S pins' line (as coupler_volvo.py's reflection; the pins stay in their seats)
_S1 = PINS[0]
_d = (PINS[1][1] - PINS[0][1], PINS[1][2] - PINS[0][2])
_n = math.hypot(*_d)
_U = (_d[0] / _n, _d[1] / _n)
_PHI = math.degrees(math.atan2(_U[0], _U[1]))

def flip_vec(x, y, z):
    k = 2 * (y * _U[0] + z * _U[1])
    return (-x, k * _U[0] - y, k * _U[1] - z)

def flip_pt(x, y, z):
    v = flip_vec(x - _S1[0], y - _S1[1], z - _S1[2])
    return (v[0] + _S1[0], v[1] + _S1[1], v[2] + _S1[2])

def flip_text(block):
    out_ = []
    for ln in block.split("\n"):
        ln = re.sub(r'(\bat = )\[([^\]]+)\]', lambda m: m.group(1) + "[%s, %s, %s]" % tuple(f(c) for c in flip_pt(*_nums(m.group(2)))), ln)
        ln = re.sub(r'(\brot_deg = )\[([^,\]]+),', lambda m: m.group(1) + "[%s," % f(-2 * _PHI - float(m.group(2))), ln)
        if "box = " in ln and "rot_deg" not in ln and "at = " in ln:
            ln = re.sub(r'(at = \[[^\]]+\])', lambda m: m.group(1) + ", rot_deg = [%s, 0, 0]" % f(-2 * _PHI), ln, count=1)
        ln = re.sub(r'^(face = )\[([^\]]+)\]', lambda m: m.group(1) + "[%s, %s, %s]" % tuple(f(c) for c in flip_vec(*_nums(m.group(2)))), ln)
        ln = re.sub(r'^(through = )\[([^\]]+)\]', lambda m: m.group(1) + "[%s, %s, %s]" % tuple(f(c) for c in flip_vec(*_nums(m.group(2)))), ln)
        def prof(m):
            o = []
            for y, z in re.findall(r'\[([-\d.]+), ([-\d.]+)\]', m.group(2)):
                v = flip_vec(0.0, float(y), float(z))
                o.append("[%s, %s]" % (f(v[1]), f(v[2])))
            return m.group(1) + "[" + ", ".join(o) + "]"
        ln = re.sub(r'(profile = )\[((?:\[[^\]]+\](?:, )?)+)\]', prof, ln)
        out_.append(ln)
    return "\n".join(out_)

def shift_at(block, pin):
    def one(m):
        x, y, z = _nums(m.group(2))
        return '%s[%s, %s, %s]' % (m.group(1), f(x - pin[0]), f(y - pin[1]), f(z - pin[2]))
    return re.sub(r'(\bat = )\[([^\]]+)\]', one, block)

def split_shapes(block):
    """One shape a line, so each can be cleared of the coupler on its own."""
    m = re.search(r'(?m)^shape = \[(.*)\]\s*$', block)
    if not m:
        return block
    items, depth, cur = [], 0, ""
    for ch in m.group(1):
        if ch == "{" and depth == 0:
            cur = ""
        cur += ch if depth or ch == "{" else ""
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                items.append(cur)
    return block[:m.start()] + "shape = [\n" + "".join("  %s,\n" % it for it in items) + "]" + block[m.end():]

def _box_pts(h, at, rx):
    r = math.radians(rx)
    zy, zz, yy, yz = -math.sin(r), math.cos(r), math.cos(r), math.sin(r)
    return [(at[1] + a * h[1] * yy + b * h[2] * zy, at[2] + a * h[1] * yz + b * h[2] * zz)
            for a in (-1, 0, 1) for b in (-1, -0.5, 0, 0.5, 1)]

def clear_coupler(block, bowl, L):
    """Move any box reaching into the coupler (its hinge, link pin and seats, 0.15 m round) off the pins' line toward
    the bowl, or the tool, let go, stays hooked on it (coupler_volvo.py, 12-20)."""
    hull = mesh_shapes.round_hull([(0.0, 0.0), L, (PINS[0][1], PINS[0][2]), (PINS[1][1], PINS[1][2])], 0.15)
    def inside(p):
        for i in range(len(hull)):
            a, b = hull[i], hull[(i + 1) % len(hull)]
            if (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]) < 0:
                return False
        return True
    mid = ((PINS[0][1] + PINS[1][1]) / 2, (PINS[0][2] + PINS[1][2]) / 2)
    n = (_U[1], -_U[0])
    if n[0] * (bowl[0] - mid[0]) + n[1] * (bowl[1] - mid[1]) < 0:
        n = (-n[0], -n[1])
    res = []
    for ln in block.split("\n"):
        mb = re.search(r'box = \[([^\]]+)\], at = \[([^\]]+)\](?:, rot_deg = \[([^,]+),)?', ln)
        mp = re.search(r'profile = \[((?:\[[^\]]+\](?:, )?)+)\].*?at = \[([^\]]+)\]', ln)
        if mb:
            h, at = _nums(mb.group(1)), _nums(mb.group(2))
            if abs(at[0]) - h[0] > 0.47:
                res.append(ln); continue
            pts = lambda d: _box_pts(h, (at[0], at[1] + n[0] * d, at[2] + n[1] * d), float(mb.group(3) or 0))
        elif mp:
            prof, at = mp.group(1), _nums(mp.group(2))
            offs = [tuple(float(v) for v in q) for q in re.findall(r'\[([-\d.]+), ([-\d.]+)\]', prof)]
            pts = lambda d: [(at[1] + n[0] * d + oy, at[2] + n[1] * d + oz) for oy, oz in offs]
        else:
            res.append(ln); continue
        d = 0.0
        while any(inside(q) for q in pts(d)) and d < 1.5:
            d += 0.02
        if d > 0:
            ln = re.sub(r'(\bat = )\[([^\]]+)\]', lambda m: m.group(1) + "[%s, %s, %s]" % (
                f(_nums(m.group(2))[0]), f(_nums(m.group(2))[1] + n[0] * d), f(_nums(m.group(2))[2] + n[1] * d)), ln, count=1)
            ln += "   # moved %.2f m off the coupler" % d
        res.append(ln)
    return "\n".join(res)

def qrot(q, v):
    x, y, z, w = q
    vx, vy, vz = v
    tx, ty, tz = 2 * (y * vz - z * vy), 2 * (z * vx - x * vz), 2 * (x * vy - y * vx)
    return (vx + w * tx + (y * tz - z * ty), vy + w * ty + (z * tx - x * tz), vz + w * tz + (x * ty - y * tx))

# ---------------------------------------------------------------- one machine
def machine(item, mesh_file, tool_toml, tool_mesh, tool_id, title, tool_mass, note):
    text = rd(item)
    mesh = mesh_io.read_mesh(os.path.join(src, mesh_file))
    names = [p[0] for p in mesh["parts"]]
    bi = names.index("bucket")
    assert names[mesh["parts"][bi][1]] == "coupler" and not any(p[1] == bi for p in mesh["parts"])
    L = tuple(mesh["parts"][names.index("link_pin")][2][1:])        # the link pin on the coupler, (y, z)
    j = re.search(r'\[\[joint\]\]\nname = "bucket_joint"\n(?:(?!\[\[).*\n)*?at = \[([^\]]+)\]', text)
    pin = tuple(_nums(j.group(1)))
    sj = re.search(r'\[\[joint\]\]\nname = "stick_joint"\n(?:(?!\[\[).*\n)*?at = \[([^\]]+)\]', text)
    bj = re.search(r'\[\[joint\]\]\nname = "boom_joint"\n(?:(?!\[\[).*\n)*?at = \[([^\]]+)\]', text)
    stick_at, boom_at = _nums(sj.group(1)), _nums(bj.group(1))
    reach = {"boom_ram": stick_at[2] - boom_at[2], "stick_ram": pin[2] - stick_at[2], "slew_ram": pin[2] + 0.008}

    blk = body_block(text, "bucket").group(0)
    # -- the tool
    keep = [ln for ln in blk.rstrip("\n").split("\n")[1:] if not ln.startswith(("name =", "part =", "origin =", "mass ="))]
    # the old hanger's ground box on the hinge belongs to the carrier's pin-on bucket, not to a tool
    split = "\n".join(ln for ln in split_shapes("\n".join(keep)).split("\n") if "box = [0.25, 0.2, 0.3]" not in ln)
    shapes = flip_text(shift_at(split, pin))
    o, q = mesh["parts"][bi][2], mesh["parts"][bi][3]
    pts = []
    vbytes = []
    for k, pr in enumerate(mesh["prims"]):
        if pr[0] != bi:
            continue
        b = bytearray(mesh["verts"][k])
        for i in range(0, len(b), 28):
            x, y, z, nx, ny, nz = struct.unpack_from("<6f", b, i)
            p = qrot(q, (x, y, z)); p = (p[0] + o[0], p[1] + o[1], p[2] + o[2])
            nn = qrot(q, (nx, ny, nz))
            fp = flip_pt(*p)
            pts.append(fp)
            struct.pack_into("<6f", b, i, *fp, *flip_vec(*nn))
        vbytes.append(bytes(b))
    keepk = [k for k, pr in enumerate(mesh["prims"]) if pr[0] == bi]
    tm = dict(parts=[["tool", -1, [0.0, 0.0, 0.0], [0.0, 0.0, 0.0, 1.0]], ["bucket", 0, [0.0, 0.0, 0.0], [0.0, 0.0, 0.0, 1.0]]],
              prims=[[1, mesh["prims"][k][1], mesh["prims"][k][2]] for k in keepk], verts=vbytes, idx=[mesh["idx"][k] for k in keepk])
    mesh_io.write_mesh(os.path.join(out, tool_mesh), tm)
    bowl = (sum(p[1] for p in pts) / len(pts), sum(p[2] for p in pts) / len(pts))
    shapes = clear_coupler(shapes, bowl, flip_pt(0.0, *L)[1:])
    rec = re.search(r'\[\[recovery\]\]\nbody = "bucket"\nside = "rear"\n((?:[^\[\n][^\n]*\n)*)', text)
    rec_rows = flip_text(shift_at(rec.group(1), pin))
    stem = tool_mesh[:-5]
    wr(tool_toml, '''name = "%s"

# %s
# An S70 tool: its frame is the coupler's (origin on the bucket pin, the carrier's axes with the bucket hinge at 0),
# every box the carrier's old one moved by the pin and turned about the S pins' line. Made by tools/coupler_395.py.
[[body]]
name = "bucket"
part = "tool"
mass = %d
%s

[s_pins]
pins = [%s]

[[recovery]]
body = "bucket"
side = "rear"
%s
[model]
file = "%s"
coarse = "%s.coarse"
axes = ["left", "up", "forward"]
''' % (title, note, tool_mass, shapes, ", ".join("[%s, %s, %s]" % tuple(f(c) for c in p) for p in PINS), rec_rows, tool_mesh, stem))

    # -- the carrier
    # The spawn pose: the stick straight down and the empty coupler's hinge HINGE_UP over the track bottom, high enough
    # that the tallest S70 tool standing on the ground (2.55 m from its pins) fits under its seats with 0.3 m to spare.
    HINGE_UP = 3.3
    tp = re.search(r'(?m)^axle_y = ([\d.]+)\n(?:.*\n)*?radius = ([\d.]+)', text)
    ground = float(tp.group(1)) - float(tp.group(2))
    lb, ls = stick_at[2] - boom_at[2], pin[2] - stick_at[2]
    phi = math.degrees(math.asin((ground + HINGE_UP - stick_at[1] + ls) / lb))
    # The coupler curled to 100 deg, as the game's excavator spawns its own: the station's "new wearing" order pins the
    # tool in the pose the machine spawns in, and gives up ("lift it clear of the ground") if the tool would not hang clear.
    for jn, deg in (("boom_joint", phi), ("stick_joint", phi + 90.0), ("bucket_joint", 100.0)):
        text, n = re.subn(r'(\[\[joint\]\]\nname = "%s"\n(?:(?!\[\[).*\n)*?)start_deg = [^\n]*\n' % jn,
                          r'\g<1>start_deg = %.1f   # spawns with the stick straight down and the empty coupler %.1f m up (coupler_395.py)\n' % (deg, HINGE_UP), text)
        assert n == 1, jn
    coupler = '''[[body]]
name = "coupler"
part = "coupler"          # the 395's own drawn quick coupler
tool_coat = true          # the coupler wears the pinned tool's coat, as the game's excavator's does
origin = [%s, %s, %s]
mass = 1100               # the S70 coupler; its boxes are the standard's, laid by the game
bears = true              # the game's coupler: Excavator::soilTools
friction = 0.2
sleeps = false            # as the game's own coupler body (an empty coupler chattered without, Volvo v45)
solver = { velocity_steps = 40, position_steps = 8 }

''' % tuple(f(c) for c in pin)
    m = body_block(text, "bucket")
    text = text[:m.start()] + coupler + text[m.end():]
    text = text.replace('child = "bucket"', 'child = "coupler"')
    text, n = re.subn(r'(\[\[ram\]\]\nname = "bucket_ram"\n(?:(?!\[\[).*\n)*?)inertia = [\d.]+\n',
                      r'\1inertia = 182.0   # as the coupler ram of the game: the coupler about its pin (1100 x 0.4068^2)\nrise_s = 0.25\n', text)
    assert n == 1
    for ram, r in reach.items():
        text, n = re.subn(r'(\[\[ram\]\]\nname = "%s"\n)' % ram, r'\1hung_reach = %s   # the pinned tool and its load carried here\n' % f(r), text)
        assert n == 1, ram
    # leave_out_named, not leave_out: a leave_out entry is a name beginning, and "bucket" hid bucket_barrel, bucket_rod,
    # bucket_link and the cylinder's ends too (12-20: "the bucket cylinder and linkage are missing")
    text, n = re.subn(r'(?m)^(\[model\]\n)', r'\1leave_out_named = ["bucket"]   # the bucket is a tool of its own and draws itself\n', text, count=1)
    assert n == 1
    text, n = re.subn(r'\[\[recovery\]\]\nbody = "bucket"\nside = "rear"\n(?:[^\[\n][^\n]*\n)*\n*', '', text)
    assert n == 1
    text, n = re.subn(r'(\[\[recovery\]\]\n)body = "bucket"(\nside = "front")', r'\1body = "coupler"\2', text)
    assert n == 1
    text, n = re.subn(r'(?m)^edge = \{ body = "bucket"[^\n]*$', 'edge = "pinned"   # the lip of the tool the coupler pins', text)
    assert n == 1
    assert '"bucket"' not in re.sub(r'leave_out_named = \[[^\]]*\]', '', text), [l for l in text.split("\n") if '"bucket"' in l]
    # Multiplayer (v17, 2026-12-21: "on other players' screens the machine was jumping all over the place and the joints
    # were swinging wildly"): as the kit's crawler_excavator, the game's own excavator, the arm's parts are drawn off
    # their joints' streamed angles, not where a watching game's copy of each body settles; the arm bodies never sleep and
    # get the game's solver passes; and the stick and the coupler are held in the house's plane.
    for body in ("house", "boom", "stick", "rocker"):
        text, n = re.subn(r'(\[\[body\]\]\nname = "%s"\npart = "[^"\n]*"\n)' % body,
                          r'\1drawn = "joint"          # drawn off its joint, as the game draws its excavator (multiplayer)\n'
                          r'sleeps = false\nsolver = { velocity_steps = 40, position_steps = 8 }\n', text)
        assert n == 1, body
    def joint_at(name):
        jm = re.search(r'\[\[joint\]\]\nname = "%s"\n(?:(?!\[\[).*\n)*?at = \[([^\]]+)\]' % name, text)
        return jm.group(1)
    planes = ""
    for pname, child, jn in (("plane_stick", "stick", "stick_joint"), ("plane_coupler", "coupler", "bucket_joint")):
        planes += '\n[[plane]]\nname = "%s"\nparent = "house"\nchild = "%s"\nat = [%s]\nnormal = [1.0, 0.0, 0.0]\n' % (
            pname, child, joint_at(jn))
    text = text.rstrip("\n") + '''

# ---- The arm held in the house's plane, as the game's excavator's (v%d, tools/coupler_395.py) ----''' % version + planes
    text = text.rstrip("\n") + '''

# ---- The S70 quick coupler (v%d, tools/coupler_395.py) ----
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
''' % (version,)
# no start: this build's [coupler] start takes only excavator_bucket, planing_bucket or rock_bucket (a mod's tool is refused)
    wr(item, text)
    return tool_id, tool_toml

items = [machine("bigdig395.toml", "bigdig395.mesh", "bd395_gp_bucket.toml", "bd395_gp_bucket.mesh",
                 "bigdig395_gp_bucket" + suffix, "395 GP bucket", 3030, "The Big Dig 395's GP bucket less the coupler's 1.1 t."),
         machine("bigdig395_mass.toml", "bigdig395_mass.mesh", "bd395_mass_bucket.toml", "bd395_mass_bucket.mesh",
                 "bigdig395_mass_bucket" + suffix, "395 Mass bucket", 5634, "The Big Dig 395's mass excavation bucket less the coupler's 1.1 t.")]

man = rd("mod.toml")
man = re.sub(r'(?m)^version = \d+', 'version = %d' % version, man, count=1)
man = man.rstrip("\n") + "\n" + "".join('\n[[item]]\nid = "%s"\nfile = "%s"\n' % it for it in items)
wr("mod.toml", man)
print("ok", out)
