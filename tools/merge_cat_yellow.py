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
      bigdig_d11_u915 made from the yellow U the way the build makes it from the U.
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
VERSIONS = {"bigdig395": 17, "bigdig_d11": 17, "bigdig988": 21}     # above the yellow packages' 12, 14, 16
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
    set_version(os.path.join(dst, "mod.toml"), VERSIONS[m])


def merge_d11():
    import build_bigdig_d11 as b
    m = "bigdig_d11"
    src, dst = os.path.join(YELLOW, m), os.path.join(OUT, m)
    shutil.copytree(src, dst)
    walk_tool = os.path.join(LOADER_TOOLS, "dt_walk.py")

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


def merge_988():
    m = "bigdig988"
    src, dst = os.path.join(YELLOW, m), os.path.join(OUT, m)
    shutil.copytree(src, dst)
    for f in ("bigdig988_step.luau", "bigdig988_big_step.luau"):
        # the build's step scripts (the yellow ones were the v10 build's, with the timing prints)
        shutil.copyfile(os.path.join(BUILT, m, f), os.path.join(dst, f))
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
