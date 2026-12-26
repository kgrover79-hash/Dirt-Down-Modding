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
        machine.toast(string.format("Paving on: %.1f m x %.2f m", tune.slab_width, tune.slab_thickness))
        log(string.format("paving on: width %.2f, thickness %.2f, lift %.2f", tune.slab_width, tune.slab_thickness, lift))
        pour = { dist = 0, m3 = 0, time = 0, joints = 0, on = true }
        wasSkipped = skipped
    elseif not paveOn and wasPaving then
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
    wasPaving = paveOn

    -- the job's distance, rate and joints
    local grade, cross = slopes()
    if paving then
        local m3 = speed * dt * tune.slab_width * tune.slab_thickness     -- the slab's volume, length by its section
        pour.dist += speed * dt
        pour.time += dt
        pour.m3 += m3
        laidM3 += m3
        paveDist += speed * dt
        rate += (speed * 60 - rate) * math.min(1, dt * 0.5)
        local spacing = tuneOr("joint_spacing", 4.5)
        if sw.grooves and spacing >= 0.5 then
            -- the host's game cuts the grooves; this counts them for the pour's summary, and says when they wait
            if nextJointAt <= 0 or nextJointAt > paveDist + spacing then nextJointAt = paveDist + spacing end
            if paveDist >= nextJointAt then
                local f = hull:forward()
                local len = math.max(1e-6, math.sqrt(f.x * f.x + f.z * f.z))
                local lim = math.cos(math.rad(12))
                if math.abs(f.x / len) >= lim or math.abs(f.z / len) >= lim then
                    pour.joints += 1
                    jointsCut += 1
                else
                    warnEvery("groove_axis", 30, "Grooves wait: run straight along the site's grid")
                end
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
        if lugFor > 4 then
            warnEvery("lug", 15, "Engine lugging: drop a range or slow down")
        end
    end
    if estop then lastWarnAt = now end

    -- the switches and the stringline's offset, on their hidden dials for the render script
    local a = (sw.lights and 1 or 0) + (sw.beacon and 2 or 0) + (sw.work_lights and 4 or 0) + (vibrOn and 8 or 0)
    local bsw = (sw.mist and 1 or 0) + (estop and 2 or 0) + (stringOn and 4 or 0) + (sw.grooves and 8 or 0)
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
            log(string.format("paving: speed %.2f m/s, %.1f m, %.1f m3, %d grooves", speed, paveDist, laidM3, jointsCut))
        end
    end
end
