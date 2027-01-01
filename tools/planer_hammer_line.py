"""The cold planer's card says whether the hammer teeth are on:  python tools/planer_hammer_line.py <folder>   (in place, once)

A HAMMER TEETH line on the seat card, lit and "on" while they are on, clickable like H, and a message when H switches them.
Run after merge_pack.py on the fuel pack, and on the plain planer.
"""
import os, re, sys, tomllib
d = sys.argv[1]
p = os.path.join(d, "bigdig_cold_planer.toml")
t = open(p, encoding="utf-8", newline="").read()
t, n = re.subn(r'(name = "hammer_off"\r?\n)label = "Hammer teeth off"(\r?\n)', r'\1label = "Hammer teeth"\2shows = "not hammer_off.value"\2', t)
assert n == 1
assert [c for c in tomllib.loads(t)["control"] if c["name"] == "hammer_off"][0]["shows"] == "not hammer_off.value"
open(p, "w", encoding="utf-8", newline="").write(t)
p = os.path.join(d, "bigdig_planer_step.luau")
t = open(p, encoding="utf-8", newline="").read()
t, n = re.subn(r'^([ \t]*pulse\(dt,[ \t]*cutting and machine\.lever\("hammer_off"\)[ \t]*<[ \t]*0?\.5\))', lambda m: '''    if machine.occupied() and machine.running() then
        local off = machine.lever("hammer_off") >= 0.5
        if level.hammer ~= nil and level.hammer ~= off then machine.toast(if off then "Hammer teeth off" else "Hammer teeth on") end
        level.hammer = off
    end
''' + m[0], t, flags=re.M)
assert n == 1, n
open(p, "w", encoding="utf-8", newline="").write(t)
print(d, "hammer teeth on the card")
