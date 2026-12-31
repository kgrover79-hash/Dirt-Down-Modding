"""The cab view follows the bucket on machines with a [bracket]:  python tools/cab_follow.py <item .toml> <y> <z> ...   (in place, once)

A [coupler] machine's cab view finds the bucket by itself. One with a [bracket] must say where to look, `cab_follow` in its seat: a point
in the pinned tool's own frame, about the middle of its load. Without the line the player's setting "Cab follows the bucket" does nothing.
"""
import sys, tomllib
a = sys.argv[1:]
for p, y, z in zip(a[::3], a[1::3], a[2::3]):
    t = open(p, encoding="utf-8", newline="").read()
    assert "cab_follow" not in t and tomllib.loads(t).get("bracket"), p
    i = t.index("eye = [", t.index("[[seat]]"))
    t = t[:i] + "cab_follow = [0.0, %s, %s]             # the middle of the buckets' load, in their frame\n" % (y, z) + t[i:]
    assert tomllib.loads(t)["seat"][0]["cab_follow"] == [0, float(y), float(z)]
    open(p, "w", encoding="utf-8", newline="").write(t)
    print(p, "cab follows", y, z)
