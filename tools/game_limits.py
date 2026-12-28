"""Limits the game checks when it loads a mod and dt_check does not. python tools/game_limits.py <mod folder>..."""
import glob, os, sys, tomllib

CUT_HALF = 0.02     # m: a cutting body's box, in every half extent

UNITS = ('ram', 'steer', 'roll_spring', 'track_pair', 'wheel', 'frame', 'track', 'motor', 'gear', 'diff', 'clutch', 'brake', 'exciter', 'seat', 'control', 'filter', 'engine', 'pump', 'hydrostatic_drive', 'wheel_drive', 'road_drive', 'grade_hold', 'hitch', 'container', 'tailgate', 'intake', 'shaker', 'jaw', 'value')     # the rows that share one list of names (the kit's guide)


def faults(mod):
    out = []
    for fn in sorted(glob.glob(os.path.join(mod, "*.toml"))):
        with open(fn, "rb") as f:
            t = tomllib.load(f)
        # a unit's name is its own across every row but the bodies' and joints' own two lists (the game's refusal of planer v63)
        seen = {}
        for kind, rows in t.items():
            rows = rows if isinstance(rows, list) else [rows]
            for r in rows:
                if isinstance(r, dict) and isinstance(r.get("name"), str) and kind in UNITS:
                    if r["name"] in seen:
                        out.append("%s: [[%s]] %r has the name of a [[%s]]" % (os.path.basename(fn), kind, r["name"], seen[r["name"]]))
                    seen[r["name"]] = kind
        bodies = t.get("body", [])
        for b in bodies if isinstance(bodies, list) else []:
            if not isinstance(b, dict) or "cut" not in b:
                continue
            for v in b.values():
                for s in v if isinstance(v, list) else []:
                    if isinstance(s, dict) and "box" in s and min(s["box"]) < CUT_HALF - 1e-9:
                        out.append("%s: cutting body %r has a box of half extents %s, under %.2f m" % (os.path.basename(fn), b.get("name"), s["box"], CUT_HALF))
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
