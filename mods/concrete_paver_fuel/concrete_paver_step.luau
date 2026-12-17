-- Concrete Paver: the paving (step script, on the game that simulates the machine).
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
--
-- v15 additions:
--   * slab shape: a crown (cross slope each way from the centreline, tune.crown in %) and an optional raised edge
--     lip along both sides (tune.edge_lip, tune.lip_width);
--   * saw-cut contraction joints: every tune.joint_spacing metres of slab a shallow groove is cut across it, a few
--     seconds after the pan has passed, only where the concrete stands at the slab's top (tune.joint_spacing 0: off);
--   * auto grade: with the grade lock on (and tune.auto_grade 1) the mould ram follows the locked level by itself,
--     the way a stringline sensor holds a real paver's pan; moving the mould by hand pauses it;
--   * warnings: the slab falling behind (too fast for the edit queue), a steep grade, ground out of the pan's reach;
--   * job stats: a toast every 25 m and a pour summary when paving is switched off (the old status line is gone:
--     the cab tablet's lamps show paving, grade lock, transport and warnings, from the hidden status dial).
--
-- v19 additions:
--   * the console's switches (lights L, beacons B, work lights K, vibrators J, mist bar H), read here and sent to
--     every game on two hidden dials for the render script; the vibrators run from the start, J turns them off;
--   * emergency stop (P): paving off and the mould held where it is until P again (the tracks still answer the
--     sticks: a script cannot take the drive);
--   * gauge warnings that match the console: the coolant and hydraulic oil warm with the engine's work (the same
--     sums as the console's bars), and the engine lugging under a full load, each with its toast;
--   * stringline (T): sets a line and grade at the pan where the machine stands; the mould then holds that grade
--     (as the grade lock does) and the console's arrows show which way to steer back onto the line (the script
--     cannot steer the tracks itself);
--   * joint grooves (Y): every tune.joint_spacing metres a groove one ground cell wide, straight along a row of the
--     site's cells; the machine must run along the site's grid (within 12 degrees), or the grooves wait.

local PAN_Y = -1.30                                  -- the pan's underside at rest, item frame
local LAY_Z = -0.25                                  -- the pan's trailing edge
local CUT_Z = 2.05                                   -- the spreader plow
local LIFT_MIN = -0.35                               -- the mould lift's lowest (concrete_paver.toml)
local PAVE_LIFT = 0.24                               -- the highest the mould paves from (paving stops at 0.25)
local MILESTONE_M = 25                               -- a toast every this many metres of slab
local JOINT_DELAY = 180                              -- ticks after the pan passes before a joint is cut (~3 s)
local CANDIDATES = { 7, 8, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15, 0 }

local hull = machine.body("hull")
local steerRam = machine.ram("steer_mode_ram")
local statusRam = machine.ram("status_ram")
local mouldRam = machine.ram("mould_ram")
local switchARam = machine.ram("switch_a_ram")
local switchBRam = machine.ram("switch_b_ram")
local stringRam = machine.ram("string_ram")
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
local frontQ, rearQ, jointQ = {}, {}, {}
local frontHead, rearHead, jointHead = 1, 1, 1
local laidM3, dugM3 = 0, 0
local cellsLaid, cellsDug = 0, 0
local skipped = 0
local wasPaving = false
local lockOn, lockPending = false, false
local lockY = 0
local warned = {}
local lastToast = {}
local logWait = 0
local lastWarnAt = -100      -- when the last paving warning went up, for the tablet's warning lamp
local samples = {}           -- filled cells to measure: { x, z, h0, ask, top, at }
-- The ground keeps at most 4 layers a cell, and a fill onto a full cell only thickens its top layer, whatever that
-- is: where loads were dumped the cells are full, and concrete came up as road mix. So each filled cell is read back
-- 90 ticks later; one not concrete on top is redone: dug and filled back to the slab's top in the same tick, one cell
-- only (so the amounts are exact and no hole is left), the dig deeper each try (0.3, 0.6, 1.2, 2.4 m) until it takes
-- the whole dumped layer off and the concrete gets a layer of its own.
local verifyQ = {}           -- { x, z, top, tries, at }: a queue in time order, read at vHead, added at vTail
local vHead, vTail = 1, 0
local function verifyAdd(e)
    vTail += 1
    verifyQ[vTail] = e
end
local redone, redoFixed, redoFailed, checked = 0, 0, 0, 0
local ONE_CELL = 0.13       -- under a ground cell: the edit reaches one cell, at full strength
local gain = 0.80            -- metres the ground rises, on average, per metre of fill asked
local clock = 0
local now = 0                -- seconds, for rate-limited warnings
local datum = 0
local datumLogged = false

-- job stats
local paveDist = 0           -- metres of slab, all pours
local nextJointAt = 0        -- paveDist at which the next joint is marked
local nextMilestone = MILESTONE_M
local jointLines = {}        -- marked joints waiting to be cut: { pts = { {x, z, top, tries} ... }, due = clock }
local jointsCut = 0
local rate = 0               -- m/min, smoothed
local pour = { dist = 0, m3 = 0, time = 0, joints = 0, on = false }
local autoHeld = false       -- auto grade paused by the operator's hand on the mould
local handRest: number? = nil -- the mould control's reading at rest, taken when the lock goes on
local wasSkipped = 0

-- v19: switches, temperatures, the stringline
local was = {}               -- each toggle's reading last tick, for its toast when it changes
local coolant, hydOil = 0.08, 0.06
local lugFor = 0             -- seconds the engine has been lugging
local stringOn = false
local strX, strZ, strY = 0, 0, 0
local strRX, strRZ = 1, 0    -- the line's right, across it, flat
local strOff = 0             -- metres right of the line (+): steer left

local function log(...)
    if tune.log >= 0.5 and loader ~= nil and loader.log ~= nil then
        pcall(loader.log, "concrete_paver:", ...)
    end
end

local function note(...)          -- always written: the concrete search, rare and worth seeing
    if loader ~= nil and loader.log ~= nil then
        pcall(loader.log, "concrete_paver:", ...)
    end
end

local function warnOnce(key: string, text: string)
    if not warned[key] then
        warned[key] = true
        machine.toast(text)
        log(text)
    end
end

-- A toast at most once every `every` seconds for its key.
local function warnEvery(key: string, every: number, text: string)
    local t = lastToast[key]
    if t == nil or now - t >= every then
        lastToast[key] = now
        lastWarnAt = now
        machine.toast(text)
        log(text)
    end
end

local function tuneOr(name: string, default: number): number
    local v = tune[name]
    if type(v) == "number" then return v end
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

-- The slab's top at lx across the machine, from the top at the centreline: the crown falls away each side, and
-- the edge lip (if any) stands up along both edges.
local function shapeTop(lx: number, top: number, withLip: boolean): number
    local y = top - math.abs(lx) * tuneOr("crown", 0) / 100
    local lip = tuneOr("edge_lip", 0)
    if withLip and lip > 0.001 and tune.slab_width / 2 - math.abs(lx) <= tuneOr("lip_width", 0.30) then
        y += lip
    end
    return y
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
-- shaped by the crown and the edge lip.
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
                table.insert(rearQ, { cx, cz, shapeTop(lx, top, true) })
            end
        elseif not rear and not frontDone[key] and not frontOld[key] then
            frontDone[key] = true
            frontCount += 1
            if frontCount >= DONE_CAP then frontOld, frontDone, frontCount = frontDone, {}, 0 end
            table.insert(frontQ, { cx, cz, shapeTop(lx, top, false) - tune.slab_thickness })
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
    local pts = {}
    if alongZ then
        local zc = (math.floor((z0 + z1) / 2 / c) + 0.5) * c
        local lo, hi = math.floor(math.min(x0, x1) / c), math.floor(math.max(x0, x1) / c)
        for ix = lo, hi do
            local xc = (ix + 0.5) * c
            local t = (xc - x0) / (x1 - x0)
            if t >= 0 and t <= 1 then
                local lx = -half + edge + t * 2 * (half - edge)
                local top = if lockOn then lockY else y0 + (y1 - y0) * t
                table.insert(pts, { xc, zc, shapeTop(lx, top, false), 0 })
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
                local top = if lockOn then lockY else y0 + (y1 - y0) * t
                table.insert(pts, { xc, zc, shapeTop(lx, top, false), 0 })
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
            for _, p in line.pts do table.insert(jointQ, p) end
            if #line.pts > 1 then jointsCut += 1; pour.joints += 1 end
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
                if vTail - vHead < 1200 then
                    verifyAdd({ x = q[1], z = q[2], top = q[3], tries = 0, at = clock })
                end
                local m3 = math.max(0, v or 0)
                laidM3 += m3
                pour.m3 += m3
                cellsLaid += 1
                if cellsLaid % 13 == 0 and #samples < 60 and ask > 0.05 then
                    table.insert(samples, { x = q[1], z = q[2], h0 = h, ask = ask, top = q[3], at = clock })
                end
            end
        end
        budget -= 1
    end
    if rearHead > #rearQ then rearQ, rearHead = {}, 1 end
    -- the joints last, with what the slab leaves of the budget
    local jr = tuneOr("joint_radius", 0.15)
    local depth = tuneOr("joint_depth", 0.06)
    while budget >= 1 and jointHead <= #jointQ do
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
    if jointHead > #jointQ then jointQ, jointHead = {}, 1 end
end

local function verify()
    if concreteId == nil then return end
    local edits = 0
    while vHead <= vTail and edits < 16 do
        local c = verifyQ[vHead]
        if clock - c.at < 90 then break end      -- the rest are younger
        verifyQ[vHead] = nil
        vHead += 1
        do
            local h = terrain.height(c.x, c.z)
            local name = h ~= nil and materialAt(c.x, h - 0.02, c.z) or nil
            checked += 1
            if checked % 500 == 1 then
                note(string.format("checked %d filled cells: %d redos, %d took, %d gave up; queue %d", checked, redone, redoFixed, redoFailed, vTail - vHead + 1))
            end
            if h ~= nil and c.tries > 0 and h - c.top > 0.08 then
                -- a redo left the cell high: the dig and fill did not stack as expected; stop here and say so
                redoFailed += 1
                note(string.format("redo left a bump at (%.2f, %.2f): %.2f m over the slab top, try %d", c.x, c.z, h - c.top, c.tries))
            elseif h ~= nil and c.tries > 0 and c.top - h > 0.08 then
                -- a redo left the cell low: fill it back up (onto whatever its top is) and stop
                terrain.fill(c.x, c.z, ONE_CELL, c.top - h, concreteId)
                edits += 1
                redoFailed += 1
                note(string.format("redo left a dip at (%.2f, %.2f): %.2f m under the slab top, filled back, try %d", c.x, c.z, c.top - h, c.tries))
            elseif h ~= nil and name == "concrete" and c.tries > 0 then
                redoFixed += 1
                if redoFixed <= 10 or redoFixed % 100 == 0 then
                    note(string.format("redo took at (%.2f, %.2f) on try %d (%d fixed, %d redos, %d gave up)",
                        c.x, c.z, c.tries, redoFixed, redone, redoFailed))
                end
            elseif h ~= nil and name ~= nil and name ~= "concrete" and math.abs(h - c.top) < 0.5 then
                if c.tries < 4 then
                    local d = 0.3 * 2 ^ c.tries
                    local back = d + (c.top - h)
                    if back > 0 then
                        terrain.dig(c.x, c.z, ONE_CELL, d)
                        terrain.fill(c.x, c.z, ONE_CELL, back, concreteId)
                        edits += 2
                        redone += 1
                        verifyAdd({ x = c.x, z = c.z, top = c.top, tries = c.tries + 1, at = clock })
                        if redone <= 20 or redone % 100 == 0 then
                            note(string.format("redo %d at (%.2f, %.2f): top %s, dug %.1f m and filled %.2f m back, try %d",
                                redone, c.x, c.z, name, d, back, c.tries + 1))
                        end
                    end
                else
                    redoFailed += 1
                    if redoFailed <= 10 or redoFailed % 50 == 0 then
                        note(string.format("still %s after 4 tries at (%.2f, %.2f) (%d such)", name, c.x, c.z, redoFailed))
                    end
                end
            elseif h ~= nil and name ~= nil and name ~= "concrete" and checked % 50 == 0 then
                note(string.format("not concrete but left alone at (%.2f, %.2f): %s, %.2f m off the slab top", c.x, c.z, name, h - c.top))
            end
        end
    end
    if vHead > vTail then
        verifyQ, vHead, vTail = {}, 1, 0
    elseif vHead > 4000 then                      -- drop the spent front now and then, not every tick
        local q = {}
        for i = vHead, vTail do q[i - vHead + 1] = verifyQ[i] end
        verifyQ, vTail, vHead = q, vTail - vHead + 1, 1
    end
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

-- Auto grade: with the grade lock on, the mould ram brings the pan's trailing edge to the locked level.
local function autoGrade(lift: number)
    if not lockOn or tuneOr("auto_grade", 1) < 0.5 then
        autoHeld = false
        return
    end
    -- the hand on the mould: its reading against the one at rest when the lock went on (an axis may not rest at 0)
    local ok, hand = pcall(machine.lever, "kit_lift")
    if ok and type(hand) == "number" and handRest == nil then handRest = hand end
    if ok and type(hand) == "number" and handRest ~= nil and math.abs(hand - handRest) > 0.1 then
        if not autoHeld then
            autoHeld = true
            machine.toast("Auto grade paused: mould by hand")
        end
        return
    end
    if autoHeld then
        autoHeld = false
        machine.toast("Auto grade back on")
    end
    local _, y, _ = toWorld(0, panY(), LAY_Z)
    local err = lockY - y                  -- metres the pan must rise
    local want = lift + err
    if want < LIFT_MIN - 0.02 or want > PAVE_LIFT then
        warnEvery("reach", 8, string.format("Grade lock out of reach (%+.2f m): G to relock", err))
        return
    end
    if math.abs(err) > 0.008 then
        mouldRam:ask(math.clamp(err / 0.06, -1, 1), 1)
    end
end

local TOGGLES = { "lights", "beacon", "work_lights", "vibrators", "mist", "estop", "stringline", "grooves" }

local function lever(name: string): boolean
    local ok, v = pcall(machine.lever, name)
    return ok and type(v) == "number" and v >= 0.5
end

-- The engine's load, 0-1, from what this game gives the script.
local function engineLoad(): number
    local ok, v = pcall(machine.load)
    if ok and type(v) == "number" then return math.clamp(v, 0, 1) end
    ok, v = pcall(machine.drive_load)
    if ok and type(v) == "number" then return math.clamp(v, 0, 1) end
    return 0.4
end

function start()
    steerMode = math.clamp(math.floor((machine.joint("steer_mode") + 15) / 30), 0, 2)
    for _, n in TOGGLES do was[n] = lever(n) end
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
    now += dt
    local transport = machine.lever("transport_mode") >= 0.5
    -- v19: the console's switches; a toast when one of the paving ones changes
    local sw = {}
    for _, n in TOGGLES do sw[n] = lever(n) end
    if was.lights == nil then for _, n in TOGGLES do was[n] = sw[n] end end
    local vibrOn = not sw.vibrators
    local estop = sw.estop
    if sw.vibrators ~= was.vibrators then machine.toast(vibrOn and "Vibrators on" or "Vibrators off (J)") end
    if sw.mist ~= was.mist then machine.toast(sw.mist and "Mist bar on" or "Mist bar off") end
    if sw.grooves ~= was.grooves then
        machine.toast(sw.grooves and string.format("Joint grooves on, every %.1f m", tuneOr("joint_spacing", 4.5)) or "Joint grooves off")
        nextJointAt = 0
    end
    if estop ~= was.estop then
        machine.toast(estop and "EMERGENCY STOP: paving off, mould held (P to release)" or "Emergency stop released")
    end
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
    local paveOn = machine.lever("pave") >= 0.5 and not estop
    local lockLever = machine.lever("grade_lock") >= 0.5
    local lift = machine.joint("mould_lift")
    if estop then
        mouldRam:ask(0, 1)          -- the mould held where it is
    end

    -- the stringline: set at the pan where the machine stands, a line along its heading and a grade at its height
    if sw.stringline ~= was.stringline then
        if sw.stringline then
            if lift < 0.25 then
                local x, y, z = toWorld(0, panY(), LAY_Z)
                local r = hull:right()
                local rl = math.max(1e-6, math.sqrt(r.x * r.x + r.z * r.z))
                strX, strY, strZ, strRX, strRZ = x, y, z, r.x / rl, r.z / rl
                stringOn = true
                lockOn, lockPending, lockY, handRest = true, false, y, nil
                machine.toast(string.format("Stringline set: line and grade %.2f m held (T)", y))
            else
                machine.toast("Stringline: lower the mould to set it")
            end
        elseif stringOn then
            stringOn = false
            machine.toast("Stringline cleared")
        end
    end
    if stringOn then
        local x, _, z = toWorld(0, panY(), LAY_Z)
        strOff = (x - strX) * strRX + (z - strZ) * strRZ
        if math.abs(strOff) > tuneOr("string_tol", 0.04) * 2.5 then
            warnEvery("string", 6, string.format("Stringline: steer %s, %.2f m off", strOff > 0 and "left" or "right",
                math.abs(strOff)))
        end
    else
        strOff = 0
    end
    if hasTerrain then calibrate() end

    if lockLever and not lockOn and not lockPending then
        lockPending = true
    elseif not lockLever and not stringOn and (lockOn or lockPending) then
        lockOn, lockPending = false, false
        machine.toast("Grade lock off: the slab follows the pan")
    end
    if lockPending and lift < 0.25 then
        local _, y, _ = toWorld(0, panY(), LAY_Z)
        lockY = y
        lockOn, lockPending = true, false
        handRest = nil
        local auto = tuneOr("auto_grade", 1) >= 0.5 and ", auto grade on" or ""
        machine.toast(string.format("Grade lock on at %.2f m%s", lockY, auto))
        log(string.format("grade lock at %.3f", lockY))
    end
    if machine.occupied() and paveOn and not transport and machine.running() and not estop then
        autoGrade(lift)
    end

    local speed = machine.forward_speed()
    local paving = paveOn and not transport and machine.running() and speed > 0.01 and lift < 0.25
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
        pour = { dist = 0, m3 = 0, time = 0, joints = 0, on = true }
        wasSkipped = skipped
    elseif not paveOn and wasPaving then
        log(string.format("paving off: %d cells laid, %.1f m3; %d dug; gain %.2f", cellsLaid, laidM3, cellsDug, gain))
        if pour.on and pour.dist >= 1 then
            local loads = pour.m3 / tuneOr("load_m3", 8)
            -- (the game cuts a toast at 64 bytes)
            local joints = pour.joints > 0 and string.format(", %d jt", pour.joints) or ""
            machine.toast(string.format("Pour done: %.1f m, %.1f m3 (%.1f loads)%s, %s",
                pour.dist, pour.m3, loads, joints, clockText(pour.time)))
        end
        pour.on = false
    end
    wasPaving = paveOn

    -- the job's distance, rate and joints
    local grade, cross = slopes()
    if paving then
        pour.dist += speed * dt
        pour.time += dt
        paveDist += speed * dt
        rate += (speed * 60 - rate) * math.min(1, dt * 0.5)
        local spacing = tuneOr("joint_spacing", 4.5)
        if sw.grooves and spacing >= 0.5 and hasTerrain then
            if nextJointAt <= 0 or nextJointAt > paveDist + spacing then nextJointAt = paveDist + spacing end
            if paveDist >= nextJointAt then
                markJoint()
                nextJointAt += spacing
            end
        end
        if paveDist >= nextMilestone then
            machine.toast(string.format("%d m of slab down, %.1f m3 (%.1f loads)", nextMilestone, laidM3,
                laidM3 / tuneOr("load_m3", 8)))
            nextMilestone += MILESTONE_M
        end
        if math.abs(grade) > 8 then
            warnEvery("steep", 12, string.format("Steep grade %+.1f%%: slab slumps past 8%%", grade))
        end
        if not vibrOn then
            warnEvery("vibr", 20, "Vibrators off: the slab won't consolidate (J)")
        end
        if skipped - wasSkipped >= 40 then
            wasSkipped = skipped
            warnEvery("reachground", 10, "Ground out of the pan's reach: check the mould height")
        end
    else
        rate += (0 - rate) * math.min(1, dt * 1.5)
    end

    local backlog = math.max(0, #rearQ - rearHead + 1) + math.max(0, #frontQ - frontHead + 1)
    local behind = backlog > tune.max_edits * 50
    if paving and behind then
        warnEvery("behind", 8, string.format("Slow down: slab falling behind (%d cells)", backlog))
    end

    if hasTerrain and (loader == nil or loader.is_host == nil or loader.is_host()) then
        if paving then
            sample(CUT_Z, false)
            sample(LAY_Z, true)
            if concreteId == nil then
                probing = true
                resolve()
            end
        end
        releaseJoints()
        if #frontQ >= frontHead or #rearQ >= rearHead or #jointQ >= jointHead then
            work()
        end
        measure()
        verify()
    end

    -- v19: the engine's coolant and the hydraulic oil (the console's bars run the same sums): they warm toward a
    -- level the engine's work sets, faster than they cool; a full load held climbs into the red
    local running = machine.running()
    local load = if running then engineLoad() else 0
    local hot = 0.06
    if running then
        hot = 0.48 + 0.25 * load + 0.35 * math.max(0, load - 0.8) / 0.2 + ((vibrOn and paving) and 0.03 or 0)
    end
    local tauC, tauH = 240, 360
    if running then tauC, tauH = 30, 70 end
    coolant += (hot - coolant) * math.min(1, dt / tauC)
    hydOil += (hot - 0.04 - hydOil) * math.min(1, dt / tauH)
    if running and load > 0.95 then
        lugFor += dt
    else
        lugFor = 0
    end
    if running then
        if coolant > 0.92 then
            warnEvery("overheat", 10, "Engine overheating: ease off and let it idle")
        elseif coolant > 0.80 then
            warnEvery("coolant", 20, "Coolant running hot: ease off the load")
        end
        if hydOil > 0.85 then
            warnEvery("hydoil", 20, "Hydraulic oil hot: ease off")
        end
        if lugFor > 4 then
            warnEvery("lug", 15, "Engine lugging: drop a range or slow down")
        end
    end
    if estop then lastWarnAt = now end

    -- the switches and the stringline's offset, on their hidden dials for the render script
    local a = (sw.lights and 1 or 0) + (sw.beacon and 2 or 0) + (sw.work_lights and 4 or 0) + (vibrOn and 8 or 0)
    local bsw = (sw.mist and 1 or 0) + (estop and 2 or 0) + (stringOn and 4 or 0)
    dial(switchARam, "switch_a", a * 4)
    dial(switchBRam, "switch_b", bsw * 4)
    dial(stringRam, "string_off", 30 + math.clamp(strOff * 100, -30, 30))
    for _, n in TOGGLES do was[n] = sw[n] end

    -- the cab tablet's lamps (render script): paving on, grade lock, transport and a warning, as bits on the
    -- hidden status dial, 4 degrees a step, the way the steering mode rides its own dial
    local warnLit = now - lastWarnAt < 3
    local bits = (paveOn and 1 or 0) + (lockOn and 2 or 0) + (transport and 4 or 0) + ((warnLit or behind) and 8 or 0)
    dial(statusRam, "status", bits * 4)

    logWait -= dt
    if logWait <= 0 then
        logWait = 5
        if paving then
            log(string.format("paving: speed %.2f m/s, %d cells laid, %.1f m3, %d dug, queues %d / %d / %d, concrete %s, gain %.2f, %d skipped, %d joints",
                speed, cellsLaid, laidM3, cellsDug, #frontQ - frontHead + 1, #rearQ - rearHead + 1, #jointQ - jointHead + 1,
                tostring(concreteId), gain, skipped, jointsCut))
        end
    end
end

-- ======================================================================
-- Fuel (multiplayer-safe), added after the machine's own step script above, which is
-- unchanged: the step it defines last is wrapped here.
--
-- The level lives in the hidden hinge "fuel_level" (-88 deg empty, +88 full): the game
-- saves every hinge and sends it to every player, so the level survives saves, joins
-- and a change of driver. This script keeps a litre count, starts it from the hinge and
-- moves the hinge to match (the pump moves it only while the engine runs, which is the
-- only time the level changes). Empty: the engine stalls (with the fuel_stall code mod,
-- below), and the work hydraulics lock either way.
-- With tune.fuel_log on, a line goes to modloader.log every 10 s while the level
-- changes, and on every refuel, empty tank and first reading.
-- ======================================================================
local FUEL_LABEL = "Concrete Paver"
local FUEL_EMPTY_DEG, FUEL_FULL_DEG = -88, 88
local fuelRam = machine.ram("fuel_ram")
local fuelBody = machine.body("hull")
local fuelLock = {}
for _, n in { "mould_ram" } do
    local ok, r = pcall(machine.ram, n)
    if ok then table.insert(fuelLock, r) end
end
local fuelL: number? = nil
local fuelWarn = 100
local fuelWasSeated = false
local fuelRefuelling = false
local fuelWasHolding = false
local fuelStationCheck = 0
local fuelNearStation = false
local fuelLogWait = 0
local fuelLogged = -1
local fuelLph = 0

local function fuelLog(text: string)
    if tune.fuel_log >= 0.5 and loader ~= nil and loader.log ~= nil then
        pcall(loader.log, "fuel " .. FUEL_LABEL .. ": " .. text)
    end
end

local function fuelLitresAt(deg: number): number
    local share = (deg - FUEL_EMPTY_DEG) / (FUEL_FULL_DEG - FUEL_EMPTY_DEG)
    return math.clamp(share, 0, 1) * tune.tank_l
end

local function fuelDegFor(l: number): number
    return FUEL_EMPTY_DEG + (FUEL_FULL_DEG - FUEL_EMPTY_DEG) * math.clamp(l / tune.tank_l, 0, 1)
end

local function fuelPct(l: number): number
    return math.floor(100 * l / tune.tank_l + 0.5)
end

local function fuelAtStation(dt: number): boolean
    if world == nil or world.nearest == nil then
        return tune.refuel_anywhere_without_loader >= 0.5
    end
    fuelStationCheck -= dt
    if fuelStationCheck <= 0 then
        fuelStationCheck = 0.5
        local ok, name, dist = pcall(world.nearest, fuelBody:position(), "forward_station")
        fuelNearStation = ok and name ~= nil and dist ~= nil and dist <= tune.station_m
    end
    return fuelNearStation
end


-- Engine stall, with the fuel_stall code mod (mods\fuel_stall next to dirttown.exe, and
-- extended luau = true): empty, the engine stalls the way the game stalls a flooded one,
-- on every player's game, and stays off till there is fuel. Refuel works with it off:
-- hold Refuel at the station, or anywhere for tune.can_s seconds to pour a jerry can of
-- tune.can_l litres. Let go and the engine cranks again. Without that mod the work
-- hydraulics lock instead, as before.
local fuelNative = loader ~= nil and loader.fuel_stall ~= nil
local fuelStalled = false
local fuelCanHeld = 0
local fuelCanDone = false

-- Refuel held by the driver: the Refuel control while the engine runs; with it off that
-- control reads 0, so the fuel_stall mod's refuel key, on the driver's own game only.
local function fuelRefuelHeld(engine: boolean, seated: boolean, pos): boolean
    if not seated then return false end
    if engine then return machine.lever("refuel") > 0.5 end
    if not fuelNative or loader.fuel_key == nil or loader.controlled == nil or loader.player_pos == nil then
        return false
    end
    local okc, driving = pcall(loader.controlled)
    if not okc or driving == nil then return false end
    local okp, me = pcall(loader.player_pos)
    if not okp or me == nil or (me.x - pos.x) ^ 2 + (me.y - pos.y) ^ 2 + (me.z - pos.z) ^ 2 > 144 then
        return false
    end
    local ok, down = pcall(loader.fuel_key)
    return ok and down == true
end

-- Hold the engine off while the tank is empty; crank it once there is fuel and Refuel is
-- let go. Returns the litres after any jerry can.
local function fuelStallStep(litres: number, engine: boolean, holding: boolean, atStation: boolean,
                             dt: number, say: (string) -> ()): number
    if not fuelNative then return litres end
    -- the jerry can: engine stalled, away from the station
    if fuelStalled and not engine and holding and not atStation and litres < tune.tank_l then
        if not fuelCanDone then
            if fuelCanHeld == 0 then say("Pouring the jerry can...") end
            fuelCanHeld += dt
            if fuelCanHeld >= tune.can_s then
                local add = math.min(tune.can_l, tune.tank_l - litres)
                litres += add
                fuelCanDone = true
                say(string.format("Jerry can: +%d L. Let go to start", math.floor(add + 0.5)))
                fuelLog(string.format("jerry can: +%.1f L, now %.1f L", add, litres))
            end
        end
    else
        if fuelCanHeld > 0 and not fuelCanDone and holding == false and fuelStalled then
            say("Hold Refuel longer to pour the can")
        end
        fuelCanHeld = 0
        if not holding then fuelCanDone = false end
    end
    if litres <= 0 then
        local ok, done = pcall(loader.fuel_stall, true)
        if ok and done == true and not fuelStalled then
            fuelStalled = true
            fuelLog("empty: engine stalled")
        end
    elseif fuelStalled then
        if engine then
            fuelStalled = false
            fuelLog(string.format("engine running again on %.1f L", litres))
        elseif not holding then
            pcall(loader.fuel_stall, false)
        end
    end
    return litres
end

local function fuelStep(dt: number)
    if fuelL == nil then
        local l = fuelLitresAt(machine.joint("fuel_level") or FUEL_FULL_DEG)
        fuelL = l
        local p = fuelPct(l)
        fuelWarn = if l <= 0 then 0 elseif p <= 10 then 10 elseif p <= 25 then 25 else 100
        fuelLog(string.format("read %.1f of %d L (%d%%) from the tank hinge", l, tune.tank_l, p))
    end
    local litres = fuelL :: number
    local engine = machine.running()
    local seated = machine.occupied()

    -- Burn: idle to full by how hard the engine works.
    fuelLph = 0
    if engine and litres > 0 then
        fuelLph = (tune.idle_lph + (tune.full_lph - tune.idle_lph) * machine.load()) * tune.burn_x
        litres = math.max(0, litres - fuelLph * dt / 3600)
        if litres <= 0 then fuelLog("empty: work hydraulics locked") end
    end

    -- Refuel: standing still, at a forward station, holding Refuel (engine running, or
    -- stalled with the fuel_stall mod).
    local holding = fuelRefuelHeld(engine, seated, fuelBody:position())
    if holding and not fuelWasHolding then
        if litres >= tune.tank_l then
            machine.toast("Tank full")
        elseif math.abs(machine.speed()) >= 0.5 then
            machine.toast("Stop the machine to refuel")
        elseif not fuelAtStation(dt) and not fuelStalled then
            machine.toast("Drive to the forward station to refuel")
            fuelLog("refuel asked away from a forward station")
        end
    end
    fuelWasHolding = holding
    local filling = holding and litres < tune.tank_l
        and math.abs(machine.speed()) < 0.5 and fuelAtStation(dt)
    if filling then
        if not fuelRefuelling then
            machine.toast("Refuelling...")
            fuelLog(string.format("refuelling from %.1f L", litres))
        end
        litres = math.min(tune.tank_l, litres + tune.refuel_lps * dt)
        if litres >= tune.tank_l then machine.toast("Tank full") end
    elseif fuelRefuelling then
        machine.toast(string.format("Fuel %d%%", fuelPct(litres)))
        fuelLog(string.format("refuelled to %.1f L", litres))
    end
    fuelRefuelling = filling
    litres = fuelStallStep(litres, engine, holding, fuelAtStation(dt), dt, machine.toast)
    fuelL = litres

    -- Move the hinge to the level.
    local err = fuelDegFor(litres) - (machine.joint("fuel_level") or FUEL_FULL_DEG)
    if engine and math.abs(err) > 0.02 then
        fuelRam:ask(math.clamp(err * 8 / fuelRam:rate(), -1, 1), 1)
    else
        fuelRam:ask(0, 1)
    end

    -- Tell the driver.
    local p = fuelPct(litres)
    if seated and not fuelWasSeated then
        machine.toast(string.format("Fuel %d%%", p))
    end
    fuelWasSeated = seated
    if p > 25 then fuelWarn = 100 end
    if seated then
        if litres <= 0 and fuelWarn > 0 then
            machine.toast(if fuelNative then "Out of fuel: stalled. Hold Refuel for the jerry can"
                else "Out of fuel: hydraulics locked. Refuel at the station")
            fuelWarn = 0
        elseif litres > 0 and p <= 10 and fuelWarn > 10 then
            machine.toast("Fuel 10%: refuel soon")
            fuelWarn = 10
        elseif p <= 25 and p > 10 and fuelWarn > 25 then
            machine.toast("Fuel 25%")
            fuelWarn = 25
        end
    end

    -- The log line.
    fuelLogWait -= dt
    if fuelLogWait <= 0 then
        fuelLogWait = 10
        local key = math.floor(litres * 10 + 0.5)
        if key ~= fuelLogged then
            fuelLogged = key
            fuelLog(string.format("%.1f of %d L (%d%%), burning %.0f L/h, engine %s, seat %s%s",
                litres, tune.tank_l, p, fuelLph, if engine then "on" else "off",
                if seated then "taken" else "empty", if filling then ", refuelling" else ""))
        end
    end
end

local fuelOriginalStep = step
function step(dt)
    fuelOriginalStep(dt)
    fuelStep(dt)
    -- Empty: these asks come after the machine's own, so they stand.
    if fuelL ~= nil and (fuelL :: number) <= 0 then
        for _, r in fuelLock do r:ask(0, 1) end
    end
end
