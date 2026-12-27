"""Concrete Paver: follow the game's grade hold (sticks, offset), widen an existing slab level with it, 20 km/h travel.
Runs after paver_light.py. usage: paver_grade.py <mod folder>..."""
import sys
class F:
    def __init__(s, p):
        s.p = p; s.t = open(p, encoding='utf-8', newline='').read(); s.crlf = '\r\n' in s.t; s.t = s.t.replace('\r\n', '\n')
    def one(s, a, b):
        assert s.t.count(a) == 1, (s.p, s.t.count(a), a[:100]); s.t = s.t.replace(a, b)
    def save(s): open(s.p, 'w', encoding='utf-8', newline='').write(s.t.replace('\n', '\r\n') if s.crlf else s.t)

def toml(d):
    f = F(d + '/concrete_paver.toml'); o = f.one
    o('top_speed = 3.0', 'top_speed = 5.6              # 20 km/h; the ranges below keep the paving creep and speed as they were')
    o('positions = [0.05, 0.17, 1.0]', 'positions = [0.027, 0.091, 1.0]')
    o('[[control]]\nname = "grooves"\n', '''[[control]]
name = "widen"
label = "Widen: match the existing slab on / off"
kind = "toggle"
key = "U"

[[control]]
name = "grooves"
''')
    o('[[filter]]\nname = "travel"\n', '''# The game's own grade hold on the pan: the grade sticks, Hold grade ( / ), the offset ( , and . ) and the AUTO line.
# The step script moves the mould to follow it, and sends the grade's cross slope to the host's game for the slab.
[[grade_hold]]
name = "hold"
body = "hull"
edge = { body = "mould", across = [1.0, 0.0, 0.0], width = 7.3 }
engine = "engine"
step = 0.02
offset_max = 1.0

[[value]]
name = "kit_mode"      # 0 the pan as it stands, 1 on the grade hold, 2 widening an existing slab

[[value]]
name = "kit_slope"     # the held grade's cross slope, percent, + up to the left

[[filter]]
name = "travel"
''')
    f.save()

def step(d):
    f = F(d + '/concrete_paver_step.luau'); o = f.one
    o('local function log(...)\n', '''-- the grade hold and widening: one table, the script is near Luau's limit of 200 locals
local kit = { hold = machine.grade("hold"), mode = machine.value("kit_mode"), slope = machine.value("kit_slope"),
    engaged = false, widen = false, side = 0, new = 0, err = 0, look = 0, logged = 0 }

local function log(...)
''')
    o('-- Auto grade: with the grade lock on, the mould ram brings', '''-- Whether the ground under a point of the pan (lx left of the middle, lz ahead) is concrete, and its height.
function kit.slabAt(lx: number, lz: number): (boolean, number)
    local x, _, z = toWorld(lx, panY(), lz)
    local h = terrain.height(x, z)
    if h == nil then return false, 0 end
    return materialAt(x, h - 0.05, z) == "concrete", h
end

-- Widening: which side of the pan stands over the old slab, five times a second, and how far the pan must rise to be
-- level with it there. Looked at 1.2 m ahead of the trailing edge, where the new slab is not laid yet.
function kit.findSlab(dt: number)
    kit.look -= dt
    if kit.look > 0 then return end
    kit.look = 0.2
    local function edge(side: number): (boolean, number)
        local a, ha = kit.slabAt(side * 3.4, 1.0)
        if not a then return false, 0 end
        local b, hb = kit.slabAt(side * 3.0, 1.0)
        return b, (ha + hb) / 2
    end
    local side = if kit.side ~= 0 then kit.side else 1
    local found, h = edge(side)
    if not found then
        side = -side
        found, h = edge(side)
    end
    if not found then
        kit.side = 0
        return
    end
    local _, y, _ = toWorld(side * 3.2, panY(), 1.0)
    kit.err = h - y
    if side ~= kit.side then
        kit.side = side
        local old = 0.8
        while old < 7 do
            if not kit.slabAt(side * (3.6 - old), 1.0) then break end
            old += 0.4
        end
        kit.new = math.max(0, 7.3 - old)
        machine.toast(string.format("Widening: old slab on the %s, about %.1f m new", side > 0 and "left" or "right", kit.new))
        log(string.format("widening: old slab %s, height %.3f, about %.2f m new", side > 0 and "left" or "right", h, kit.new))
    end
end

-- What the pan follows this tick, if not the grade lock: nil, or how far it must rise. A hand on the mould lets the
-- grade hold go, as on the game's dozer.
function kit.follow(dt: number, transport: boolean): number?
    local ok, hand = pcall(machine.lever, "kit_lift")
    local byHand = ok and type(hand) == "number" and math.abs(hand) > 0.1
    kit.engaged = kit.hold:engaged()
    if kit.engaged and (byHand or transport) then
        kit.hold:let_go()
        kit.engaged = false
    end
    if kit.widen and hasTerrain then kit.findSlab(dt) else kit.side = 0 end
    local mode, slope = 0, 0
    if kit.widen then
        mode = 2
    elseif kit.engaged then
        mode = 1
        local _, cross = slopes()
        slope = math.clamp(cross - 100 * kit.hold:cross_error() / 3.65, -12, 12)
        kit.logged -= dt
        if kit.logged <= 0 then
            kit.logged = 5
            log(string.format("grade hold: pan to rise %.3f m, machine's cross slope %.2f%%, cross error %.3f m, slab's %.2f%%",
                kit.hold:error(), cross, kit.hold:cross_error(), slope))
        end
    end
    kit.mode:set(mode)
    kit.slope:set(slope)
    if byHand or transport then return nil end
    if mode == 2 then return if kit.side ~= 0 then kit.err else nil end
    if mode == 1 then return kit.hold:error() end
    return nil
end

-- Auto grade: with the grade lock on, the mould ram brings''')
    o('local function autoGrade(lift: number)\n', '''local function autoGrade(lift: number, rise: number?)
    if rise ~= nil then
        local want = lift + rise
        if want < LIFT_MIN - 0.02 or want > PAVE_LIFT then
            warnEvery("reach", 8, string.format("%s out of the mould's reach (%+.2f m)", if kit.widen then "Old slab" else "Grade", rise))
        end
        local go = math.clamp(rise, LIFT_MIN - lift, PAVE_LIFT - lift)
        if math.abs(go) > 0.005 then mouldRam:ask(math.clamp(go / 0.06, -1, 1), 1) end
        return
    end
''')
    o('"stringline", "grooves" }', '"stringline", "grooves", "widen" }')
    o('    if machine.occupied() and paveOn and not transport and machine.running() and not estop then\n        autoGrade(lift)\n    end\n',
'''    if sw.widen ~= was.widen then
        machine.toast(sw.widen and "Widen on: one side of the pan over the old slab" or "Widen off")
    end
    kit.widen = sw.widen
    local rise = kit.follow(dt, transport)
    if machine.occupied() and not transport and machine.running() and not estop and (paveOn or (rise ~= nil and not kit.widen)) then
        if rise ~= nil then autoGrade(lift, rise) elseif not kit.widen and not kit.engaged then autoGrade(lift) end
    end
''')
    o('machine.running() and speed > 0.01 and lift < 0.25\n    if paveOn and not wasPaving', '''machine.running() and speed > 0.01 and lift < 0.25
    if paving and kit.widen and kit.side == 0 then
        paving = false          -- the host's game pours nothing without the old slab to go by
        warnEvery("noslab", 6, "Widen: no old slab under either side, not pouring")
    end
    if paveOn and not wasPaving''')
    o('speed * dt * tune.slab_width * tune.slab_thickness ', 'speed * dt * (if kit.widen then kit.new else tune.slab_width) * tune.slab_thickness ')
    f.save()

RENDER = r'''
    -- Following the game's grade hold, and widening an existing slab level with it. The step script says which on a
    -- [[value]]; the old slab is read here, on the host's game. Looks across the kit at PROBE_Z, ahead of the plow, every
    -- 0.25 m find the slab under one side; each keeps the plane of its last 2 m before the joint. The new slab's top
    -- at a line is those planes' height there, by a straight fit along the road through the looks within 1.25 m of it,
    -- those that fell in one of the old slab's grooves left out.
    local PROBE_Z = 2.40
    local kit = { mode = 0, slope = 0, s = 0, looks = {}, side = 0, m = 0, seed = nil, prime = nil, joint = 0,
        was = {}, wasOld = {}, wasN = 0 }
    local modeValue, slopeValue = machine.value("kit_mode"), machine.value("kit_slope")

    function kit.clear()
        kit.looks, kit.s, kit.side, kit.seed, kit.prime = {}, 0, 0, 0, 0.5
        kit.was, kit.wasOld, kit.wasN = {}, {}, 0
    end

    function kit.look(lz: number)
        local n = 18
        local h, hit, at = {}, {}, {}
        local cell = tune.cell
        local x0, _, z0 = toWorld(-3.4, panY(), lz)
        local x1, _, z1 = toWorld(3.4, panY(), lz)
        local len = math.sqrt((x1 - x0) ^ 2 + (z1 - z0) ^ 2)
        local ux, uz = (x1 - x0) / len, (z1 - z0) / len             -- to the left, flat
        local f = hull:forward()
        local ahead = if uz * f.x - ux * f.z > 0 then 1 else -1      -- which way (uz, -ux) points: ahead or back
        for i = 1, n do
            local s = (i - 1) / (n - 1)
            local x, z = x0 + (x1 - x0) * s, z0 + (z1 - z0) * s
            -- read at its ground cell's middle, and brought back to this line by the machine's own climb
            x, z = (x // cell + 0.5) * cell, (z // cell + 0.5) * cell
            local y = terrain.height(x, z)
            at[i] = (x - x0) * ux + (z - z0) * uz - 3.4
            h[i] = (y or 0) - ((x - x0) * uz - (z - z0) * ux) * f.y * ahead
            hit[i] = y ~= nil and materialAt(x, y - 0.05, z) == "concrete"
        end
        local right, left = 0, 0
        while right < n and hit[right + 1] do right += 1 end
        while left < n and hit[n - left] do left += 1 end
        local side = kit.side
        if side == 0 or (if side > 0 then left else right) < 2 then side = if left >= right then 1 else -1 end
        local run = if side > 0 then left else right
        if run < 2 or (run == n and kit.side == 0) then return end
        kit.side = side
        -- the run's points next to the joint, the outermost left out: it may stand on the slab's edge
        local last = if run >= 3 and run < n then run - 1 else run
        local first = math.max(1, last - 5)
        local sl, sh, sll, slh, c = 0, 0, 0, 0, 0
        for k = first, last do
            local i = if side > 0 then n + 1 - k else k
            local lx, y = at[i], h[i]
            sl += lx sh += y sll += lx * lx slh += lx * y c += 1
        end
        if c >= 3 then kit.m = math.clamp((c * slh - sl * sh) / (c * sll - sl * sl), -0.12, 0.12) end
        kit.joint = side * (3.4 - 0.4 * (run - 0.5))
        table.insert(kit.looks, { s = kit.s + lz, x = (x0 + x1) / 2, z = (z0 + z1) / 2, y = sh / c - kit.m * sl / c, m = kit.m,
            ux = ux, uz = uz })
        if #kit.looks > 28 then table.remove(kit.looks, 1) end
        -- the ground's heights by the joint before the plow comes near: its digging draws the old slab's edge down a little
        if kit.wasN > 600 then kit.was, kit.wasOld, kit.wasN = {}, kit.was, 0 end
        for row = 0, 1 do
            local px, _, pz = toWorld(kit.joint, panY(), lz + row * 0.125)
            for k = -5, 5 do
                local ix, iz = (px + ux * k * 0.2) // cell, (pz + uz * k * 0.2) // cell
                local key = ix * 1000003 + iz
                if kit.was[key] == nil and kit.wasOld[key] == nil then
                    kit.was[key] = terrain.height((ix + 0.5) * cell, (iz + 0.5) * cell)
                    kit.wasN += 1
                end
            end
        end
    end

    -- A straight line through v against the looks' places along the road, read at 0; low ones (grooves) dropped once.
    local function along(p, v): number
        local skipLow = {}
        local out = 0
        for pass = 1, 2 do
            local n, a, b, aa, ab = 0, 0, 0, 0, 0
            for i, x in p do
                if not skipLow[i] then
                    n += 1 a += x b += v[i] aa += x * x ab += x * v[i]
                end
            end
            local det = n * aa - a * a
            local g = if n >= 4 and det > 0.5 then (n * ab - a * b) / det else 0
            out = (b - g * a) / n
            if pass == 1 then
                local low = 0
                for i, x in p do
                    if v[i] - (out + g * x) < -0.006 then skipLow[i] = true low += 1 end
                end
                if low == 0 or low * 2 >= n then break end
            end
        end
        return out
    end

    -- The heights at the two ends of a line across the kit, and the crown to shape between them; nil: nothing to go by.
    local function lineTops(lz: number, x0: number, y0: number, z0: number, x1: number, y1: number, z1: number, crown: number): (number?, number, number)
        if kit.mode == 1 then
            local d = math.sqrt((x1 - x0) ^ 2 + (z1 - z0) ^ 2) * kit.slope / 200
            local mid = (y0 + y1) / 2
            return mid - d, mid + d, 0
        elseif kit.mode == 2 then
            local p, a, b = {}, {}, {}
            local st, far = kit.s + lz, -1e9
            for _, l in kit.looks do
                local ds = l.s - st
                if ds >= -1.25 and ds <= 1.25 then
                    p[#p + 1] = ds
                    a[#a + 1] = l.y + l.m * ((x0 - l.x) * l.ux + (z0 - l.z) * l.uz)
                    b[#b + 1] = l.y + l.m * ((x1 - l.x) * l.ux + (z1 - l.z) * l.uz)
                    if ds > far then far = ds end
                end
            end
            if #p < 3 or far < -0.3 then return nil, 0, 0 end
            return along(p, a), along(p, b), 0
        end
        return y0, y1, crown
    end

    -- What the front line found at a cell: 1 clear for the new slab, 10000 + its height where the old one stands.
    local function markAt(x: number, z: number): any
        local c = tune.cell
        local ix, iz = x // c, z // c
        local bk, k = (ix // 8) * 1000003 + iz // 8, (ix % 8) * 8 + iz % 8 + 1
        local b = frontDone[bk]
        local v = b and b[k]
        if v == nil or v == true then
            b = frontOld[bk]
            if b ~= nil and b[k] ~= nil then v = b[k] end
        end
        return v
    end
'''

def render(d):
    f = F(d + '/concrete_paver_render.luau'); o = f.one
    # the shoes' table written short: the game takes 64 KB of script at most
    import re
    i = f.t.index('local SHOES = {\n'); j = f.t.index('\n}\n', i) + 3
    turns = {}
    for pod, k, side, turn in re.findall(r'name = "ps_(\w\w)_(\d\d)", side = (\d), turn = (-?[\d.]+)', f.t[i:j]):
        assert int(k) == len(turns.setdefault((pod, side), [])); turns[pod, side].append(turn)
    assert sum(map(len, turns.values())) == f.t[i:j].count('name =')
    f.t = f.t[:i] + 'local SHOES = {}\nfor _, pod in {\n' + ''.join(
        '    { "%s", %s, { %s } },\n' % (p, s, ', '.join(v)) for (p, s), v in turns.items()) + """} do
    for i, turn in pod[3] do
        table.insert(SHOES, { name = string.format("ps_%s_%02d", pod[1], i - 1), side = pod[2], turn = turn })
    end
end
""" + f.t[j:]
    o('\n    -- Queues the cells under one line across the kit at lz;', RENDER + '\n    -- Queues the cells under one line across the kit at lz;')
    o('''        local lip, lipFrom = 0, half
        if rear then
''', '''        local ya, yb, cr = lineTops(lz, x0, y0, z0, x1, y1, z1, crown)
        if ya == nil then return end
        y0, y1, crown = ya :: number, yb, cr
        local widen = kit.mode == 2
        local seam = nil
        local lip, lipFrom = 0, half
        if rear and not widen then
''')
    o('''            if not block[k] and not (before ~= nil and before[k]) then
                block[k] = true
''', '''            local mark: any = 1
            if widen and rear and not block[k] then
                local x, z = (ix + 0.5) * c, (iz + 0.5) * c
                mark = markAt(x, z)
                if type(mark) == "number" and mark > 1 then
                    -- the old slab: left as it is; by the joint its height is put right after, the edits beside it are soft
                    block[k] = true
                    if math.abs(-half + step + wide * s - kit.joint) < 0.8 then
                        seam = seam or {}
                        table.insert(seam, { x, z, mark - 10000, 0, 0 })
                    end
                end
            end
            if mark == 1 and not block[k] and not (before ~= nil and before[k]) then
                block[k] = true
''')
    o('                if rear then\n                    rearTail += 1\n', '''                if widen and rear and math.abs(-half + step + wide * s - kit.joint) < 0.8 then
                    -- a new cell by the joint has new neighbours on one side only and comes up short: put right after too
                    seam = seam or {}
                    table.insert(seam, { cell[1], cell[2], top, 0, 0 })
                end
                if rear then
                    rearTail += 1
''')
    o('                local cell = { (ix + 0.5) * c, (iz + 0.5) * c, top }\n',
      '                local cell: any = { (ix + 0.5) * c, (iz + 0.5) * c, top }\n                if widen and not rear then cell[4], cell[5] = block, k end\n')
    o('''                    frontQ[frontTail] = cell
                end
            end
        end
''', '''                    frontQ[frontTail] = cell
                end
            end
        end
        if seam ~= nil then table.insert(jointLines, { pts = seam, due = clock + 60, seam = true }) end
''')
    # the grooves: the slab's own heights, and none into the old slab
    o('''        local crown = tuneOr("crown", 0) / 100
        if not alongZ and not alongX then
''', '''        local crown = tuneOr("crown", 0) / 100
        local ya, yb, cr = lineTops(LAY_Z, x0, y0, z0, x1, y1, z1, crown)
        if ya == nil then return end
        y0, y1, crown = ya :: number, yb, cr
        if not alongZ and not alongX then
''')
    # the front line's work: clear or old
    o('''            if h ~= nil then
                local cut = h - q[3]
''', '''            if h ~= nil then
                local cut = h - q[3]
                if q[4] ~= nil then
                    if h > q[3] + tune.slab_thickness - 0.045 and materialAt(q[1], h - 0.05, q[2]) == "concrete" then
                        local key = (q[1] // tune.cell) * 1000003 + q[2] // tune.cell
                        q[4][q[5]] = 10000 + (kit.was[key] or kit.wasOld[key] or h)
                        cut = 0
                    else
                        q[4][q[5]] = 1
                    end
                end
''')
    o('''            if h ~= nil then
                if h < q[3] - 0.08 then
''', '''            if h ~= nil and q[5] == 0 then
                -- by the joint: the old slab back to the height it had, the new one up to its own
                local off = h - q[3]
                if off > 0.004 then
                    terrain.dig(q[1], q[2], 0.12, math.min(0.3, off / gain))
                elseif off < -0.004 and concreteId ~= nil then
                    terrain.fill(q[1], q[2], 0.12, math.min(0.3, -off / gain), concreteId)
                end
                if q[4] < 4 and math.abs(off) > 0.004 then
                    q[4] += 1
                    table.insert(jointLines, { pts = { q }, due = clock + 30, seam = true })
                end
            elseif h ~= nil and (kit.mode ~= 2 or markAt(q[1], q[2]) == 1) then
                if h < q[3] - 0.08 then
''')
    o('if #line.pts > 1 then jointsCut += 1 end', 'if #line.pts > 1 and not line.seam then jointsCut += 1 end')
    # the frame
    o('''        lastX, lastZ = at.x, at.z
        if moved or (''', '''        local fwd = hull:forward()
        kit.s += (at.x - lastX) * fwd.x + (at.z - lastZ) * fwd.z
        lastX, lastZ = at.x, at.z
        local mode = math.clamp(math.floor(modeValue:get() + 0.5), 0, 2)
        kit.slope = slopeValue:get()
        local changed = mode ~= kit.mode and (mode == 2 or kit.mode == 2)
        kit.mode = mode
        if moved or changed then kit.clear() end
        if moved or changed or (''')
    o('''            if not marked then           -- a groove's row has its frame to itself
''', '''            if not marked and mode == 2 then
                -- first the old slab under the kit as it stands, then the ground from there to the plow, a line a frame
                local looks = kit.looks
                if kit.seed ~= nil then
                    marked = true
                    kit.look(kit.seed)
                    kit.seed += 0.25
                    if kit.seed > PROBE_Z then kit.seed = nil end
                elseif #looks == 0 or kit.s + PROBE_Z >= looks[#looks].s + 0.25 then
                    marked = true
                    kit.look(PROBE_Z)
                elseif kit.prime ~= nil then
                    marked = true
                    sample(kit.prime, false)
                    kit.prime += 0.2
                    if kit.prime >= CUT_Z then kit.prime = nil end
                end
            end
            if not marked then           -- a groove's row has its frame to itself
''')
    o('log(string.format("paving on (host): width %.2f, thickness %.2f, lift %.2f", tune.slab_width, tune.slab_thickness, lift))',
      'log(string.format("paving on (host): width %.2f, thickness %.2f, lift %.2f, mode %d", tune.slab_width, tune.slab_thickness, lift, mode))')
    o('''                    tostring(concreteId), gain, skipped, jointsCut))
''', '''                    tostring(concreteId), gain, skipped, jointsCut))
                if mode == 1 then log(string.format("on grade (host): cross slope %.2f%%", kit.slope)) end
                if mode == 2 then
                    log(string.format("widening (host): old slab %s, joint %.2f m off the middle, its slope %.2f%%, %d looks",
                        if kit.side > 0 then "left" elseif kit.side < 0 then "right" else "not found", kit.joint, kit.m * 100, #kit.looks))
                end
''')
    f.save()
for d in sys.argv[1:]: toml(d); step(d); render(d)
