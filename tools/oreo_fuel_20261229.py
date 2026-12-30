"""Oreo's fuel update of 2026-12-29 (Oreo's copy of the pack, numbered 62, made on our v29) put onto our master fuel files.

  python tools/oreo_fuel_20261229.py <Oreo's pack> <our v29 pack> <fuel folder to change> <our D8 rake> <new D8 rake folder>

F5 refuels and F6 services, apart; one press on foot at an RGC tank or truck; readings for the F2 panel in every view; a machine sent
back keeps fuel, hours and wear (so our keep_fuel for the paver goes); a fuel truck is billed as it gives.
Taken from Oreo's 352, whose files keep our comments; every machine has the same change."""
import os, re, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fuel_build as f

theirs, ours, fuel, rake, rake_out = sys.argv[1:]
for kind, title in (("step", "RGC fuel system"), ("render", "RGC fuel system"), ("cab", "RGC DIAGNOSTICS")):
    fn = "bigdig352_%s.luau" % kind
    a, b = f.rd(ours, fn), f.rd(theirs, fn)
    i, j = a.index("\n" + f.RULE + "\n-- " + title), b.index("\n" + f.RULE + "\n-- " + title)
    assert a[:i] == b[:j], "%s: changed outside the fuel part too" % fn
    t = f.carry(a[i:].rstrip("\n"), b[j:].rstrip("\n"), f.rd(fuel, "master_%s.luau" % kind), "master " + kind)
    if kind == "step":
        t = f.once(t, 'return { "Big Dig 352", "Bucket teeth", 0,', 'return { "@SHORT@", "@PART@", if @POWER@ then 1 else 0,')
    f.wr(t, fuel, "master_%s.luau" % kind)
c = f.rd(fuel, "master_controls.toml")
c = f.once(c, 'label = "Refuel / service (hold)"\nkind = "hold"\nkey = "@KEY@"\npad = "Y"\n',
           'label = "Refuel (hold)"\nkind = "hold"\nkey = "@KEY@"\npad = "Y"\n\n[[control]]\nname = "rgc_service"\nlabel = "Service (hold)"\nkind = "hold"\nkey = "F6"\n')
f.wr(c, fuel, "master_controls.toml")
m = f.rd(fuel, "machines.toml")
m = re.sub(r'(?m)^key = "[RO]"', 'key = "F5"', m)
m = re.sub(r'(?m)^keep_fuel = .*\n', "", m)
f.wr(m, fuel, "machines.toml")
# the D8 rake: Oreo's files, where ours were still what they were made from
shutil.copytree(rake, rake_out)
for fn in ("crawler_dozer.luau", "crawler_dozer_cab.luau", "crawler_dozer_render.luau"):
    assert f.rd(rake, fn) == f.rd(ours, fn), fn
    f.wr(f.rd(theirs, fn), rake_out, fn)
f.wr(f.carry(f.rd(ours, "d8_rake.toml"), f.rd(theirs, "d8_rake.toml"), f.rd(rake, "d8_rake.toml"), "d8_rake.toml"), rake_out, "d8_rake.toml")
t = f.rd(rake_out, "mod.toml")
f.wr(re.sub(r"(?m)^version = (\d+)", lambda k: "version = %d" % (int(k[1]) + 1), t, count=1), rake_out, "mod.toml")
