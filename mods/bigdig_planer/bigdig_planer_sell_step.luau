-- Big Dig Cold Planer: the milling (step script, on the game that simulates the machine).
--
-- With Milling on, the engine running and the machine creeping forward, every 0.25 m ground cell under the drum's line
-- is cut down to the drum's bottom through the mod loader's extended Luau: terrain.dig at the cell's middle with a
-- radius under one cell takes exactly the amount asked off that one cell, whatever it is made of (concrete, asphalt,
-- road mix, dirt). v61: on a held grade (the game's grade hold, or the level G took) the drum itself stands at it
-- and the machine leans to its side slope. Each cell is cut once as the drum passes (terrain.height lags its edits by some ticks).
--
-- What it takes goes up the loading conveyor: with the crusher_rocks code mod ("Tracked Crusher-Screener: boulders")
-- it rides the belt as the game's loose gravel and pours off the tip, into a truck standing under it or onto a pile;
-- without it, it is heaped on the ground under the tip (terrain.fill, the material it milled).

local DRUM_B = -1.300                 -- the drum's bottom at drum_lift 0, item frame
local DRUM_Z = -0.150                  -- the drum's line
local HALF_CUT = 1.900
local PIVOT = { 0.000, -0.100, 4.350 }   -- the conveyor's slew and raise pivot
local CONV_L = 8.600
local CONV_P0 = 30.0
local BEND_S, BEND_R, BEND_DEG = 3.850, 4.000, 16.00   -- v47: the conveyor's curve
local CHUTE_FROM = { -0.550, 1.400 }   -- v50: the hidden chutes, y and z (see belt)
local CHUTE_TO = { -0.750, 0.700 }
local BELT_AREA = 0.30                 -- v26: the belt's load cross-section, m2
local FRONT_X, REAR_X = 1.850, 1.500      -- v63: the crawlers' lines
local LEG_UP, LEG_DOWN = 0.25, 0.60
local FRONT_LOCK, REAR_LOCK = 35, 30
local steerMode = 1                    -- v65: 1 all four, 2 front, 3 rear, 4 crab

local CELL = 0.25                      -- the game's ground grid
local ONE_CELL = 0.13                  -- a dig radius that reaches one cell alone: the exact amount, no soft edge
local DONE_CAP = 3000
local QUEUE_CAP = 160                  -- cells waiting to be cut at most (about nine drum widths): past it the drum
                                       -- takes no more till the conveyor catches up, and the driver is told to slow down
local tooFast = 0                      -- seconds left of the SLOW DOWN warning

local hull = machine.body("hull")
local drumRam = machine.ram("drum_ram")
local dashBelt = machine.value("dash_belt")
local hasTerrain = terrain ~= nil and terrain.dig ~= nil and terrain.fill ~= nil and terrain.height ~= nil
-- v52: the crusher_rocks code mod is not used, even where loaded: its slots kept pouring with everything stopped.
local hasBelt = false
-- v14: the kit's own conveyor and cutting drum. The teeth cut soft ground loose and the drum intake lays it on the kit
-- belt. Hard ground (below) the script cuts ahead of and under the drum, all but the last LEAVE of it ahead, which the
-- chisels are left to try; once they are seen to cut a hard material it is left to them as well.
local loadBelt = machine.belt("load")
local primaryBelt = machine.belt("primary")       -- v46: the primary conveyor, from the drum to the discharge belt
local wasBeltStopped = false
local movingWait = 0
local intakePaused = false
local beltStopped = false
local wasOnBelt = false
local clearWait = 0          -- v53: seconds the belts still run after B, to empty into the truck
local CLEAR_S = 8.0
local wasTransport = false
local drumIntake = machine.intake("drum")
local transferIntake = machine.intake("transfer")  -- v46: the primary's head onto the discharge belt
local drumBody = machine.body("drum_unit")
-- v22: the hammering tooth bars and their rams, and the bodies whose teeth meet the ground
local banks = { machine.body("bank_a"), machine.body("bank_b") }
local strikers = { machine.ram("striker_a"), machine.ram("striker_b") }
local toothBodies = { drumBody, banks[1], banks[2] }
local spanA, spanB = { 1, -1 }, { 1, -1 }      -- each bar's travel since the last log line, for the log
local HARD = { asphalt = true, concrete = true, rock = true, quartz = true, ice = true }
local LEAVE = 0.03
local BANDS = {
    { dz = 0.55, leave = LEAVE, hardOnly = true },    -- ahead of the teeth: hard ground cut to LEAVE over the drum
    { dz = 0.25, leave = 0, hardOnly = true },        -- under the drum's front and bottom: hard ground cut right down
    { dz = 0.0, leave = 0, hardOnly = true },
    { dz = -0.45, leave = 0, hardOnly = true },       -- behind it (v55: left to the teeth too, nothing heaped)
}
local TRUST_YIELDS = 20     -- yields on a hard material before the script leaves it to the chisels
local teethSeen = {}
local teethCut = { asphalt = true, concrete = true, rock = true, quartz = true, ice = true }  -- v53: the chisels cut it all, so it all goes up the belts
local teethYields = {}       -- yields seen on each hard material
local contactWait = 0
local diagLeft = 6          -- v15: the first cells' ground calls, logged
local datumLogged = false

local done, old, doneCount = {}, {}, 0
local queue, qHead, qTail = {}, 1, 0
local held = 0              -- m3 of loose millings waiting for the belt (or the pile)
local lastMilledId: number? = nil
local gravelId: number? = nil
local milledM3, pouredM3 = 0, 0
local cells, concreteCells = 0, 0
local slot: number? = nil
local slotWait = 0
local dropWait = 0
local wasMilling, wasOn = false, false
local lockOn, lockY = false, 0
-- v61: what the drum follows in place of its depth under the wheels: the game's grade hold, or the level G took. err is
-- how far the drum must rise to stand on it, lean how far its left side stands too high (degrees); nil: neither is on.
local grade = { hold = machine.grade("hold"), lamp = machine.value("grade_on"), engaged = false, wait = false, err = nil :: number?,
    lean = nil :: number?, smooth = 0, deep = 0, short = 0, steep = 0, now = 0, said = {} }
local warned = {}
local showWait, logWait = 0, 0
local datum = 0
local full = false

local function log(...)
    if tune.log >= 0.5 and loader ~= nil and loader.log ~= nil then
        pcall(loader.log, "bigdig_planer:", ...)
    end
end

local function note(...)
    if loader ~= nil and loader.log ~= nil then
        pcall(loader.log, "bigdig_planer:", ...)
    end
end

local function warnOnce(key: string, text: string)
    if not warned[key] then
        warned[key] = true
        machine.toast(text)
        note(text)
    end
end

-- A point of the item frame (+x left, +y up, +z forward) to the site, by the main frame.
local function toWorld(lx: number, ly: number, lz: number)
    local p = hull:position()
    local u = hull:up()
    local f = hull:forward()
    local r = hull:right()
    return p.x - r.x * lx + u.x * ly + f.x * lz,
           p.y - r.y * lx + u.y * ly + f.y * lz + datum,
           p.z - r.z * lx + u.z * ly + f.z * lz
end

local function calibrate()
    local p = hull:position()
    local ok, th = pcall(terrain.height, p.x, p.z)
    local over = hull:height()
    if ok and th ~= nil and over ~= nil then
        datum = th - (p.y - over)
        if not datumLogged then
            datumLogged = true
            log(string.format("ground datum %.3f: terrain.height %.3f under the hull, hull at %.3f, %.3f over the ground", datum, th, p.y, over))
        end
    elseif not datumLogged then
        datumLogged = true
        log("terrain.height under the hull failed: " .. tostring(th))
    end
end

local function materialAt(x: number, y: number, z: number)
    if terrain.material == nil then return nil, nil end
    local ok, name, id = pcall(terrain.material, x, y, z)
    if ok then return name, id end
    return nil, nil
end

local function drumY(): number
    return DRUM_B + machine.joint("drum_lift")
end

-- The conveyor's line in the item frame: its direction and its belt's up, from the two hidden dials.
local function conveyorAxes()
    local s = math.rad(machine.joint("conv_swing"))
    local p = math.rad(CONV_P0 + machine.joint("conv_raise"))
    local dx, dy, dz = math.sin(s) * math.cos(p), math.sin(p), math.cos(s) * math.cos(p)
    local ux, uy, uz = -math.sin(s) * math.sin(p), math.cos(p), -math.cos(s) * math.sin(p)
    return dx, dy, dz, ux, uy, uz
end

-- v47: a point along the conveyor's curved line and up off it, as (a, b) along the foot's line and its up
local function conveyorLocal(along: number, up: number): (number, number)
    local th, a, b = 0, along, 0
    if along > BEND_S then
        local t = math.min(along - BEND_S, BEND_R * math.rad(BEND_DEG))
        th = t / BEND_R
        a, b = BEND_S + BEND_R * math.sin(th), -BEND_R * (1 - math.cos(th))
        local rest = along - BEND_S - t
        a += rest * math.cos(th)
        b -= rest * math.sin(th)
    end
    return a + up * math.sin(th), b + up * math.cos(th)
end

local function conveyorPoint(along: number, up: number)
    local dx, dy, dz, ux, uy, uz = conveyorAxes()
    local a, b = conveyorLocal(along, up)
    return toWorld(PIVOT[1] + dx * a + ux * b, PIVOT[2] + dy * a + uy * b, PIVOT[3] + dz * a + uz * b)
end

-- Queues the cells under the drum's line that have not been queued lately, with the level each is cut to.
local function sample()
    local step = 0.2
    local n = math.ceil((2 * HALF_CUT - 0.1) / step)
    local ly = drumY()
    -- Level across: every cell is cut to the drum's middle height, so a machine leaning on one track still mills flat
    -- side to side (the real machine levels on its four legs).
    local _, midY, _ = toWorld(0, ly, DRUM_Z)
    for b, band in BANDS do
        for i = 0, n do
            local lx = -HALF_CUT + 0.05 + (2 * HALF_CUT - 0.1) * i / n
            local x, _, z = toWorld(lx, ly, DRUM_Z + band.dz)
            local y = midY + band.leave            -- v61: the drum itself stands at the held grade
            local ix, iz = math.floor(x / CELL), math.floor(z / CELL)
            local key = (ix * 1000003 + iz) * 4 + b
            local prev = done[key] or old[key]
            if prev == nil or y < prev - 0.01 then     -- new, or the drum has gone deeper since
                if qTail - qHead + 1 >= QUEUE_CAP then
                    tooFast = 1.0      -- left uncut, so the drum still takes it if the machine is held back over it
                    return
                end
                done[key] = y
                doneCount += 1
                if doneCount >= DONE_CAP then old, done, doneCount = done, {}, 0 end
                qTail += 1
                queue[qTail] = { (ix + 0.5) * CELL, (iz + 0.5) * CELL, y, band.hardOnly }
            end
        end
    end
end

-- What waits for the belt, by what it leaves as: each material milled goes out as itself, but the hard ones (concrete,
-- asphalt, rock) come out crushed to gravel, as real millings do (tune crush = 0 sends them out as themselves too).
local CRUSHED = { concrete = "gravel", asphalt = "gravel", rock = "gravel", quartz = "quartz_gravel" }
local lots: { [string]: number } = {}
local beltIds: { [string]: number | boolean } = {}

local function outName(name: string?): string
    if name == nil then return "gravel" end
    if tune.crush >= 0.5 and CRUSHED[name] then return CRUSHED[name] end
    return name
end

-- the belt's id for a material's name, false where the belt knows no such material
local function beltId(name: string): number?
    local b = beltIds[name]
    if b == nil then
        local ok, id = false, nil
        if crusher_rocks ~= nil and crusher_rocks.material ~= nil then ok, id = pcall(crusher_rocks.material, name) end
        b = if ok and type(id) == "number" then id else false
        beltIds[name] = b
        note("conveyor: material", name, "is", tostring(b))
    end
    return if b == false then nil else b :: number
end

local function addLot(name: string?, m3: number)
    local out = outName(name)
    lots[out] = (lots[out] or 0) + m3
end

-- the largest lot waiting, its name and the belt's id for it (gravel stands in for one the belt cannot carry)
local function biggestLot(): (string?, number?, number)
    local best, most = nil, 0
    for n, m in lots do
        if m > most then best, most = n, m end
    end
    if best == nil then return nil, nil, 0 end
    return best, beltId(best) or gravelId, most
end

local function lotsText(): string
    local parts = {}
    for n, m in lots do table.insert(parts, string.format("%s %.2f", n, m)) end
    return if #parts > 0 then table.concat(parts, ", ") else "none"
end

local function takeLot(name: string, m3: number)
    local left = (lots[name] or 0) - m3
    lots[name] = if left > 0.0005 then left else nil
end

local flatTried: { [string]: boolean } = {}
local function mill()
    local budget = tune.max_edits
    while budget >= 1 and qHead <= qTail and held < tune.buffer do
        local q = queue[qHead]
        queue[qHead] = nil
        qHead += 1
        local ok, h = pcall(terrain.height, q[1], q[2])
        if diagLeft > 0 and (not ok or h == nil) then
            diagLeft -= 1
            log(string.format("terrain.height at %.2f, %.2f failed: %s", q[1], q[2], tostring(h)))
        end
        if ok and h ~= nil then
            local cut = h - q[3]
            if diagLeft > 0 and cut <= 0.005 then
                diagLeft -= 1
                log(string.format("cell %.2f, %.2f: ground %.3f under the cut level %.3f, nothing to take (hull %.3f over the ground, datum %.3f)",
                    q[1], q[2], h, q[3], hull:height(), datum))
            end
            if cut > 1.5 then
                log(string.format("skipped a cell %.2f m over the drum", cut))
            elseif cut > 0.005 then
                local name, id = materialAt(q[1], h - 0.02, q[2])
                if q[4] and (name == nil or not HARD[name] or teethCut[name]) then
                    -- the teeth's ground: left to them (it goes up the kit belt)
                    budget -= 1
                    continue
                end
                local okd, v = pcall(terrain.dig, q[1], q[2], ONE_CELL, math.min(1.2, cut))
                local m3 = if okd then math.abs(v or 0) else 0
                if diagLeft > 0 then
                    diagLeft -= 1
                    log(string.format("cell %.2f, %.2f: ground %.3f, cut to %.3f (%.3f m), %s, dig %s %s", q[1], q[2], h, q[3], cut,
                        tostring(name), if okd then "took" else "failed:", tostring(v)))
                end
                if m3 <= 0 and name ~= nil and terrain.flatten ~= nil then
                    -- the dig took nothing (some ground will not dig): bring the cell down to the drum instead.
                    -- Only real ground (a named material): open air under a rock prop would be filled, not cut.
                    local okf, fv = pcall(terrain.flatten, q[1], q[2], ONE_CELL, math.max(q[3], h - 1.2))
                    if not flatTried[name] then
                        flatTried[name] = true
                        log(string.format("%s: dig took %s, flatten took %s", name, tostring(v), tostring(fv)))
                    end
                    if okf and type(fv) == "number" and fv < 0 then m3 = -fv end
                end
                if m3 > 0 then
                    milledM3 += m3
                    held += m3 * tune.swell
                    addLot(name, m3 * tune.swell)
                    cells += 1
                    if name == "concrete" then concreteCells += 1 end
                    if id ~= nil then lastMilledId = id end
                end
            end
        end
        budget -= 1
    end
    if qHead > qTail then queue, qHead, qTail = {}, 1, 0 end
end

-- The belt, with the crusher_rocks code mod: the millings ride it and pour off the tip as loose gravel.
local function openSlot(dt: number)
    if slot ~= nil or not hasBelt then return end
    slotWait -= dt
    if slotWait > 0 then return end
    slotWait = 1
    local p = hull:position()
    local okn, n = pcall(crusher_rocks.name, p.x, p.y, p.z, 0)
    local name = "planer_" .. tostring(if okn and n then n else 0)
    local ok, s = pcall(crusher_rocks.open, name)
    if ok and s then
        slot = s
        note("conveyor: crusher_rocks slot", s, "as", name)
    end
    if gravelId == nil and crusher_rocks.material ~= nil then
        local okm, id = pcall(crusher_rocks.material, "gravel")
        if okm and id then
            gravelId = id
            note("conveyor: the site's gravel is material", id)
        end
    end
end

-- The belt's speed: starts at the tune's, Home / End change it in the seat, 0.5 to 10 m/s.
local BELT_MIN, BELT_MAX, BELT_RATE = 0.5, 10.0, 2.0
local takenM3 = 0           -- m3 the belt took since the last log line, and its waiting count
local lastWaiting = 0
local beltSet: number? = nil
local function beltSpeed(): number
    if beltSet == nil then beltSet = math.clamp(tune.belt_speed, BELT_MIN, BELT_MAX) end
    return beltSet :: number
end
local function adjustBelt(dt: number)
    local a = machine.lever("belt_adjust")
    if math.abs(a) > 0.05 then
        beltSet = math.clamp(beltSpeed() + a * BELT_RATE * dt, BELT_MIN, BELT_MAX)
    end
end

-- v50: with the kit's belts the code mod's lanes are three short hidden chutes ahead of the drum, laying what the script
-- milled in the drum intake's box, so everything rides the kit belts. Points in the hull's frame, +z forward.
-- v60: sections stand in do blocks, their functions named ahead: Luau allows a script 200 locals at a time.
local belt
do
local LANE_HALF = 0.14
local CHUTE_X = { -1.20, 0.0, 1.20 }
local CHUTE_SPEED = 2.0
local CHUTE_LAND_S0, CHUTE_LAND_S1 = 0.05, 0.35
function belt(dt: number, run: boolean)
    local speed = if machine.running() and run then CHUTE_SPEED else 0
    local waitingAll = 0
    for k, across in CHUTE_X do
        local fx, fy, fz = toWorld(across, CHUTE_FROM[1], CHUTE_FROM[2])
        local tx, ty, tz = toWorld(across, CHUTE_TO[1], CHUTE_TO[2])
        local ux, uy, uz = toWorld(across, CHUTE_FROM[1] + 1.0, CHUTE_FROM[2])
        ux, uy, uz = ux - fx, uy - fy, uz - fz
        -- each lane takes from the largest lot waiting, as itself (or as gravel where the belt has no such material)
        local lot, id, most = biggestLot()
        local give = if id ~= nil and speed > 0 then math.min(most / (#CHUTE_X - k + 1), 0.5) else 0
        local ok, taken, _, waiting, poured = pcall(crusher_rocks.belt, slot, k - 1, fx, fy, fz, tx, ty, tz, ux, uy, uz, LANE_HALF, speed, dt, 1,
            if give > 0 then id else -1, give, CHUTE_LAND_S0, CHUTE_LAND_S1, (fx + tx) / 2, (fy + ty) / 2, (fz + tz) / 2)
        if not ok then
            warnOnce("belt" .. k, "Conveyor: the crusher_rocks belt " .. tostring(k - 1) .. " refused: " .. tostring(taken))
            if k == 1 then hasBelt = false end
            return
        end
        if give > 0 and (taken or 0) > 0 then
            held = math.max(0, held - taken)
            takenM3 += taken
            if lot ~= nil then takeLot(lot, taken) end
        end
        waitingAll += waiting or 0
        pouredM3 += poured or 0
    end
    lastWaiting = waitingAll
    full = waitingAll > 120 and held >= tune.buffer * 0.9
end
end

-- Without the code mod: heap the millings on the ground under the tip, a little at a time.
local function heap(dt: number)
    dropWait -= dt
    if dropWait > 0 or held < 0.05 then return end
    dropWait = 0.25
    local id = lastMilledId
    if id == nil then return end
    local x, _, z = conveyorPoint(CONV_L + 0.2, 0)
    local r = 0.7
    local ask = math.min(0.25, held / (math.pi * r * r))
    local ok, v = pcall(terrain.fill, x, z, r, ask, id)
    local m3 = if ok and v ~= nil and v > 0 then v else ask * math.pi * r * r * 0.5
    held = math.max(0, held - m3)
    pouredM3 += m3
    if held <= 0 then lots = {} end
end

-- v14: what the chisel teeth meet: per material, how often the ground gave way under them and the least it could hold
local function teethWatch()
  for _, body in toothBodies do
    local ok, list = pcall(body.contacts, body)
    if not ok or list == nil then continue end
    for _, c in list do
        if c.against == "ground" and c.material ~= nil then
            local t = teethSeen[c.material]
            if t == nil then
                t = { n = 0, yielded = 0, cap = nil, total = 0 }
                teethSeen[c.material] = t
            end
            t.n += 1
            if c.cap ~= nil and c.cap >= 0 and (t.cap == nil or c.cap < t.cap) then t.cap = c.cap end
            if c.yielded then
                t.yielded += 1
                if HARD[c.material] and not teethCut[c.material] then
                    teethYields[c.material] = (teethYields[c.material] or 0) + 1
                end
            end
        end
    end
  end
    for name, n in teethYields do
        if not teethCut[name] and n >= TRUST_YIELDS then
            teethCut[name] = true
            log("the chisels cut " .. name .. ": the script leaves it to them")
            machine.toast("The chisel teeth cut " .. name)
        end
    end
end

-- v22: the tooth bars hammer: the two driven against each other, PULSE_HZ times a second, PULSE_AMP either way along
-- their slides, while the drum is down and milling; otherwise both are drawn back to the middle.
local pulse
do
local PULSE_HZ, PULSE_AMP, PULSE_RATE = 8, 0.020, 1.9
local phase, pulseGain = 0, 0
function pulse(dt: number, active: boolean)
    local goal = 0
    if active and dt > 0 and dt <= 0.035 then
        phase = (phase + math.min(PULSE_HZ * dt, 0.24)) % 1
        pulseGain = math.min(1, pulseGain + dt / 0.15)
        goal = PULSE_AMP * pulseGain * math.sin(phase * 2 * math.pi)
    else
        phase, pulseGain = 0, 0
    end
    local t = PULSE_RATE * math.max(dt, 0.001)
    strikers[1]:ask(math.clamp((goal - strikers[1]:stroke()) / t, -1, 1), 1)
    strikers[2]:ask(math.clamp((-goal - strikers[2]:stroke()) / t, -1, 1), 1)
    local a, b = machine.joint("pulse_a"), machine.joint("pulse_b")
    spanA[1], spanA[2] = math.min(spanA[1], a), math.max(spanA[2], a)
    spanB[1], spanB[2] = math.min(spanB[1], b), math.max(spanB[2], b)
end
end

-- v22: the drum's down-feed. While milling, the driver's lower is slowed as the drum ram's load climbs and stopped
-- where it nears the relief or the machine's nose starts to lift; a lift past LIFT_RAISE raises the drum a touch.
-- The nose is the hull's pitch over a baseline that follows the ground's slope over several seconds.
local pitchF: number? = nil       -- v23: the pitch averaged over about half a second, so a bounce is not a lift
local feedState = "driver"
local feedPeakLoad, feedPeakNose = 0, 0
local bounceMax = 0             -- v24: the hull's fastest up or down speed since the last log line
local cutDepth: number? = nil
local feedDrum
local rollF: number? = nil        -- the hull's lean, smoothed, above zero: the left side is high
-- v63: the crawlers' legs. rear: how high the rear pair stands (m, under 0 let down), tilt and front: half the difference
-- of the rear and of the front pair, above zero the left crawler up, which lets the machine's left side down
-- v65: ahead: how far the front pair as a whole has moved, once the rear one is at its end; nose: rear less ahead, what
-- the machine's pitch takes; slope: the held grade's own along the travel, degrees
local level = { raise = 0, height = nil :: number?, rear = 0, tilt = 0, front = 0, ahead = 0, nose = 0, slope = nil :: number?, run = 0, lastY = nil :: number?, full = false, pitch = nil :: number?, lean = nil :: number?, state = "home" }
do
local LIFT_SLOW, LIFT_STOP, LIFT_RAISE = 0.3, 0.6, 1.2       -- degrees of nose-up over the baseline
local pitchBase: number? = nil
local depthShowWait = 0
local DEPTH_MAX, DEPTH_RATE = 0.35, 0.05     -- m, m/s while Up / Down is held
local function hullPitch(): number
    local f = hull:forward()
    return math.deg(math.asin(math.clamp(f.y, -1, 1)))
end
function grade.warn(key: string, text: string)
    if not machine.occupied() or grade.now - (grade.said[key] or -100) < 10 then return end
    grade.said[key] = grade.now
    machine.toast(text)
    log(text)
end

-- v61: reads the grade hold and G once a tick. The later of the two picked is the one followed; a hand on Up / Down lets
-- either go and the drum keeps the depth it stands at.
function grade.follow(dt: number, cutMode: boolean)
    grade.now += dt
    local lift = machine.joint("drum_lift")
    local lever = machine.lever("grade_lock") >= 0.5
    local engaged = grade.hold:engaged()
    local byHand = math.abs(machine.lever("drum_height")) > 0.05
    if engaged and not grade.engaged then
        if lever then machine.release("grade_lock"); lever = false end
        lockOn = false
        machine.toast(if cutMode then "Grade hold on: the drum follows it" else "Held with the drum up: cut to depth (N) first, then hold")
        log(string.format("grade hold on: drum %.3f, %s", lift, if cutMode then "cutting" else "up"))
    end
    if byHand and (engaged or lockOn) then
        if engaged then grade.hold:let_go(); engaged = false end
        if lever then machine.release("grade_lock"); lever = false end
        lockOn = false
        machine.toast("Grade off: Up / Down sets the cut depth")
        log("grade let go by hand")
    end
    -- the level is kept without the ground datum, which is measured now and then
    local _, y, _ = toWorld(0, drumY(), DRUM_Z)
    y -= datum
    if lever and not lockOn then
        -- once the drum stands where it was asked: at its depth, or on the hold it follows
        if cutMode and math.abs(if engaged then grade.smooth else (cutDepth or tune.cut_depth) + lift) < 0.015 then
            if engaged then grade.hold:let_go(); engaged = false end
            lockOn, lockY, grade.wait = true, y, false
            machine.toast("Grade lock on: the drum holds this level")
            log(string.format("grade lock at %.3f", lockY + datum))
        elseif not grade.wait then
            grade.wait = true
            machine.toast("Grade lock waits for the drum to reach its depth (N)")
        end
    elseif not lever then
        if lockOn then machine.toast("Grade lock off: the drum keeps this depth") end
        lockOn, grade.wait = false, false
    end
    grade.engaged = engaged
    if engaged then
        grade.err = grade.hold:error()
        grade.lean = math.deg(math.atan(grade.hold:cross_error() / (2 * HALF_CUT)))
        grade.y = y + datum + (grade.err :: number)
    elseif lockOn then
        grade.err = lockY - y
        grade.lean = rollF or 0
        grade.y = lockY + datum
    else
        if grade.err ~= nil and cutMode then cutDepth = math.clamp(-lift, 0, DEPTH_MAX) end     -- the drum stays where it stands
        grade.err, grade.lean = nil, nil
        grade.smooth, grade.deep, grade.steep = 0, 0, 0
    end
    grade.lamp:set(if grade.err ~= nil then 1 else 0)
    if grade.err == nil then return end
    grade.smooth += ((grade.err :: number) - grade.smooth) * math.min(1, dt / 0.05)
    grade.short = -DEPTH_MAX - (lift + grade.smooth)          -- above zero: the grade lies this much under the drum's reach
    grade.deep = if cutMode and grade.short > 0.01 then grade.deep + dt else 0
    if grade.deep > 1 then
        grade.warn("deep", string.format("Grade is %.2f m under the drum's reach: take another pass", grade.short))
    end
    grade.steep = if cutMode and level.full and math.abs(grade.lean :: number) > 0.5 then grade.steep + dt else 0
    if grade.steep > 2 then
        grade.warn("steep", string.format("Can't lean to the side slope: %.1f degrees off", math.abs(grade.lean :: number)))
    end
end
-- v30: the drum servo. Up / Down set the cut depth (0 to 0.35 m below the wheels); N on drives the drum to it and holds
-- it there, pressing back down whenever the ground pushes it up; N off (or transport) takes the drum right up. Into
-- the ground the feed is slowed to a share of the ram's rate, and slowed or held while the machine's nose lifts.
local DRUM_RATE = 0.20                          -- m/s, the drum ram's
local GROUND_LIFT = 0.02                      -- the drum's joint below this is in the ground: feed slowly
local FEED_SHARE, FEED_SHARE_DEEP = 0.25, 0.15
-- v61: the pitch the ground under the wheels gives the hull (the legs' stand counted in), so that on a held grade a
-- rise in the ground is not taken for the drum lifting the nose. nil without the loader.
local function groundPitch(): number?
    if not hasTerrain then return nil end
    local function under(lx: number, lz: number): number?
        local ax, _, az = toWorld(lx, 0, lz)
        local bx, _, bz = toWorld(-lx, 0, lz)
        local a, b = terrain.height(ax, az), terrain.height(bx, bz)
        return if a ~= nil and b ~= nil then (a + b) / 2 else nil
    end
    local f, r = under(FRONT_X, 3.05), under(REAR_X, -3.05)
    if f == nil or r == nil then return nil end
    return math.deg(math.atan((f - r + level.rear - level.ahead) / 6.1))
end
local liftF, liftBase = nil :: number?, 0
function feedDrum(dt: number, cutMode: boolean)
    local raw = hullPitch()
    if pitchF == nil then pitchF = raw end
    pitchF = (pitchF :: number) + (raw - (pitchF :: number)) * math.min(1, dt / 0.5)
    local pitch = pitchF :: number
    if pitchBase == nil then pitchBase = pitch end
    local nose = pitch - (pitchBase :: number)
    pitchBase = (pitchBase :: number) + (pitch - (pitchBase :: number)) * math.min(1, dt / (if nose > LIFT_SLOW then 8 else 3))

    local under = if grade.err ~= nil and cutMode then groundPitch() else nil
    if under ~= nil then
        local off = raw - (under :: number)
        if liftF == nil then liftF, liftBase = off, off end
        liftF = (liftF :: number) + (off - (liftF :: number)) * math.min(1, dt / 0.5)
        nose = (liftF :: number) - liftBase
        liftBase += nose * math.min(1, dt / (if nose > LIFT_SLOW then 8 else 3))
    else
        liftF = nil
    end

    if cutDepth == nil then cutDepth = math.clamp(tune.cut_depth, 0, DEPTH_MAX) end
    if level.keep ~= nil then cutDepth = math.clamp(level.keep, 0, DEPTH_MAX) level.keep = nil end
    local adj = machine.lever("drum_height")       -- -1 deeper .. 1 shallower
    if math.abs(adj) > 0.05 then
        cutDepth = math.clamp((cutDepth :: number) - adj * DEPTH_RATE * dt, 0, DEPTH_MAX)
        depthShowWait = 0.6
    elseif depthShowWait > 0 then
        depthShowWait -= dt
        if depthShowWait <= 0 and machine.occupied() then
            machine.toast(string.format("Cut depth %.2f m", cutDepth :: number))
        end
    end

    local lift = machine.joint("drum_lift")
    if not machine.running() then
        feedState = "engine off"
        return
    end
    level.target = cutDepth
    if level.parked then
        feedState = "left down"
        drumRam:ask(0)
        return
    end
    if not cutMode then
        feedState = "up"
        drumRam:ask(math.clamp((0.30 - lift) / 0.02, 0, 1))
        return
    end
    local load = machine.joint_load("drum_lift")
    feedPeakLoad = math.max(feedPeakLoad, load)
    feedPeakNose = math.max(feedPeakNose, nose)
    local err = -(cutDepth :: number) - lift        -- below zero: the drum is above its depth
    local band = 0.02
    if grade.err ~= nil then
        err = math.clamp(lift + grade.smooth, -DEPTH_MAX, 0.30) - lift
        band = 0.03                                 -- softer: the held grade moves with the machine's bounce
    end
    -- v66: on a held grade the drum goes down as the legs lift the machine and up as they lower it, so that it stays put
    local along = if grade.err ~= nil then level.raise / DRUM_RATE else 0
    if err / band - along >= 0 then
        drumRam:ask(math.clamp(err / band - along, 0, 1))
        feedState = if err > 0.01 then "up to depth" else "at depth"
        return
    end
    if nose > LIFT_RAISE then
        drumRam:ask(0.25)
        feedState = "raising (nose up)"
        return
    end
    local share = math.clamp(along - err / band, 0, 1)
    local cap = 1
    if lift < GROUND_LIFT then
        cap = if -lift > 0.20 then FEED_SHARE_DEEP else FEED_SHARE
        if nose > LIFT_SLOW then cap = math.min(cap, 0.1) end
        cap = math.min(1, cap + math.max(0, along))
        if nose > LIFT_STOP then cap = 0 end
    end
    share = math.min(share, cap)
    feedState = if err > -0.01 then "at depth" elseif cap == 0 then "held (nose up)" elseif lift < GROUND_LIFT then "feeding down" else "lowering"
    drumRam:ask(-share)
end
end

-- v35: what the drum may take, m3/s: the belt's pour or the tune's cap, the lesser
local function takeRate(): number
    return math.min(beltSpeed() * BELT_AREA, tune.intake_max)
end

-- v63: the four legs level the machine. With N on, its pitch and lean are kept as they stood when the cut began (on a held
-- grade the lean is the grade's side slope): the rear legs let the rear crawlers down into the cut and up out of it, and
-- lean the machine with the front ones moving along. The front pair shares its load left and right all the time, as a
-- planer's coupled front legs do, so the machine stands on three points and never rocks on two corners. N off: home.
local levelLegs
do
local legs = { machine.value("leg_fl"), machine.value("leg_fr"), machine.value("leg_rl"), machine.value("leg_rr") }
local PITCH_GAIN, PITCH_BAND, PITCH_MOST = 0.12, 0.05, 0.20       -- m/s a degree, degrees left alone, m/s (v66: twice v63's)
local noseF: number? = nil       -- v66: the pitch smoothed over 0.2 s, for the legs alone (pitchF takes 0.5)
local LEAN_GAIN, LEAN_BAND, LEAN_MOST = 0.078, 0.05, 0.15         -- (2.5 a second: 0.031 m of half difference a degree)
local SHARE_GAIN, SHARE_BAND = 0.16, 0.04          -- v65: 0.08 fell behind on the user's ground
local HOME = 0.05
local leanF = 0
local known = false
local function home(x: number, by: number): number
    return if math.abs(x) <= by then 0 else x - math.sign(x) * by
end
local function followSlope(dt: number)
    if grade.err == nil then level.slope, level.lastY, level.run = nil, nil, 0; return end
    if level.lastY == nil then level.lastY, level.run = grade.y, 0 end
    level.run += machine.forward_speed() * dt
    if math.abs(level.run) >= 0.5 then
        local now = math.clamp(math.deg(math.atan((grade.y - (level.lastY :: number)) / level.run)), -15, 15)
        level.slope = if level.slope == nil then now else (level.slope :: number) + (now - (level.slope :: number)) * 0.3
        level.lastY, level.run = grade.y, 0
    end
    if level.slope ~= nil then
        level.pitch = (level.pitch :: number) + math.clamp((level.slope :: number) - (level.pitch :: number), -dt, dt)
    end
end
function levelLegs(dt: number, cutMode: boolean)
    if not known then       -- a loaded machine's legs stand where they stood
        known = true
        local at = {}
        for i, v in legs do
            local x = v:get()
            at[i] = if x > 0 then x * LEG_UP else x * LEG_DOWN
        end
        level.front, level.tilt = (at[1] - at[2]) / 2, (at[3] - at[4]) / 2
        level.nose = (at[3] + at[4] - at[1] - at[2]) / 2
    end
    local raw = -math.deg(math.asin(math.clamp(hull:right().y, -1, 1)))
    if rollF == nil then rollF = raw end
    rollF = (rollF :: number) + (raw - (rollF :: number)) * math.min(1, dt / 0.1)
    local nowPitch = math.deg(math.asin(math.clamp(hull:forward().y, -1, 1)))
    noseF = if noseF == nil then nowPitch else (noseF :: number) + (nowPitch - (noseF :: number)) * math.min(1, dt / 0.2)
    level.full = false
    if not machine.running() then
        level.state = "engine off"
    elseif level.parked then
        level.state = "left as it stood"
    elseif not cutMode then
        level.pitch, level.lean = nil, nil
        level.nose, level.tilt = home(level.nose, HOME * dt), home(level.tilt, HOME * dt)
        level.state = if level.nose == 0 and level.tilt == 0 then "home" else "going home"
    else
        local pitch = noseF :: number
        if level.pitch == nil then level.pitch = pitch end
        -- v65: on a held grade the machine lies along the grade, not at the pitch it had when the cut began
        followSlope(dt)
        local nose = pitch - (level.pitch :: number)            -- above zero: the nose is up, the rear is low
        if math.abs(nose) > PITCH_BAND then
            level.nose -= math.clamp(nose * PITCH_GAIN, -PITCH_MOST, PITCH_MOST) * dt
        end
        if level.lean == nil then level.lean = rollF end
        local err = (rollF :: number) - (level.lean :: number)       -- above zero: the left side has come up
        if grade.lean ~= nil then
            leanF += ((grade.lean :: number) - leanF) * (if grade.engaged then math.min(1, dt / 0.1) else 1)
            err, level.lean = leanF, nil
        else
            leanF = 0
        end
        local most = (LEG_UP + LEG_DOWN) / 2 - 0.005        -- v65: a pair makes room by going down or up as a whole
        if math.abs(err) > LEAN_BAND then
            local by = math.clamp(err * LEAN_GAIN, -LEAN_MOST, LEAN_MOST) * dt
            level.full = math.abs(level.tilt + by) > most
            if not level.full then level.front += by end
            level.tilt += by
        end
        level.tilt = math.clamp(level.tilt, -most, most)
        level.state = if level.full then "legs at their end" elseif math.abs(err) > LEAN_BAND then "leaning" else "level"
    end
    if machine.running() then
        local l, r = machine.signal("track_fl.load"), machine.signal("track_fr.load")
        local off = if l + r > 20000 then (l - r) / (l + r) else 0
        if math.abs(off) > SHARE_BAND then level.front += off * SHARE_GAIN * dt end
        level.front = math.clamp(level.front, -(LEG_UP + LEG_DOWN) / 2, (LEG_UP + LEG_DOWN) / 2)
    end
    -- v65: the lean comes first: each pair stands where both its legs reach. The nose is the rear pair's work, and what
    -- that has no room for the front pair's.
    local rearTop, rearLow = LEG_UP - math.abs(level.tilt), math.abs(level.tilt) - LEG_DOWN
    local frontTop, frontLow = LEG_UP - math.abs(level.front), math.abs(level.front) - LEG_DOWN
    level.ahead = math.min(0, frontTop)
    level.rear = math.clamp(level.ahead + level.nose, rearLow, rearTop)
    level.ahead = math.clamp(level.rear - level.nose, frontLow, frontTop)
    level.nose = level.rear - level.ahead
    -- v66: how fast the legs lift the machine at the drum's line, m/s, for the drum to go the other way
    local height = -(0.525 * level.rear + 0.475 * level.ahead)
    level.raise = if level.height == nil then 0 else (height - (level.height :: number)) / math.max(dt, 0.001)
    level.height = height
    local at = { level.ahead + level.front, level.ahead - level.front, level.rear + level.tilt, level.rear - level.tilt }
    for i, v in legs do v:set(at[i] / (if at[i] > 0 then LEG_UP else LEG_DOWN)) end
end
end

-- v28: the travel speed hold. The select picks one of four speeds, the throttle a share of it. v63: the script is the whole
-- drive: it leads the machine up to that speed and down again, pushing or holding back as it must within what 900 kW can
-- push at that speed, and stands on the brake once stopped.
local speedCap: number? = nil         -- v36: the travel speed the cut is held to so the drum takes no more than intake_max
local drive
do
local pedal = machine.value("pedal")
local RANGE_SPEEDS = { 0.22, 0.66, 2.2, 10.0 }
local RANGE_NAMES = { "1: 13 m/min, milling", "2: 40 m/min", "3: 8 km/h", "4: 36 km/h, transport" }
local hold, revs = machine.value("hold_brake"), machine.value("revs")
local FULL_SPEED = 0.9                             -- m/s up to which the engine can give the whole push
local SPEED_UP, SLOW_DOWN = 1.5, 2.5               -- m/s2
local BACK_MOST = 0.35                             -- the share of the push it holds back with
local led = 0                                      -- the speed asked of the machine this moment
local standing = true
local driveI = 0
local lastRange = 0
local function rangeIndex(): number
    local share = machine.lever("range")
    return math.clamp(math.floor((share - 0.97) / 0.01 + 0.5) + 1, 1, 4)
end
local cruiseOn = false
local cruiseLamp = machine.value("cruise_on")
local capLogged, capWait = -1, 0
-- v65: K steps through the steering modes. Front and rear each as a share of their own lock, above zero to the left.
local STEER_NAMES = { "all four tracks", "front tracks", "rear tracks", "crab" }
local steerFront, steerRear = machine.value("steer_front"), machine.value("steer_rear")
local function steering()
    if machine.pressed("steer_mode") then
        steerMode = steerMode % 4 + 1
        if machine.occupied() then machine.toast("Steering: " .. STEER_NAMES[steerMode]) end
        log("steering: " .. STEER_NAMES[steerMode])
    end
    local s = machine.lever("steer")
    steerFront:set(if steerMode == 3 then 0 elseif steerMode == 4 then s * REAR_LOCK / FRONT_LOCK else s)
    steerRear:set(if steerMode == 2 then 0 elseif steerMode == 4 then s else -s)
end
local function push(want: number, v: number, dt: number)
    if machine.lever("brake") > 0.05 or not machine.running() then
        -- the brake's own row does the braking; a dead engine holds the machine back
        led, driveI, standing = v, 0, math.abs(v) < 0.15
        pedal:set(0)
        hold:set(if standing then 1 elseif machine.running() then 0 else 0.5)
        return
    end
    led += math.clamp(want - led, -(if math.abs(want) < math.abs(led) then SLOW_DOWN else SPEED_UP) * dt, (if math.abs(want) < math.abs(led) then SLOW_DOWN else SPEED_UP) * dt)
    led = math.clamp(led, v - 1, v + 1)
    standing = want == 0 and math.abs(led) < 0.05 and (standing or math.abs(v) < 0.12)
    if standing then
        driveI = 0
        pedal:set(0)
        hold:set(1)
        return
    end
    hold:set(0)
    local able = math.min(1, FULL_SPEED / math.max(math.abs(v), 0.01))
    local fore = if v < -0.05 then BACK_MOST else able
    local back = if v > 0.05 then BACK_MOST else able
    local err = led - v
    driveI = math.clamp(driveI + err * dt * 1.2, -back, fore)
    pedal:set(math.clamp(err * 0.5 + driveI, -back, fore))
end
function drive(dt: number)
    steering()
    local v = machine.forward_speed()
    local milling = machine.lever("mill") >= 0.5 and machine.lever("transport_mode") < 0.5
    revs:set(if not machine.running() then 0 elseif milling then 1
        elseif math.abs(v) > 0.1 or math.abs(pedal:get()) > 0.02 then 0.45 + 0.055 * math.min(10, math.abs(v)) else 0)
    local r = rangeIndex()
    if machine.pressed("cruise") then
        cruiseOn = not cruiseOn and machine.running()
        if machine.occupied() then machine.toast(if cruiseOn then "Cruise on (J or brake or reverse to stop)" else "Cruise off") end
    end
    if cruiseOn and (not machine.running() or machine.lever("brake") > 0.1 or machine.lever("throttle") < -0.1) then
        cruiseOn = false
        if machine.occupied() then machine.toast("Cruise off") end
    end
    cruiseLamp:set(if cruiseOn then 1 else 0)
    if r ~= lastRange then
        if lastRange ~= 0 and machine.occupied() then machine.toast("Range " .. RANGE_NAMES[r]) end
        lastRange = r
    end
    local lever = machine.lever("throttle")
    if cruiseOn then lever = 1 end
    if math.abs(lever) < 0.03 or not machine.running() then
        speedCap = nil
        push(0, v, dt)
        return
    end
    local want = lever * RANGE_SPEEDS[r]
    -- v36: while cutting, no faster than the drum may take what it cuts (1.3 times the solid, loose)
    speedCap = nil
    local depth = -machine.joint("drum_lift")
    if machine.lever("mill") >= 0.5 and machine.lever("transport_mode") < 0.5 and depth > 0.03 then
        local cap = math.max(0.03, takeRate() * tune.belt_fill / (1.3 * 2 * HALF_CUT * depth))
        if want > cap then
            want = cap
            speedCap = cap
        end
        -- v54: log the held speed when it moves, to tune belt_fill by
        capWait -= dt
        if math.abs(cap - capLogged) > 0.05 and capWait <= 0 then      -- v63: every 20 s at most
            capLogged, capWait = cap, 20
            log(string.format("cut speed held to %.0f m/min: %.2f m deep, belt %.1f m/s, belt_fill %.2f", cap * 60, depth, beltSpeed(), tune.belt_fill))
        end
    end
    push(want, v, dt)
end
end

-- the sell point under the conveyor's head (tools/planer_sell.py)
local seller = { total = 0 }
do
    local PRICE: { [string]: number } = {
        sand = 30, gravel = 40, clay = 10, asphalt = 10, rock = 50, roadmix = 40, concrete = 10, duff = 10,
        topsoil = 10, moraine = 10, dirt = 10, quartz = 550, quartz_gravel = 550, rusty_ore = 200, blue_ore_2 = 600,
        rusty_ore_2 = 200, space_gravel = 550, blue_ore = 200, blue_ore_3 = 200, ice = 0, snow = 0,
    }
    local HX, Y0, Y1, Z0, Z1 = 1.2, -2.6, -0.30, -0.8, 1.8      -- the box, from the head pulley: half width, down, along
    local TAKE, CALLS = 200, 3              -- grains a tick at most; a call hands back one material
    local sid: number? = nil
    local sidWait, ran, pay, unpaid, told, run, runCash, quiet, payWait, runFor = 0, 0, 0, 0, false, 0, 0, 0, 0, 0
    local function add(name: string, m3: number)
        pay += m3 * (PRICE[name] or 10) * tune.sell_price
        unpaid += m3
    end
    function seller.step(dt: number, host: boolean, pouring: boolean)
        ran = if pouring then 5 else math.max(0, ran - dt)
        local able = host and world ~= nil and world.add_money ~= nil
        if not able then
            if pouring then warnOnce("sellhost", "Selling works only on the host's game: it pours out") end
            return
        end
        if held > 0 then                    -- cut by the script: nothing to pour, paid as it is
            for n, m in lots do add(n, m) end
            pouredM3 += held
            held, lots = 0, {}
        end
        if crusher_rocks == nil or crusher_rocks.grains == nil then
            if pouring then warnOnce("sellmod", "Selling needs the crusher_rocks mod: it pours out") end
        elseif sid == nil then
            sidWait -= dt
            if sidWait <= 0 then
                sidWait = 1
                local p = hull:position()
                local okn, n = pcall(crusher_rocks.name, p.x, p.y, p.z, 0)
                local ok, s = pcall(crusher_rocks.open, "bigdig_sell_planer_" .. tostring(if okn and n then n else 0))
                if ok and s then
                    sid = s
                    note("sell point: crusher_rocks slot", s)
                end
            end
        elseif ran > 0 then
            local x, y, z = conveyorPoint(CONV_L, 0)
            local bx, _, bz = conveyorPoint(CONV_L - 1, 0)
            local fx, fz = x - bx, z - bz
            local l = math.sqrt(fx * fx + fz * fz)
            if l > 0.05 then
                fx, fz = fx / l, fz / l
                for _ = 1, CALLS do
                    local ok, name, _, m3 = pcall(crusher_rocks.grains, sid, x, y - datum, z, 0, 1, 0, fx, 0, fz,
                        -HX, Y0, Z0, HX, Y1, Z1, Y1, -HX, Z0, HX, Z1, Y1, TAKE)
                    if not ok then warnOnce("sellcall", "Sell point: " .. string.sub(tostring(name), 1, 45)) break end
                    if not name or (m3 or 0) <= 0 then break end
                    pouredM3 += m3
                    add(name, m3)
                end
            end
        end
        payWait -= dt
        if unpaid > 0 then quiet = 0 else quiet += dt end
        if unpaid > 0 and payWait <= 0 then
            payWait = 1
            world.add_money(pay)
            seller.total += pay
            run += unpaid
            runCash += pay
            pay, unpaid = 0, 0
        end
        runFor = if run > 0 then runFor + dt else 0
        if run >= 0.05 and (quiet > 3 or runFor > 20) then
            if machine.occupied() then
                machine.toast(string.format("Sold %.1f m3 for $%.0f, $%.0f in all", run, runCash, seller.total))
            end
            note(string.format("sold %.2f m3 for $%.0f, $%.0f in all", run, runCash, seller.total))
            run, runCash, runFor = 0, 0, 0
        end
    end
end
function step(dt)
    drive(dt)
    local transport = machine.lever("transport_mode") >= 0.5
    adjustBelt(dt)
    -- for the dashboard: the belt's speed (0 while the engine is off) and the warning
    local beltShown = if machine.running() and not beltStopped and machine.lever("transport_mode") < 0.5 then beltSpeed() else 0
    local warnOn = tooFast > 0 or (held >= tune.buffer and machine.lever("mill") >= 0.5)
    dashBelt:set(beltShown + (if warnOn then 20 else 0) + (if machine.running() and machine.lever("mill") >= 0.5 then 40 else 0))
    local on = machine.lever("mill") >= 0.5
    local lift = machine.joint("drum_lift")
    local host = loader == nil or loader.is_host == nil or loader.is_host()
    if hasTerrain then calibrate() end
    -- the seat left with the drum down: it stays there (tools/planer_keep_depth.py)
    local seated = machine.occupied()
    level.off = if on then 0 else (level.off or 1) + dt
    if on or transport or seated and math.abs(machine.forward_speed()) > 0.3 then
        level.parked = false
    elseif not level.parked and lift < (if level.target == nil then -0.02 else -0.005) and (level.seen == nil or not (seated and machine.running()) and not level.raising) then
        level.parked, level.told = true, false
        if level.target == nil or grade.err ~= nil then level.target = -lift end
        level.keep = level.target
        log(string.format("drum left down: %.3f m, goes on at %.3f m", -lift, level.target))
    end
    level.seen = true
    if on then level.raising = false elseif seated and machine.running() and level.off >= 0.3 and not level.parked then level.raising = true end   -- up by hand
    if level.parked and seated and not level.told and machine.running() then
        level.told = true
        machine.toast(string.format("Drum still at %.2f m: N cuts on, drive off lifts it", -lift))
    end
    grade.follow(dt, on and not transport)
    local cutTop = if grade.err ~= nil then 0.20 else 0.05      -- v61: on a held grade the drum also shaves humps over the wheels' ground

    if on and not wasOn then
        if not hasTerrain then
            warnOnce("noloader", "No mod loader: the drum mills soft ground only")
        elseif not host then
            warnOnce("guest", "Milling works only on the host's game")
        else
            machine.toast(if grade.err ~= nil then "Cutting to the held grade"
                else string.format("Cutting to %.2f m (Up / Down sets the depth)", cutDepth or tune.cut_depth))
            if not hasBelt then warnOnce("nobelt", "The chisels cut all the ground: it all goes up the belts") end
        end
    end
    if not on and wasOn and machine.occupied() then machine.toast("Cut off: drum up") end
    wasOn = on

    local milling = on and not transport and machine.running() and machine.forward_speed() > 0.01 and lift < cutTop
    wasMilling = milling

    -- v14: the kit belt runs with the engine (out of transport) at the dashboard's speed; the intake takes while cutting
    local cutting = on and not transport and machine.running() and lift < cutTop
    -- v26: cutting more than the belt carries (a loose cut, 1.3 times the solid) says SLOW DOWN
    if cutting and -lift > 0.03 then
        local cutRate = 1.3 * 2 * HALF_CUT * (-lift) * math.max(0, machine.forward_speed())
        if cutRate > takeRate() * tune.belt_fill then tooFast = 1.0 end
    end
    if machine.occupied() and machine.running() then
        local off = machine.lever("hammer_off") >= 0.5
        if level.hammer ~= nil and level.hammer ~= off then machine.toast(if off then "Hammer teeth off" else "Hammer teeth on") end
        level.hammer = off
    end
    pulse(dt, cutting and machine.lever("hammer_off") < 0.5)
    local vy = hull:velocity().y
    bounceMax = math.max(bounceMax, math.abs(vy))
    feedDrum(dt, on and not transport)
    levelLegs(dt, on and not transport)
    -- v33: B stops the conveyor (its own toggle; N is the drum): what rides it waits there until B runs it again
    -- v53: B stops the drum's take at once but runs the belts CLEAR_S more seconds to empty them into the truck (a
    -- stopped, raised conveyor's load slid back off its foot at the nose); B again while clearing stops them now
    local wasClearing = clearWait > 0
    if machine.pressed("conveyor_stop") then
        if clearWait > 0 then clearWait = 0
        elseif beltStopped then beltStopped = false
        else beltStopped = true; clearWait = CLEAR_S end
    end
    if on and not wasOnBelt then beltStopped = false; clearWait = 0 end      -- the drum going down starts the conveyor
    wasOnBelt = on
    if transport and not wasTransport then clearWait = CLEAR_S end          -- into transport: empty the belts first
    wasTransport = transport
    clearWait = math.max(0, clearWait - dt)
    local clearing = clearWait > 0
    if machine.occupied() then
        if beltStopped ~= wasBeltStopped then
            machine.toast(if beltStopped then "Conveyor clearing into the truck (B stops it now)" else "Conveyor running")
        elseif wasClearing and not clearing then
            machine.toast(if beltStopped then "Conveyor stopped (B runs it)" else "Conveyor stopped")
        end
    end
    wasBeltStopped = beltStopped
    local beltRuns = machine.running() and ((not transport and not beltStopped) or clearing)
    local beltShare = if beltRuns then math.clamp(beltSpeed() / 10, 0, 1) else 0
    loadBelt:run(beltShare)
    primaryBelt:run(beltShare)          -- v46: both belts together, the transfer taking all it can while they run
    transferIntake:run(if beltShare > 0 then 1 else 0)
    -- v31: the intake takes no faster than the belt pours (speed x area over its 5000 l/s), or a backlog pours on after
    -- v39: and only while the machine moves forward (and a second after), not the loose pile round a standing drum
    if machine.forward_speed() > 0.03 then movingWait = 1.0 else movingWait = math.max(0, movingWait - dt) end
    intakePaused = cutting and movingWait <= 0
    drumIntake:run(if cutting and not intakePaused and not beltStopped then math.clamp(takeRate() / 5.0, 0, 1) else 0)
    if cutting then
        contactWait -= dt
        if contactWait <= 0 then
            contactWait = 0.25
            teethWatch()
        end
    end

    if hasTerrain and host then
        if cutting and held < tune.buffer then sample() end
        if qHead <= qTail then mill() end
        if hasBelt then
            openSlot(dt)
            -- the turning, lowered drum takes up loose material too, standing or driving
            -- v50: no loose pickup by the code mod: the kit's drum intake takes the loose material
            if slot ~= nil then belt(dt, not transport and not beltStopped) end
        end

    end

    seller.step(dt, host, beltShare > 0)
    showWait -= dt
    tooFast = math.max(0, tooFast - dt)
    -- the status slip only while someone is in the seat (it lapses on its own half a second after they get out)
    if showWait <= 0 and loader ~= nil and loader.show ~= nil and machine.occupied() then
        showWait = 0.25
        local state
        if transport then
            state = "TRANSPORT (Y for work)"
        elseif tooFast > 0 and on then
            state = "SLOW DOWN: the conveyor can't keep up (low range)"
        elseif not on then
            state = if level.parked then "Drum left down in the cut (N cuts on)" else "Cut off, drum up (N cuts)"
        elseif not hasTerrain then
            state = "Milling needs the mod loader"
        elseif held >= tune.buffer then
            state = if full then "CONVEYOR FULL: clear the pile" else "Conveyor catching up..."
        elseif lift >= cutTop then
            state = if grade.err ~= nil then "Ground here is under the held grade" else "Drum going down to the cut depth"
        elseif intakePaused then
            state = "Stopped: drum intake paused till you drive on"
        elseif milling then
            state = if speedCap then string.format("MILLING, speed held to %.0f m/min (belt_fill)", (speedCap :: number) * 60) else "MILLING"
        else
            state = "Milling on: drive forward"
        end
        if steerMode > 1 then state ..= if steerMode == 2 then " | front steer" elseif steerMode == 3 then " | rear steer" else " | CRAB steer" end
        local depth = if grade.err ~= nil then string.format("%s %.2f m, drum %s", if lockOn then "level locked at" else "grade held at", grade.y,
                if math.abs(grade.smooth) < 0.005 then "on it" else string.format("%.0f cm %s", 100 * math.abs(grade.smooth), if grade.smooth < 0 then "high" else "low"))
            else string.format("cut %.2f m (Up/Down), drum %.2f m %s the wheels", cutDepth or 0, math.abs(lift), if lift <= 0 then "below" else "above")
        local out = if beltStopped then "conveyor STOPPED (B)" elseif hasBelt then (if slot ~= nil then string.format("belt %.1f m/s, Home/End", beltSpeed()) else "belt starting") else string.format("SELLING, $%.0f so far", seller.total)
        pcall(loader.show, "bigdig_planer", string.format("%s | %s | conveyor %+.0f deg, %.0f deg up (%s) | %.1f m3 milled, %.1f m3 out",
            state, depth, machine.joint("conv_swing"), CONV_P0 + machine.joint("conv_raise"), out, milledM3, pouredM3), 0.5)
    end

    logWait -= dt
    if logWait <= 0 then
        logWait = 5
        if milling or held > 0.05 or on then
            log(string.format("milling: drum %.2f m down, speed %.2f m/s, %d cells (%d concrete), %.2f m3 milled, held %.2f, out %.2f, queue %d, belt %s at %.1f m/s, took %.2f m3/s, waiting %d, lots %s",
                -machine.joint("drum_lift"), machine.forward_speed(), cells, concreteCells, milledM3, held, pouredM3, qTail - qHead + 1, tostring(slot), beltSpeed(), takenM3 / 5, lastWaiting, lotsText()))
        end
        if grade.err ~= nil then
            log(string.format("grade: %s %.3f, drum to rise %.3f m, lean %.2f deg off, drum at %.3f, %s", if lockOn then "level" else "hold", grade.y,
                grade.err :: number, grade.lean :: number, lift, if on then "cutting" else "drum up"))
        end
        if on then
            log(string.format("level: %s, rear legs %.3f m, tilt %.3f, front legs %.3f m, tilt %.3f | pitch %.2f held to %.2f, lean %.2f deg%s", level.state,
                level.rear, level.tilt, level.ahead, level.front, pitchF or 0, level.pitch or 0, rollF or 0, if grade.lean then string.format(", %.2f off", grade.lean :: number) else ""))
            log(string.format("hammer: bars travel A %.0f mm, B %.0f mm | feed %s, target %.2f m, peak ram load %.0f%%, peak nose %.2f deg",
                1000 * math.max(0, spanA[2] - spanA[1]), 1000 * math.max(0, spanB[2] - spanB[1]), feedState, cutDepth or 0,
                100 * feedPeakLoad, feedPeakNose))
        end
        if math.abs(machine.forward_speed()) > 0.05 or milling then
            local w, z = {}, {}
            for i, n in { "fl", "fr", "rl", "rr" } do
                w[i] = string.format("%.0f", machine.signal("track_" .. n .. ".load") / 9810)
                z[i] = string.format("%.2f", machine.signal("lift_" .. n .. ".travel"))
            end
            log(string.format("tracks: load t %s, legs %s, belt %.2f and ground %.2f m/s, pedal %.2f, steer mode %d", table.concat(w, " "), table.concat(z, " "),
                machine.signal("track_rl.speed"), machine.forward_speed(), machine.value("pedal"):get(), steerMode))
            log(string.format("bounce: hull up/down speed peak %.2f m/s, hammer %s", bounceMax,
                if machine.lever("hammer_off") >= 0.5 then "off (H)" else "on"))
        end
        bounceMax = 0
        spanA, spanB = { 1, -1 }, { 1, -1 }
        feedPeakLoad, feedPeakNose = 0, 0
        takenM3 = 0
        for name, t in teethSeen do
            log(string.format("teeth on %s: %d contacts, %d gave way, least cap %s N%s", name, t.n, t.yielded,
                if t.cap == nil then "-" else string.format("%.0f", t.cap), if teethCut[name] then " (chisels trusted)" else ""))
        end
        teethSeen = {}
    end
end
