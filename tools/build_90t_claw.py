"""The 90t rock claw (item t90_rock_claw of bigdig_90t_tools): the kit's example rock claw, its rotor and jaws 1.5x.

Usage: python tools/build_90t_claw.py <bigdig_90t_tools folder>   (after build_90t_tools.py; adds the item)

The adapter frame keeps the S70 standard's size, so its boxes stand as the game's claw's do in any coupler and do
not jam it once let go; the rotor, both jaws, their rams and the catch are scaled S about the rotor's turning joint,
masses S^3, ram ratings S^4 and inertias S^5. The jaws and the turn are on their own keys (B + left stick on a pad, as the game's claw,
C / V and E / Q on the keyboard), with the boom float moved off B.
"""
import os, re, sys, tomllib

sys.path.insert(0, os.path.dirname(__file__))
import mesh_io

S = 1.5
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EX = os.path.join(ROOT, "reference", "dirt_town_mods_zip_20261220", "examples", "crawler_excavator")
out = sys.argv[1]
src = tomllib.load(open(os.path.join(EX, "rock_claw.toml"), "rb"))
TURN = (0.0, 0.0, 0.36)                     # the turn joint, item frame
TURN_M = (0.0, 0.339, 0.36)                 # the same in the model's frame (item = Rz180(model) + [0, 0.339, 0])


def g(v):
    s = ("%.5f" % (round(v, 5) + 0.0)).rstrip("0")
    s = s + "0" if s.endswith(".") else s
    return "0.0" if s == "-0.0" else s


def vec(v):
    return "[" + ", ".join(g(c) for c in v) + "]"


# v9: the masses. Scaled S^3 (rotor 1350, jaws 1181 and 844 kg) on the 900 kg frame, 3.4 t hung on the turn and jaw
# hinges below a 2 t frame and coupler, the claw bounced and wiggled on the stick. The weight now sits more in the
# frame, which is pinned rigid in the coupler, and less out on the hinges, about 4.1 t in all as before.
MASS = {"frame": 1800, "rotor": 900, "jaw_a": 800, "jaw_b": 570}


def sp(p):
    return [TURN[i] + S * (p[i] - TURN[i]) for i in range(3)]


rows = ['name = "90t rock claw"', "",
        "# A 90 t class rock claw: the kit's example claw (the game's), its rotor and jaws 1.5x on the S70 adapter.",
        "# Made by tools/build_90t_claw.py.", ""]
for b in src["body"]:
    big = b["name"] != "frame"
    rows += ["[[body]]", 'name = "%s"' % b["name"], 'part = "%s"' % b["part"]]
    if "origin" in b:
        rows.append("origin = %s" % vec(sp(b["origin"]) if big else b["origin"]))
    rows.append("mass = %d" % MASS[b["name"]])
    # v10: no sleeps/solver/damping: a bearing body is built as a soil tool (40/8 steps, never asleep) and refuses them
    if "center_of_mass" in b:
        rows.append("center_of_mass = %s" % vec(b["center_of_mass"]))
    rows.append("bears = { edge = %s }" % g(b["bears"]["edge"] * (S if big else 1.0)))
    if "grip_friction" in b:
        rows.append("grip_friction = %s" % g(b["grip_friction"]))
    rows.append("tool_coat = true")
    rows.append("shape = [")
    for sh in b["shape"]:
        box = [c * S for c in sh["box"]] if big else sh["box"]
        at = sp(sh["at"]) if big else sh["at"]
        extra = ", rot_deg = %s" % vec(sh["rot_deg"]) if "rot_deg" in sh else ""
        extra += ", grains = true" if sh.get("grains") else ""
        rows.append("  { box = %s, at = %s%s }," % (vec(box), vec(at), extra))
    rows += ["]", ""]
rows += ["[s_pins]", "stand_deg = %s" % g(src["s_pins"]["stand_deg"]),
         "pins = [%s]" % ", ".join(vec(p) for p in src["s_pins"]["pins"]), ""]
for j in src["joint"]:
    rows += ["[[joint]]"] + ['%s = "%s"' % (k, j[k]) for k in ("name", "kind", "parent", "child")]
    rows.append("at = %s" % vec(sp(j["at"]) if j["child"] != "rotor" else j["at"]))
    rows.append("axis = %s" % vec(j["axis"]))
    for k in ("min_deg", "max_deg"):
        if k in j:
            rows.append("%s = %s" % (k, g(j[k])))
    if j.get("turns"):
        rows.append("turns = true")
    rows.append("")
for r in src["ram"]:
    rows += ["[[ram]]", 'name = "%s"' % r["name"], 'joint = "%s"' % r["joint"], 'ask = "%s"' % r["ask"],
             "rate_deg = %s" % g(r["rate_deg"])]
    if "relief" in r:
        rows.append("relief = %d" % round(r["relief"] * S ** 4))
    else:
        rows += ["force = %d" % round(r["force"] * S ** 3), "lever = %s" % g(r["lever"] * S)]
    # v9: the rams damped at 3 times critical (the kit's large loader's bracket is at 8): the jaws' weight sits far out
    rows += ["inertia = %s" % g(r["inertia"] * S ** 5), "damping = 3", ""]
c = src["catch"]
rows += ["[catch]", 'on = "%s"' % c["on"], "jaws = [%s]" % ", ".join('"%s"' % x for x in c["jaws"]),
         "mass = %d" % round(c["mass"] * S ** 3), "grip_lead = %s" % g(c["grip_lead"]), "grip_s = %s" % g(c["grip_s"]),
         "bridge_m = %s" % g(c["bridge_m"] * S), "squeeze_share = %s" % g(c["squeeze_share"]), ""]
rows += ['''[[control]]
name = "jaws"
label = "Claw jaws"
kind = "axis"
ends = ["open", "close"]
like = "excavator.thumb"           # the game excavator's Thumb row: O / U, set on its Controls page

[[control]]
name = "turn"
label = "Claw turn"
kind = "axis"
ends = ["left", "right"]
like = "excavator.rotator_turn"    # the game excavator's Tiltrotator turn row: E / Q
''']
m = src["model"]
rows += ["[model]", 'file = "t90_rock_claw.mesh"', 'coarse = "t90_rock_claw.coarse"', 'rig = "t90_rock_claw_rig.toml"',
         "rot_deg = %s" % vec(m["rot_deg"]), "offset = %s" % vec(m["offset"]),
         "color = [0.20, 0.21, 0.22]", "trim = [0.33, 0.34, 0.37]", ""]
open(os.path.join(out, "t90_rock_claw.toml"), "w", encoding="utf-8", newline="\n").write("\n".join(rows))

# the model: the rotor and what hangs from it scaled S about the rotor's origin (the turning joint)
mesh = mesh_io.read_mesh(os.path.join(EX, "rock_claw.mesh"))
names = [p[0] for p in mesh["parts"]]
rotor = names.index("claw_rotor")
under = {rotor}
for i, p in enumerate(mesh["parts"]):
    if p[1] in under:
        under.add(i)
assert mesh["parts"][rotor][2] == [0.0, 0.339, 0.36] or abs(mesh["parts"][rotor][2][1] - 0.339) < 1e-5
import struct
parts = [list(p) for p in mesh["parts"]]
for i in under:
    if i != rotor:
        parts[i][2] = [c * S for c in parts[i][2]]
verts = []
for (part, _, _), v in zip(mesh["prims"], mesh["verts"]):
    b = bytearray(v)
    if part in under:
        for j in range(0, len(b), 28):
            x, y, z = struct.unpack_from("<3f", b, j)
            struct.pack_into("<3f", b, j, x * S, y * S, z * S)
    verts.append(bytes(b))
mesh_io.write_mesh(os.path.join(out, "t90_rock_claw.mesh"), dict(parts=parts, prims=mesh["prims"], verts=verts, idx=mesh["idx"]))
open(os.path.join(out, "t90_rock_claw_rig.toml"), "w", encoding="utf-8", newline="\n").write(
    open(os.path.join(EX, "rock_claw_rig.toml"), encoding="utf-8").read())

man = open(os.path.join(out, "mod.toml"), encoding="utf-8").read()
if "t90_rock_claw" not in man:
    man = man.rstrip("\n") + '\n\n[[item]]\nid = "t90_rock_claw"\nfile = "t90_rock_claw.toml"\n'
    open(os.path.join(out, "mod.toml"), "w", encoding="utf-8", newline="\n").write(man)
print("ok claw", out)
