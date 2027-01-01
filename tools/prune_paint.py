"""Drops the [model.paint] rows whose paint area the model does not have (the game refuses the whole mod for one).
python tools/prune_paint.py <item.toml>..."""
import os, re, sys, tomllib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mesh_io

def prune(p):
    s = open(p, encoding="utf-8", newline="").read(); m = tomllib.loads(s)["model"]
    have = mesh_io.area_names(os.path.join(os.path.dirname(p), m["file"]))
    gone = [n for n in m.get("paint", {}) if n not in have]
    a = s.index("[model.paint]"); b = s.find("\n[", a); head, sec, tail = s[:a], s[a:b], s[b:]
    for n in gone:
        sec, k = re.subn(r"(?m)^%s = .*\n" % re.escape(n), "", sec); assert k == 1, n
    open(p, "w", encoding="utf-8", newline="").write(head + sec + tail)
    left = set(tomllib.loads(head + sec + tail)["model"]["paint"]); assert left <= have
    print(p, "dropped", gone, "| areas without a row:", sorted(have - left))

if __name__ == "__main__":
    for p in sys.argv[1:]: prune(p)
