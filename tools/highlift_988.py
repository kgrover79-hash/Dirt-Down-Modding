"""High-lift arms for the 988 (user, 2026-12-29: "add about 2 feet to the lift ... to reach into oreo's trammel and conveyors").
python tools/highlift_988.py <988 mod folder>   (changes it in place, once)

The arms 0.55 m longer between the lift cylinders' pins and the rocker's; everything past that moves out as one piece, so the Z
bar keeps its shape. The arms are then turned up 3.8 degrees about their pivot in the drawn pose, so the boom's 0 stays the bucket
flat on the ground (return to dig, the gauges and the grade hold read as before). Pin at full lift 5.83 -> 6.44 m, reach +0.14 m."""
import math, os, re, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mesh_io

EXT = 0.55
PIN = (-2.24, 3.71)                       # the coupler's pin from the arms' pivot (y, z)
L = math.hypot(*PIN)
U = (PIN[0] / L, PIN[1] / L)
Z0, Z1 = 1.75, 2.25                       # the stretch zone along the arms, past the lift cylinders' pin (1.54), short of the rocker's carrier (2.19)
AL = math.asin(-PIN[0] / L) - math.asin(-PIN[0] / (L + EXT))
C, S = math.cos(AL), math.sin(AL)
COUNTER = 1150                            # kg, the high-lift counterweight, z -5.0
TILT = 0.45                               # the tilt cylinder's barrel, longer
MIN, RELEASE = -6.9, -11                  # the arms' stops, as deep as before


def turn(y, z):
    return y * C + z * S, z * C - y * S


def arm(y, z):
    s = y * U[0] + z * U[1]
    k = EXT * min(1.0, max(0.0, (s - Z0) / (Z1 - Z0)))
    return turn(y + k * U[0], z + k * U[1])


def main(d):
    f = os.path.join(d, "bigdig988.mesh")
    m = mesh_io.read_mesh(f)
    name = [p[0] for p in m["parts"]]
    boom = name.index("boom")
    assert abs(m["parts"][name.index("coupler")][2][2] - PIN[1]) < 1e-4, "already changed"
    for p in m["parts"]:
        if p[1] == boom:                  # what hangs on the arms: the coupler, the rocker, the link, the lift rods' pins
            y, z = arm(p[2][1], p[2][2]); p[2] = [p[2][0], y, z]
            print("  moved", p[0], [round(v, 3) for v in p[2]])
    barrel = name.index("tilt_barrel")
    for i, (part, slot, area) in enumerate(m["prims"]):
        if part not in (boom, barrel):
            continue
        b = bytearray(m["verts"][i])
        for k in range(0, len(b), 28):
            x, y, z, nx, ny, nz = struct.unpack_from("<6f", b, k)
            if part == boom:
                y, z = arm(y, z); ny, nz = turn(ny, nz)
            else:
                z += TILT * min(1.0, max(0.0, (z - 0.45) / 0.6))
            struct.pack_into("<6f", b, k, x, y, z, nx, ny, nz)
        m["verts"][i] = bytes(b)
    mesh_io.write_mesh(f, m)

    def edit(fn, pairs):
        p = os.path.join(d, fn); t = open(p, encoding="utf-8").read()
        for a, b in pairs:
            assert t.count(a) == 1, (fn, a, t.count(a))
            t = t.replace(a, b)
        open(p, "w", encoding="utf-8", newline="\n").write(t)

    by, bz = arm(*PIN); BZ = 0.86 + bz; DZ = BZ - 4.57
    assert abs(by - PIN[0]) < 1e-6
    ry, rz = arm(-0.92, 2.61)
    p = os.path.join(d, "bigdig988.toml"); t = open(p, encoding="utf-8").read()
    # the coupler's boxes go out with it
    a = t.index('name = "coupler"\npart = "coupler"'); z = t.index("[[", a)
    blk = re.sub(r"(at = \[[^,]+, [^,]+, )([\d.]+)\]", lambda g: "%s%.4f]" % (g[1], float(g[2]) + DZ), t[a:z])
    open(p, "w", encoding="utf-8", newline="\n").write(t[:a] + blk + t[z:])
    cy, cz = turn(0.58 - 1.68 + U[0] * EXT / 2, 2.75 - 0.86 + U[1] * EXT / 2)
    m0, z0 = 28697, -1.833
    edit("bigdig988.toml", [
        ("origin = [0.0, -0.56, 4.57]", "origin = [0.0, -0.56, %.4f]" % BZ),
        ("at = [0,-0.56,4.57]", "at = [0,-0.56,%.4f]" % BZ),
        ("bar = [0.0, -0.17, 4.85]", "bar = [0.0, -0.17, %.4f]" % (4.85 + DZ)),
        ("mass = 4564\nshape = [{ box = [0.58, 0.23, 1.65], at = [0, 0.58, 2.75], rot_deg = [27,0,0]",
         "mass = 4930\nshape = [{ box = [0.58, 0.23, %.3f], at = [0, %.3f, %.3f], rot_deg = [%.2f,0,0]" % (1.65 + EXT / 2, 1.68 + cy, 0.86 + cz, 27 - math.degrees(AL))),
        ("mass = 28697\ncenter_of_mass = [0.000, 0.200, -1.833]", "mass = %d            # with the high-lift arms' counterweight, tools/highlift_988.py\ncenter_of_mass = [0.000, 0.200, %.3f]" % (m0 + COUNTER, (m0 * z0 - COUNTER * 5.0) / (m0 + COUNTER))),
        ("min_deg = -8\n", "min_deg = %g\n" % MIN),
        ("min_deg = -12 }", "min_deg = %g }" % RELEASE),
        ("force = 2272125", "force = %d" % round(2272125 * (L + EXT) / L)),
        ("inertia = 28600", "inertia = %d" % round(28600 * ((L + EXT) / L) ** 2)),
        ("hung_reach = 4.33", "hung_reach = %.2f" % (L + EXT)),
    ])
    edit("cat988_render.luau", [
        ("local SZ,SY=3.47000000,0.76000000", "local SZ,SY=%.8f,%.8f" % (0.86 + rz, 1.68 + ry)),
        ("local KZ,KY=4.45000000,", "local KZ,KY=%.8f," % (4.45 + DZ)),
        ("local BZ,BY=4.57000000,", "local BZ,BY=%.8f," % BZ)])
    edit("bigdig988_rig.toml", [("barrel_length_m = 1.400000", "barrel_length_m = %.6f" % (1.4 + TILT))])
    p = os.path.join(d, "mod.toml"); t = open(p, encoding="utf-8").read()
    t = re.sub(r"(?m)^version = (\d+)", lambda g: "version = %d" % (int(g[1]) + 1), t, count=1)
    open(p, "w", encoding="utf-8", newline="\n").write(t)


if __name__ == "__main__":
    main(sys.argv[1])
