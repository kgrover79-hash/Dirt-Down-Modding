r"""Draft the Big Dig firm-soil loader mod (loader_mods\bigdig_firm_soil\mod.toml): raises soil `bearing` in the game's
materials/materials.toml by [[site_edit]], anchored on each material's name so it never touches Real Drainage's anchors
(cut / wet_bearing lines, gravel's bearing line). Checks each find against the live file (the loader's cache copy with
Real Drainage's infiltration lines taken out, and with them in), so each must match exactly once either way.

Run:  python tools\build_firm_soil.py
"""
import os, re
CACHE = r"C:\Program Files (x86)\Steam\steamapps\common\Dirt Town\mods\.cache\materials\materials.toml"
OUT = r"C:\AI Work\loader_mods\bigdig_firm_soil\mod.toml"
SCALE = 1.5
CSCALE = 1.5
SOILS = ["dirt", "clay", "topsoil", "duff", "moraine", "sand"]

live = open(CACHE, encoding="utf-8").read().replace("\r\n", "\n")
base = re.sub(r"(?m)^infiltration = .*\n", "", live)

def esc(s):
    return s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")

rows = []
for name in SOILS:
    m = re.search(r'name = "%s"\n(?:(?!\[\[material\]\]).)*?\nbearing = (\d+)\n' % name, base, re.S)
    assert m, name
    find = m.group(0)
    old = int(m.group(1)); new = int(round(old * SCALE / 1000.0)) * 1000
    rep = find[:-len("bearing = %d\n" % old)] + "bearing = %d\n" % new
    for txt in (base, live):
        assert txt.count(find) == 1, (name, txt.count(find))
    rows.append((name, "bearing", old, new, find, rep))

# compact_pressure: the pressure over which the soil packs (and drops) under a load. Anchored from the soil's
# wet_bearing line (Real Drainage inserts its line just before it, never inside this block) down to it.
for name in SOILS:
    blk = re.search(r'name = "%s"\n(.*?)(?=\[\[material\]\]|\Z)' % name, base, re.S).group(1)
    m = re.search(r"(?m)^wet_bearing = .*\n(?:.*\n)*?compact_pressure = (\d+)\n", blk)
    assert m, name
    find = m.group(0)
    old = int(m.group(1)); new = int(round(old * CSCALE / 1000.0)) * 1000
    rep = find[:-len("compact_pressure = %d\n" % old)] + "compact_pressure = %d\n" % new
    tail = blk[m.end():].splitlines(True)     # lines after it, added one by one until the find is unique
    while base.count(find) != 1 or live.count(find) != 1:
        nxt = tail.pop(0)
        find += nxt; rep += nxt
    for txt in (base, live):
        assert txt.count(find) == 1, (name, "compact", txt.count(find))
    rows.append((name, "compact_pressure", old, new, find, rep))

out = ['name = "Big Dig firm soil"', 'version = "1.1"', 'author = "Big Dig"',
       'description = "Firmer ground: each soft soil bears %.1fx the load before it gives way, and packs down only under %.1fx the pressure, so heavy machines sink less. Digging and drainage are unchanged."' % (SCALE, CSCALE),
       'loader = "2.0"', "",
       "# Edits materials/materials.toml in memory (the loader's [[site_edit]]); data.pack stays intact. Each find runs from the",
       "# material's name to its bearing line, so it is unique and leaves Real Drainage's anchors alone. Built by tools/build_firm_soil.py.", ""]
for name, key, old, new, find, rep in rows:
    out += ["# %s: %s %d -> %d Pa" % (name, key, old, new), "[[site_edit]]", 'file = "materials/materials.toml"',
            'find = "%s"' % esc(find), 'replace = "%s"' % esc(rep), ""]
open(OUT, "w", encoding="utf-8", newline="\n").write("\n".join(out))
for name, key, old, new, *_ in rows:
    print("%-8s %-17s %7d -> %7d" % (name, key, old, new))
