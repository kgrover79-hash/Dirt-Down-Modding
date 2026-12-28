"""Concrete paver: the pour watch judges only spots the pan went over.

  python tools/paver_watch_curves.py <mod folder>          (changes it in place)

A spot is picked 3.4 m ahead of the machine. In a turn or in crab the outer ones slide off the slab's side before the pan gets
there, and were called bare. Now each spot's place across the pan is noted as the pan's line passes, and one off its end is left out.

The rear crawlers also throw a film of dirt on the slab's edges once it is laid (saves from 2026-12-28), and the loader names only
the top layer. So each spot is looked at all the way from the pan to the row's last look, and one that was concrete once is poured.

And in the host's script: widening past the old slab's end, the search for it took every frame, and the cut's last 2 m stayed open.
The search now runs once every 0.25 m, whether it finds anything or not. From there on the watch judges only the ground cut up to
the old slab's end: the paver drives on over ground that nobody was going to pour."""
import os, re, sys

HOST = [
    ("was = {}, wasOld = {}, wasN = 0, t = {", "tried = -1e9, was = {}, wasOld = {}, wasN = 0, t = {"),
    ("kit.looks, kit.s, kit.side, kit.seed, kit.prime = {}, 0, 0, 0, 0.5", "kit.looks, kit.s, kit.side, kit.seed, kit.prime, kit.tried = {}, 0, 0, 0, 0.5, -1e9"),
    ("elseif #looks == 0 or kit.s + PROBE_Z >= looks[#looks].s + 0.25 then\n                    marked = true",
     "elseif (#looks == 0 or kit.s + PROBE_Z >= looks[#looks].s + 0.25) and math.abs(kit.s - kit.tried) >= 0.25 then\n                    kit.tried = kit.s                -- v39: found or not, the filling goes on\n                    marked = true"),
]

EDITS = [
    ("-- Is there concrete behind the pan? After 3 m", """-- v40: a widening pour past the old slab's end (looked for 1.0 m ahead). Rows on the ground beyond it are let go, no new
-- ones are noted; those before it are still judged. Returns whether it is past it.
function kit.pastEnd(laying: boolean, paveOn: boolean): boolean
    if not laying or not kit.widen or (paveOn and kit.side ~= 0) then
        kit.past = false
    elseif paveOn and not kit.past then
        kit.past = true
        local w = kit.watch
        local p, fw = hull:position(), hull:forward()
        while w.tail >= w.head and w.tail >= w.due do
            local d = w.rows[(w.tail - 1) % 32 + 1]
            if (d[10] - p.x) * fw.x + (d[11] - p.z) * fw.z <= 1.0 then break end
            w.rows[(w.tail - 1) % 32 + 1] = false
            w.tail -= 1
        end
    end
    return kit.past == true
end

-- Is there concrete behind the pan? After 3 m"""),
    ("if w.gone >= WATCH_EVERY and w.tail", "if w.gone >= WATCH_EVERY and not kit.past and w.tail"),
    ("        kit.check(paving, speed * dt)\n        kit.pourWatch(laying, paving, speed * dt)",
     "        local past = kit.pastEnd(laying, paveOn)\n"
     "        if past then kit.bare = 0 end\n"
     "        kit.check(paving and not past, speed * dt)\n"
     "        kit.pourWatch(laying, paving or past and speed > 0.01 and lift < 0.25, speed * dt)"),
    ("head = 1, tail = 0, gone = 0,", "head = 1, tail = 0, due = 1, dusty = 0, turn = 0, gone = 0,"),
    ("w.head, w.tail, w.gone, w.idle, w.seen, w.bad, w.last = 1, 0, 0, 0, 0, 0, \"\"", "w.head, w.tail, w.due, w.dusty, w.gone, w.idle, w.seen, w.bad, w.last = 1, 0, 1, 0, 0, 0, 0, 0, \"\""),
    ("local row = table.create(21, 0) ", "local row = table.create(35, 0) "),
    ("    if w.head > w.tail then return end\n    local row = w.rows[(w.head - 1) % 32 + 1]\n    local p, fw, r = hull:position(), hull:forward(), hull:right()\n",
     "    if w.head > w.tail then return end\n    local p, fw, r = hull:position(), hull:forward(), hull:right()\n"
     "    if w.due <= w.tail then                         -- v39: where each spot lies across the pan as the pan's line passes the row\n"
     "        local d = w.rows[(w.due - 1) % 32 + 1]\n"
     "        if (d[10] - p.x) * fw.x + (d[11] - p.z) * fw.z <= LAY_Z then\n"
     "            for i = 1, 7 do d[21 + i] = -((d[i * 3 - 2] - p.x) * r.x + (d[i * 3 - 1] - p.z) * r.z) end\n"
     "            w.due += 1\n"
     "        end\n"
     "    end\n"
     "    if w.due > w.head then                          -- one row a tick: which spots are concrete, before the crawlers throw dirt on them\n"
     "        w.turn = if w.turn + 1 < w.due and w.turn >= w.head then w.turn + 1 else w.head\n"
     "        local d = w.rows[(w.turn - 1) % 32 + 1]\n"
     "        for i = 1, 7 do\n"
     "            if d[28 + i] == 0 then\n"
     "                local h = terrain.height(d[i * 3 - 2], d[i * 3 - 1])\n"
     "                if h ~= nil and materialAt(d[i * 3 - 2], h - 0.05, d[i * 3 - 1]) == \"concrete\" then d[28 + i] = 1 end\n"
     "            end\n"
     "        end\n"
     "    end\n"
     "    if w.due <= w.head then return end\n"
     "    local row = w.rows[(w.head - 1) % 32 + 1]\n"),
    ("was < 1e5 and math.abs(lx) < 3.4 then", "was < 1e5 and math.abs(row[21 + i]) < 3.4 then       -- in a turn or crab the pan misses the outer ones"),
    ("""            local _, y, _ = toWorld(lx, panY(), lz)
            w.seen += 1
""", """            local _, y, _ = toWorld(lx, panY(), lz)
            w.seen += 1
            if not concrete and row[28 + i] == 1 then
                concrete = true                      -- v39: it was, and has dirt on it now
                w.dusty += 1
            end
"""),
    ('"pour watch: %d spots looked at, %d missed", w.seen, w.bad)', '"pour watch: %d spots looked at, %d missed, %d dusty edges", w.seen, w.bad, w.dusty)'),
]


def main(d):
    for fn, edits in (("concrete_paver_step.luau", EDITS), ("concrete_paver_render.luau", HOST)):
        f = os.path.join(d, fn)
        s = open(f, encoding="utf-8").read()
        for a, b in edits:
            assert s.count(a) == 1, (s.count(a), a)
            s = s.replace(a, b)
        open(f, "w", encoding="utf-8", newline="\n").write(s)
    f = os.path.join(d, "mod.toml")
    s = re.sub(r"(?m)^version = (\d+)", lambda k: "version = %d" % (int(k[1]) + 1), open(f, encoding="utf-8").read(), count=1)
    open(f, "w", encoding="utf-8", newline="\n").write(s)


if __name__ == "__main__":
    main(sys.argv[1])
