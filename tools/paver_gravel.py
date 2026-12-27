"""Concrete Paver: every poured cell is looked at again; where the ground still shows something other than concrete it is skimmed
and poured again, twice at most, and a cell that never took is forgotten, so a second pass over it pours it. The driver is told
when the concrete does not take. Runs after paver_ranges.py. usage: paver_gravel.py [--strip] <mod folder>...
--strip takes the whole-line comments out of the render script (the fuel pack's copy is near the game's 65536 bytes)."""
import re, sys
from paver_finish import F

def render(d, strip):
    f = F(d + '/concrete_paver_render.luau'); o = f.one
    o('    local lines = { front = {', '''    -- the poured cells' second look: head and tail of the queue, how many were poured again, how many never took
    local again = { q = {}, head = 1, tail = 0, n = 0, lost = 0, said = 0, notes = 0 }
    local lines = { front = {''')
    o("            if mark == 1 and not block[k] and not (before ~= nil and before[k]) then\n",
      "            if mark == 1 and not block[k] and not (before ~= nil and before[k]) then\n"
      "                local lost = rear and (block[k] == false or (before ~= nil and before[k] == false))\n")
    o('                if widen and not rear then cell[4], cell[5] = block, k end\n',
      '                if widen or rear then cell[4], cell[5] = block, k end\n'
      '                if lost then cell[8] = true end          -- poured before and never took: this cell alone, its neighbours are done\n')
    o('''                if need > 1.0 then
                    skip("slab top", q[3], h)
''', '''                if need > 1.0 then
                    skip("slab top", q[3], h)
                    q[4][q[5]] = false
''')
    o('local v = terrain.fill(q[1], q[2], r, ask, concreteId)', 'local v = terrain.fill(q[1], q[2], if q[8] then 0.12 else r, ask, concreteId)')
    o('''                        table.insert(samples, { x = q[1], z = q[2], h0 = h, ask = ask, top = q[3], at = clock })
                    end
                end
''', '''                        table.insert(samples, { x = q[1], z = q[2], h0 = h, ask = ask, top = q[3], at = clock })
                    end
                end
                if need <= 1.0 then
                    q[6], q[7] = clock + 45, 0
                    again.tail += 1
                    again.q[again.tail] = q
                end
''')
    # only concrete tells how far a fill rises: gravel's low readings made the cells beside it come out too high
    o('''        if rose > 0.2 and rose < 5 then
            gain''', '''        local name = materialAt(c.x, h - 0.04, c.z)
        if rose > 0.2 and rose < 5 and name == "concrete" then
            gain''')
    o('            local name = materialAt(c.x, h - 0.04, c.z)\n            log(', '            log(')
    o('    local function isHost(): boolean\n', '''    -- What stands under a cell that did not take, down to under the slab, for the log.
    local function under(q, h: number, what: string)
        if tune.log < 0.5 or clock < again.said or again.notes >= 80 then return end
        again.said = clock + 90
        again.notes += 1
        local s = ""
        for _, d in { 0.02, 0.06, 0.12, 0.2, 0.3, 0.45 } do
            s ..= string.format(" %.2f %s", d, tostring((materialAt(q[1], h - d, q[2]))))
        end
        log(string.format("%s at (%.2f, %.2f), try %d: top %.3f, ground %.3f, under it%s", what, q[1], q[2], q[7], q[3], h, s))
    end

    -- The poured cells' second look, 0.75 s on: one that shows no concrete is skimmed (all the slab's depth the second time)
    -- and, once that has landed, poured again by itself. After two tries it is given up, and forgotten as never poured.
    local function secondLook()
        for _ = 1, if again.tail - again.head > 130 then 7 else 3 do     -- more a frame when much is waiting
            local q = again.q[again.head]
            if q == nil then
                if again.head > 1 then again.q, again.head, again.tail = {}, 1, 0 end
                return
            end
            if clock < q[6] then return end
            again.q[again.head] = nil
            again.head += 1
            local h = terrain.height(q[1], q[2])
            local more = false
            if h ~= nil and q[9] then
                q[9] = nil
                if q[3] - h > 0.005 and q[3] - h < 1 then
                    terrain.fill(q[1], q[2], 0.12, math.min(1.2, (q[3] - h) / gain), concreteId)
                end
                q[6], more = clock + 45, true
            elseif h ~= nil then
                local took = materialAt(q[1], h - 0.02, q[2]) == "concrete" or materialAt(q[1], h - 0.05, q[2]) == "concrete"
                if took then
                    if q[7] > 0 and q[7] < 4 and q[3] - h > 0.015 then     -- poured again, and still low: once more
                        q[7] += 1
                        q[6], q[9], more = clock, true, true
                    elseif q[7] > 0 then
                        under(q, h, "took")
                    end
                elseif q[7] < 2 then
                    under(q, h, "not concrete")
                    if q[7] == 0 then again.n += 1 end
                    q[7] += 1
                    local cut = h - q[3] + (if q[7] == 1 then 0.12 else tune.slab_thickness)
                    if cut > 0.01 then terrain.dig(q[1], q[2], 0.12, math.min(1.2, cut / gain)) end
                    q[6], q[9], more = clock + 12, true, true
                elseif q[7] < 5 and q[3] - h > 0.02 then    -- it will not take: at least no hole is left
                    q[7] += 1
                    q[6], q[9], more = clock, true, true
                else
                    under(q, h, "given up")
                    again.lost += 1
                    q[4][q[5]] = false
                end
            end
            if more then
                again.tail += 1
                again.q[again.tail] = q
            end
        end
    end

    local function isHost(): boolean
''')
    o('                jointLines = {}\n            end\n        end\n        wasPaveOn', '                jointLines = {}\n                again.q, again.head, again.tail = {}, 1, 0\n            end\n        end\n        wasPaveOn')
    o('        measure()\n        if doneCount', '        measure()\n        if concreteId ~= nil then secondLook() end\n        if doneCount')
    o('                if mode == 1 then log(string.format("on grade (host)', '''                if again.n > 0 then log(string.format("poured again (host): %d cells, %d never took", again.n, again.lost)) end
                if mode == 1 then log(string.format("on grade (host)''')
    if strip:
        head, body = f.t.split('\n', 1)
        f.t = head + '\n' + re.sub(r'(?m)^[ \t]*--(?!\[\[|!)[^\n]*\n', '', body)
    f.save()

def step(d):
    f = F(d + '/concrete_paver_step.luau'); o = f.one
    o('''        if kit.bare > 1.5 then
            kit.none = true
            warnEvery("bare", 10, "No concrete going down: stop and order a new paver")
        end''', '''        if kit.bare > 1.5 then
            -- on loose ground the host's game may well be pouring, and the concrete not taking
            local x, _, z = toWorld(if kit.widen then -kit.side * 2 else 0, panY(), LAY_Z - 1.2)
            local h = terrain.height(x, z)
            local name = h ~= nil and materialAt(x, h - 0.05, z)
            if name ~= "gravel" and name ~= "quartz_gravel" and name ~= "sand" and name ~= "roadmix" then
                kit.none = true
                warnEvery("bare", 10, "No concrete going down: stop and order a new paver")
            elseif kit.bare < 8 then
                warnEvery("loose", 10, "Concrete isn't taking on this " .. name)
            else
                kit.none = true
                warnEvery("bare", 10, "Still no concrete on this " .. name .. ": back up, pave again")
            end
        end''')
    f.save()

if __name__ == '__main__':
    strip = '--strip' in sys.argv
    for d in [a for a in sys.argv[1:] if a != '--strip']: render(d, strip); step(d)
