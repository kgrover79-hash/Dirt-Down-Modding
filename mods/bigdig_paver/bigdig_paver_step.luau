-- Big Dig Slipform Paver: the paving (step script, on the game that simulates the machine).
--
-- With Paving on, the engine running, the mould down and the machine creeping forward, two lines across the paving
-- kit edit the ground through the mod loader's extended Luau, with relative edits only (terrain.flatten dug holes):
--   * the spreader plow's line digs the ground standing over the slab's base down to it (terrain.dig);
--   * the pan's trailing edge fills concrete up to the pan's height, the slab's top (terrain.fill with the site's
--     concrete). The two lines are 2.3 m apart, so a cell's dig has long landed before its fill.
-- The heights come from the tractor frame and the mould lift's reading, the kit as designed: the mould body itself
-- is held off the ground by the game. Each 0.25 m cell is edited once by each line, through queues that send at
-- most tune.max_edits a tick. The game's edits are soft-edged circles overlapping their neighbours, so the fill is
-- scaled by how far the ground really rose under sampled cells a moment later (gain, learned as it paves).
--
-- The site's concrete has no fixed number (each site numbers its own materials), so the first time it paves the
-- script reads concrete off the ground if there is any, else lays test dabs of each number in turn under the pan
-- and reads back which one is concrete. The dabs are paved over.

local PAN_Y = -1.30                                  -- the pan's underside at rest, item frame
local LAY_Z = -0.25                                  -- the pan's trailing edge
local CUT_Z = 2.05                                   -- the spreader plow
local CANDIDATES = { 7, 8, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15, 0 }

local hull = machine.body("hull")
local steerRam = machine.ram("steer_mode_ram")
local mouldRam = machine.ram("mould_ram")
local steerMode = 0          -- 0 all-steer, 1 front, 2 rear: kept on the hidden steer_mode dial (0 / 30 / 60 degrees)
local MODE_NAMES = { "Steering: all pods", "Steering: front pods", "Steering: rear pods" }
local hasTerrain = terrain ~= nil and terrain.fill ~= nil and terrain.dig ~= nil and terrain.height ~= nil

local concreteId: number? = nil
local probing = false
local probeNext = 1
local probeRound = 0
local probes = {}
-- cells already queued, recent ones only: two generations each, the older dropped when the newer fills, so the
-- script's memory stays small however far it paves (every cell ever kept ran it out of its 4 MB in ~175 m)
local DONE_CAP = 3000
local frontDone, rearDone, frontOld, rearOld = {}, {}, {}, {}
local frontCount, rearCount = 0, 0
local frontQ, rearQ = {}, {}
local frontHead, rearHead = 1, 1
local laidM3, dugM3 = 0, 0
local cellsLaid, cellsDug = 0, 0
local skipped = 0
local wasPaving = false
local lockOn, lockPending = false, false
local lockY = 0
local warned = {}
local showWait, logWait = 0, 0
local samples = {}           -- filled cells to measure: { x, z, h0, ask, top, at }
local gain = 0.80            -- metres the ground rises, on average, per metre of fill asked
local clock = 0
local datum = 0
local datumLogged = false

local function log(...)
    if tune.log >= 0.5 and loader ~= nil and loader.log ~= nil then
        pcall(loader.log, "bigdig_paver:", ...)
    end
end

local function note(...)          -- always written: the concrete search, rare and worth seeing
    if loader ~= nil and loader.log ~= nil then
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

-- Queues the cells under one line across the kit at lz; the slab's top there is the pan's height (or the lock's).
local function sample(lz: number, rear: boolean)
    local half = tune.slab_width / 2
    local step = math.min(0.2, tune.cell * 0.8)
    local n = math.max(1, math.ceil((2 * half - 2 * step) / step))
    local ly = panY()
    for i = 0, n do
        local lx = -half + step + (2 * half - 2 * step) * i / n
        local x, y, z = toWorld(lx, ly, lz)
        local top = lockOn and lockY or y
        local key, cx, cz = cellOf(x, z)
        if rear then
            if not rearDone[key] and not rearOld[key] then
                rearDone[key] = true
                rearCount += 1
                if rearCount >= DONE_CAP then rearOld, rearDone, rearCount = rearDone, {}, 0 end
                table.insert(rearQ, { cx, cz, top })
            end
        elseif not rear and not frontDone[key] and not frontOld[key] then
            frontDone[key] = true
            frontCount += 1
            if frontCount >= DONE_CAP then frontOld, frontDone, frontCount = frontDone, {}, 0 end
            table.insert(frontQ, { cx, cz, top - tune.slab_thickness })
        end
    end
end

local function skip(what: string, want: number, h: number)
    skipped += 1
    if skipped == 1 or skipped % 200 == 0 then
        log(string.format("skipped %d cells: the %s %.2f is %.2f m from the ground %.2f", skipped, what, want, want - h, h))
    end
end

local function work()
    local budget = tune.max_edits
    local r = tune.edit_radius
    while budget >= 1 and frontHead <= #frontQ do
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
    if frontHead > #frontQ then frontQ, frontHead = {}, 1 end
    if concreteId == nil then return end
    while budget >= 1 and rearHead <= #rearQ do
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
                laidM3 += math.max(0, v or 0)
                cellsLaid += 1
                if cellsLaid % 13 == 0 and #samples < 60 and ask > 0.05 then
                    table.insert(samples, { x = q[1], z = q[2], h0 = h, ask = ask, top = q[3], at = clock })
                end
            end
        end
        budget -= 1
    end
    if rearHead > #rearQ then rearQ, rearHead = {}, 1 end
end

-- 1.5 s after a sampled cell was filled (its neighbours filled too), how far did the ground rise per metre asked?
local function measure()
    local keep = {}
    local logged = 0
    for _, c in samples do
        if clock - c.at >= 90 then
            local h = terrain.height(c.x, c.z)
            if h ~= nil then
                local rose = (h - c.h0) / c.ask
                if rose > 0.2 and rose < 5 then
                    gain = math.clamp(gain * 0.85 + rose * 0.15, 0.3, 4)
                end
                if logged < 2 then
                    logged += 1
                    local name = materialAt(c.x, h - 0.04, c.z)
                    log(string.format("check at (%.2f, %.2f): top %.3f, ground %.3f (%+.3f), %s; rose %.2f of asked, gain now %.2f",
                        c.x, c.z, c.top, h, h - c.top, tostring(name), rose, gain))
                end
            end
        else
            table.insert(keep, c)
        end
    end
    samples = keep
end

function start()
    steerMode = math.clamp(math.floor((machine.joint("steer_mode") + 15) / 30), 0, 2)
end

-- Drives a hidden dial's ram toward its angle.
local function dial(ram, joint: string, target: number)
    local d = target - machine.joint(joint)
    if math.abs(d) > 0.5 then
        ram:ask(math.clamp(d / 10, -1, 1), 1)
    end
end

function step(dt)
    clock += 1
    local transport = machine.lever("transport_mode") >= 0.5
    if machine.occupied() then
        if machine.pressed("steer_mode_next") then
            steerMode = (steerMode + 1) % 3
            machine.toast(MODE_NAMES[steerMode + 1])
        end
        dial(steerRam, "steer_mode", steerMode * 30)
        if transport and machine.joint("mould_lift") < 0.54 then
            mouldRam:ask(1, 1)      -- transport carries the mould right up
        end
    end
    local paveOn = machine.lever("pave") >= 0.5
    local lockLever = machine.lever("grade_lock") >= 0.5
    local lift = machine.joint("mould_lift")
    if hasTerrain then calibrate() end

    if lockLever and not lockOn and not lockPending then
        lockPending = true
    elseif not lockLever and (lockOn or lockPending) then
        lockOn, lockPending = false, false
        machine.toast("Grade lock off: the slab follows the pan")
    end
    if lockPending and lift < 0.25 then
        local _, y, _ = toWorld(0, panY(), LAY_Z)
        lockY = y
        lockOn, lockPending = true, false
        machine.toast(string.format("Grade lock on: slab top held at %.2f m", lockY))
        log(string.format("grade lock at %.3f", lockY))
    end

    local paving = paveOn and not transport and machine.running() and machine.forward_speed() > 0.01 and lift < 0.25
    if paveOn and not wasPaving then
        if not hasTerrain then
            warnOnce("noloader", "Paving needs the mod loader's extended Luau")
        elseif loader ~= nil and loader.is_host ~= nil and not loader.is_host() then
            warnOnce("guest", "Paving works only on the host's game")
        else
            machine.toast(string.format("Paving on: %.1f m x %.2f m", tune.slab_width, tune.slab_thickness))
            if concreteId == nil and probeNext > #CANDIDATES and #probes == 0 then   -- a search that gave up: start it again
                probeNext, probeRound, warned["noconcrete"] = 1, 0, nil
            end
            local row = {}
            for k = -3, 3 do
                local x, y, z = toWorld(k * 1.2, panY(), LAY_Z)
                table.insert(row, string.format("pan %.2f ground %.2f", y, terrain.height(x, z) or -999))
            end
            log(string.format("paving on: width %.2f, thickness %.2f, lift %.2f; across the pan's edge: %s",
                tune.slab_width, tune.slab_thickness, lift, table.concat(row, "; ")))
        end
    elseif not paveOn and wasPaving then
        log(string.format("paving off: %d cells laid, %.1f m3; %d dug; gain %.2f", cellsLaid, laidM3, cellsDug, gain))
    end
    wasPaving = paveOn

    if hasTerrain and (loader == nil or loader.is_host == nil or loader.is_host()) then
        if paving then
            sample(CUT_Z, false)
            sample(LAY_Z, true)
            if concreteId == nil then
                probing = true
                resolve()
            end
        end
        if #frontQ >= frontHead or #rearQ >= rearHead then
            work()
        end
        measure()
    end

    showWait -= dt
    if showWait <= 0 and loader ~= nil and loader.show ~= nil then
        showWait = 0.25
        local state
        if transport then
            state = "TRANSPORT (V for work)"
        elseif not paveOn then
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
        pcall(loader.show, "bigdig_paver", string.format("%s | %s | %s | %s (X) | %.1f m3 laid", state, slab, grade,
            MODE_NAMES[steerMode + 1], laidM3), 0.5)
    end

    logWait -= dt
    if logWait <= 0 then
        logWait = 5
        if paving then
            log(string.format("paving: speed %.2f m/s, %d cells laid, %.1f m3, %d dug, queues %d / %d, concrete %s, gain %.2f, %d skipped",
                machine.forward_speed(), cellsLaid, laidM3, cellsDug, #frontQ - frontHead + 1, #rearQ - rearHead + 1,
                tostring(concreteId), gain, skipped))
        end
    end
end
