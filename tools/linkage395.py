r"""The 395's bucket linkage, from the user's 2026-12-16 report (a screenshot of the GP in game):

- "The link ... should connect to the pin on the coupler": the H-link (`bucket_link`, the rig's barrel from
  `link_base` on the rocker to `link_pin` on the coupler) was modelled 32 deg off its part's +z, and the game
  lays a [[cylinder]] part along its +z (game guide, "The rig file"), so in game it hung 32 deg too steep, its
  far eye well off the coupler. Its end pin (`link_pin`) also stood 0.18 m short of the coupler's upper pin,
  the silver cross pin the link's eye belongs on. The mesh is turned to lie along +z and shortened between
  its eyes (the bar's plain stretches squeezed, both eyes and the lifting eye's tab kept whole) to reach the
  coupler pin; `link_pin`/`link_tail` move onto that pin; the rig's barrel_length_m and the step script's
  four-bar point K follow.
- "the cylinder end ... is not round, it looks like an oval": the bucket cylinder's rod (`bucket_rod`, the
  rig's shaft, stretched along +z by the pins' distance less the barrel's length) carried its eye and pin, so
  they stretched with it. The eye and pin go to the rocker (a ring round the pin looks right at any turn) and
  the bare tube is laid 0..1.1 along +z, so the rig draws it pin to the barrel's mouth and 10% into it.
- "There is an eye on that link ... for a chain to hook to ... add a clevis like the ones on the lower frame.
  Same thing for that eye on the coupler": neither eye was a chain point (the bucket's lifting lug was the
  only [[recovery]] row). A copy of the lower frame's clevis (its white bow and teal pin) goes on each eye,
  scaled to the eye's hole and plate, and each gets a [[recovery]] row; the lower frame's two clevises,
  drawn but never chain points either, get theirs too.

    import linkage395; linkage395.fix(dst_dir, item)
"""
import os
import re

import numpy as np

import repaint as rp

X = np.array([1.0, 0.0, 0.0])

# Measured off each model at rest (model metres, y up, z forward):
#   pin     the coupler's upper cross pin (grey, x +-0.35), where the link's eye belongs
#   eye     the link's lifting eye: its hole's centre and radius, and the plate's thickness
#   ceye    the coupler's eye (a tab on its right top, x 0.207..0.257): its hole's centre
#   segs    the link's plain bar stretches (distance along the link from the rocker pin) to squeeze
ITEMS = {
    "bigdig395": dict(pin=(0.0, 3.387, 12.519), eye=(0.0025, 3.685, 12.423), eye_s=1.0,
                      ceye=(0.232, 3.5255, 12.894), ceye_s=0.7, segs=((0.16, 0.50), (0.80, 0.88))),
    "bigdig395_mass": dict(pin=(0.0, 3.403, 10.703), eye=(0.0, 3.653, 10.579), eye_s=0.8,
                           ceye=(0.234, 3.5275, 11.071), ceye_s=0.7, segs=((0.17, 0.39), (0.62, 0.73))),
}
COUPLER_OUT = np.array([0.0, 0.94, 0.34]) / np.linalg.norm([0.0, 0.94, 0.34])   # up, a little forward
ROD_EYE_Z = 0.16            # bucket_rod triangles wholly below this (its +z) are the eye and its pin
ROD_TUBE_Z0 = 0.15          # the tube starts here on the old rod; laid from 0 to ROD_LEN
ROD_LEN = 1.1
# the lower frame's front clevis, in `base` (at the origin, unturned): white bow, teal pin, pin upright
CLEVIS_WHITE, CLEVIS_PIN = (255, 255, 255), (0, 63, 63)
CLEVIS_EARS_Y = 0.962       # the middle between its ears (0.924 | 1.000), the lug plate's middle
CLEVIS_REACH = 0.245        # pin to the bow's far end, where a hook goes, at scale 1


# The other cylinder ends (the user, 2026-12-16: "check that the other cylinder ends stay round and that the
# cylinder pins stop at the edge of the hole they are in"). The boom and stick rods carried their eyes as the
# bucket rod did; and the pins, drawn in the barrels and rods 0.72 m long whatever the lugs, stood out up to
# 0.16 m past the lugs (the stick rod's and bucket barrel's past the stick's, the boom barrels' past the
# house's).
RODS = (("bucket_rod", "bucket_cyl_end"), ("boom_rod_l", "boom_l_cyl_end"), ("boom_rod_r", "boom_r_cyl_end"),
        ("stick_rod", "stick_cyl_end"))
# (the part drawing the pin, the empty part on its axis, the part whose lugs it passes through)
PINS = (("boom_barrel_l", "boom_l_cyl_base", "house"), ("boom_barrel_r", "boom_r_cyl_base", "house"),
        ("boom_rod_l", "boom_l_cyl_end", "boom"), ("boom_rod_r", "boom_r_cyl_end", "boom"),
        ("stick_barrel", "stick_cyl_base", "boom"), ("stick_rod", "stick_cyl_end", "stick"),
        ("bucket_barrel", "bucket_cyl_base", "stick"))
LUG_RING = 0.05             # lug metal counted within this of the pin's surface


def _part_verts(parts, ranges, idx, pi):
    return np.unique(np.concatenate([idx[r[2]:r[2] + r[3]].astype(np.int64) + r[4] for r in ranges if r[0] == pi and r[3]]))


def _trim_pin(parts, ranges, verts, idx, R, O, cyl, axis_part, lug):
    """cut the pin drawn in `cyl` (along x through `axis_part`'s origin) back to the outermost lug metal on
    each side: `lug`'s, or `cyl`'s own eye's, within LUG_RING of the pin. Returns the metres cut per side."""
    names = [p["name"] for p in parts]
    ci, A = names.index(cyl), O[names.index(axis_part)]
    assert np.allclose(R[ci][:, 0], X) and np.allclose(R[ci][0], X), cyl + " turned about x only"
    vi = _part_verts(parts, ranges, idx, ci)
    w = verts["p"][vi].astype(np.float64) @ R[ci].T + O[ci]
    d = np.hypot(w[:, 1] - A[1], w[:, 2] - A[2])
    core = d < 0.095
    rpin = None
    cut = []
    li = names.index(lug)
    lw = verts["p"][_part_verts(parts, ranges, idx, li)].astype(np.float64) @ R[li].T + O[li]
    ld = np.hypot(lw[:, 1] - A[1], lw[:, 2] - A[2])
    for sgn in (-1, 1):
        end = (sgn * w[core, 0]).max()
        cap = core & (np.abs(sgn * w[:, 0] - end) < 0.01)
        rpin = d[cap].max()
        assert 0.06 < rpin < 0.095, (cyl, rpin)
        ring_l = (ld > rpin) & (ld < rpin + LUG_RING) & (sgn * lw[:, 0] <= end + 1e-4)
        ring_o = (d > rpin + 0.003) & (d < rpin + LUG_RING) & (sgn * w[:, 0] <= end + 1e-4)
        found = [(sgn * lw[ring_l, 0]).max()] if ring_l.any() else []
        found += [(sgn * w[ring_o, 0]).max()] if ring_o.any() else []
        assert found, (cyl, sgn)
        edge = max(found)
        if end - edge < 0.005:
            cut.append(0.0)
            continue
        over = (d <= rpin + 0.003) & (sgn * w[:, 0] > edge)
        local_edge = sgn * edge - O[ci][0]
        verts["p"][vi[over], 0] = np.float32(local_edge)
        cut.append(round(end - edge, 3))
    return tuple(cut)


def _tris(parts, ranges, idx, name):
    i = [p["name"] for p in parts].index(name)
    ks = [k for k, r in enumerate(ranges) if r[0] == i and r[3]]
    return i, ks


def _clevis(parts, ranges, verts, idx, side):
    """the frame clevis at z sign `side`: (vertex records about its pin centre, triangles, pin centre)"""
    b, ks = _tris(parts, ranges, idx, "base")
    found = []
    for k in ks:                           # the base's ranges, the one that draws the clevis
        _, mat, i0, ic, v0 = ranges[k]
        t = idx[i0:i0 + ic].astype(np.int64).reshape(-1, 3) + v0
        p = verts["p"][t].astype(np.float64)
        c = p.mean(1)
        col = verts["c"][t[:, 0], :3].astype(int)
        box = (np.abs(c[:, 0]) < 0.12) & (c[:, 1] > 0.78) & (c[:, 1] < 1.08) & (side * c[:, 2] > 1.0) & (side * c[:, 2] < 1.45)
        white = box & (col == CLEVIS_WHITE).all(1)
        pin = box & (col == CLEVIS_PIN).all(1)
        if white.any():
            found.append((mat, t, p, white, pin))
    assert len(found) == 1, len(found)
    mat, t, p, white, pin = found[0]
    assert 200 <= white.sum() <= 240 and 50 <= pin.sum() <= 80, (side, white.sum(), pin.sum())
    q = p[pin].reshape(-1, 3)
    centre = np.array([(q[:, 0].min() + q[:, 0].max()) / 2, CLEVIS_EARS_Y, (q[:, 2].min() + q[:, 2].max()) / 2])
    tri = t[white | pin]
    u, back = np.unique(tri.reshape(-1), return_inverse=True)
    nv = verts[u].copy()
    nv["p"] = (nv["p"].astype(np.float64) - centre).astype(np.float32)
    return nv, back.reshape(-1, 3), centre, mat


def _place(nv, M, at, s):
    """clevis vertices turned by M (source x, y=pin, z=bow -> M's columns), scaled s, about `at`"""
    out = nv.copy()
    out["p"] = (nv["p"].astype(np.float64) @ M.T * s + at).astype(np.float32)
    out["n"] = (nv["n"].astype(np.float64) @ M.T).astype(np.float32)
    return out


def fix(dst, item):
    cfg = ITEMS[item]
    mesh = os.path.join(dst, item + ".mesh")
    parts, ranges, verts, idx = rp.load(mesh)
    names = [p["name"] for p in parts]
    R, O = rp.placements(parts)
    ix = names.index
    for n in ("bucket_link", "coupler", "rocker"):
        assert np.allclose(R[ix(n)], np.eye(3)), n + " unturned"
    J, K = O[ix("link_base")], O[ix("link_pin")]
    assert np.allclose(O[ix("bucket_link")], J) and np.allclose(O[ix("link_tail")], K)
    P = np.array(cfg["pin"])
    L0, L1 = np.linalg.norm(K - J), np.linalg.norm(P - J)
    u = (K - J) / L0                       # the link's line as modelled
    ey = np.array([0.0, u[2], -u[1]])      # the rig's y for a part laid along u (z x pin)
    w = (P - J) / L1
    wy = np.array([0.0, w[2], -w[1]])
    segs = cfg["segs"]
    k = 1.0 - (L0 - L1) / sum(b - a for a, b in segs)
    assert 0.25 < k < 0.7, k

    def squeeze(t):
        return t - sum((1 - k) * np.clip(t - a, 0.0, b - a) for a, b in segs)

    def link_local(p):                     # a model point on the link at rest -> the new link part's frame
        d = p - J
        return np.array([d[0], d @ ey, squeeze(d @ u)])

    def link_world(q):                     # ... and back, as the rig lays the part at rest (along J->P)
        return J + q[0] * X + q[1] * wy + q[2] * w

    new_ranges, new_verts = [], []

    def add(part, nv, tri, mat):
        base = len(verts) + sum(len(v) for v in new_verts)
        new_verts.append(nv)
        new_ranges.append((part, mat, tri, base))

    # --- the H-link: along +z, squeezed to reach the coupler pin
    li, ks = _tris(parts, ranges, idx, "bucket_link")
    vi = np.unique(np.concatenate([idx[r[2]:r[2] + r[3]].astype(np.int64) + r[4] for r in (ranges[k_] for k_ in ks)]))
    p = verts["p"][vi].astype(np.float64)
    n = verts["n"][vi].astype(np.float64)
    tt = p @ u
    for a, b in segs:                      # no eye or tab inside a squeezed stretch: only the bar's plates there
        s = (tt > a) & (tt < b)
        perp = np.abs(p[s] @ ey)
        assert perp.max() < 0.14 if s.any() else True, (item, a, b, perp.max())
    verts["p"][vi] = np.stack([p[:, 0], p @ ey, squeeze(tt)], 1).astype(np.float32)
    verts["n"][vi] = np.stack([n[:, 0], n @ ey, n @ u], 1).astype(np.float32)
    assert abs(squeeze(L0) - L1) < 1e-9

    # --- the coupler pin: link_pin and link_tail onto it (coupler frame)
    co = ix("coupler")
    for nm in ("link_pin", "link_tail"):
        i = ix(nm)
        assert parts[i]["parent"] == co
        name, parent, *_rest = rp.PART.unpack(parts[i]["raw"])
        parts[i]["raw"] = rp.PART.pack(name, parent, *(P - O[co]), *_rest[3:])

    # --- the cylinders' pins, cut off at the outer face of the lug or eye they pass through
    trimmed = {}
    for cyl, axis_part, lug in PINS:
        trimmed[cyl] = _trim_pin(parts, ranges, verts, idx, R, O, cyl, axis_part, lug)

    # --- the rods: eye and pin to the part the rod's end pin hangs on, the bare tube 0..ROD_LEN along +z
    keep = {}
    for rod, end_part in RODS:
        ri, ks = _tris(parts, ranges, idx, rod)
        assert len(ks) == 1, rod
        _, rmat, i0, ic, v0 = ranges[ks[0]]
        t = idx[i0:i0 + ic].astype(np.int64).reshape(-1, 3) + v0
        z = verts["p"][t][:, :, 2].astype(np.float64)
        eye = z.max(1) < ROD_EYE_Z
        assert 200 < eye.sum() < 900 and (~eye).sum() > 50, (rod, eye.sum(), (~eye).sum())
        host = parts[ix(end_part)]["parent"]
        u_e, back = np.unique(t[eye].reshape(-1), return_inverse=True)
        nv = verts[u_e].copy()
        nv["p"] = ((nv["p"].astype(np.float64) @ R[ri].T + O[ri] - O[host]) @ R[host]).astype(np.float32)
        nv["n"] = (nv["n"].astype(np.float64) @ R[ri].T @ R[host]).astype(np.float32)
        add(host, nv, back.reshape(-1, 3), rmat)
        tube_v = np.unique(t[~eye].reshape(-1))
        zt = verts["p"][tube_v, 2].astype(np.float64)
        zmax = zt.max()
        assert zmax > 1.0, (rod, zmax)
        verts["p"][tube_v, 2] = (np.maximum(zt - ROD_TUBE_Z0, 0.0) / (zmax - ROD_TUBE_Z0) * ROD_LEN).astype(np.float32)
        keep[ks[0]] = t[~eye]

    # --- clevises on the two eyes, copied from the lower frame's front one
    cv, ctri, _, cmat = _clevis(parts, ranges, verts, idx, +1)
    points = []
    # on the H-link's eye: pin across (x), bow out along the link's +y (the side the tab stands on)
    h = link_local(np.array(cfg["eye"]))
    o = np.array([0.0, 1.0, 0.0])
    M = np.stack([np.cross(X, o), X, o], 1)
    add(li, _place(cv, M, h, cfg["eye_s"]), ctri, cmat)
    tip = h + cfg["eye_s"] * CLEVIS_REACH * o
    points.append(dict(body="rocker", side="front", at=link_world(tip), through=w, face=wy, name="link_clevis"))
    # on the coupler's eye: bow up and a little forward
    h = np.array(cfg["ceye"]) - O[co]
    M = np.stack([np.cross(X, COUPLER_OUT), X, COUPLER_OUT], 1)
    add(co, _place(cv, M, h, cfg["ceye_s"]), ctri, cmat)
    tip = np.array(cfg["ceye"]) + cfg["ceye_s"] * CLEVIS_REACH * COUPLER_OUT
    points.append(dict(body="bucket", side="front", at=tip, through=np.cross(X, COUPLER_OUT), face=COUPLER_OUT,
                       name="coupler_clevis"))
    # the lower frame's own two, bows out front and back
    for side, word in ((+1, "front"), (-1, "rear")):
        _, _, centre, _ = _clevis(parts, ranges, verts, idx, side)
        points.append(dict(body="frame", side=word, at=centre + np.array([0, 0, side * CLEVIS_REACH]), through=X,
                           face=np.array([0.0, 0.0, float(side)]), name="clevis"))

    # --- write: the rod's range keeps its tube only, the new ranges after all
    out_idx, out_ranges, pos = [], [], 0
    for kk, (pi, m, j0, jc, w0) in enumerate(ranges):
        if not jc:
            continue
        tri = (keep[kk] - w0).reshape(-1) if kk in keep else idx[j0:j0 + jc]
        out_idx.append(tri.astype(np.uint32))
        out_ranges.append([pi, m, pos, tri.size, w0])
        pos += tri.size
    for pi, m, tri, w0 in new_ranges:
        out_idx.append(tri.reshape(-1).astype(np.uint32))
        out_ranges.append([pi, m, pos, tri.size, w0])
        pos += tri.size
    verts = np.concatenate([verts] + new_verts)
    rp.save(mesh, parts, out_ranges, verts, np.concatenate(out_idx))

    # --- rig: the link's length
    rig = os.path.join(dst, item + "_rig.toml")
    text = open(rig, encoding="utf-8").read()
    text, nsub = re.subn(r'(barrel = "bucket_link"\nshaft = "link_tail"\nbarrel_length_m = )[0-9.]+',
                         lambda m_: m_.group(1) + "%.6f" % L1, text)
    assert nsub == 1, rig
    open(rig, "w", encoding="utf-8", newline="\n").write(text)

    # --- step script: the four-bar's coupler point K (stick frame: z, y from the stick's pin)
    st = os.path.join(dst, item + "_step.luau")
    text = open(st, encoding="utf-8").read()
    S = O[ix("stick")]
    text, nsub = re.subn(r"^local KZ,KY = .*$", "local KZ,KY = %.6f, %.6f" % (P[2] - S[2], P[1] - S[1]), text, flags=re.M)
    assert nsub == 1, st
    open(st, "w", encoding="utf-8", newline="\n").write(text)

    # --- item: the chain points
    p_ = os.path.join(dst, item + ".toml")
    text = open(p_, encoding="utf-8").read()
    assert 'name = "link_clevis"' not in text

    def v3(a):
        return "[%.4f, %.4f, %.4f]" % tuple(float(x) + 0.0 for x in a)
    rows = "".join('\n[[recovery]]\nbody = "%s"\nside = "%s"\nat = %s\nthrough = %s\nface = %s\ndrawn = false\nname = "%s"\n'
                   % (q["body"], q["side"], v3(q["at"]), v3(q["through"] / np.linalg.norm(q["through"])),
                      v3(q["face"] / np.linalg.norm(q["face"])), q["name"]) for q in points)
    text = text.rstrip("\n") + "\n" + rows
    open(p_, "w", encoding="utf-8", newline="\n").write(text)
    return dict(link=(L0, L1), pins=trimmed, points=[(q["name"], q["side"], np.round(q["at"], 3)) for q in points])
