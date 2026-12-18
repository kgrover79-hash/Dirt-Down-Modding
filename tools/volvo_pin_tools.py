r"""Volvo EC950E v28: no quick coupler, the tools pinned on.

The friend's mod hung its GP bucket and grapple rake, attachments of their own, on a quick coupler. Here the coupler's
steel is taken out of the model and each tool is a body of the machine on the stick's bucket pin, as a pin-on bucket is:
two machines at the station, the EC950E with its GP bucket and the EC950E with its grapple rake.

  * the model: one mesh, volvo_ec950e_gp.mesh, the excavator's with the coupler's triangles dropped and the bucket's
    and the rake's meshes hung under the coupler's node (the bucket pin, which the rocker linkage still drives) as
    tool_bucket and tool_rake; each item leaves the other tool out (leave_out_named).
  * each tool sits back by the coupler's depth: its hook bar, where the coupler held it, on the bucket pin.
  * the items: volvo_ec950e_gp.toml with the bucket, volvo_ec950e_gp_rake.toml with the rake; the coupler body, the
    [bracket], the lock control and the curl ram's hung_reach go, and the clonk is the arm's (not `pinned`).
  * the attachment items leave mod.toml.

Reads the repo's v27 files (run once on them; it refuses files already converted). Then run mod_walk and mod_coarse.
Run:  python tools\volvo_pin_tools.py
"""
import os, re, shutil, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mesh_io  # noqa: E402

D = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "repo", "mods", "volvo_ec950e_fuel")
PIN = (0.0, 2.731, 12.439252)            # the bucket pin, the coupler's origin, item frame
HOOK_OFFSET = (0.0, -0.0998, 0.5663)     # the tools' [hooks] offset: their origin in the coupler's frame as they hung
HOOK_BAR = (0.0, -0.25, 0.45)            # their hook bar in the coupler's frame
TOOL_O = tuple(o - b for o, b in zip(HOOK_OFFSET, HOOK_BAR))       # the tool's origin from the pin, its bar on the pin
SHIFT = tuple(p + t for p, t in zip(PIN, TOOL_O))                  # tool frame -> item frame


def read(name):
    return open(os.path.join(D, name), encoding="utf-8", newline="").read()


def write(name, text):
    open(os.path.join(D, name), "w", encoding="utf-8", newline="").write(text)


def fmt(v):
    return "[%s]" % ", ".join(("%.6f" % x).rstrip("0").rstrip(".") if abs(x) > 1e-9 else "0.0" for x in v)


def shift_at(text):
    """Every `at = [x, y, z]` in a shape, cut face or recovery row moved into the item frame."""
    def one(m):
        v = [float(x) for x in m.group(1).split(",")]
        return "at = " + fmt([a + s for a, s in zip(v, SHIFT)])
    return re.sub(r"at = \[([^\]]+)\]", one, text)


def tool_shapes(block):
    """A tool item's shape list with each shape placed in the item frame: an `at` moved, or one added where the shape
    has none (a profile about the tool's origin)."""
    out = []
    for line in block.split("\n"):
        s = line.lstrip()
        if s.startswith("{"):
            if "at = [" in s.split("}")[0]:
                line = shift_at(line)
            else:
                line = line.replace("{ ", "{ at = %s, " % fmt(SHIFT), 1)
        out.append(line)
    return "\n".join(out)


def tool_parts(item_text, body):
    """From a tool item: its body's mass and cut, its shape list, and its recovery rows, all in the item frame."""
    m = re.search(r"\[\[body\]\]\n(.*?)\n\n", item_text, re.S)
    b = m.group(1)
    cut = re.search(r"^cut = .*$", b, re.M).group(0)
    shapes = re.search(r"^shape = \[\n.*?\n\]", b, re.S | re.M).group(0)
    rec = [shift_at(blk.strip()) for blk in item_text.replace("\r\n", "\n").split("\n\n") if blk.strip().startswith("[[recovery]]")]
    return shift_at(cut), tool_shapes(shapes), rec


def merge_mesh():
    gp = mesh_io.read_mesh(os.path.join(D, "volvo_ec950e_gp.mesh"))
    names = [p[0] for p in gp["parts"]]
    if "tool_bucket" in names:
        sys.exit("volvo_pin_tools: the mesh is already converted")
    coupler = names.index("coupler")
    # the coupler's own steel out; its node stays, the pin the tools turn about (with link_pin, the rocker link's end)
    keep = [i for i, p in enumerate(gp["prims"]) if p[0] != coupler]
    dropped = sum(len(gp["idx"][i]) // 3 for i in range(len(gp["prims"])) if i not in keep)
    for k in ("prims", "verts", "idx"):
        gp[k] = [gp[k][i] for i in keep]
    # the empty `bucket` node the model carried under the coupler becomes tool_bucket; tool_rake beside it
    b = names.index("bucket")
    gp["parts"][b] = ["tool_bucket", coupler, list(TOOL_O), [0.0, 0.0, 0.0, 1.0]]
    gp["parts"].append(["tool_rake", coupler, list(TOOL_O), [0.0, 0.0, 0.0, 1.0]])
    r = len(gp["parts"]) - 1
    for fname, part in (("volvo_ec950e_bucket.mesh", b), ("volvo_ec950e_rake.mesh", r)):
        t = mesh_io.read_mesh(os.path.join(D, fname))
        assert len(t["parts"]) == 1 and t["parts"][0][2] == [0, 0, 0], fname
        for p, v, i in zip(t["prims"], t["verts"], t["idx"]):
            gp["prims"].append([part, p[1], p[2]])
            gp["verts"].append(v)
            gp["idx"].append(i)
    n = mesh_io.write_mesh(os.path.join(D, "volvo_ec950e_gp.mesh"), gp)
    print("mesh: coupler's %d triangles dropped, bucket and rake hung on the pin at %s, %d bytes" % (dropped, fmt(TOOL_O), n))


TOOL_BODY = '''# v28: no quick coupler. The {what} is pinned straight on the stick's bucket pin, as a pin-on {what} is, its hook bar
# (where the coupler held it) on the pin, and the rocker linkage curls it. A cutting body, so no `solver` or `sleeps` (the game's own).
[[body]]
name = "{body}"
part = "coupler"
origin = {pin}
mass = {mass}
inertia = "shapes"
{cut}
{shapes}
'''


def item(gp_text, body, what, mass, cut, shapes, recovery, leave, walk, title, coarse):
    t = gp_text
    if 'name = "coupler"' not in t:
        sys.exit("volvo_pin_tools: volvo_ec950e_gp.toml is already converted")
    t = t.replace('name = "Volvo EC950E (fuel)"', 'name = "%s"' % title, 1)
    # the coupler body -> the tool
    t = re.sub(r"# The quick coupler: the bracket the bucket.*?\nshape = \[\{ box = \[0\.3, 0\.15, 0\.15\][^\n]*\n",
               TOOL_BODY.format(what=what, body=body, pin=fmt(PIN), mass=mass, cut=cut, shapes=shapes), t, count=1, flags=re.S)
    t = t.replace('child = "coupler"', 'child = "%s"' % body, 1)
    # the curl ram: no coupler, nothing hung; the game works its inertia out from the tool it turns
    t = t.replace('inertia = 324          # the coupler\'s 900 kg x 0.36, as the game\'s loader curl; the bucket is added below\n'
                  'hung_reach = 1.6       # the pinned bucket and its load carried 1.6 m out from the coupler pin (its centre of mass)\n',
                  "# v28: no inertia or hung_reach: the tool is a body of the machine now, the game works it out from it\n", 1)
    t = t.replace("damping = 8.0          # as the game's loader bracket: steadies the bucket hanging well out from the pin",
                  "damping = 8.0          # steadies the tool well out from the pin", 1)
    # the lock control and the bracket go
    t = re.sub(r"\[\[control\]\]\nname = \"lock\"\n.*?assist_s = 0\.5\n",
               "# v28: no quick coupler, so no attachment lock and no [bracket]: the tool is pinned on.\n" +
               "".join(r + "\n\n" for r in recovery), t, count=1, flags=re.S)
    t = t.replace("# ---- v13: quick coupler, tow lugs, things that swing in the cab", "# ---- v13: tow lugs, things that swing in the cab", 1)
    # the clonk: the arm's, rung by bangs on the arm and the tool, no longer a bracket's pinned bucket
    k0 = t.index("[[klonk]]")
    k1 = t.index("\n\n", k0)
    klonk = t[k0:k1].split("\n")
    klonk = [l for l in klonk if not re.match(r"(pinned|wiggles|wiggle_gain|wiggle_pitch|slams|slam_gain|slam_pitch) =", l)]
    klonk.insert(2, 'bangs = ["boom", "stick", "%s"]   # v28: the arm\'s klonk (no bracket to pin a bucket), rung by bangs on these' % body)
    t = t[:k0] + "\n".join(klonk) + t[k1:]
    # the model: this item draws its own tool and leaves the other out
    t = t.replace('walk = "volvo_ec950e_gp.walk.toml"', 'walk = "%s"' % walk, 1)
    t = t.replace('coarse = "volvo_ec950e_gp.coarse"    # the far copy, made by tools/mod_coarse.py from this .mesh',
                  'coarse = "%s"    # the far copy, made by tools/mod_coarse.py from this .mesh' % coarse, 1)
    t = t.replace('lit = ["cab_scr"]                    # the two screens draw self-lit',
                  'lit = ["cab_scr"]                    # the two screens draw self-lit\n'
                  'leave_out = ["%s"]   # v28: both tools hang on the pin in the one model; this machine draws its own' % leave, 1)
    return t


def main():
    gp = read("volvo_ec950e_gp.toml")
    bcut, bshapes, brec = tool_parts(read("volvo_ec950e_bucket.toml"), "bucket")
    rcut, rshapes, rrec = tool_parts(read("volvo_ec950e_rake.toml"), "rake")
    nl = "\r\n" if "\r\n" in gp else "\n"
    gp = gp.replace("\r\n", "\n")
    bucket = item(gp, "bucket", "bucket", "4600   # the spec GP bucket's 4.6 t", bcut, bshapes, brec, "tool_rake",
                  "volvo_ec950e_gp.walk.toml", "Volvo EC950E (fuel)", "volvo_ec950e_gp.coarse")
    rake = item(gp, "rake", "grapple rake", "2600   # the rake's 1.7 t and the 0.9 t coupler it hung on: the same weight out at the pin as before",
                rcut, rshapes, rrec, "tool_bucket", "volvo_ec950e_gp_rake.walk.toml", "Volvo EC950E grapple rake (fuel)",
                "volvo_ec950e_gp_rake.coarse")
    merge_mesh()
    write("volvo_ec950e_gp.toml", bucket.replace("\n", nl))
    write("volvo_ec950e_gp_rake.toml", rake.replace("\n", nl))
    man = read("mod.toml")
    mnl = "\r\n" if "\r\n" in man else "\n"
    man = man.replace("\r\n", "\n")
    man = re.sub(r"version = \d+", "version = 28", man, count=1)
    man = man.replace('[[item]]\nid = "volvo_ec950e_fuel_bucket"\nfile = "volvo_ec950e_bucket.toml"\n',
                      '[[item]]\nid = "volvo_ec950e_gp_rake_fuel"\nfile = "volvo_ec950e_gp_rake.toml"\n', 1)
    man = man.replace('\n[[item]]\nid = "volvo_ec950e_fuel_rake"\nfile = "volvo_ec950e_rake.toml"\n', "\n", 1)
    write("mod.toml", man.replace("\n", mnl))
    shutil.copyfile(os.path.join(D, "volvo_ec950e_fuel_rake.jpg"), os.path.join(D, "volvo_ec950e_gp_rake_fuel.jpg"))
    print("items: volvo_ec950e_gp.toml (bucket), volvo_ec950e_gp_rake.toml (rake); tool origin %s from the pin, shapes moved by %s"
          % (fmt(TOOL_O), fmt(SHIFT)))


if __name__ == "__main__":
    main()
