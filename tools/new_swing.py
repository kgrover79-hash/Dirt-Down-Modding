"""Move an excavator mod onto the game's swing of the 2026-12-20 build.

Before that build a hinge stopped at +-175 deg, so our excavators turned the house on five chained
hinges through four hidden "ring" bodies. The 2026-12-20 build has the game excavator's own swing for
mods: one hinge with `turns = true` (it turns for ever, read in -180..180) and a ram `brake` (let go,
the ram slows the house at its relief, then the brake holds it where it stopped).

This rewrites a FINISHED mod folder in place (toml, walk and scripts), so it works on the yellow
packages, the fuel copies and the friend's machines alike:
  * the ring bodies go; their mass goes into the frame (its centre of mass moved to match), so the
    machine weighs what it did;
  * the chained joints become one `turns = true` hinge, frame to house, under the first joint's name;
  * the chained rams become one ram on it, at the house's old top speed, with the old relief, a
    `brake`, and the game working out its inertia (the old per-ring figure no longer applies);
  * walk files' body numbers after the rings are moved down;
  * the step/cab/render scripts drive and read the one ram/joint.

Usage: python tools/new_swing.py <mod folder> <kind> <new version>
  kind: 395 | volvo | pc900
"""
import re
import sys
from pathlib import Path

KINDS = {
    # rings, chained joints (first kept), chained rams (first kept), how the house speed adds up
    "395": dict(rings=["slew_ring", "slew_ring2", "slew_ring3", "slew_ring4"],
                joints=["slew_joint", "slew3_joint", "slew4_joint", "slew5_joint", "slew2_joint"],
                rams=["slew_ram", "slew3_ram", "slew4_ram", "slew5_ram", "slew2_ram"],
                speed="sum"),
    "volvo": dict(rings=["slew_ring", "slew_ring2", "slew_ring3", "slew_ring4"],
                  joints=["slew_joint", "slew3_joint", "slew4_joint", "slew5_joint", "slew2_joint"],
                  rams=["slew_ram", "slew3_ram", "slew4_ram", "slew5_ram", "slew2_ram"],
                  speed="sum"),
    # the PC900's script hands the swing from ring to ring, so the house turns at one ram's rate
    "pc900": dict(rings=["ring0", "ring1", "ring2", "ring3"],
                  joints=["swing0", "swing1", "swing2", "swing3", "swing4"],
                  rams=["swing0_ram", "swing1_ram", "swing2_ram", "swing3_ram", "swing4_ram"],
                  speed="one"),
}
BRAKE = 10000000      # N m, the most the game takes: holds a heavy house on a slope and under a load


def blocks(text):
    """Split a toml file into blocks, each starting at a [table] or [[array]] header line."""
    out, cur = [], []
    for line in text.splitlines(keepends=True):
        if re.match(r"^\[", line) and cur:
            out.append(cur)
            cur = []
        cur.append(line)
    out.append(cur)
    return out


def header(b):
    return b[0].strip()


def name_of(b):
    for line in b:
        m = re.match(r'^name\s*=\s*"([^"]+)"', line)
        if m:
            return m.group(1)
    return None


def value(b, key):
    for line in b:
        m = re.match(r"^%s\s*=\s*([^#\n]+)" % re.escape(key), line)
        if m:
            return m.group(1).strip()
    return None


def drop_keys(b, keys):
    return [l for l in b if not any(re.match(r"^%s\s*=" % re.escape(k), l) for k in keys)]


def vec(s):
    return [float(x) for x in s.strip("[] ").split(",")]


def fmt(x):
    return ("%.6f" % x).rstrip("0").rstrip(".")


def convert_toml(path: Path, kind: str):
    k = KINDS[kind]
    text = path.read_text(encoding="utf-8")
    nl = "\r\n" if "\r\n" in text else "\n"
    bl = blocks(text.replace("\r\n", "\n"))
    bodies = [name_of(b) for b in bl if header(b) == "[[body]]"]
    if not all(r in bodies for r in k["rings"]):
        raise SystemExit(f"{path.name}: not a five-ring swing (bodies {bodies})")
    ring_idx = sorted(bodies.index(r) for r in k["rings"])

    # the rings' mass and its centre
    ring_m, ring_my = 0.0, [0.0, 0.0, 0.0]
    for b in bl:
        if header(b) == "[[body]]" and name_of(b) in k["rings"]:
            m = float(value(b, "mass"))
            c = vec(value(b, "center_of_mass") or value(b, "origin"))
            ring_m += m
            ring_my = [a + m * ci for a, ci in zip(ring_my, c)]

    first_joint = next(b for b in bl if header(b) == "[[joint]]" and name_of(b) == k["joints"][0])
    last_joint = next(b for b in bl if header(b) == "[[joint]]" and name_of(b) == k["joints"][-1])
    parent, child = value(first_joint, "parent").strip('"'), value(last_joint, "child").strip('"')
    at, axis = value(first_joint, "at"), value(first_joint, "axis")
    rams = [b for b in bl if header(b) == "[[ram]]" and name_of(b) in k["rams"]]
    rate = float(value(rams[0], "rate_deg"))
    house_rate = rate * len(rams) if k["speed"] == "sum" else rate
    relief = value(rams[0], "relief")
    damping = value(rams[0], "damping")

    out = []
    for b in bl:
        h, n = header(b), name_of(b)
        if h == "[[body]]" and n in k["rings"]:
            continue
        if h == "[[body]]" and n == parent:
            m0 = float(value(b, "mass"))
            m1 = m0 + ring_m
            com = value(b, "center_of_mass")
            new = []
            for line in b:
                if re.match(r"^mass\s*=", line):
                    line = f"mass = {fmt(m1)}   # was {fmt(m0)}; +{fmt(ring_m)} kg from the four swing rings (one turning hinge now)\n"
                elif com and re.match(r"^center_of_mass\s*=", line):
                    c0 = vec(com)
                    c1 = [(m0 * a + my) / m1 for a, my in zip(c0, ring_my)]
                    line = f"center_of_mass = [{', '.join(fmt(x) for x in c1)}]   # was {com}, with the rings' mass\n"
                new.append(line)
            out.append(new)
            continue
        if h == "[[joint]]" and n in k["joints"]:
            if n != k["joints"][0]:
                continue
            out.append([
                "[[joint]]\n",
                f'name = "{n}"\n',
                'kind = "hinge"\n',
                f'parent = "{parent}"\n',
                f'child = "{child}"\n',
                f"at = {at}\n",
                f"axis = {axis}\n",
                "turns = true             # the game's own slew ring: turns for ever (was five chained hinges)\n",
                "\n",
            ])
            continue
        if h == "[[ram]]" and n in k["rams"]:
            if n != k["rams"][0]:
                continue
            new = ["[[ram]]\n", f'name = "{n}"\n', f'joint = "{k["joints"][0]}"\n', 'pump = "pump"\n']
            ask = value(b, "ask")
            if ask:
                new.append(f"ask = {ask}\n")
            new.append(f"rate_deg = {fmt(house_rate)}   # the house's top speed, as the five rings gave together\n")
            new.append(f"relief = {relief}   # swing torque: let go, the house slows at this, as before\n")
            new.append(f"brake = {BRAKE}   # the game's swing brake: holds the house where it stops\n")
            if damping:
                new.append(f"damping = {damping}\n")
            new.append("\n")
            out.append(new)
            continue
        out.append(b)
    res = "".join("".join(b) for b in out)
    # the solver comments named the chained hinges; the settings still steady the arm
    res = res.replace("steadies the five chained swing hinges", "steadies the machine")
    path.write_text(res.replace("\n", nl), encoding="utf-8", newline="")
    return ring_idx, house_rate


def convert_walk(path: Path, ring_idx):
    text = path.read_text(encoding="utf-8")
    lo, n = ring_idx[0], len(ring_idx)

    def fix(m):
        i = int(m.group(2))
        if i in ring_idx:
            raise SystemExit(f"{path.name}: a hull rides ring body {i}")
        return f"{m.group(1)}{i - n if i > ring_idx[-1] else i}"

    path.write_text(re.sub(r"(?m)^(body\s*=\s*)(\d+)", fix, text), encoding="utf-8", newline="")


def sub1(path: Path, old, new, count=1):
    text = path.read_text(encoding="utf-8")
    if old not in text:
        raise SystemExit(f"{path.name}: expected text not found: {old!r}")
    path.write_text(text.replace(old, new, count), encoding="utf-8", newline="")


def convert_scripts(d: Path, kind: str):
    if kind in ("395", "volvo"):
        for f in d.glob("*_step.luau"):
            t = f.read_text(encoding="utf-8")
            if "local LIMIT = 175.0" not in t:
                continue
            sub1(f, 'local LIMIT = 175.0      -- each hinge\'s stop',
                 'local LIMIT = 1e9        -- one hinge that turns for ever (2026-12-20 build): no stop')
            nm = "NAMES" if kind == "395" else "NOMS"
            t = f.read_text(encoding="utf-8")
            t2 = re.sub(r'local %s = \{ "slew", "slew3", "slew4", "slew5", "slew2" \}' % nm,
                        'local %s = { "slew" }   -- one swing ram; the game brakes and holds the house' % nm, t)
            if t2 == t:
                raise SystemExit(f"{f.name}: swing ram list not found")
            f.write_text(t2, encoding="utf-8", newline="")
        for f in d.glob("*_cab.luau"):
            t = f.read_text(encoding="utf-8")
            t2 = re.sub(r'local SLEW = \{ "slew_joint"[^}]*\}', 'local SLEW = { "slew_joint" }', t)
            if t2 != t:
                f.write_text(t2, encoding="utf-8", newline="")
    elif kind == "pc900":
        w = d / "work.luau"
        sub1(w, "for i=4,0,-1 do", "for i=0,0,-1 do   -- one swing ram (2026-12-20 build: the hinge turns for ever)")
        sub1(w, "local room=173-math.sign(left)*machine.joint(s.id)", "local room=1e9   -- no stop on a turning hinge")
        a = d / "audio.luau"
        sub1(a, 'local joints={"raise","crowd","curl","swing0","swing1","swing2","swing3","swing4"}',
             'local joints={"raise","crowd","curl","swing0"}')
        sub1(a, "local speed=math.abs(angle-(previous[j] or angle))/dt",
             "local d=angle-(previous[j] or angle)\n"
             "        if d>180 then d-=360 elseif d<-180 then d+=360 end   -- the swing reads -180..180\n"
             "        local speed=math.abs(d)/dt")


def main():
    d, kind, version = Path(sys.argv[1]), sys.argv[2], int(sys.argv[3])
    items = []
    for t in sorted(d.glob("*.toml")):
        if t.name == "mod.toml" or t.name.endswith((".walk.toml", "_rig.toml")):
            continue
        if not any(f'"{r}"' in t.read_text(encoding="utf-8") for r in KINDS[kind]["rings"]):
            continue
        ring_idx, rate = convert_toml(t, kind)
        walk = t.with_name(t.stem + ".walk.toml")
        if walk.exists():
            convert_walk(walk, ring_idx)
        items.append(f"{t.name} ({fmt(rate)} deg/s)")
    convert_scripts(d, kind)
    mod = d / "mod.toml"
    mt = mod.read_text(encoding="utf-8")
    mt2 = re.sub(r"(?m)^version\s*=\s*\d+", f"version = {version}", mt, count=1)
    mod.write_text(mt2, encoding="utf-8", newline="")
    print(f"{d.name}: v{version}, " + ", ".join(items))


if __name__ == "__main__":
    main()
