-- Big Dig Slipform Paver: the paving (step script, on the game that simulates the machine).
--
-- With Paving on, the engine running and the machine creeping forward, two lines across the paving kit edit the
-- ground through the mod loader's extended Luau:
--   * at the pan's trailing edge, ground standing over the slab's base is dug down to it (terrain.dig), and concrete
--     is laid on it up to the pan's own height, the slab's top (terrain.fill with the site's concrete).
-- Only relative edits: terrain.flatten dug holes in the first tests.
-- Each 0.25 m cell of the site is edited once by each line; the edits wait in a queue so a tick never sends more
-- than tune.max_edits. The slab's top follows the pan (the mould lift sets it); with the grade lock on it holds the
-- height the pan had when the lock went on, so a pad comes out level.
--
-- The site's concrete has no fixed number (each site numbers its own materials), so the first time it paves the
-- script finds it: it reads concrete off the ground if there is any under the line, else it lays little test dabs
-- of each number in turn under the pan, reads back which one is concrete, and paves from then on. The dabs are
-- paved over.

local MOULD_O = { x = 0.0, y = -0.90, z = 0.35 }     -- the mould body's origin at rest (item frame)
local PAN_Y = -1.30                                  -- the pan's underside at rest
local LAY_Z = -0.25                                  -- the pan's trailing edge
local CUT_Z = 2.05                                   -- the spreader plow
local CANDIDATES = { 7, 8, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15, 0 }

local mould = machine.body("mould")
local hasTerrain = terrain ~= nil and terrain.fill ~= nil and terrain.dig ~= nil and terrain.height ~= nil

local concreteId: number? = nil
local probing = false
local probeNext = 1
local probes = {}            -- { id, x, y, z, at }
local frontDone, rearDone = {}, {}
local doneCount = 0
local frontQ, rearQ = {}, {}
local frontHead, rearHead = 1, 1
local laidM3 = 0
local cellsLaid = 0
local wasPaving = false
local lockOn = false
local lockY = 0
local warned = {}
local showWait = 0
local logWait = 0
local checks = {}            -- cells laid a while ago, to read back for the log
local clock = 0
local datum = 0              -- terrain.height minus the bodies' y at the same place: the two may not share a zero
local datumLogged = false
local lockPending = false
local skipped = 0

local function log(...)
    if tune.log >= 0.5 and loader ~= nil and loader.log ~= nil then
        pcall(loader.log, "bigdig_paver:", ...)
    end
end

local function warnOnce(key: string, text: string)
    if not warned[key] then
        warned[key] = true
        machine.toast(text)
        log(text)
    end
end

-- A point in the mould body's frame (item axes, about its origin) to the site.
local function toWorld(lx: number, ly: number, lz: number)
    local p = mould:position()
    local u = mould:up()
    local f = mould:forward()
    local r = mould:right()
    -- +x is the machine's left, the opposite of right()
    return p.x - r.x * lx + u.x * ly + f.x * lz,
           p.y - r.y * lx + u.y * ly + f.y * lz,
           p.z - r.z * lx + u.z * ly + f.z * lz
end

-- How far the terrain's heights stand over the bodies' positions: the ground under the mould read both ways.
local function calibrate()
    local p = mould:position()
    local th = terrain.height(p.x, p.z)
    local over = mould:height()
    if th ~= nil and over ~= nil then
        datum = th - (p.y - over)
        if not datumLogged then
            datumLogged = true
            local hp = machine.body("hull"):position()
            log(string.format("datum: mould at y %.3f, %.3f over the ground, terrain there %.3f: offset %.3f; hull y %.3f, %.3f over",
                p.y, over, th, datum, hp.y, machine.body("hull"):height()))
        end
    end
end

local function cellOf(x: number, z: number)
    local c = tune.cell
    local ix, iz = math.floor(x / c), math.floor(z / c)
    return ix * 1000003 + iz, (ix + 0.5) * c, (iz + 0.5) * c
end

local function materialAt(x: number, y: number, z: number)
    if terrain.material == nil then return nil, nil end
    local ok, name, id = pcall(terrain.material, x, y, z)
    if ok then return name, id end
    return nil, nil
end

-- Looks for the concrete id: off the ground under the line, then by test dabs. True once known.
local function resolve(): boolean
    if concreteId ~= nil then return true end
    -- read back the dabs laid at least 8 ticks ago
    local keep = {}
    for _, pb in probes do
        if clock - pb.at >= 8 then
            local name, id = materialAt(pb.x, pb.y, pb.z)
            if name == "concrete" and id ~= nil then
                concreteId = id
                log("concrete is material", id, "on this site (test dab)")
                return true
            end
        else
            table.insert(keep, pb)
        end
    end
    probes = keep
    -- concrete already on the ground under the pan's edge?
    for k = -3, 3 do
        local x, _, z = toWorld(k * 1.0, PAN_Y - MOULD_O.y, LAY_Z - MOULD_O.z)
        local h = terrain.height(x, z)
        if h ~= nil then
            local name, id = materialAt(x, h - 0.05, z)
            if name == "concrete" and id ~= nil then
                concreteId = id
                log("concrete is material", id, "on this site (read off the ground)")
                return true
            end
        end
    end
    -- one more dab a tick, spread along the pan's edge
    if probeNext <= #CANDIDATES then
        local id = CANDIDATES[probeNext]
        local lx = -3.0 + ((probeNext - 1) % 13) * 0.5
        local x, _, z = toWorld(lx, PAN_Y - MOULD_O.y, LAY_Z + 0.4 - MOULD_O.z)
        local h = terrain.height(x, z)
        if h ~= nil then
            terrain.fill(x, z, 0.15, 0.05, id)
            table.insert(probes, { id = id, x = x, y = h + 0.025, z = z, at = clock })
        end
        probeNext += 1
    elseif #probes == 0 then
        warnOnce("noconcrete", "Paver: this site has no concrete material")
    end
    return false
end

-- Queues the cells under one line across the kit at lz (mould frame); top is the slab's top there.
local function sample(lz: number, rear: boolean)
    local half = tune.slab_width / 2
    local step = math.min(0.2, tune.cell * 0.8)
    local n = math.max(1, math.ceil((2 * half - 2 * step) / step))
    local ly = PAN_Y - MOULD_O.y
    for i = 0, n do
        local lx = -half + step + (2 * half - 2 * step) * i / n
        local x, y, z = toWorld(lx, ly, lz - MOULD_O.z)
        local top = lockOn and lockY or (y + datum)
        local key, cx, cz = cellOf(x, z)
        if rear then
            if not rearDone[key] then
                rearDone[key] = true
                doneCount += 1
                table.insert(rearQ, { cx, cz, top })
            end
        else
            if not frontDone[key] then
                frontDone[key] = true
                doneCount += 1
                table.insert(frontQ, { cx, cz, top - tune.slab_thickness })
            end
        end
    end
end

-- The game's edits are soft-edged circles that overlap their neighbours, so a cell's dig or fill raises the
-- ground on average by more (or less) than asked. kFill and kDig are learned from the volumes the game reports:
-- the average change over a cell per metre asked. Only relative edits (dig, fill): flatten dug holes.
local kFill, kDig = 1.5, 1.5

local function work()
    local budget = tune.max_edits
    local r = tune.edit_radius
    local area = tune.cell * tune.cell
    frontQ, frontHead = {}, 1
    if concreteId == nil then return end
    while budget >= 2 and rearHead <= #rearQ do
        local q = rearQ[rearHead]
        rearQ[rearHead] = nil
        rearHead += 1
        local top = q[3]
        local base = top - tune.slab_thickness
        local h = terrain.height(q[1], q[2])
        if h == nil then continue end
        if top - h > 1.0 or h - base > 1.0 then
            skipped += 1
            if skipped == 1 or skipped % 200 == 0 then
                log(string.format("skipped %d cells: the slab top %.2f is %.2f m from the ground %.2f", skipped, top, top - h, h))
            end
            budget -= 1
            continue
        end
        local cut = h - base
        local floor = h
        if cut > 0.01 then
            local ask = math.min(1.2, cut / kDig)
            local v = terrain.dig(q[1], q[2], r, ask)
            if v ~= nil and v > 0 and ask > 0.02 then
                kDig = math.clamp(kDig * 0.9 + 0.1 * (v / (ask * area)), 0.3, 6)
            end
            floor = base
        end
        local need = top - floor
        if need > 0.01 then
            local ask = math.min(1.2, need / kFill)
            local v = terrain.fill(q[1], q[2], r, ask, concreteId)
            if v ~= nil and v > 0 then
                laidM3 += v
                if ask > 0.02 then
                    kFill = math.clamp(kFill * 0.9 + 0.1 * (v / (ask * area)), 0.3, 6)
                end
            end
        end
        cellsLaid += 1
        if cellsLaid % 97 == 0 and #checks < 8 then
            table.insert(checks, { x = q[1], z = q[2], top = top, at = clock })
        end
        budget -= 2
    end
    if rearHead > #rearQ then rearQ, rearHead = {}, 1 end
end

local function readBack()
    local keep = {}
    for _, c in checks do
        if clock - c.at >= 30 then
            local h = terrain.height(c.x, c.z)
            local name = h and materialAt(c.x, h - 0.04, c.z)
            log(string.format("check at (%.2f, %.2f): top %.3f, ground %.3f, %s", c.x, c.z, c.top, h or -999, tostring(name)))
        else
            table.insert(keep, c)
        end
    end
    checks = keep
end

function step(dt)
    clock += 1
    local paveOn = machine.lever("pave") >= 0.5
    local lockLever = machine.lever("grade_lock") >= 0.5
    local lift = machine.joint("mould_lift")

    -- the grade lock takes the pan's height at its trailing edge's middle when it goes on
    if hasTerrain then calibrate() end
    if lockLever and not lockOn and not lockPending then
        lockPending = true
    elseif not lockLever and (lockOn or lockPending) then
        lockOn, lockPending = false, false
        machine.toast("Grade lock off: the slab follows the pan")
    end
    if lockPending and lift < 0.25 then
        local _, y, _ = toWorld(0, PAN_Y - MOULD_O.y, LAY_Z - MOULD_O.z)
        lockY = y + datum
        lockOn, lockPending = true, false
        machine.toast(string.format("Grade lock on: slab top held at %.2f m", lockY))
        log(string.format("grade lock at %.3f (pan y %.3f + offset %.3f)", lockY, y, datum))
    end

    local paving = paveOn and machine.running() and machine.forward_speed() > 0.01 and lift < 0.25
    if paveOn and not wasPaving then
        if not hasTerrain then
            warnOnce("noloader", "Paving needs the mod loader's extended Luau")
        elseif loader ~= nil and loader.is_host ~= nil and not loader.is_host() then
            warnOnce("guest", "Paving works only on the host's game")
        else
            machine.toast(string.format("Paving on: %.1f m x %.2f m", tune.slab_width, tune.slab_thickness))
            local _, y, _ = toWorld(0, PAN_Y - MOULD_O.y, LAY_Z - MOULD_O.z)
            local p = mould:position()
            log(string.format("paving on: width %.2f, thickness %.2f, lift %.2f, pan edge y %.3f (+ offset %.3f), terrain under the mould %.3f",
                tune.slab_width, tune.slab_thickness, lift, y, datum, terrain.height(p.x, p.z) or -999))
            local f, r = mould:forward(), mould:right()
            log(string.format("mould at (%.2f, %.2f, %.2f), forward (%.2f, %.2f, %.2f), right (%.2f, %.2f, %.2f)",
                p.x, p.y, p.z, f.x, f.y, f.z, r.x, r.y, r.z))
            for _, lz in { CUT_Z, MOULD_O.z, LAY_Z } do
                local row = {}
                for k = -3, 3 do
                    local x, yy, z = toWorld(k * 1.2, PAN_Y - MOULD_O.y, lz - MOULD_O.z)
                    table.insert(row, string.format("(%.1f,%.1f) pan %.2f ground %.2f", x, z, yy + datum, terrain.height(x, z) or -999))
                end
                log(string.format("across at z %.2f: %s", lz, table.concat(row, "; ")))
            end
        end
    elseif not paveOn and wasPaving then
        log(string.format("paving off: %d cells, %.1f m3 laid so far", cellsLaid, laidM3))
    end
    wasPaving = paveOn

    if hasTerrain and (loader == nil or loader.is_host == nil or loader.is_host()) then
        if paving then
            sample(LAY_Z, true)
            if concreteId == nil then
                probing = true
                resolve()
            end
        end
        if #rearQ >= rearHead then
            work()
        end
        readBack()
        if doneCount > 60000 then
            frontDone, rearDone, doneCount = {}, {}, 0
        end
    end

    -- a line on the driver's screen
    showWait -= dt
    if showWait <= 0 and loader ~= nil and loader.show ~= nil then
        showWait = 0.25
        local state
        if not paveOn then
            state = "Paving off (N)"
        elseif not hasTerrain then
            state = "Paving needs the mod loader"
        elseif lift >= 0.25 then
            state = "Lower the mould to pave"
        elseif concreteId == nil and probing then
            state = "Finding the site's concrete..."
        elseif paving then
            state = "PAVING"
        else
            state = "Paving on: drive forward"
        end
        local slab = string.format("%.1f m x %.2f m, mould %+.2f m", tune.slab_width, tune.slab_thickness, lift)
        local grade = lockOn and string.format("grade locked at %.2f", lockY) or (lockPending and "grade lock waits for the mould" or "grade follows the pan (G locks)")
        pcall(loader.show, "bigdig_paver", string.format("%s | %s | %s | %.1f m3 laid", state, slab, grade, laidM3), 0.5)
    end

    logWait -= dt
    if logWait <= 0 then
        logWait = 5
        if paving then
            log(string.format("paving: speed %.2f m/s, %d cells laid, %.1f m3, queue %d, concrete %s, fill x%.2f, dig x%.2f, %d skipped",
                machine.forward_speed(), cellsLaid, laidM3, #rearQ - rearHead + 1, tostring(concreteId), kFill, kDig, skipped))
        end
    end
end
