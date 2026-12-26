"""Big Dig D8 Root Rake: Oreo's D8 fuel dozer with a root rake in place of its blade.
    python tools/build_d8_rake.py <new out folder>      (reads the installed d8_dozer_fuel, never writes to it)
Everything about the rake is in the figures below: x left, y up, z forward, metres from the blade body's origin.
"""
import glob, math, os, shutil, struct, subprocess, sys, tomllib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mesh_io
from mesh_shapes import Shapes

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KIT = os.path.join(ROOT, "reference", "dirt_town_mods_zip_20261220", "tools")
SRC = (glob.glob(os.path.join(os.environ["APPDATA"], "Dirt Town", "*", "mods", "d8_dozer_fuel")) + ["d8_dozer_fuel"])[0]
VERSION = 3
AT = (0.0, -0.4704, 3.17856)               # the blade body's origin in the item's frame
TEETH, HALF, THICK = 15, 2.10, 0.06        # teeth, the outer teeth's x, each tooth's thickness: 0.24 m between them
# the teeth's front line, (y, z), from the tip up, and how deep each is there
FRONT = [(-0.50, 0.93), (-0.30, 0.73), (-0.05, 0.57), (0.25, 0.49), (0.55, 0.49), (0.80, 0.55), (0.98, 0.63)]
DEPTH = [0.10, 0.15, 0.17, 0.17, 0.16, 0.14, 0.12]
TIP = (-0.655, 1.08)
BEAMS = [(0.36, 0.06, 0.17, 0.11), (-0.16, 0.09, 0.27, 0.15)]    # y, half height, z, half depth
XS = [-HALF + 2 * HALF * i / (TEETH - 1) for i in range(TEETH)]
END_X = 2.155
END = [(-0.38, 0.62), (-0.36, 1.00), (0.10, 1.16), (0.55, 1.12), (0.98, 0.86), (1.02, 0.52), (0.30, 0.34)]
W, STEEL, DARK = (255, 255, 255, 255), (150, 148, 142, 255), (70, 72, 78, 255)


def back(i):
    """The point behind FRONT[i], square to the line there."""
    a, b = FRONT[max(0, i - 1)], FRONT[min(len(FRONT) - 1, i + 1)]
    dy, dz = b[0] - a[0], b[1] - a[1]
    n = math.hypot(dy, dz)
    return FRONT[i][0] + dz / n * DEPTH[i], FRONT[i][1] - dy / n * DEPTH[i]


def ccw(poly):
    s = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(poly, poly[1:] + poly[:1]))
    return poly if s > 0 else poly[::-1]


def model():
    paint, steel, trim = Shapes(), Shapes(), Shapes()
    B = [back(i) for i in range(len(FRONT))]
    for x in XS:
        a, b = x - THICK / 2, x + THICK / 2
        for i in range(len(FRONT) - 1):
            paint.plate_x(ccw([FRONT[i], FRONT[i + 1], B[i + 1], B[i]]), a, b, W)
        steel.plate_x(ccw([TIP, FRONT[0], B[0]]), a - 0.012, b + 0.012, STEEL)           # the tip, a sleeve on the tooth
        steel.plate_x(ccw([FRONT[0], FRONT[1], B[1], B[0]]), a - 0.008, b + 0.008, STEEL)
        for y, z in ((-0.38, 0.72),):                                                     # its retaining pin
            steel.cyl_x(y, z, 0.022, a - 0.022, b + 0.022, DARK, 10)
    # the top: a solid spill plate over the teeth, leaning forward, with a rolled edge
    for i in (4, 5):
        n0, n1 = FRONT[i], FRONT[i + 1]
        if i == 4:
            n0 = ((n0[0] + n1[0]) / 2 + 0.03, (n0[1] + n1[1]) / 2 + 0.006)
        paint.plate_x(ccw([(n0[0], n0[1] + 0.035), (n1[0], n1[1] + 0.035), (n1[0], n1[1] - 0.005), (n0[0], n0[1] - 0.005)]), -2.135, 2.135, W)
    paint.plate_x(ccw([(0.98, 0.66), (1.12, 0.74), (1.13, 0.70), (0.98, 0.62)]), -2.135, 2.135, W)
    paint.cyl_x(1.125, 0.72, 0.035, -2.135, 2.135, W, 14)
    # two cross beams behind the teeth, capped and gusseted to each second tooth
    for y, hy, z, hz in BEAMS:
        c = 0.03
        paint.plate_x(ccw([(y - hy, z - hz + c), (y - hy, z + hz - c), (y - hy + c, z + hz), (y + hy - c, z + hz),
                           (y + hy, z + hz - c), (y + hy, z - hz + c), (y + hy - c, z - hz), (y - hy + c, z - hz)]), -2.10, 2.10, W)
    for x in XS:
        for (y, hy, z, hz), i in zip(BEAMS, (3, 2)):
            reach = max(B[i][1] + 0.05, z + hz + 0.02)
            paint.box((0.02, hy * 0.9, (reach - (z + hz - 0.03)) / 2 + 0.01), (x, y, (reach + z + hz - 0.03) / 2), 0, W)
    # uprights between the beams, where the arms and the lift rams take hold
    for x in (0.70, 1.35, 1.82, -0.70, -1.35, -1.82):
        paint.box((0.035, 0.55, 0.05), (x, 0.36, 0.20), 0, W)
    # the end plates, each with a worn wear strip along its front and a bolt row
    for s in (1, -1):
        x0, x1 = sorted((s * (END_X - 0.022), s * (END_X + 0.022)))
        paint.plate_x(ccw(END), x0, x1, W)
        for (y, z), (y2, z2) in zip(END[1:4], END[2:5]):
            trim.bar((s * END_X, y, z), (s * END_X, y2, z2), 0.034, 0.022, W)
        for y, z in ((0.30, 0.45), (0.55, 0.50), (0.80, 0.56), (0.05, 0.52), (-0.18, 0.66)):
            steel.cyl_x(y, z, 0.022, min(x0, x1) - 0.014, max(x0, x1) + 0.014, STEEL, 6)
        # the lifting eye the recovery point names
        trim.plate_x(ccw([(0.98, 0.52), (0.98, 0.72), (1.10, 0.67), (1.10, 0.57)]), x0 - 0.004, x1 + 0.004, W)
    return [(paint, 0, "blade"), (steel, 3, None), (trim, 1, None)]


def fix_mesh(src, dst):
    m = mesh_io.read_mesh(src)
    name = [p[0] for p in m["parts"]]
    geo = name.index("d5_blade_geo")
    drop, seen = {"ext_blade_end_left", "ext_blade_end_right", "detail_blade_bits"}, 0
    keep = []
    for k, (part, slot, area) in enumerate(m["prims"]):
        n = name[part]
        if n in drop:
            continue
        if n == "d5_blade_geo":
            pts = [struct.unpack_from("<3f", m["verts"][k], j) for j in range(0, len(m["verts"][k]), 28)]
            wide = max(p[1] for p in pts) - min(p[1] for p in pts)
            far = max(p[0] for p in pts)
            if area != "blade" or wide > 1 or far > 0.46:        # the plate, its edges and beams: only the pin lugs stay
                continue
            seen += 1
        keep.append(k)
    assert seen == 16, seen
    for key in ("prims", "verts", "idx"):
        m[key] = [m[key][k] for k in keep]
    for k, (v, ind) in enumerate(zip(m["verts"], m["idx"])):       # each piece keeps its own points alone
        used = sorted(set(ind))
        new = {a: b for b, a in enumerate(used)}
        m["verts"][k], m["idx"][k] = b"".join(v[28 * a:28 * a + 28] for a in used), [new[a] for a in ind]
    for sh, slot, area in model():
        out = bytearray()
        for j in range(0, len(sh.verts), 28):
            x, y, z, nx, ny, nz, *c = struct.unpack_from("<6f4B", sh.verts, j)
            out += struct.pack("<6f4B", z, x, y, nz, nx, ny, *c)      # this model stands forward, left, up
        m["prims"].append([geo, slot, area]); m["verts"].append(bytes(out)); m["idx"].append(sh.idx)
    mesh_io.write_mesh(dst, m)


def row(h, at, rx=0, extra=", grains = true"):
    p = [at[k] + AT[k] for k in range(3)]
    r = ", rot_deg = [%.2f, 0, 0]" % rx if rx else ""
    return "  { box = [%.3f, %.3f, %.3f], at = [%.4f, %.4f, %.4f]%s%s }," % (*h, *p, r, extra)


def bar(x, a, b, half_x, half_t, extra=", grains = true"):
    dy, dz = b[0] - a[0], b[1] - a[1]
    return row((half_x, half_t, math.hypot(dy, dz) / 2), (x, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2),
               math.degrees(math.atan2(-dy, dz)), extra)


def shapes():
    """No box states `grains`, so loose dirt goes through all of it and rocks through none, as the 988 rake grapple's tips
    and toe bar are; the tips alone meet the ground and dig."""
    out, clear = [], ", ground = false"
    for x in XS:        # each tooth: its point, a chisel, its lower shank and its upper shank
        out.append(bar(x, (-0.35, 0.762), (-0.625, 1.01), THICK / 2, 0.05, ", sharpness = 0.015, bevel = 0.12"))
        out.append(bar(x, (-0.12, 0.555), (-0.35, 0.762), THICK / 2, 0.05, clear))
        out.append(bar(x, (0.80, 0.49), (-0.14, 0.51), THICK / 2, 0.06, clear))
    out.append(bar(0.0, (0.72, 0.53), (1.12, 0.71), 2.135, 0.022, clear))
    for y, hy, z, hz in BEAMS:
        out.append(row((2.10, hy, hz), (0, y, z), 0, clear))
    for s in (1, -1):
        out.append(row((0.022, 0.64, 0.27), (s * END_X, 0.31, 0.78), 0, clear))
    assert len(out) <= 64
    return "shape = [\n%s\n]" % "\n".join(out)


def once(t, a, b):
    assert t.count(a) == 1, (t.count(a), a[:80])
    return t.replace(a, b)


def main():
    out = os.path.join(sys.argv[1], "bigdig_d8_rake")
    assert not os.path.exists(out), out
    shutil.copytree(SRC, out, ignore=shutil.ignore_patterns("workshop.toml", "*.jpg", "*.coarse", "*.walk.toml", "dozer_d8.mesh"))
    p = lambda f: os.path.join(out, f)
    fix_mesh(os.path.join(SRC, "dozer_d8.mesh"), p("d8_rake.mesh"))
    os.rename(p("dozer_d8_rig.toml"), p("d8_rake_rig.toml"))
    t = open(p("dozer_d8.toml"), encoding="utf-8").read()
    os.remove(p("dozer_d8.toml"))
    t = once(t, 'name = "D8 Dozer (fuel)"', 'name = "Big Dig D8 Root Rake (fuel)"')
    t = once(t, 'file = "dozer_d8.mesh"', 'file = "d8_rake.mesh"')
    t = once(t, 'walk = "dozer_d8.walk.toml"', 'walk = "d8_rake.walk.toml"')
    t = once(t, 'rig = "dozer_d8_rig.toml"', 'rig = "d8_rake_rig.toml"')
    t = once(t, 'coarse = "dozer_d8.coarse"', 'coarse = "d8_rake.coarse"')
    i = t.index('name = "blade"\n')
    j, k = t.index("# The semi-U wings", i), t.index("\n\n[[body]]", i)
    t = t[:j] + "# The root rake (tools/build_d8_rake.py): 15 teeth 0.30 m apart, 0.24 m open between them. Loose dirt goes\n" \
        "# through all of it and rocks are pushed; only the tips dig. A plate over them, two cross beams behind and a plate at each end.\n" + shapes() + t[k:]
    t = once(t, "# 8SU blade with tilt cylinder, as Cat lists it: 4,260 kg. (Was 3,800.)", "# Weighs what the D8's blade did, 4,260 kg, so the lift, the balance and the grade hold stay as they were tuned.")
    # the game refuses a colour for a paint area no piece of the model wears (dt_check does not look)
    worn = {a for _, _, a in mesh_io.read_mesh(p("d8_rake.mesh"))["prims"] if a}
    i = t.index("[model.paint]\n") + len("[model.paint]\n")
    j = t.index("\n[", i)
    t = t[:i] + "\n".join(l for l in t[i:j].split("\n") if "=" not in l or l.split("=")[0].strip() in worn) + t[j:]
    for s in ("", "-"):
        t = once(t, "at = [%s2.2568, 0.4256, 3.36896]" % s, "at = [%s2.155, 0.570, 3.7986]" % s)
    open(p("d8_rake.toml"), "w", encoding="utf-8", newline="\n").write(t)
    for f in ("crawler_dozer.luau", "crawler_dozer_render.luau"):
        s = open(p(f), encoding="utf-8").read()
        s = once(s, 'LABEL = "D8 Dozer", PART = "Edge and ripper tip"', 'LABEL = "D8 Root Rake", PART = "Rake teeth and ripper tip"')
        s = once(s, 'LABEL = "D8 Dozer"\n', 'LABEL = "D8 Root Rake"\n')
        open(p(f), "w", encoding="utf-8", newline="\n").write(s)
    open(p("mod.toml"), "w", encoding="utf-8", newline="\n").write(
        '# The D8 fuel dozer of the Realistic Gaming Crew (d8_dozer_fuel v47) with a root rake in place of its blade.\n'
        '# Not to be published before Oreo (RGC) says yes.\nformat = 2\nid = "bigdig_d8_rake"\nname = "Big Dig D8 Root Rake"\n'
        'author = "D8 by Realistic Gaming Crew; rake by Big Dig"\nversion = %d\n\n[[item]]\nid = "bigdig_d8_root_rake"\nfile = "d8_rake.toml"\n' % VERSION)
    with open(p("CREDITS.txt"), "a", encoding="utf-8", newline="\n") as h:
        h.write("\nRoot rake (model and setup): Big Dig. Everything else is the D8 above.\n")
    item, m = tomllib.load(open(p("d8_rake.toml"), "rb")), mesh_io.read_mesh(p("d8_rake.mesh"))
    names, drawn = {q[0] for q in m["parts"]}, {m["parts"][q[0]][0] for q in m["prims"]}
    assert set(item["model"]["paint"]) == worn, (set(item["model"]["paint"]), worn)
    rig = tomllib.load(open(p("d8_rake_rig.toml"), "rb"))
    asked = {r["part"] for k in ("body", "lamp", "key_fob", "tell_tale") for r in item.get(k, []) if "part" in r}
    asked |= {c[k] for c in rig["cylinder"] for k in ("base", "end", "barrel", "shaft")} | {a for h in rig.get("hose", []) for a in h.get("anchors", [])}
    print("parts asked for:", len(asked), "missing:", sorted(asked - names), "asked but not drawn:", sorted(a for a in asked if a in names and a not in drawn)[:12])
    assert not asked - names
    for cmd in (["mod_coarse.py", out], ["mod_walk.py", out]):
        r = subprocess.run(["uv", "run", os.path.join(KIT, cmd[0])] + cmd[1:], capture_output=True, text=True)
        print(cmd[0], r.returncode, (r.stdout + r.stderr).strip()[-700:])
    r = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "reference", "modloader_sdk_412", "tools", "dt_check.py"), out],
                       capture_output=True, text=True, encoding="utf-8", env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    print((r.stdout + r.stderr).strip()[-1500:])


main()
