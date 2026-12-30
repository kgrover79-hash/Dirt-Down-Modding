
local DRUM_B = -1.300
local DRUM_Z = -0.150
local HALF_CUT = 1.900
local PIVOT = { 0.000, -0.100, 4.350 }
local CONV_L = 8.600
local CONV_P0 = 30.0
local BEND_S, BEND_R, BEND_DEG = 3.850, 4.000, 16.00
local CHUTE_FROM = { -0.550, 1.400 }
local CHUTE_TO = { -0.750, 0.700 }
local BELT_AREA = 0.30
local FRONT_X, REAR_X = 1.850, 1.500
local LEG_UP, LEG_DOWN = 0.25, 0.60
local FRONT_LOCK, REAR_LOCK = 35, 30
local steerMode = 1

local CELL = 0.25
local ONE_CELL = 0.13
local DONE_CAP = 3000
local QUEUE_CAP = 160
local tooFast = 0

local hull = machine.body("hull")
local drumRam = machine.ram("drum_ram")
local dashBelt = machine.value("dash_belt")
local hasTerrain = terrain ~= nil and terrain.dig ~= nil and terrain.fill ~= nil and terrain.height ~= nil
local hasBelt = false
local loadBelt = machine.belt("load")
local primaryBelt = machine.belt("primary")       -- v46: the primary conveyor, from the drum to the discharge belt
local wasBeltStopped = false
local movingWait = 0
local intakePaused = false
local beltStopped = false
local wasOnBelt = false
local clearWait = 0
local CLEAR_S = 8.0
local wasTransport = false
local drumIntake = machine.intake("drum")
local transferIntake = machine.intake("transfer")  -- v46: the primary's head onto the discharge belt
local drumBody = machine.body("drum_unit")
local banks = { machine.body("bank_a"), machine.body("bank_b") }
local strikers = { machine.ram("striker_a"), machine.ram("striker_b") }
local toothBodies = { drumBody, banks[1], banks[2] }
local spanA, spanB = { 1, -1 }, { 1, -1 }
local HARD = { asphalt = true, concrete = true, rock = true, quartz = true, ice = true }
local LEAVE = 0.03
local BANDS = {
    { dz = 0.55, leave = LEAVE, hardOnly = true },
    { dz = 0.25, leave = 0, hardOnly = true },
    { dz = 0.0, leave = 0, hardOnly = true },
    { dz = -0.45, leave = 0, hardOnly = true },
}
local TRUST_YIELDS = 20
local teethSeen = {}
local teethCut = { asphalt = true, concrete = true, rock = true, quartz = true, ice = true }
local teethYields = {}
local contactWait = 0
local diagLeft = 6
local datumLogged = false

local done, old, doneCount = {}, {}, 0
local queue, qHead, qTail = {}, 1, 0
local held = 0
local lastMilledId: number? = nil
local gravelId: number? = nil
local milledM3, pouredM3 = 0, 0
local cells, concreteCells = 0, 0
local slot: number? = nil
local slotWait = 0
local dropWait = 0
local wasMilling, wasOn = false, false
local lockOn, lockY = false, 0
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

local function conveyorAxes()
    local s = math.rad(machine.joint("conv_swing"))
    local p = math.rad(CONV_P0 + machine.joint("conv_raise"))
    local dx, dy, dz = math.sin(s) * math.cos(p), math.sin(p), math.cos(s) * math.cos(p)
    local ux, uy, uz = -math.sin(s) * math.sin(p), math.cos(p), -math.cos(s) * math.sin(p)
    return dx, dy, dz, ux, uy, uz
end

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

local function sample()
    local step = 0.2
    local n = math.ceil((2 * HALF_CUT - 0.1) / step)
    local ly = drumY()
    local _, midY, _ = toWorld(0, ly, DRUM_Z)
    for b, band in BANDS do
        for i = 0, n do
            local lx = -HALF_CUT + 0.05 + (2 * HALF_CUT - 0.1) * i / n
            local x, _, z = toWorld(lx, ly, DRUM_Z + band.dz)
            local y = midY + band.leave
            local ix, iz = math.floor(x / CELL), math.floor(z / CELL)
            local key = (ix * 1000003 + iz) * 4 + b
            local prev = done[key] or old[key]
            if prev == nil or y < prev - 0.01 then
                if qTail - qHead + 1 >= QUEUE_CAP then
                    tooFast = 1.0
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

local CRUSHED = { concrete = "gravel", asphalt = "gravel", rock = "gravel", quartz = "quartz_gravel" }
local lots: { [string]: number } = {}
local beltIds: { [string]: number | boolean } = {}

local function outName(name: string?): string
    if name == nil then return "gravel" end
    if tune.crush >= 0.5 and CRUSHED[name] then return CRUSHED[name] end
    return name
end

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

local BELT_MIN, BELT_MAX, BELT_RATE = 0.5, 10.0, 2.0
local takenM3 = 0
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

local pitchF: number? = nil
local feedState = "driver"
local feedPeakLoad, feedPeakNose = 0, 0
local bounceMax = 0
local cutDepth: number? = nil
local feedDrum
local rollF: number? = nil
local level = { raise = 0, height = nil :: number?, rear = 0, tilt = 0, front = 0, ahead = 0, nose = 0, slope = nil :: number?, run = 0, lastY = nil :: number?, full = false, pitch = nil :: number?, lean = nil :: number?, state = "home" }
do
local LIFT_SLOW, LIFT_STOP, LIFT_RAISE = 0.3, 0.6, 1.2
local pitchBase: number? = nil
local depthShowWait = 0
local DEPTH_MAX, DEPTH_RATE = 0.35, 0.05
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
    local _, y, _ = toWorld(0, drumY(), DRUM_Z)
    y -= datum
    if lever and not lockOn then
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
        if grade.err ~= nil and cutMode then cutDepth = math.clamp(-lift, 0, DEPTH_MAX) end
        grade.err, grade.lean = nil, nil
        grade.smooth, grade.deep, grade.steep = 0, 0, 0
    end
    grade.lamp:set(if grade.err ~= nil then 1 else 0)
    if grade.err == nil then return end
    grade.smooth += ((grade.err :: number) - grade.smooth) * math.min(1, dt / 0.05)
    grade.short = -DEPTH_MAX - (lift + grade.smooth)
    grade.deep = if cutMode and grade.short > 0.01 then grade.deep + dt else 0
    if grade.deep > 1 then
        grade.warn("deep", string.format("Grade is %.2f m under the drum's reach: take another pass", grade.short))
    end
    grade.steep = if cutMode and level.full and math.abs(grade.lean :: number) > 0.5 then grade.steep + dt else 0
    if grade.steep > 2 then
        grade.warn("steep", string.format("Can't lean to the side slope: %.1f degrees off", math.abs(grade.lean :: number)))
    end
end
local DRUM_RATE = 0.20
local GROUND_LIFT = 0.02
local FEED_SHARE, FEED_SHARE_DEEP = 0.25, 0.15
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
    if not cutMode then
        feedState = "up"
        drumRam:ask(math.clamp((0.30 - lift) / 0.02, 0, 1))
        return
    end
    local load = machine.joint_load("drum_lift")
    feedPeakLoad = math.max(feedPeakLoad, load)
    feedPeakNose = math.max(feedPeakNose, nose)
    local err = -(cutDepth :: number) - lift
    local band = 0.02
    if grade.err ~= nil then
        err = math.clamp(lift + grade.smooth, -DEPTH_MAX, 0.30) - lift
        band = 0.03
    end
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

local function takeRate(): number
    return math.min(beltSpeed() * BELT_AREA, tune.intake_max)
end

local levelLegs
do
local legs = { machine.value("leg_fl"), machine.value("leg_fr"), machine.value("leg_rl"), machine.value("leg_rr") }
local PITCH_GAIN, PITCH_BAND, PITCH_MOST = 0.12, 0.05, 0.20
local noseF: number? = nil
local LEAN_GAIN, LEAN_BAND, LEAN_MOST = 0.078, 0.05, 0.15
local SHARE_GAIN, SHARE_BAND = 0.16, 0.04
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
    if not known then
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
    elseif not cutMode then
        level.pitch, level.lean = nil, nil
        level.nose, level.tilt = home(level.nose, HOME * dt), home(level.tilt, HOME * dt)
        level.state = if level.nose == 0 and level.tilt == 0 then "home" else "going home"
    else
        local pitch = noseF :: number
        if level.pitch == nil then level.pitch = pitch end
        followSlope(dt)
        local nose = pitch - (level.pitch :: number)
        if math.abs(nose) > PITCH_BAND then
            level.nose -= math.clamp(nose * PITCH_GAIN, -PITCH_MOST, PITCH_MOST) * dt
        end
        if level.lean == nil then level.lean = rollF end
        local err = (rollF :: number) - (level.lean :: number)
        if grade.lean ~= nil then
            leanF += ((grade.lean :: number) - leanF) * (if grade.engaged then math.min(1, dt / 0.1) else 1)
            err, level.lean = leanF, nil
        else
            leanF = 0
        end
        local most = (LEG_UP + LEG_DOWN) / 2 - 0.005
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
    local rearTop, rearLow = LEG_UP - math.abs(level.tilt), math.abs(level.tilt) - LEG_DOWN
    local frontTop, frontLow = LEG_UP - math.abs(level.front), math.abs(level.front) - LEG_DOWN
    level.ahead = math.min(0, frontTop)
    level.rear = math.clamp(level.ahead + level.nose, rearLow, rearTop)
    level.ahead = math.clamp(level.rear - level.nose, frontLow, frontTop)
    level.nose = level.rear - level.ahead
    local height = -(0.525 * level.rear + 0.475 * level.ahead)
    level.raise = if level.height == nil then 0 else (height - (level.height :: number)) / math.max(dt, 0.001)
    level.height = height
    local at = { level.ahead + level.front, level.ahead - level.front, level.rear + level.tilt, level.rear - level.tilt }
    for i, v in legs do v:set(at[i] / (if at[i] > 0 then LEG_UP else LEG_DOWN)) end
end
end

local speedCap: number? = nil
local drive
do
local pedal = machine.value("pedal")
local RANGE_SPEEDS = { 0.22, 0.66, 2.2, 10.0 }
local RANGE_NAMES = { "1: 13 m/min, milling", "2: 40 m/min", "3: 8 km/h", "4: 36 km/h, transport" }
local hold, revs = machine.value("hold_brake"), machine.value("revs")
local FULL_SPEED = 0.9
local SPEED_UP, SLOW_DOWN = 1.5, 2.5
local BACK_MOST = 0.35
local led = 0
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
    speedCap = nil
    local depth = -machine.joint("drum_lift")
    if machine.lever("mill") >= 0.5 and machine.lever("transport_mode") < 0.5 and depth > 0.03 then
        local cap = math.max(0.03, takeRate() * tune.belt_fill / (1.3 * 2 * HALF_CUT * depth))
        if want > cap then
            want = cap
            speedCap = cap
        end
        capWait -= dt
        if math.abs(cap - capLogged) > 0.05 and capWait <= 0 then
            capLogged, capWait = cap, 20
            log(string.format("cut speed held to %.0f m/min: %.2f m deep, belt %.1f m/s, belt_fill %.2f", cap * 60, depth, beltSpeed(), tune.belt_fill))
        end
    end
    push(want, v, dt)
end
end

function step(dt)
    drive(dt)
    local transport = machine.lever("transport_mode") >= 0.5
    adjustBelt(dt)
    local beltShown = if machine.running() and not beltStopped and machine.lever("transport_mode") < 0.5 then beltSpeed() else 0
    local warnOn = tooFast > 0 or (held >= tune.buffer and machine.lever("mill") >= 0.5)
    dashBelt:set(beltShown + (if warnOn then 20 else 0) + (if machine.running() and machine.lever("mill") >= 0.5 then 40 else 0))
    local on = machine.lever("mill") >= 0.5
    local lift = machine.joint("drum_lift")
    local host = loader == nil or loader.is_host == nil or loader.is_host()
    if hasTerrain then calibrate() end
    grade.follow(dt, on and not transport)
    local cutTop = if grade.err ~= nil then 0.20 else 0.05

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

    local cutting = on and not transport and machine.running() and lift < cutTop
    if cutting and -lift > 0.03 then
        local cutRate = 1.3 * 2 * HALF_CUT * (-lift) * math.max(0, machine.forward_speed())
        if cutRate > takeRate() * tune.belt_fill then tooFast = 1.0 end
    end
    pulse(dt, cutting and machine.lever("hammer_off") < 0.5)
    local vy = hull:velocity().y
    bounceMax = math.max(bounceMax, math.abs(vy))
    feedDrum(dt, on and not transport)
    levelLegs(dt, on and not transport)
    local wasClearing = clearWait > 0
    if machine.pressed("conveyor_stop") then
        if clearWait > 0 then clearWait = 0
        elseif beltStopped then beltStopped = false
        else beltStopped = true; clearWait = CLEAR_S end
    end
    if on and not wasOnBelt then beltStopped = false; clearWait = 0 end
    wasOnBelt = on
    if transport and not wasTransport then clearWait = CLEAR_S end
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
    primaryBelt:run(beltShare)
    transferIntake:run(if beltShare > 0 then 1 else 0)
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
            if slot ~= nil then belt(dt, not transport and not beltStopped) end
        end
        if not hasBelt then heap(dt) end
    end

    showWait -= dt
    tooFast = math.max(0, tooFast - dt)
    if showWait <= 0 and loader ~= nil and loader.show ~= nil and machine.occupied() then
        showWait = 0.25
        local state
        if transport then
            state = "TRANSPORT (Y for work)"
        elseif tooFast > 0 and on then
            state = "SLOW DOWN: the conveyor can't keep up (low range)"
        elseif not on then
            state = "Cut off, drum up (N cuts)"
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
        local out = if beltStopped then "conveyor STOPPED (B)" elseif hasBelt then (if slot ~= nil then string.format("belt %.1f m/s, Home/End", beltSpeed()) else "belt starting") else "heap"
        pcall(rgc_diagnostics and rgc_diagnostics.note or loader.show, "bigdig_planer", string.format("%s | %s | conveyor %+.0f deg, %.0f deg up (%s) | %.1f m3 milled, %.1f m3 out",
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

function rgc_shared()
    local wait, mine, ask, quiet, last, tell = 0, false, 0, 0, 0, 0
    local seen: any = {}
    local function try(f, ...): (any, any)
        local ok, a, b = pcall(f, ...)
        if ok then return a, b end
        return nil, nil
    end
    local function num(n: string): number
        return tonumber((try(function() return (machine :: any)[n]() end))) or 0
    end
    local asks = 0
    function rgc_held(dt, b, held, svc, fuel, read): (any, any)
        local w: any, r: any = world, rgc_diagnostics
        if loader == nil or w == nil or w.nearest == nil then return held, svc end
        local taken = machine.occupied()
        wait -= dt
        if wait <= 0 then
            wait = 0.25
            local c = try(loader.controlled)
            mine = false
            if taken and type(c) == "string" then
                local t, d = try(w.nearest, b:position(), c)
                mine = t ~= nil and d ~= nil and d <= 10 and t.name == c
            end
            for _, part in { "rgc_fuel_truck", "asp_rgc_fuel" } do
                local t, d = try(w.nearest, b:position(), part)
                local name = if t ~= nil and d ~= nil and d <= 18 then t.name else nil
                local said = if name ~= nil and store ~= nil then tostring((try(store.get, "rgc_fuel", "ask/" .. name))) else ""
                local was = seen[part]
                seen[part] = if name ~= nil then { name, said } else nil
                if name ~= nil and was ~= nil and was[1] == name and was[2] ~= said then
                    local kind, who = string.match(said, "|([fs])|(.+)$")
                    if who ~= nil then
                        local t2, d2 = try(w.nearest, b:position(), who)
                        if t2 ~= nil and t2.name == who and d2 <= 10 then
                            if kind == "f" then ask, quiet = 300, 0 else asks = (tune.service_s or 8) + 5 end
                        end
                    end
                end
            end
        end
        quiet = if fuel > last + 0.0001 then 0 else quiet + dt
        if ask > 0 then
            ask -= dt
            if quiet > 4 then ask = 0 end
        end
        if asks > 0 and quiet > 0.2 then asks -= dt end
        if math.abs(machine.speed()) > 0.5 then ask, asks = 0, 0 end
        last = fuel
        if mine then
            if not held and (try(loader.key_held, "rgc_diagnostics", "fuel key") == true or r ~= nil and r.held ~= nil and try(r.held) == true) then held = true end
            if not svc and (try(loader.key_held, "rgc_diagnostics", "service key") == true or r ~= nil and r.held_service ~= nil and try(r.held_service) == true) then svc = true end
            tell -= dt
            if tell <= 0 and read ~= nil and r ~= nil and r.machine ~= nil then
                tell = 0.1
                local f = read()
                pcall(r.machine, string.format("%s|%s|%d|%.1f|%.0f|%.2f|%.0f|%.1f|%d|%d|%.1f|%.1f|%.1f|%.0f|%.0f|%d|%.3f|%.0f|%.3f", f[1], f[2], f[3], fuel, tune.tank_l,
                    f[4], f[7], f[5], f[6] % 10, if f[6] >= 10 then 1 else 0, f[8], f[9], f[10], f[11], f[12], if machine.running() then 1 else 0, num("load"), num("rpm"), num("pump_load")))
            end
        end
        return held or ask > 0, svc or asks > 0
    end
    local kt, kn, kf, ku = 0.4, nil, nil, nil
    function rgc_back(dt, b, f, u): (any, any)
        kt -= dt
        if kt > 0 or world == nil or store == nil or store.get == nil then return nil, nil end
        kt = if f == nil or kn == nil then 0.2 else 2
        if kn == nil then
            local t, d = try((world :: any).nearest, b:position())
            if t == nil or d == nil or d > 6 or string.find(t.name, "walker", 1, true) then return nil, nil end
            kn = t.name
        end
        if f == nil then
            local x, y = string.match(tostring((try(store.get, "rgc_fuel", "back/" .. kn))), "^(%S+) (%S+)$")
            return tonumber(x), tonumber(y)
        end
        if u ~= 0 and (kf == nil or math.abs(f - kf) >= 0.1 or u ~= ku) then
            kf, ku = f, u
            pcall(store.set, "rgc_fuel", "back/" .. kn, string.format("%.1f %.3f", f, u))
        end
        return nil, nil
    end
    function rgc_read()
        local v = machine.value("upkeep"):get()
        local size = math.abs(v)
        local a = math.floor(size / 10 + 0.0005)
        local at, rest = if v < 0 then a + 100 else a, size - a * 10 - 0.25
        local h, w, k = (at % 50) / 49 * tune.service_h * 2, math.clamp(rest / 0.09, 0, 100), at // 50 + (if rest >= 9.1 then 10 else 0)
        return { "Cold Planer", "Drum teeth", if true then 1 else 0, h, w, k, tune.service_h, tune.idle_lph, tune.full_lph, tune.burn_x, tune.service_price, tune.parts_price }
    end
end
rgc_shared()

function rgcFuelSystem()
    local UNIT = 1
    local tankRaw = machine.value("fuel_l")
    local tankValue = {}
    function tankValue.get(_self: any): number return tankRaw:get() * UNIT end
    function tankValue.set(_self: any, litres: number) tankRaw:set(litres / UNIT) end
    local function work(): number
        local v = math.abs(machine.forward_speed())
        local cut = if machine.value("dash_belt"):get() > 35 then 0.15 + 3 * math.max(0, -machine.joint("drum_lift")) * math.min(v, 1) * 3.8 else 0
        return math.clamp(math.max(machine.pump_load(), cut + math.abs(machine.value("pedal"):get()) * v / 0.9), 0, 1)
    end
    local pedal = machine.value("pedal")
    local LABEL, TANK_CONTROL = "Big Dig Cold Planer", "refuel"
    local TRUCKS = true
    local body = machine.body("hull")
    local value, lock = tankValue, machine.value("fuel_lock")
    local rams = {}
    for _, n in { "drum_ram", "conv_swing_ram", "conv_raise_ram" } do table.insert(rams, machine.ram(n)) end
    local locked = false
    local l: number? = nil
    local wait, near, filling_was, held_was = 0, false, false, false
    local stalled, warned, can_s, can_done, log_wait = false, 100, 0, false, 0
    local native = loader ~= nil and loader.fuel_stall ~= nil

    local function log(text: string)
        if loader ~= nil and loader.log ~= nil then pcall(loader.log, "fuel " .. LABEL .. ": " .. text) end
    end

    local start_before = start
    function start(how)
        if start_before ~= nil then start_before(how) end
        if how ~= "load" and how ~= "taken" then
            l = tune.tank_l
            rgc_stood = if how == "stood" then 3 else nil
            value:set(l :: number)
        end
    end

    local function at_pumps(dt: number): boolean
        if world == nil or world.nearest == nil then return true end
        wait -= dt
        if wait > 0 then return near end
        wait = 0.5
        local pos = body:position()
        local function within(part: string, m: number): (boolean, boolean, string?)
            local ok, t, d = pcall(world.nearest, pos, part)
            if not ok or t == nil or type(d) ~= "number" then return false, false, nil end
            return true, d <= m, if type(t) == "table" then t.name else nil
        end
        near = false
        if TRUCKS then
            local _, beside, name = within("rgc_fuel_truck", 12)
            if beside then
                local ok, has = pcall(function() return store.get("rgc_fuel", "truck/" .. tostring(name) .. "/l") end)
                local has_l = if ok then tonumber(has) else nil
                near = has_l == nil or has_l > 5
            end
        end
        if not near then
            local any, beside = within("asp_rgc_fuel", 16)
            near = beside
        end
        return near
    end

    local function refuel_held(engine: boolean): boolean
        if not machine.occupied() then return false end
        if engine then return machine.lever(TANK_CONTROL) > 0.5 end
        if not native or loader.fuel_key == nil or loader.player_pos == nil then return false end
        local okp, me = pcall(loader.player_pos)
        local p = body:position()
        if not okp or me == nil or (me.x - p.x) ^ 2 + (me.y - p.y) ^ 2 + (me.z - p.z) ^ 2 > 144 then return false end
        local ok, down = pcall(loader.fuel_key)
        return ok and down == true
    end

    local PART = "Drum teeth"
    local up = machine.value("upkeep")
    local hours: number? = nil
    local wear, extra, shold, swait, splace, hsaid, wsaid, sat, offered = 0, 0, 0, 0, "", 0, 0, false, ""
    local function note(text: string, grade: number)
        if not machine.occupied() then return end
        if loader ~= nil and loader.rgc_note ~= nil then pcall(loader.rgc_note, text, grade, 7, "RGC SERVICE") else machine.toast(string.sub(text, 1, 60)) end
    end
    local pm, heat, hot, speed_was = 0, 60, false, 0
    local POWER = true
    local broken, drag, roll = false, 0, 0
    local PM = { [0] = "PM1", "PM2", "PM1", "PM4" }
    local PM_X = { [0] = 1, 1.6, 1, 2.5 }
    local function health(dt: number, engine: boolean, h: number, w: number, due: number): number
        local old = math.clamp((h - due) / due, 0, 1)
        local want = if engine then 82 + (14 + 24 * old) * work() else 20
        heat += (want - heat) * math.min(1, dt / (if engine then 60 else 100))
        if engine and not hot and heat >= 112 then
            hot = true
            note("COOLANT 112 C: engine protection. Service it, fluids are worn out", 2)
        end
        if hot then
            local can = loader ~= nil and loader.fuel_stall ~= nil and tune.heat_stop >= 0.5
            if can and heat >= 95 then pcall(loader.fuel_stall, true) end
            if heat < 95 then
                hot = false
                if can then pcall(loader.fuel_stall, false) end
                note("Engine cooled down. Start it and take it for service", 1)
            end
        end
        local v = math.abs(machine.speed())
        local lost = speed_was - v
        speed_was = if lost > 3 then v else math.max(v, speed_was - 15 * dt)
        if lost > 3 and lost < 40 then
            w = math.min(100, w + lost * tune.crash_wear)
            note(string.format("Hard hit: %.0f%% more wear", lost * tune.crash_wear), 1)
        end
        if broken then
            w = 100
        elseif engine and tune.breakdowns >= 0.5 then
            roll += dt / tune.hour_s
            if roll >= 0.25 then
                roll = 0
                local risk = tune.break_per_h * 0.25 * (old + math.clamp((w - 80) / 20, 0, 1))
                local s = math.sin(h * 12.9898 + heat * 78.233 + body:position().x * 3.7 + w * 0.731) * 43758.5453
                if s - math.floor(s) < risk then
                    broken, w = true, 100
                    note(if POWER and pm % 2 == 1 then "TURBO FAILED: it can only crawl. Bring a fuel or service truck" else "HYDRAULIC HOSE BLOWN: bring a fuel or service truck beside it", 2)
                end
            end
        end
        drag = if broken and POWER and pm % 2 == 1 then math.clamp((v - 1.2) / 1.5, 0, 0.6) else 0
        return w
    end
    local function service_place(): string
        if world == nil or world.nearest == nil then return "workshop" end
        local pos = body:position()
        local function by(part: string, m: number): (boolean, boolean)
            local ok, t, d = pcall(world.nearest, pos, part)
            local any = ok and t ~= nil and type(d) == "number"
            return any, any and d <= m
        end
        local shop, at_shop = by("asp_rgc_workshop", tune.workshop_m)
        if at_shop then return "workshop" end
        if not shop then
            local _, station = by("forward_station", 20)
            if station then return "workshop" end
        end
        for _, t in { "rgc_fuel_truck", "service_truck" } do
            local _, beside = by(t, 12)
            if beside then return "truck" end
        end
        return ""
    end
    local function upkeep(dt: number, engine: boolean, held: boolean, still: boolean, filling: boolean)
        local due = tune.service_h
        local fresh = hours == nil
        if fresh then
            local v = up:get()
            local size = math.abs(v)
            local a = math.floor(size / 10 + 0.0005)
            local index = if v < 0 then a + 100 else a
            pm = math.floor(index / 50)
            hours, wear = (index % 50) / 49 * due * 2, math.clamp((size - a * 10 - 0.25) / 0.09, 0, 100)
            broken = size - a * 10 > 9.4
        end
        local h, w = hours :: number, wear
        extra = 0
        if engine then
            local hrs = dt / tune.hour_s
            h = math.min(h + hrs, due * 2)
            w = math.min(w + 100 * hrs * (0.25 + 0.75 * math.clamp(work(), 0, 1)) / tune.wear_h, 100)
            if h > due then extra += tune.idle_lph * tune.overdue_x * math.min(1, (h - due) / (due * 0.5) + 0.5) end
            if w > 75 then extra += tune.idle_lph * tune.worn_x * (w - 75) / 25 end
        end
        w = health(dt, engine, h, w, due)
        local hs = if h >= due then 2 elseif h >= due * 0.9 then 1 else 0
        local ws = if w >= 99.9 then 2 elseif w >= 80 then 1 else 0
        if fresh then hsaid, wsaid = hs, ws end
        if hs > hsaid then
            note(if hs == 2 then "Service OVERDUE: burning extra fuel. Go to a fuel or service truck" else string.format("Service due in %.0f h", due - h), hs)
        end
        if ws > wsaid then
            note(if ws == 2 then PART .. " worn out: burning extra fuel. Go to a fuel or service truck" else string.format("%s %.0f%% worn", PART, w), ws)
        end
        hsaid, wsaid = hs, ws

        swait -= dt
        if swait <= 0 then
            swait = 0.5
            splace = service_place()
        end
        local want_h = splace ~= "" and h >= due * tune.service_min
        local want_w = splace ~= "" and w >= tune.parts_min
        local seated = machine.occupied()
        if seated and not sat then
            note(string.format("%s  |  %s %.0f%% worn", if h >= due then "Service OVERDUE" else string.format("Service in %.0f h", due - h), PART, w), math.max(hs, ws))
        end
        sat = seated
        local offer = if want_h and want_w then "both" elseif want_h then "service" elseif want_w then "parts" else ""
        if offer ~= offered and offer ~= "" and still and seated then
            local cost = (if want_h then math.floor(tune.service_price * PM_X[pm] + 0.5) else 0) + (if want_w then math.floor(tune.parts_price * w / 100 + 0.5) else 0)
            note(string.format("%shold F6: %s, $%d", "Stop and ", if broken then "repair it" elseif offer == "both" then PM[pm] .. " service and new " .. string.lower(PART) elseif offer == "parts" then "new " .. string.lower(PART) else PM[pm] .. " service", cost), 1)
            offered = offer
        elseif offer == "" then
            offered = ""
        end
        if offer ~= "" and still and held and not filling then
            if shold == 0 then note(string.format("Servicing... keep holding F6 (%.0f s)", tune.service_s), 0) end
            shold += dt
            if shold >= tune.service_s then
                shold = 0
                log(string.format("serviced at %.1f h, %s %.0f%% worn (%s)", h, PART, w, offer))
                if want_h then h, hsaid, pm = 0, 0, (pm + 1) % 4 end
                if want_w then w, wsaid, broken = 0, 0, false end
                note(if want_w then "Done: new " .. string.lower(PART) .. " fitted" else "Service done", 0)
            end
        else
            shold = 0
        end
        hours, wear = h, w
        local index = math.floor(h / (due * 2) * 49 + 0.5) + pm * 50
        local rest = if broken then 9.65 else 0.25 + w * 0.09
        up:set(if index < 100 then index * 10 + rest else -((index - 100) * 10 + rest))
    end
    local before = step
    function step(dt)
        before(dt)
        local back = rgc_stood ~= nil
        if back then
            rgc_stood -= dt
            local f, u = rgc_back(dt, body)
            if f ~= nil then
                l, hours, rgc_stood = math.clamp(f, tune.tank_l * 0.05, tune.tank_l), nil, nil
                up:set(u)
            elseif rgc_stood <= 0 then
                l, rgc_stood = tune.tank_l * 0.1, nil
            end
        elseif l ~= nil then
            rgc_back(dt, body, l, up:get())
        end
        if l == nil then
            local kept = value:get()
            l = if kept < 0.25 then tune.tank_l elseif kept <= 0.51 then 0 else kept
        end
        local fuel, tank = l :: number, tune.tank_l
        local engine = machine.running()
        if engine and fuel > 0 then
            fuel = math.max(0, fuel - (tune.idle_lph + (tune.full_lph - tune.idle_lph) * work() + extra) * tune.burn_x * dt / 3600)
        end

        local held, svc_held = rgc_held(dt, body, refuel_held(engine), machine.occupied() and machine.lever("rgc_service") > 0.5, fuel, rgc_read)
        local pumps = at_pumps(dt)
        local still = math.abs(machine.speed()) < 0.5
        if held and not held_was and machine.occupied() then
            if fuel >= tank - 1 then machine.toast("Tank full")
            elseif not still then machine.toast("Stop to refuel")
            elseif not pumps and not stalled then machine.toast("Drive to the RGC fuel tanks or pumps to refuel") end
        end
        held_was = held
        local filling = held and pumps and still and fuel < (if filling_was then tank else tank - 1)
        if filling then
            fuel = math.min(tank, fuel + tune.refuel_lps * dt)
            if fuel >= tank then machine.toast("Tank full") end
        end
        if filling_was and not filling or filling and fuel >= tank then log(string.format("refuelled to %.1f L", fuel)) end
        filling_was = filling and fuel < tank

        if stalled and held and not pumps and not can_done then
            can_s += dt
            if can_s >= 5 then
                fuel = math.min(tank, fuel + tune.can_l)
                can_done = true
                machine.toast(string.format("Jerry can: +%d L. Let go to start", tune.can_l))
            end
        elseif not held then
            can_s, can_done = 0, false
        end

        if fuel <= 0 then
            if native then
                local ok, done = pcall(loader.fuel_stall, true)
                if ok and done == true and not stalled then
                    stalled = true
                    log("empty: engine stalled")
                end
            end
            for _, r in rams do r:ask(0, 1) end
            locked = true
        else
            if stalled then
                if engine then stalled = false elseif not held then pcall(loader.fuel_stall, false) end
            end
            if not held or engine and not filling then locked = false end
        end

        lock:set(math.max(if locked then 1 else drag, machine.lever("brake")))
        if locked then
            pedal:set(0)
            if machine.lever("mill") > 0.5 then machine.release("mill") end
        end
        local p = 100 * fuel / tank
        if fuel <= 0 and warned > 0 then
            warned = 0
            machine.toast(if native then "Out of fuel: stalled. Hold F5 for the jerry can" else "Out of fuel: fill it at the RGC fuel tanks")
        elseif p > 0 and p <= 10 and warned > 10 then
            warned = 10
            machine.toast("Fuel 10%: refuel soon")
        elseif p > 10 and p <= 25 and warned > 25 then
            warned = 25
            machine.toast("Fuel 25%")
        elseif p > 25 then
            warned = 100
        end
        log_wait -= dt
        if log_wait <= 0 then
            log_wait = 30
            log(string.format("%.1f of %d L, engine %s", fuel, tank, if engine then "on" else "off"))
        end
        if not back then upkeep(dt, engine, svc_held, still, filling) end
        if broken and not (POWER and pm % 2 == 1) then for _, r in rams do r:ask(0, 1) end end
        l = fuel
        value:set(math.max(fuel, 0.5))
    end
end
rgcFuelSystem()
