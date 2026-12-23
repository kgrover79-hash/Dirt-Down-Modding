"""Turn an S70 bucket tool into the game's bucket frame and give it a [bucket] table (2026-12-22).

Our 395 and 90t buckets were written in a frame of their own: the lip toward -z and the shell rising toward +y. The
game reads a tool's lip off its boxes in the game's bucket frame, +z toward the lip and +y up (the kit README,
"Bucket [bucket]"), and a tool without [bucket] "has no edge to hold", so the grade hold held some other point and the
cut came out under the target.

This turns every coordinate of the tool about its frame's x, so its lip plate points the way the kit's digging bucket's
does (61.6 degrees up from forward), and adds the [bucket] load box measured off the shell in the kit bucket's own
proportions. The turn moves the S pins with everything else, and the coupler seats a tool by its pins, so the tool
hangs on the stick exactly as before. The model follows by [model] rot_deg, its mesh untouched.

    python tools/bucket_frame.py <tool.toml> [...]      (refuses a file that already has [bucket])
"""
import itertools
import math
import re
import sys
import tomllib

KIT_LIP_DIR = math.degrees(math.atan2(0.476, 0.880))   # the kit bucket's lip plate toward its tip, angle in (y, z)


def f(v):
    return ("%.6f" % v).rstrip("0").rstrip(".") if abs(v) > 5e-7 else "0.0"


def lip_turn(body):
    """The turn (degrees about x) that lays the lip plate, the middle plate whose end meets the cut face, as the kit's."""
    cf = body["cut"]["face"]["at"]
    best = None
    for sh in body["shape"]:
        if abs(sh["at"][0]) > 0.3:
            continue
        hx, hy, hz = sh["box"]
        r = math.radians(sh.get("rot_deg", [0])[0])
        ax = (math.cos(r), math.sin(r)) if hy >= hz else (-math.sin(r), math.cos(r))
        L = max(hy, hz)
        for sg in (1, -1):
            ty, tz = sh["at"][1] + sg * L * ax[0], sh["at"][2] + sg * L * ax[1]
            dd = math.hypot(ty - cf[1], tz - cf[2])
            if best is None or dd < best[0]:
                best = (dd, math.degrees(math.atan2(sg * ax[1], sg * ax[0])))
    assert best[0] < 0.1, "no lip plate ends at the cut face"
    return (KIT_LIP_DIR - best[1] + 540) % 360 - 180


def convert(path):
    text = open(path, encoding="utf-8").read()
    assert "\n[bucket]" not in text, path + " already has [bucket]"
    d = tomllib.loads(text)
    body = d["body"][0]
    assert not any(k in body for k in ("center_of_mass", "inertia_box", "origin")), "a body key this tool does not turn"
    assert "rot_deg" not in d["model"] and "offset" not in d["model"], "[model] already turned"
    th_deg = lip_turn(body)
    th = math.radians(th_deg)
    c, s = math.cos(th), math.sin(th)

    def pt(x, y, z):
        return (x, y * c - z * s, y * s + z * c)

    def triple(m, fn):
        x, y, z = (float(v) for v in m.group(2).split(","))
        return m.group(1) + "[%s, %s, %s]" % tuple(f(v) for v in fn(x, y, z))

    out = []
    for ln in text.split("\n"):
        if ln.startswith("  { box = "):
            if "rot_deg = [" in ln:
                m = re.search(r"rot_deg = \[([^,\]]+), ([^,\]]+), ([^,\]]+)\]", ln)
                assert float(m.group(2)) == 0 and float(m.group(3)) == 0, ln
                ln = ln[:m.start()] + "rot_deg = [%s, 0.0, 0.0]" % f((float(m.group(1)) + th_deg + 540) % 360 - 180) + ln[m.end():]
            else:
                ln = re.sub(r"(at = \[[^\]]+\])", lambda m: m.group(1) + ", rot_deg = [%s, 0.0, 0.0]" % f(th_deg), ln, count=1)
            ln = re.sub(r"(\bat = )\[([^\]]+)\]", lambda m: triple(m, pt), ln, count=1)
        elif ln.startswith("cut = "):
            ln = re.sub(r"(\bat = )\[([^\]]+)\]", lambda m: triple(m, pt), ln)
        elif ln.startswith("pins = "):
            ln = "pins = [%s]" % ", ".join("[%s, %s, %s]" % tuple(f(v) for v in pt(*p)) for p in d["s_pins"]["pins"])
        elif ln.startswith(("at = ", "face = ")):
            ln = re.sub(r"^(\w+ = )\[([^\]]+)\]", lambda m: triple(m, pt), ln)
        elif ln.startswith("through = "):
            assert ln.startswith("through = [-1.0, 0.0, 0.0]") or ln.startswith("through = [1.0, 0.0, 0.0]"), ln
        elif ln.startswith("axes = ") and out and out[-1].startswith("coarse = "):
            ln += "\nrot_deg = [%s, 0.0, 0.0]   # the model turned with the body into the game's bucket frame (bucket_frame.py)" % f(th_deg)
        out.append(ln)
    text = "\n".join(out)
    bucket, tip_y, tip_z, bot, back = bucket_table(tomllib.loads(text)["body"][0]["shape"])
    text = text.replace("\n[s_pins]", bucket + "\n[s_pins]", 1)
    open(path, "w", encoding="utf-8", newline="\n").write(text)
    print("%s: turned %.2f deg, lip tip y %.3f z %.3f, shell bottom %.3f, back %.3f" % (path, th_deg, tip_y, tip_z, bot, back))


def bucket_table(shapes, heap=0.25):
    """The [bucket] load box off a shell already in the game's bucket frame, in the kit digging bucket's proportions
    (measured there: floor 0.704 of the way from the lip to the shell's bottom, the guard's back 0.337 and front 0.174,
    the back plate's face 0.054 of the shell's length ahead of its rearmost point, lip_z 0.055 short of the tip).
    Returns (text, tip_y, tip_z, shell bottom y, back z)."""
    pts, side = [], []
    for sh in shapes:
        hx, hy, hz = sh["box"]
        x0, y0, z0 = sh["at"]
        r = math.radians(sh.get("rot_deg", [0.0])[0])
        if abs(x0) > 0.3:
            side.append(abs(x0) - hx)
            continue
        for sy, sz in itertools.product((-1, 1), repeat=2):
            ly, lz = sy * hy, sz * hz
            pts.append((y0 + ly * math.cos(r) - lz * math.sin(r), z0 + ly * math.sin(r) + lz * math.cos(r), hx))
    zmax = max(p[1] for p in pts)
    tip_y, tip_z = min(((p[0], p[1]) for p in pts if p[1] > zmax - 0.05), key=lambda q: q[0])
    bot = min(p[0] for p in pts)
    back = min(p[1] for p in pts)
    plate_hx = max(p[2] for p in pts)
    span = tip_y - bot
    lip_z = tip_z - 0.055
    back_z = back + 0.054 * (tip_z - back)
    floor_y = tip_y - 0.704 * span
    bucket = """
[bucket]                                     # bucket_frame.py: the load box off the shell, in the kit bucket's proportions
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
""" % (f(plate_hx * 1.06), f(lip_z), f(tip_y - floor_y), f(heap), f(max(side) * 1.024 if side else plate_hx),
       f(floor_y), f(back_z), f(lip_z), f(back + 0.0074), f(tip_y - 0.337 * span), f(back_z), f(tip_y - 0.174 * span),
       f(lip_z), f(tip_y))
    return bucket, tip_y, tip_z, bot, back


if __name__ == "__main__":
    for p in sys.argv[1:]:
        convert(p)
