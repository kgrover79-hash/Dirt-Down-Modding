"""Seat card lines (game build d92831bb5c11 on: [[control]] shows). A game older than that refuses the key.
python tools/seat_lines.py <finished concrete_paver folder> <new folder> <version or 0 to keep>"""
import os, re, shutil, sys

def once(t, a, b):
    assert t.count(a) == 1, (t.count(a), a[:80])
    return t.replace(a, b)

def rd(p): return open(p, encoding="utf-8", newline="").read()
def wr(p, t): open(p, "w", encoding="utf-8", newline="").write(t)

def line(t, name, old, new, shows):
    nl = "\r\n" if "\r\n" in t else "\n"
    return once(t, f'name = "{name}"{nl}label = "{old}"{nl}', f'name = "{name}"{nl}label = "{new}"{nl}shows = "{shows}.value"{nl}')

def paver(src, out, version):
    shutil.copytree(src, out)
    p = os.path.join(out, "concrete_paver.toml"); t = rd(p); nl = "\r\n" if "\r\n" in t else "\n"
    t = line(t, "grade_lock", "Grade lock (hold this level)", "Grade lock", "grade_lock")
    t = line(t, "widen", "Widen: match the existing slab on / off", "Match old slab", "widen")
    t = line(t, "cruise", "Cruise on / off (the range's speed)", "Cruise", "cruise_on")
    t = once(t, f'[[value]]{nl}name = "drive_ask"', f'[[value]]{nl}name = "cruise_on"     # 1 while cruise drives, for its line on the seat card{nl}{nl}[[value]]{nl}name = "drive_ask"')
    wr(p, t)
    p = os.path.join(out, "concrete_paver_step.luau"); t = rd(p); nl = "\r\n" if "\r\n" in t else "\n"
    t = once(t, 'drive = machine.value("drive_ask"), cruise = false,', 'drive = machine.value("drive_ask"), cruiseOn = machine.value("cruise_on"), cruise = false,')
    a = "    kit.drive:set(if kit.cruise then 1 else math.clamp(throttle, -1, 1))"
    t = once(t, a, a + nl + "    kit.cruiseOn:set(if kit.cruise then 1 else 0)")
    wr(p, t)
    if version:
        p = os.path.join(out, "mod.toml"); t = rd(p); t, n = re.subn(r"(?m)^version = \d+", f"version = {version}", t); assert n == 1; wr(p, t)

if __name__ == "__main__":
    paver(sys.argv[1], sys.argv[2], int(sys.argv[3]))
