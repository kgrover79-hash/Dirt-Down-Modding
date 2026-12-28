# paver_watch.py <mod folder>... : after paver_mem.py. The driver's own watch over the pour, read off the ground, as no host's script can
# send the driver's game anything: every half metre a row of seven spots ahead of the plow is noted, and looked at again 3 m
# behind the pan. A spot that changed there was poured by the host's game; one that did not and is no concrete at the
# pan's height was missed.
import sys
from paver_finish import F

def step(d):
    f = F(d + '/concrete_paver_step.luau'); o = f.one
    o('warnEvery("bare", 10, "No concrete going down: stop and order a new paver")', 'warnEvery("bare", 10, kit.noPour())')
    o('''-- Is there concrete behind the pan?''', '''-- The pour's watch. Rows of spots across the pan, noted at WATCH_Z ahead and checked once they lie past WATCH_BACK.
function kit.noPour(): string
    local guest = loader ~= nil and loader.is_host ~= nil and not loader.is_host()
    return if guest then "Host's game stopped pouring: stop and order a new paver" else "No concrete going down: stop and order a new paver"
end
kit.watch = { rows = table.create(32, false), head = 1, tail = 0, gone = 0, miss = table.create(7, 0), alive = 0, idle = 0, last = "", seen = 0, bad = 0 }
local WATCH_Z, WATCH_BACK, WATCH_EVERY = 3.4, LAY_Z - 3.0, 0.5
function kit.pourWatch(laying: boolean, paving: boolean, metres: number)
    local w = kit.watch
    if not laying then
        if w.tail >= w.head or w.seen > 0 then
            if w.seen > 0 then log(string.format("pour watch: %d spots looked at, %d missed", w.seen, w.bad)) end
            for i = 1, 32 do w.rows[i] = false end
            for i = 1, 7 do w.miss[i] = 0 end
            w.alive = 0
            w.head, w.tail, w.gone, w.idle, w.seen, w.bad, w.last = 1, 0, 0, 0, 0, 0, ""
        end
        return
    end
    if not paving then return end                    -- stood still for a moment: the rows are kept
    w.gone += math.max(0, metres)
    if w.gone >= WATCH_EVERY and w.tail - w.head + 1 < 32 then
        w.gone = 0
        local row = table.create(21, 0)              -- x, z and the height of each, below zero 1000 where it was concrete
        for i = 1, 7 do
            local x, _, z = toWorld((i - 4) * 1.1, 0, WATCH_Z)
            local h = terrain.height(x, z)
            row[i * 3 - 2], row[i * 3 - 1] = x, z
            row[i * 3] = if h == nil then 1e6 elseif materialAt(x, h - 0.05, z) == "concrete" then h - 1e4 else h
        end
        w.tail += 1
        w.rows[(w.tail - 1) % 32 + 1] = row
        return
    end
    if w.head > w.tail then return end
    local row = w.rows[(w.head - 1) % 32 + 1]
    local p, fw, r = hull:position(), hull:forward(), hull:right()
    local dx, dz = row[10] - p.x, row[11] - p.z
    local flat = math.max(0.01, fw.x * fw.x + fw.z * fw.z)
    if (dx * fw.x + dz * fw.z) / flat > WATCH_BACK then return end          -- its middle spot is not past yet
    w.rows[(w.head - 1) % 32 + 1] = false
    w.head += 1
    local alive, missed, low = 0, 0, 0
    for i = 1, 7 do
        local x, z, was = row[i * 3 - 2], row[i * 3 - 1], row[i * 3]
        local lx, lz = -((x - p.x) * r.x + (z - p.z) * r.z), (x - p.x) * fw.x + (z - p.z) * fw.z
        local h = terrain.height(x, z)
        local miss = false
        if h ~= nil and was < 1e5 and math.abs(lx) < 3.4 then
            local old = was < -5e3
            local h0 = if old then was + 1e4 else was
            local concrete = materialAt(x, h - 0.05, z) == "concrete"
            local _, y, _ = toWorld(lx, panY(), lz)
            w.seen += 1
            if math.abs(h - h0) > 0.01 and math.abs(y - h) < 0.15 or concrete and not old then alive += 1 end
            if not concrete or old and math.abs(h - h0) <= 0.01 and y - h > 0.10 then
                miss = true                          -- bare, or old slab the pan stands well over and nothing laid on it
                if y - h > 0.95 then low += 1 end    -- a hole: the host's game pours a metre deep at most
            end
        end
        if miss then
            missed += 1
            w.bad += 1
            w.miss[i] += WATCH_EVERY
        else
            w.miss[i] = 0
        end
    end
    w.alive = alive
    w.idle = if alive > 0 or missed == low then 0 else w.idle + WATCH_EVERY
    if w.idle >= 1.5 then
        kit.none, kit.why = true, "no concrete going down"
        warnEvery("bare", 10, kit.noPour())
        return
    end
    -- some of the width missed for 1.5 m on end: where
    local left, middle, right, n = false, false, false, 0
    for i = 1, 7 do
        if w.miss[i] >= 1.5 then
            n += 1
            if i <= 2 then right = true elseif i >= 6 then left = true else middle = true end
        end
    end
    local where = if n == 0 then ""
        elseif n >= 6 then "across the pan"
        elseif left and right then "on both sides"
        elseif left then (if middle then "on the left half" else "on the left")
        elseif right then (if middle then "on the right half" else "on the right")
        else "in the middle"
    if n > 0 and not (n >= 6 and alive > 0) then          -- (filled but not turned to concrete, all across: kit.check says so)
        warnEvery("part", 10, if low > 0 and low == missed then string.format("Ground too low %s: no concrete there", where)
            else string.format("Concrete missing %s: %d of 7 spots bare", where, n))
    end
    if where ~= w.last then
        w.last = where
        log(if n > 0 then string.format("pour watch: concrete missing %s (%d of 7 spots)", where, n) else "pour watch: the whole width is poured again")
    end
end

-- Is there concrete behind the pan?''')
    o('    if hasTerrain then kit.check(paving, speed * dt) end\n', '    if hasTerrain then\n        kit.check(paving, speed * dt)\n        kit.pourWatch(laying, paving, speed * dt)\n    end\n')
    # a guest sees the host's concrete a second or two late: looked for farther back
    o('    if not paving then return end\n    local found = false\n', '    if not paving then return end\n    local found = false\n    local z0 = LAY_Z - (if loader ~= nil and loader.is_host ~= nil and not loader.is_host() then 3.0 else 1.2)\n')
    o('k * 1.5, LAY_Z - 1.2)', 'k * 1.5, z0)')
    o('panY(), LAY_Z - 1.2)', 'panY(), z0)')
    o('elseif pour.dist > 3 then', 'elseif pour.dist > 1.8 - (z0 - LAY_Z) then')
    o('and kit.bare < 8 then', 'and (kit.bare < 8 or kit.watch.alive > 0) and kit.watch.idle < 1.5 then')
    f.save()

if __name__ == '__main__':
    for d in sys.argv[1:]: step(d)
