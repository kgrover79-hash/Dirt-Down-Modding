r"""Render a Dirt Town .mesh to a 640x480 shop picture (JPG), in the style of the stock ones:
three-quarter view from above, sandy ground, soft sun shadow.

    python tools\render_shop.py mods\bigdig395\bigdig395.mesh mods\bigdig395\bigdig395.jpg ^
        --rig mods\bigdig395\bigdig395_rig.toml --pose boom=-20,stick=75
    options: --yaw 35 --pitch 28 --fill 0.86 --ss 2

Needs numpy and Pillow. Mesh reading follows the loader's tools/dt_mesh.py (part pivots are
relative to the parent part; vertices relative to their part's pivot).
"""
import argparse
import math
import struct
import sys

import numpy as np
from PIL import Image, ImageFilter

HEAD = struct.Struct("<4sIIIII")
PART = struct.Struct("<32si7f")
RANGE = struct.Struct("<5I")
VERT = np.dtype([("p", "<f4", 3), ("n", "<f4", 3), ("c", "u1", 4)])


def quat_mat(q):
    x, y, z, w = q
    return np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def load(fn):
    d = open(fn, "rb").read()
    magic, ver, nparts, nranges, nverts, nidx = HEAD.unpack_from(d, 0)
    if magic != b"DIGM":
        sys.exit("%s is not a Dirt Town .mesh" % fn)
    p = HEAD.size
    parts = []
    for _ in range(nparts):
        name, parent, *f = PART.unpack_from(d, p)
        parts.append(dict(name=name.split(b"\0")[0].decode(), parent=parent,
                          pivot=np.array(f[:3]), rot=quat_mat(f[3:])))
        p += PART.size
    ranges = [RANGE.unpack_from(d, p + RANGE.size * i) for i in range(nranges)]
    p += RANGE.size * nranges
    verts = np.frombuffer(d, VERT, nverts, p)
    p += VERT.itemsize * nverts
    idx = np.frombuffer(d, "<u4", nidx, p)
    return parts, ranges, verts, idx


def rot_x(deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def align(a, b):
    """the rotation turning direction a onto direction b"""
    a = a / np.linalg.norm(a); b = b / np.linalg.norm(b)
    v, c = np.cross(a, b), float(a @ b)
    if np.linalg.norm(v) < 1e-9:
        return np.eye(3)
    K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + K + K @ K / (1 + c)


def placements(parts, pose):
    """each part's rotation and origin in the model, through its parents; pose turns parts about x"""
    R, O = [None] * len(parts), [None] * len(parts)

    def place(i):
        if R[i] is None:
            pr = parts[i]["parent"]
            local = parts[i]["rot"] @ rot_x(pose.get(parts[i]["name"], 0.0))
            if pr < 0:
                R[i], O[i] = local, parts[i]["pivot"]
            else:
                Rp, Op = place(pr)
                R[i], O[i] = Rp @ local, Op + Rp @ parts[i]["pivot"]
        return R[i], O[i]

    for i in range(len(parts)):
        place(i)
    return R, O


def aim_cylinders(parts, R, O, R0, O0, cylinders):
    """the game's rig: the barrel on the base pin, its part's +z turned toward the end pin, and the
    shaft on the end pin, its part's +z turned toward the base pin (both parts are modelled along
    their +z), each turned about the pin axis"""
    ix = {p["name"]: i for i, p in enumerate(parts)}
    for cy in cylinders:
        try:
            b, e = ix[cy["base"]], ix[cy["end"]]
            bar, sh = ix[cy["barrel"]], ix[cy["shaft"]]
        except KeyError:
            continue
        base, end = O[b], O[e]
        pin = np.asarray(cy.get("pin_axis", [1, 0, 0]), float)
        pin /= np.linalg.norm(pin)

        def frame(d):
            """+z along d, x along the pin axis (as far as d allows)"""
            z = d / np.linalg.norm(d)
            x = pin - z * (pin @ z)
            x = x / np.linalg.norm(x) if np.linalg.norm(x) > 1e-9 else np.cross([0, 1, 0], z)
            y = np.cross(z, x)
            return np.stack([x, y, z], axis=1)

        R[bar], O[bar] = frame(end - base), base
        # the shaft stretched along its +z by the pins' distance less the barrel's length (game guide)
        stretch = max(np.linalg.norm(end - base) - float(cy.get("barrel_length_m", 0.0)), 0.0)
        R[sh], O[sh] = frame(base - end) @ np.diag([1.0, 1.0, stretch]), end
        repose_below(parts, R, O, bar)        # what hangs from the barrel rides it (a hose's fitting)


def repose_below(parts, R, O, top):
    """every part hanging from `top` placed again off its parent, once `top` itself was moved"""
    kids = [i for i, p in enumerate(parts) if p["parent"] == top]
    for i in kids:
        R[i] = R[top] @ parts[i]["rot"]
        O[i] = O[top] + R[top] @ parts[i]["pivot"]
        repose_below(parts, R, O, i)


def place_road_wheels(parts, R, O, road_wheels, wheel_spots):
    """[[road_wheel]] parts (modelled at the origin) put on their axle: wheel_spots[i] = (x, y, z)"""
    ix = {p["name"]: i for i, p in enumerate(parts)}
    for rw in road_wheels:
        i, w = ix.get(rw.get("part")), rw.get("wheel")
        if i is None or w is None or w >= len(wheel_spots):
            continue
        O[i] = np.array(wheel_spots[w], dtype=float)
        R[i] = parts[i]["rot"]


LEAVE_OUT = []
PLACED = {}          # part name -> (rotation, origin) in the model, as last posed by world_triangles


def tube(c, r, col):
    """a round tube of 8 sides along the polyline c (n,3)"""
    P, N, C = [], [], []
    rings = []
    for i in range(len(c)):
        tg = c[min(i + 1, len(c) - 1)] - c[max(i - 1, 0)]
        tg = tg / max(np.linalg.norm(tg), 1e-9)
        u = np.cross(tg, [0, 1, 0] if abs(tg[1]) < 0.9 else [1, 0, 0]); u /= np.linalg.norm(u)
        v = np.cross(tg, u)
        rings.append([(c[i] + r * (math.cos(k * math.pi / 4) * u + math.sin(k * math.pi / 4) * v),
                       math.cos(k * math.pi / 4) * u + math.sin(k * math.pi / 4) * v) for k in range(8)])
    for i in range(len(rings) - 1):
        for k in range(8):
            q = [rings[i][k], rings[i + 1][k], rings[i + 1][(k + 1) % 8], rings[i][(k + 1) % 8]]
            for tri in ((q[0], q[2], q[1]), (q[0], q[3], q[2])):
                P.append([x[0] for x in tri]); N.append([x[1] for x in tri]); C.append(col)
    return P, N, C


def rig_hose_triangles(hoses, colour=(0.07, 0.07, 0.075)):
    """the rig file's skinned [[hose]] rows as the game lays them: each point carried by its two anchors' motion since
    rest (their pose now times the row's inverse of their rest pose), blended from the first's to the second's as the
    point's x runs from weight_min to weight_max"""
    P, N, C = [], [], []
    for h in hoses:
        if any(n not in PLACED for n in h["anchors"]):
            continue
        Ms = []
        for n, inv in zip(h["anchors"], (h["inverse0"], h["inverse1"])):
            R, O = PLACED[n]
            M = np.eye(4); M[:3, :3], M[:3, 3] = R, O
            Ms.append(M @ np.array(inv, float).reshape(4, 4).T)
        pts = []
        for p in h["points"]:
            w = min(max((p[0] - h["weight_min"]) / max(h["weight_max"] - h["weight_min"], 1e-9), 0.0), 1.0)
            B = (1 - w) * Ms[0] + w * Ms[1]
            pts.append(B[:3, :3] @ np.array(p) + B[:3, 3])
        tp, tn, tc = tube(np.array(pts), h.get("radius", 0.015), np.array(colour))
        P += tp; N += tn; C += tc
    if not P:
        return np.zeros((0, 3, 3)), np.zeros((0, 3, 3)), np.zeros((0, 3))
    return np.array(P), np.array(N), np.array(C)


def hose_triangles(hoses, look):
    """the item file's [[hose]] rows as tubes, roughly as the game lays them: a cubic curve out of each fitting along
    its `out` (`handle` of the fittings' distance), the middle let down until the curve is the hose's `length`"""
    P, N, C = [], [], []
    handle = look.get("handle", 0.4)
    colour = np.array(look.get("color", [0.07, 0.07, 0.075]))
    for h in hoses:
        if h["from"] not in PLACED or h["to"] not in PLACED:
            continue
        Ra, Oa = PLACED[h["from"]]; Rb, Ob = PLACED[h["to"]]
        a = Oa + Ra @ np.array(h["at"], float); b = Ob + Rb @ np.array(h["to_at"], float)
        da = Ra @ np.array(h["out"], float); db = Rb @ np.array(h["to_out"], float)
        da /= np.linalg.norm(da); db /= np.linalg.norm(db)
        d = np.linalg.norm(b - a)
        t = np.linspace(0, 1, 25)[:, None]

        def curve(drop):
            p1 = a + da * handle * d - [0, drop, 0]; p2 = b + db * handle * d - [0, drop, 0]
            return (1 - t) ** 3 * a + 3 * (1 - t) ** 2 * t * p1 + 3 * (1 - t) * t ** 2 * p2 + t ** 3 * b

        lo, hi = 0.0, 4.0
        for _ in range(30):
            mid = (lo + hi) / 2
            if np.linalg.norm(np.diff(curve(mid), axis=0), axis=1).sum() < h["length"]:
                lo = mid
            else:
                hi = mid
        c = curve(lo)
        r = h.get("radius", 0) or look.get("radius", 0.022)
        col = np.array(h.get("guard_color", look.get("guard_color", [0.95, 0.72, 0.08]))) if h.get("guard") else colour
        rings = []
        for i in range(len(c)):
            tg = c[min(i + 1, len(c) - 1)] - c[max(i - 1, 0)]
            tg /= np.linalg.norm(tg)
            u = np.cross(tg, [0, 1, 0] if abs(tg[1]) < 0.9 else [1, 0, 0]); u /= np.linalg.norm(u)
            v = np.cross(tg, u)
            rings.append([(c[i] + r * (math.cos(k * math.pi / 4) * u + math.sin(k * math.pi / 4) * v),
                           math.cos(k * math.pi / 4) * u + math.sin(k * math.pi / 4) * v) for k in range(8)])
        for i in range(len(rings) - 1):
            for k in range(8):
                q = [rings[i][k], rings[i + 1][k], rings[i + 1][(k + 1) % 8], rings[i][(k + 1) % 8]]
                for tri in ((q[0], q[2], q[1]), (q[0], q[3], q[2])):
                    P.append([x[0] for x in tri]); N.append([x[1] for x in tri]); C.append(col)
    if not P:
        return np.zeros((0, 3, 3)), np.zeros((0, 3, 3)), np.zeros((0, 3))
    return np.array(P), np.array(N), np.array(C)


def world_triangles(fn, pose=None, cylinders=(), road_wheels=(), wheel_spots=()):
    """every drawn triangle in model space: positions (T,3,3), normals (T,3,3), colours (T,3)"""
    parts, ranges, verts, idx = load(fn)
    R0, O0 = placements(parts, {})
    R, O = placements(parts, pose or {})
    aim_cylinders(parts, R, O, R0, O0, cylinders)
    place_road_wheels(parts, R, O, road_wheels, wheel_spots)

    def place(i):
        return R[i], O[i]

    PLACED.clear()
    PLACED.update({p["name"]: (R[i], O[i]) for i, p in enumerate(parts)})
    P, N, C = [], [], []
    for (pi, mat, i0, ic, v0) in ranges:
        if mat == 5 or ic == 0:          # the closed cab volume is not drawn
            continue
        if any(parts[pi]["name"].startswith(lo) for lo in LEAVE_OUT):   # [model] leave_out
            continue
        if parts[pi]["name"] == "hose_segment":   # the rig's hose template, drawn only along its hoses
            continue
        Rm, Om = place(pi)
        tri = idx[i0:i0 + ic].astype(np.int64) + v0
        v = verts[tri]
        pos = v["p"].astype(np.float64) @ Rm.T + Om
        nor = v["n"].astype(np.float64) @ Rm.T
        col = v["c"][:, :3].astype(np.float64) / 255.0
        if mat == 11:                    # mirror glass: a cool grey
            col[:] = (0.55, 0.6, 0.65)
        P.append(pos.reshape(-1, 3, 3)); N.append(nor.reshape(-1, 3, 3)); C.append(col.reshape(-1, 3, 3).mean(1))
    return np.concatenate(P), np.concatenate(N), np.concatenate(C)


def raster(img, zbuf, xy, z, col, cull=True):
    """draw screen triangles (T,3,2) with depth (T,3) and flat colour (T,3) into img/zbuf"""
    H, W = zbuf.shape
    x0, y0 = xy[:, 0, 0], xy[:, 0, 1]
    e1, e2 = xy[:, 1] - xy[:, 0], xy[:, 2] - xy[:, 0]
    area = e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]
    keep = np.abs(area) > 1e-9
    if cull:
        keep &= area < 0                 # counter-clockwise from outside -> clockwise on a y-down screen
    lo = np.floor(xy.min(1)).astype(int); hi = np.ceil(xy.max(1)).astype(int)
    keep &= (hi[:, 0] >= 0) & (lo[:, 0] < W) & (hi[:, 1] >= 0) & (lo[:, 1] < H)
    for t in np.nonzero(keep)[0]:
        xa, ya = max(lo[t, 0], 0), max(lo[t, 1], 0)
        xb, yb = min(hi[t, 0], W - 1), min(hi[t, 1], H - 1)
        if xb < xa or yb < ya:
            continue
        gx, gy = np.meshgrid(np.arange(xa, xb + 1) + 0.5, np.arange(ya, yb + 1) + 0.5)
        px, py = gx - x0[t], gy - y0[t]
        inv = 1.0 / area[t]
        b1 = (px * e2[t, 1] - py * e2[t, 0]) * inv
        b2 = (e1[t, 0] * py - e1[t, 1] * px) * inv
        b0 = 1 - b1 - b2
        inside = (b0 >= 0) & (b1 >= 0) & (b2 >= 0)
        if not inside.any():
            continue
        zz = b0 * z[t, 0] + b1 * z[t, 1] + b2 * z[t, 2]
        sub = zbuf[ya:yb + 1, xa:xb + 1]
        win = inside & (zz < sub)
        sub[win] = zz[win]
        if img is not None:
            img[ya:yb + 1, xa:xb + 1][win] = col[t]


def sand(W, H, rng):
    """the stock pictures' sandy ground: a warm base with fine grain and soft blotches"""
    base = np.array([0.86, 0.76, 0.52])
    fine = rng.normal(0, 1, (H, W))
    blot = np.array(Image.fromarray(((rng.normal(0, 1, (H // 24 + 1, W // 24 + 1)) * 40 + 128).clip(0, 255)).astype(np.uint8))
                    .resize((W, H), Image.BICUBIC), dtype=np.float64) / 128 - 1
    shade = 1 + 0.07 * fine + 0.05 * blot
    ys = np.linspace(-0.04, 0.05, H)[:, None]          # a little lighter far away
    return (base[None, None] * (shade + ys)[..., None]).clip(0, 1)


def main():
    ap = argparse.ArgumentParser(description="Render a .mesh to a 640x480 shop picture")
    ap.add_argument("mesh"); ap.add_argument("out")
    ap.add_argument("--yaw", type=float, default=35, help="camera around the machine, degrees from its front toward its left")
    ap.add_argument("--pitch", type=float, default=28, help="camera height, degrees above the ground")
    ap.add_argument("--fov", type=float, default=30)
    ap.add_argument("--fill", type=float, default=0.86, help="how much of the picture's width the machine takes")
    ap.add_argument("--ss", type=int, default=2, help="supersampling")
    ap.add_argument("--pose", default="", help="parts turned about x, degrees: boom=-20,stick=70 (+ tips forward parts down)")
    ap.add_argument("--rig", help="the machine's _rig.toml, so [[cylinder]] rows follow the pose")
    ap.add_argument("--machine", help="the machine's .toml, so [[road_wheel]] parts go on its [[axle]] rows")
    ap.add_argument("--leave", default="", help="parts not drawn, as [model] leave_out: names or beginnings, comma separated")
    ap.add_argument("--flu", action="store_true", help="the model is built forward, left, up ([model] axes)")
    ap.add_argument("--ground", type=float, help="the ground's height in model y (default: the model's lowest point)")
    ap.add_argument("--look", help="close-up: the model point x,y,z to centre on (with --zoom)")
    ap.add_argument("--zoom", type=float, default=1.0, help="close-up magnification")
    a = ap.parse_args()

    pose = {k: float(v) for k, v in (kv.split("=") for kv in a.pose.split(",") if kv)}
    LEAVE_OUT.extend(x for x in a.leave.split(",") if x)
    cylinders, road_wheels, spots = [], [], []
    import tomllib
    if a.rig:
        rig = tomllib.load(open(a.rig, "rb"))
        cylinders, road_wheels = rig.get("cylinder", []), rig.get("road_wheel", [])
    if a.machine:
        # wheels in the game's order: each [[axle]]'s two wheels, the right (-x) first, axles body by body
        m = tomllib.load(open(a.machine, "rb"))
        bodies = [b["name"] for b in m.get("body", [])]
        axles = sorted(m.get("axle", []), key=lambda ax: bodies.index(ax["body"]) if ax["body"] in bodies else 0)
        for ax in axles:
            t = ax["track"] / 2
            spots += [(-t, ax.get("y", 0.0), ax["z"]), (t, ax.get("y", 0.0), ax["z"])]

    W, H = 640 * a.ss, 480 * a.ss
    P, N, C = world_triangles(a.mesh, pose, cylinders, road_wheels, spots)
    if a.rig and rig.get("hose"):
        hp, hn, hc = rig_hose_triangles(rig["hose"])
        if len(hp):
            P, N, C = np.concatenate([P, hp]), np.concatenate([N, hn]), np.concatenate([C, hc])
    if a.machine and m.get("hose"):
        hp, hn, hc = hose_triangles(m["hose"], m.get("hose_look", {}))
        if len(hp):
            P, N, C = np.concatenate([P, hp]), np.concatenate([N, hn]), np.concatenate([C, hc])
    if a.flu:
        # a model built forward, left, up (the game's dozer's asset axes): to x left, y up, z forward
        P = P[..., [1, 2, 0]]
        N = N[..., [1, 2, 0]]
    if a.ground is not None:
        ground_y = a.ground
    else:
        ground_y = P.reshape(-1, 3)[:, 1].min()
    P = P - np.array([0.0, ground_y, 0.0])          # stand the model on y = 0 for the shadow

    # lighting: a high sun from the front left, plus sky fill
    sun = np.array([0.45, 0.8, 0.55]); sun /= np.linalg.norm(sun)
    fn = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
    fn /= np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-12)
    vn = N.mean(1); vn /= np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-12)
    nrm = np.where((np.einsum("ij,ij->i", fn, vn) > 0)[:, None], vn, fn)
    lam = np.clip(nrm @ sun, 0, 1)
    sky = 0.5 + 0.5 * nrm[:, 1]
    shaded = (C * (0.42 + 0.22 * sky + 0.62 * lam)[:, None]).clip(0, 1)

    # camera
    cen = (P.reshape(-1, 3).min(0) + P.reshape(-1, 3).max(0)) / 2
    yaw, pit = math.radians(a.yaw), math.radians(a.pitch)
    fwd = -np.array([math.sin(yaw) * math.cos(pit), math.sin(pit), math.cos(yaw) * math.cos(pit)])
    right = np.cross(fwd, [0, 1, 0]); right /= np.linalg.norm(right)
    up = np.cross(right, fwd)
    f = 1 / math.tan(math.radians(a.fov) / 2)

    def project(X, dist):
        eye = cen - fwd * dist
        rel = X - eye
        zc = rel @ fwd
        return np.stack([rel @ right / zc * f, rel @ up / zc * f], -1), zc

    size = np.linalg.norm(P.reshape(-1, 3).max(0) - P.reshape(-1, 3).min(0))
    dist = size * 1.6
    s2, _ = project(P.reshape(-1, 3), dist)
    span = s2.max(0) - s2.min(0)
    k = a.fill * W / span[0]
    k = min(k, 0.86 * H / span[1]) * a.zoom
    mid = (s2.max(0) + s2.min(0)) / 2
    if a.look:
        mid = project(np.array([[float(v) for v in a.look.split(",")]]) - [0.0, ground_y, 0.0], dist)[0][0]

    def screen(X):
        s, zc = project(X, dist)
        return np.stack([(s[..., 0] - mid[0]) * k + W / 2, (mid[1] - s[..., 1]) * k + H / 2], -1), zc

    rng = np.random.default_rng(395)
    img = sand(W, H, rng)

    # shadow: the machine flattened onto the ground along the sun, drawn into a mask, softened
    flat = P - P[..., 1:2] / sun[1] * sun
    flat[..., 1] = 0.0
    sxy, _ = screen(flat.reshape(-1, 3))
    mask = np.full((H, W), np.inf)
    raster(None, mask, sxy.reshape(-1, 3, 2), np.zeros((len(P), 3)), None, cull=False)
    m = Image.fromarray((np.isfinite(mask) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(2.5 * a.ss))
    img *= (1 - 0.42 * np.asarray(m, dtype=np.float64) / 255)[..., None]

    # the machine
    xy, zc = screen(P.reshape(-1, 3))
    zbuf = np.full((H, W), np.inf)
    raster(img, zbuf, xy.reshape(-1, 3, 2), zc.reshape(-1, 3), shaded)

    out = Image.fromarray((img.clip(0, 1) * 255).astype(np.uint8)).resize((640, 480), Image.LANCZOS)
    out.save(a.out, quality=92)
    print("wrote %s (%d triangles)" % (a.out, len(P)))


if __name__ == "__main__":
    main()
