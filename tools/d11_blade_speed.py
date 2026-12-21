"""D11 blade rams at the game's dozer's speed at the blade (the user, 2026-12-20, replacing the 25% of 2026-12-15).

Usage: python tools/d11_blade_speed.py <D11 mod folder> <new version>

Each of lift_ram, tilt_ram and pitch_ram gets rate_deg = the game dozer's rate x its lever / the D11 ram's lever, so
the blade moves at the stock dozer's linear speed (examples/crawler_dozer): lift 28.648 deg/s on 2.04 m, tilt 22.918 on
1.7 m, pitch 28.648 on 0.8 m. Edits the folder's three item files and its mod.toml version in place.
"""
import os, re, sys, tomllib

GAME = {"lift_ram": (28.6478897, 2.04), "tilt_ram": (22.9183118, 1.7), "pitch_ram": (28.6478897, 0.8)}

folder, version = sys.argv[1], int(sys.argv[2])
for item in ("bigdig_d11.toml", "bigdig_d11_cd.toml", "bigdig_d11_u915.toml"):
    p = os.path.join(folder, item)
    t = open(p, encoding="utf-8").read()
    rams = {r["name"]: r for r in tomllib.loads(t)["ram"]}
    for name, (rate, lever) in GAME.items():
        new = rate * lever / rams[name]["lever"]
        t, n = re.subn(r'(\[\[ram\]\]\nname = "%s"\n(?:[^\[\n][^\n]*\n)*?)rate_deg = [0-9.]+[^\n]*\n' % name,
                       r'\g<1>rate_deg = %.4f   # %.2f m/s at the blade, as the game dozer (d11_blade_speed.py)\n'
                       % (new, rate * lever * 3.14159265 / 180), t)
        assert n == 1, (item, name)
        print("%-22s %-10s %.4f deg/s" % (item, name, new))
    tomllib.loads(t)
    open(p, "w", encoding="utf-8", newline="\n").write(t)
m = os.path.join(folder, "mod.toml")
t = open(m, encoding="utf-8").read()
t, n = re.subn(r'(?m)^version = \d+', "version = %d" % version, t, count=1)
assert n == 1
open(m, "w", encoding="utf-8", newline="\n").write(t)
