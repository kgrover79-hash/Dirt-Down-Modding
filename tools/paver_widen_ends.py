"""Concrete paver: two faults of widening, seen in the save of 2026-12-28 15:43.

  python tools/paver_widen_ends.py <mod folder>          (changes it in place, v40 to v41)

The pour watch called the old slab itself missing where the pan stood over 10 cm above it. Widening, the old slab is left out.

An old slab that ends in a ramp has a slumped, ragged end. The host fitted that as a 12 % cross slope and carried it over the new
part, whose corner dipped 1.2 m. A look whose slope is over 4 % off that of 2 m back, or whose height jumps by over 8 cm, is now replaced
by that road carried on: the slope held, the height on its grade. After 2 m of such looks the old slab is taken as it is."""
import os, re, sys

STEP = [("if not concrete or old and math.abs(h - h0) <= 0.01 and y - h > 0.10 then",
         "if not concrete or old and not kit.widen and math.abs(h - h0) <= 0.01 and y - h > 0.10 then")]
HOST = [
    ("tried = -1e9, was = {}", "tried = -1e9, odd = 0, ref = nil, ref2 = nil, was = {}"),
    ("        if c >= 3 then kit.m = math.clamp((c * slh - sl * sh) / (c * sll - sl * sl), -0.12, 0.12) end\n",
     """        local m = if c >= 3 then math.clamp((c * slh - sl * sh) / (c * sll - sl * sl), -0.12, 0.12) else kit.m
        local mid, count = sh / c - m * sl / c, #kit.looks
        if count >= 16 then      -- v41: off the road of 2 m back: the old slab's ragged end, that road goes on
            local b = if kit.odd > 0 then kit.ref else kit.looks[count - 7]
            local a = if kit.odd > 0 then kit.ref2 else kit.looks[count - 15]
            local l, o, at_ = kit.looks[count], sl / c, kit.s + lz
            local g = math.clamp((b.y - a.y + (b.m - a.m) * o) / math.max(0.25, b.s - a.s), -0.12, 0.12)
            if kit.odd < 8 and (math.abs(m - b.m) > 0.04 or math.abs(sh / c - l.y - l.m * o - g * (at_ - l.s)) > 0.08) then
                kit.odd += 1
                kit.ref, kit.ref2 = b, a
                m, mid = b.m, b.y + g * (at_ - b.s)
            else
                kit.odd = 0
            end
        end
        kit.m = m
"""),
    ("y = sh / c - kit.m * sl / c, m = kit.m,", "y = mid, m = m,"),
]


def main(d):
    for fn, edits in (("concrete_paver_step.luau", STEP), ("concrete_paver_render.luau", HOST)):
        f = os.path.join(d, fn)
        s = open(f, encoding="utf-8").read()
        for a, b in edits:
            assert s.count(a) == 1, (s.count(a), a)
            s = s.replace(a, b)
        assert len(s.encode()) < 65536, (fn, len(s.encode()))
        open(f, "w", encoding="utf-8", newline="\n").write(s)
    f = os.path.join(d, "mod.toml")
    s = re.sub(r"(?m)^version = (\d+)", lambda k: "version = %d" % (int(k[1]) + 1), open(f, encoding="utf-8").read(), count=1)
    open(f, "w", encoding="utf-8", newline="\n").write(s)


if __name__ == "__main__":
    main(sys.argv[1])
