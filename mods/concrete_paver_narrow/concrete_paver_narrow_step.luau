-- Concrete Paver: the paving (step script, on the game that simulates the machine: whoever drives it).
--
-- v21 (multiplayer): only the host's game may edit the site, and this script runs on the driver's, so the ground
-- work described below (dig, concrete, grooves, the concrete search) now runs in the render script, on the host's
-- game, for whoever drives. This script keeps the controls, the grade lock and auto grade, the switches, the
-- warnings and the job stats (the stats now worked out from the slab's length, width and thickness), and sends
-- what the host needs on the hidden dials (paving on, transport, e-stop, the grooves switch).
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
local LAY_Z = -5.35                                  -- the pan's trailing edge
local CUT_Z = -3.05                                   -- the spreader plow
local LIFT_MIN = -0.60                               -- the mould lift's lowest (concrete_paver.toml)
local PAVE_LIFT = 0.24                               -- the highest the mould paves from (paving stops at 0.25)
local MILESTONE_M = 25                               -- a toast every this many metres of slab
local JOINT_DELAY = 180                              -- ticks after the pan passes before a joint is cut (~3 s)
local CANDIDATES = { 7, 8, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15, 0 }

local hull = machine.body("hull")
local mouldRam = machine.ram("mould_ram")
local steerMode = 0
local MODE_NAMES = { "Steering: all pods", "Steering: front pods", "Steering: rear pods", "Steering: crab" }
local hasTerrain = terrain ~= nil and terrain.fill ~= nil and terrain.dig ~= nil and terrain.height ~= nil

local concreteId: number? = nil
local probing = false
local probeNext = 1
local probeRound = 0
local probes = {}
local frontDone, rearDone = {}, {}
local doneCount = 0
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

-- the grade hold and widening: one table, the script is near Luau's limit of 200 locals
local kit = { hold = machine.grade("hold"), sw = machine.value("sw"), slope = machine.value("kit_slope"),
    engaged = false, widen = false, side = 0, new = 0, err = 0, look = 0, logged = 0,
    mode = 0, lean = 0, working = 0, guide = 0, owed = 0, lastMean = 0, lastLift = 0, cruise = false, lost = 0, lapLook = 0, lapRow = 0, laps = {}, lapLogged = 0,
    work = machine.value("kit_work"), fin = nil :: number?, ended = false, wasOn = false, bare = 0, none = false,
    why = "no concrete going down", armSide = 0, armLost = 0 }

local function log(...)
    if tune.log >= 0.5 and loader ~= nil and loader.log ~= nil then
        pcall(loader.log, "concrete_paver_narrow:", ...)
    end
end

local function note(...)          -- always written: the concrete search, rare and worth seeing
    if loader ~= nil and loader.log ~= nil then
        pcall(loader.log, "concrete_paver_narrow:", ...)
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

-- Whether the ground under a point of the pan (lx left of the middle, lz ahead) is concrete, and its height.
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
        local a, ha = kit.slabAt(side * 1.15, -4.1)
        if not a then return false, 0 end
        local b, hb = kit.slabAt(side * 0.85, -4.1)
        return b, (ha + hb) / 2
    end
    local side = if kit.side ~= 0 then kit.side else 1
    local found, h = edge(side)
    if not found then
        side = -side
        found, h = edge(side)
    end
    -- v43: all of it on old slab: there is nothing to widen here. A patch crossed while paving is let pass for 4 s
    local all = found
    if all then
        for k = -3, 3 do
            if not kit.slabAt(k * 0.38, -4.1) then all = false break end
        end
    end
    kit.fullFor = if all then (kit.fullFor or 0) + 0.2 else 0
    if all and (kit.full or kit.fullFor > (if kit.side ~= 0 and kit.wasOn then 4 else 0.5)) then
        kit.side = 0
        kit.fullTurn = if kit.fullTurn == 1 then -1 else 1
        local ends = kit.fullEnds or {}
        kit.fullEnds = ends
        local s, off = kit.fullTurn, false
        for k = 0, 20 do
            if not kit.slabAt(s * (1.6 + k * 0.5), -4.1) then
                ends[s], off = k * 0.5 + 2.3, true
                break
            end
        end
        if not off then ends[s] = 99 end
        local l, r = ends[1] or 99, ends[-1] or 99
        kit.full = if ends[1] == nil or ends[-1] == nil then "Pan all on old slab"
            elseif math.min(l, r) > 90 then "Pan all on old slab: drive to its edge to widen"
            else string.format("Pan all on old slab: steer %s %.1f m to widen", if l <= r then "left" else "right", math.min(l, r))
        if machine.occupied() and ends[1] ~= nil and ends[-1] ~= nil then warnEvery("full", 12, kit.full) end
        return
    end
    if not all then kit.full, kit.fullEnds = nil, nil end
    if not found then
        kit.side = 0
        return
    end
    local _, y, _ = toWorld(side * 1.0, panY(), -4.1)
    kit.err = h - y
    local old = 0.5
    while old < 2.5 do
        if not kit.slabAt(side * (1.3 - old), -4.1) then break end
        old += 0.25
    end
    if old >= 1.15 then
        -- between the middles of the two squares of ground it reads
        local function spot(at: number): (number?, number)
            local x, _, z = toWorld(side * at, panY(), -2.70)
            x, z = (x // tune.cell + 0.5) * tune.cell, (z // tune.cell + 0.5) * tune.cell
            local top, p, r = terrain.height(x, z), hull:position(), hull:right()
            if top == nil or materialAt(x, top - 0.05, z) ~= "concrete" then return nil, 0 end
            return top, -((x - p.x) * r.x + (z - p.z) * r.z)
        end
        local h1, l1 = spot(1.15)
        local h2, l2 = spot(1.3 - old + 0.35)
        if h1 ~= nil and h2 ~= nil and math.abs(l1 - l2) > 0.3 then
            local now_ = math.clamp(100 * (h1 - h2) / (l1 - l2), -8, 8)
            kit.lapLean = if kit.lapLean == nil then now_ else kit.lapLean + (now_ - kit.lapLean) * 0.1
        end
    end
    kit.new = math.max(0, 2.7 - old)
    if side ~= kit.side and not all then
        kit.side = side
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
    if kit.widen and hasTerrain then kit.findSlab(dt) else kit.side, kit.full, kit.fullEnds, kit.fullFor = 0, nil, nil, 0 end
    local mode, slope = 0, 0
    if kit.widen then
        mode = 2
    elseif kit.engaged then
        mode = 1
        local _, cross = slopes()
        slope = math.clamp(cross - 100 * kit.hold:cross_error() / 2.7, -12, 12)
        kit.logged -= dt
        if kit.logged <= 0 then
            kit.logged = 5
            log(string.format("grade hold: pan to rise %.3f m, machine's cross slope %.2f%%, cross error %.3f m, slab's %.2f%%",
                kit.hold:error(), cross, kit.hold:cross_error(), slope))
        end
    end
    kit.mode, kit.lean = mode, slope
    kit.slope:set(slope)
    if byHand or transport then return nil end
    if mode == 2 then return if kit.side ~= 0 then kit.err else nil end
    if mode == 1 then return kit.hold:error() end
    return nil
end

-- Pave off while the slab is going down: the plow (2.3 m ahead of the pan's trailing edge) stops cutting there, and the
-- concrete goes on until the pan has passed that place, so no hole is left. Returns whether concrete is still wanted.
local FINISH_M = 2.7
function kit.finish(dt: number, paveOn: boolean, transport: boolean, estop: boolean, lift: number): boolean
    kit.ended = false
    if paveOn or estop then
        kit.fin = nil
    elseif kit.wasOn and pour.on and pour.dist > 0.05 and not kit.none and not transport and lift < 0.25 then
        kit.fin = 0
        machine.toast(if kit.cruise then "Finishing: filling the hole, then cruise stops"
            else string.format("Finishing: drive on %.1f m to fill the hole", FINISH_M))
        log("finishing: no more cutting")
    end
    kit.wasOn = paveOn
    if kit.fin ~= nil then
        kit.fin += machine.forward_speed() * dt
        if transport or lift >= 0.25 then
            machine.toast("Mould up: the end of the cut is left open")
            log(string.format("finishing broken off, %.2f m of %.1f done", kit.fin, FINISH_M))
            kit.fin = nil
        elseif kit.fin >= FINISH_M then
            kit.fin = nil
            kit.ended = true
            log("finished: the hole is filled")
        end
    end
    kit.working = if paveOn and not transport then 2 elseif kit.fin ~= nil then 1 else 0
    return paveOn or kit.fin ~= nil
end

-- The pour's watch. Rows of spots across the pan, noted at WATCH_Z ahead and checked once they lie past WATCH_BACK.
function kit.noPour(): string
    local guest = loader ~= nil and loader.is_host ~= nil and not loader.is_host()
    return if guest then "Host's game stopped pouring: stop and order a new paver" else "No concrete going down: stop and order a new paver"
end
kit.watch = { rows = table.create(32, false), head = 1, tail = 0, due = 1, dusty = 0, turn = 0, gone = 0, miss = table.create(7, 0), alive = 0, idle = 0, last = "", seen = 0, bad = 0 }
local WATCH_Z, WATCH_BACK, WATCH_EVERY = -1.7, LAY_Z - 3.0, 0.5
function kit.pourWatch(laying: boolean, paving: boolean, metres: number)
    local w = kit.watch
    if not laying then
        if w.tail >= w.head or w.seen > 0 then
            if w.seen > 0 then log(string.format("pour watch: %d spots looked at, %d missed, %d dusty edges", w.seen, w.bad, w.dusty)) end
            for i = 1, 32 do w.rows[i] = false end
            for i = 1, 7 do w.miss[i] = 0 end
            w.alive = 0
            w.head, w.tail, w.due, w.dusty, w.gone, w.idle, w.seen, w.bad, w.last = 1, 0, 1, 0, 0, 0, 0, 0, ""
        end
        return
    end
    if not paving then return end                    -- stood still for a moment: the rows are kept
    w.gone += math.max(0, metres)
    if w.gone >= WATCH_EVERY and not kit.past and w.tail - w.head + 1 < 32 then
        w.gone = 0
        local row = table.create(35, 0)              -- x, z and the height of each, below zero 1000 where it was concrete
        for i = 1, 7 do
            local x, _, z = toWorld((i - 4) * 0.38, 0, WATCH_Z)
            local h = terrain.height(x, z)
            row[i * 3 - 2], row[i * 3 - 1] = x, z
            row[i * 3] = if h == nil then 1e6 elseif materialAt(x, h - 0.05, z) == "concrete" then h - 1e4 else h
        end
        w.tail += 1
        w.rows[(w.tail - 1) % 32 + 1] = row
        return
    end
    if w.head > w.tail then return end
    local p, fw, r = hull:position(), hull:forward(), hull:right()
    if w.due <= w.tail then                         -- v39: where each spot lies across the pan as the pan's line passes the row
        local d = w.rows[(w.due - 1) % 32 + 1]
        if (d[10] - p.x) * fw.x + (d[11] - p.z) * fw.z <= LAY_Z then
            for i = 1, 7 do d[21 + i] = -((d[i * 3 - 2] - p.x) * r.x + (d[i * 3 - 1] - p.z) * r.z) end
            w.due += 1
        end
    end
    if w.due > w.head then                          -- one row a tick: which spots are concrete, before the crawlers throw dirt on them
        w.turn = if w.turn + 1 < w.due and w.turn >= w.head then w.turn + 1 else w.head
        local d = w.rows[(w.turn - 1) % 32 + 1]
        for i = 1, 7 do
            if d[28 + i] == 0 then
                local h = terrain.height(d[i * 3 - 2], d[i * 3 - 1])
                if h ~= nil and materialAt(d[i * 3 - 2], h - 0.05, d[i * 3 - 1]) == "concrete" then d[28 + i] = 1 end
            end
        end
    end
    if w.due <= w.head then return end
    local row = w.rows[(w.head - 1) % 32 + 1]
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
        if h ~= nil and was < 1e5 and math.abs(row[21 + i]) < 1.2 then       -- in a turn or crab the pan misses the outer ones
            local old = was < -5e3
            local h0 = if old then was + 1e4 else was
            local concrete = materialAt(x, h - 0.05, z) == "concrete"
            local _, y, _ = toWorld(lx, panY(), lz)
            w.seen += 1
            if not concrete and row[28 + i] == 1 then
                concrete = true                      -- v39: it was, and has dirt on it now
                w.dusty += 1
            end
            if math.abs(h - h0) > 0.01 and math.abs(y - h) < 0.15 or concrete and not old then alive += 1 end
            if not concrete or old and not kit.widen and math.abs(h - h0) <= 0.01 and y - h > 0.10 then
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

-- v40: a widening pour past the old slab's end (looked for 1.0 m ahead). Rows on the ground beyond it are let go, no new
-- ones are noted; those before it are still judged. Returns whether it is past it.
function kit.pastEnd(laying: boolean, paveOn: boolean): boolean
    if not laying or not kit.widen or (paveOn and kit.side ~= 0) then
        kit.past = false
    elseif paveOn and not kit.past then
        kit.past = true
        local w = kit.watch
        local p, fw = hull:position(), hull:forward()
        while w.tail >= w.head and w.tail >= w.due do
            local d = w.rows[(w.tail - 1) % 32 + 1]
            if (d[10] - p.x) * fw.x + (d[11] - p.z) * fw.z <= -4.1 then break end
            w.rows[(w.tail - 1) % 32 + 1] = false
            w.tail -= 1
        end
    end
    return kit.past == true
end

-- Is there concrete behind the pan? After 3 m of paving and 1.5 m with none, the host's game is not laying any.
function kit.check(paving: boolean, metres: number)
    if not paving then return end
    local found = false
    local z0 = LAY_Z - (if loader ~= nil and loader.is_host ~= nil and not loader.is_host() then 3.0 else 1.2)
    for k = -1, 1 do
        if kit.slabAt(if kit.widen then -kit.side * (0.6 + 0.4 * k) else k * 0.5, z0) then found = true break end
    end
    if found then
        kit.bare, kit.none = 0, false
    elseif pour.dist > 1.8 - (z0 - LAY_Z) then
        kit.bare += metres
        if kit.bare > 1.5 then
            local x, y, z = toWorld(if kit.widen then -kit.side * 0.7 else 0, panY(), z0)
            local h = terrain.height(x, z)
            local name = if h ~= nil then materialAt(x, h - 0.05, z) else nil
            if h ~= nil and y - h > 0.95 then
                -- a creek or a hole: the host's game pours a metre deep at most
                kit.none, kit.why = true, "ground too low"
                warnEvery("low", 8, string.format("Ground %.1f m too low here: fill it first", y - h))
            elseif h ~= nil and name ~= nil and math.abs(y - h) < 0.2 and (kit.bare < 8 or kit.watch.alive > 0) and kit.watch.idle < 1.5 then
                -- up to the pan's height and still no concrete on top: poured, and it did not take
                warnEvery("loose", 10, "Concrete isn't taking on this " .. name)
            else
                kit.none, kit.why = true, "no concrete going down"
                warnEvery("bare", 10, kit.noPour())
            end
        end
    end
end

-- v36: the script is the whole drive, as the cold planer's: it leads the machine up to the speed asked and down again,
-- pushing or holding back as it must within what 600 kW can push at that speed, and stands on the brake once stopped.
kit.pedal, kit.parked, kit.revs = machine.value("pedal"), machine.value("hold_brake"), machine.value("revs")
kit.crawlers = { { 1, 1.7, machine.value("crawler_fl") }, { -1, 1.7, machine.value("crawler_fr") }, { 1, -1.7, machine.value("crawler_rl") }, { -1, -1.7, machine.value("crawler_rr") } }
kit.bend, kit.crab = 0, 0
kit.led, kit.push, kit.standing, kit.said = 0, 0, true, 0
local TOP_SPEED = 5.6                              -- m/s at a range share of 1: 20 km/h
local FULL_SPEED = 1.25                            -- m/s up to which the engine can give the whole 480 kN
local BACK_MOST = 0.35                             -- the share of the push it holds back with
function kit.go(want: number, range: number, busy: boolean, dt: number)
    local v = machine.forward_speed()
    local running = machine.running()
    kit.revs:set(if not running then 0 elseif busy or want ~= 0 or math.abs(v) > 0.1 then ({ 0.62, 0.85, 1, 1 })[range] else 0)
    if machine.lever("brake") > 0.05 or not running then
        -- the brake's own row does the braking; a dead engine holds the machine back
        kit.led, kit.push, kit.standing = v, 0, math.abs(v) < 0.15
        kit.pedal:set(0)
        kit.parked:set(if kit.standing then 1 elseif running then 0 else 0.5)
        return
    end
    local quick = if range == 4 then 1.5 else 0.8  -- m/s2, gently while the pan may be down
    if math.abs(want) < math.abs(kit.led) then quick = if range == 4 or math.abs(v) > 1.2 then 2.5 else 0.8 end
    kit.led += math.clamp(want - kit.led, -quick * dt, quick * dt)
    kit.led = math.clamp(kit.led, v - 1, v + 1)
    kit.standing = want == 0 and math.abs(kit.led) < 0.03 and (kit.standing or math.abs(v) < 0.08)
    if kit.standing then
        kit.push = 0
        kit.pedal:set(0)
        kit.parked:set(1)
        return
    end
    kit.parked:set(0)
    local able = math.min(1, FULL_SPEED / math.max(math.abs(v), 0.01))
    local fore = if v < -0.05 then BACK_MOST else able
    local back = if v > 0.05 then BACK_MOST else able
    local err = kit.led - v
    kit.push = math.clamp(kit.push + err * dt * 1.2, -back, fore)
    local pedal = math.clamp(err * 0.5 + kit.push, -back, fore)
    kit.pedal:set(pedal)
    kit.said -= dt
    if range == 4 and kit.said <= 0 then
        kit.said = 5
        log(string.format("travel: %.1f km/h of %.1f asked, push %.0f of %.0f kN, slope %.0f%%", v * 3.6, want * 3.6, pedal * 200, fore * 200, hull:forward().y * 100))
    end
end

-- The steering: every crawler points round one turning centre, so the inner ones turn much farther than the outer ones. The
-- innermost goes to 60 degrees with the mould up and to 35 with it down; at speed no more than 3.5 m/s2 across.
function kit.steer(lift: number, dt: number)
    local s = -machine.lever("steer")              -- the control's right end is its positive one
    local down = lift < 0.25
    local cap = if down then 50 else 60
    local ahead = if steerMode == 1 then 1.7 elseif steerMode == 2 then -1.7 elseif down then -LAY_Z else 0      -- the pair that is not steered: the centre is beside it
    local most = 1 / (1.0 + (1.7 + math.abs(ahead)) / math.tan(math.rad(cap)))
    local v = machine.forward_speed()
    most = math.min(most, 3.5 / math.max(v * v, 0.01))
    kit.bend += math.clamp((if steerMode == 3 then 0 else s * most) - kit.bend, -0.1 * dt, 0.1 * dt)
    kit.crab += math.clamp((if steerMode == 3 then s * math.min(cap, 45) else 0) - kit.crab, -30 * dt, 30 * dt)
    for _, c in kit.crawlers do
        local deg = math.deg(math.atan((c[2] + ahead) * kit.bend / (1 - c[1] * 1.0 * kit.bend))) + kit.crab
        c[3]:set(math.clamp(deg / 60, -1, 1))
    end
end

-- Cruise: full ahead in the range picked (X), the driver steers. It lets go for the brake, reverse, the emergency stop,
-- an empty seat, a stopped engine, range 4 with Pave on, and a widening pour that has lost the old slab.
function kit.travel(dt: number, paveOn: boolean, laying: boolean, estop: boolean)
    local throttle = machine.lever("throttle")
    local share = machine.lever("range")
    local range = if share < 0.05 then 1 elseif share < 0.13 then 2 elseif share < 0.5 then 3 else 4
    kit.lost = if paveOn and kit.widen and kit.side == 0 then kit.lost + dt else 0
    local stop: string? = nil
    if estop then stop = "emergency stop"
    elseif not machine.running() then stop = "engine stopped"
    elseif not machine.occupied() then stop = "seat empty"
    elseif machine.lever("brake") > 0.1 then stop = "brake"
    elseif throttle < -0.1 then stop = "reverse"
    elseif laying and range == 4 then stop = "range 4 is too fast to pave"
    elseif kit.ended then stop = "slab finished"
    elseif kit.none then stop = kit.why
    elseif kit.lost > 0.6 then stop = if kit.full then "pan all on old slab" else "no old slab under the pan" end
    local pressed = machine.occupied() and machine.pressed("cruise")
    if kit.cruise and (pressed or stop ~= nil) then
        kit.cruise = false
        local text = if stop ~= nil then "Cruise off: " .. stop else "Cruise off"
        if machine.occupied() then machine.toast(text) end
        log(text)
    elseif pressed then
        if stop ~= nil then
            machine.toast("No cruise: " .. stop)
        else
            kit.cruise = true
            machine.toast(string.format("Cruise on, range %d (X, brake or reverse to stop)", range))
            log(string.format("cruise on, range %d", range))
        end
    end
    local ask = if kit.cruise then 1 elseif math.abs(throttle) < 0.03 then 0 else math.clamp(throttle, -1, 1)
    kit.go(ask * share * TOP_SPEED, range, laying, dt)
end

-- How far the old slab reaches in under the pan from one end of it (side 1 left, -1 right) on a line lz ahead, in
-- metres; under 0 it lies that far outside the pan; nil: none within 3 m of it.
function kit.lapAt(side: number, lz: number): number?
    local function old(o: number): boolean
        return (kit.slabAt(side * (1.35 - o), lz))
    end
    local a, b                       -- a on the old slab, b off it
    if old(0.1) then
        a, b = 0.1, 0.6
        while old(b) do
            if b > 2.4 then return 2.7 end
            a, b = b, b + 0.5
        end
    else
        a, b = -0.4, 0.1
        while not old(a) do
            if a < -2.8 then return nil end
            a, b = a - 0.5, a
        end
    end
    for _ = 1, 5 do
        local m = (a + b) / 2
        if old(m) then a = m else b = m end
    end
    return (a + b) / 2
end

-- Widening: a pin on the ground ahead of the pan where the old slab's edge should run, 2 m in from the pan's end, with
-- the overlap there now. Pins on both sides until the old slab is found. Drawn on this player's screen only.
-- (the two guide arms with their chains: kit.guides, after dial)
function kit.pins(dt: number, paveOn: boolean)
    if loader == nil or loader.marker == nil or not hasTerrain then return end
    if not kit.widen or not machine.occupied() then
        if kit.pinned then
            kit.pinned = false
            for _, s in { 1, -1 } do pcall(loader.marker, "paver_edge_" .. s, nil) end
        end
        kit.laps = {}
        return
    end
    kit.pinned = true
    kit.lapLook -= dt
    if kit.lapLook <= 0 then
        kit.lapLook = 0.1
        kit.lapRow = kit.lapRow % 4 + 1
        for _, s in { 1, -1 } do
            local rows = kit.laps[s] or {}
            kit.laps[s] = rows
            -- false: looked and none there
            rows[kit.lapRow] = if kit.side == -s then false else (kit.lapAt(s, 4.35 + 0.25 * kit.lapRow) or false)
        end
    end
    local lap = {}
    for _, s in { 1, -1 } do
        local n, sum = 0, 0
        for _, v in kit.laps[s] or {} do
            if v then n += 1 sum += v end
        end
        if n >= 2 then lap[s] = sum / n end
    end
    local side = kit.side
    if side == 0 and (lap[1] == nil) ~= (lap[-1] == nil) then side = if lap[1] ~= nil then 1 else -1 end
    for _, s in { 1, -1 } do
        local id = "paver_edge_" .. s
        if side == -s then
            pcall(loader.marker, id, nil)
        else
            local x, y, z = toWorld(s * 0.35, panY(), 4.9)
            local text = kit.full or "Old slab's edge here"
            if side == s then
                local v = lap[s]
                if v == nil then
                    text = "No old slab ahead"
                else
                    local d = 1 - v                  -- toward the old slab when over 0
                    local turn = if (d > 0) == (s > 0) then "left" else "right"
                    local way = if math.abs(d) <= 0.3 then "OK" else string.format("steer %s %.1f m", turn, math.abs(d))
                    text = if v < 0 then string.format("Old slab %.1f m outside, %s", -v, way)
                        else string.format("Overlap %.1f m, %s", v, way)
                    if paveOn and kit.side ~= 0 and machine.forward_speed() > 0.01 and (v < 0.4 or v > 1.8) then
                        warnEvery("lap", 10, text)
                    end
                    kit.lapLogged -= dt
                    if kit.lapLogged <= 0 then
                        kit.lapLogged = 5
                        log(string.format("overlap ahead %.2f m, old slab %s", v, s > 0 and "left" or "right"))
                    end
                end
            end
            pcall(loader.marker, id, x, terrain.height(x, z) or y, z, text, 0.5)
        end
    end
end

-- Auto grade: with the grade lock on, the mould ram brings the pan's trailing edge to the locked level.
local function autoGrade(lift: number, rise: number?)
    if rise ~= nil then
        local want = lift + rise
        if not kit.widen and (want < LIFT_MIN - 0.02 or want > PAVE_LIFT) then      -- widening, the slab is level with the old one anyway
            warnEvery("reach", 8, string.format("Grade out of the mould's reach (%+.2f m)", rise))
        end
        local go = math.clamp(rise, LIFT_MIN - lift, PAVE_LIFT - lift)
        if math.abs(go) > 0.005 then mouldRam:ask(math.clamp(go / 0.06, -1, 1), 1) end
        return
    end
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

-- The four legs. Auto level holds the machine level across (or at the held grade's slope) and smooths the ground out along it; off,
-- in transport or over 2 m/s they go home. On a slab being widened it lies as the old one does.
kit.legs = { machine.value("leg_fl"), machine.value("leg_fr"), machine.value("leg_rl"), machine.value("leg_rr") }
kit.lev = { front = 0, rear = 0, nose = 0, mean = 0, state = "legs home", roll = nil :: number?, pitch = nil :: number?, slope = nil :: number?, known = false, full = false }
function kit.level(dt: number, on: boolean, lean: number, world: boolean)
    local L, UP, DOWN, ZC = kit.lev, 0.15, 0.45, 1.7
    if not L.known then                       -- loaded or taken over: as the legs stand
        L.known = true
        local at = {}
        for i, v in kit.legs do
            local x = v:get()
            at[i] = if x > 0 then x * UP else x * DOWN
        end
        L.front, L.rear, L.nose = (at[1] - at[2]) / 2, (at[3] - at[4]) / 2, (at[3] + at[4] - at[1] - at[2]) / 2
        L.mean = (at[1] + at[2] + at[3] + at[4]) / 4
    end
    local roll, pitch = -math.deg(math.asin(math.clamp(hull:right().y, -1, 1))), math.deg(math.asin(math.clamp(hull:forward().y, -1, 1)))
    L.roll = if L.roll == nil then roll else L.roll + (roll - L.roll) * math.min(1, dt / 0.1)
    L.pitch = if L.pitch == nil then pitch else L.pitch + (pitch - L.pitch) * math.min(1, dt / 0.2)
    local v = machine.forward_speed()
    local ground = L.pitch - math.deg(math.atan(L.nose / (2 * ZC)))
    L.slope = if L.slope == nil then ground else L.slope + (ground - L.slope) * math.min(1, math.abs(v) * dt / 3.4)
    L.full = false
    if not machine.running() then
        L.state = "legs as they stand"
        return
    end
    local span = (UP + DOWN) / 2 - 0.005
    if on and math.abs(v) < 2 then
        local err, nose = L.roll - lean, L.pitch - (if world then 0 else L.slope)
        if math.abs(nose) > 0.05 then L.nose -= math.clamp(nose * 0.067, -0.2, 0.2) * dt end
        if math.abs(err) > 0.05 then
            local by = math.clamp(err * 0.042, -0.15, 0.15) * dt
            L.full = math.abs(L.rear + by) > span
            L.front += by
            L.rear += by
        end
        local l, r = machine.signal("track_fl.load"), machine.signal("track_fr.load")      -- the front pair shares its load
        local off = if l + r > 20000 then (l - r) / (l + r) else 0
        if math.abs(off) > 0.04 then L.front += off * 0.09 * dt end
        if world and math.abs(nose) > 0.5 and L.stuck then L.full = true end
        L.state = if L.full then "LEGS AT THEIR END" elseif math.abs(err) > 0.3 then "levelling" else "level"
    else
        for _, n in { "front", "rear", "nose" } do L[n] -= math.clamp(L[n], -0.05 * dt, 0.05 * dt) end
        L.state = if L.front == 0 and L.rear == 0 and L.nose == 0 then "legs home" else "legs going home"
    end
    L.front, L.rear = math.clamp(L.front, -span, span), math.clamp(L.rear, -span, span)
    local most = 2 * (span - math.max(math.abs(L.front), math.abs(L.rear)))
    L.stuck = math.abs(L.nose) >= most
    L.nose = math.clamp(L.nose, -most, most)
    L.mean = math.min(0, UP - math.max(math.abs(L.front) - L.nose / 2, math.abs(L.rear) + L.nose / 2))
    local a, b = L.mean - L.nose / 2, L.mean + L.nose / 2
    for i, x in { a + L.front, a - L.front, b + L.rear, b - L.rear } do kit.legs[i]:set(math.clamp(x / (if x > 0 then UP else DOWN), -1, 1)) end
end

-- A line in the driver's window, four times a second
kit.showWait = 0
function kit.tell(id: string, text: string)
    if loader ~= nil then pcall(rgc_diagnostics and rgc_diagnostics.note or loader.show, id, text, 0.5) end
end
function kit.levelText(on: boolean): string
    local L = kit.lev
    return string.format("%s, side %+.1f%%, climb %+.1f%%", if on then L.state else "auto level OFF (I)", 100 * math.tan(math.rad(L.roll or 0)), 100 * math.tan(math.rad(L.pitch or 0)))
end
function kit.driveText(): string
    local share = machine.lever("range")
    return string.format("range %d%s, %.1f m/min, %s", if share < 0.05 then 1 elseif share < 0.13 then 2 elseif share < 0.5 then 3 else 4,
        if kit.cruise then ", CRUISE" else "", machine.forward_speed() * 60, ({ "all steer", "front steer", "rear steer", "CRAB" })[steerMode + 1])
end
-- The switches and lamps for every game's drawing, one number
function kit.pack(code: number)
    kit.sw:set((if code >= 4096 then code - 8192 else code) / 8)
end

local TOGGLES = { "auto_level", "lights", "beacon", "work_lights", "vibrators", "mist", "estop", "stringline", "grooves", "widen" }

local function lever(name: string): boolean
    local ok, v = pcall(machine.lever, name)
    return ok and type(v) == "number" and v >= 0.5
end

-- The engine's load, 0-1, from what this game gives the script.
local function engineLoad(): number
    return math.clamp(math.max(machine.pump_load(), math.abs(kit.pedal:get() * machine.forward_speed()) / FULL_SPEED), 0, 1)
end

function start()
    steerMode = math.round(kit.sw:get() * 8) % 4
    for _, n in TOGGLES do was[n] = lever(n) end
end

-- The guide arms: both swing out when Widen goes on; once the old slab is found only the one over its edge stays out. A slab
-- lost for less than 4 s changes nothing. The chain hangs where the pan's overlap is 2 m.
function kit.guides(dt: number, transport: boolean)
    if kit.side ~= 0 then
        kit.armSide, kit.armLost = kit.side, 0
    else
        kit.armLost += dt
        if kit.armLost > 4 or not kit.widen then kit.armSide = 0 end
    end
    local out = kit.widen and not transport
    kit.guide = if not out then 0 elseif kit.armSide == 0 then 1 elseif kit.armSide > 0 then 2 else 3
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
            steerMode = (steerMode + 1) % 4
            machine.toast(MODE_NAMES[steerMode + 1])
        end
        if transport and machine.joint("mould_lift") < 0.54 then
            mouldRam:ask(1, 1)      -- transport carries the mould right up
        end
    end
    local paveOn = machine.lever("pave") >= 0.5 and not estop
    if sw.auto_level ~= was.auto_level then machine.toast(sw.auto_level and "Auto level off: legs going home" or "Auto level on") end
    if not sw.widen or kit.side == 0 then kit.lapLean = nil end
    kit.level(dt, not sw.auto_level and not transport, math.deg(math.atan((if kit.widen then kit.lapLean or 0 elseif kit.engaged then kit.lean else 0) / 100)), false)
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
    if sw.widen ~= was.widen then
        machine.toast(sw.widen and "Widen on: one side of the pan over the old slab" or "Widen off")
    end
    kit.widen = sw.widen
    local laying = kit.finish(dt, paveOn, transport, estop, lift)      -- paving, or finishing the slab's end
    local rise = kit.follow(dt, transport)
    kit.travel(dt, paveOn, laying, estop)
    kit.steer(lift, dt)
    kit.pins(dt, paveOn)
    kit.guides(dt, transport)
    if machine.occupied() and not transport and machine.running() and not estop and (laying or (rise ~= nil and not kit.widen)) then
        if rise ~= nil then autoGrade(lift, rise) elseif not kit.widen and not kit.engaged then autoGrade(lift) end
    end

    -- all four legs going down together lift the pan: it is brought back by as much
    local hand = math.abs(machine.lever("kit_lift")) > 0.1
    if laying and lift < 0.25 and rise == nil and not lockOn and not hand and not estop then
        kit.owed = math.clamp(kit.owed + kit.lev.mean - kit.lastMean - (lift - kit.lastLift), -0.5, 0.5)
        if math.abs(kit.owed) > 0.005 then mouldRam:ask(math.clamp(kit.owed / 0.06, -1, 1), 1) end
    else
        kit.owed = 0
    end
    kit.lastMean, kit.lastLift = kit.lev.mean, lift

    local speed = machine.forward_speed()
    local paving = laying and not transport and machine.running() and speed > 0.01 and lift < 0.25
    if paving and paveOn and kit.widen and kit.side == 0 then
        paving = false          -- the host's game pours nothing without the old slab to go by
        if not kit.full then warnEvery("noslab", 6, "Widen: no old slab under either side, not pouring") end
    end
    if laying and not wasPaving then
        kit.bare, kit.none = 0, false
        machine.toast(string.format("Paving on: %.1f m x %.2f m", tune.slab_width, tune.slab_thickness))
        log(string.format("paving on: width %.2f, thickness %.2f, lift %.2f", tune.slab_width, tune.slab_thickness, lift))
        pour = { dist = 0, m3 = 0, time = 0, joints = 0, on = true }
        wasSkipped = skipped
    elseif not laying and wasPaving then
        kit.none = false
        log(string.format("paving off: %.1f m, %.1f m3", pour.dist, pour.m3))
        if pour.on and pour.dist >= 1 then
            local loads = pour.m3 / tuneOr("load_m3", 8)
            -- (the game cuts a toast at 64 bytes)
            local joints = pour.joints > 0 and string.format(", %d jt", pour.joints) or ""
            machine.toast(string.format("Pour done: %.1f m, %.1f m3 (%.1f loads)%s, %s",
                pour.dist, pour.m3, loads, joints, clockText(pour.time)))
        end
        pour.on = false
    end
    wasPaving = laying
    if hasTerrain then
        local past = kit.pastEnd(laying, paveOn)
        if past then kit.bare = 0 end
        kit.check(paving and not past, speed * dt)
        kit.pourWatch(laying, paving or past and speed > 0.01 and lift < 0.25, speed * dt)
    end

    -- the job's distance, rate and joints
    local grade, cross = slopes()
    if paving then
        local m3 = speed * dt * (if kit.widen then kit.new else tune.slab_width) * tune.slab_thickness     -- the slab's volume, length by its section
        pour.dist += speed * dt
        pour.time += dt
        pour.m3 += m3
        laidM3 += m3
        paveDist += speed * dt
        rate += (speed * 60 - rate) * math.min(1, dt * 0.5)
        local spacing = tuneOr("joint_spacing", 4.5)
        if sw.grooves and spacing >= 0.5 then
            -- the host's game cuts the grooves; this counts them for the pour's summary
            if nextJointAt <= 0 or nextJointAt > paveDist + spacing then nextJointAt = paveDist + spacing end
            if paveDist >= nextJointAt then
                pour.joints += 1
                jointsCut += 1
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
        if speed > tuneOr("max_pave_speed", 1.2) then
            warnEvery("behind", 8, "Slow down: the slab can't keep up")
        end
    else
        rate += (0 - rate) * math.min(1, dt * 1.5)
    end

    local behind = false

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
        if lugFor > 8 then
            warnEvery("lug", 15, "Engine lugging: drop a range or slow down")
        end
    end
    if estop then lastWarnAt = now end

    kit.showWait -= dt
    if kit.showWait <= 0 and machine.occupied() then
        kit.showWait = 0.25
        local _, y, _ = toWorld(0, panY(), LAY_Z)
        local lift = machine.joint("mould_lift")
        local state = if estop then "EMERGENCY STOP (P)" elseif transport then "TRANSPORT (V)" elseif not hasTerrain then "No paving: Extended Luau is off"
            elseif kit.none and laying then "NO CONCRETE GOING DOWN" elseif kit.fin ~= nil then string.format("FINISHING: %.1f m to go", math.max(0, FINISH_M - kit.fin))
            elseif laying and lift >= 0.25 then "Lower the pan to pave" elseif paving then "PAVING" elseif laying then "Paving on: drive forward" else "Paving off (N)"
        if kit.widen then state ..= if kit.side ~= 0 then string.format(", widening, old slab %s, %.1f m new", kit.side > 0 and "left" or "right", kit.new) else ", widen: no old slab" end
        local set = if kit.widen and kit.side ~= 0 then y + kit.err elseif kit.engaged then y + kit.hold:error() elseif lockOn then lockY else nil
        local off = if set ~= nil then set - y else 0
        kit.tell("concrete_paver", string.format("%s | %s | slab %.2f m wide, %.2f m thick%s | %.1f m, %.1f m3", state,
            if set ~= nil then string.format("grade set %.2f m%s, pan %s", set, if stringOn then " (stringline)" else "", if math.abs(off) < 0.005 then "on it" else string.format("%.1f cm %s", math.abs(off) * 100, off > 0 and "low" or "high"))
                else string.format("no grade set (G), pan at %.2f m", y),
            tune.slab_width, tune.slab_thickness, if math.abs(tuneOr("crown", 0)) > 0.01 then string.format(", crown %.1f%%", tuneOr("crown", 0)) else "", pour.dist, pour.m3))
        kit.tell("concrete_paver_2", string.format("%s | pan %.2f m over the tracks | %s | vibrators %s, mist %s, grooves %s", kit.levelText(not sw.auto_level),
            PAN_Y + lift + 1.60 - kit.lev.mean, kit.driveText(), vibrOn and "on" or "OFF", sw.mist and "on" or "off", sw.grooves and "on" or "off"))
    end
    for _, n in TOGGLES do was[n] = sw[n] end

    -- for every game's drawing, and the host's paving: see tools/paver_legs.py
    local tol = tuneOr("string_tol", 0.04)
    kit.pack(steerMode + 4 * (if not stringOn then 0 elseif strOff > tol then 2 elseif strOff < -tol then 3 else 1) + (sw.lights and 16 or 0) + (sw.beacon and 32 or 0)
        + (sw.work_lights and 64 or 0) + (vibrOn and 128 or 0) + (estop and 256 or 0) + (lockOn and 512 or 0) + ((now - lastWarnAt < 3 or behind) and 1024 or 0) + 2048 * kit.guide)
    local code = kit.mode + (sw.grooves and 3 or 0) + (sw.mist and 6 or 0)
    kit.work:set(if kit.working > 0 then 1 + code + (if kit.working == 2 then 12 else 0) else -code)

    logWait -= dt
    if logWait <= 0 then
        logWait = 5
        if paving then
            log(string.format("paving: speed %.2f m/s, %.1f m, %.1f m3, %d grooves", speed, paveDist, laidM3, jointsCut))
        end
    end
end
