"""Sixth test for the cab shake. Test 5: the whole page shook, with or without its lookup; the arm, the lookup and hard work did not.
Left: Part:show changing HOW MANY parts are drawn. 27 is the page that hides by sliding (run from C:\\AI Work), 28 only that.
Fifth: Test 4: one spin, slide, turn, show or reading the machine alone is fine. Here the page as it is, without its
lookup, the combinations, the lookup and plain work. python tools/shake_test6.py <third set> <new folder>"""
import os, re, shutil, sys, tomllib
src, out = sys.argv[1:]
os.makedirs(out)
for n in os.listdir(src):
    if not n.startswith(("shake", "page_")) and n not in ("mod.toml", "calc_cab.luau", "figures_cab.luau", "noground_cab.luau", "slow_cab.luau"): shutil.copyfile(os.path.join(src, n), os.path.join(out, n))
rd = lambda n: open(os.path.join(src, n), encoding="utf-8").read()
def wr(n, s): open(os.path.join(out, n), "w", encoding="utf-8", newline="\n").write(s)
t0, cab = rd("shake13_no_ground.toml"), rd("nodig_cab.luau")
full = rd("bigdig395_mass_cab.luau")
U, N = (re.search(r"local R, U, N = vector.create\([^)]*\), vector.create\(([^)]*)\), vector.create\(([^)]*)\)", full).group(i) for i in (1, 2))
WRAP = '''
-- the one thing this test machine does
do
    local before, t, said = cab, 0, false
    %s
    function cab(dt, fresh)
        before(dt, fresh)
        t += dt
        if not said and t > 5 then said = true print("shake test: %s still running after 5 s") end
        %s
    end
end
'''
PAGE = re.search(r"local function digPage\(\).*?\nend\n(?=digPage\(\))", full, re.S)
LOOK = re.search(r"    local function which\(.*?\n    end\n", full, re.S).group(0)
KEYS = re.search(r"    local TOOLS = \{.*?\n    \}\n", full, re.S).group(0)
ARM = """local N = vector.create(%s)
    local boom, stick, cpl = machine.part("cab_dig_boom"), machine.part("cab_dig_stick"), machine.part("cab_dig_cpl")""" % N
SPINS = """boom:spin(machine.joint("boom_joint"), N)
        stick:spin(-machine.joint("stick_joint"), N)
        cpl:spin(-machine.joint("bucket_joint"), N)"""
fixed = open("mods_still1/bigdig395/bigdig395_mass_cab.luau", encoding="utf-8").read()
V = [("shake27_page_fixed", "SHAKE TEST 27 - the page, fixed", "fixed", None),
     ("shake28_count", "SHAKE TEST 28 - ten parts on and off", 'local some = {}\n    for _, d in { "v1", "r1" } do for _, s in { "a", "b", "c", "d", "e" } do some[#some + 1] = machine.part("cab_dig_" .. d .. s) end end',
      "for _, p in some do p:show(t % 0.4 < 0.2) end")]
for i, n, top, body in V:
    c = cab.rstrip("\n") + "\n" + WRAP % (top, i, body) if body else full
    if top == "fixed": c = fixed
    if not body: c = c.rstrip("\n") + "\n" + WRAP % ("", i, "")
    wr(i + "_cab.luau", c)
    t = re.sub(r'(?m)^name = "SHAKE TEST 13[^"]*"', 'name = "%s"' % n, t0, count=1)
    t, c = re.subn(r'(?m)^cab = .*$', 'cab = "%s_cab.luau"' % i, t, count=1); assert c == 1 and n in t
    tomllib.loads(t); wr(i + ".toml", t)
os.remove(os.path.join(out, "nodig_cab.luau")); os.remove(os.path.join(out, "bigdig395_mass_cab.luau"))
wr("mod.toml", 'format = 2\nid = "bigdig_shake_test"\nname = "Big Dig shake test"\nauthor = "Big Dig"\nversion = 6\n' + "".join('\n[[item]]\nid = "%s"\nfile = "%s.toml"\n' % (v[0], v[0]) for v in V))
