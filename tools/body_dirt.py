"""The excavators' whole body meets loose dirt the way the game's own excavator does (user, 2026-12-31: "the body is not
pushing through dirt"; kit examples/crawler_excavator).

frame: `grains = true` (it met no loose dirt at all).
house: `bears = { edge = 0.25, under_friction = 0.0 }` beside its `grains = true`, every box `ground = false`: it rests
on the ground without cutting it and loose dirt does not push it back. No mass, centre of mass or box size changes.

Usage: python tools/body_dirt.py <mod folder>   (every item with a "frame" and a "house" body, in place; run on a copy,
before mod_coarse.py)
"""
import os
import re
import sys


def body(t, name):
    m = re.search(r'(?ms)^\[\[body\]\]\nname = "%s"\n.*?(?=^\[)' % name, t)
    return m and (m.start(), m.end(), m.group(0))


def main():
    folder = sys.argv[1]
    done = 0
    for fn in sorted(os.listdir(folder)):
        if not fn.endswith(".toml") or fn == "mod.toml":
            continue
        p = os.path.join(folder, fn)
        t = open(p, encoding="utf-8", newline="").read()
        if not (body(t, "frame") and body(t, "house")) or "[[track_pair]]" not in t:
            continue
        a, b, blk = body(t, "house")
        assert "bears" not in blk and "\ngrains = true" in blk, fn
        new, n = re.subn(r"(?m)^grains = true.*$", "grains = true\nbears = { edge = 0.25, under_friction = 0.0 }   "
                         "# rests on the ground, loose dirt does not push it back, as the game's (body_dirt.py)", blk)
        assert n == 1, fn
        new = new.replace("ground = true", "ground = false")
        new, n = re.subn(r"(?m)^friction = .*\n", "", new)      # the game fixes a bearing body's own
        assert n == 1, fn
        t = t[:a] + new + t[b:]
        a, b, blk = body(t, "frame")
        assert "grains" not in blk, fn
        new, n = re.subn(r"(?m)^shape = ", "grains = true   # pushes loose dirt, as the game's (body_dirt.py)\nshape = ", blk)
        assert n == 1, fn
        t = t[:a] + new + t[b:]
        open(p, "w", encoding="utf-8", newline="").write(t)
        done += 1
        print("%s: frame grains, house bears" % fn)
    assert done, "no excavator in " + folder


if __name__ == "__main__":
    main()
