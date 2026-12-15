r"""Merge the user's CAT Yellow editions (reference\cat_yellow\<mod>, from their three zips of 2026-12-14)
with the newer Big Dig builds (mods\<mod>, written by build_bigdig395.py / build_bigdig_d11.py /
build_bigdig988.py), into mods_yellow\<mod>, the packages that get installed.

The yellow packages are the base: their meshes (CAT yellow paint, cab screens, wipers, beacons, lamps,
the 988's cab levers and pedals), item files, cab and render scripts and sounds. They were made from
older builds, so the newer changes are put back on top:

  bigdig395 (yellow base was v6): every [[ram]]'s rate_deg and the drive's top_speed from the build
      (arm and swing at the stock excavator's tip speed, tracks at the stock 3.675 m/s), and the build's
      step script (adds the 0.15 s lever ease).
  bigdig_d11 (yellow base was v6): the CD's shoes drawn 915 mm wide, and the third item
      bigdig_d11_u915 made from the yellow U the way the build makes it from the U; the push arms and
      cross bar split off the push frame and aimed at the blade by the render script (PUSH_ARMS).
  bigdig988 (yellow base was v10, the current build): as it is.

Run after the build scripts:  python tools\merge_cat_yellow.py
"""
import math
import os
import re
import shutil
import subprocess
import sys
import tomllib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
YELLOW = os.path.join(ROOT, "reference", "cat_yellow")
BUILT = os.path.join(ROOT, "mods")
OUT = os.path.join(ROOT, "mods_yellow")
LOADER_TOOLS = os.path.join(ROOT, "reference", "DirtTownModLoader", "tools")
VERSIONS = {"bigdig395": 26, "bigdig_d11": 21, "bigdig988": 26}     # above the yellow packages' 12, 14, 16
# The Mods page's author line (at most 64 bytes). The 395's and D11's models are Roughneck Modding
# Crew's, used with their permission (the user, 2026-12-14). The 988's model is from the user's
# "CAT 988 V19" zip, a personal conversion of unknown origin: left as it was.
AUTHORS = {
    "bigdig395": "Model by Roughneck Modding Crew, with permission; Big Dig rig",
    "bigdig_d11": "Model by PeteyJ / Roughneck Modding Crew, with permission",
}

sys.path.insert(0, HERE)


def run(args, isolated=True):
    r = subprocess.run([sys.executable] + (["-I"] if isolated else []) + args, capture_output=True, text=True)
    if r.returncode:
        sys.exit("failed: %s\n%s%s" % (" ".join(args), r.stdout, r.stderr))
    return (r.stdout + r.stderr).strip()


def read(p):
    return open(p, encoding="utf-8").read()


def write(p, text):
    open(p, "w", encoding="utf-8", newline="\n").write(text)


def set_author(path, a):
    assert len(a.encode()) <= 64, a
    t = read(path)
    t2, n = re.subn(r'(?m)^author = ".*"$', 'author = "%s"' % a, t)
    assert n == 1, path
    write(path, t2)


# [model] inside: the game lets a cab script turn only the parts `inside` names (and draws those only
# in the cab view); a turn on any other part is an error, which the yellow cab scripts' pcalls hide.
# The 988 had no `inside`, so its screens, levers and pedals never moved (the user, 2026-12-14), and
# on all three the cab scripts' wipers (bd_wiper_*) were refused too.
INSIDE = {
    "bigdig395": ["bd_wiper"],
    "bigdig_d11": ["bd_wiper"],
    "bigdig988": ["cab_scr", "cab_stic", "cab_lever", "cab_pedal", "bd_wiper"],   # the seat and cab light stay seen outside
}


def add_inside(path, entries):
    t = read(path)
    m = re.search(r'(?m)^inside = \[(.*)\]$', t)
    if m:
        have = re.findall(r'"([^"]+)"', m.group(1))
        new = have + [e for e in entries if e not in have]
        t = t[:m.start()] + "inside = [%s]" % ", ".join('"%s"' % e for e in new) + t[m.end():]
    else:
        t = replace_once(t, "[model]\n", "[model]\ninside = [%s]\n" % ", ".join('"%s"' % e for e in entries), path)
    tomllib.loads(t)
    write(path, t)


# Not called since 2026-12-14: in game a full 988 rock bucket read only about 4 t, and the user asked
# for it to come out for now. Kept for a later try.
def add_weigher(dst, item):
    """The bucket weigher (tools/weigher.py, the user's 2026-12-14 ask: a load readout like the dump
    truck's) into the item's step script, its boom ram and arm read off the item file."""
    import weigher
    step_path = os.path.join(dst, item + "_step.luau")
    write(step_path, weigher.inject(read(step_path), tomllib.loads(read(os.path.join(dst, item + ".toml")))))


def set_version(path, v):
    t = read(path)
    t2, n = re.subn(r"(?m)^version = \d+$", "version = %d" % v, t)
    assert n == 1, path
    write(path, t2)


def replace_once(text, old, new, what):
    assert text.count(old) == 1, "%s: %r found %d times" % (what, old, text.count(old))
    return text.replace(old, new)


def copy_key_in_blocks(text, header, key, values, what):
    """In each `header` block of `text`, set `key` to values[block's name] (a dict name -> text value)."""
    out, done = [], set()
    lines = text.split("\n")
    block_name = {}                                  # a block's first line -> its name
    start = None
    for i, l in enumerate(lines):
        if l.startswith("["):
            start = i
        if start is not None:
            m = re.match(r'^name = "([^"]*)"', l)
            if m and start not in block_name:
                block_name[start] = m.group(1)
    start = None
    for i, l in enumerate(lines):
        if l.startswith("["):
            start = i
        if start is not None and lines[start].strip() == header and re.match(r"^%s\s*=" % re.escape(key), l):
            name = block_name.get(start)
            if name in values:
                l = "%s = %s" % (key, values[name])
                done.add(name)
        out.append(l)
    missing = set(values) - done
    assert not missing, "%s: %s %s not set for %s" % (what, header, key, sorted(missing))
    return "\n".join(out)


def merge_395():
    m = "bigdig395"
    src, dst = os.path.join(YELLOW, m), os.path.join(OUT, m)
    shutil.copytree(src, dst)
    for item in ("bigdig395", "bigdig395_mass"):
        built = tomllib.loads(read(os.path.join(BUILT, m, item + ".toml")))
        rates = {r["name"]: "%.3f" % r["rate_deg"] for r in built["ram"] if "rate_deg" in r}
        top = "%.3f" % built["hydrostatic_drive"][0]["top_speed"]
        p = os.path.join(dst, item + ".toml")
        t = copy_key_in_blocks(read(p), "[[ram]]", "rate_deg", rates, item)
        t = copy_key_in_blocks(t, "[[hydrostatic_drive]]", "top_speed", {"drive": top}, item)
        tomllib.loads(t)
        write(p, t)
        shutil.copyfile(os.path.join(BUILT, m, item + "_step.luau"), os.path.join(dst, item + "_step.luau"))
        swing = sum(float(v) for k, v in rates.items() if k.startswith("slew"))
        print("  %s: arm %s/%s/%s deg/s, swing %.1f deg/s, top speed %s m/s" % (
            item, rates["boom_ram"], rates["stick_ram"], rates["bucket_ram"], swing, top))
        excavator_tweaks(dst, item)
    os.remove(os.path.join(dst, "horn_2.wav"))
    write_mono(os.path.join(ROOT, "LockChime.wav"), os.path.join(dst, "LockChime.wav"))
    set_version(os.path.join(dst, "mod.toml"), VERSIONS[m])


def write_mono(src, dst, trim=False):
    """The game takes mono 16-bit PCM only; the user's sounds are stereo: the channels are averaged.
    trim: the silence before and after (an MP3's padding) cut, 10 ms kept each side."""
    import array
    import wave
    with wave.open(src) as w:
        ch, sw, rate, n = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
        assert sw == 2, src
        s = array.array("h", w.readframes(n))
    mono = array.array("h", (sum(s[k:k + ch]) // ch for k in range(0, len(s), ch)))
    if trim:
        floor = max(abs(x) for x in mono) * 0.01
        loud = [k for k, x in enumerate(mono) if abs(x) > floor]
        pad = rate // 100
        mono = mono[max(0, loud[0] - pad):min(len(mono), loud[-1] + pad)]
    assert 0.05 <= len(mono) / rate <= 30 and len(mono) * 2 <= 4 * 2 ** 20, dst
    with wave.open(dst, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(mono.tobytes())


def excavator_tweaks(dst, item):
    """The user's 2026-12-14 asks for the 395:
    - horn: LockChime.wav, on the game's own Horn binding (no `control`), so it sounds from the pad too;
      the M-only "horn" control had no pad button, and the user plays on a gamepad
    - the stairs (bd_ladder and its axis) left out of the model
    - the exhaust flap flaps only with the engine running (FLAP_NEW); stack and flap as the model has them"""
    p = os.path.join(dst, item + ".toml")
    t = read(p)
    t = replace_once(t, '[[control]]\nname = "horn"\nkind = "hold"\nlabel = "Horn"\nkey = "M"\n\n', "", p)
    t = replace_once(t, '[[horn]]\ncontrol = "horn"\nfile = "horn_2.wav"\nrelease_s = 3.71\npitch = 0.972\n',
                     '[[horn]]\nfile = "LockChime.wav"\nrelease_s = 2.0\n', p)
    assert "leave_out" not in t, p
    t = replace_once(t, "[model]\n", '[model]\nleave_out = ["bd_ladder"]\n', p)
    # grade control (the user, 2026-12-14): the game's grade hold on the bucket's teeth (the lowest corner
    # of the bucket's boxes, as wide as its cut face); the step script's grade assist drives the boom
    width = tomllib.loads(t)["body"]
    width = next(b for b in width if b["name"] == "bucket")["cut"]["face"]["width"]
    assert "[[grade_hold]]" not in t, p
    t = t.rstrip("\n") + ('\n\n[[grade_hold]]\nname = "hold"\nbody = "house"\n'
                          'edge = { body = "bucket", across = [1.0, 0.0, 0.0], width = %.3f }\n'
                          'engine = "engine"\nstep = 0.02\noffset_max = 3.0\n' % width)
    # the game's grade screen on the third cab screen (tools/grade_screen395.py), light bars either side
    import grade_screen395
    g = grade_screen395.edit(os.path.join(dst, item + ".mesh"), os.path.join(dst, item + ".mesh"))
    hw, hh = g["half"]
    fn = g["from_needle"]
    t += ('\n[[screen]]\nname = "grade_screen"\nanchor = "cab_fittings"\nneedle = "cab_grade_needle"\n'
          'from_needle = [%.4f, %.4f, %.4f]\nhalf = [%.4f, %.4f]\nhold = "hold"\nrev = "engine.rpm"\n'
          'rev_full = 2200\ngauge_s = 0.15\n' % (fn[0], fn[1], fn[2], hw, hh))
    for end, sx in (("left", -1), ("right", 1)):
        t += ('\n[[light_bar]]\nscreen = "grade_screen"\nhold = "hold"\nend = "%s"\nat = [%.4f, 0.0, 0.004]\n'
              'turn_deg = 0\nheight = %.4f\nwidth = 0.02\nstep = 0.03\n' % (end, sx * (hw + 0.018), 2 * hh))
    # the third screen's own moving pieces (the swing arrow, the track marks) out
    t = replace_once(t, 'leave_out = ["bd_ladder"]', 'leave_out = ["bd_ladder", "cab_scr3_house", "cab_scr3_tl", "cab_scr3_tr"]', p)
    t = replace_once(t, '"cab_scr3", "cab_scr3_house", "cab_scr3_tl", "cab_scr3_tr"]', '"cab_scr3"]', p)   # out of lit too
    print("  %s: grade screen %.0f x %.0f mm on cab_scr3 (%d graphics triangles painted out)" % (
        item, 2000 * hw, 2000 * hh, g["painted"]))
    # the stick's heel runs through the boom's tip from 0 to ~20 deg out: its out-stop (25) is the step
    # script's STICK_OUT, since the installed game refuses min_deg over 0 (v23 was refused so)
    tomllib.loads(t)
    write(p, t)
    mesh = os.path.join(dst, item + ".mesh")
    # the exhaust elbow stays as the model has it, bent toward the back (the user, 2026-12-14: v19-22's
    # turned stack pointed it at the cab); no turn_stack for the 395
    n = remove_guard(mesh)
    print("  %s: windshield guard removed (%d triangles)" % (item, n))
    import move_piece
    n, _ = move_piece.move(mesh, mesh, "house", *GPS_MOVE)
    print("  %s: GPS mast behind the exhaust moved %.2f m inboard (%d triangles)" % (item, -GPS_MOVE[2][0], n))
    n = remove_glands(mesh)
    print("  %s: oversize gland rings off %d cylinder barrels" % (item, n))
    hang_flap(mesh)
    print("  %s: exhaust flap hung over the rear-facing outlet, opening backward" % item)


def hang_flap(mesh):
    """The 395's elbow ends in an upright cut facing straight back (z -3.002), but its flap lay up along
    the pipe's top, opening toward the cab (the user's "rotate the flapper 180" and their screenshot of
    2026-12-14). The flap turns 45.3 deg about its hinge (x) to hang straight down over the opening, and its
    _axis moves to the hinge's other end, so the render script's positive turn swings it out backward."""
    import math
    import numpy as np
    import repaint as rp
    from yaw_part import mat_quat
    parts, ranges, verts, idx = rp.load(mesh)
    names = [p["name"] for p in parts]
    f, a = names.index("bd_flap_1"), names.index("bd_flap_1_axis")
    assert np.allclose(parts[f]["rot"], np.eye(3)) and np.allclose(parts[a]["pivot"], [-0.1, 0, 0]), "flap as drawn"
    # 0.345 m long, it hung 13 cm below the 0.2 m opening: shortened along its length to 0.23 m
    u = np.array([0.0, -0.703, 0.711])
    mine, others = set(), set()
    for (pi, mat, i0, ic, v0) in ranges:
        if ic:
            (mine if pi == f else others).update((idx[i0:i0 + ic].astype(np.int64) + v0).tolist())
    assert not (mine & others), "flap vertices shared"
    vi = np.array(sorted(mine))
    p = verts["p"][vi].astype(np.float64)
    along = np.maximum(p @ u, 0.0)
    verts["p"][vi] = (p + np.outer(along * (0.23 / 0.345 - 1), u)).astype(np.float32)
    t = math.radians(45.3)
    rx =np.array([[1, 0, 0], [0, math.cos(t), -math.sin(t)], [0, math.sin(t), math.cos(t)]])
    nm, parent, *_ = rp.PART.unpack(parts[f]["raw"])
    parts[f]["raw"] = rp.PART.pack(nm, parent, *parts[f]["pivot"], *mat_quat(rx))
    nm, parent, *_ = rp.PART.unpack(parts[a]["raw"])
    parts[a]["raw"] = rp.PART.pack(nm, parent, 0.1, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0)
    rp.save(mesh, parts, ranges, verts, idx)


# The right GPS mast stood 1 m straight behind the exhaust stack (x 1.17): over toward the middle onto the
# flat roof (x 0.55), 3 cm up onto that roof's skin, so the exhaust doesn't cook it (the user, 2026-12-14).
GPS_MOVE = ((0.95, 3.605, -4.0), (1.4, 4.3, -3.65), (-0.62, 0.03, 0.0))

GLAND_BARRELS = ("boom_barrel_l", "boom_barrel_r", "stick_barrel", "bucket_barrel")


def remove_glands(mesh):
    """Each barrel's last range is a 448-triangle dark ring, open and far wider than the rod, standing off
    the barrel's own bolted head ("weird circular things on the boom cylinders", the user 2026-12-14)."""
    import numpy as np
    import repaint as rp
    parts, ranges, verts, idx = rp.load(mesh)
    want = {i for i, p in enumerate(parts) if p["name"] in GLAND_BARRELS}
    last = {}
    for k, (pi, mat, i0, ic, v0) in enumerate(ranges):
        if pi in want and ic:
            last[pi] = k
    drop = set()
    for pi, k in last.items():
        _, _, i0, ic, v0 = ranges[k]
        c = verts["c"][idx[i0:i0 + ic].astype(np.int64) + v0, :3]
        if ic == 448 * 3 and c.max() < 130:
            drop.add(k)
    assert len(drop) == 4, "gland rings: %d" % len(drop)
    new_idx, new_ranges, pos = [], [], 0
    for k, (pi, mat, i0, ic, v0) in enumerate(ranges):
        if k in drop or not ic:
            continue
        new_idx.append(idx[i0:i0 + ic])
        new_ranges.append([pi, mat, pos, ic, v0])
        pos += ic
    rp.save(mesh, parts, new_ranges, verts, np.concatenate(new_idx))
    return len(drop)


# The bars in front of the 395's windshield (a guard of 8 bars, 2 posts and 2 rails, colour 22 in the
# house's range), out per the user (2026-12-14). Box in world metres; the lamp tabs above it stay.
GUARD_BOX = ((0.76, 2.38, 1.89), (1.66, 3.51, 2.13))


def remove_side_blocks(mesh):
    """The Big Bucket's grey blocks (and their bolts) standing off both side plates near the cutting edge
    (bucket x 2.0..2.42, the shell ends at 2.195): placed for some other bucket, out per the user
    (2026-12-14). The bucket's grey wear strips (|x| < 1.8) stay."""
    import numpy as np
    import repaint as rp
    parts, ranges, verts, idx = rp.load(mesh)
    bucket = [p["name"] for p in parts].index("bucket")
    removed, new_idx, new_ranges, pos = 0, [], [], 0
    for (pi, mat, i0, ic, v0) in ranges:
        t = idx[i0:i0 + ic].reshape(-1, 3)
        if pi == bucket and ic:
            g = t.astype(np.int64) + v0
            col = verts["c"][g[:, 0], :3].astype(int)
            grey = (abs(col[:, 0] - 120) <= 2) & (abs(col[:, 1] - 120) <= 3) & (abs(col[:, 2] - 119) <= 8)
            drop = grey & (np.abs(verts["p"][g][:, :, 0]) > 1.95).all(1)
            removed += int(drop.sum())
            t = t[~drop]
        if len(t) == 0:
            continue
        new_idx.append(t.reshape(-1))
        new_ranges.append([pi, mat, pos, t.size, v0])
        pos += t.size
    assert 500 <= removed <= 700, "side blocks: %d triangles" % removed
    rp.save(mesh, parts, new_ranges, verts, np.concatenate(new_idx))
    return removed


def remove_guard(mesh):
    import numpy as np
    import repaint as rp
    parts, ranges, verts, idx = rp.load(mesh)
    names = [p["name"] for p in parts]
    house = names.index("house")
    R, O = rp.placements(parts)
    lo, hi = np.array(GUARD_BOX[0]) - O[house], np.array(GUARD_BOX[1]) - O[house]
    removed, new_idx, new_ranges, pos = 0, [], [], 0
    for (pi, mat, i0, ic, v0) in ranges:
        t = idx[i0:i0 + ic].reshape(-1, 3)
        if pi == house and ic:
            g = t.astype(np.int64) + v0
            p = verts["p"][g]
            drop = (((p > lo) & (p < hi)).all(2).all(1) & (verts["c"][g, :3] == 22).all(2).all(1))
            removed += int(drop.sum())
            t = t[~drop]
        if len(t) == 0:
            continue
        new_idx.append(t.reshape(-1))
        new_ranges.append([pi, mat, pos, t.size, v0])
        pos += t.size
    assert 300 <= removed <= 450, "guard: %d triangles" % removed
    rp.save(mesh, parts, new_ranges, verts, np.concatenate(new_idx))
    return removed


# The exhaust stacks' angled outlets faced forward, blowing at the cab: each stack turns 180 degrees with its
# flap, so the outlet faces back (the user's 2026-12-14 ask, for the 395 and then the 988). The cylinders
# (x0,y0,z0 .. x1,y1,z1, world) hold the stack; turn_stack.py picks its dark triangles out of them.
STACKS = {"bigdig395": ((1.214, 3.5, -3.032), (1.554, 4.1, -2.692)),
          "bigdig988": ((0.2085, 2.5, -3.8145), (0.6485, 3.6, -3.3745))}


def turn_stack(mesh, item):
    import turn_stack as ts
    lo, hi = STACKS["bigdig395" if item.startswith("bigdig395") else "bigdig988"]
    c, n, a, b = ts.turn(mesh, mesh, "bd_flap_1", lo, hi)
    print("  %s: exhaust stack (%d vertices) and flap turned 180 about x %.3f z %.3f" % (item, n, c[0], c[2]))


# The 988's dash gauges (tools/dash988.py draws them): appended to its cab script, which already works out
# the screen's rpm, speed, fuel, coolant and hydraulic values (`shown`). The game has no transmission or
# hydraulic oil temperature: both follow the coolant, slower, the hydraulic oil warmer with work.
GAUGES_988 = """
-- dash gauges: centre RPM x100 (0-25, needle at 2200 rpm = 22) and KM/H (0-40); pods COOLANT, TRANS, HYD, FUEL
local G = { tach = part("cab_scr_g_tach"), spd = part("cab_scr_g_spd"), cool = part("cab_scr_g_cool"),
            trans = part("cab_scr_g_trans"), hyd = part("cab_scr_g_hyd"), fuel = part("cab_scr_g_fuel") }
local oil = { trans = 0.15, hyd = 0.15 }
local _cab_page2 = cab
function cab(dt, fresh)
	_cab_page2(dt, fresh)
	local kt = if fresh then 1 else 1 - math.exp(-dt / 120)
	oil.trans = ease(oil.trans, shown.temp * 0.92, kt)
	oil.hyd = ease(oil.hyd, math.clamp(shown.temp * 0.85 + 0.12 * shown.hyd, 0, 1), kt)
	turn(G.tach, math.clamp(shown.rpm * 22 / 25, 0, 1) * 160)
	turn(G.spd, math.clamp(shown.spd * TOP * 3.6 / 40, 0, 1) * 160)
	turn(G.cool, shown.temp * 100)
	turn(G.trans, oil.trans * 100)
	turn(G.hyd, oil.hyd * 100)
	turn(G.fuel, shown.fuel * 100)
end
"""


# The render scripts' exhaust flap chattered with the engine off too: it now rests shut unless it runs.
FLAP_OLD = "local want = 10 + 45 * effort + 6 * math.sin(BD.t * (17 + 20 * effort))"
FLAP_NEW = ("local ok_run, run_now = pcall(machine.running)\n"
            "\tlocal want = if ok_run and run_now then 10 + 45 * effort + 6 * math.sin(BD.t * (17 + 20 * effort)) else 0")


def flap_only_running(dst):
    n = 0
    for f in os.listdir(dst):
        if f.endswith("_render.luau"):
            p = os.path.join(dst, f)
            write(p, replace_once(read(p), FLAP_OLD, FLAP_NEW, p))
            n += 1
    assert n, dst


# The D11's push arms, both drawn in the push frame's one part (d5_frame_geo) with the cross bar from the hull
# nose's clevis to the right arm's ball: the blade tilted and its ends left the arms' front balls standing in the
# air ("the push arms are not pinned to the blade and float free when the blade tilts", the user 2026-12-15).
# Each arm becomes its own part on its rear trunnion (on the lift hinge's line), the bar its own on the clevis
# pin, and the render script (PUSH_ARMS) aims them each tick: the arms pitch and toe to keep their balls on the
# blade's, the bar to keep its end on the right arm's ball. Model metres (x forward, y left, z up).
ARM_PIVOTS = {"l": (-1.048, 2.10, 0.961), "r": (-1.048, -2.14, 0.961)}
BAR_PIN = (3.075, 0.84, 1.575)


def split_push_arms(mesh):
    import numpy as np
    import repaint as rp
    parts, ranges, verts, idx = rp.load(mesh)
    names = [p["name"] for p in parts]
    R, O = rp.placements(parts)
    fr, geo = names.index("d5_frame"), names.index("d5_frame_geo")
    assert np.allclose(R[fr], np.eye(3)) and np.allclose(R[geo], np.eye(3)), "push frame unturned"
    rk = [k for k, r in enumerate(ranges) if r[0] == geo and r[3]]
    assert len(rk) == 1, "push frame ranges: %d" % len(rk)
    _, mat, i0, ic, v0 = ranges[rk[0]]
    t = idx[i0:i0 + ic].astype(np.int64).reshape(-1, 3) + v0
    w = verts["p"][t].astype(np.float64) + O[geo]
    # its pieces, triangles joined by where their corners stand
    _, inv = np.unique(np.round(w.reshape(-1, 3), 4), axis=0, return_inverse=True)
    inv = inv.reshape(-1, 3)
    up = np.arange(inv.max() + 1)

    def root(x):
        while up[x] != x:
            up[x] = up[up[x]]
            x = up[x]
        return x
    for a, b in np.concatenate([inv[:, :2], inv[:, 1:]]):
        ra, rb = root(a), root(b)
        if ra != rb:
            up[ra] = rb
    piece = np.array([root(a) for a in inv[:, 0]])
    cy = {p: w[piece == p].reshape(-1, 3)[:, 1].mean() for p in np.unique(piece)}
    span = {p: np.ptp(w[piece == p].reshape(-1, 3)[:, 1]) for p in cy}
    side = np.array(["l" if cy[p] >= 1.6 else "r" if cy[p] <= -1.6 else "" for p in piece], dtype="<U3")
    bar = max((p for p in cy if abs(cy[p]) < 1.6), key=lambda p: span[p])
    assert span[bar] > 2.4, "cross bar spans %.2f m" % span[bar]
    side[piece == bar] = "bar"
    counts = {s: int((side == s).sum()) for s in ("l", "r", "bar", "")}
    assert 5500 < counts["l"] < 7500 and 5500 < counts["r"] < 7500 and 30 < counts["bar"] < 200, counts

    def add(name, parent, local):
        parts.append(dict(raw=rp.PART.pack(name.encode(), parent, *local, 0.0, 0.0, 0.0, 1.0), name=name,
                          parent=parent, pivot=np.array(local, float), rot=np.eye(3)))
        return len(parts) - 1
    groups = {}
    for s, piv in list(ARM_PIVOTS.items()) + [("bar", BAR_PIN)]:
        piv = np.array(piv, float)
        n = "bd_brace" if s == "bar" else "bd_arm_" + s
        pi = add(n, fr, piv - O[fr])
        if s == "bar":
            add(n + "_axis", pi, (-0.1, 0.0, 0.0))         # a positive turn lifts its right end
        else:
            add(n + "_axis", pi, (0.0, -0.1, 0.0))         # a positive turn lifts the arm's front
            add(n + "_axis2", pi, (0.0, 0.0, 0.1))         # and toes it to the left
        groups[s] = (pi, piv)
    # the tilt cylinders' bases ride on the arms: the rig's base parts are made again under them, the old ones renamed
    for s, full in (("l", "left"), ("r", "right")):
        k = names.index("angle_%s_base" % full)
        nm, parent, *rest = rp.PART.unpack(parts[k]["raw"])
        parts[k]["raw"] = rp.PART.pack(b"angle_%s_base_was" % full.encode(), parent, *rest)
        parts[k]["name"] = "angle_%s_base_was" % full
        pi, piv = groups[s]
        add("angle_%s_base" % full, pi, O[k] - piv)

    keep_tris, new = t[side == ""], []
    for s, (pi, piv) in groups.items():
        g = t[side == s]
        u, back = np.unique(g.reshape(-1), return_inverse=True)
        nv = verts[u].copy()
        nv["p"] = (nv["p"].astype(np.float64) + O[geo] - piv).astype(np.float32)
        new.append((pi, len(verts), back.reshape(-1, 3)))
        verts = np.concatenate([verts, nv])
    out_idx, out_ranges, pos = [], [], 0
    for k, (pi, m, j0, jc, w0) in enumerate(ranges):
        if not jc:
            continue
        tri = (keep_tris - w0).reshape(-1) if k == rk[0] else idx[j0:j0 + jc]
        out_idx.append(tri.astype(np.uint32))
        out_ranges.append([pi, m, pos, tri.size, w0])
        pos += tri.size
    for pi, w0, tri in new:
        out_idx.append(tri.reshape(-1).astype(np.uint32))
        out_ranges.append([pi, mat, pos, tri.size, w0])
        pos += tri.size
    rp.save(mesh, parts, out_ranges, verts, np.concatenate(out_idx))
    return counts


def hang_flaps_d11(mesh):
    """The D11's two stacks end in elbows whose outlets are upright cuts facing straight forward (x 1.878,
    z 4.484..4.743), but each flap, hinged at the outlet's top, lay back along the elbow's top at 30 deg (the
    user's "the exhaust flaps need to be rotated", 2026-12-15). Each turns 60 deg about its hinge to hang over
    its outlet, is shortened to 0.27 m to fit it, stands on the outlet's middle across, and its _axis goes to
    the hinge's other side, so the render script's positive turn swings it out forward, away from the pipe."""
    import math
    import numpy as np
    import repaint as rp
    from yaw_part import mat_quat
    parts, ranges, verts, idx = rp.load(mesh)
    names = [p["name"] for p in parts]
    for n, y in (("bd_flap_1", 0.4195), ("bd_flap_2", -0.4485)):
        f, a = names.index(n), names.index(n + "_axis")
        assert np.allclose(parts[f]["rot"], np.eye(3)) and np.allclose(parts[a]["pivot"], [0, 0.1, 0]), n + " as drawn"
        mine, others = set(), set()
        for (pi, mat, i0, ic, v0) in ranges:
            if ic:
                (mine if pi == f else others).update((idx[i0:i0 + ic].astype(np.int64) + v0).tolist())
        assert not (mine & others), n + " vertices shared"
        vi = np.array(sorted(mine))
        p = verts["p"][vi].astype(np.float64)
        u = np.array([-math.cos(math.radians(30)), 0.0, -math.sin(math.radians(30))])   # down the elbow's top
        along = p @ u
        assert 0.36 < along.max() < 0.41, "%s length %.3f" % (n, along.max())
        k = 0.27 / along.max()
        verts["p"][vi] = (p + np.outer(np.maximum(along, 0.0) * (k - 1), u)).astype(np.float32)
        t = math.radians(-60)
        ry = np.array([[math.cos(t), 0, math.sin(t)], [0, 1, 0], [-math.sin(t), 0, math.cos(t)]])
        assert np.allclose(ry @ u, [0, 0, -1], atol=1e-6)
        piv = parts[f]["pivot"].copy()
        piv[1] = y - (rp.placements(parts)[1][parts[f]["parent"]][1])
        nm, parent, *_ = rp.PART.unpack(parts[f]["raw"])
        parts[f]["raw"] = rp.PART.pack(nm, parent, *piv, *mat_quat(ry))
        nm, parent, *_ = rp.PART.unpack(parts[a]["raw"])
        parts[a]["raw"] = rp.PART.pack(nm, parent, 0.0, -0.1, 0.0, 0.0, 0.0, 0.0, 1.0)
    rp.save(mesh, parts, ranges, verts, idx)


# The four hydraulic hoses from the hull's nose to the blade's back were drawn in the hull's part, so they stood
# still while the blade lifted, tilted and pitched ("hoses that attach to the back of the blade that are not
# connected", the user 2026-12-15). They come out of the hull's part and are drawn again as the rig's [[hose]]
# rows between d5_body and d5_blade, through their own centrelines, as the game's dozer draws its hoses.
HOSE_RADIUS = 0.03


def rig_hoses(mesh, rig):
    import numpy as np
    import repaint as rp
    parts, ranges, verts, idx = rp.load(mesh)
    names = [p["name"] for p in parts]
    R, O = rp.placements(parts)
    body, blade, geo, seg = (names.index(n) for n in ("d5_body", "d5_blade", "d5_body_geo", "hose_segment"))
    rk = [k for k, r in enumerate(ranges) if r[0] == geo and r[3] > 300000]
    assert len(rk) == 1, rk
    pi, mat, i0, ic, v0 = ranges[rk[0]]
    t = idx[i0:i0 + ic].astype(np.int64).reshape(-1, 3) + v0
    p = verts["p"][t].astype(np.float64) @ R[pi].T + O[pi]
    cen = p.mean(1)
    col = verts["c"][t[:, 0], :3].astype(int)
    sel = np.nonzero((col.max(1) < 60) & (cen[:, 0] > 2.0) & (np.abs(cen[:, 1]) < 1.8) & (cen[:, 2] > 0.5) & (cen[:, 2] < 3.6))[0]
    w = p[sel]
    _, inv = np.unique(np.round(w.reshape(-1, 3), 4), axis=0, return_inverse=True)
    inv = inv.reshape(-1, 3)
    up = np.arange(inv.max() + 1)

    def root(x):
        while up[x] != x:
            up[x] = up[up[x]]
            x = up[x]
        return x
    for a, b in np.concatenate([inv[:, :2], inv[:, 1:]]):
        ra, rb = root(a), root(b)
        if ra != rb:
            up[ra] = rb
    lab = np.array([root(a) for a in inv[:, 0]])
    hoses = []
    for L in np.unique(lab):
        q = w[lab == L].reshape(-1, 3)
        if q[:, 0].max() > 3.6 and q[:, 0].min() < 3.05 and 500 < (lab == L).sum() < 700:
            hoses.append(L)
    assert len(hoses) == 4, "hoses: %d" % len(hoses)
    drop = np.zeros(len(t), bool)
    rows, shade = [], []
    for L in hoses:
        mine = sel[lab == L]
        drop[mine] = True
        shade.append(verts["c"][t[mine].reshape(-1), :3].mean(0))
        q = w[lab == L].reshape(-1, 3)
        A, B = q[np.argmin(q[:, 0])], q[np.argmax(q[:, 0])]
        d = (B - A) / np.linalg.norm(B - A)
        s = (q - A) @ d
        edges = np.linspace(s.min(), s.max(), 15)
        pts = [A] + [q[(s >= e0) & (s <= e1)].mean(0) for e0, e1 in zip(edges[:-1], edges[1:])] + [B]
        rows.append(np.array(pts))

    def inverse(i):
        m = np.eye(4)
        m[:3, :3], m[:3, 3] = R[i].T, -R[i].T @ O[i]
        return ", ".join("%.9g" % v for v in m.T.reshape(-1))         # column by column
    text = ""
    for pts in rows:
        text += ('\n[[hose]]\nanchors = ["d5_body", "d5_blade"]\npoints = [%s]\nweight_min = %.6f\nweight_max = %.6f\n'
                 'radius = %.3f\ninverse0 = [%s]\ninverse1 = [%s]\n'
                 % (", ".join("[%.4f, %.4f, %.4f]" % tuple(x) for x in pts), pts[0][0], pts[-1][0], HOSE_RADIUS,
                    inverse(body), inverse(blade)))
    # the segment the rig draws them with: the template's white, made the hoses' own black
    shade = np.mean(shade, 0).round().astype(np.uint8)
    for (qi, m, j0, jc, w0) in ranges:
        if qi == seg and jc:
            g = np.unique(idx[j0:j0 + jc].astype(np.int64) + w0)
            verts["c"][g, :3] = shade
    t_keep = (t[~drop] - v0).reshape(-1)
    out_idx, out_ranges, pos = [], [], 0
    for k, (qi, m, j0, jc, w0) in enumerate(ranges):
        if not jc:
            continue
        tri = t_keep if k == rk[0] else idx[j0:j0 + jc]
        out_idx.append(tri.astype(np.uint32))
        out_ranges.append([qi, m, pos, tri.size, w0])
        pos += tri.size
    rp.save(mesh, parts, out_ranges, verts, np.concatenate(out_idx))
    r = read(rig)
    assert "[[hose]]" not in r, rig
    write(rig, r.rstrip("\n") + "\n" + text)
    return int(drop.sum()), tuple(int(v) for v in shade)


# The blade's rams at a quarter of their speed (the user, 2026-12-15): lift, tilt and pitch.
BLADE_RAMS = ("lift_ram", "tilt_ram", "pitch_ram")
BLADE_SPEED = 0.25


def d11_item_edits(path):
    t = read(path)
    for ram in BLADE_RAMS:
        m = re.search(r'(\[\[ram\]\]\nname = "%s"\n(?:[^\[\n][^\n]*\n)*?rate_deg = )([0-9.]+)' % ram, t)
        assert m, "%s: %s rate" % (path, ram)
        t = t[:m.start(2)] + "%.4f" % (float(m.group(2)) * BLADE_SPEED) + t[m.end(2):]
    old = re.search(r'# the hose template[^\n]*\n(#[^\n]*\n)*leave_out = \["hose_segment"\]\n', t)
    assert old, path + " leave_out"
    t = t[:old.start()] + t[old.end():]
    tomllib.loads(t)
    write(path, t)


# The render script's half: each tick, the blade's balls as the bodies stand, in the push frame's item frame
# (+x left, +y up, +z forward, the bodies' origins as the item file has them), and each arm turned to point at its
# ball, the bar at the right arm's ball as that arm now stands.
PUSH_ARMS = """

-- ---------------------------------------------------------------------------------------------------------------
-- Big Dig: the push arms pinned to the blade. Each arm turns on its rear trunnion to keep its front ball on the
-- blade's as the blade tilts and pitches, and the cross bar on its hull clevis to keep its end on the right arm.
local bd_pf, bd_bl = machine.body("push_frame"), machine.body("blade")
local BL_O = vector.create(-0.0412, -0.3252, 3.7565)
local ARMS = {
	{ part = bdp("bd_arm_l"), pivot = vector.create(2.10, -0.189, -1.048), ball = vector.create(2.48, -0.33, 3.83) },
	{ part = bdp("bd_arm_r"), pivot = vector.create(-2.14, -0.189, -1.048), ball = vector.create(-2.56, -0.33, 3.83) },
}
local BAR = { part = bdp("bd_brace"), pin = vector.create(0.84, 0.425, 3.075), ball = vector.create(-1.93, -0.015, 3.52) }
-- Body:position() is not the file's origin (the v19/v20 log: the blade stood 2.3 m off), so only the bodies'
-- axes are read: the blade turns about its mount, a fixed point of the push frame, so a point of the blade stands
-- in the push frame at the mount plus the blade's turn relative to the frame applied to it.
local function bd_rel(q)
	local d = -bd_bl:right() * q.x + bd_bl:up() * q.y + bd_bl:forward() * q.z
	return vector.create(-vector.dot(d, bd_pf:right()), vector.dot(d, bd_pf:up()), vector.dot(d, bd_pf:forward()))
end
local function bd_on_blade(p)
	return BL_O + bd_rel(p - BL_O)
end
-- diagnostics for the log (temporary): parts found, turn errors, and the arms' angles beside the tilt
local DIAG = { said = 0, t = 0, last = nil }
print("bd_arms: parts", ARMS[1].part ~= nil, ARMS[2].part ~= nil, BAR.part ~= nil)
local function bd_say(...)
	if DIAG.said < 40 then DIAG.said += 1 print(...) end
end
local function bd_arms()
	local pitch_r = 0
	local got = {}
	for i, a in ARMS do
		local v0 = a.ball - a.pivot
		local v = bd_on_blade(a.ball) - a.pivot
		local pitch = math.deg(math.atan2(v.y, v.z) - math.atan2(v0.y, v0.z))
		local toe = math.deg(math.atan2(v.x, v.z) - math.atan2(v0.x, v0.z))
		if pitch ~= pitch or math.abs(pitch) > 30 then pitch, toe = 0, 0 end
		if a.part then
			local ok, err = pcall(function() a.part:turn(pitch, toe) end)
			if not ok then bd_say("bd_arms: turn error", i, tostring(err)) end
		end
		if i == 2 then pitch_r = pitch end
		got[i] = pitch
	end
	DIAG.t += 1
	if DIAG.t >= 60 and (DIAG.last == nil or math.abs(got[1] - DIAG.last) > 0.5) then
		DIAG.t, DIAG.last = 0, got[1]
		local ok, tl = pcall(machine.joint, "blade_mount.tilt")
		local rel = bd_rel(vector.create(1, 0, 0))
		bd_say(string.format("bd_arms: tilt %s  arm L %.2f R %.2f  blade x-axis in frame %.3f %.3f %.3f",
			if ok then string.format("%.2f", tl) else "?", got[1], got[2], rel.x, rel.y, rel.z))
	end
	if BAR.part then
		local p = math.rad(pitch_r)
		local r = BAR.ball - ARMS[2].pivot
		local b = ARMS[2].pivot + vector.create(r.x, r.y * math.cos(p) + r.z * math.sin(p), r.z * math.cos(p) - r.y * math.sin(p))
		local d0, d = BAR.ball - BAR.pin, b - BAR.pin
		local lift = math.deg(math.atan2(d.y, -d.x) - math.atan2(d0.y, -d0.x))
		pcall(function() BAR.part:turn(lift) end)
	end
end

local bd_render_arms = render
function render(dt)
	bd_render_arms(dt)
	bd_arms()
end
"""


def merge_d11():
    import build_bigdig_d11 as b
    m = "bigdig_d11"
    src, dst = os.path.join(YELLOW, m), os.path.join(OUT, m)
    shutil.copytree(src, dst)
    walk_tool = os.path.join(LOADER_TOOLS, "dt_walk.py")

    for f in ("bigdig_d11.mesh", "bigdig_d11_cd.mesh"):        # the U 915 is copied from the U below
        c = split_push_arms(os.path.join(dst, f))
        print("  %s: push arms %d + %d triangles, cross bar %d, apart" % (f, c["l"], c["r"], c["bar"]))
        hang_flaps_d11(os.path.join(dst, f))
        print("  %s: exhaust flaps hung over the forward-facing outlets" % f)
        n, shade = rig_hoses(os.path.join(dst, f), os.path.join(dst, f.replace(".mesh", "_rig.toml")))
        print("  %s: 4 blade hoses (%d triangles) drawn by the rig between hull and blade, colour %s" % (f, n, shade))
    print("  " + run([walk_tool, "rehash", os.path.join(dst, "bigdig_d11.mesh"), os.path.join(dst, "bigdig_d11.walk.toml")]))
    rs = os.path.join(dst, "bigdig_d11_render.luau")
    write(rs, read(rs) + PUSH_ARMS)

    # the CD: its tracks are 915 mm in the item file; draw them so
    cd_mesh = os.path.join(dst, "bigdig_d11_cd.mesh")
    print("  CD shoes drawn 915 mm wide (%d vertices)" % b.widen_shoes(cd_mesh, 0.915))
    print("  " + run([walk_tool, "rehash", cd_mesh, os.path.join(dst, "bigdig_d11_cd.walk.toml")]))

    # the U on 915 mm shoes, from the yellow U, as the build makes it from the U
    u = read(os.path.join(dst, "bigdig_d11.toml"))
    built_u = tomllib.loads(read(os.path.join(BUILT, m, "bigdig_d11.toml")))
    built_w = tomllib.loads(read(os.path.join(BUILT, m, "bigdig_d11_u915.toml")))
    hull_u = next(x["mass"] for x in built_u["body"] if x["name"] == "hull")
    hull_w = next(x["mass"] for x in built_w["body"] if x["name"] == "hull")
    t = replace_once(u, "# Big Dig D11 U: ", "# Big Dig D11 U 915 mm Tracks: ", "u915 comment")
    t = replace_once(t, 'name = "Big Dig D11 CAT - U Blade"', 'name = "Big Dig D11 CAT - U Blade, 915 mm Tracks"', "u915 name")
    for k in ('file = "bigdig_d11.mesh"', 'walk = "bigdig_d11.walk.toml"', 'rig = "bigdig_d11_rig.toml"'):
        t = replace_once(t, k, k.replace("bigdig_d11", "bigdig_d11_u915"), "u915 " + k)
    t = replace_once(t, "mass = %d\n" % hull_u, "mass = %d\n" % hull_w, "u915 hull mass")
    t = replace_once(t, "\nwidth = 0.71\n", "\nwidth = 0.915\n", "u915 track width")
    tomllib.loads(t)
    write(os.path.join(dst, "bigdig_d11_u915.toml"), t)
    w_mesh = os.path.join(dst, "bigdig_d11_u915.mesh")
    shutil.copyfile(os.path.join(dst, "bigdig_d11.mesh"), w_mesh)
    print("  U 915 shoes drawn 915 mm wide (%d vertices)" % b.widen_shoes(w_mesh, 0.915))
    shutil.copyfile(os.path.join(dst, "bigdig_d11_rig.toml"), os.path.join(dst, "bigdig_d11_u915_rig.toml"))
    w_walk = os.path.join(dst, "bigdig_d11_u915.walk.toml")
    shutil.copyfile(os.path.join(dst, "bigdig_d11.walk.toml"), w_walk)
    print("  " + run([walk_tool, "rehash", w_mesh, w_walk]))
    print("  " + run([os.path.join(HERE, "render_shop.py"), w_mesh, os.path.join(dst, "bigdig_d11_u915.jpg"), "--flu",
                      "--rig", os.path.join(dst, "bigdig_d11_u915_rig.toml"), "--yaw", "35", "--pitch", "24",
                      "--leave", "hose_segment"], isolated=False))
    for jpg in ("bigdig_d11_cd.jpg",):                      # the CD's picture, with its wide shoes now
        print("  " + run([os.path.join(HERE, "render_shop.py"), cd_mesh, os.path.join(dst, jpg), "--flu",
                          "--rig", os.path.join(dst, "bigdig_d11_cd_rig.toml"), "--yaw", "35", "--pitch", "24",
                          "--leave", "hose_segment"], isolated=False))

    mt = os.path.join(dst, "mod.toml")
    t = read(mt)
    t = replace_once(t, '[[item]]\nid = "bigdig_d11_cd"', '[[item]]\nid = "bigdig_d11_u915"\nfile = "bigdig_d11_u915.toml"\n\n'
                     '[[item]]\nid = "bigdig_d11_cd"', "mod.toml items")
    write(mt, t)
    set_version(mt, VERSIONS[m])
    for f in ("bigdig_d11.toml", "bigdig_d11_cd.toml", "bigdig_d11_u915.toml"):
        d11_item_edits(os.path.join(dst, f))
    print("  blade rams at %d%% speed; hose template drawn" % (BLADE_SPEED * 100))


def merge_988():
    m = "bigdig988"
    src, dst = os.path.join(YELLOW, m), os.path.join(OUT, m)
    shutil.copytree(src, dst)
    for f in ("bigdig988_step.luau", "bigdig988_big_step.luau"):
        # the build's step scripts (the yellow ones were the v10 build's, with the timing prints)
        shutil.copyfile(os.path.join(BUILT, m, f), os.path.join(dst, f))
    # dash gauges and the model's own front wiper (tools/dash988.py, the user's 2026-12-14 asks)
    import dash988
    sweep = None
    n = remove_side_blocks(os.path.join(dst, "bigdig988_big.mesh"))
    print("  bigdig988_big: bucket side blocks removed (%d triangles)" % n)
    for item in ("bigdig988", "bigdig988_big"):
        mesh = os.path.join(dst, item + ".mesh")
        turn_stack(mesh, item)
        info = dash988.edit(mesh, mesh)
        sweep = info["sweep"]
        print("  %s: dash gauges (%d face triangles), front wiper sweep %.1f deg" % (item, info["face_tris"], sweep))
    cab = os.path.join(dst, "bigdig988_cab.luau")
    t = read(cab)
    t = replace_once(t, "local SWEEP = { 105, 160 }", "local SWEEP = { %.1f, 160 }" % sweep, cab)
    t = replace_once(t, "\tfor i, w in wipers do turn(w, s * SWEEP[i]) end\n",
                     "\tfor i, w in wipers do turn(w, s * SWEEP[i]) end\n"
                     "\tturn(wblade, -s * SWEEP[1])          -- the blade stays upright, a pantograph\n", cab)
    t = replace_once(t, "local hornb = part(\"cab_horn_btn\")\n",
                     "local hornb = part(\"cab_horn_btn\")\nlocal wblade = part(\"bd_wiper_fb\")\n", cab)
    write(cab, t + GAUGES_988)
    # horn: the user's La Bamba horn (their MP3, decoded by Windows' media transcoder to
    # La-Bamba-Musical-Car-Horn.wav), at its own pitch
    write_mono(os.path.join(ROOT, "La-Bamba-Musical-Car-Horn.wav"), os.path.join(dst, "LaBambaHorn.wav"), trim=True)
    import wave
    with wave.open(os.path.join(dst, "LaBambaHorn.wav")) as w:
        length = w.getnframes() / w.getframerate()
    os.remove(os.path.join(dst, "horn_2.wav"))
    for item in ("bigdig988", "bigdig988_big"):
        p = os.path.join(dst, item + ".toml")
        # on the game's own Horn key (no `control`), so it sounds from the pad too (the user, 2026-12-14)
        t, n = re.subn(r'\[\[horn\]\]\ncontrol = "horn"\nfile = "horn_2.wav"\nrelease_s = [\d.]+\npitch = [\d.]+\n',
                       '[[horn]]\nfile = "LaBambaHorn.wav"\nrelease_s = %.2f\n' % (length - 0.1), read(p))
        assert n == 1, p
        t, n = re.subn(r'\[\[control\]\]\nname = "horn"\n(?:[a-z_]+ = .*\n)+\n', "", t)
        assert n == 1, p
        tomllib.loads(t)
        write(p, t)
    print("  horn: LaBambaHorn.wav, %.2f s" % length)
    # the Rock's model is 16.36 MB even welded, over the game's 16 MB: its bucket (22 872 triangles, the
    # only difference from the Big Bucket's model, which fits) is simplified on an 8 mm grid (the user's
    # choice, 2026-12-14), about 12 000 triangles left and no visible change; 15.95 MB welded
    import simplify_part
    b, a = simplify_part.simplify(os.path.join(dst, "bigdig988.mesh"), os.path.join(dst, "bigdig988.mesh"), "bucket", 0.008)
    print("  Rock bucket simplified: %d -> %d triangles" % (b, a))
    set_version(os.path.join(dst, "mod.toml"), VERSIONS[m])


WELD = (1e-3, 2e-2)          # weld_mesh tolerances: 1 mm, ~1 deg of normal; nothing drawn differently


def weld_all(dst):
    """The yellow meshes are 17.7-20.2 MB and the game takes at most 16 MB a .mesh: weld each, then
    rehash its walk surface (the hash is of the mesh bytes)."""
    import weld_mesh
    for f in sorted(os.listdir(dst)):
        if not f.endswith(".mesh"):
            continue
        mesh = os.path.join(dst, f)
        before, after, size = weld_mesh.weld(mesh, mesh, *WELD)
        ok = size <= weld_mesh.LIMIT
        print("  %s: %d -> %d vertices, %.2f MB%s" % (f, before, after, size / 2 ** 20, "" if ok else "  OVER 16 MB"))
        walk = os.path.join(dst, f[:-5] + ".walk.toml")
        if os.path.isfile(walk):
            print("  " + run([os.path.join(LOADER_TOOLS, "dt_walk.py"), "rehash", mesh, walk]))


def main():
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)
    for name, f in (("bigdig395", merge_395), ("bigdig_d11", merge_d11), ("bigdig988", merge_988)):
        print(name)
        f()
        flap_only_running(os.path.join(OUT, name))
        for item in os.listdir(os.path.join(OUT, name)):
            if item.endswith(".toml") and item != "mod.toml" and not item.endswith(("_rig.toml", ".walk.toml")):
                add_inside(os.path.join(OUT, name, item), INSIDE[name])
        if name in AUTHORS:
            set_author(os.path.join(OUT, name, "mod.toml"), AUTHORS[name])
        weld_all(os.path.join(OUT, name))
        r = subprocess.run([sys.executable, "-I", os.path.join(LOADER_TOOLS, "dt_check.py"), os.path.join(OUT, name)],
                           capture_output=True, text=True)
        print("  " + (r.stdout + r.stderr).strip().replace("\n", "\n  "))
    print("merged into %s" % OUT)


if __name__ == "__main__":
    main()
