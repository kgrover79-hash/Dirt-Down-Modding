"""Concrete paver: the thin bare lines at a pour's start and round a pile of dirt.

  python tools/paver_thin_lines.py <mod folder>          (changes it in place, v41 to v42)

Ground the plow has not cut (the first 2 m of a pour, a pile over 1 m above the slab's base) is skimmed and poured at the second look,
if it shows no concrete. The cell next to poured ones has a skin of their concrete on it by then, so it was left standing, a line of
dirt one cell wide. A cell that was never filled and stands too high is now skimmed and poured whatever it shows.

The render script is at the game's 65536 bytes, so its comments on the cab's dials and lamps are left out from here on."""
import os, re, sys

HOST = [
    ("                    q[6], q[7] = clock + 45, 0\n",
     "                    q[6], q[7] = clock + 45, if need > 0.005 then 0 else 0.5       -- v42: 0.5: stood too high, not filled\n"),
    ("""then name = "concrete" end
                if name == "concrete" then
""", """then name = "concrete" end
                if q[7] == 0.5 then
                    q[7] = 0
                    if name == "concrete" and h - q[3] > 0.02 then name = "a skin of concrete" end       -- its neighbours'
                end
                if name == "concrete" then
"""),
]
GROUND = "-- v21: the ground work (multiplayer)."


def main(d):
    f = os.path.join(d, "concrete_paver_render.luau")
    s = open(f, encoding="utf-8").read()
    for a, b in HOST:
        assert s.count(a) == 1, (s.count(a), a)
        s = s.replace(a, b)
    if GROUND in s:
        i = s.index(GROUND)
        head = s[:i].split("\n")
        s = "\n".join(l for k, l in enumerate(head) if k == 0 or k == len(head) - 1 or not l.lstrip().startswith("--")) + s[i:]
    assert len(s.encode()) < 65536, len(s.encode())
    open(f, "w", encoding="utf-8", newline="\n").write(s)
    f = os.path.join(d, "mod.toml")
    s = re.sub(r"(?m)^version = (\d+)", lambda k: "version = %d" % (int(k[1]) + 1), open(f, encoding="utf-8").read(), count=1)
    open(f, "w", encoding="utf-8", newline="\n").write(s)


if __name__ == "__main__":
    main(sys.argv[1])
