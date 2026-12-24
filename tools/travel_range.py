"""A third travel range at 10 m/s on the Big Dig excavators (user, 2026-12-24: "on the 4 big dig excavators, can you
add a 3rd range that is 10m/s"; asked 2026-12-23: "The two excavator sizes need a 3rd gear that is 10m/s").

The drive's range is a share (0.01 to 1) of its top speed, so the top speed goes to 10 m/s and the first two ranges'
shares shrink to keep their speeds; the third is the whole. The engine's governor gets the third range's revs (rated,
for the power to run at 10 m/s) and the cab script's gear table the third position, so the dash reads gear 3. The cab's
speed gauge reads the machine's own top speed already.

Usage: python tools/travel_range.py <mod folder> <out folder> <version>
  copies the mod folder to <out folder> (which must not exist) and changes every excavator item in it.
"""
import os
import re
import shutil
import sys

TOP = 10.0


def fmt(x):
    return ("%.6f" % x).rstrip("0").rstrip(".")


def main():
    src, out, version = sys.argv[1], sys.argv[2], int(sys.argv[3])
    if os.path.exists(out):
        sys.exit("out folder exists: " + out)
    shutil.copytree(src, out, ignore=shutil.ignore_patterns("workshop.toml"))
    report = []
    cabs = set()
    for fn in sorted(os.listdir(out)):
        if not fn.endswith(".toml") or fn == "mod.toml":
            continue
        p = os.path.join(out, fn)
        t = open(p, encoding="utf-8", newline="").read()
        if "[[hydrostatic_drive]]" not in t:
            continue
        m = re.search(r"(?m)^top_speed = ([0-9.]+)(.*)$", t)
        old_top = float(m.group(1))
        old = re.search(r'(?ms)^name = "range"\nkind = "select"\npositions = \[([^\]]*)\]', t)
        shares = [float(x) for x in old.group(1).split(",")]
        assert len(shares) == 2, (fn, shares)
        new = [s * old_top / TOP for s in shares] + [1.0]
        t = t.replace(m.group(0), "top_speed = %s   # the third range's 10 m/s (travel_range.py); was %s%s"
                      % (fmt(TOP), fmt(old_top), m.group(2)))
        t = t.replace(old.group(0), old.group(0).replace(old.group(1), ", ".join(fmt(x) for x in new)))
        g = re.search(r"range_rpm = \[(\d+), (\d+)\]", t)
        rated = re.search(r"(?m)^rated_rpm = (\d+)", t).group(1)
        t = t.replace(g.group(0), "range_rpm = [%s, %s, %s]" % (g.group(1), g.group(2), rated))
        cab = re.search(r'(?m)^cab = "([^"]+)"', t).group(1)
        cabs.add((cab, tuple(shares), tuple(new)))
        open(p, "w", encoding="utf-8", newline="").write(t)
        report.append("%s: top %s -> %s m/s, ranges %s m/s, revs %s, %s, %s"
                      % (fn, fmt(old_top), fmt(TOP), ", ".join("%.2f" % (x * TOP) for x in new),
                         g.group(1), g.group(2), rated))
    for cab, shares, new in cabs:
        p = os.path.join(out, cab)
        s = open(p, encoding="utf-8", newline="").read()
        old = "local RANGE = { %s }" % ", ".join(fmt(x) for x in shares)
        assert s.count(old) == 1, (cab, old)
        s = s.replace(old, "local RANGE = { %s }   -- travel_range.py: three ranges" % ", ".join(fmt(x) for x in new))
        open(p, "w", encoding="utf-8", newline="").write(s)
        report.append("%s: gear table %s" % (cab, ", ".join(fmt(x) for x in new)))
    assert len({c[0] for c in cabs}) == len(cabs), "one cab script shared by items with different ranges"
    mp = os.path.join(out, "mod.toml")
    mt = open(mp, encoding="utf-8", newline="").read()
    mt, n = re.subn(r"(?m)^version = \d+$", "version = %d" % version, mt, count=1)
    assert n == 1
    open(mp, "w", encoding="utf-8", newline="").write(mt)
    print("\n".join(report))


if __name__ == "__main__":
    main()
