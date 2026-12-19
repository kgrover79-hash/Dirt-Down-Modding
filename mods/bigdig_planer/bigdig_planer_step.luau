-- Big Dig Cold Planer: the milling (step script, on the game that simulates the machine).
--
-- With Milling on, the engine running and the machine creeping forward, every 0.25 m ground cell under the drum's line
-- is cut down to the drum's bottom through the mod loader's extended Luau: terrain.dig at the cell's middle with a
-- radius under one cell takes exactly the amount asked off that one cell, whatever it is made of (concrete, asphalt,
-- road mix, dirt). With the grade lock on, the cells are cut to the level the drum's bottom had when it was locked
-- instead, for a flat pad. Each cell is cut once as the drum passes (terrain.height lags its edits by some ticks).
--
-- What it takes goes up the loading conveyor: with the crusher_rocks code mod ("Tracked Crusher-Screener: boulders")
-- it rides the belt as the game's loose gravel and pours off the tip, into a truck standing under it or onto a pile;
-- without it, it is heaped on the ground under the tip (terrain.fill, the material it milled).

local DRUM_B = -1.300                 -- the drum's bottom at drum_lift 0, item frame
local DRUM_Z = -0.150                  -- the drum's line
local HALF_CUT = 1.900
local PIVOT = { 0.000, -0.100, 4.350 }   -- the conveyor's slew and raise pivot
local CONV_L = 8.600
local CONV_P0 = 22.0
local BELT_HALF = 0.55

local CELL = 0.25                      -- the game's ground grid
local ONE_CELL = 0.13                  -- a dig radius that reaches one cell alone: the exact amount, no soft edge
local DONE_CAP = 3000
local QUEUE_CAP = 160                  -- cells waiting to be cut at most (about nine drum widths): past it the drum
                                       -- takes no more till the conveyor catches up, and the driver is told to slow down
local tooFast = 0                      -- seconds left of the SLOW DOWN warning

local hull = machine.body("hull")
local drumRam = machine.ram("drum_ram")
local beltDialRam = machine.ram("belt_dial_ram")
local warnDialRam = machine.ram("warn_dial_ram")
local millDialRam = machine.ram("mill_switch_ram")
local hasTerrain = terrain ~= nil and terrain.dig ~= nil and terrain.fill ~= nil and terrain.height ~= nil
local hasBelt = crusher_rocks ~= nil and crusher_rocks.belt ~= nil and crusher_rocks.open ~= nil

local done, old, doneCount = {}, {}, 0
local queue, qHead, qTail = {}, 1, 0
local held = 0              -- m3 of loose millings waiting for the belt (or the pile)
local heldId: number? = nil -- what they are: the site's gravel with the belt, else the milled material itself
local lastMilledId: number? = nil
local gravelId: number? = nil
local milledM3, pouredM3 = 0, 0
local cells, concreteCells = 0, 0
local slot: number? = nil
local slotWait = 0
local dropWait = 0
local wasMilling, wasOn = false, false
local lockOn, lockY = false, 0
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

local function conveyorPoint(along: number, up: number)
    local dx, dy, dz, ux, uy, uz = conveyorAxes()
    return toWorld(PIVOT[1] + dx * along + ux * up, PIVOT[2] + dy * along + uy * up, PIVOT[3] + dz * along + uz * up)
end

-- Queues the cells under the drum's line that have not been queued lately, with the level each is cut to.
local function sample()
    local step = 0.2
    local n = math.ceil((2 * HALF_CUT - 0.1) / step)
    local ly = drumY()
    -- Level across: every cell is cut to the drum's middle height, so a machine leaning on one track still mills flat
    -- side to side (the real machine levels on its four legs).
    local _, midY, _ = toWorld(0, ly, DRUM_Z)
    for i = 0, n do
        local lx = -HALF_CUT + 0.05 + (2 * HALF_CUT - 0.1) * i / n
        local x, _, z = toWorld(lx, ly, DRUM_Z)
        local y = midY
        local ix, iz = math.floor(x / CELL), math.floor(z / CELL)
        local key = ix * 1000003 + iz
        if not done[key] and not old[key] then
            if qTail - qHead + 1 >= QUEUE_CAP then
                tooFast = 1.0          -- left uncut, so the drum still takes it if the machine is held back over it
                return
            end
            done[key] = true
            doneCount += 1
            if doneCount >= DONE_CAP then old, done, doneCount = done, {}, 0 end
            qTail += 1
            queue[qTail] = { (ix + 0.5) * CELL, (iz + 0.5) * CELL, if lockOn then lockY else y }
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

-- Loose material (grains: a pile poured, spill off a bucket) the turning drum meets: taken up from a box round the drum
-- by the crusher_rocks code mod, as the jaw crusher's hopper takes its loose soil, and sent up the belt as itself.
-- The box is the hull's frame (+x left, +y up, +z forward), the drum's 3.8 m across and a metre either side of it.
local GRAB_CALLS, GRAB_MAX = 4, 8      -- calls a tick, grains a call
local looseM3 = 0
local function pickLoose()
    if crusher_rocks == nil or crusher_rocks.grains == nil or slot == nil then return end
    local p, u, f = hull:position(), hull:up(), hull:forward()
    local y0 = drumY() - 0.15
    local y1 = drumY() + 1.0
    local x0, x1 = -HALF_CUT - 0.1, HALF_CUT + 0.1
    local z0, z1 = DRUM_Z - 1.0, DRUM_Z + 1.0
    for _ = 1, GRAB_CALLS do
        if held >= tune.buffer then return end
        local ok, name, id, m3 = pcall(crusher_rocks.grains, slot, p.x, p.y, p.z, u.x, u.y, u.z, f.x, f.y, f.z,
            x0, y0, z0, x1, y1, z1, y1, x0, z0, x1, z1, y1, GRAB_MAX)
        if not ok then
            warnOnce("grains", "Loose pickup: the crusher_rocks grains call refused: " .. tostring(name))
            return
        end
        if not name or (m3 or 0) <= 0 then return end
        held += m3
        looseM3 += m3
        addLot(name, m3)
    end
end

local flatTried: { [string]: boolean } = {}
local function mill()
    local budget = tune.max_edits
    while budget >= 1 and qHead <= qTail and held < tune.buffer do
        local q = queue[qHead]
        queue[qHead] = nil
        qHead += 1
        local ok, h = pcall(terrain.height, q[1], q[2])
        if ok and h ~= nil then
            local cut = h - q[3]
            if cut > 1.5 then
                log(string.format("skipped a cell %.2f m over the drum", cut))
            elseif cut > 0.005 then
                local name, id = materialAt(q[1], h - 0.02, q[2])
                local okd, v = pcall(terrain.dig, q[1], q[2], ONE_CELL, math.min(1.2, cut))
                local m3 = if okd then math.abs(v or 0) else 0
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
-- Where the millings land on the belt, metres from its foot: the belt takes only what finds room there.
local LAND_S0, LAND_S1 = 0.3, 3.0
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

-- v9: three lanes side by side under the cover, one slot's belts 0, 1 and 2 (as the jaw crusher runs three): one
-- belt took about 0.5 m3/s however fast it ran, so three carry the full cut.
local LANES = { -0.36, 0.0, 0.36 }      -- each lane's middle across the conveyor, m
local LANE_HALF = 0.14

-- A point along the conveyor (m from the pivot), up off its line and across it (+ to its left), in the site.
local function lanePoint(along: number, up: number, across: number)
    local dx, dy, dz, ux, uy, uz = conveyorAxes()
    local s = math.rad(machine.joint("conv_swing"))
    local cx, cz = math.cos(s), -math.sin(s)
    return toWorld(PIVOT[1] + dx * along + ux * up + cx * across, PIVOT[2] + dy * along + uy * up,
        PIVOT[3] + dz * along + uz * up + cz * across)
end

local function belt(dt: number)
    local speed = if machine.running() then beltSpeed() else 0
    local waitingAll = 0
    for k, across in LANES do
        local fx, fy, fz = lanePoint(0.5, 0.26, across)
        local tx, ty, tz = lanePoint(CONV_L, 0.26, across)
        local ux, uy, uz = lanePoint(0.5, 1.26, across)
        ux, uy, uz = ux - fx, uy - fy, uz - fz
        -- each lane takes from the largest lot waiting, as itself (or as gravel where the belt has no such material)
        local lot, id, most = biggestLot()
        local give = if id ~= nil then math.min(most / (#LANES - k + 1), 0.5) else 0
        local ok, taken, _, waiting, poured = pcall(crusher_rocks.belt, slot, k - 1, fx, fy, fz, tx, ty, tz, ux, uy, uz, LANE_HALF, speed, dt, 1,
            if give > 0 then id else -1, give, LAND_S0, LAND_S1, (fx + tx) / 2, (fy + ty) / 2, (fz + tz) / 2)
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

function step(dt)
    local transport = machine.lever("transport_mode") >= 0.5
    if transport and machine.occupied() and machine.joint("drum_lift") < 0.29 then
        drumRam:ask(1, 1)      -- transport carries the drum right up
    end
    adjustBelt(dt)
    -- the dashboard's two script-turned dials: belt speed (degrees = m/s, 0 while the engine is off) and the warning
    local beltShown = if machine.running() then beltSpeed() else 0
    beltDialRam:ask(math.clamp((beltShown - machine.joint("belt_dial")) * 0.5, -1, 1), 1)
    local warnOn = tooFast > 0 or (held >= tune.buffer and machine.lever("mill") >= 0.5)
    warnDialRam:ask(math.clamp(((if warnOn then 10 else 0) - machine.joint("warn_dial")) * 0.25, -1, 1), 1)
    local millShown = machine.running() and machine.lever("mill") >= 0.5
    millDialRam:ask(math.clamp(((if millShown then 10 else -10) - machine.joint("mill_switch")) * 0.25, -1, 1), 1)
    local on = machine.lever("mill") >= 0.5
    local lockLever = machine.lever("grade_lock") >= 0.5
    local lift = machine.joint("drum_lift")
    local host = loader == nil or loader.is_host == nil or loader.is_host()
    if hasTerrain then calibrate() end

    if lockLever and not lockOn then
        local _, y, _ = toWorld(0, drumY(), DRUM_Z)
        lockOn, lockY = true, y
        machine.toast(string.format("Grade lock on: milling to %.2f m", lockY))
        log(string.format("grade lock at %.3f", lockY))
    elseif not lockLever and lockOn then
        lockOn = false
        machine.toast("Grade lock off: milling follows the drum")
    end

    if on and not wasOn then
        if not hasTerrain then
            warnOnce("noloader", "Milling needs the mod loader's extended Luau")
        elseif not host then
            warnOnce("guest", "Milling works only on the host's game")
        else
            machine.toast(string.format("Milling on: drum %.2f m below the tracks", math.max(0, -lift)))
            if not hasBelt then warnOnce("nobelt", "No crusher_rocks code mod: the millings are heaped under the conveyor") end
        end
    end
    wasOn = on

    local milling = on and not transport and machine.running() and machine.forward_speed() > 0.01 and lift < 0.05
    if milling ~= wasMilling then
        log(string.format("milling %s: %d cells, %.1f m3 milled, %.1f m3 out", if milling then "on" else "off", cells, milledM3, pouredM3))
    end
    wasMilling = milling

    if hasTerrain and host then
        if milling and held < tune.buffer then sample() end
        if qHead <= qTail then mill() end
        if hasBelt then
            openSlot(dt)
            -- the turning, lowered drum takes up loose material too, standing or driving
            if slot ~= nil and on and not transport and machine.running() and lift < 0.05 then pickLoose() end
            if slot ~= nil then belt(dt) end
        end
        if not hasBelt then heap(dt) end
    end

    showWait -= dt
    tooFast = math.max(0, tooFast - dt)
    -- the status slip only while someone is in the seat (it lapses on its own half a second after they get out)
    if showWait <= 0 and loader ~= nil and loader.show ~= nil and machine.occupied() then
        showWait = 0.25
        local state
        if transport then
            state = "TRANSPORT (Y for work)"
        elseif tooFast > 0 and on then
            state = "SLOW DOWN: the conveyor can't keep up"
        elseif not on then
            state = "Milling off (N)"
        elseif not hasTerrain then
            state = "Milling needs the mod loader"
        elseif held >= tune.buffer then
            state = if full then "CONVEYOR FULL: clear the pile" else "Conveyor catching up..."
        elseif lift >= 0.05 then
            state = "Lower the drum to mill"
        elseif milling then
            state = "MILLING"
        else
            state = "Milling on: drive forward"
        end
        local depth = if lockOn then string.format("grade locked at %.2f m", lockY)
            else string.format("drum %.2f m %s the tracks (G locks)", math.abs(lift), if lift <= 0 then "below" else "above")
        local out = if hasBelt then (if slot ~= nil then string.format("belt %.1f m/s, Home/End", beltSpeed()) else "belt starting") else "heap"
        pcall(loader.show, "bigdig_planer", string.format("%s | %s | conveyor %+.0f deg, %.0f deg up (%s) | %.1f m3 milled, %.1f m3 out",
            state, depth, machine.joint("conv_swing"), CONV_P0 + machine.joint("conv_raise"), out, milledM3, pouredM3), 0.5)
    end

    logWait -= dt
    if logWait <= 0 then
        logWait = 5
        if milling or held > 0.05 then
            log(string.format("milling: speed %.2f m/s, %d cells (%d concrete), %.2f m3 milled, held %.2f, out %.2f, queue %d, belt %s at %.1f m/s, took %.2f m3/s, waiting %d, loose %.2f m3, lots %s",
                machine.forward_speed(), cells, concreteCells, milledM3, held, pouredM3, qTail - qHead + 1, tostring(slot), beltSpeed(), takenM3 / 5, lastWaiting,
                looseM3, lotsText()))
        end
        takenM3 = 0
    end
end
