local PITCH = 0.189678
local IDLER_R = 0.3600
local SHOES = {}
for _, pod in {
    { "fl", 1, { 30.1882, 0.7245, 0.7245, 0.7245, 0.7245, 0.7245, 0.7245, 13.9651, 30.1882, 30.1882, 30.1882, 30.1882, 30.1882, 15.0941, 0.7245, 0.7245, 0.7245, 0.7245, 0.7245, 0.7245, 29.0591, 30.1882, 30.1882, 30.1882, 30.1882 } },
    { "fr", 2, { 30.1882, 0.7245, 0.7245, 0.7245, 0.7245, 0.7245, 0.7245, 13.9651, 30.1882, 30.1882, 30.1882, 30.1882, 30.1882, 15.0941, 0.7245, 0.7245, 0.7245, 0.7245, 0.7245, 0.7245, 29.0591, 30.1882, 30.1882, 30.1882, 30.1882 } },
    { "rl", 3, { 30.1882, 0.7245, 0.7245, 0.7245, 0.7245, 0.7245, 0.7245, 13.9651, 30.1882, 30.1882, 30.1882, 30.1882, 30.1882, 15.0941, 0.7245, 0.7245, 0.7245, 0.7245, 0.7245, 0.7245, 29.0591, 30.1882, 30.1882, 30.1882, 30.1882 } },
    { "rr", 4, { 30.1882, 0.7245, 0.7245, 0.7245, 0.7245, 0.7245, 0.7245, 13.9651, 30.1882, 30.1882, 30.1882, 30.1882, 30.1882, 15.0941, 0.7245, 0.7245, 0.7245, 0.7245, 0.7245, 0.7245, 29.0591, 30.1882, 30.1882, 30.1882, 30.1882 } },
} do
    for i, turn in pod[3] do
        table.insert(SHOES, { name = string.format("ps_%s_%02d", pod[1], i - 1), side = pod[2], turn = turn })
    end
end
local IDLERS = {
    { name = "pi_fl_0", side = 1 },
    { name = "pi_fl_1", side = 1 },
    { name = "pi_fr_0", side = 2 },
    { name = "pi_fr_1", side = 2 },
    { name = "pi_rl_0", side = 3 },
    { name = "pi_rl_1", side = 3 },
    { name = "pi_rr_0", side = 4 },
    { name = "pi_rr_1", side = 4 },
}

local left = machine.part("auger_l")
local right = machine.part("auger_r")
local pods = {
    { part = machine.part("pod_fl"), steer = machine.value("crawler_fl"), x = 4.30, z = 2.70, lie = 0, pitch = 0, at = 0, was = 0, pace = 0 },
    { part = machine.part("pod_fr"), steer = machine.value("crawler_fr"), x = -4.30, z = 2.70, lie = 0, pitch = 0, at = 0, was = 0, pace = 0 },
    { part = machine.part("pod_rl"), steer = machine.value("crawler_rl"), x = 4.30, z = -2.70, lie = 0, pitch = 0, at = 0, was = 0, pace = 0 },
    { part = machine.part("pod_rr"), steer = machine.value("crawler_rr"), x = -4.30, z = -2.70, lie = 0, pitch = 0, at = 0, was = 0, pace = 0 },
}
local crawl = { hull = machine.body("hull"), next = 0, pedal = machine.value("pedal") }
local angle = 0
local cur = { 0, 0, 0, 0 }

for _, s in SHOES do s.part = machine.part(s.name) end
for _, s in IDLERS do s.part = machine.part(s.name) end
local travel = { 0, 0, 0, 0 }
local small = { n = 0, dt = 0, held = 0, wait = 0, busy = false, on = 0 }      -- the frames, and the time since the small things were last moved

local dials = { rpm = machine.part("gauge_rpm"), load = machine.part("gauge_load") }
local shown = { rpm = 0, load = 0, tab_speed = 0, tab_mould = 0, trk_l = 0, trk_r = 0 }

dials.trk_l = machine.part("gauge_trk_l")
dials.trk_r = machine.part("gauge_trk_r")
local BAR_N = 10
local bars = { coolant = {}, hydoil = {} }
for k = 1, BAR_N do
    bars.coolant[k] = machine.part("gauge_bar_coolant_" .. k)
    bars.hydoil[k] = machine.part("gauge_bar_hydoil_" .. k)
end
local temp = { coolant = 0.08, hydoil = 0.06 }

local function parts(prefix: string, names)
    local out = {}
    for _, n in names do table.insert(out, machine.part(prefix .. n)) end
    return out
end
local function numbered(prefix: string, n: number, fmt: string)
    local out = {}
    for i = 0, n - 1 do table.insert(out, machine.part(prefix .. string.format(fmt, i))) end
    return out
end
local lightsLamps = parts("gauge_lt_", { "head_16", "head_38", "bar", "front_l", "front_r", "tail_l", "tail_r", "plow_l", "plow_r" })
local workLamps = parts("gauge_lt_", { "work_22", "work_32" })
local backupLamps = parts("gauge_lt_", { "back_16", "back_38" })
local beacons = { numbered("gauge_bcn_cab_", 8, "%d"), numbered("gauge_bcn_tank_", 8, "%d") }
local rockers = parts("sw_", { "lights", "beacon", "work", "vibr", "mist" })
local rockerLeds = parts("gauge_led_", { "lights", "beacon", "work", "vibr", "mist" })
local keyTurn = machine.part("key_turn")
local estopLed = machine.part("gauge_led_estop")
local warnLeds = parts("gauge_warn_", { "cool", "hyd", "lug", "vibr", "stop" })
local lineLeds = parts("gauge_line_", { "l", "c", "r" })
local vibs = numbered("vib_", 15, "%02d")
local tamper = machine.part("tamper")
local mistFans = numbered("spray_m_", 14, "%02d")
local cureFans = numbered("spray_c_", 15, "%02d")
local wands = parts("wand_", { "lf", "lr", "rf", "rr" })
local WAND_SIDE = { 1, 1, -1, -1 }
local rainCap = machine.part("rain_cap")
local cartWheels = { machine.part("cart_wheel_l"), machine.part("cart_wheel_r") }
local tines = machine.part("cart_tines")
local engineVoice = nil
local beeper = nil
do
    local ok, v = pcall(machine.voice, "engine_voice")
    if ok then engineVoice = v end
    ok, v = pcall(machine.voice, "beeper")
    if ok then beeper = v end
end
local beepT = 0
local lugFor = 0
local capOpen = 0            -- the rain cap's opening, degrees, smoothed
local tineDown = 0           -- 0 raised, 1 on the slab
local fansOn = { mist = false, cure = false }
local put, show
do
    local at = {}
    put = function(p, a: number)
        a = math.round(a * 10) / 10
        if at[p] ~= a then
            at[p] = a
            p:turn(a)
        end
    end
    show = function(list, on: boolean)
        if at[list] == on then return end
        at[list] = on
        for _, p in list do put(p, if on then 0 else 180) end
    end
end
local function bits(joint: string): number
    return math.clamp(math.floor((machine.joint(joint) + 2) / 4), 0, 15)
end
local function bar(list, share: number)
    local lit = math.floor(share * BAR_N + 0.5)
    if list.lit == lit then return end
    list.lit = lit
    for k = 1, BAR_N do put(list[k], if k <= lit then 0 else 180) end
end

dials.tab_speed = machine.part("gauge_tab_speed")
dials.tab_mould = machine.part("gauge_tab_mould")
local LAMPS = { "pave", "lock", "travel", "warn", "engine", "all", "front", "rear" }
local lamps = {}
for _, n in LAMPS do lamps[n] = machine.part("gauge_tab_l_" .. n) end
local lampOn = {}

local augerSpeed = 0         -- degrees a second, smoothed
local t = 0
local wasRunning = false
local sweep = -1             -- seconds into the start-up sweep, -1 none
local SWEEP_S = 1.4

local function needle(name: string, share: number, dt: number, shake: number)
    share = math.clamp(share, 0, 1)
    shown[name] += (share - shown[name]) * math.min(1, dt * 6)
    local s = shown[name]
    if sweep >= 0 then
        s = math.max(s, math.sin(math.clamp(sweep / SWEEP_S, 0, 1) * math.pi))
    end
    if shake > 0 then
        s += shake * (0.6 * math.sin(t * 47.0) + 0.4 * math.sin(t * 71.3 + 1.7))
    end
    put(dials[name], -270 * math.clamp(s, 0, 1.02))
end

local function engineLoad(): number
    return math.clamp(math.max(machine.pump_load(), math.abs(crawl.pedal:get() * machine.forward_speed()) / 1.25), 0, 1)
end


local groundWork: (number) -> () = function(_dt: number) end
do
    local PAN_Y = -1.30
    local LAY_Z = -0.25
    local CUT_Z = 2.05
    local JOINT_DELAY = 180
    local CANDIDATES = { 7, 8, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15, 0 }
    local hasTerrain = terrain ~= nil and terrain.fill ~= nil and terrain.dig ~= nil and terrain.height ~= nil
    local hull = machine.body("hull")
    local concreteId: number? = nil
    local probeNext, probeRound, probes = 1, 0, {}
    local frontDone, rearDone, doneCount = {}, {}, 0
    local frontOld, rearOld = {}, {}                    -- the stretch before: see the end of groundWork
    local RING = 1024
    local frontQ, rearQ, jointQ = table.create(RING, false), table.create(RING, false), table.create(256, false)
    local pass, passAt = 1, 0           -- a too deep or given up cell holds its pass's number, and is tried again on a later one
    local frontHead, rearHead, jointHead = 1, 1, 1
    local frontTail, rearTail, jointTail = 0, 0, 0      -- the last entry: # cannot be trusted once the head is taken
    local rearTurn = false                              -- the two lines take turns, one a frame
    local laidM3, dugM3, cellsLaid, cellsDug, skipped = 0, 0, 0, 0, 0
    local warned = {}
    local samples = {}
    local gain = 0.80
    local clock = 0
    local datum = 0
    local datumLogged = false
    local paveDist, nextJointAt = 0, 0
    local jointLines, jointsCut = {}, 0
    local wasPaving = false
    local wasPaveOn, lastX, lastZ = false, 0, 0
    local budgetLeft = 0
    local EDITS_A_FRAME = 12                            -- at most: some 3 m/s of road, and no backlog in one frame
    local again = { q = table.create(RING, false), head = 1, tail = 0, n = 0, took = 0, lost = 0, said = 0, notes = 0 }
    local lines = { front = { x = 0, z = 0, fx = 0, fz = 0 }, rear = { x = 0, z = 0, fx = 0, fz = 0 } }
    local logWait = 0

    local function log(...)
        if tune.log >= 0.5 and loader ~= nil and loader.log ~= nil then
            pcall(loader.log, "concrete_paver (host):", ...)
        end
    end
    local function note(...)
        if loader ~= nil and loader.log ~= nil then
            pcall(loader.log, "concrete_paver (host):", ...)
        end
    end
    local function warnOnce(key: string, text: string)
        if not warned[key] then
            warned[key] = true
            note(text)          -- v11: machine.toast is step-only; a call in render could stop this script
        end
    end
    local function warnEvery(_key: string, _every: number, text: string)
        log(text)
    end

    local function tuneOr(name: string, default: number): number
        local ok, v = pcall(function() return tune[name] end)   -- the game stops a script that reads a missing entry
        if ok and type(v) == "number" then return v end
        return default
    end

    local function clockText(s: number): string
        s = math.floor(s)
        return string.format("%d:%02d", math.floor(s / 60), s % 60)
    end

    local function toWorld(lx: number, ly: number, lz: number)
        local p = hull:position()
        local u = hull:up()
        local f = hull:forward()
        local r = hull:right()
        return p.x - r.x * lx + u.x * ly + f.x * lz,
               p.y - r.y * lx + u.y * ly + f.y * lz + datum,
               p.z - r.z * lx + u.z * ly + f.z * lz
    end

    local function slopes(): (number, number)
        local f = hull:forward()
        local r = hull:right()
        local function pct(s: number): number
            local c = math.sqrt(math.max(1e-6, 1 - s * s))
            return 100 * s / c
        end
        return pct(f.y), pct(-r.y)
    end

    local function calibrate()
        local p = hull:position()
        local th = terrain.height(p.x, p.z)
        local over = hull:height()
        if th ~= nil and over ~= nil then
            datum = th - (p.y - over)
            if not datumLogged then
                datumLogged = true
                log(string.format("datum: frame at y %.3f, %.3f over the ground, terrain there %.3f: offset %.3f", p.y, over, th, datum))
            end
        end
    end

    local function materialAt(x: number, y: number, z: number)
        if terrain.material == nil then return nil, nil end
        local ok, name, id = pcall(terrain.material, x, y, z)
        if ok then return name, id end
        return nil, nil
    end

    local function panY(): number
        return PAN_Y + machine.joint("mould_lift")
    end

    local function resolve(): boolean
        if concreteId ~= nil then return true end
        local keep = table.create(16)
        for _, pb in probes do
            if clock - pb.at >= 20 then
                local h2 = terrain.height(pb.x, pb.z) or pb.y
                local name, id = materialAt(pb.x, h2 - 0.02, pb.z)
                if name == nil then name, id = materialAt(pb.x, pb.y, pb.z) end
                note(string.format("dab of %d rose %.3f m, reads %s (%s)", pb.id, h2 - pb.h0, tostring(name), tostring(id)))
                if name == "concrete" and id ~= nil then
                    concreteId = id
                    note("concrete is material", id, "on this site (test dab)")
                    return true
                end
            else
                table.insert(keep, pb)
            end
        end
        probes = keep
        for k = -3, 3 do
            local x, _, z = toWorld(k * 1.0, panY(), LAY_Z)
            local h = terrain.height(x, z)
            if h ~= nil then
                local name, id = materialAt(x, h - 0.05, z)
                if name == "concrete" and id ~= nil then
                    concreteId = id
                    note("concrete is material", id, "on this site (read off the ground)")
                    return true
                end
            end
        end
        if probeNext <= #CANDIDATES then
            local id = CANDIDATES[probeNext]
            local lx = -3.375 + (probeNext - 1) * 0.45      -- each candidate its own spot across the pan, none shared
            local x, _, z = toWorld(lx, panY(), LAY_Z + 0.4)
            local h = terrain.height(x, z)
            if h ~= nil then
                terrain.fill(x, z, 0.15, 0.05 + 0.05 * probeRound, id)
                table.insert(probes, { id = id, x = x, y = h + 0.025, z = z, h0 = h, at = clock })
            end
            probeNext += 1
        elseif #probes == 0 then
            if probeRound < 2 then    -- none read back as concrete: go round again with bigger dabs
                probeRound += 1
                probeNext = 1
                note("no concrete found yet; dabbing again, round", probeRound + 1)
            else
                warnOnce("noconcrete", "No concrete found: see modloader.log")
            end
        end
        return false
    end

    local PROBE_Z = 2.40
    local kit = { mode = 0, slope = 0, s = 0, looks = {}, side = 0, m = 0, seed = nil, prime = nil, joint = 0,
        tried = -1e9, was = {}, wasOld = {}, wasN = 0, t = { table.create(20), table.create(20), table.create(20), table.create(20) }, say = 0, work = machine.value("kit_work"), cutTo = nil, gap = nil }
    local modeValue, slopeValue = machine.value("kit_mode"), machine.value("kit_slope")

    function kit.clear()
        kit.looks, kit.s, kit.side, kit.seed, kit.prime, kit.tried = {}, 0, 0, 0, 0.5, -1e9
        kit.was, kit.wasOld, kit.wasN = {}, {}, 0
    end

    function kit.look(lz: number)
        local n = 18
        local h, hit, at = kit.t[1], kit.t[2], kit.t[3]       -- all 18 are written below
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
        local last = if run >= 3 and run < n then run - 1 else run
        local first = math.max(1, last - 5)
        local sl, sh, sll, slh, c = 0, 0, 0, 0, 0
        for k = first, last do
            local i = if side > 0 then n + 1 - k else k
            local lx, y = at[i], h[i]
            sl += lx sh += y sll += lx * lx slh += lx * y c += 1
        end
        local m = if c >= 3 then math.clamp((c * slh - sl * sh) / (c * sll - sl * sl), -0.12, 0.12) else kit.m
        local raw, last_ = m, kit.looks[#kit.looks]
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
        kit.m = m
        kit.joint = side * (3.4 - 0.4 * (run - 0.5))
        table.insert(kit.looks, { s = kit.s + lz, x = (x0 + x1) / 2, z = (z0 + z1) / 2, y = mid, m = m, raw = raw,
            ux = ux, uz = uz })
        if #kit.looks > 28 then table.remove(kit.looks, 1) end
        if kit.wasN > 480 then kit.was, kit.wasOld, kit.wasN = {}, kit.was, 0 end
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

    local function along(p, v): number
        local skipLow = kit.t[4]
        table.clear(skipLow)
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

    local function lineTops(lz: number, x0: number, y0: number, z0: number, x1: number, y1: number, z1: number, crown: number): (number?, number, number)
        if kit.mode == 1 then
            local d = math.sqrt((x1 - x0) ^ 2 + (z1 - z0) ^ 2) * kit.slope / 200
            local mid = (y0 + y1) / 2
            return mid - d, mid + d, 0
        elseif kit.mode == 2 then
            local p, a, b = kit.t[1], kit.t[2], kit.t[3]
            table.clear(p) table.clear(a) table.clear(b)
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

    local function sample(lz: number, rear: boolean)
        local c = tune.cell
        local half = tune.slab_width / 2
        local step = math.min(0.2, c * 0.8)
        local wide = 2 * half - 2 * step
        local n = math.max(1, math.ceil(wide / step))
        local ly = panY()
        local x0, y0, z0 = toWorld(-half + step, ly, lz)
        local x1, y1, z1 = toWorld(half - step, ly, lz)
        local crown = tuneOr("crown", 0) / 100
        local ya, yb, cr = lineTops(lz, x0, y0, z0, x1, y1, z1, crown)
        if ya == nil then return end
        y0, y1, crown = ya :: number, yb, cr
        local widen = kit.mode == 2
        local finish = rear and kit.fin     -- finishing: only what the plow has cut is filled
        local seam = nil
        local lip, lipFrom = 0, half
        if rear and not widen then
            lip = tuneOr("edge_lip", 0)
            lipFrom = half - tuneOr("lip_width", 0.30)
        end
        local lower = if rear then 0 else tune.slab_thickness
        local done = if rear then rearDone else frontDone
        local old = if rear then rearOld else frontOld
        for i = 0, n do
            local s = i / n
            local ix, iz = (x0 + (x1 - x0) * s) // c, (z0 + (z1 - z0) * s) // c
            local bk = (ix // 8) * 1000003 + iz // 8
            local block = done[bk]
            if block == nil then
                block = table.create(65)
                done[bk] = block
            end
            local k = (ix % 8) * 8 + iz % 8 + 1
            local before = old[bk]
            local has: any = block[k]
            if has == nil and before ~= nil then has = before[k] end
            local lost = false
            if rear and has ~= nil and has ~= true and has < pass then has, lost = nil, true end
            local mark: any = 1
            if (widen or finish) and rear and not has then
                local x, z = (ix + 0.5) * c, (iz + 0.5) * c
                mark = markAt(x, z)
                if finish and not widen and mark == true then mark = 1 end
                if type(mark) == "number" and mark > 1 then
                    block[k] = true
                    if math.abs(-half + step + wide * s - kit.joint) < 0.8 then
                        seam = seam or table.create(16)
                        table.insert(seam, { x, z, mark - 10000, 0, 0 })
                    end
                end
            end
            if mark == 1 and not has and (if rear then rearTail - rearHead else frontTail - frontHead) < RING - 4 then
                block[k] = true
                doneCount += 1
                local lx = -half + step + wide * s
                if lx < 0 then lx = -lx end
                local top = y0 + (y1 - y0) * s - lx * crown - lower
                if lip > 0.001 and lx >= lipFrom then top += lip end
                local keep = widen or rear
                local cell: any = { (ix + 0.5) * c, (iz + 0.5) * c, top, if keep then block else nil, if keep then k else nil, 0, 0, if lost then true else nil, nil, nil }
                if widen and rear and math.abs(-half + step + wide * s - kit.joint) < 0.8 then
                    seam = seam or table.create(16)
                    table.insert(seam, { cell[1], cell[2], top, 0, 0 })
                end
                if rear then
                    rearTail += 1
                    rearQ[rearTail % RING + 1] = cell
                else
                    frontTail += 1
                    frontQ[frontTail % RING + 1] = cell
                end
            end
        end
        if seam ~= nil then table.insert(jointLines, { pts = seam, due = clock + 60, seam = true }) end
    end

    local SLANT_R = 0.375
    local function slantJoint(x0: number, y0: number, z0: number, x1: number, y1: number, z1: number, lx0: number, crown: number)
        local c = tune.cell
        local swap = math.abs(z1 - z0) > math.abs(x1 - x0)
        local a0, b0, a1, b1 = x0, z0, x1, z1
        if swap then a0, b0, a1, b1 = z0, x0, z1, x1 end
        local da, db = a1 - a0, b1 - b0
        local len2 = da * da + db * db
        if len2 < 1e-6 then return end
        local len = math.sqrt(len2)
        local reach = SLANT_R * len / math.abs(da)
        local pts, n = table.create(200), 0
        for ia = math.min(a0, a1) // c, math.max(a0, a1) // c do
            local a = (ia + 0.5) * c
            local on = b0 + (a - a0) * db / da
            for ib = (on - reach) // c, (on + reach) // c do
                local b = (ib + 0.5) * c
                local t = ((a - a0) * da + (b - b0) * db) / len2
                local off = ((b - b0) * da - (a - a0) * db) / len
                if off < 0 then off = -off end
                if t >= 0 and t <= 1 and off < SLANT_R then
                    local share = 0.5 + 0.5 * math.cos(math.pi * off / SLANT_R)
                    if share >= 0.1 then
                        local lx = lx0 * (1 - 2 * t)
                        if lx < 0 then lx = -lx end
                        n += 1
                        pts[n] = { if swap then b else a, if swap then a else b, y0 + (y1 - y0) * t - lx * crown, 0, share }
                    end
                end
            end
        end
        if n > 0 then table.insert(jointLines, { pts = pts, due = clock + JOINT_DELAY }) end
    end

    local function markJoint()
        local f = hull:forward()
        local len = math.sqrt(f.x * f.x + f.z * f.z)
        if len < 1e-6 then return end
        local fx, fz = f.x / len, f.z / len
        local lim = math.cos(math.rad(12))
        local alongZ = math.abs(fz) >= lim
        local alongX = math.abs(fx) >= lim
        local half = tune.slab_width / 2
        local edge = tuneOr("lip_width", 0.30) + 0.05      -- the groove stops short of a lip
        if tuneOr("edge_lip", 0) <= 0.001 then edge = 0.10 end
        local ly = panY()
        local x0, y0, z0 = toWorld(-half + edge, ly, LAY_Z)
        local x1, y1, z1 = toWorld(half - edge, ly, LAY_Z)
        local c = tune.cell
        local crown = tuneOr("crown", 0) / 100
        local ya, yb, cr = lineTops(LAY_Z, x0, y0, z0, x1, y1, z1, crown)
        if ya == nil then return end
        y0, y1, crown = ya :: number, yb, cr
        if not alongZ and not alongX then
            slantJoint(x0, y0, z0, x1, y1, z1, half - edge, crown)
            return
        end
        local pts = table.create(40)
        if alongZ then
            local zc = (math.floor((z0 + z1) / 2 / c) + 0.5) * c
            local lo, hi = math.floor(math.min(x0, x1) / c), math.floor(math.max(x0, x1) / c)
            for ix = lo, hi do
                local xc = (ix + 0.5) * c
                local t = (xc - x0) / (x1 - x0)
                if t >= 0 and t <= 1 then
                    local lx = -half + edge + t * 2 * (half - edge)
                    local top = y0 + (y1 - y0) * t
                    table.insert(pts, { xc, zc, top - (if lx < 0 then -lx else lx) * crown, 0 })
                end
            end
        else
            local xc = (math.floor((x0 + x1) / 2 / c) + 0.5) * c
            local lo, hi = math.floor(math.min(z0, z1) / c), math.floor(math.max(z0, z1) / c)
            for iz = lo, hi do
                local zc = (iz + 0.5) * c
                local t = (zc - z0) / (z1 - z0)
                if t >= 0 and t <= 1 then
                    local lx = -half + edge + t * 2 * (half - edge)
                    local top = y0 + (y1 - y0) * t
                    table.insert(pts, { xc, zc, top - (if lx < 0 then -lx else lx) * crown, 0 })
                end
            end
        end
        if #pts > 0 then
            table.insert(jointLines, { pts = pts, due = clock + JOINT_DELAY })
        end
    end

    local function releaseJoints()
        if #jointLines == 0 then return end
        local kept = 0
        for i, line in jointLines do
            if clock >= line.due then
                for _, p in line.pts do
                    jointTail += 1
                    jointQ[jointTail] = p
                end
                if #line.pts > 1 and not line.seam then jointsCut += 1 end
            else
                kept += 1
                if kept < i then jointLines[kept] = line end
            end
        end
        for i = #jointLines, kept + 1, -1 do jointLines[i] = nil end
    end

    local function skip(what: string, want: number, h: number)
        skipped += 1
        if skipped == 1 or skipped % 200 == 0 then
            log(string.format("skipped %d cells: the %s %.2f is %.2f m from the ground %.2f", skipped, what, want, want - h, h))
        end
    end

    local function work(budget: number)
        local r = tune.edit_radius
        while budget >= 1 and frontHead <= frontTail do
            local q = frontQ[frontHead % RING + 1]
            frontQ[frontHead % RING + 1] = false
            frontHead += 1
            local h = terrain.height(q[1], q[2])
            if h ~= nil then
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
                if cut > 1.0 then
                    skip("base", q[3], h)
                elseif cut > 0.01 then
                    local v = terrain.dig(q[1], q[2], r, math.min(1.2, cut / gain))
                    dugM3 += math.abs(v or 0)
                    cellsDug += 1
                end
            end
            budget -= 1
        end
        if concreteId == nil then return end
        while budget >= 1 and rearHead <= rearTail do
            local q = rearQ[rearHead % RING + 1]
            rearQ[rearHead % RING + 1] = false
            rearHead += 1
            local h = terrain.height(q[1], q[2])
            if h ~= nil then
                local need = q[3] - h
                if need > 1.0 then
                    skip("slab top", q[3], h)
                    q[4][q[5]] = pass
                elseif need > 0.005 then
                    local ask = math.min(1.2, need / gain)
                    local v = terrain.fill(q[1], q[2], if q[8] then 0.12 else r, ask, concreteId)
                    local m3 = math.max(0, v or 0)
                    laidM3 += m3
                    cellsLaid += 1
                    if cellsLaid % 13 == 0 and #samples < 60 and ask > 0.05 then
                        table.insert(samples, { x = q[1], z = q[2], h0 = h, ask = ask, top = q[3], at = clock })
                    end
                end
                if need <= 1.0 and again.tail - again.head < RING - 4 then
                    q[6], q[7] = clock + 45, if need > 0.005 then 0 else 0.5       -- v42: 0.5: stood too high, not filled
                    again.tail += 1
                    again.q[again.tail % RING + 1] = q
                end
            end
            budget -= 1
        end
        local jr = tuneOr("joint_radius", 0.15)
        local depth = tuneOr("joint_depth", 0.06)
        while budget >= 1 and jointHead <= jointTail do
            local q = jointQ[jointHead]
            jointQ[jointHead] = nil
            jointHead += 1
            local h = terrain.height(q[1], q[2])
            if h ~= nil and q[5] == 0 then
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
                    if q[4] < 2 then
                        q[4] += 1
                        table.insert(jointLines, { pts = { q }, due = clock + 90 })
                    end
                elseif h <= q[3] + 0.25 then
                    terrain.dig(q[1], q[2], jr, math.min(0.3, depth * (q[5] or 1) / gain))
                end
            end
            budget -= 1
        end
        if jointHead > jointTail then jointHead, jointTail = 1, 0 end
    end

    local function measure()
        local c = samples[1]
        if c == nil or clock - c.at < 90 then return end
        table.remove(samples, 1)
        local h = terrain.height(c.x, c.z)
        if h == nil then return end
        local rose = (h - c.h0) / c.ask
        local name = materialAt(c.x, h - 0.04, c.z)
        if rose > 0.2 and rose < 5 and name == "concrete" then
            gain = math.clamp(gain * 0.85 + rose * 0.15, 0.3, 4)
        end
        if tune.log >= 0.5 then
            log(string.format("check at (%.2f, %.2f): top %.3f, ground %.3f (%+.3f), %s; rose %.2f of asked, gain now %.2f",
                c.x, c.z, c.top, h, h - c.top, tostring(name), rose, gain))
        end
    end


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

    local function secondLook()
        local visits = (if small.busy then 4 else 10) + math.min(8, (again.tail - again.head) // 50)
        for _ = 1, math.min(40, again.tail - again.head + 1) do
            local q = again.q[again.head % RING + 1]
            again.q[again.head % RING + 1] = false
            again.head += 1
            local more = clock < q[6]       -- not due yet: to the back, so it does not hold up the ones behind it
            local h = if more then nil else terrain.height(q[1], q[2])
            if h ~= nil then visits -= 1 end
            if h ~= nil and q[9] then
                local name = materialAt(q[1], h - 0.03, q[2])
                if q[10] ~= nil and name == q[10] and q[3] - h < 0.88 then
                    terrain.dig(q[1], q[2], 0.12, math.min(0.35, 0.9 - (q[3] - h)))
                    q[6], more = clock + 12, true
                else
                    if q[10] ~= nil then
                        under(q, h, if name == q[10] then "dug, same layer" else "dug through " .. q[10])
                    end
                    q[9], q[10] = nil, nil
                    local need = q[3] - h
                    if need > 0.005 and need < 1.15 then terrain.fill(q[1], q[2], 0.12, need, concreteId) end
                    q[6], more = clock + 45, true
                end
            elseif h ~= nil then
                local name = materialAt(q[1], h - 0.02, q[2])
                if name ~= "concrete" and materialAt(q[1], h - 0.05, q[2]) == "concrete" then name = "concrete" end
                if q[7] == 0.5 then
                    q[7] = 0
                    if name == "concrete" and h - q[3] > 0.02 then name = "a skin of concrete" end       -- its neighbours'
                end
                if name == "concrete" then
                    if q[7] > 0 and q[7] < 8 and q[3] - h > 0.015 then
                        q[7] += 1
                        q[6], q[9], more = clock, true, true
                    elseif q[7] > 0 and q[7] < 8 and h - q[3] > 0.03 then
                        q[7] = 8
                        terrain.dig(q[1], q[2], 0.12, h - q[3])
                    elseif q[7] > 0 then
                        again.took += 1
                        under(q, h, "took")
                    end
                elseif q[7] < 2 then
                    under(q, h, "not concrete")
                    if q[7] == 0 then again.n += 1 end
                    q[7] += 1
                    local cut = h - q[3] + 0.15
                    if cut > 0.01 then terrain.dig(q[1], q[2], 0.12, math.min(1, cut)) end
                    q[6], q[9], q[10], more = clock + 12, true, name, true
                elseif q[7] < 8 and q[3] - h > 0.02 then
                    q[7] += 1
                    q[6], q[9], more = clock, true, true
                else
                    under(q, h, "given up")
                    again.lost += 1
                    q[4][q[5]] = pass
                end
            end
            if more then
                again.tail += 1
                again.q[again.tail % RING + 1] = q
            end
            if visits <= 0 then return end
        end
    end

    local function isHost(): boolean
        return hasTerrain and loader ~= nil and loader.is_host ~= nil and loader.is_host()
    end
    local function dialBits(joint: string): number
        return math.clamp(math.floor((machine.joint(joint) + 2) / 4), 0, 15)
    end

    local function onConcrete(): boolean
        for k = -2, 2 do
            local x, _, z = toWorld(k * 1.5, panY(), LAY_Z)
            local h = terrain.height(x, z)
            if h ~= nil and materialAt(x, h - 0.05, z) == "concrete" then return true end
        end
        return false
    end

    groundWork = function(dt: number)
        if not isHost() then return end
        clock += dt * 60
        local sb = dialBits("switch_b")
        local work_ = kit.work:get()          -- the driver's: 0 not paving (or transport, e-stop), 1 finishing, 2 paving
        local paveOn = work_ > 1.5
        kit.fin = not paveOn and work_ > 0.5
        local grooves = math.floor(sb / 8) % 2 == 1
        local lift = machine.joint("mould_lift")
        local speed = machine.forward_speed()
        local paving = (paveOn or kit.fin) and machine.running() and speed > 0.01 and lift < (if wasPaving then 0.25 else 0.22)
        if paving then small.on = clock
        elseif wasPaving and clock - small.on < 20 and lift < 0.32 then paving = (paveOn or kit.fin) and machine.running() end
        local at = hull:position()
        local moved = math.abs(at.x - lastX) + math.abs(at.z - lastZ) > 3
        local fwd = hull:forward()
        kit.s += (at.x - lastX) * fwd.x + (at.z - lastZ) * fwd.z
        lastX, lastZ = at.x, at.z
        local mode = math.clamp(math.floor(modeValue:get() + 0.5), 0, 2)
        kit.slope = slopeValue:get()
        local changed = mode ~= kit.mode and (mode == 2 or kit.mode == 2)
        kit.mode = mode
        if moved or changed then kit.clear() kit.cutTo, kit.gap = nil, nil end
        if wasPaveOn and not paveOn then
            kit.cutTo = kit.s + CUT_Z
        elseif paveOn and not wasPaveOn and kit.cutTo ~= nil then
            local gone = kit.s + CUT_Z - kit.cutTo
            kit.gap = if gone > 0.05 and gone < 3 then CUT_Z - gone else nil
        end
        if moved or changed or (paveOn and not wasPaveOn and not onConcrete()) then
            frontDone, rearDone, frontOld, rearOld, doneCount = {}, {}, {}, {}, 0
            samples = {}
            lines.front.x, lines.rear.x = 1e9, 1e9
            if moved then       -- what was still to do where it stood is let go
                frontHead, frontTail = 1, 0
                rearHead, rearTail = 1, 0
                jointHead, jointTail = 1, 0
                jointLines = {}
                again.head, again.tail = 1, 0
            end
        end
        wasPaveOn = paveOn
        if paveOn or kit.fin then pcall(calibrate) end     -- every frame it paves: the site's height under the frame
        if paving and not wasPaving then
            if clock - passAt > 120 then pass, passAt = pass + 1, clock end
            if concreteId == nil and probeNext > #CANDIDATES and #probes == 0 then   -- a search that gave up: again
                probeNext, probeRound, warned["noconcrete"] = 1, 0, nil
            end
            log(string.format("paving on (host): width %.2f, thickness %.2f, lift %.2f, mode %d", tune.slab_width, tune.slab_thickness, lift, mode))
        elseif wasPaving and not paving then
            log(string.format("paving off (host): %d cells laid, %.1f m3; %d dug; gain %.2f", cellsLaid, laidM3, cellsDug, gain))
        end
        wasPaving = paving
        if paving then
            paveDist += speed * dt
            local marked = false
            local spacing = tuneOr("joint_spacing", 4.5)
            if grooves and spacing >= 0.5 then
                if nextJointAt <= 0 or nextJointAt > paveDist + spacing then nextJointAt = paveDist + spacing end
                if paveDist >= nextJointAt then
                    markJoint()
                    marked = true
                    nextJointAt += spacing
                end
            end
            if not marked and mode == 2 then
                local looks = kit.looks
                if kit.seed ~= nil then
                    marked = true
                    small.busy = true
                    kit.look(kit.seed)
                    kit.seed += 0.25
                    if kit.seed > PROBE_Z then kit.seed = nil end
                elseif (#looks == 0 or kit.s + PROBE_Z >= looks[#looks].s + 0.25) and math.abs(kit.s - kit.tried) >= 0.25 then
                    kit.tried = kit.s                -- v39: found or not, the filling goes on
                    marked = true
                    small.busy = true
                    kit.look(PROBE_Z)
                elseif kit.prime ~= nil then
                    marked = true
                    small.busy = true
                    sample(kit.prime, false)
                    kit.prime += 0.2
                    if kit.prime >= CUT_Z then kit.prime = nil end
                end
            end
            if not marked and paveOn and kit.gap ~= nil then
                marked = true
                small.busy = true
                sample(kit.gap, false)
                kit.gap += 0.2
                if kit.gap >= CUT_Z then kit.gap = nil end
            end
            if not marked then           -- a groove's row has its frame to itself
                if kit.fin then rearTurn = true end
                local f, line = hull:forward(), if rearTurn then lines.rear else lines.front
                if math.abs(at.x - line.x) + math.abs(at.z - line.z) + 5 * (math.abs(f.x - line.fx) + math.abs(f.z - line.fz)) >= 0.05 then
                    line.x, line.z, line.fx, line.fz = at.x, at.z, f.x, f.z
                    small.busy = true
                    if rearTurn then sample(LAY_Z, true) else sample(CUT_Z, false) end
                end
                rearTurn = not rearTurn
            end
            if concreteId == nil then resolve() end
        end
        releaseJoints()
        budgetLeft = math.min(budgetLeft + tune.max_edits * dt * 60, EDITS_A_FRAME)
        local budget = math.floor(budgetLeft)
        if budget >= 1 and (frontTail >= frontHead or rearTail >= rearHead or jointTail >= jointHead) then
            local before = budget
            work(budget)
            budgetLeft -= before
        end
        if not small.busy then measure() end
        if concreteId ~= nil then secondLook() end
        if doneCount > 12000 then       -- some 50 m of road: only the stretch before this one is forgotten
            frontOld, rearOld = frontDone, rearDone
            frontDone, rearDone, doneCount = {}, {}, 0
        end
        logWait -= dt
        if logWait <= 0 then
            logWait = 5
            kit.say = if paving then 3 else 0
        elseif kit.say > 0 and not small.busy then
            kit.say -= 1
            if kit.say == 2 then
                log(string.format("paving (host): speed %.2f m/s, %d cells laid, %.1f m3, %d dug, queues %d / %d / %d, concrete %s, gain %.2f, %d skipped, %d grooves",
                    speed, cellsLaid, laidM3, cellsDug, frontTail - frontHead + 1, rearTail - rearHead + 1, jointTail - jointHead + 1,
                    tostring(concreteId), gain, skipped, jointsCut))
            elseif kit.say == 1 then
                if again.n > 0 then log(string.format("poured again (host): %d cells, %d took, %d never took, %d waiting", again.n, again.took, again.lost, again.tail - again.head + 1)) end
            elseif mode == 1 then
                log(string.format("on grade (host): cross slope %.2f%%", kit.slope))
            elseif mode == 2 then
                log(string.format("widening (host): old slab %s, joint %.2f m off the middle, its slope %.2f%%, %d looks",
                    if kit.side > 0 then "left" elseif kit.side < 0 then "right" else "not found", kit.joint, kit.m * 100, #kit.looks))
            end
        end
    end
end

local roleSaid = ""
local roleWait = 0
local groundFailed = false
local function sayRole()
    if loader == nil or loader.log == nil then return end
    local s = nil
    if loader.session ~= nil then
        local ok, v = pcall(loader.session)
        if ok then s = v end
    end
    local online = s ~= nil and s.online == true
    local host = loader.is_host ~= nil and loader.is_host()
    local copy = machine.is_copy()
    local edits = terrain ~= nil and terrain.fill ~= nil and terrain.dig ~= nil
    local text = string.format("concrete_paver: this game: %s, player %s, %s, ground edits %s: %s",
        if online then "in a session" else "single player", tostring(s and s.player), if host then "host" else "guest",
        if edits then "on" else "OFF (extended Luau off?)",
        if host and edits then "this game lays the slab" else "the host's game lays the slab")
    text ..= if copy then ", someone else drives" else ", driven here"
    if text ~= roleSaid then
        roleSaid = text
        pcall(loader.log, text)
    end
end

local ease = { usual = 1 / 60, rest = 0, work = 1, n = 0, said = 0 }
function ease.resting(dt: number): boolean
    local slow = dt > 0.026 and dt > ease.usual * 1.6
    ease.usual += (math.min(dt, 0.1) - ease.usual) * 0.02
    ease.said += dt
    if ease.rest > 0 then
        ease.rest -= math.max(dt, dt * math.abs(machine.speed()) * 2.5)
        if ease.rest > 0 then return true end
        ease.work = 0
        return false
    end
    ease.work += dt
    if not slow or ease.work < 0.5 then return false end
    ease.rest = 0.25
    ease.n += 1
    if ease.said > 30 and tune.log >= 0.5 and loader ~= nil and loader.log ~= nil then
        ease.said = 0
        pcall(loader.log, string.format("concrete_paver: slow frame (%.0f ms), resting; %d so far", dt * 1000, ease.n))
    end
    return true
end

function render(dt)
    if ease.resting(dt) then
        t += dt
        return
    end
    roleWait -= dt
    if roleWait <= 0 then roleWait = 1 sayRole() end
    small.busy = false
    local okGround, why = pcall(groundWork, dt)   -- v21: the host's game lays the slab, whoever drives
    if not okGround and not groundFailed then
        groundFailed = true
        if loader ~= nil and loader.log ~= nil then pcall(loader.log, "concrete_paver: paving stopped by an error: " .. tostring(why)) end
    end
    t += dt
    local running = machine.running()
    local mouldDown = machine.joint("mould_lift") < 0.25
    if running and not wasRunning then sweep = 0 end
    wasRunning = running
    if sweep >= 0 then
        sweep += dt
        if sweep > SWEEP_S then sweep = -1 end
    end

    local target = 0
    if running and mouldDown then
        target = 120 + 140 * math.clamp(machine.rpm() / 2100, 0, 1) + 90 * math.clamp(math.abs(machine.speed()) / 0.5, 0, 1)
    end
    local k = target > augerSpeed and 1.5 or 0.7
    augerSpeed += (target - augerSpeed) * math.min(1, dt * k)
    if augerSpeed > 0.5 then
        angle = (angle + dt * augerSpeed) % 360
        left:turn(angle)
        right:turn(-angle)
    end

    local mode = math.clamp(math.floor((machine.joint("steer_mode") + 15) / 30), 0, 3)
    local vel, spin = crawl.hull:velocity(), crawl.hull:spin()
    local ahead, across = crawl.hull:forward(), -crawl.hull:right()
    crawl.next = crawl.next % 4 + 1
    for i, pod in pods do
        cur[i] += math.clamp(60 * pod.steer:get() - cur[i], -60 * dt, 60 * dt)
        local sn, cs = math.sin(math.rad(cur[i])), math.cos(math.rad(cur[i]))
        if i == crawl.next then
            local a = crawl.hull:height(vector.create(pod.x + 0.62 * sn, 0, pod.z + 0.62 * cs))
            local b = crawl.hull:height(vector.create(pod.x - 0.62 * sn, 0, pod.z - 0.62 * cs))
            local lie = math.deg(math.atan((a - b) / 1.24))
            if lie == lie then pod.lie = math.clamp(lie, -12, 12) end
        end
        pod.pitch += (pod.lie - pod.pitch) * math.min(1, dt * 8)
        if math.abs(cur[i] - pod.at) + math.abs(pod.pitch - pod.was) > 0.03 then
            pod.at, pod.was = cur[i], pod.pitch
            pod.part:turn(cur[i], pod.pitch)
        end
        local pace = vector.dot(vel + vector.cross(spin, across * pod.x + ahead * pod.z), ahead * cs + across * sn)
        pod.pace = if pace == pace and math.abs(pace) < 50 then pace else 0
        travel[i] += pod.pace * dt
    end
    local l, r = (pods[1].pace + pods[3].pace) / 2, (pods[2].pace + pods[4].pace) / 2

    small.n += 1
    small.dt += dt
    local pace = math.max(math.abs(l), math.abs(r))
    local turned = pace > 0.001 and (pace > 1 or small.n % 2 == 0 or small.held > 0)
    if turned and small.busy and small.held < 2 then
        turned = false
        small.held += 1
    end
    if turned then
        small.held = 0
    local share = {}
    for i, d in travel do share[i] = (d % PITCH) / PITCH end
    for _, s in SHOES do
        s.part:turn(share[s.side] * s.turn)
    end
    for _, s in IDLERS do
        s.part:turn(math.deg(travel[s.side] / IDLER_R) % 360)
    end
    local roll = math.deg((travel[3] + travel[4]) / 2 / 0.26) % 360
    cartWheels[1]:turn(roll)
    cartWheels[2]:turn(roll)
    end

    small.wait += 1
    if small.wait < 3 or ((turned or small.busy) and small.wait < 6) then return end
    small.wait = 0
    dt, small.dt = small.dt, 0

    local vib = (running and mouldDown) and 1 or 0
    local load = engineLoad()
    needle("rpm", machine.rpm() / 2500, dt, vib * (0.006 + 0.010 * load))
    needle("load", load, dt, vib * (0.010 + 0.020 * load))

    needle("trk_l", math.abs(l) / 1.5, dt, vib * 0.004)
    needle("trk_r", math.abs(r) / 1.5, dt, vib * 0.004)
    local sa, sb = bits("switch_a"), bits("switch_b")
    local swLights, swBeacon, swWork, vibrOn = sa % 2 == 1, math.floor(sa / 2) % 2 == 1, math.floor(sa / 4) % 2 == 1, math.floor(sa / 8) % 2 == 1
    local swMist, estop, stringOn = sb % 2 == 1, math.floor(sb / 2) % 2 == 1, math.floor(sb / 4) % 2 == 1
    local st0 = math.clamp(math.floor((machine.joint("status") + 2) / 4), 0, 15)
    local fwd = machine.forward_speed()
    local paving = st0 % 2 == 1 and running and mouldDown and fwd > 0.01 and not estop
    local vibrating = paving and vibrOn

    local hot = 0.06
    if running then
        hot = 0.48 + 0.25 * load + 0.35 * math.max(0, load - 0.8) / 0.2 + (vibrating and 0.03 or 0)
    end
    local tauC, tauH = 240, 360                          -- seconds: warming fast, cooling slow
    if running then tauC, tauH = 30, 70 end
    temp.coolant += (hot - temp.coolant) * math.min(1, dt / tauC)
    temp.hydoil += (hot - 0.04 - temp.hydoil) * math.min(1, dt / tauH)
    bar(bars.coolant, temp.coolant)
    bar(bars.hydoil, temp.hydoil)
    if running and load > 0.95 then
        lugFor += dt
    else
        lugFor = 0
    end

    show(lightsLamps, swLights)
    show(workLamps, swWork)
    local reversing = running and fwd < -0.05
    show(backupLamps, reversing)
    local lead = math.floor(t * 16) % 8
    for _, ring in beacons do
        for k, p in ring do
            local d = (k - 1 - lead) % 8
            put(p, if swBeacon and d < 3 then 0 else 180)
        end
    end
    local states = { swLights, swBeacon, swWork, vibrOn, swMist }
    for i, p in rockers do
        put(p, if states[i] then 14 else -14)
        put(rockerLeds[i], if states[i] then 0 else 180)
    end
    put(keyTurn, if running then -45 else 0)
    local blinkFast = (t % 0.5) < 0.28
    put(estopLed, if estop and blinkFast then 0 else 180)
    local warnOn = { temp.coolant > 0.80 and (temp.coolant <= 0.92 or blinkFast), temp.hydoil > 0.85, lugFor > 8,
        st0 % 2 == 1 and running and not vibrOn, estop and blinkFast }
    for i, p in warnLeds do put(p, if warnOn[i] then 0 else 180) end
    local off = 0
    if stringOn then off = (machine.joint("string_off") - 30) / 100 end
    local tol = tune.string_tol or 0.04
    put(lineLeds[1], if stringOn and off > tol then 0 else 180)
    put(lineLeds[2], if stringOn and math.abs(off) <= tol then 0 else 180)
    put(lineLeds[3], if stringOn and off < -tol then 0 else 180)
    for i, w in wands do
        local a = 0
        if stringOn then a = math.clamp(off / 0.20, -1, 1) * 25 * WAND_SIDE[i] end
        put(w, a)
    end

    for i, p in vibs do
        put(p, if vibrating then 0.9 * math.sin(t * 157 + i * 1.7) else 0)
    end
    put(tamper, if paving then 0.55 * math.sin(t * 2 * math.pi * 2.2) else 0)
    local mistOn, cureOn = swMist and running, paving
    if mistOn ~= fansOn.mist then
        fansOn.mist = mistOn
        for _, p in mistFans do p:turn(if mistOn then 0 else 180) end
    end
    if cureOn ~= fansOn.cure then
        fansOn.cure = cureOn
        for _, p in cureFans do p:turn(if cureOn then 0 else 180) end
    end
    local want = if paving then 1 else 0
    tineDown += math.clamp(want - tineDown, -dt * 0.6, dt * 0.6)
    put(tines, (1 - tineDown) * 50 + (paving and 0.6 * math.sin(t * 9.0) or 0))
    local capWant = 0
    if running then capWant = 8 + 30 * math.clamp(machine.rpm() / 2100, 0, 1) + 25 * load end
    if sweep >= 0 then capWant = 70 end                  -- the start's puff
    capOpen += (capWant - capOpen) * math.min(1, dt * 5)
    put(rainCap, capOpen + (running and 2.5 * math.sin(t * 31) * (0.4 + load) or 0))

    if engineVoice ~= nil then
        local work = engineLoad() + (paving and 0.15 or 0) + (vibrating and 0.10 or 0)
        pcall(function() engineVoice:load(math.clamp(work, 0, 1)) end)
    end
    if reversing then
        beepT -= dt
        if beepT <= 0 then
            beepT = 1.0
            if beeper ~= nil then pcall(function() beeper:hit(1) end) end
        end
    else
        beepT = 0
    end

    needle("tab_speed", math.abs(machine.speed()), dt, 0)          -- full scale 1 m/s, i.e. 60 m/min
    needle("tab_mould", (machine.joint("mould_lift") + 0.60) / 1.15, dt, 0)
    local st = math.clamp(math.floor((machine.joint("status") + 2) / 4), 0, 15)
    local blink = (t % 0.8) < 0.45
    lampOn.pave = st % 2 == 1
    lampOn.lock = math.floor(st / 2) % 2 == 1
    lampOn.travel = math.floor(st / 4) % 2 == 1
    lampOn.warn = math.floor(st / 8) % 2 == 1 and blink
    lampOn.engine = running
    lampOn.all, lampOn.front, lampOn.rear = mode == 0, mode == 1 or mode == 3, mode == 2 or mode == 3     -- crab lights both
    for _, n in LAMPS do
        put(lamps[n], lampOn[n] and 0 or 180)
    end
end

local tabFuel = machine.part("gauge_tab_fuel")
local tabFuelL = machine.value("fuel_l")
local tabFuelLamp = machine.part("gauge_tab_l_fuel")
local tabFuelShown: number? = nil
local tabFuelT = 0

local tabFuelRender = render
function render(dt)
    tabFuelRender(dt)
    tabFuelT += dt
    local share = math.clamp(tabFuelL:get() / tune.tank_l, 0, 1)
    local shown = tabFuelShown or share
    shown += (share - shown) * math.min(1, dt * 3)
    tabFuelShown = shown
    put(tabFuel, -270 * shown)
    put(tabFuelLamp, if share < 0.15 and (tabFuelT % 1.0) < 0.55 then 0 else 180)
end

function rgcFuelScreen()   -- its own function: Luau allows 200 locals in one
    local UNIT = 1
    local tankRaw = machine.value("fuel_l")
    local tankValue = {}
    function tankValue.get(_self: any): number return tankRaw:get() * UNIT end
    local LABEL = "Concrete Paver"
    local TRUCKS = true
    local body, value = machine.body("hull"), tankValue
    local last: number? = nil
    local low, quiet, name_wait = 0, 0, 0
    local me: string? = nil

    local function truck_here(): string?
        local truck: string? = nil
        if TRUCKS and world ~= nil and world.nearest ~= nil then
            local ok, t, d = pcall(world.nearest, body:position(), "rgc_fuel_truck")
            if ok and type(t) == "table" and type(d) == "number" and d <= 12 then truck = t.name end
        end
        if truck == nil or store == nil or store.get == nil then return truck end
        local ok, has = pcall(store.get, "rgc_fuel", "truck/" .. truck .. "/l")
        if ok and (tonumber(has) or 99) <= 5 then return nil end          -- an empty truck: it came from the tanks
        return truck
    end
    local src: any, src_t, given = nil, 0, 0        -- the truck this fill comes from, false: the tanks; and what of it is off the truck already
    local function give(truck: string, n: number)
        if n <= 0 or store == nil or store.get == nil or store.set == nil then return end
        local ok, v = pcall(store.get, "rgc_fuel", "truck/" .. truck .. "/given")
        pcall(store.set, "rgc_fuel", "truck/" .. truck .. "/given", ((if ok then tonumber(v) else nil) or 0) + n)
    end
    local function book(litres: number)
        local truck: string? = if src then src else nil
        local cost = if truck ~= nil then 0 else math.floor(litres * tune.fuel_price * 100 + 0.5) / 100
        if cost > 0 and loader ~= nil and loader.is_host ~= nil and loader.is_host() and world ~= nil and world.add_money ~= nil then
            pcall(world.add_money, -cost)
        end
        if store ~= nil and store.get ~= nil and store.set ~= nil then
            local function add(k: string, n: number)
                local ok, v = pcall(store.get, "rgc_fuel", k)
                pcall(store.set, "rgc_fuel", k, ((if ok then tonumber(v) else nil) or 0) + n)
            end
            add(LABEL .. "/l", litres)
            add(LABEL .. "/$", cost)
            if truck ~= nil then
                give(truck, litres - given)
            else
                add("site/l", litres)
                add("site/$", cost)
                add("site/fills", 1)
            end
        end
        if loader ~= nil and loader.log ~= nil then
            pcall(loader.log, string.format("RGC FUEL LOG | %s | +%.1f L | $%.2f", LABEL, litres, cost))
        end
    end

    local up = machine.value("upkeep")
    local up_last, up_s, up_a, up_w, up_k = -1, 0, -1, 0, 0
    local function service_bill(dt: number)
        local v = up:get()
        if math.abs(v - up_last) > 0.3 or machine.stream_held() then up_s = 0 else up_s += dt end
        up_last = v
        if up_s < 0.5 then return end
        if v == 0 then up_a = -1 return end
        local size = math.abs(v)
        local a = math.floor(size / 10 + 0.0005)
        local w = (size - a * 10 - 0.25) / 0.09
        if v < 0 then a += 100 end
        local k = a // 50
        if up_a >= 0 then
            local cost, jobs = 0, 0
            if k == (up_k + 1) % 4 then cost, jobs = math.floor(tune.service_price * (if up_k == 1 then 1.6 elseif up_k == 3 then 2.5 else 1) + 0.5), 1 end
            if w < up_w - 8 then cost, jobs = cost + math.floor(tune.parts_price * (math.min(100, up_w) - w) / 100 + 0.5) + rgc_towed(), jobs + 1 end
            if jobs > 0 then
                if loader ~= nil and loader.is_host ~= nil and loader.is_host() and world ~= nil and world.add_money ~= nil then pcall(world.add_money, -cost) end
                if store ~= nil and store.get ~= nil and store.set ~= nil then
                    for k, n in { [LABEL .. "/$"] = cost, ["site/$"] = cost, ["site/services"] = jobs, [LABEL .. "/services"] = jobs } do
                        local ok, x = pcall(store.get, "rgc_service", k)
                        pcall(store.set, "rgc_service", k, ((if ok then tonumber(x) else nil) or 0) + n)
                    end
                end
                if loader ~= nil and loader.log ~= nil then pcall(loader.log, string.format("RGC SERVICE LOG | %s | %d jobs | $%d", LABEL, jobs, cost)) end
            end
        end
        up_a, up_w, up_k = a, w, k
    end

    local beep, cough = machine.voice("fuel_beep"), machine.voice("fuel_cough")
    local beep_t = 0
    local function low_sounds(dt: number, litres: number, mine: boolean)
        local on = machine.running() and litres > 0
        local share = litres / tune.tank_l
        local beeping = false
        if on and mine and share <= 0.1 then
            beep_t += dt
            beeping = beep_t % (if share <= 0.05 then 6 else 20) < 0.5
        else
            beep_t = 0
        end
        beep:play(if beeping then 1 else 0)
        cough:play(if on and litres < tune.full_lph * tune.burn_x / 3600 * 25 then 1 else 0)
    end
    local before = render
    function render(dt)
        before(dt)
        local now = value:get()
        if now <= 0.51 then now = 0 end
        low_sounds(dt, now, me ~= nil and loader ~= nil and loader.controlled ~= nil and loader.controlled() == me)
        service_bill(dt)
        if last == nil or machine.stream_held() then
            last, low, quiet = now, now, 0
            return
        end
        local rise = now - (last :: number)
        last = now
        if rise > tune.refuel_lps * 0.5 + 5 then
            low, quiet, src, given = now, 0, nil, 0          -- a new or respawned machine, or the jerry can: not bought at a pump
        else
            if rise > 0.001 then
                quiet = 0
                src_t -= dt
                if src == nil or src_t <= 0 then
                    src_t = 0.5
                    local s: any = truck_here() or false
                    if src ~= nil and s ~= src then
                        local part = now - rise - low
                        if part >= 0.5 then book(part) end
                        low, given = now - rise, 0
                    end
                    src = s
                end
                if src and now - low - given >= 5 then give(src, now - low - given) given = now - low end
            else
                quiet += dt
            end
            low = math.min(low, now)
            if now - low >= 2 and quiet >= 1 then
                book(now - low)
                low, src, given = now, nil, 0
            elseif quiet >= 3 then
                src, given = nil, 0
            end
        end
        if loader == nil or loader.controlled == nil or loader.gauge == nil or world == nil or world.nearest == nil then return end
        name_wait -= dt
        if name_wait <= 0 then
            name_wait = 0.25
            me = nil
            local okc, driving = pcall(loader.controlled)
            if okc and type(driving) == "string" and not string.find(driving, "walker", 1, true) then
                local ok, t, d = pcall(world.nearest, body:position(), driving)
                if ok and type(t) == "table" and t.name == driving and type(d) == "number" and d <= 10 then me = driving end
            end
        end
        if me ~= nil and loader.controlled() == me then
            if loader.tracked_jaw_fuel ~= nil then        -- the RGC FUEL panel
                pcall(rgc_diagnostics and rgc_diagnostics.fuel or loader.tracked_jaw_fuel, now / tune.tank_l, now)
            else
                pcall(loader.gauge, "rgc_own_fuel", "Fuel (L)", math.floor(now + 0.5), 0, tune.tank_l, 0.5)
            end
        end
    end
end
rgcFuelScreen()
-- RGC field care (30 Dec): the smoke of a machine that needs care, on every player's game, and the tow fee for the host's bill
function rgc_smoke_new()
local b, v = machine.body("hull"), machine.value("care")
local before = render
local was, clear, last, calm = 0, 0, -9, 0
function rgc_towed(): number
local n = was
was = 0
return n * 250
end
function render(dt)
before(dt)
local x = v:get()
calm = if math.abs(x - last) < 0.05 then calm + dt else 0
last = x
local i = math.floor(x * 5 + 0.5) - 1
if calm < 0.3 or i < 0 then return end
if i // 4 % 3 > 0 then was, clear = i // 4 % 3, 4 elseif was > 0 then
clear -= dt
if clear <= 0 then was = 0 end
end
local r = rgc_diagnostics
if i % 4 > 0 and r ~= nil and r.smoke ~= nil then
local q = b:position() - b:right() * 0.6 + b:up() * 2.8 + b:forward() * (-0.7)
pcall(r.smoke, q.x, q.y, q.z, i % 4)
end
end
end
rgc_smoke_new()
