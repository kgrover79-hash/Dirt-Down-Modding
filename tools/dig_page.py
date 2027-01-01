"""The excavators' own dig page on the cab's lower tablet: python tools/dig_page.py <mod folder> <item stem>   (in place, once)

The game's [[screen]] page = "dig" needs its own [coupler]; ours carry a [bracket] (tools/flip_395.py). So this draws the same
things with model parts and the cab script: the machine from the side with its arm and the tool on it, the ground along the arm,
the held grade, cut or fill to it, the teeth's depth and reach, and the revs. It takes the place of the dozer's grade page and
its light bars. The silhouettes are taken off the models. Run after roof_352.py; make the far copy again after.
"""
import math, os, re, sys, tomllib
import numpy as np
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import game_limits, mesh_io

DT = np.dtype([("p", "<3f4"), ("n", "<3f4"), ("c", "u1", 4)])
ORANGE, GREY, STEEL, DARK = (237, 158, 26), (92, 97, 106), (190, 194, 202), (44, 48, 56)
SOIL, GREEN, RED, BLUE, WHITE, DIM = (138, 98, 58), (60, 225, 105), (240, 70, 55), (80, 160, 255), (235, 240, 245), (120, 132, 148)
TOOLS = {"bigdig352": [("bd352_gd2050_bucket", "bigdig352_gd2050"), ("bd352_gd1750_bucket", "bigdig352_gd1750"),
                       ("bd352_sd_bucket", "bigdig352_sd"), ("bd352_hd_bucket", "bigdig352_hd"), ("bd352_breaker", "bigdig352_breaker")],
         "bigdig395": [("bd395_gp_bucket", "bigdig395_gp"), ("bd395_mass_bucket", "bigdig395_mass_bucket"), ("t90_rock_bucket", "bigdig395_90t_rock"),
                       ("t90_sorting_bucket", "bigdig395_90t_sorting"), ("t90_rock_claw", "bigdig395_90t_claw"), ("bd395_breaker", "bigdig395_breaker")]}
TOOLS["bigdig395_mass"] = [TOOLS["bigdig395"][i] for i in (1, 0, 2, 3, 4, 5)]
_own = dict(TOOLS)                                       # every tool fits every bracket: the other machine's come after its own
TOOLS = {k: v + _own["bigdig395" if k == "bigdig352" else "bigdig352"] for k, v in _own.items()}
OLD = ("cab_scr3_house", "cab_scr3_tl", "cab_scr3_tr",   # the tablet's old swing page (the item leaves it out as well)
       "cab_scr2", "cab_scr2_boom", "cab_scr2_stick", "cab_scr2_bkt")   # and the FRONT tablet over it, which the dig page does away with
NG = 24                                                  # ground samples


def rd(p):
    return open(p, encoding="utf-8", newline="").read().replace("\r\n", "\n")


def wr(p, t):
    open(p, "w", encoding="utf-8", newline="\n").write(t)


def world_of(m):
    w = []
    for _, parent, o, _ in m["parts"]:
        w.append(np.array(o, float) + (w[parent] if parent >= 0 else 0))
    return w


def tris(m, names, all_parts=False):
    w, out = world_of(m), []
    for (p, _, _), v, ix in zip(m["prims"], m["verts"], m["idx"]):
        if all_parts or m["parts"][p][0] in names:
            out.append((np.frombuffer(v, DT)["p"].astype(float) + w[p])[np.array(ix).reshape(-1, 3)])
    return np.concatenate(out)


def spine(t, step, trim=0.0):
    """The outline of triangles seen from the side, as (z, low, high) columns: their mask's lowest and highest filled point."""
    zy = t[:, :, [2, 1]]
    lo, hi, px = zy.min((0, 1)), zy.max((0, 1)), 0.02
    size = np.ceil((hi - lo) / px).astype(int) + 3
    img = Image.new("1", tuple(int(v) for v in size))
    d = ImageDraw.Draw(img)
    for q in ((zy - lo) / px + 1):
        d.polygon([tuple(p) for p in q], fill=1)
    a = np.array(img)
    n = max(2, int(round((hi[0] - lo[0]) / step)))
    cols = []
    for i in range(n + 1):
        c = int(round(1 + (hi[0] - lo[0]) / px * i / n))
        ys = np.nonzero(a[:, max(0, c - 2):c + 3].any(1))[0]
        if len(ys):
            if trim:                                     # rails, mirrors and masts: what fills little of the column's top is left off
                full = a[:, max(0, c - 6):c + 7].mean(1) > 0.6
                ys = np.nonzero(full)[0] if full.any() else ys
            cols.append((lo[0] + (hi[0] - lo[0]) * i / n, lo[1] + (ys[0] - 1) * px, lo[1] + (ys[-1] - 1) * px))
    return cols


def drop_front(m):
    """Take the FRONT tablet's case off: every triangle that lies whole in the box behind its screen."""
    w, q = world_of(m), tris(m, ("cab_scr2",))
    e = np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0])
    a = np.linalg.norm(e, axis=1)
    n = e[a.argmax()] / a.max()
    n = n if n[2] < 0 else -n                            # toward the driver
    p = q.reshape(-1, 3)
    c = (p.min(0) + p.max(0)) / 2
    r = np.cross([0, 1, 0], n)
    r /= np.linalg.norm(r)
    u = np.cross(n, r)
    hw, hh = np.abs((p - c) @ r).max() * 1.06 + 0.002, np.abs((p - c) @ u).max() * 1.08 + 0.002
    gone = 0
    for i, (part, _, _) in enumerate(m["prims"]):
        if m["parts"][part][0] not in ("house", "cab_fittings"):
            continue
        ix = np.array(m["idx"][i]).reshape(-1, 3)
        t = (np.frombuffer(m["verts"][i], DT)["p"].astype(float) + w[part])[ix] - c
        x, y, z = t @ r, t @ u, t @ n
        cut = ((np.abs(x) < hw) & (np.abs(y) < hh) & (z < 0.012) & (z > -0.065 * hw / 0.109)).all(1)
        if cut.any():
            left = ix[~cut]
            assert len(left)
            keep, new = np.unique(left, return_inverse=True)
            m["verts"][i] = np.frombuffer(m["verts"][i], DT)[keep].tobytes()
            m["idx"][i] = [int(k) for k in new.reshape(-1)]
            gone += int(cut.sum())
    print("  the FRONT tablet's case: %d triangles off" % gone)


def turn_x(deg):
    a = math.radians(deg)
    return np.array([[1, 0, 0], [0, math.cos(a), -math.sin(a)], [0, math.sin(a), math.cos(a)]])


def about(axis, deg):
    u = np.array(axis, float)
    u /= np.linalg.norm(u)
    a = math.radians(deg)
    k = np.array([[0, -u[2], u[1]], [u[2], 0, -u[0]], [-u[1], u[0], 0]])
    return np.eye(3) + math.sin(a) * k + (1 - math.cos(a)) * k @ k


def tool_tris(folder, name):
    if not os.path.exists(os.path.join(folder, name + ".toml")):     # the other machine's mod, beside this one
        folder = os.path.join(os.path.dirname(os.path.abspath(folder)), "bigdig352" if name.startswith("bd352") else "bigdig395")
    t = tomllib.loads(rd(os.path.join(folder, name + ".toml")))
    m = mesh_io.read_mesh(os.path.join(folder, t["model"]["file"]))
    rx, _, rz = t["model"].get("rot_deg", [0, 0, 0])
    R = (np.diag([-1, -1, 1.0]) if abs(rz) == 180 else np.eye(3)) @ turn_x(rx)          # Rz.Ry.Rx
    q = tris(m, (), True) @ R.T + np.array(t["model"].get("offset", [0, 0, 0]))
    return t, q


SEG = {"a": (0, 1), "b": (1, .5), "c": (1, -.5), "d": (0, -1), "e": (-1, -.5), "f": (-1, .5), "g": (0, 0)}


class Page:
    def __init__(self, m, stem):
        self.m = m
        idx = [i for i, p in enumerate(m["parts"]) if p[0] == "cab_scr3"][0]
        self.parent = [i for i, p in enumerate(m["parts"]) if p[0] == "cab_fittings"][0]
        self.base = world_of(m)[self.parent]
        t = tris(m, ("cab_scr3",))
        e = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
        area = np.linalg.norm(e, axis=1)
        face = [k for k in np.argsort(-area)[:4] if e[k][2] < 0]                         # toward the driver
        p = t[face].reshape(-1, 3)
        self.n = e[face[0]] / area[face[0]]
        low = p[p[:, 1] < p[:, 1].mean()]
        self.o = low[low[:, 0].argmax()]                                                 # low on the driver's left
        r = low[low[:, 0].argmin()] - self.o
        self.w = np.linalg.norm(r)
        self.r = r / self.w
        self.u = np.cross(self.n, self.r)
        self.h = float(((p - self.o) @ self.u).max())
        self.k = self.w / 0.169
        self.parts = {}

    def at(self, u, v, layer):
        return self.o + self.r * u + self.u * v + self.n * (0.0012 + 0.0006 * layer)

    def part(self, name, parent=None, u=0.0, v=0.0):
        """A part whose origin stands at u, v of the page."""
        P = self.parts.get(parent)
        o = self.at(u, v, 0)
        i = len(self.m["parts"])
        self.m["parts"].append([name, P["i"] if P else self.parent, [float(x) for x in o - (P["o"] if P else self.base)], [0.0, 0.0, 0.0, 1.0]])
        self.parts[name] = dict(i=i, o=o, u=u, v=v, verts=[], idx=[])
        return name

    def quad(self, name, pts, col, layer):
        """pts: four (u, v) on the page, counter-clockwise to the driver."""
        P = self.parts[name]
        a = sum(pts[i][0] * pts[(i + 1) % 4][1] - pts[(i + 1) % 4][0] * pts[i][1] for i in range(4))
        if a < 0:
            pts = pts[::-1]
        b = len(P["verts"])
        for u, v in pts:
            P["verts"].append((self.at(u, v, layer) - P["o"], self.n, tuple(col) + (255,)))
        P["idx"] += [b, b + 1, b + 2, b, b + 2, b + 3]

    def rect(self, name, u0, v0, u1, v1, col, layer):
        self.quad(name, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)], col, layer)

    def text(self, name, s, u, v, h, col, layer=9):
        """Letters as rectangles off a font's mask; u, v their low left, h the capitals' height. Gives the width."""
        f = ImageFont.truetype("arialbd.ttf", 15)
        box = f.getbbox(s)
        im = Image.new("L", (box[2] + 2, box[3] + 2))
        ImageDraw.Draw(im).text((0, 0), s, fill=255, font=f)
        a = np.array(im) > 110
        rows = np.nonzero(a.any(1))[0]
        a = a[rows[0]:rows[-1] + 1]
        px = h / a.shape[0]
        done = np.zeros_like(a)
        for y in range(a.shape[0]):
            for x in range(a.shape[1]):
                if a[y, x] and not done[y, x]:
                    x1 = x
                    while x1 < a.shape[1] and a[y, x1] and not done[y, x1]:
                        x1 += 1
                    y1 = y
                    while y1 < a.shape[0] and a[y1, x:x1].all() and not done[y1, x:x1].any():
                        y1 += 1
                    done[y:y1, x:x1] = True
                    self.rect(name, u + x * px, v + h - y1 * px, u + x1 * px, v + h - y * px, col, layer)
        return a.shape[1] * px

    def digit(self, name, u, v, w, h, col):
        """Seven bars, a part each: name .. a to g; u, v the digit's low left."""
        t = h * 0.075
        for s, (x, y) in SEG.items():
            cu, cv = u + w / 2 + x * (w / 2 - t), v + h / 2 + y * (h / 2 - t)
            n = self.part(name + s, "cab_dig", cu, cv)
            if s in "adg":
                self.rect(n, cu - w / 2 + 2.2 * t, cv - t, cu + w / 2 - 2.2 * t, cv + t, col, 9)
            else:
                self.rect(n, cu - t, cv - h / 4 + 1.3 * t, cu + t, cv + h / 4 - 1.3 * t, col, 9)

    def flush(self):
        for P in self.parts.values():
            if P["idx"]:
                v = np.zeros(len(P["verts"]), DT)
                v["p"], v["n"], v["c"] = [q[0] for q in P["verts"]], [q[1] for q in P["verts"]], [q[2] for q in P["verts"]]
                self.m["prims"].append([P["i"], 10, None])
                self.m["verts"].append(v.tobytes())
                self.m["idx"].append(list(P["idx"]))


def lua(v):
    return "{ " + ", ".join(v) + " }"


def main(folder, stem):
    path = os.path.join(folder, stem + ".toml")
    text = rd(path)
    d = tomllib.loads(text)
    assert "dig_err" not in text, "it has the page already"
    mesh_path = os.path.join(folder, d["model"]["file"])
    m = mesh_io.read_mesh(mesh_path)
    body = {b["name"]: b for b in d["body"]}
    joint = {j["name"]: j for j in d["joint"]}
    drop_front(m)
    keep = [i for i, q in enumerate(m["prims"]) if m["parts"][q[0]][0] not in OLD]
    assert len(keep) < len(m["prims"])
    for key in ("prims", "verts", "idx"):
        m[key] = [m[key][i] for i in keep]
    pg = Page(m, stem)
    k = pg.k

    # ---- the picture's scale: from behind the house to past the longest tool at full stretch
    names = TOOLS[stem]
    boom, stick, pin = (np.array(joint[j]["at"]) for j in ("boom_joint", "stick_joint", "bucket_joint"))
    house = spine(tris(m, ("house",)), 0.45, 1.0)
    far, org = 2.9, np.array(body["rotator"]["origin"])
    for fn, _ in names:                                  # the longest tool, whichever way it is curled
        b, q = tool_tris(folder, fn)
        w = (q + np.array(b["hooks"]["offset"]) + np.array(d["bracket"]["bar"]) - org - np.array(b["hooks"]["bar"]) + org - pin).reshape(-1, 3)
        far = max(far, float(np.hypot(w[:, 1], w[:, 2]).max()))
    zmin, zmax = house[0][0] - 0.3, pin[2] + far
    s = (pg.w - 0.008 * k) / (zmax - zmin)
    v_low, v_top = 0.0665 * k, pg.h - 0.004 * k          # the picture's floor and ceiling on the page
    v0 = v_low + 5.6 * s                                 # the tracks' level
    U = lambda z: 0.004 * k + (z - zmin) * s
    V = lambda y: v0 + y * s

    root = pg.part("cab_dig")
    pg.rect(root, 0.002 * k, 0.0635 * k, pg.w - 0.002 * k, 0.0641 * k, DIM, 1)
    pg.rect(root, 0.002 * k, 0.0335 * k, pg.w - 0.002 * k, 0.0341 * k, DIM, 1)
    pic = pg.part("cab_dig_pic", root)

    def shape(name, cols, col, layer):
        for a, b in zip(cols, cols[1:]):
            pg.quad(name, [(U(a[0]), V(a[1])), (U(b[0]), V(b[1])), (U(b[0]), V(b[2])), (U(a[0]), V(a[2]))], col, layer)

    # the ground: short strips, each slid to its sample's height and turned to its slope; the first and last stand half in
    gz = [zmin + 0.35 + (zmax - zmin - 0.7) * i / (NG - 1) for i in range(NG)]
    dz = gz[1] - gz[0]
    for i, z in enumerate(gz):
        n = pg.part("cab_dig_g%d" % (i + 1), pic, U(z), V(0))
        hw = dz * (0.56 if 0 < i < NG - 1 else 0.45)
        pg.rect(n, U(z - hw), V(-0.42), U(z + hw), V(-0.12), (84, 60, 38), 1)
        pg.rect(n, U(z - hw), V(-0.14), U(z + hw), V(0), SOIL, 2)
    # the machine
    base = spine(tris(m, ("base",)), 0.6)
    b0, b1 = base[0][0], base[-1][0]
    c = 0.45
    shape(pic, [(b0 - 0.1, c, 0.75), (b0 + 0.35, 0.02, 1.0), (b1 - 0.35, 0.02, 1.0), (b1 + 0.1, c, 0.75)], DARK, 3)
    shape(pic, house, GREY, 4)
    eye = d["seat"][0]["eye"]
    pg.quad(pic, [(U(eye[2] - 0.35), V(eye[1] - 0.7)), (U(eye[2] + 0.75), V(eye[1] - 0.7)), (U(eye[2] + 0.6), V(eye[1] + 0.15)), (U(eye[2] - 0.35), V(eye[1] + 0.15))], (96, 150, 190), 5)
    # the arm, each piece hung on its pin
    pg.part("cab_dig_boom", pic, U(boom[2]), V(boom[1]))
    shape("cab_dig_boom", spine(tris(m, ("boom",)), 0.35), ORANGE, 6)
    pg.part("cab_dig_stick", "cab_dig_boom", U(stick[2]), V(stick[1]))
    shape("cab_dig_stick", spine(tris(m, ("stick",)), 0.35), (214, 136, 14), 7)
    pg.part("cab_dig_cpl", "cab_dig_stick", U(pin[2]), V(pin[1]))
    shape("cab_dig_cpl", spine(tris(m, ("coupler",)), 0.15), DIM, 5)
    # the tools, each both ways round, in the coupler's frame
    org, bar = np.array(body["rotator"]["origin"]), np.array(d["bracket"]["bar"])
    mid = np.array(joint["flip_joint"]["at"])
    rows = []
    for i, (fn, key) in enumerate(names):
        t, q = tool_tris(folder, fn)
        off = np.array(t["hooks"]["offset"]) + (bar - org) - np.array(t["hooks"]["bar"])       # its origin in the bracket's frame
        lo, hi = q.min((0, 1)), q.max((0, 1))
        bx = [np.array(sh["at"]) for b in t["body"] for sh in b["shape"]]
        assert all((lo - 0.3 < p).all() and (p < hi + 0.3).all() for p in bx), (fn, "its model and boxes stand apart", lo, hi)
        face = [b["cut"]["face"]["at"] for b in t["body"] if "face" in b.get("cut", {})]
        lip = np.array([0, t["bucket"]["strike_lip"][1], t["bucket"]["strike_lip"][0]]) if "bucket" in t else np.array(face[0]) if face else \
            q.reshape(-1, 3)[q.reshape(-1, 3)[:, 1].argmax()] * np.array([0, 1, 1])
        for way, deg in (("n", 180), ("f", 0)):
            F = about(joint["flip_joint"]["axis"], deg)
            w = (q + off + org - mid) @ F.T + mid
            n = pg.part("cab_dig_t%d%s" % (i + 1, way), "cab_dig_cpl", U(pin[2]), V(pin[1]))
            shape(n, spine(w, 0.22), STEEL, 6)
        rows.append('{ key = "%s", y = %.3f, z = %.3f, oy = %.3f, oz = %.3f }' % (key, lip[1] + off[1], lip[2] + off[2], off[1], off[2]))
        print("  %-20s lip y %.3f z %.3f from the bracket" % (fn, lip[1] + off[1], lip[2] + off[2]))
    # the held grade: a dashed line about the swing axis' height, slid and tipped
    gm = U((zmin + zmax) / 2)
    pg.part("cab_dig_grade", pic, gm, V(0))
    span = pg.w - 0.010 * k
    for i in range(15):
        a = gm - span / 2 + span * i / 15
        pg.rect("cab_dig_grade", a, V(0) - 0.0005 * k, a + span / 15 * 0.65, V(0) + 0.0005 * k, GREEN, 8)

    # ---- the figures
    for n, word, col in (("cut", "CUT", RED), ("fill", "FILL", BLUE), ("on", "ON GRADE", GREEN), ("off", "HOLD OFF", DIM)):
        pg.text(pg.part("cab_dig_" + n, root), word, 0.006 * k, 0.0435 * k, 0.0105 * k, col)
    val = pg.part("cab_dig_val", root)
    pg.rect(val, 0.1155 * k, 0.0395 * k, 0.1177 * k, 0.0417 * k, WHITE, 9)
    pg.text(val, "m", 0.152 * k, 0.0395 * k, 0.0065 * k, DIM)
    for i, u in enumerate((0.102, 0.120, 0.136)):
        pg.digit("cab_dig_v%d" % (i + 1), u * k, 0.0395 * k, 0.0115 * k, 0.0190 * k, WHITE)
    for word, u in (("DEPTH m", 0.006), ("REACH m", 0.063), ("RPM", 0.120)):
        pg.text(root, word, u * k, 0.0240 * k, 0.0060 * k, DIM)
    H, W, y = 0.0145 * k, 0.0088 * k, 0.0055 * k
    pg.rect(pg.part("cab_dig_minus", root), 0.0055 * k, y + H / 2 - 0.0009 * k, 0.0105 * k, y + H / 2 + 0.0009 * k, WHITE, 9)
    for pre, us in (("d", (0.0125, 0.0265, 0.0385)), ("r", (0.063, 0.075, 0.089)), ("e", (0.120, 0.1315, 0.143))):
        for i, u in enumerate(us):
            pg.digit("cab_dig_%s%d" % (pre, i + 1), u * k, y, W, H, WHITE)
    pg.rect(root, 0.0229 * k, y, 0.0247 * k, y + 0.0018 * k, WHITE, 9)
    pg.rect(root, 0.0854 * k, y, 0.0872 * k, y + 0.0018 * k, WHITE, 9)
    t = H * 0.075                                        # the revs' last figure is always 0
    for q in ((0, 0, W, 2 * t), (0, H - 2 * t, W, H), (0, 0, 2 * t, H), (W - 2 * t, 0, W, H)):
        pg.rect(root, 0.1545 * k + q[0], y + q[1], 0.1545 * k + q[2], y + q[3], WHITE, 9)
    pg.flush()
    size = mesh_io.write_mesh(mesh_path, m)
    assert size <= 16 << 20 and len(m["parts"]) <= 1024 and len(m["prims"]) <= 2048, (size, len(m["parts"]))

    # ---- the item
    text = re.sub(r"(?m)^\[\[screen\]\]\n(?:[a-z_]+ = [^\n]*\n)+\n?", "", text)
    text = re.sub(r"(?m)^\[\[light_bar\]\]\n(?:[a-z_]+ = [^\n]*\n)+\n?", "", text)
    assert "grade_screen" not in text
    for key in ("lit", "inside"):
        text, c = re.subn(r"(?m)^(%s = \[[^\n]*)\]" % key, r'\1, "cab_dig"]', text)
        assert c == 1, key
    text = text.replace("\n[[plane]]\n", "\n# ---- The dig page (tools/dig_page.py): metres the teeth must rise to the held grade, 999 with no hold; read by the cab\n"
                        "[[value]]\nname = \"dig_err\"\n\n[[plane]]\n", 1)
    assert tomllib.loads(text)["value"]
    wr(path, text)
    walk = os.path.join(folder, d["model"]["walk"])
    t, c = re.subn(r'mesh_hash = "[0-9a-f]+"', 'mesh_hash = "%016x"' % game_limits.fnv1a64(open(mesh_path, "rb").read()), rd(walk), count=1)
    assert c == 1
    wr(walk, t)

    # ---- the scripts
    step = os.path.join(folder, d["scripts"]["step"])
    wr(step, rd(step).rstrip("\n") + STEP)
    cab_from = os.path.join(folder, d["scripts"]["cab"])
    cab_to = os.path.join(folder, stem + "_cab.luau")    # the Mass has shared the 395's: now each has its own
    marks = dict(RY="%.4f" % org[1], RZ="%.4f" % org[2], NG=NG, Z0="%.4f" % gz[0], DZ="%.4f" % dz, S="%.7f" % s, HY="%.4f" % joint["slew_joint"]["at"][1], LEN=len(names),
                 R=", ".join("%.6f" % x for x in pg.r), U=", ".join("%.6f" % x for x in pg.u), N=", ".join("%.6f" % x for x in pg.n),
                 LOW="-5.6", TOP="%.2f" % ((v_top - v0) / s), MIDZ="%.3f" % ((zmin + zmax) / 2), HZ="%.4f" % joint["slew_joint"]["at"][2],
                 TOOLS=",\n        ".join(rows), LBOOM="%.3f" % (stick[2] - boom[2]), LSTICK="%.3f" % (pin[2] - stick[2]), BY="%.3f" % boom[1])
    old = rd(cab_from)
    if "Dig page (tools/dig_page.py)" in old:            # already the 395's page: back to what stood before it
        old = old[:old.index("\n-- " + "=" * 70 + "\n-- Dig page (tools/dig_page.py)")]
    wr(cab_to, old.rstrip("\n") + "\n" + re.sub(r"@([A-Z0-9]+)@", lambda g: str(marks[g.group(1)]), CAB))
    if cab_to != cab_from:
        text = rd(path)
        text, c = re.subn(r'(?m)^cab = "[^"]*"', 'cab = "%s_cab.luau"' % stem, text)
        assert c == 1
        wr(path, text)
    print("%s: %d parts, %.2f of 16 MB, scale %.2f mm a metre, picture %.1f to %.1f m high" % (
        stem, len(m["parts"]), size / 2 ** 20, s * 1000, -5.6, (v_top - v0) / s))


STEP = '''

-- ======================================================================
-- The dig page's cut or fill (tools/dig_page.py): the hold can be asked only here, the cab reads it off the value.
-- ======================================================================
do
    local dStep = step
    local dHold = machine.grade("hold")
    local dErr = machine.value("dig_err")
    function step(dt)
        dStep(dt)
        dErr:set(if dHold:engaged() then math.clamp(dHold:error(), -99, 99) else 999)
    end
end
'''

CAB = '''
-- ======================================================================
-- Dig page (tools/dig_page.py), on the lower tablet: the machine from the side, the ground along the arm, the held grade, cut or
-- fill to it, the teeth's depth under the tracks and their reach from the swing axis, and the revs. The game's own page needs its
-- own coupler. The work is spread over the frames: the arm every one, a quarter of the ground, the figures in turn.
-- ======================================================================
local function digPage()
    local R, U, N = vector.create(@R@), vector.create(@U@), vector.create(@N@)
    local S = @S@                       -- metres on the page for one on the site
    local NG, Z0, DZ = @NG@, @Z0@, @DZ@
    local LOW, TOP = @LOW@, @TOP@        -- the picture's floor and ceiling, m from the tracks' level
    local HY, HZ = @HY@, @HZ@            -- the swing axis in the machine
    local RY, RZ = @RY@, @RZ@            -- the bracket's origin in the machine
    local TOOLS = {                      -- teeth and origin in the bracket's frame
        @TOOLS@,
    }
    local function p(n: string): any return machine.part("cab_dig_" .. n) end
    local house, rot, frame = machine.body("house"), machine.body("rotator"), machine.body("frame")
    local err = machine.value("dig_err")
    local pic, boom, stick, cpl, line = p("pic"), p("boom"), p("stick"), p("cpl"), p("grade")
    local ground, gy, gd, gon = {}, {}, {}, {}      -- the strips, their heights as read, as drawn, and whether they show
    for i = 1, NG do ground[i], gy[i], gd[i], gon[i] = p("g" .. i), 0, 0, true end
    local seen: { [any]: boolean } = {}
    -- Hidden is slid back behind the screen, never Part:show: each change in how many parts are drawn makes the whole cab twitch
    -- for a frame, and the figures change all the time while the machine moves (shake tests of 1 January 2027).
    local HERE, AWAY = vector.create(0, 0, 0), N * -0.010
    local function show(part: any, on: boolean)
        if seen[part] ~= on then
            seen[part] = on
            part:slide(if on then HERE else AWAY)
        end
    end
    local tools = {}
    for i = 1, #TOOLS do tools[i] = { p("t" .. i .. "n"), p("t" .. i .. "f") } end
    local SEGS = { "a", "b", "c", "d", "e", "f", "g" }
    local ON = { [0] = "abcdef", "bc", "abged", "abgcd", "fgbc", "afgcd", "afgedc", "abc", "abcdefg", "abcdfg" }
    local digits, was = {}, {}
    for _, n in { "v1", "v2", "v3", "d1", "d2", "d3", "r1", "r2", "r3", "e1", "e2", "e3" } do
        local d = {}
        for i, s in SEGS do d[i] = p(n .. s) end
        digits[n] = d
    end
    local function put(n: string, v: number)      -- -1 is blank
        if was[n] == v then return end
        was[n] = v
        local on = ON[v] or ""
        for i, s in SEGS do show(digits[n][i], string.find(on, s, 1, true) ~= nil) end
    end
    local function number3(n: string, v: number, first: number)      -- three figures of a whole number, blank before `first`
        v = math.clamp(math.floor(v + 0.5), 0, 999)
        local a, b = v // 100, v // 10 % 10
        put(n .. "1", if a == 0 and first > 1 then -1 else a)
        put(n .. "2", if a == 0 and b == 0 and first > 2 then -1 else b)
        put(n .. "3", v % 10)
    end
    local cut, fill, onGrade, off, val, minus = p("cut"), p("fill"), p("on"), p("off"), p("val"), p("minus")
    local dot = vector.dot
    local tick, tool, ask, pan = -1, 1, 0, 0
    local isNear = false
    local kept: { [string]: number } = {}
    local function steady(n: string, v: number): number      -- a figure that hangs between two numbers stays on the one it shows
        local w = kept[n]
        if w == nil or math.abs(v - w) > 0.8 then
            w = math.floor(v + 0.5)
            kept[n] = w
        end
        return w
    end

    -- the tool on the coupler: by the loader's list of machines, the one that stands where a tool hung there would;
    -- 0 none of ours. Without the loader's list the first is drawn.
    local function which(at: vector, up: vector, fwd: vector): number
        if world == nil or world.nearest == nil then return 1 end
        local best, near = 0, 1.5
        for i, t in TOOLS do
            local ok, found, d = pcall(world.nearest, at + up * t.oy + fwd * t.oz, t.key)
            if ok and found ~= nil and type(d) == "number" and d < near then best, near = i, d end
        end
        -- a pinned tool may be listed where it was picked up: then the one whose seat, its carrier's, is taken
        local list = ""
        if best == 0 then
            for i, t in TOOLS do
                local ok, found, d = pcall(world.nearest, at, t.key)
                if ok and found ~= nil and type(d) == "number" then
                    local ok2, x = pcall(world.info, found.name)
                    local sat = ok2 and type(x) == "table" and x.occupied == true
                    list ..= string.format(" %d:%.1f%s", i, d, if sat then "*" elseif ok2 and x ~= nil then "" else "?")
                    if sat and best == 0 then best = i end
                end
            end
        end
        if best ~= tool and list ~= "" then print("dig page: listed" .. list) end
        if best ~= tool then print(string.format("dig page: tool %d at %.2f m", best, near)) end
        return best
    end

    local cBefore = cab
    function cab(dt, fresh)
        cBefore(dt, fresh)
        tick += 1
        if fresh then ask = 0 end
        local b, s, k, f = machine.joint("boom_joint"), machine.joint("stick_joint"), machine.joint("bucket_joint"), machine.joint("flip_joint")
        boom:spin(b, N)
        stick:spin(-s, N)
        cpl:spin(-k, N)
        local hp, hu, hf = house:position(), house:up(), house:forward()
        local rp, ru, rf = rot:position(), rot:up(), rot:forward()
        -- a body's position is the machine's zero carried along with it, not its own origin: from there to the swing axis and the bracket
        hp += hu * HY + hf * HZ
        rp += ru * RY + rf * RZ
        ask -= dt
        if ask <= 0 then
            ask = 1
            tool = which(rp, ru, rf)
        end
        local way = if f > 90 then 1 else 2
        for i, t in tools do
            show(t[1], i == tool and way == 1)
            show(t[2], i == tool and way == 2)
        end
        local t = TOOLS[tool]
        local lip = if t then rp + ru * t.y + rf * t.z else rp
        local d = lip - hp
        local ly, lz = dot(d, hu) + HY, dot(d, hf) + HZ      -- the teeth in the machine as it leans
        local pin = rp - hp
        local top = math.max(ly, dot(pin, hu) + HY, @BY@ + @LBOOM@ * math.sin(math.rad(b))) + 1.2
        local want = if ly < LOW + 0.6 then LOW + 0.6 - ly elseif top > TOP then math.max(TOP - top, -4) else 0
        pan += (want - pan) * (if fresh then 1 else math.min(1, dt / 0.3))
        pic:slide(U * (pan * S))

        -- the ground along the arm: a quarter of its strips a frame
        local part = tick % 4
        for i = 1, NG do
            if fresh or i % 4 == part then
                gy[i] = HY + 2 - house:height(vector.create(0, HY + 2, Z0 + (i - 1) * DZ)) / math.max(0.3, hu.y)
            end
        end
        -- drawn every frame, eased to what was read, so that a swing over uneven ground rolls by and does not jump
        local kg = if fresh then 1 else 1 - math.exp(-dt / 0.12)
        for i = 1, NG do gd[i] += (gy[i] - gd[i]) * kg end
        for i = 1, NG do
            local y = gd[i]
            local slack = if gon[i] then 0.15 else -0.15
            local on = y + pan > LOW + 0.45 - slack and y + pan < TOP - 0.1 + slack
            local back = on and not gon[i]
            gon[i] = on
            show(ground[i], on)
            if on and (fresh or back or i % 2 == tick % 2) then      -- half of them a tick, for the game's limit of work
                local a, z = if i > 1 then i - 1 else 1, if i < NG then i + 1 else NG
                ground[i]:slide(U * (y * S))
                ground[i]:spin(math.clamp(math.deg(math.atan2(gd[z] - gd[a], (z - a) * DZ)), -60, 60), N)
            end
        end

        -- the held grade, level through the point over or under the teeth
        local e = err:get()
        local held = e < 900
        local lean = math.atan2(hf.y, hu.y)
        local gl = ly + e / math.max(0.3, hu.y) - math.tan(lean) * (@MIDZ@ - lz)
        local on = held and gl + pan > LOW + 0.4 and gl + pan < TOP - 0.2 and math.abs(lean) < 0.2
        show(line, on)
        if on then
            line:slide(U * (gl * S))
            line:spin(-math.deg(lean), N)
        end

        -- the figures, about ten times a second, one set a frame
        local turn = if fresh then -1 else tick % 6
        if turn == 0 or fresh then
            isNear = math.abs(e) < (if isNear then 0.025 else 0.02)
            local near = isNear
            show(off, not held)
            show(onGrade, held and near)
            show(cut, held and not near and e < 0)
            show(fill, held and not near and e > 0)
            show(val, held)
            if held then number3("v", steady("v", math.abs(e) * 100), 1) else for i = 1, 3 do put("v" .. i, -1) end end
        end
        if turn == 2 or fresh then
            local deep = frame:position().y - lip.y
            local cm = steady("d", deep * 100)
            show(minus, cm < 0)
            number3("d", math.min(999, math.abs(cm)), 1)
        end
        if turn == 3 or fresh then
            local level = vector.normalize(vector.create(hf.x, 0, hf.z))
            number3("r", steady("r", math.max(0, dot(lip - hp, level)) * 10), 2)
        end
        if turn == 4 or fresh then number3("e", steady("e", machine.rpm() / 10), 3) end
    end
end
digPage()
'''

main(sys.argv[1], sys.argv[2])
