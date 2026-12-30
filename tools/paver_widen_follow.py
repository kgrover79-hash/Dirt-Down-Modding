"""Concrete paver: widening followed its own guess, not the old slab (v43 to v44). Seen in the save of 2026-12-29 10:03.

  python tools/paver_widen_follow.py <mod folder>          (changes it in place)

v41's "road of 2 m back" carried height and grade on from looks it had guessed itself. Where two old slabs meet unevenly the guess
ran 0.55 m under the old slab, and up to 0.2 m over it. Now nothing is guessed:
- the cross slope is the middle one of the last 17 looks (4 m), so a ragged end or a gap of up to 2 m has no say in it;
- the height is always the old slab's own at the joint; from look to look it changes by at most 16 % of the way driven."""
import os, re, sys

HOST = [
    ("tried = -1e9, odd = 0, ref = nil, ref2 = nil, was = {}", "tried = -1e9, was = {}"),
    ("""        local mid, count = sh / c - m * sl / c, #kit.looks
""", """        local raw, last_ = m, kit.looks[#kit.looks]
        local ms = kit.t[4]          -- v44: the middle cross slope of the last 4 m, the height always the old slab's own
        table.clear(ms)
        ms[1] = m
        for k = math.max(1, #kit.looks - 15), #kit.looks do ms[#ms + 1] = kit.looks[k].raw end
        table.sort(ms)
        m = ms[(#ms + 1) // 2]
        local mid = sh / c - m * sl / c
        if last_ ~= nil then
            local most = 0.16 * math.max(0.25, kit.s + lz - last_.s)
            mid = math.clamp(mid, last_.y - most, last_.y + most)
        end
"""),
    ("y = mid, m = m,", "y = mid, m = m, raw = raw,"),
]


def main(d):
    f = os.path.join(d, "concrete_paver_render.luau")
    s = open(f, encoding="utf-8").read()
    for a, b in HOST:
        assert s.count(a) == 1, (s.count(a), a)
        s = s.replace(a, b)
    a = s.index("        if count >= 16 then      -- v41")
    b = s.index("        kit.m = m\n", a)
    s = s[:a] + s[b:]
    assert "kit.odd" not in s and "kit.ref" not in s
    assert len(s.encode()) < 65536, len(s.encode())
    open(f, "w", encoding="utf-8", newline="\n").write(s)
    f = os.path.join(d, "mod.toml")
    if os.path.exists(f):
        s = re.sub(r"(?m)^version = (\d+)", lambda k: "version = %d" % (int(k[1]) + 1), open(f, encoding="utf-8").read(), count=1)
        open(f, "w", encoding="utf-8", newline="\n").write(s)


if __name__ == "__main__":
    main(sys.argv[1])
