"""The excavators' house pushes loose dirt (user, 2026-12-24: "the mods we did on the bumper for the 988 should also
apply to the house on the excavators"): `grains = true` on the house body, every box of it meeting the loose dirt,
gravel and snow. Its boxes already reach the drawn counterweight (395 to z -4.75, the mesh -4.76; 352 to -3.69), so
none is stretched as the 988's was.

Usage: python tools/house_grains.py <mod folder>   (changes every item with a "house" body in place; run on a build)
"""
import os
import re
import sys


def main():
    folder = sys.argv[1]
    for fn in sorted(os.listdir(folder)):
        if not fn.endswith(".toml") or fn == "mod.toml":
            continue
        p = os.path.join(folder, fn)
        t = open(p, encoding="utf-8", newline="").read()
        m = re.search(r'(?ms)^\[\[body\]\]\nname = "house"\n.*?(?=^shape = )', t)
        if not m:
            continue
        blk = m.group(0)
        assert "grains" not in blk and "bears" not in blk and "cut" not in blk, fn
        shape = re.search(r"(?m)^shape = .*$", t[m.end():]).group(0)
        assert "grains" not in shape, fn
        t = t[:m.end()] + "grains = true   # the house pushes loose dirt (house_grains.py)\n" + t[m.end():]
        open(p, "w", encoding="utf-8", newline="").write(t)
        print("%s: house grains = true" % fn)


if __name__ == "__main__":
    main()
