"""Limits the game checks when it loads a mod and dt_check does not. python tools/game_limits.py <mod folder>..."""
import glob, os, struct, sys, tomllib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mesh_io

CUT_HALF = 0.02     # m: a cutting or bearing body's box, in every half extent

# what a soil tool's body may not state: one that cuts, or bears by a table { edge }; bears = true alone may (the game's refusal of the 988 forks, v35)
SOIL_FIXED = ("friction", "damping", "linear_damping", "angular_damping", "velocity_steps", "position_steps")

UNITS = ('ram', 'steer', 'roll_spring', 'track_pair', 'wheel', 'frame', 'track', 'motor', 'gear', 'diff', 'clutch', 'brake', 'exciter', 'seat', 'control', 'filter', 'engine', 'pump', 'hydrostatic_drive', 'wheel_drive', 'road_drive', 'grade_hold', 'hitch', 'container', 'tailgate', 'intake', 'shaker', 'jaw', 'value')     # the rows that share one list of names (the kit's guide)


def fnv1a64(data):
    h = 0xCBF29CE484222325
    for b in data:
        h = ((h ^ b) * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return h


def model_faults(mod, name, t):
    """A far copy made from another .mesh, and a driver whose holds the model lacks or which hang from different parts."""
    out, m = [], t.get("model", {})
    if not isinstance(m, dict) or "file" not in m:
        return out
    path = os.path.join(mod, m["file"])
    if "coarse" in m:
        with open(os.path.join(mod, m["coarse"]), "rb") as f:
            code = struct.unpack_from("<4sIQ", f.read(16))[2]
        with open(path, "rb") as f:
            if fnv1a64(f.read()) != code:
                out.append("%s: %s was made from another mesh (stale)" % (name, m["coarse"]))
    # a paint row whose area the model lacks (the refusal of pack v93: burlap)
    if m.get("paint"):
        have = mesh_io.area_names(path)
        out += ["%s: [model.paint] %s names no paint area of %s" % (name, n, m["file"]) for n in m["paint"] if n not in have]
    # a driver on another part than the seat's own (the refusal of shake test 4)
    sits = {s.get("name"): s.get("part") for s in t.get("seat", []) if isinstance(s, dict)}
    for d in t.get("driver", []):
        if d.get("on") is not None and sits.get(d.get("seat")) != d["on"]:
            out.append("%s: [[driver]] on = %r is not [[seat]] %r's part" % (name, d["on"], d.get("seat")))
    for d in t.get("driver", []):
        parts = mesh_io.read_mesh(path)["parts"]
        up = {p[0]: p[1] for p in parts}
        holds = []
        for h in d["hands"] + d["feet"]:
            rows = h.get("levers", [h] if "part" in h else []) + ([h["cross"]] if "cross" in h else [])
            holds += [(r["part"], r.get("mark", h.get("mark"))) for r in rows]
        for p, mark in holds:
            for n in [p, "%s_%s" % (p, mark)]:
                if n not in up:
                    out.append("%s: the driver holds %r, which the model has not" % (name, n))
        if len({up.get(p) for p in [d["on"]] + [p for p, _ in holds]}) > 1:
            out.append("%s: the driver's seat and holds hang from different parts" % name)
    return out


def faults(mod):
    out = []
    for fn in sorted(glob.glob(os.path.join(mod, "*.toml"))):
        with open(fn, "rb") as f:
            t = tomllib.load(f)
        out += model_faults(mod, os.path.basename(fn), t)
        # a unit's name is its own across every row but the bodies' and joints' own two lists (the game's refusal of planer v63)
        seen = {}
        for kind, rows in t.items():
            rows = rows if isinstance(rows, list) else [rows]
            for r in rows:
                if isinstance(r, dict) and isinstance(r.get("name"), str) and kind in UNITS:
                    if r["name"] in seen:
                        out.append("%s: [[%s]] %r has the name of a [[%s]]" % (os.path.basename(fn), kind, r["name"], seen[r["name"]]))
                    seen[r["name"]] = kind
        # every joint between a plane's child and its parent is a hinge along its normal (the game's refusal of the hook-on 395 v1)
        hung = {j["child"]: j for j in t.get("joint", []) if isinstance(j, dict) and "child" in j}
        for q in t.get("plane", []):
            b, n = q["child"], q["normal"]
            while b != q["parent"]:
                j = hung.get(b)
                if j is None:
                    out.append("%s: [[plane]] %r: %r does not hang from %r" % (os.path.basename(fn), q["name"], q["child"], q["parent"]))
                    break
                x = j.get("axis") or [0, 0, 0]
                dot = abs(sum(u * v for u, v in zip(x, n))) if j.get("kind") == "hinge" else 0
                size = (sum(u * u for u in x) * sum(v * v for v in n)) ** 0.5
                if not size or dot / size < 0.9999985:     # cos 0.1 degree
                    out.append("%s: [[plane]] %r crosses [[joint]] %r, which is no hinge along its normal" % (os.path.basename(fn), q["name"], j["name"]))
                b = j["parent"]
        bodies = t.get("body", [])
        for b in bodies if isinstance(bodies, list) else []:
            if not isinstance(b, dict) or not ("cut" in b or isinstance(b.get("bears"), dict)):
                continue
            for k in SOIL_FIXED:
                if k in b:
                    out.append("%s: cutting or bearing body %r states %s, which the game fixes for a soil tool" % (os.path.basename(fn), b.get("name"), k))
            for v in b.values():
                for s in v if isinstance(v, list) else []:
                    if isinstance(s, dict) and "box" in s and min(s["box"]) < CUT_HALF - 1e-9:
                        out.append("%s: cutting or bearing body %r has a box of half extents %s, under %.2f m" % (os.path.basename(fn), b.get("name"), s["box"], CUT_HALF))
    author = ""
    p = os.path.join(mod, "mod.toml")
    if os.path.exists(p):
        with open(p, "rb") as f:
            author = tomllib.load(f).get("author", "")
    if len(author.encode()) > 64:
        out.append("mod.toml: author is over 64 bytes")
    return out


if __name__ == "__main__":
    bad = 0
    for m in sys.argv[1:]:
        for x in faults(m):
            bad += 1
            print("REFUSED BY THE GAME:", m, x)
    print("game limits:", "%d fault(s)" % bad if bad else "ok")
    sys.exit(1 if bad else 0)
