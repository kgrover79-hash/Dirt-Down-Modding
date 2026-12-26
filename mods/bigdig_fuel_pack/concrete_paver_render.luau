-- Concrete Paver: drawn motion (render script, on every game that has the machine).
--   * the spreader augers turn while the engine runs and the mould is down;
--   * the four track pods swing about their legs with the turn the belts make (the machine steers by its belts,
--     the game's only tracked steering): all-steer swings front and rear pods opposite ways, front-steer the front
--     pair only, rear-steer the rear pair only, as the hidden steer_mode dial says.
local PITCH = 0.189678
local IDLER_R = 0.3600
local SHOES = {
    { name = "ps_fl_00", side = 1, turn = 30.1882 },
    { name = "ps_fl_01", side = 1, turn = 0.7245 },
    { name = "ps_fl_02", side = 1, turn = 0.7245 },
    { name = "ps_fl_03", side = 1, turn = 0.7245 },
    { name = "ps_fl_04", side = 1, turn = 0.7245 },
    { name = "ps_fl_05", side = 1, turn = 0.7245 },
    { name = "ps_fl_06", side = 1, turn = 0.7245 },
    { name = "ps_fl_07", side = 1, turn = 13.9651 },
    { name = "ps_fl_08", side = 1, turn = 30.1882 },
    { name = "ps_fl_09", side = 1, turn = 30.1882 },
    { name = "ps_fl_10", side = 1, turn = 30.1882 },
    { name = "ps_fl_11", side = 1, turn = 30.1882 },
    { name = "ps_fl_12", side = 1, turn = 30.1882 },
    { name = "ps_fl_13", side = 1, turn = 15.0941 },
    { name = "ps_fl_14", side = 1, turn = 0.7245 },
    { name = "ps_fl_15", side = 1, turn = 0.7245 },
    { name = "ps_fl_16", side = 1, turn = 0.7245 },
    { name = "ps_fl_17", side = 1, turn = 0.7245 },
    { name = "ps_fl_18", side = 1, turn = 0.7245 },
    { name = "ps_fl_19", side = 1, turn = 0.7245 },
    { name = "ps_fl_20", side = 1, turn = 29.0591 },
    { name = "ps_fl_21", side = 1, turn = 30.1882 },
    { name = "ps_fl_22", side = 1, turn = 30.1882 },
    { name = "ps_fl_23", side = 1, turn = 30.1882 },
    { name = "ps_fl_24", side = 1, turn = 30.1882 },
    { name = "ps_fr_00", side = 2, turn = 30.1882 },
    { name = "ps_fr_01", side = 2, turn = 0.7245 },
    { name = "ps_fr_02", side = 2, turn = 0.7245 },
    { name = "ps_fr_03", side = 2, turn = 0.7245 },
    { name = "ps_fr_04", side = 2, turn = 0.7245 },
    { name = "ps_fr_05", side = 2, turn = 0.7245 },
    { name = "ps_fr_06", side = 2, turn = 0.7245 },
    { name = "ps_fr_07", side = 2, turn = 13.9651 },
    { name = "ps_fr_08", side = 2, turn = 30.1882 },
    { name = "ps_fr_09", side = 2, turn = 30.1882 },
    { name = "ps_fr_10", side = 2, turn = 30.1882 },
    { name = "ps_fr_11", side = 2, turn = 30.1882 },
    { name = "ps_fr_12", side = 2, turn = 30.1882 },
    { name = "ps_fr_13", side = 2, turn = 15.0941 },
    { name = "ps_fr_14", side = 2, turn = 0.7245 },
    { name = "ps_fr_15", side = 2, turn = 0.7245 },
    { name = "ps_fr_16", side = 2, turn = 0.7245 },
    { name = "ps_fr_17", side = 2, turn = 0.7245 },
    { name = "ps_fr_18", side = 2, turn = 0.7245 },
    { name = "ps_fr_19", side = 2, turn = 0.7245 },
    { name = "ps_fr_20", side = 2, turn = 29.0591 },
    { name = "ps_fr_21", side = 2, turn = 30.1882 },
    { name = "ps_fr_22", side = 2, turn = 30.1882 },
    { name = "ps_fr_23", side = 2, turn = 30.1882 },
    { name = "ps_fr_24", side = 2, turn = 30.1882 },
    { name = "ps_rl_00", side = 1, turn = 30.1882 },
    { name = "ps_rl_01", side = 1, turn = 0.7245 },
    { name = "ps_rl_02", side = 1, turn = 0.7245 },
    { name = "ps_rl_03", side = 1, turn = 0.7245 },
    { name = "ps_rl_04", side = 1, turn = 0.7245 },
    { name = "ps_rl_05", side = 1, turn = 0.7245 },
    { name = "ps_rl_06", side = 1, turn = 0.7245 },
    { name = "ps_rl_07", side = 1, turn = 13.9651 },
    { name = "ps_rl_08", side = 1, turn = 30.1882 },
    { name = "ps_rl_09", side = 1, turn = 30.1882 },
    { name = "ps_rl_10", side = 1, turn = 30.1882 },
    { name = "ps_rl_11", side = 1, turn = 30.1882 },
    { name = "ps_rl_12", side = 1, turn = 30.1882 },
    { name = "ps_rl_13", side = 1, turn = 15.0941 },
    { name = "ps_rl_14", side = 1, turn = 0.7245 },
    { name = "ps_rl_15", side = 1, turn = 0.7245 },
    { name = "ps_rl_16", side = 1, turn = 0.7245 },
    { name = "ps_rl_17", side = 1, turn = 0.7245 },
    { name = "ps_rl_18", side = 1, turn = 0.7245 },
    { name = "ps_rl_19", side = 1, turn = 0.7245 },
    { name = "ps_rl_20", side = 1, turn = 29.0591 },
    { name = "ps_rl_21", side = 1, turn = 30.1882 },
    { name = "ps_rl_22", side = 1, turn = 30.1882 },
    { name = "ps_rl_23", side = 1, turn = 30.1882 },
    { name = "ps_rl_24", side = 1, turn = 30.1882 },
    { name = "ps_rr_00", side = 2, turn = 30.1882 },
    { name = "ps_rr_01", side = 2, turn = 0.7245 },
    { name = "ps_rr_02", side = 2, turn = 0.7245 },
    { name = "ps_rr_03", side = 2, turn = 0.7245 },
    { name = "ps_rr_04", side = 2, turn = 0.7245 },
    { name = "ps_rr_05", side = 2, turn = 0.7245 },
    { name = "ps_rr_06", side = 2, turn = 0.7245 },
    { name = "ps_rr_07", side = 2, turn = 13.9651 },
    { name = "ps_rr_08", side = 2, turn = 30.1882 },
    { name = "ps_rr_09", side = 2, turn = 30.1882 },
    { name = "ps_rr_10", side = 2, turn = 30.1882 },
    { name = "ps_rr_11", side = 2, turn = 30.1882 },
    { name = "ps_rr_12", side = 2, turn = 30.1882 },
    { name = "ps_rr_13", side = 2, turn = 15.0941 },
    { name = "ps_rr_14", side = 2, turn = 0.7245 },
    { name = "ps_rr_15", side = 2, turn = 0.7245 },
    { name = "ps_rr_16", side = 2, turn = 0.7245 },
    { name = "ps_rr_17", side = 2, turn = 0.7245 },
    { name = "ps_rr_18", side = 2, turn = 0.7245 },
    { name = "ps_rr_19", side = 2, turn = 0.7245 },
    { name = "ps_rr_20", side = 2, turn = 29.0591 },
    { name = "ps_rr_21", side = 2, turn = 30.1882 },
    { name = "ps_rr_22", side = 2, turn = 30.1882 },
    { name = "ps_rr_23", side = 2, turn = 30.1882 },
    { name = "ps_rr_24", side = 2, turn = 30.1882 },
}
local IDLERS = {
    { name = "pi_fl_0", side = 1 },
    { name = "pi_fl_1", side = 1 },
    { name = "pi_fr_0", side = 2 },
    { name = "pi_fr_1", side = 2 },
    { name = "pi_rl_0", side = 1 },
    { name = "pi_rl_1", side = 1 },
    { name = "pi_rr_0", side = 2 },
    { name = "pi_rr_1", side = 2 },
}

local left = machine.part("auger_l")
local right = machine.part("auger_r")
local pods = {
    { part = machine.part("pod_fl"), front = true },
    { part = machine.part("pod_fr"), front = true },
    { part = machine.part("pod_rl"), front = false },
    { part = machine.part("pod_rr"), front = false },
}
local GAUGE = 8.6            -- metres between the belts
local ARM = 2.7              -- each pod's distance from the machine's middle, along it
local MAX_DEG = 40
local angle = 0
local cur = { 0, 0, 0, 0 }

-- the belts: each shoe turns from its place toward the next one's as its side's belt runs a pitch, then starts
-- again (SHOES and IDLERS are made by the build: name, side 1 left 2 right, and the shoe's turn over a pitch)
for _, s in SHOES do s.part = machine.part(s.name) end
for _, s in IDLERS do s.part = machine.part(s.name) end
local travel = { 0, 0 }

-- each reading has one place in the cab. The console: tach 0-2500 rpm, engine load 0-100 %, the tracks' speeds, and
-- the screen's coolant and hydraulic oil temperatures. The tablet: paving speed, the mould's height (and fuel).
local dials = { rpm = machine.part("gauge_rpm"), load = machine.part("gauge_load") }
local shown = { rpm = 0, load = 0, tab_speed = 0, tab_mould = 0, trk_l = 0, trk_r = 0 }

-- the two tracks' speeds (0-1.5 m/s), and the screen's bar graphs, ten lit segments each, a segment face-out (lit)
-- once the reading passes its middle. The temperatures are the engine's and the hydraulics' warm-up: cold at the
-- start, they climb while the engine runs (the coolant in about a minute and a half, the oil slower), sit mid-scale
-- and creep up under load, and fall back once it's off.
dials.trk_l = machine.part("gauge_trk_l")
dials.trk_r = machine.part("gauge_trk_r")
local BAR_N = 10
local bars = { coolant = {}, hydoil = {} }
for k = 1, BAR_N do
    bars.coolant[k] = machine.part("gauge_bar_coolant_" .. k)
    bars.hydoil[k] = machine.part("gauge_bar_hydoil_" .. k)
end
local temp = { coolant = 0.08, hydoil = 0.06 }

-- v19: what the console's switches and the step script's dials drive. Lamps and LEDs are tiles lit on their face,
-- turned face-out (0) or back-out (180); the beacons' eight lens tiles chase round; the rest turn about their axes.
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
local function show(list, on: boolean)
    for _, p in list do p:turn(if on then 0 else 180) end
end
local function bits(joint: string): number
    return math.clamp(math.floor((machine.joint(joint) + 2) / 4), 0, 15)
end
local function bar(list, share: number)
    for k = 1, BAR_N do
        list[k]:turn(if share >= (k - 0.5) / BAR_N then 0 else 180)
    end
end

-- the cab tablet, right of the seat: two needles (travel speed 0-60 m/min, the mould's height) and lamps. Each lamp
-- is a thin tile lit on its face and dark on its back, turned face-out (on) or back-out (off) about its own axis.
dials.tab_speed = machine.part("gauge_tab_speed")
dials.tab_mould = machine.part("gauge_tab_mould")
local LAMPS = { "pave", "lock", "travel", "warn", "engine", "all", "front", "rear" }
local lamps = {}
for _, n in LAMPS do lamps[n] = machine.part("gauge_tab_l_" .. n) end
local lampOn = {}

-- v15: the feel. The augers spin up and down with weight instead of snapping on, faster with the revs and the
-- creep; the dash shakes while the vibrators run (engine on, mould down); and at engine start the needles sweep
-- full scale and back, a gauge self-test.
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
        -- up to full scale over the first half, back down over the second
        s = math.max(s, math.sin(math.clamp(sweep / SWEEP_S, 0, 1) * math.pi))
    end
    if shake > 0 then
        s += shake * (0.6 * math.sin(t * 47.0) + 0.4 * math.sin(t * 71.3 + 1.7))
    end
    dials[name]:turn(-270 * math.clamp(s, 0, 1.02))
end

local function steerAngle(w: number, v: number, arm: number): number
    if math.abs(w) < 0.004 or arm == 0 then return 0 end
    local a = math.deg(math.atan2(w * arm, math.abs(v)))
    if v < -0.02 then a = -a end
    return math.clamp(a, -MAX_DEG, MAX_DEG)
end


-- ======================================================================
-- v21: the ground work (multiplayer). The step script runs on the game of whoever drives the machine, and only the
-- host's game may edit the site, so the digging, the concrete and the grooves are done here, in the render script
-- every game runs, and only on the host's: it follows the machine as every game sees it (the frame's pose, the mould
-- lift, the speed) and the step script's hidden dials (paving on, transport, e-stop, the grooves switch). Whoever
-- drives, host or guest, the host's game lays the slab, and every player sees it. Without the loader's extended Luau
-- (no terrain) nothing is edited.
-- ======================================================================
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
    local frontQ, rearQ, jointQ = {}, {}, {}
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
    local budgetLeft = 0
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

    -- A point of the item frame (+x left, +y up, +z forward) to the site, by the tractor frame.
    local function toWorld(lx: number, ly: number, lz: number)
        local p = hull:position()
        local u = hull:up()
        local f = hull:forward()
        local r = hull:right()
        return p.x - r.x * lx + u.x * ly + f.x * lz,
               p.y - r.y * lx + u.y * ly + f.y * lz + datum,
               p.z - r.z * lx + u.z * ly + f.z * lz
    end

    -- The machine's slope along and across, in percent (+ climbing, + left side up).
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
        local keep = {}
        for _, pb in probes do
            if clock - pb.at >= 20 then
                -- read the dab where its top is now, not where it was meant to come to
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

    -- Queues the cells under one line across the kit at lz; the slab's top there is the pan's height (or the lock's),
    -- shaped by the crown (it falls away each side) and the edge lip (it stands up along both edges).
    -- The game allows a render 2000 loops, calls and 64-byte steps of memory, so the frame and the tunes are read once a
    -- line and a cell already done costs no call. The done cells are kept by blocks of 8 x 8: one big table would
    -- spend the whole budget each time it doubled.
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
        local lip, lipFrom = 0, half
        if rear then
            lip = tuneOr("edge_lip", 0)
            lipFrom = half - tuneOr("lip_width", 0.30)
        end
        local lower = if rear then 0 else tune.slab_thickness
        local done = if rear then rearDone else frontDone
        for i = 0, n do
            local s = i / n
            local ix, iz = (x0 + (x1 - x0) * s) // c, (z0 + (z1 - z0) * s) // c
            local bk = (ix // 8) * 1000003 + iz // 8
            local block = done[bk]
            if block == nil then
                block = {}
                done[bk] = block
            end
            local k = (ix % 8) * 8 + iz % 8 + 1
            if not block[k] then
                block[k] = true
                doneCount += 1
                local lx = -half + step + wide * s
                if lx < 0 then lx = -lx end
                local top = y0 + (y1 - y0) * s - lx * crown - lower
                if lip > 0.001 and lx >= lipFrom then top += lip end
                local cell = { (ix + 0.5) * c, (iz + 0.5) * c, top }
                if rear then
                    rearTail += 1
                    rearQ[rearTail] = cell
                else
                    frontTail += 1
                    frontQ[frontTail] = cell
                end
            end
        end
    end

    -- Marks a groove across the slab at the pan's trailing edge, to be cut once the concrete has landed: one row of the
    -- site's ground cells, so it is straight (the ground cannot draw a line thinner than a cell, or one at a slant). The
    -- machine must run along the site's grid, within 12 degrees, or the groove waits for the next mark.
    local function markJoint()
        local f = hull:forward()
        local len = math.sqrt(f.x * f.x + f.z * f.z)
        if len < 1e-6 then return end
        local fx, fz = f.x / len, f.z / len
        local lim = math.cos(math.rad(12))
        local alongZ = math.abs(fz) >= lim
        local alongX = math.abs(fx) >= lim
        if not alongZ and not alongX then
            warnEvery("groove_axis", 30, "Grooves wait: run straight along the site's grid")
            return
        end
        local half = tune.slab_width / 2
        local edge = tuneOr("lip_width", 0.30) + 0.05      -- the groove stops short of a lip
        if tuneOr("edge_lip", 0) <= 0.001 then edge = 0.10 end
        local ly = panY()
        local x0, y0, z0 = toWorld(-half + edge, ly, LAY_Z)
        local x1, y1, z1 = toWorld(half - edge, ly, LAY_Z)
        local c = tune.cell
        local crown = tuneOr("crown", 0) / 100
        local pts = {}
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

    -- Moves the joints whose time has come into the cutting queue.
    local function releaseJoints()
        if #jointLines == 0 then return end
        local keep = {}
        for _, line in jointLines do
            if clock >= line.due then
                for _, p in line.pts do
                    jointTail += 1
                    jointQ[jointTail] = p
                end
                if #line.pts > 1 then jointsCut += 1 end
            else
                table.insert(keep, line)
            end
        end
        jointLines = keep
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
            local q = frontQ[frontHead]
            frontQ[frontHead] = nil
            frontHead += 1
            local h = terrain.height(q[1], q[2])
            if h ~= nil then
                local cut = h - q[3]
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
        if frontHead > frontTail then frontQ, frontHead, frontTail = {}, 1, 0 end
        if concreteId == nil then return end
        while budget >= 1 and rearHead <= rearTail do
            local q = rearQ[rearHead]
            rearQ[rearHead] = nil
            rearHead += 1
            local h = terrain.height(q[1], q[2])
            if h ~= nil then
                local need = q[3] - h
                if need > 1.0 then
                    skip("slab top", q[3], h)
                elseif need > 0.005 then
                    local ask = math.min(1.2, need / gain)
                    local v = terrain.fill(q[1], q[2], r, ask, concreteId)
                    local m3 = math.max(0, v or 0)
                    laidM3 += m3
                    cellsLaid += 1
                    if cellsLaid % 13 == 0 and #samples < 60 and ask > 0.05 then
                        table.insert(samples, { x = q[1], z = q[2], h0 = h, ask = ask, top = q[3], at = clock })
                    end
                end
            end
            budget -= 1
        end
        if rearHead > rearTail then rearQ, rearHead, rearTail = {}, 1, 0 end
        -- the joints last, with what the slab leaves of the budget
        local jr = tuneOr("joint_radius", 0.15)
        local depth = tuneOr("joint_depth", 0.06)
        while budget >= 1 and jointHead <= jointTail do
            local q = jointQ[jointHead]
            jointQ[jointHead] = nil
            jointHead += 1
            local h = terrain.height(q[1], q[2])
            if h ~= nil then
                if h < q[3] - 0.08 then
                    -- the concrete has not come up here yet: wait a little more, twice at most
                    if q[4] < 2 then
                        q[4] += 1
                        table.insert(jointLines, { pts = { q }, due = clock + 90 })
                    end
                elseif h <= q[3] + 0.25 then
                    terrain.dig(q[1], q[2], jr, math.min(0.3, depth / gain))
                end
            end
            budget -= 1
        end
        if jointHead > jointTail then jointQ, jointHead, jointTail = {}, 1, 0 end
    end

    -- 1.5 s after a sampled cell was filled (its neighbours filled too), how far did the ground rise per metre asked?
    -- The samples stand in the order they were filled: one a frame, the oldest.
    local function measure()
        local c = samples[1]
        if c == nil or clock - c.at < 90 then return end
        table.remove(samples, 1)
        local h = terrain.height(c.x, c.z)
        if h == nil then return end
        local rose = (h - c.h0) / c.ask
        if rose > 0.2 and rose < 5 then
            gain = math.clamp(gain * 0.85 + rose * 0.15, 0.3, 4)
        end
        if tune.log >= 0.5 then
            local name = materialAt(c.x, h - 0.04, c.z)
            log(string.format("check at (%.2f, %.2f): top %.3f, ground %.3f (%+.3f), %s; rose %.2f of asked, gain now %.2f",
                c.x, c.z, c.top, h, h - c.top, tostring(name), rose, gain))
        end
    end


    local function isHost(): boolean
        return hasTerrain and loader ~= nil and loader.is_host ~= nil and loader.is_host()
    end
    local function dialBits(joint: string): number
        return math.clamp(math.floor((machine.joint(joint) + 2) / 4), 0, 15)
    end

    groundWork = function(dt: number)
        if not isHost() then return end
        clock += dt * 60
        local st, sb = dialBits("status"), dialBits("switch_b")
        local paveOn = st % 2 == 1
        local transport = math.floor(st / 4) % 2 == 1
        local estop = math.floor(sb / 2) % 2 == 1
        local grooves = math.floor(sb / 8) % 2 == 1
        local lift = machine.joint("mould_lift")
        local speed = machine.forward_speed()
        local paving = paveOn and not transport and not estop and machine.running() and speed > 0.01 and lift < 0.25
        pcall(calibrate)        -- every frame, as the step script did: the site's height under the frame
        if paving and not wasPaving then
            if concreteId == nil and probeNext > #CANDIDATES and #probes == 0 then   -- a search that gave up: again
                probeNext, probeRound, warned["noconcrete"] = 1, 0, nil
            end
            log(string.format("paving on (host): width %.2f, thickness %.2f, lift %.2f", tune.slab_width, tune.slab_thickness, lift))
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
            if not marked then           -- a groove's row has its frame to itself
                if rearTurn then sample(LAY_Z, true) else sample(CUT_Z, false) end
                rearTurn = not rearTurn
            end
            if concreteId == nil then resolve() end
        end
        releaseJoints()
        budgetLeft = math.min(budgetLeft + tune.max_edits * dt * 60, tune.max_edits * 4, 40)   -- 40 edits a frame at most
        local budget = math.floor(budgetLeft)
        if budget >= 1 and (frontTail >= frontHead or rearTail >= rearHead or jointTail >= jointHead) then
            local before = budget
            work(budget)
            budgetLeft -= before
        end
        measure()
        if doneCount > 30000 then       -- some 120 m of road
            frontDone, rearDone, doneCount = {}, {}, 0
        end
        logWait -= dt
        if logWait <= 0 then
            logWait = 5
            if paving then
                log(string.format("paving (host): speed %.2f m/s, %d cells laid, %.1f m3, %d dug, queues %d / %d / %d, concrete %s, gain %.2f, %d skipped, %d grooves",
                    speed, cellsLaid, laidM3, cellsDug, frontTail - frontHead + 1, rearTail - rearHead + 1, jointTail - jointHead + 1,
                    tostring(concreteId), gain, skipped, jointsCut))
            end
        end
    end
end

-- v11: each game says once (and on every change) what it is in a session, so a session's logs show which game
-- should lay the slab and whether it can; and an error in the paving is logged instead of passing unseen.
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

function render(dt)
    roleWait -= dt
    if roleWait <= 0 then roleWait = 1 sayRole() end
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

    -- augers: idle turn with the revs, more with the creep; spin up in about 1.5 s, run down in about 3 s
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

    local mode = math.clamp(math.floor((machine.joint("steer_mode") + 15) / 30), 0, 2)
    local l, r = machine.track_speed()
    local v = (l + r) / 2
    local w = (r - l) / GAUGE          -- positive turning left
    local frontArm, rearArm = ARM, -ARM
    if mode == 1 then frontArm, rearArm = 2 * ARM, 0
    elseif mode == 2 then frontArm, rearArm = 0, -2 * ARM end
    local fa = steerAngle(w, v, frontArm)
    local ra = steerAngle(w, v, rearArm)
    for i, pod in pods do
        local target = pod.front and fa or ra
        local step = 70 * dt
        cur[i] += math.clamp(target - cur[i], -step, step)
        pod.part:turn(cur[i])
    end

    travel[1] += l * dt
    travel[2] += r * dt
    local share = { (travel[1] % PITCH) / PITCH, (travel[2] % PITCH) / PITCH }
    for _, s in SHOES do
        s.part:turn(share[s.side] * s.turn)
    end
    for _, s in IDLERS do
        s.part:turn(math.deg(travel[s.side] / IDLER_R) % 360)
    end

    -- the vibrators shake the dash while the mould is down; the load needle shakes most, harder under load
    local vib = (running and mouldDown) and 1 or 0
    local load = machine.load()
    needle("rpm", machine.rpm() / 2500, dt, vib * (0.006 + 0.010 * load))
    needle("load", load, dt, vib * (0.010 + 0.020 * load))

    -- the console's track gauges and temperature bars
    needle("trk_l", math.abs(l) / 1.5, dt, vib * 0.004)
    needle("trk_r", math.abs(r) / 1.5, dt, vib * 0.004)
    -- the switches (step script's dials): lights 1, beacon 2, work 4, vibrators 8; mist 1, e-stop 2, stringline 4
    local sa, sb = bits("switch_a"), bits("switch_b")
    local swLights, swBeacon, swWork, vibrOn = sa % 2 == 1, math.floor(sa / 2) % 2 == 1, math.floor(sa / 4) % 2 == 1, math.floor(sa / 8) % 2 == 1
    local swMist, estop, stringOn = sb % 2 == 1, math.floor(sb / 2) % 2 == 1, math.floor(sb / 4) % 2 == 1
    local st0 = math.clamp(math.floor((machine.joint("status") + 2) / 4), 0, 15)
    local fwd = machine.forward_speed()
    local paving = st0 % 2 == 1 and running and mouldDown and fwd > 0.01 and not estop
    local vibrating = paving and vibrOn

    -- the coolant and the oil: the step script's sums, so the bars and its warnings agree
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

    -- lamps: the LIGHTS switch's, WORK's, and the reversing lamps whenever it backs up
    show(lightsLamps, swLights)
    show(workLamps, swWork)
    local reversing = running and fwd < -0.05
    show(backupLamps, reversing)
    -- beacons: three lenses of eight lit, round about twice a second
    local lead = math.floor(t * 16) % 8
    for _, ring in beacons do
        for k, p in ring do
            local d = (k - 1 - lead) % 8
            p:turn(if swBeacon and d < 3 then 0 else 180)
        end
    end
    -- the console: rockers up or down, their LEDs, the key turned while the engine runs, the e-stop's lamp
    local states = { swLights, swBeacon, swWork, vibrOn, swMist }
    for i, p in rockers do
        p:turn(if states[i] then 14 else -14)
        rockerLeds[i]:turn(if states[i] then 0 else 180)
    end
    keyTurn:turn(if running then -45 else 0)
    local blinkFast = (t % 0.5) < 0.28
    estopLed:turn(if estop and blinkFast then 0 else 180)
    -- the warnings' row, the step script's limits
    local warnOn = { temp.coolant > 0.80 and (temp.coolant <= 0.92 or blinkFast), temp.hydoil > 0.85, lugFor > 4,
        st0 % 2 == 1 and running and not vibrOn, estop and blinkFast }
    for i, p in warnLeds do p:turn(if warnOn[i] then 0 else 180) end
    -- the stringline: its offset (+ right of the line) on its dial, a degree a centimetre about 30
    local off = 0
    if stringOn then off = (machine.joint("string_off") - 30) / 100 end
    local tol = tune.string_tol or 0.04
    lineLeds[1]:turn(if stringOn and off > tol then 0 else 180)
    lineLeds[2]:turn(if stringOn and math.abs(off) <= tol then 0 else 180)
    lineLeds[3]:turn(if stringOn and off < -tol then 0 else 180)
    for i, w in wands do
        local a = 0
        if stringOn then a = math.clamp(off / 0.20, -1, 1) * 25 * WAND_SIDE[i] end
        w:turn(a)
    end

    -- the paving kit's motion: the vibrators buzz and the tamper strokes while paving with the vibrators on
    for i, p in vibs do
        p:turn(if vibrating then 0.9 * math.sin(t * 157 + i * 1.7) else 0)
    end
    tamper:turn(if paving then 0.55 * math.sin(t * 2 * math.pi * 2.2) else 0)
    -- the spray fans: the mist bar with MIST and the engine running, the cure cart's while paving
    local mistOn, cureOn = swMist and running, paving
    if mistOn ~= fansOn.mist then
        fansOn.mist = mistOn
        for _, p in mistFans do p:turn(if mistOn then 0 else 180) end
    end
    if cureOn ~= fansOn.cure then
        fansOn.cure = cureOn
        for _, p in cureFans do p:turn(if cureOn then 0 else 180) end
    end
    -- the cure cart: its wheels roll with the machine, the tine rake comes down onto the slab while paving
    local roll = math.deg((travel[1] + travel[2]) / 2 / 0.26) % 360
    cartWheels[1]:turn(roll)
    cartWheels[2]:turn(roll)
    local want = if paving then 1 else 0
    tineDown += math.clamp(want - tineDown, -dt * 0.6, dt * 0.6)
    tines:turn((1 - tineDown) * 50 + (paving and 0.6 * math.sin(t * 9.0) or 0))
    -- the rain cap: blown open by the exhaust with the revs and the load, fluttering; shut with the engine off
    local capWant = 0
    if running then capWant = 8 + 30 * math.clamp(machine.rpm() / 2100, 0, 1) + 25 * load end
    if sweep >= 0 then capWant = 70 end                  -- the start's puff
    capOpen += (capWant - capOpen) * math.min(1, dt * 5)
    rainCap:turn(capOpen + (running and 2.5 * math.sin(t * 31) * (0.4 + load) or 0))

    -- sounds: the engine labours with the drive, the paving kit and the vibrators; the backup alarm once a second
    if engineVoice ~= nil then
        local work = machine.drive_load() + (paving and 0.15 or 0) + (vibrating and 0.10 or 0)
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

    -- the tablet: its needles, and its lamps from the step script's status dial (4 degrees a step) and the steering
    needle("tab_speed", math.abs(machine.speed()), dt, 0)          -- full scale 1 m/s, i.e. 60 m/min
    needle("tab_mould", (machine.joint("mould_lift") + 0.35) / 0.90, dt, 0)
    local st = math.clamp(math.floor((machine.joint("status") + 2) / 4), 0, 15)
    local blink = (t % 0.8) < 0.45
    lampOn.pave = st % 2 == 1
    lampOn.lock = math.floor(st / 2) % 2 == 1
    lampOn.travel = math.floor(st / 4) % 2 == 1
    lampOn.warn = math.floor(st / 8) % 2 == 1 and blink
    lampOn.engine = running
    lampOn.all, lampOn.front, lampOn.rear = mode == 0, mode == 1, mode == 2
    for _, n in LAMPS do
        lamps[n]:turn(lampOn[n] and 0 or 180)
    end
end

-- ======================================================================
-- The cab tablet's fuel dial and LOW FUEL lamp (the fuel variant's model has them), wrapped round the render
-- above in the same way: the needle follows the litres in the tank, the lamp blinks under 15 %.
-- ======================================================================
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
    tabFuel:turn(-270 * shown)
    tabFuelLamp:turn(if share < 0.15 and (tabFuelT % 1.0) < 0.55 then 0 else 180)
end

-- ======================================================================
-- RGC fuel system (rgc_tanks_patch v2): the host's bill for fuel bought, the RGC fuel log, and the driver's gauge.
-- ======================================================================
function rgcFuelScreen()   -- its own function: Luau allows 200 locals in one
    -- the litres in the tank: a [[value]] holds 1000 at most, so fuel_l counts units of UNIT litres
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

    local function book(litres: number)
        local truck: string? = nil
        if TRUCKS and world ~= nil and world.nearest ~= nil then
            local ok, t, d = pcall(world.nearest, body:position(), "rgc_fuel_truck")
            if ok and type(t) == "table" and type(d) == "number" and d <= 12 then truck = t.name end
        end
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
                add("truck/" .. truck .. "/given", litres)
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
            if w < up_w - 8 then cost, jobs = cost + math.floor(tune.parts_price * (math.min(100, up_w) - w) / 100 + 0.5), jobs + 1 end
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

    -- running low: a cab beep for the driver under a tenth of a tank, faster under a twentieth; and for everyone near, the
    -- engine coughing through its last half minute of fuel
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
            low, quiet = now, 0          -- a new or respawned machine, or the jerry can: not bought at a pump
        else
            if rise > 0.001 then quiet = 0 else quiet += dt end
            low = math.min(low, now)
            if now - low >= 2 and quiet >= 1 then
                book(now - low)
                low = now
            end
        end
        -- on screen, only for its own driver
        if loader == nil or loader.controlled == nil or loader.gauge == nil or world == nil or world.nearest == nil then return end
        name_wait -= dt
        if name_wait <= 0 then
            name_wait = 0.25
            -- is the machine this player drives the one standing where this one stands?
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
