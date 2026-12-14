r"""Take the CAT 988 model's boom lift cylinders out of its `boom` part, which drew them welded to the
boom (they swung up with it, their base ends off the frame), into parts of their own the game's rig
works as cylinders:

  lift_barrel_l / _r   the barrel, its hose fittings and gland bolts, hung from `front` at the base pin
  lift_rod_l / _r      the rod and its eye, hung from `boom` at the end pin
  lift_l_base / _r_base, lift_l_end / _r_end   the two pins, empty parts, for the rig's [[cylinder]]

Pins, measured off the model's eye rings (radius ~0.167 m) at rest: base (+-0.504, 0.755, 0.597) on the
front frame, end (+-0.5435, 0.828, 2.143) on the boom; 1.55 m apart at rest, 2.42 m at full lift.

    python tools\split_lift_cylinders.py in.mesh out.mesh rock|big

Writes DIGM v2. The walk surface (none on this machine) and far copy (none) need nothing.
"""
import os
import struct
import sys
from collections import Counter

# plain numbers, so the build script can read them without numpy
BASE = {+1: (0.504, 0.755, 0.597), -1: (-0.504, 0.755, 0.597)}
END = {+1: (0.5435, 0.828, 2.143), -1: (-0.5435, 0.828, 2.143)}
BARREL_LENGTH = 1.894 - 0.597          # base pin to the gland's face
# the tilt cylinder's base pin and barrel, hung from the boom in the source, belong to the front frame.
# Its frame pin: where the model draws the barrel's eye, (z 1.27, y 1.76), a cylinder held at length
# racks the bucket back 33 deg through a lift on this model's linkage; at (1.20, 1.50), 0.27 m lower,
# the Z bar keeps it within 8 deg of level (searched over the frame), as a loader's Z bar is laid out
# to. So the pin is put there (model frame, x 0).
REHANG_TO_FRONT = ("tilt_cyl_base", "tilt_barrel")
# per bucket: the Big Bucket's link meets its bucket elsewhere (4.42, -0.06 against 4.45, -0.17), so its
# Z bar levels best from its own pin, 0.36 m from the drawn eye (within 7.6 deg). Model frame (x, y, z).
TILT_FRAME_PIN = {"rock": (0.0, 1.50, 1.20), "big": (0.0, 1.40, 1.25)}
# The game's rig stretches a cylinder's shaft along its +z by the pins' distance less the barrel's length
# (game guide, "The rig file"), so the shaft part is the bare rod modelled 1 long: the eye round the end
# pin, which must not stretch, stays on the boom (a ring round the pin looks right at any turn), and the
# tube is scaled along the rod to run from the pin (0) to 1, which the rig draws pin to gland.
EYE_RADIUS = 0.20                      # a rod triangle this near the end pin (across the rod) is the eye's
# what belongs to a cylinder: a piece of the boom part lying wholly in this box, |x| and y and z
ENVELOPE = ((0.36, 0.64), (0.55, 1.02), (0.40, 2.33))
BARREL_FRONT_Z = 1.90                  # a piece reaching past this is the rod's


np = None
rp = None


def _load():
    global np, rp
    if np is None:
        import numpy
        np = numpy
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import repaint
        rp = repaint


def components(P):
    """connected pieces of triangles (T,3,3) by shared corner positions: a label per triangle"""
    key = np.round(P.reshape(-1, 3), 4)
    _, inv = np.unique(key, axis=0, return_inverse=True)
    inv = inv.reshape(-1, 3)
    parent = np.arange(inv.max() + 1)

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    for a, b, c in inv:
        ra = find(a)
        parent[find(b)] = ra
        parent[find(c)] = ra
    return np.array([find(a) for a in inv[:, 0]])


def part_record(name, parent, pivot):
    return struct.pack("<32si7f", name.encode().ljust(32, b"\0"), parent, *pivot, 0.0, 0.0, 0.0, 1.0)


def split(src, dst, bucket):
    _load()
    base = {s: np.array(v) for s, v in BASE.items()}
    end = {s: np.array(v) for s, v in END.items()}
    parts, ranges, verts, idx = rp.load(src)
    R, O = rp.placements(parts)
    ix = {p["name"]: i for i, p in enumerate(parts)}
    boom, front = ix["boom"], ix["front"]
    for i in (boom, front):
        assert np.allclose(R[i], np.eye(3)), "the boom and front are not turned at rest"

    # every boom triangle, in model space, with where it came from
    rows = []
    for ri, (pi, mat, i0, ic, v0) in enumerate(ranges):
        if pi == boom:
            for t in range(ic // 3):
                rows.append((ri, t))
    tri_v = np.array([idx[ranges[ri][2] + 3 * t: ranges[ri][2] + 3 * t + 3].astype(np.int64) + ranges[ri][4]
                      for ri, t in rows])
    P = verts["p"][tri_v].astype(float) + O[boom]
    comp = components(P)

    # which pieces are cylinders, and whose
    owner = {}                         # piece -> (side, "barrel" | "rod")
    for g in np.unique(comp):
        Q = P[comp == g].reshape(-1, 3)
        (x0, x1), (y0, y1), (z0, z1) = ENVELOPE
        ax = np.abs(Q[:, 0])
        if ax.min() >= x0 and ax.max() <= x1 and Q[:, 1].min() >= y0 and Q[:, 1].max() <= y1 \
                and Q[:, 2].min() >= z0 and Q[:, 2].max() <= z1:
            side = 1 if Q[:, 0].mean() > 0 else -1
            owner[g] = (side, "rod" if Q[:, 2].max() > BARREL_FRONT_Z else "barrel")
    counts = Counter(owner.values())
    for side in (1, -1):
        for kind in ("barrel", "rod"):
            assert counts[(side, kind)] >= 1, "no %s %s found" % (kind, side)

    # the new parts, appended after the model's own
    new_parts = []
    def add_part(name, parent_name, world):
        parent_world = O[ix[parent_name]]
        new_parts.append((name, ix[parent_name], world - parent_world, world))
        return len(parts) + len(new_parts) - 1
    pid = {}
    for side, s in ((1, "l"), (-1, "r")):
        pid[(side, "barrel")] = add_part("lift_barrel_%s" % s, "front", base[side])
        pid[(side, "rod")] = add_part("lift_rod_%s" % s, "boom", end[side])
        add_part("lift_%s_base" % s, "front", base[side])
        add_part("lift_%s_end" % s, "boom", end[side])

    # move the cylinder triangles: drop them from the boom's ranges, write them again on their parts
    moved = {k: [] for k in pid}       # (side, kind) -> [(material, world tri, normals, colours)]
    drop = set()
    for n, (ri, t) in enumerate(rows):
        o = owner.get(comp[n])
        if o is None:
            continue
        if o[1] == "rod":
            # the eye round the end pin stays on the boom: only the tube is the stretched shaft
            c = P[n].mean(0)
            if np.hypot(c[1] - end[o[0]][1], c[2] - end[o[0]][2]) < EYE_RADIUS:
                continue
        drop.add((ri, t))
        v = tri_v[n]
        moved[o].append((ranges[ri][1], P[n], verts["n"][v], verts["c"][v]))

    kept_idx, new_ranges = [], []
    for ri, (pi, mat, i0, ic, v0) in enumerate(ranges):
        tri = idx[i0:i0 + ic].reshape(-1, 3)
        keep = np.ones(len(tri), bool)
        if pi == boom:
            for t in range(len(tri)):
                if (ri, t) in drop:
                    keep[t] = False
        if keep.sum():
            new_ranges.append([pi, mat, len(kept_idx) * 3, int(keep.sum()) * 3, v0])
            kept_idx.extend(tri[keep])
    idx = np.array(kept_idx, dtype=np.uint32).reshape(-1)

    # The game's cylinders, as the model's own steer and tilt cylinders are drawn: a barrel is modelled
    # along its part's +z from the base pin toward the end pin, a rod along its part's +z from the end
    # pin toward the base, and the rig turns each part's +z that way every frame. So each part's
    # triangles are written in a frame whose +z runs along the cylinder: the barrel's from base to end,
    # the rod's from end to base (kept as the model drew it, the rod pointed the wrong way round).
    def to_z(d):
        """the rotation about x that turns direction d (in the y-z plane) onto +z"""
        d = d / np.linalg.norm(d)
        a = np.arctan2(d[1], d[2])           # d = (0, sin a, cos a)
        c, s = np.cos(a), np.sin(a)
        return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])
    turn = {}
    for side in (1, -1):
        turn[(side, "barrel")] = to_z(end[side] - base[side])
        turn[(side, "rod")] = to_z(base[side] - end[side])

    # each rod tube's length along the rod, to scale it to 1
    rod_len = {}
    for side in (1, -1):
        org = new_parts[pid[(side, "rod")] - len(parts)][3]
        Rz = turn[(side, "rod")]
        zs = [(Rz @ (tri - org).T)[2].max() for _, tri, _, _ in moved[(side, "rod")]]
        rod_len[side] = max(zs)

    add_v, add_i = [], []
    for key_, part_index in pid.items():
        world_origin = new_parts[part_index - len(parts)][3]
        Rz = turn[key_]
        if key_[1] == "rod":
            Rz = np.diag([1.0, 1.0, 1.0 / rod_len[key_[0]]]) @ Rz
        by_mat = {}
        for mat, tri, nrm, col in moved[key_]:
            by_mat.setdefault(mat, []).append((tri, nrm, col))
        for mat, lst in by_mat.items():
            base = len(verts) + len(add_v)
            first = len(idx) + len(add_i)
            for tri, nrm, col in lst:
                for k in range(3):
                    add_i.append(len(verts) + len(add_v) - base)
                    nn = turn[key_] @ nrm[k]            # a tube's normals are across it: unscaled
                    add_v.append((Rz @ (tri[k] - world_origin), nn, col[k]))
            new_ranges.append([part_index, mat, first, 3 * len(lst), base])
    av = np.zeros(len(add_v), rp.VERT)
    for k, (p, nn, c) in enumerate(add_v):
        av[k]["p"] = p; av[k]["n"] = nn; av[k]["c"] = c
    verts = np.concatenate([verts, av])
    idx = np.concatenate([idx, np.array(add_i, dtype=np.uint32)])

    # The tilt (bucket) cylinder's base: the source hangs its pin and barrel from the boom, 0.42 m ahead
    # of the boom pivot, so they rose with the boom off their mount; on the 988's Z bar the tilt
    # cylinder is pinned to the front frame's tower. Re-hung from `front` where they stand at rest, so
    # the rig aims the barrel from the frame's pin to the rocker as the boom and the bucket move.
    out_parts = [p for p in parts]
    for name in REHANG_TO_FRONT:
        i = ix[name]
        assert parts[i]["parent"] == boom, "%s does not hang from the boom" % name
        world = np.array(TILT_FRAME_PIN[bucket])
        q = struct.unpack_from("<32si7f", parts[i]["raw"])[5:]
        out_parts[i] = dict(parts[i], raw=struct.pack("<32si7f", parts[i]["raw"][:32], front,
                                                      *(world - O[front]), *q))
    out_parts += [dict(raw=part_record(n, par, piv)) for n, par, piv, _ in new_parts]
    rp.save(dst, out_parts, new_ranges, verts, idx)
    return {k: len(v) for k, v in moved.items()}


RIG_ROWS = "".join('''
[[cylinder]]
base = "lift_%s_base"
end = "lift_%s_end"
barrel = "lift_barrel_%s"
shaft = "lift_rod_%s"
barrel_length_m = %.3f
pin_axis = [1, 0, 0]
''' % (s, s, s, s, BARREL_LENGTH) for s in ("l", "r"))


if __name__ == "__main__":
    moved = split(sys.argv[1], sys.argv[2], sys.argv[3])
    print("split lift cylinders out of the boom: " + ", ".join(
        "%s %s %d tris" % ("left" if k[0] > 0 else "right", k[1], n) for k, n in sorted(moved.items())))
