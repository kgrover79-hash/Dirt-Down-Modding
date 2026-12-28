"""Seat the player's character ([[driver]]) in the 352, 395, 988 and concrete paver.

  python tools/add_driver.py <machine> <source mod folder> <output folder>

The game's sitting figure is life size and hangs from the seat's eye: its cushion lies 0.783 m under the eye and its hands
and feet go to marks of the model. These cabs are smaller than life, so the eye goes up and the seat cushion down until the
figure sits on it, and the marks the model lacks are added. Parts are only appended, so every part keeps its number."""
import math, os, re, shutil, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mesh_io

STICKS = '[{ part = "cab_stick_l", mark = "grip" }, { part = "cab_stick_r", mark = "grip" }]'
TRAVEL = '[{ part = "cab_travel_l", mark = "pad" }, { part = "cab_travel_r", mark = "pad" }]'
# the excavators' seat goes out of `inside`, so it is drawn from outside too, under the driver
INSIDE = ('inside = ["cab_"', 'inside = ["cab_lock", "cab_stick_", "cab_travel_", "cab_fittings", "cab_scr", "cab_grade_needle"')
MACHINES = {
    "bigdig352": dict(items=["bigdig352"], eye=(1.104147, 2.815, 0.911), drop=0.072, hands=STICKS, feet=TRAVEL, swap=INSIDE),
    "bigdig395": dict(items=["bigdig395", "bigdig395_mass"], eye=(1.275985, 3.140, 1.066), drop=0.086, hands=STICKS, feet=TRAVEL, swap=INSIDE),
    "bigdig988": dict(
        items=["bigdig988"], eye=(0.0, 2.75, -0.80), drop=0.10,
        hands='[\n  { part = "cab_stic", mark = "grip" },\n  { mark = "knob", ball = true, lift = 0.03, levers = [\n'
              '    { part = "cab_lever_lift", ask = "lift.value", ram = "boom_ram" },\n'
              '    { part = "cab_lever_tilt", ask = "tilt.value", ram = "curl_ram" },\n  ] },\n]',
        feet='[{ part = "cab_pedal_brake_l", mark = "pad" }, { part = "cab_pedal_throttle", mark = "pad", '
             'cross = { part = "cab_pedal_brake_r", mark = "pad", lift = 0.05 } }]',
        marks=[("cab_stic", "grip", (0, 0.060, 0.0)), ("cab_stic", "grip_up", (0, 0.160, 0.0)), ("cab_stic", "grip_back", (0.092, 0.064, -0.04)),
               ("cab_stic", "grip_thumb", (0, 0.105, 0.0)),
               ("cab_lever_lift", "knob", (0, 0.040, 0)), ("cab_lever_tilt", "knob", (0, 0.040, 0)),
               ("cab_pedal_throttle", "pad", (0, 0.095, 0.075)), ("cab_pedal_brake_r", "pad", (0.02, 0.095, 0.075)),
               ("cab_pedal_brake_l", "pad", (0.02, 0.095, 0.075))]),
    "concrete_paver": dict(items=["concrete_paver"], eye=(2.65, 1.99, 1.12), drop=0, hands=STICKS,
                           feet='[{ part = "cab_foot_l", mark = "pad" }, { part = "cab_foot_r", mark = "pad" }]', paver=True),
}


def box(mesh, part, slot, col, c, h, ax):
    v, idx = b"", []
    for a in range(3):
        for s in (1, -1):
            b, d = (a + 1) % 3, (a + 2) % 3
            n = [s * x for x in ax[a]]
            k = len(v) // 28
            for p, q in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                pt = [c[i] + s * h[a] * ax[a][i] + p * h[b] * ax[b][i] + q * h[d] * ax[d][i] for i in range(3)]
                v += struct.pack("<6f4B", *pt, *n, *col, 255)
            idx += [k, k + 1, k + 2, k, k + 2, k + 3] if s == 1 else [k, k + 2, k + 1, k, k + 3, k + 2]
    mesh["prims"].append([part, slot, None]); mesh["verts"].append(v); mesh["idx"].append(idx)


def change(name, src, out):
    m = MACHINES[name]
    if os.path.abspath(src) != os.path.abspath(out):
        shutil.copytree(src, out)
    for item in m["items"]:
        f = os.path.join(out, item + ".mesh")
        mesh = mesh_io.read_mesh(f)
        parts = mesh["parts"]
        ix = {p[0]: i for i, p in enumerate(parts)}
        def part(nm, parent, at):
            assert nm not in ix and len(nm) < 32, nm
            ix[nm] = len(parts); parts.append([nm, ix[parent], list(at), [0.0, 0.0, 0.0, 1.0]])
        if m["drop"]:
            parts[ix["cab_seat_sprung"]][2][1] -= m["drop"]
        for p, mark, at in m.get("marks", []):
            part("%s_%s" % (p, mark), p, at)
        if m.get("paver"):
            # its seat and joysticks are one piece with the frame and stand still: marks alone stand on them
            root = "frame"
            ex, ey, ez = m["eye"]
            part("cab_seat_sprung", root, (2.65, 1.05, 1.15))
            for t, sd in (("l", 1), ("r", -1)):
                part("cab_stick_" + t, root, (2.65 + sd * 0.36, 1.34, 1.30))
                for mark, at in (("grip", (0, 0.135, 0.030)), ("grip_up", (0, 0.233, 0.050)), ("grip_back", (sd * 0.091, 0.141, -0.012)), ("grip_thumb", (0, 0.205, 0.045))):
                    part("cab_stick_%s_%s" % (t, mark), "cab_stick_" + t, at)
                part("cab_foot_" + t, root, (2.65 + sd * 0.09, 0.82, 1.60))
                part("cab_foot_%s_pad" % t, "cab_foot_" + t, (0, 0, 0))
                r = math.radians(28)
                up, fw = (0.0, math.cos(r), -math.sin(r)), (0.0, math.sin(r), math.cos(r))
                box(mesh, ix["cab_foot_" + t], SLOT_STEEL, (140, 143, 148), [-0.012 * u for u in up], (0.055, 0.010, 0.125), ((1.0, 0, 0), up, fw))
                box(mesh, ix["cab_foot_" + t], SLOT_STEEL, (60, 60, 64), (0, -0.09, 0.03), (0.04, 0.07, 0.02), ((1.0, 0, 0), (0, 1.0, 0), (0, 0, 1.0)))
        mesh_io.write_mesh(f, mesh)
        f = os.path.join(out, item + ".toml")
        s = open(f, encoding="utf-8").read()
        assert "[[driver]]" not in s
        seat = re.search(r"\[\[seat\]\]\n(?:.+\n)+", s)
        body = re.sub(r"(?m)^eye = .*$", "eye = [%g, %g, %g]" % m["eye"], seat[0])
        if not re.search(r"(?m)^part = ", body):
            body = body.rstrip("\n") + '\npart = "cab_seat_sprung"\n'
        sid = re.search(r'(?m)^name = "(\w+)"', body)[1]
        clip = "Drive_Excavator"
        s = s[:seat.start()] + body + ('\n# the player\'s own character in the seat, seen by every player (tools/add_driver.py)\n[[driver]]\nseat = "%s"\nclip = "%s"\n'
            'on = "cab_seat_sprung"\nhands = %s\nfeet = %s\n' % (sid, clip, m["hands"], m["feet"])) + s[seat.end():]
        if "swap" in m:
            assert s.count(m["swap"][0]) == 1, "inside"
            s = s.replace(*m["swap"])
        open(f, "w", encoding="utf-8", newline="\n").write(s)
    f = os.path.join(out, "mod.toml")
    s = open(f, encoding="utf-8").read()
    s = re.sub(r"(?m)^version = (\d+)", lambda k: "version = %d" % (int(k[1]) + 1), s, count=1)
    open(f, "w", encoding="utf-8", newline="\n").write(s)


import mesh_preview                                                                    # noqa: E402
SLOT_STEEL = [i for i, n in (mesh_preview.SLOTS.items() if isinstance(mesh_preview.SLOTS, dict) else enumerate(mesh_preview.SLOTS)) if n == "steel"][0]
if __name__ == "__main__":
    change(*sys.argv[1:4])
